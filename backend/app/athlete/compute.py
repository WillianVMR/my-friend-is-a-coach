"""Compute our own numbers for the activities that still lack them (spec 7.4, 8.2 and 8.5).

Normalized power and the power curve of a ride come from its stored streams,
and so do the flags of the stream checks and the time at each heart rate, for
every activity that has streams, whatever its sport, and the grade factor of a
run outdoors (`app.athlete.grade`) and its best efforts as recorded and
flat-equivalent (`app.athlete.run_curve`). A ride with measured power gets its
time at each power, and a run its time at each speed (`app.athlete.zone_time`).
Like the streams themselves (`app.ingestion.streams`), they are worked out one
activity at a time, each in its own transaction, in batches bounded in number
and in time, because the host may cut a long request.

The load is not set here. It follows from numbers already stored, normalized
power, moving time and the FTP of the ride's day, or the time at each heart
rate and the heart rates of the day, and is rebuilt whole after every batch
(`app.athlete.activity_load`).

What is left to do is read from the activities: one whose streams were read
and whose `model_version` is not the current one. So nothing else has to
remember where a batch stopped, and raising MODEL_VERSION is all it takes to
have every activity computed again with new formulas.
"""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import ColumnElement, Engine, func, select
from sqlalchemy.orm import Session

from app.athlete.grade import DESCENTS, WINDOW_M, cost_ratios, grade_factor
from app.athlete.heart import time_at_heart_rate
from app.athlete.power import normalized_power, power_curve, sampled_once_a_second
from app.athlete.quality import Flag, flags_of, without_spikes
from app.athlete.run_curve import RunEfforts, run_efforts
from app.athlete.zone_time import (
    POWER_WINDOW_SECONDS,
    SPEED_WINDOW_SECONDS,
    time_at_power,
    time_at_speed,
)
from app.db.locks import try_lock, wait_for_lock
from app.db.models import Activity, ActivityCurve, ActivityFlag, ActivityStream
from app.ingestion.encoding import decode_samples, encode_hr_time, encode_samples

# Raise this whenever normalized power, the power curve (`app.athlete.power`),
# a check in `app.athlete.quality`, the time at each heart rate
# (`app.athlete.heart.time_at_heart_rate`), the grade factor
# (`app.athlete.grade`), a run's best efforts (`app.athlete.run_curve`) or the
# time at each power or at each speed (`app.athlete.zone_time`, its two windows
# included) changes what it returns: those come from the streams, and every
# activity is computed again. A change to the load
# formula needs nothing of the kind: the loads rebuild after the next batch
# (`app.athlete.activity_load`) brings every stored load in line.
#
# 2: the stream checks of spec 7.4. Every activity with streams gets its flags,
#    and a power spike counts as no power in the curve.
# 3: the time at each heart rate (`app.athlete.heart`). Every activity with a
#    heart-rate stream gets it, whatever its sport.
# 4: the grade factor of a run (`app.athlete.grade`). Every run that is not
#    indoor and has a time, a distance and an altitude stream gets it.
# 5: the grade factor over the window the measurement settled, 100 m in place of
#    50 m (`app.athlete.grade.WINDOW_M`); step A1 of stage 5.
# 6: a run's best efforts from 3 to 30 minutes (`app.athlete.run_curve`), as
#    recorded and flat-equivalent; step A2 of stage 5. Every run that is not
#    indoor and has a time and a distance stream gets them, the second with an
#    altitude profile too.
# 7: the time at each power and at each speed (`app.athlete.zone_time`). Every
#    ride with measured power and every run with a speed stream gets its own.
MODEL_VERSION = 7

BATCH_ACTIVITIES = 200
BATCH_SECONDS = 8.0

POWER_CURVE = "power"
# A run's best distances in metres by duration, as recorded and flat-equivalent.
RUN_CURVE = "run_distance"
RUN_FLAT_CURVE = "run_distance_flat"

# The channels the pass reads: for the numbers, and for the checks.
_CHANNELS = ("time", "power", "heart_rate", "distance", "altitude", "speed")

_LOCK_NAME = "athlete-model"


@dataclass(frozen=True)
class ModelResult:
    # Activities looked at, including those with nothing to compute from.
    computed: int = 0
    # Activities still waiting after this batch.
    pending: int = 0


class ModelAlreadyRunning(Exception):
    """Another batch is computing for the same athlete."""


