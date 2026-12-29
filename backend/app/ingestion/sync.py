"""Reconciliation: make the database agree with Intervals.icu (spec 7.2).

Each run is for one athlete, the one it is handed, or the one it makes for the
account it is told, on that account's first: it reads their profile,
activities and wellness for a window of days on their calendar and makes the
database agree. Running it again on the same data writes nothing.

- The sync looks at the days since 14 days before the last sync that succeeded:
  the last 14 days when it runs on time, more after a silence. This alone must
  keep the system correct; webhooks, if they ever arrive, only make it faster.
- The history backfill is the same reconciliation over 24 months or more. It
  is how old activities arrive, and how a deletion older than a sync's window
  is seen. It marks nothing as deleted that the athlete did not accept.

Neither fetches streams: see `app.ingestion.streams`.
"""

import calendar
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.auth.accounts import bind_to, owner_account_id
from app.db.locks import try_lock
from app.db.models import DEFAULT_TIMEZONE, Account, Activity, Athlete, SyncState, WellnessDay
from app.ingestion import schemas
from app.ingestion.dedup import mark_duplicates
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.origin import INTERVALS
from app.ingestion.sport import clean_text, sport_of, without_nul

SYNC_DAYS = 14
BACKFILL_MONTHS = 24

# A sync that asks about more than its usual 14 days, after a silence, could
# lose weeks of training to one bad reply. When more than a handful of
# activities, and more than this share of those stored in its window, would be
# marked deleted, it writes nothing and says so instead. Nobody confirms a
# sync: see `run_sync`. A history import is held to more than this: it marks
# no more than the athlete accepted (`run_backfill`).
MAX_UNCONFIRMED_DELETIONS = 10
MAX_UNCONFIRMED_DELETED_SHARE = 0.25

# Stored fields that describe the recording itself. When one of them changes,
# the stored streams no longer match the activity and are read again.
_RECORDING_FIELDS = frozenset(
    {
        "start_time",
        "moving_seconds",
        "elapsed_seconds",
        "distance_m",
        "average_watts",
        "intervals_weighted_watts",
        "average_heartrate",
    }
)

# Stored fields that our own numbers are computed from, besides the streams
# (`app.athlete.compute`). When one changes, the numbers are due again. The
# FTP Intervals.icu used is not among them: it goes into the load alone, which
# follows at the loads rebuild after the sync (`app.athlete.activity_load`).
# `indoor` decides whether a run has a grade factor (`app.athlete.grade`).
_MODEL_INPUT_FIELDS = frozenset({"moving_seconds", "measured_power", "sport", "indoor"})

# Stored fields after whose change a pool swim's laps are read again: the
# recording's, and the pool's length (`app.ingestion.laps`).
_LAP_FIELDS = _RECORDING_FIELDS | {"pool_length_m"}

# What the watch measured of a day. Empty in a reply, these say nothing, so what is
# stored stays: Intervals.icu may stop passing on Garmin's values (spec 7.2, R20).
# Its own two figures, fitness and fatigue, are followed as they come.
_KEPT_WHEN_EMPTY = frozenset({"resting_hr", "hrv", "sleep_seconds", "sleep_score"})

_LOCK_NAME = "intervals-sync"
_ERROR_LENGTH = 500

# The `source` Intervals.icu gives an activity that came from Garmin Connect.
_GARMIN = "GARMIN_CONNECT"


@dataclass(frozen=True)
class SyncResult:
    activities_created: int = 0
    activities_updated: int = 0
    activities_unchanged: int = 0
    # No longer in Intervals.icu: marked deleted here, not removed.
    activities_deleted: int = 0
    # Records without usable data, such as Strava imports (spec 7.4). Not stored.
    stubs_skipped: int = 0
    # Those among them that came from Garmin Connect, by the record's own source.
    garmin_stubs: int = 0
    wellness_created: int = 0
    wellness_updated: int = 0
    wellness_unchanged: int = 0


