"""Reconciliation: bring the last days of Intervals.icu into the database (spec 7.2).

Each run reads the athlete's profile, activities and wellness for the last 14
days on the athlete's calendar and makes the database agree. Running it again
on the same data writes nothing. This alone must keep the system correct;
webhooks, if they ever arrive, only make it faster.
"""

from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.db.models import DEFAULT_TIMEZONE, Activity, Athlete, SyncState, WellnessDay
from app.ingestion import schemas
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.sport import clean_text, sport_of, without_nul

SYNC_DAYS = 14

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


def run_sync(engine: Engine, client: IntervalsClient, *, now: datetime) -> SyncResult:
    """Reconcile in one transaction, one run at a time, and remember the outcome."""
    try:
        with Session(engine) as session, session.begin():
            # Held until the transaction ends, and released by PostgreSQL itself
            # if this process dies, so a crash cannot leave the sync "running".
            locked = session.execute(
                text("select pg_try_advisory_xact_lock(hashtext(:name))"), {"name": _LOCK_NAME}
            ).scalar_one()
            if not locked:
                raise SyncAlreadyRunning
            athlete, result = _reconcile(session, client, now)
            state = _state_of(session, athlete)
            state.last_succeeded_at = now
            state.last_error = None
            state.last_result = asdict(result)
    except IntervalsError as error:
        # The transaction above is rolled back. Intervals errors carry a path
        # and a status, never response data, so the message is safe to keep.
        _remember_failure(engine, now, str(error))
        raise
    return result


def reconcile(session: Session, client: IntervalsClient, *, now: datetime) -> SyncResult:
    """Make the database agree with Intervals.icu. The caller owns the transaction."""
    return _reconcile(session, client, now)[1]


def _reconcile(
    session: Session, client: IntervalsClient, now: datetime
) -> tuple[Athlete, SyncResult]:
    athlete = _store_athlete(session, client.get_athlete())
    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    oldest = today - timedelta(days=SYNC_DAYS)

    # Fetch everything before writing anything: a failed call then changes nothing.
    activities = client.list_activities(oldest=oldest, newest=today)
    days = client.list_wellness(oldest=oldest, newest=today)

    counts: Counter[str] = Counter()
    _store_activities(session, athlete, activities, oldest, today, now, counts)
    _store_wellness(session, athlete, days, counts)
    return athlete, SyncResult(**counts)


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
    for item, values in usable.values():
        row = stored.get(item.id)
        if row is None:
            session.add(Activity(athlete_id=athlete.id, raw=without_nul(item.raw), **values))
            counts["activities_created"] += 1
        # "Changed" looks only at stored fields. Intervals.icu keeps recomputing
        # others, such as icu_ctl, and those must not make every run a write.
        elif _apply(row, {**values, "deleted_at": None}):
            row.raw = without_nul(item.raw)
            counts["activities_updated"] += 1
        else:
            counts["activities_unchanged"] += 1

    # Only inside the window that was asked about: silence about an older
    # activity says nothing about whether it still exists.
    gone = session.scalars(
        select(Activity).where(
            Activity.athlete_id == athlete.id,
            Activity.local_date.between(oldest, newest),
            Activity.deleted_at.is_(None),
            Activity.intervals_id.not_in(usable),
        )
    )
    for row in gone:
        row.deleted_at = now
        counts["activities_deleted"] += 1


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
        "indoor": item.trainer,
        "measured_power": item.device_watts,
        "source": clean_text(item.source),
        "device_name": clean_text(item.device_name),
        "external_id": clean_text(item.external_id),
    }


def _apply(row: Any, values: dict[str, Any]) -> bool:
    """Set the attributes that differ. True when anything did."""
    changed = False
    for name, value in values.items():
        if getattr(row, name) != value:
            setattr(row, name, value)
            changed = True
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