def compute_missing(
    engine: Engine,
    athlete_id: uuid.UUID | None,
    *,
    max_activities: int = BATCH_ACTIVITIES,
    max_seconds: float = BATCH_SECONDS,
    monotonic: Callable[[], float] = time.monotonic,
) -> ModelResult:
    """Compute one athlete's numbers, newest activity first, until the batch is full or none is
    left. None, before the first sync made an athlete, has nothing to compute."""
    started = monotonic()
    computed = 0
    while computed < max_activities:
        # At least one activity per batch, however slow the first one was.
        if computed > 0 and monotonic() - started >= max_seconds:
            break
        with Session(engine) as session, session.begin():
            if not try_lock(session, _LOCK_NAME, athlete_id):
                raise ModelAlreadyRunning
            activity = session.scalars(
                select(Activity)
                .where(Activity.athlete_id == athlete_id, *to_compute())
                .order_by(Activity.start_time.desc(), Activity.id.desc())
                .limit(1)
            ).one_or_none()
            if activity is None:
                break
            _compute(session, activity)
            activity.model_version = MODEL_VERSION
            computed += 1

    with Session(engine) as session:
        return ModelResult(computed=computed, pending=count_to_compute(session, athlete_id))


def wait_for_the_numbers(session: Session, athlete_id: uuid.UUID) -> None:
    """Wait for the activity whose numbers are being worked out, and hold the next one back.

    Until the session's transaction ends. Whatever removes an activity does this first: gone
    between its reading and its writing, the pass would fail.
    """
    wait_for_lock(session, _LOCK_NAME, athlete_id)


def count_to_compute(session: Session, athlete_id: uuid.UUID | None) -> int:
    """How many of the athlete's activities have streams and no numbers from the current
    formulas."""
    return session.scalars(
        select(func.count())
        .select_from(Activity)
        .where(Activity.athlete_id == athlete_id, *to_compute())
    ).one()


def to_compute() -> tuple[ColumnElement[bool], ...]:
    """Still to compute, of whichever athlete: streams read, and no numbers from the
    current formulas."""
    return (
        Activity.deleted_at.is_(None),
        Activity.streams_fetched_at.is_not(None),
        Activity.model_version.is_distinct_from(MODEL_VERSION),
    )


def _compute(session: Session, activity: Activity) -> None:
    """Set one activity's flags and numbers from its streams.

    Every activity gets its flags, and its time at each heart rate when it has
    a heart-rate stream, and a run outdoors its grade factor. A ride with
    measured power gets its time at each power, and a run its time at each
    speed, which the time in the zones is read from. The power
    numbers, normalized power and the curve, are a trainer ride's; on any
    other activity they are cleared. The load follows from them at the loads
    rebuild; it does not read the grade factor yet. A run outdoors gets its best
    efforts, which no load reads.
    """
    channels = _channels(session, activity)
    _store_flags(session, activity, _flags(activity, channels))
    hr_time = _hr_time(channels)
    if activity.hr_time != hr_time:
        activity.hr_time = hr_time
    power_time = _power_time(activity, channels)
    if activity.power_time != power_time:
        activity.power_time = power_time
    speed_time = _speed_time(activity, channels)
    if activity.speed_time != speed_time:
        activity.speed_time = speed_time
    factor = _grade_factor(activity, channels)
    if activity.grade_factor != factor:
        activity.grade_factor = factor

    recording = _trainer_recording(activity, channels)
    if recording is None:
        curve: dict[int, float] = {}
        activity.normalized_watts = None
    else:
        time, power = recording
        # A spike leaves the curve, where it counts as no power (spec 7.4).
        # Normalized power, and so the load, keep the samples as they were
        # recorded.
        curve = power_curve(time, without_spikes(power))
        activity.normalized_watts = normalized_power(power)
    _store_curve(session, activity, POWER_CURVE, curve)

    efforts = _run_efforts(activity, channels)
    _store_curve(session, activity, RUN_CURVE, efforts.recorded if efforts else {})
    _store_curve(
        session, activity, RUN_FLAT_CURVE, efforts.flat if efforts and efforts.flat else {}
    )


def _store_curve(session: Session, activity: Activity, kind: str, curve: dict[int, float]) -> None:
    """Make the activity's stored curve of `kind` this one, writing only what differs."""
    stored = session.scalars(
        select(ActivityCurve).where(
            ActivityCurve.activity_id == activity.id, ActivityCurve.kind == kind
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
                kind=kind,
                durations=durations,
                best_values=best_values,
            )
        )
    elif (stored.durations, stored.best_values) != (durations, best_values):
        stored.durations = durations
        stored.best_values = best_values


def _channels(session: Session, activity: Activity) -> dict[str, list[float]]:
    """The stored samples of the channels the pass reads, by channel."""
    return {
        row.channel: decode_samples(row.data)
        for row in session.scalars(
            select(ActivityStream).where(
                ActivityStream.activity_id == activity.id,
                ActivityStream.channel.in_(_CHANNELS),
            )
        )
    }


def _hr_time(channels: dict[str, list[float]]) -> bytes | None:
    """The packed time at each heart rate, or None without a time and a heart-rate stream."""
    if "time" not in channels or "heart_rate" not in channels:
        return None
    return encode_hr_time(
        time_at_heart_rate(channels["time"], channels["heart_rate"], channels.get("distance"))
    )