@dataclass(frozen=True)
class Reconciled:
    """What a run did, and for whom: the athlete handed, or the one the first sync made."""

    athlete_id: uuid.UUID
    result: SyncResult


class SyncAlreadyRunning(Exception):
    """Another reconciliation of the same athlete holds the lock."""


class AnotherAthletesKey(Exception):
    """The API key is not of the athlete the run is for. Nothing was written."""

    sentence = "The Intervals.icu API key belongs to another athlete"

    def __init__(self) -> None:
        super().__init__(self.sentence)


class TooManyDeletions(Exception):
    """A run would mark more as deleted than it may. Nothing was written.

    It says how many are gone out of how many stored for the days asked about,
    which days those were (`oldest` to `newest`, today, on the athlete's
    calendar), and the days of the earliest and the latest activity gone.
    """

    def __init__(
        self,
        *,
        gone: int,
        stored: int,
        oldest: date,
        newest: date,
        first_gone: date,
        last_gone: date,
    ) -> None:
        super().__init__(f"{gone} of {stored} stored activities are missing from the reply")
        self.gone = gone
        self.stored = stored
        self.oldest = oldest
        self.newest = newest
        self.first_gone = first_gone
        self.last_gone = last_gone

    @property
    def sentence(self) -> str:
        """What happened, in words for a screen. It holds two counts and nothing else."""
        return (
            f"{self.gone} of the {self.stored} activities stored for this period are "
            "missing from Intervals.icu. Nothing was changed."
        )

    @property
    def record(self) -> dict[str, Any]:
        """The same, as data: the two counts and the four days, as ISO days."""
        return {
            "gone": self.gone,
            "stored": self.stored,
            "oldest": self.oldest.isoformat(),
            "newest": self.newest.isoformat(),
            "first_gone": self.first_gone.isoformat(),
            "last_gone": self.last_gone.isoformat(),
        }


# Whether a run refuses to mark `gone` activities deleted, of `stored` in its window.
_Refuses = Callable[[int, int], bool]


def _refuses_nothing(_gone: int, _stored: int) -> bool:
    return False


def _refuses_much_of_what_is_stored(gone: int, stored: int) -> bool:
    return gone > MAX_UNCONFIRMED_DELETIONS and gone > MAX_UNCONFIRMED_DELETED_SHARE * stored


def _refuses_more_than(accepted: int) -> _Refuses:
    return lambda gone, _stored: gone > accepted


@dataclass(frozen=True)
class _Window:
    """The days one reconciliation asks about. They always end today."""

    oldest: date
    refuses: _Refuses


# How a reconciliation picks its window, once it knows the athlete and the day.
_WindowOf = Callable[[Session, Athlete, date], _Window]


def run_sync(
    engine: Engine,
    client: IntervalsClient,
    athlete_id: uuid.UUID | None,
    *,
    now: datetime,
    account_id: uuid.UUID | None = None,
) -> Reconciled:
    """Reconcile the days since the last sync in one transaction, and remember the outcome.

    `athlete_id` is whose sync it is: None before the account has an athlete, which this
    makes and binds to the account `account_id`. A command names no account, and works
    for the owner's. Raises AnotherAthletesKey, having changed nothing, when the
    client's key is not that athlete's.

    Raises TooManyDeletions, having changed nothing, when it asked about more
    than its usual 14 days and much of what is stored for them is missing from
    the reply. A history import told to accept those deletions is what lifts
    it; a reply that is whole again does too.
    """

    def work(session: Session) -> Reconciled:
        athlete, result, oldest = _reconcile(
            session, client, athlete_id, account_id, now, _since_the_last_sync
        )
        state = _state_of(session, athlete)
        state.last_succeeded_at = now
        state.last_error = None
        state.last_refusal = None
        state.last_result = {"oldest": oldest.isoformat(), **asdict(result)}
        return Reconciled(athlete.id, result)

    try:
        return _one_at_a_time(engine, athlete_id, account_id, now, work)
    except TooManyDeletions as refusal:
        # Nobody is asked to confirm a sync, so the reason is kept for the
        # screen: in words, and as the counts and days it can act on.
        _remember_failure(engine, athlete_id, now, refusal.sentence, refusal=refusal.record)
        raise


