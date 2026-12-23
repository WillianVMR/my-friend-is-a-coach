"""Fetch the laps of pool swims that do not have them yet (spec 6, 7.1 and 7.2).

A pool swim's laps are the intervals Intervals.icu draws in it: its sets and its
rests, on most swims the device's own laps, never its lengths (the probe of step
A3 of stage 5, 2026-12-18). They are stored as given, one row per interval in the
swim's order (`ActivityLap`). The CSS proposed from laps reads them (`app.athlete.css_laps`).

Built as the streams' pass (`app.ingestion.streams`): one athlete's swims, one
at a time, each in its own transaction; a batch bounded in swims and in time; no
cursor, what is left to do is read from the activity rows. Still to fetch is a
pool swim that counts whose laps were neither read nor refused. A refusal is
remembered by its status alone and the swim is not asked again, until the sync
finds its record changed.

Only pool swims (the athlete's pick 1a): the type `sport.py` names `POOL_SWIM`, the
rule the probe (`check --laps`) reads too.
"""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, Engine, delete, func, select
from sqlalchemy.orm import Session

from app.db.locks import try_lock
from app.db.models import Activity, ActivityLap
from app.ingestion import schemas
from app.ingestion.intervals import IntervalsClient, IntervalsRequestError
from app.ingestion.origin import INTERVALS
from app.ingestion.sport import POOL_SWIM

BATCH_ACTIVITIES = 50
BATCH_SECONDS = 20.0

_LOCK_NAME = "intervals-laps"

# Intervals.icu's kinds of interval, and ours; anything else it sends is "other".
_KINDS = {"WORK": "work", "RECOVERY": "recovery"}
OTHER = "other"


@dataclass(frozen=True)
class LapsResult:
    # Swims whose laps were read, including those that have none.
    fetched: int = 0
    # Swims whose laps Intervals.icu refused; see Activity.laps_error.
    failed: int = 0
    # Swims still waiting after this batch.
    pending: int = 0


class LapsAlreadyRunning(Exception):
    """Another batch is fetching the same athlete's laps."""


# One lap as stored, in the order of the columns: what two reads are compared by.
type _Lap = tuple[str, float | None, float | None, float | None, int | None, int | None]


def fetch_missing_laps(
    engine: Engine,
    client: IntervalsClient,
    athlete_id: uuid.UUID | None,
    *,
    now: datetime,
    max_activities: int = BATCH_ACTIVITIES,
    max_seconds: float = BATCH_SECONDS,
    monotonic: Callable[[], float] = time.monotonic,
) -> LapsResult:
    """Fetch one athlete's laps, newest swim first, until the batch is full, its time is up or
    none is left.

    Unlike the streams' batch, no swim is asked when `max_seconds` is not above
    zero: the batch route gives the laps what the streams left of its time. A
    failure that is not about one swim (network, key, rate limit, an answer of
    the wrong shape) ends the batch by raising; the swims done before it stay done.
    """
    started = monotonic()
    fetched = failed = 0
    while fetched + failed < max_activities and max_seconds > 0:
        # At least one swim per batch that has time, however slow the first one was.
        if fetched + failed > 0 and monotonic() - started >= max_seconds:
            break
        with Session(engine) as session, session.begin():
            # Held for this one swim, and released by PostgreSQL itself if the
            # process dies. Two batches never work on the same swim.
            if not try_lock(session, _LOCK_NAME, athlete_id):
                raise LapsAlreadyRunning
            activity = session.scalars(
                select(Activity)
                .where(Activity.athlete_id == athlete_id, *to_fetch())
                .order_by(Activity.start_time.desc(), Activity.id.desc())
                .limit(1)
            ).one_or_none()
            # The query asks for Intervals.icu's alone, which have an id there; said
            # again for the type checker.
            if activity is None or activity.intervals_id is None:
                break
            try:
                answer = client.get_activity_intervals(activity.intervals_id)
            except IntervalsRequestError as error:
                # Refused for this swim alone. Remember the status, never
                # anything the reply said, and move on to the next one.
                activity.laps_error = f"HTTP {error.status_code}"
                failed += 1
                continue
            store_laps(session, activity, answer)
            activity.laps_fetched_at = now
            fetched += 1

    with Session(engine) as session:
        return LapsResult(
            fetched=fetched, failed=failed, pending=count_pending(session, athlete_id)
        )


def count_pending(session: Session, athlete_id: uuid.UUID | None) -> int:
    """How many of the athlete's pool swims are still waiting for their laps."""
    return session.scalars(
        select(func.count())
        .select_from(Activity)
        .where(Activity.athlete_id == athlete_id, *to_fetch())
    ).one()


def count_refused(session: Session, athlete_id: uuid.UUID | None) -> int:
    """How many of the athlete's pool swims that count had their laps refused by Intervals.icu."""
    return session.scalars(
        select(func.count())
        .select_from(Activity)
        .where(Activity.athlete_id == athlete_id, *_pool_swims(), Activity.laps_error.is_not(None))
    ).one()


def to_fetch() -> tuple[ColumnElement[bool], ...]:
    """Still to fetch, of whichever athlete: a pool swim that counts, laps not read nor refused."""
    return (
        *_pool_swims(),
        Activity.laps_fetched_at.is_(None),
        Activity.laps_error.is_(None),
    )


def _pool_swims() -> tuple[ColumnElement[bool], ...]:
    # Of Intervals.icu. `counts` is canonical and not deleted (spec 7.3).
    return (Activity.origin == INTERVALS, Activity.counts.expression, Activity.type == POOL_SWIM)


def lap_kind(kind: str | None) -> str:
    """work or recovery, from Intervals.icu's WORK and RECOVERY; anything else is other."""
    return _KINDS.get(kind or "", OTHER)


def store_laps(session: Session, activity: Activity, answer: schemas.ActivityIntervals) -> bool:
    """Make the stored laps of one swim what was read. True when anything was written."""
    return replace_laps(session, activity, [_lap_of(interval) for interval in answer.icu_intervals])


def replace_laps(session: Session, activity: Activity, given: list[_Lap]) -> bool:
    """Make the stored laps of one swim these, in this order. True when anything was written.

    The same laps write nothing. Laps that differ in anything replace the swim's
    rows whole, inside the caller's transaction. None given says nothing about
    the swim: the laps stored stay (spec 7.2).
    """
    if not given:
        return False
    stored = [
        _stored(row)
        for row in session.scalars(
            select(ActivityLap)
            .where(ActivityLap.activity_id == activity.id)
            .order_by(ActivityLap.position)
        )
    ]
    if given == stored:
        return False
    # Sent at once, so the rows are gone before the new ones take their places.
    session.execute(delete(ActivityLap).where(ActivityLap.activity_id == activity.id))
    for position, (kind, distance, moving, elapsed, first, last) in enumerate(given):
        session.add(
            ActivityLap(
                activity_id=activity.id,
                position=position,
                kind=kind,
                distance_m=distance,
                moving_seconds=moving,
                elapsed_seconds=elapsed,
                first_sample=first,
                last_sample=last,
            )
        )
    return True


def _lap_of(interval: schemas.ActivityInterval) -> _Lap:
    return (
        lap_kind(interval.type),
        interval.distance,
        interval.moving_time,
        interval.elapsed_time,
        interval.start_index,
        interval.end_index,
    )


def _stored(row: ActivityLap) -> _Lap:
    return (
        row.kind,
        row.distance_m,
        row.moving_seconds,
        row.elapsed_seconds,
        row.first_sample,
        row.last_sample,
    )