def _power_time(activity: Activity, channels: dict[str, list[float]]) -> bytes | None:
    """The packed time at each power of a ride with measured power, or None for anything else.

    At any recording rate: the time counts seconds of the clock, where normalized power
    counts samples.
    """
    # Only measured power is used (decision D3).
    if activity.sport != "bike" or not activity.measured_power:
        return None
    if "time" not in channels or "power" not in channels:
        return None
    return encode_samples(
        time_at_power(
            channels["time"],
            channels["power"],
            channels.get("distance"),
            window_seconds=POWER_WINDOW_SECONDS,
        )
    )


def _speed_time(activity: Activity, channels: dict[str, list[float]]) -> bytes | None:
    """The packed time at each speed of a run, or None for anything else.

    Outdoors each speed is worth what its slope costs, where that is known; indoors, or
    without an altitude profile, it is as recorded. A run whose `indoor` is not known counts
    as outdoors, as for the grade factor.
    """
    if activity.sport != "run" or "time" not in channels or "speed" not in channels:
        return None
    ratios = None
    if not activity.indoor and "distance" in channels and "altitude" in channels:
        ratios = cost_ratios(
            channels["time"],
            channels["distance"],
            channels["altitude"],
            descents=DESCENTS,
            window_m=WINDOW_M,
        )
    return encode_samples(
        time_at_speed(
            channels["time"],
            channels["speed"],
            channels.get("distance"),
            ratios=ratios,
            window_seconds=SPEED_WINDOW_SECONDS,
        )
    )


def _grade_factor(activity: Activity, channels: dict[str, list[float]]) -> float | None:
    """A run's grade factor, or None for another sport, a run indoors or one without the streams.

    A run whose `indoor` is not known counts as outdoors: a treadmill run has
    no altitude to read anyway.
    """
    if activity.sport != "run" or activity.indoor:
        return None
    if not all(channel in channels for channel in ("time", "distance", "altitude")):
        return None
    return grade_factor(
        channels["time"],
        channels["distance"],
        channels["altitude"],
        descents=DESCENTS,
        window_m=WINDOW_M,
    )


def _run_efforts(activity: Activity, channels: dict[str, list[float]]) -> RunEfforts | None:
    """A run's best efforts, or None for another sport, a run indoors, one without a
    time and a distance stream, or a recording `app.athlete.run_curve` refuses.

    A run whose `indoor` is not known counts as outdoors, as for the grade factor.
    """
    if activity.sport != "run" or activity.indoor:
        return None
    if "time" not in channels or "distance" not in channels:
        return None
    found = run_efforts(channels["time"], channels["distance"], channels.get("altitude"))
    return found if isinstance(found, RunEfforts) else None


def _flags(activity: Activity, channels: dict[str, list[float]]) -> list[Flag]:
    """What the stream checks find in one recording (spec 7.4)."""
    time = channels.get("time")
    if time is None:
        return []
    return flags_of(
        time,
        # Only measured power is checked, as only measured power is used
        # (decision D3): an estimate has no sensor to go wrong.
        power=channels.get("power") if activity.measured_power else None,
        heart_rate=channels.get("heart_rate"),
        distance=channels.get("distance"),
    )


def _store_flags(session: Session, activity: Activity, flags: list[Flag]) -> None:
    """Make the stored flags of one activity those found now, writing only what differs."""
    stored = {
        (row.kind, row.start_seconds, row.end_seconds): row
        for row in session.scalars(
            select(ActivityFlag).where(ActivityFlag.activity_id == activity.id)
        )
    }
    found = {(flag.kind, flag.start, flag.end) for flag in flags}
    gone = [row for stretch, row in stored.items() if stretch not in found]
    for row in gone:
        session.delete(row)
    if gone:
        # Before anything is added: a flag whose stretch changed keeps its
        # kind and its start, which no two flags of an activity may share.
        session.flush()
    for kind, start, end in sorted(found - set(stored)):
        session.add(
            ActivityFlag(activity_id=activity.id, kind=kind, start_seconds=start, end_seconds=end)
        )


def _trainer_recording(
    activity: Activity, channels: dict[str, list[float]]
) -> tuple[list[float], list[float]] | None:
    """A ride's time and power samples, when the power can be trusted and counted as seconds."""
    # Only measured power is used (decision D3): an estimate is not a measurement.
    if activity.sport != "bike" or not activity.measured_power:
        return None
    if "time" not in channels or "power" not in channels:
        return None
    # The formulas count samples as seconds. The watch records some activities
    # at uneven steps (spec 7.1), and for those they would be wrong.
    time = channels["time"]
    if not sampled_once_a_second(time):
        return None
    return time, channels["power"]