def run_backfill(
    engine: Engine,
    client: IntervalsClient,
    athlete_id: uuid.UUID | None,
    *,
    now: datetime,
    months: int = BACKFILL_MONTHS,
    accept_deletions: int = 0,
    account_id: uuid.UUID | None = None,
) -> Reconciled:
    """Reconcile the last `months` months in one transaction (spec 7.2).

    The same reconciliation as the sync over a longer window, so it is as safe
    to repeat, and repeating it is how history that arrived late is picked up.
    It marks as deleted only what the athlete accepted: it raises
    TooManyDeletions, having written nothing, when more stored activities are
    missing from the reply than `accept_deletions`. Told nothing, it marks
    nothing, and one activity gone is enough to refuse. `athlete_id` and `account_id`
    are as for `run_sync`.
    """

    def work(session: Session) -> Reconciled:
        athlete, result, oldest = _reconcile(
            session,
            client,
            athlete_id,
            account_id,
            now,
            _the_last_months(months, _refuses_more_than(accept_deletions)),
        )
        state = _state_of(session, athlete)
        state.last_error = None
        state.last_refusal = None
        # Kept apart from `last_result`, which stays the last 14-day sync.
        state.last_backfill = {
            "at": now.isoformat(),
            "oldest": oldest.isoformat(),
            **asdict(result),
        }
        return Reconciled(athlete.id, result)

    # A refused import is not remembered: the person who sent it is at the
    # screen, and what the screen says about the last sync stays as it was.
    return _one_at_a_time(engine, athlete_id, account_id, now, work)


def reconcile(
    session: Session, client: IntervalsClient, athlete_id: uuid.UUID | None, *, now: datetime
) -> SyncResult:
    """Make the last 14 days agree with Intervals.icu. The caller owns the transaction."""
    return _reconcile(session, client, athlete_id, None, now, _the_last_14_days)[1]


def _one_at_a_time(
    engine: Engine,
    athlete_id: uuid.UUID | None,
    account_id: uuid.UUID | None,
    now: datetime,
    work: Callable[[Session], Reconciled],
) -> Reconciled:
    """Run `work` in one transaction, never next to another run for the same athlete, and
    remember a failure."""
    try:
        with Session(engine) as session, session.begin():
            if not hold_the_sync_lock(session, athlete_id, account_id):
                raise SyncAlreadyRunning
            return work(session)
    except AnotherAthletesKey as refusal:
        _remember_failure(engine, athlete_id, now, refusal.sentence)
        raise
    except IntervalsError as error:
        # The transaction above is rolled back. Intervals errors carry a path
        # and a status, never response data, so the message is safe to keep.
        _remember_failure(engine, athlete_id, now, str(error))
        raise


def hold_the_sync_lock(
    session: Session, athlete_id: uuid.UUID | None, account_id: uuid.UUID | None = None
) -> bool:
    """Take the lock a reconciliation of this athlete runs under. False when it is held.

    Held until the session's transaction ends (`app.db.locks`). Whatever else
    marks the athlete's copies takes it too: a reconciliation that finishes at
    the same moment would otherwise write its own verdicts over theirs. Another
    athlete's sync is not in the way. The sync that makes an athlete has None to
    name and holds its account's lock instead, so that the first syncs of two
    accounts are not in each other's way either.
    """
    if athlete_id is None:
        return try_lock(session, _LOCK_NAME, account_id or owner_account_id(session))
    return try_lock(session, _LOCK_NAME, athlete_id)


