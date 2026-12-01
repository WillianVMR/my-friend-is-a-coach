"""Reconciliation: make the database agree with Intervals.icu (spec 7.2).

Each run reads the athlete's profile, activities and wellness for a window of
days on the athlete's calendar and makes the database agree. Running it again
on the same data writes nothing.

- The sync looks at the last 14 days. This alone must keep the system correct;
  webhooks, if they ever arrive, only make it faster.
- The history backfill is the same reconciliation over 24 months or more. It
  is how old activities arrive, and how a deletion older than 14 days is seen.

Neither fetches streams: see `app.ingestion.streams`.
"""

import calendar
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.db.models import DEFAULT_TIMEZONE, Activity, Athlete, SyncState, WellnessDay
from app.ingestion import schemas
from app.ingestion.dedup import mark_duplicates
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.sport import clean_text, sport_of, without_nul

SYNC_DAYS = 14
BACKFILL_MONTHS = 24

# A backfill asks about a long window, so one bad reply could mark a year of
# training as deleted. When more than a handful of activities, and more than
# this share of those stored in the window, would be marked, it writes nothing
# and says so instead. The caller repeats it with the deletions confirmed.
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
# (`app.athlete.compute`). When one changes, the numbers are due again.
_MODEL_INPUT_FIELDS = frozenset({"moving_seconds", "intervals_ftp", "measured_power", "sport"})

_LOCK_NAME = "intervals-sync"
_ERROR_LENGTH = 500


@dataclass(frozen=True)
class SyncResult:
    activities_created: int = 0
    activities_updated: int = 0
    activities_unchanged: int = 0
    # No longer in Intervals.icu: marked deleted here, not removed.
    activities_deleted: int = 0
    # Records without usable data, such as Strava imports (spec 7.4). Not stored.
    stubs_skipped: int = 0
    wellness_created: int = 0
    wellness_updated: int = 0
    wellness_unchanged: int = 0


class SyncAlreadyRunning(Exception):
    """Another reconciliation holds the lock."""


class TooManyDeletions(Exception):
    """A backfill would mark much of the stored history as deleted. Nothing was written."""

    def __init__(self, gone: int, stored: int) -> None:
        super().__init__(f"{gone} of {stored} stored activities are missing from the reply")
        self.gone = gone
        self.stored = stored


def run_sync(engine: Engine, client: IntervalsClient, *, now: datetime) -> SyncResult:
    """Reconcile the last 14 days in one transaction and remember the outcome."""

    def work(session: Session) -> SyncResult:
        athlete, result, _ = _reconcile(session, client, now, _days_before(SYNC_DAYS))
        state = _state_of(session, athlete)
        state.last_succeeded_at = now
        state.last_error = None
        state.last_result = asdict(result)
        return result

    return _one_at_a_time(engine, now, work)


def run_backfill(
    engine: Engine,
    client: IntervalsClient,
    *,
    now: datetime,
    months: int = BACKFILL_MONTHS,
    confirm_deletions: bool = False,
) -> SyncResult:
    """Reconcile the last `months` months in one transaction (spec 7.2).

    The same reconciliation as the sync over a longer window, so it is as safe
    to repeat, and repeating it is how history that arrived late is picked up.
    Raises TooManyDeletions, having written nothing, when much of the stored
    history is missing from the reply and `confirm_deletions` is not set.
    """

    def work(session: Session) -> SyncResult:
        athlete, result, oldest = _reconcile(
            session, client, now, _months_before(months), guard_deletions=not confirm_deletions
        )
        state = _state_of(session, athlete)
        state.last_error = None
        # Kept apart from `last_result`, which stays the last 14-day sync.
        state.last_backfill = {
            "at": now.isoformat(),
            "oldest": oldest.isoformat(),
            **asdict(result),
        }
        return result

    return _one_at_a_time(engine, now, work)


def reconcile(session: Session, client: IntervalsClient, *, now: datetime) -> SyncResult:
    """Make the last 14 days agree with Intervals.icu. The caller owns the transaction."""
    return _reconcile(session, client, now, _days_before(SYNC_DAYS))[1]


def _one_at_a_time(
    engine: Engine, now: datetime, work: Callable[[Session], SyncResult]
) -> SyncResult:
    """Run `work` in one transaction, never next to another run, and remember a failure."""
    try:
        with Session(engine) as session, session.begin():
            if not hold_the_sync_lock(session):
                raise SyncAlreadyRunning
            return work(session)
    except IntervalsError as error:
        # The transaction above is rolled back. Intervals errors carry a path
        # and a status, never response data, so the message is safe to keep.
        _remember_failure(engine, now, str(error))
        raise


def hold_the_sync_lock(session: Session) -> bool:
    """Take the lock a reconciliation runs under. False when someone else holds it.

    Held until the session's transaction ends, and released by PostgreSQL
    itself if this process dies, so a crash cannot leave the sync "running".
    Whatever else marks copies takes it too: a reconciliation that finishes
    at the same moment would otherwise write its own verdicts over theirs.
    """
    locked: bool = session.execute(
        text("select pg_try_advisory_xact_lock(hashtext(:name))"), {"name": _LOCK_NAME}
    ).scalar_one()
    return locked


