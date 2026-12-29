"""How far power over heart rate fell in a ride on the trainer, for its page (spec 8, 16).

It reads stored rows, writes nothing and asks Intervals.icu nothing. The rules, in order:

1. **Whose.** As the recording's (`app.api.recording`): what is not the session's athlete's,
   is gone from Intervals.icu or was never stored is not found, with the same sentence. A
   copy set aside is found.
2. **`none`** for anything but a bike ride on the trainer: the page then says nothing of it.
3. **`not_measured`**, each with its one sentence: the power was not measured; Intervals.icu
   refused the recording; it is not fetched yet, which a changed activity's is again, so the
   old one still stored is not read; there is no recording of its power; there is no heart
   rate; or `app.athlete.decoupling.assess` says why not.
4. **Which stretch.** Of a ride that carried out a planned benchmark
   (`app.api.matched.carried_out`), it is the benchmark's steady hour, where that hour is
   whole on the recording: `app.adaptation.benchmarks.steady_hour`, which Statistics asks
   too, so the two say one number. Of any other ride it is `assess`' own.
5. **`measured`** otherwise. Every number is that function's, rounded here and only here.
   Which way the ratio went, and by how much without a sign, are decided from the rounded
   number, so the page compares nothing.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.benchmarks import steady_hour
from app.adaptation.reads import channels
from app.api.activities import NOT_FOUND, flagged_stretches
from app.api.matched import WORK_UNMEASURED, carried_out
from app.api.recording import NO_RECORDING, REFUSED
from app.athlete.decoupling import Half, NotMeasured, NotMeasuredCase, Steady, assess
from app.athlete.quality import HEART_RATE_FLOOR
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, Athlete
from app.db.session import get_session
from app.methodology.benchmark_rides import is_benchmark
from app.planner.targets import nearest_whole
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/activities", tags=["activities"], dependencies=[Depends(require_session)]
)

# Why it is not measured, beside the recording's own sentences.
NO_MEASURED_POWER = "This ride has no measured power, so its steady work is not measured."
NO_HEART_RATE = "This ride has no heart rate, so its steady work is not measured."
HOLES = "Too much of this ride's recording is missing or flagged to measure its steady work."
TOO_SHORT = "The steady part of this ride is too short to measure."
NOT_STEADY = "The power of this ride was not steady enough to measure."

WHY: dict[NotMeasuredCase, str] = {
    "holes": HOLES,
    "too_short": TOO_SHORT,
    "not_steady": NOT_STEADY,
}

# The stored channels it is worked out from (`app.ingestion.streams.CHANNELS`).
_CHANNELS = ("time", "power", "heart_rate")


@dataclass(frozen=True)
class Recorded:
    """The recording of a ride on the trainer, as `assess` takes it."""

    time: Sequence[float]
    power: Sequence[float]
    heart_rate: Sequence[float]
    # The stretches flagged as a gap or a heart-rate dropout.
    flagged: Sequence[tuple[float, float]]


class SteadyHalf(BaseModel):
    """The means of one half of the steady stretch, in whole numbers."""

    power_watts: int
    heart_rate_bpm: int


class SteadyWork(BaseModel):
    """The steady work of a ride on the trainer. Everything but the state is null for an
    activity that is no such ride, and everything but the sentence for one not measured."""

    state: Literal["measured", "not_measured", "none"]
    # Why it is not measured. Null otherwise.
    sentence: Sentence | None
    # How much power over heart rate fell from the first half to the second, in percent to
    # one decimal: below zero when it rose.
    decoupling_percent: float | None
    # Which way it went, and by how much without a sign. No change is a fall of 0.
    direction: Literal["fell", "rose"] | None
    change_percent: float | None
    # The stretch on the recording's clock, pauses included.
    starts_seconds: int | None
    ends_seconds: int | None
    first: SteadyHalf | None
    second: SteadyHalf | None


@router.get("/{activity_id}/steady", responses={404: {"description": "No such activity is stored"}})
def get_steady_work(
    activity_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> SteadyWork:
    """How far power over heart rate fell from the first half of a steady ride on the trainer
    to the second, or why that is not measured."""
    if athlete is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    found = session.execute(
        select(
            Activity.sport,
            Activity.indoor,
            Activity.measured_power,
            Activity.streams_error,
            Activity.streams_fetched_at,
            Activity.local_date,
        ).where(
            Activity.id == activity_id,
            Activity.athlete_id == athlete.id,
            Activity.deleted_at.is_(None),
        )
    ).one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    ride = recorded(
        session,
        activity_id,
        sport=found.sport,
        indoor=found.indoor,
        measured_power=found.measured_power,
        streams_error=found.streams_error,
        streams_fetched_at=found.streams_fetched_at,
    )
    if ride is None:
        return _without_numbers("none", None)
    if isinstance(ride, str):
        return _without_numbers("not_measured", ride)

    planned = carried_out(
        session,
        athlete,
        activity_id,
        found.local_date,
        today=today_of(athlete, request.app.state.clock()),
    )
    steady = None
    if planned is not None and is_benchmark(planned.template_id):
        steady = steady_hour(
            planned.steps, ride.time, ride.power, ride.heart_rate, flagged=ride.flagged
        )
    if steady is None:
        steady = assess(ride.time, ride.power, ride.heart_rate, flagged=ride.flagged)
    if isinstance(steady, NotMeasured):
        return _without_numbers("not_measured", WHY[steady.case])
    percent = percent_of(steady)
    return SteadyWork(
        state="measured",
        sentence=None,
        decoupling_percent=percent,
        direction="fell" if percent >= 0 else "rose",
        change_percent=abs(percent),
        starts_seconds=nearest_whole(steady.starts_at),
        ends_seconds=nearest_whole(steady.ends_at),
        first=whole(steady.first),
        second=whole(steady.second),
    )


def recorded(
    session: Session,
    activity_id: uuid.UUID,
    *,
    sport: str,
    indoor: bool | None,
    measured_power: bool | None,
    streams_error: str | None,
    streams_fetched_at: datetime | None,
) -> Recorded | str | None:
    """The recording of a ride on the trainer, as its steady work is worked out from it, or
    the sentence of why it cannot be. None for anything but a ride on the trainer.

    What is handed over are the activity's own columns. Its channels are read, in one query,
    only when they are to be used. Statistics asks it of each benchmark ridden
    (`app.api.stats_benchmarks`)."""
    if sport != "bike" or indoor is not True:
        return None
    if measured_power is not True:
        return NO_MEASURED_POWER
    if streams_error is not None:
        return REFUSED
    if streams_fetched_at is None:
        return WORK_UNMEASURED["not_fetched"]

    stored = channels(session, activity_id, _CHANNELS)
    time, power = stored.get("time"), stored.get("power")
    if not time or power is None or len(power) != len(time):
        return NO_RECORDING
    heart_rate = stored.get("heart_rate")
    if (
        heart_rate is None
        or len(heart_rate) != len(time)
        # A missing sample is NaN, which no comparison holds for.
        or not any(beats >= HEART_RATE_FLOOR for beats in heart_rate)
    ):
        return NO_HEART_RATE
    return Recorded(
        time=time,
        power=power,
        heart_rate=heart_rate,
        flagged=[
            (one.start_seconds, one.end_seconds)
            for one in flagged_stretches(session, activity_id)
            if one.kind != "power_spike"
        ],
    )


def percent_of(steady: Steady) -> float:
    """The decoupling to one decimal, below zero when the ratio rose."""
    # Adding 0 makes a small fall below zero that rounds to 0 a plain 0.0.
    return round(steady.decoupling_percent, 1) + 0.0


def _without_numbers(state: Literal["not_measured", "none"], sentence: str | None) -> SteadyWork:
    return SteadyWork(
        state=state,
        sentence=sentence,
        decoupling_percent=None,
        direction=None,
        change_percent=None,
        starts_seconds=None,
        ends_seconds=None,
        first=None,
        second=None,
    )


def whole(half: Half) -> SteadyHalf:
    """The two means in whole numbers."""
    return SteadyHalf(
        power_watts=nearest_whole(half.power), heart_rate_bpm=nearest_whole(half.heart_rate)
    )