def _the_last_14_days(_session: Session, _athlete: Athlete, today: date) -> _Window:
    return _Window(today - timedelta(days=SYNC_DAYS), _refuses_nothing)


def _since_the_last_sync(session: Session, athlete: Athlete, today: date) -> _Window:
    """From 14 days before the last sync that succeeded; the last 14 days for the first.

    A sync on any day since that one would have asked at least as far back. So
    a sync that comes late, after a schedule stopped or nobody pressed the
    button, finds what one on time would have found. It never asks further
    back than a history import does by default: beyond that, import the history.
    """
    usual = _the_last_14_days(session, athlete, today)
    state = session.get(SyncState, athlete.id)
    if state is None or state.last_succeeded_at is None:
        return usual
    last_day = state.last_succeeded_at.astimezone(ZoneInfo(athlete.timezone)).date()
    oldest = max(
        min(usual.oldest, last_day - timedelta(days=SYNC_DAYS)),
        _months_before(today, BACKFILL_MONTHS),
    )
    # The usual 14 days are marked as they are found: that is how it has worked,
    # and a fortnight comes back with the next good reply. Over more days one
    # bad reply could take weeks of training away.
    if oldest < usual.oldest:
        return _Window(oldest, _refuses_much_of_what_is_stored)
    return usual


def _the_last_months(months: int, refuses: _Refuses) -> _WindowOf:
    return lambda _session, _athlete, today: _Window(_months_before(today, months), refuses)


def _months_before(today: date, months: int) -> date:
    """The same day of the month that many months earlier, or that month's last day."""
    year, month_index = divmod(today.year * 12 + today.month - 1 - months, 12)
    last_day = calendar.monthrange(year, month_index + 1)[1]
    return date(year, month_index + 1, min(today.day, last_day))


def _reconcile(
    session: Session,
    client: IntervalsClient,
    athlete_id: uuid.UUID | None,
    account_id: uuid.UUID | None,
    now: datetime,
    window_of: _WindowOf,
) -> tuple[Athlete, SyncResult, date]:
    athlete = _store_athlete(session, athlete_id, account_id, client.get_athlete())
    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    window = window_of(session, athlete, today)

    # Fetch everything before writing anything: a failed call then changes nothing.
    activities = client.list_activities(oldest=window.oldest, newest=today)
    days = client.list_wellness(oldest=window.oldest, newest=today)

    counts: Counter[str] = Counter()
    _store_activities(session, athlete, activities, window, today, now, counts)
    _store_wellness(session, athlete, days, counts)
    # Last, in the same transaction: there is never a committed moment in which
    # both copies of one workout count (spec 7.3).
    session.flush()
    mark_duplicates(session, athlete.id)
    return athlete, SyncResult(**counts), window.oldest


def _store_athlete(
    session: Session,
    athlete_id: uuid.UUID | None,
    account_id: uuid.UUID | None,
    profile: schemas.Athlete,
) -> Athlete:
    """The athlete the run is for, with the profile's name and time zone; made when None,
    and bound to the account, the owner's when none is told, in the same transaction.

    Raises AnotherAthletesKey when the profile is of another athlete than the one
    handed, or of one stored when none was: a run writes to its own athlete and to
    no other. An athlete stored without an Intervals.icu id takes the profile's.
    Raises SyncAlreadyRunning when the account has got its athlete since the run was
    asked for: another first sync has just done this one's work.
    """
    if athlete_id is None:
        # Before the accounts were brought in there is none, and `bring_in` binds later.
        account_id = account_id or owner_account_id(session)
        if account_id is not None and session.get_one(Account, account_id).athlete_id is not None:
            raise SyncAlreadyRunning
    known = session.scalars(
        select(Athlete.id).where(Athlete.intervals_athlete_id == profile.id)
    ).one_or_none()
    if known is not None and known != athlete_id:
        raise AnotherAthletesKey
    athlete = None if athlete_id is None else session.get_one(Athlete, athlete_id)
    if athlete is None:
        athlete = Athlete(
            intervals_athlete_id=profile.id,
            name=clean_text(profile.name) or "Athlete",
            timezone=profile.timezone or DEFAULT_TIMEZONE,
        )
        session.add(athlete)
        session.flush()
        if account_id is not None:
            bind_to(session, account_id, athlete)
        return athlete
    if athlete.intervals_athlete_id not in (None, profile.id):
        raise AnotherAthletesKey
    _apply(
        athlete,
        {
            "intervals_athlete_id": profile.id,
            "name": clean_text(profile.name) or athlete.name,
            "timezone": profile.timezone or athlete.timezone,
        },
    )
    return athlete