def _days_before(days: int) -> Callable[[date], date]:
    return lambda today: today - timedelta(days=days)


def _months_before(months: int) -> Callable[[date], date]:
    """The same day of the month that many months earlier, or that month's last day."""

    def oldest(today: date) -> date:
        year, month_index = divmod(today.year * 12 + today.month - 1 - months, 12)
        last_day = calendar.monthrange(year, month_index + 1)[1]
        return date(year, month_index + 1, min(today.day, last_day))

    return oldest


def _reconcile(
    session: Session,
    client: IntervalsClient,
    now: datetime,
    oldest_day: Callable[[date], date],
    *,
    guard_deletions: bool = False,
) -> tuple[Athlete, SyncResult, date]:
    athlete = _store_athlete(session, client.get_athlete())
    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    oldest = oldest_day(today)

    # Fetch everything before writing anything: a failed call then changes nothing.
    activities = client.list_activities(oldest=oldest, newest=today)
    days = client.list_wellness(oldest=oldest, newest=today)

    counts: Counter[str] = Counter()
    _store_activities(session, athlete, activities, oldest, today, now, counts, guard_deletions)
    _store_wellness(session, athlete, days, counts)
    # Last, in the same transaction: there is never a committed moment in which
    # both copies of one workout count (spec 7.3).
    session.flush()
    mark_duplicates(session, athlete.id)
    return athlete, SyncResult(**counts), oldest


def _store_athlete(session: Session, profile: schemas.Athlete) -> Athlete:
    athlete = session.scalars(
        select(Athlete).where(Athlete.intervals_athlete_id == profile.id)
    ).one_or_none()
    if athlete is None:
        athlete = Athlete(
            intervals_athlete_id=profile.id,
            name=clean_text(profile.name) or "Athlete",
            timezone=profile.timezone or DEFAULT_TIMEZONE,
        )
        session.add(athlete)
        session.flush()
        return athlete
    _apply(
        athlete,
        {
            "name": clean_text(profile.name) or athlete.name,
            "timezone": profile.timezone or athlete.timezone,
        },
    )
    return athlete


def _store_activities(
    session: Session,
    athlete: Athlete,
    fetched: list[schemas.Activity],
    oldest: date,
    newest: date,
    now: datetime,
    counts: Counter[str],
    guard_deletions: bool,
) -> None:
    # Records without usable data, such as Strava stubs, are counted and left out.
    usable = {
        item.id: (item, values)
        for item in fetched
        if (values := _activity_values(item, athlete)) is not None
    }
    counts["stubs_skipped"] += len(fetched) - len(usable)

    stored = {
        row.intervals_id: row
        for row in session.scalars(
            select(Activity).where(
                Activity.athlete_id == athlete.id, Activity.intervals_id.in_(usable)
            )
        )
    }
    still_there = sum(row.deleted_at is None for row in stored.values())

    # Only inside the window that was asked about: silence about an older
    # activity says nothing about whether it still exists.
    gone = session.scalars(
        select(Activity).where(
            Activity.athlete_id == athlete.id,
            Activity.local_date.between(oldest, newest),
            Activity.deleted_at.is_(None),
            Activity.intervals_id.not_in(usable),
        )
    ).all()
    if (
        guard_deletions
        and len(gone) > MAX_UNCONFIRMED_DELETIONS
        and len(gone) > MAX_UNCONFIRMED_DELETED_SHARE * (still_there + len(gone))
    ):
        raise TooManyDeletions(gone=len(gone), stored=still_there + len(gone))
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
        # A changed activity gets another try if its streams were refused.
        row.streams_error = None
        if changed & _RECORDING_FIELDS:
            row.streams_fetched_at = None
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
        elif _apply(row, values):
            counts["wellness_updated"] += 1
        else:
            counts["wellness_unchanged"] += 1


def _activity_values(item: schemas.Activity, athlete: Athlete) -> dict[str, Any] | None:
    """The stored fields of an activity, or None when the record has no usable data."""
    if item.type is None or item.start_date_local is None:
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
        "indoor": item.trainer,
        "measured_power": item.device_watts,
        "source": clean_text(item.source),
        "device_name": clean_text(item.device_name),
        "external_id": clean_text(item.external_id),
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


def _remember_failure(engine: Engine, now: datetime, message: str) -> None:
    with Session(engine) as session, session.begin():
        # Version 1 has one athlete (decision D5). Before the first successful
        # sync there is none, and nowhere to keep the failure.
        athlete = session.scalars(select(Athlete)).first()
        if athlete is None:
            return
        state = _state_of(session, athlete)
        state.last_failed_at = now
        state.last_error = message[:_ERROR_LENGTH]
