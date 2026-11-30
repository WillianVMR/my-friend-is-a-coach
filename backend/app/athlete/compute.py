"""Compute our own numbers for the activities that still lack them (spec 8.2 and 8.5).

Normalized power, load and the power curve of a ride come from its stored
streams. Like the streams themselves (`app.ingestion.streams`), they are
worked out one activity at a time, each in its own transaction, in batches
bounded in number and in time, because the host may cut a long request.

What is left to do is read from the activities: one whose streams were read
and whose `model_version` is not the current one. So nothing else has to
remember where a batch stopped, and raising MODEL_VERSION is all it takes to
have every activity computed again with new formulas.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import ColumnElement, Engine, func, select, text
from sqlalchemy.orm import Session

from app.athlete.power import load, normalized_power, power_curve, sampled_once_a_second
from app.db.models import Activity, ActivityCurve, ActivityStream
from app.ingestion.encoding import decode_samples

# Raise this whenever a formula in `app.athlete.power` changes what it returns.
MODEL_VERSION = 1

BATCH_ACTIVITIES = 200
BATCH_SECONDS = 8.0

POWER_CURVE = "power"

_LOCK_NAME = "athlete-model"


@dataclass(frozen=True)
class ModelResult:
    # Activities looked at, including those with nothing to compute from.
    computed: int = 0
    # Activities still waiting after this batch.
    pending: int = 0


class ModelAlreadyRunning(Exception):
    """Another batch is computing."""


def compute_missing(
    engine: Engine,
    *,
    max_activities: int = BATCH_ACTIVITIES,
    max_seconds: float = BATCH_SECONDS,
    monotonic: Callable[[], float] = time.monotonic,
) -> ModelResult:
    """Compute, newest activity first, until the batch is full or none is left."""
    started = monotonic()
    computed = 0
    while computed < max_activities:
        # At least one activity per batch, however slow the first one was.
        if computed > 0 and monotonic() - started >= max_seconds:
            break
        with Session(engine) as session, session.begin():
            locked = session.execute(
                text("select pg_try_advisory_xact_lock(hashtext(:name))"), {"name": _LOCK_NAME}
            ).scalar_one()
            if not locked:
                raise ModelAlreadyRunning
            activity = session.scalars(
                select(Activity)
                .where(*_pending())
                .order_by(Activity.start_time.desc(), Activity.id.desc())
                .limit(1)
            ).one_or_none()
            if activity is None:
                break
            _compute(session, activity)
            activity.model_version = MODEL_VERSION
            computed += 1

    with Session(engine) as session:
        return ModelResult(computed=computed, pending=count_to_compute(session))


def count_to_compute(session: Session) -> int:
    """How many activities have streams and no numbers from the current formulas."""
    return session.scalars(select(func.count()).select_from(Activity).where(*_pending())).one()


def _pending() -> tuple[ColumnElement[bool], ...]:
    return (
        Activity.deleted_at.is_(None),
        Activity.streams_fetched_at.is_not(None),
        Activity.model_version.is_distinct_from(MODEL_VERSION),
    )


def _compute(session: Session, activity: Activity) -> None:
    """Set one activity's numbers from its streams; clear them when it has no usable power."""
    recording = _trainer_recording(session, activity)
    curve = power_curve(*recording) if recording is not None else {}
    activity.normalized_watts = normalized_power(recording[1]) if recording is not None else None
    activity.load = load(activity.moving_seconds, activity.normalized_watts, activity.intervals_ftp)

    stored = session.scalars(
        select(ActivityCurve).where(
            ActivityCurve.activity_id == activity.id, ActivityCurve.kind == POWER_CURVE
        )
    ).one_or_none()
    if not curve:
        if stored is not None:
            session.delete(stored)
        return
    durations, best_values = list(curve), list(curve.values())
    if stored is None:
        session.add(
            ActivityCurve(
                activity_id=activity.id,
                kind=POWER_CURVE,
                durations=durations,
                best_values=best_values,
            )
        )
    elif (stored.durations, stored.best_values) != (durations, best_values):
        stored.durations = durations
        stored.best_values = best_values


def _trainer_recording(
    session: Session, activity: Activity
) -> tuple[list[float], list[float]] | None:
    """A ride's time and power samples, when the power can be trusted and counted as seconds."""
    # Only measured power is used (decision D3): an estimate is not a measurement.
    if activity.sport != "bike" or not activity.measured_power:
        return None
    channels = {
        row.channel: row.data
        for row in session.scalars(
            select(ActivityStream).where(
                ActivityStream.activity_id == activity.id,
                ActivityStream.channel.in_(["time", "power"]),
            )
        )
    }
    if "time" not in channels or "power" not in channels:
        return None
    # The formulas count samples as seconds. The watch records some activities
    # at uneven steps (spec 7.1), and for those they would be wrong.
    time = decode_samples(channels["time"])
    if not sampled_once_a_second(time):
        return None
    return time, decode_samples(channels["power"])