def _store_activities(
    session: Session,
    athlete: Athlete,
    fetched: list[schemas.Activity],
    window: _Window,
    newest: date,
    now: datetime,
    counts: Counter[str],
) -> None:
    # Records without usable data, such as Strava stubs, are counted and left out.
    usable = {
        item.id: (item, values)
        for item in fetched
        if (values := _activity_values(item, athlete)) is not None
    }
    counts["stubs_skipped"] += len(fetched) - len(usable)
    counts["garmin_stubs"] += sum(
        item.source == _GARMIN and item.id not in usable for item in fetched
    )
    # An empty record still says the activity is there. A stored one it names is
    # neither gone nor changed: it is left exactly as it is, deleted or not.
    named = {item.id for item in fetched}

    stored = {
        row.intervals_id: row
        for row in session.scalars(
            select(Activity).where(
                Activity.athlete_id == athlete.id, Activity.intervals_id.in_(named)
            )
        )
    }
    still_there = sum(row.deleted_at is None for row in stored.values())

    # Only inside the window that was asked about: silence about an older
    # activity says nothing about whether it still exists. And only what came
    # from Intervals.icu: an upload is never in its replies.
    gone = session.scalars(
        select(Activity).where(
            Activity.athlete_id == athlete.id,
            Activity.origin == INTERVALS,
            Activity.local_date.between(window.oldest, newest),
            Activity.deleted_at.is_(None),
            Activity.intervals_id.not_in(named),
        )
    ).all()
    if gone and window.refuses(len(gone), still_there + len(gone)):
        days_gone = [missing.local_date for missing in gone]
        raise TooManyDeletions(
            gone=len(gone),
            stored=still_there + len(gone),
            oldest=window.oldest,
            newest=newest,
            first_gone=min(days_gone),
            last_gone=max(days_gone),
        )
    for missing in gone:
        missing.deleted_at = now
        counts["activities_deleted"] += 1

    for item, values in usable.values():
        row = stored.get(item.id)
        if row is None:
            session.add(Activity(athlete_id=athlete.id, raw=without_nul(item.raw), **values))
            counts["activities_created"] += 1
            continue
        # "Changed" looks only at stored fields. Intervals.icu keeps recomputing
        # others, such as icu_ctl, and those must not make every run a write.
        changed = _apply(row, {**values, "deleted_at": None})
        if not changed:
            counts["activities_unchanged"] += 1
            continue
        row.raw = without_nul(item.raw)
        # A changed activity gets another try if its streams or laps were refused.
        row.streams_error = None
        row.laps_error = None
        if changed & _RECORDING_FIELDS:
            row.streams_fetched_at = None
        if changed & _LAP_FIELDS:
            row.laps_fetched_at = None
        if changed & _MODEL_INPUT_FIELDS:
            row.model_version = None
        counts["activities_updated"] += 1


def _store_wellness(
    session: Session, athlete: Athlete, days: list[schemas.WellnessDay], counts: Counter[str]
) -> None:
    stored = {
        row.local_date: row
        for row in session.scalars(
            select(WellnessDay).where(
                WellnessDay.athlete_id == athlete.id,
                WellnessDay.local_date.in_([day.day for day in days]),
            )
        )
    }
    for day in days:
        values: dict[str, Any] = {
            "resting_hr": day.resting_hr,
            "hrv": day.hrv,
            "sleep_seconds": day.sleep_seconds,
            "sleep_score": day.sleep_score,
            "intervals_fitness": day.fitness,
            "intervals_fatigue": day.fatigue,
        }
        row = stored.get(day.day)
        if row is None:
            session.add(WellnessDay(athlete_id=athlete.id, local_date=day.day, **values))
            counts["wellness_created"] += 1
            continue
        told = {
            name: value
            for name, value in values.items()
            if value is not None or name not in _KEPT_WHEN_EMPTY
        }
        # A value given here is Intervals.icu's from now on, the one Garmin filled included.
        told["from_garmin"] = [kind for kind in row.from_garmin if kind not in told]
        if _apply(row, told):
            counts["wellness_updated"] += 1
        else:
            counts["wellness_unchanged"] += 1


def _activity_values(item: schemas.Activity, athlete: Athlete) -> dict[str, Any] | None:
    """The stored fields of an activity, or None when the record has no usable data."""
    # `is_stub` decides. The two tests after it never add to its answer: they tell the
    # type checker, which cannot see into a property, that the two are there.
    if item.is_stub or item.type is None or item.start_date_local is None:
        return None
    start_time = item.start_date or item.start_date_local.replace(tzinfo=ZoneInfo(athlete.timezone))
    return {
        "intervals_id": item.id,
        "sport": sport_of(item.type),
        "type": item.type,
        "name": clean_text(item.name),
        "start_time": start_time,
        "local_date": item.start_date_local.date(),
        "moving_seconds": item.moving_time,
        "elapsed_seconds": item.elapsed_time,
        "distance_m": item.distance,
        "average_watts": item.average_watts,
        "intervals_weighted_watts": item.weighted_average_watts,
        "average_heartrate": item.average_heartrate,
        "intervals_load": item.training_load,
        "intervals_ftp": item.ftp,
        "intervals_threshold_pace": item.threshold_pace,
        "intervals_pace_load": item.pace_load,
        "intervals_hr_load": item.hr_load,
        "intervals_lthr": item.lthr,
        "intervals_max_hr": item.max_hr,
        "intervals_resting_hr": item.resting_hr,
        "intervals_gap": item.gap,
        "average_temp": item.average_temp,
        "average_weather_temp": item.average_weather_temp,
        "average_altitude": item.average_altitude,
        "indoor": item.trainer,
        "measured_power": item.device_watts,
        "source": clean_text(item.source),
        "device_name": clean_text(item.device_name),
        "external_id": clean_text(item.external_id),
        "pool_length_m": item.pool_length,
    }


def _apply(row: Any, values: dict[str, Any]) -> set[str]:
    """Set the attributes that differ and name them. Empty when nothing did."""
    changed = {name for name, value in values.items() if getattr(row, name) != value}
    for name in changed:
        setattr(row, name, values[name])
    return changed


def _state_of(session: Session, athlete: Athlete) -> SyncState:
    state = session.get(SyncState, athlete.id)
    if state is None:
        state = SyncState(athlete_id=athlete.id)
        session.add(state)
    return state


def _remember_failure(
    engine: Engine,
    athlete_id: uuid.UUID | None,
    now: datetime,
    message: str,
    *,
    refusal: dict[str, Any] | None = None,
) -> None:
    """Keep why the last attempt failed. `refusal` is what a sync refused over deletions found.

    Any other failure clears it: the last attempt was then not that refusal.
    """
    if athlete_id is None:
        # Before the first successful sync there is nowhere to keep the failure.
        return
    with Session(engine) as session, session.begin():
        state = _state_of(session, session.get_one(Athlete, athlete_id))
        state.last_failed_at = now
        state.last_error = message[:_ERROR_LENGTH]
        state.last_refusal = refusal
