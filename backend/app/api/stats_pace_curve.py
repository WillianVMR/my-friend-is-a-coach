"""The runs' pace curve on the Statistics screen (spec 4.3, 8.3 and 16).

Reads only, and stores nothing. The best efforts are the stored curves of the outdoor runs
that count, over the three periods of the power curve, and the critical speed is read from
the efforts the threshold pace's proposal reads: which runs, which efforts and which fit are
`app.athlete.critical_speed`'s. Which period holds a day is `app.athlete.curve`'s.

The rounding is decided here for a distance, which has one decimal; a pace is whole seconds
per kilometre, worked out from the distance before that rounding. The critical speed is
answered as its pace, never as a speed.
"""

from collections.abc import Iterable
from datetime import date
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.athlete import critical_speed
from app.athlete.critical_speed import WAY, DistanceCurve, RunEffort, curves_for
from app.athlete.curve import windows
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/stats", tags=["statistics"], dependencies=[Depends(require_session)]
)


class PacePoint(BaseModel):
    seconds: int
    # The furthest covered in that time, to one decimal.
    metres: float
    # Whole seconds per kilometre, a half going to the slower.
    pace: int
    # The day of the run that did it.
    day: date


class WindowPaceCurve(BaseModel):
    """The athlete's best pace at each duration over one period, in two forms (spec 8.3)."""

    window: Literal["last_90_days", "previous_90_days", "all_time"]
    # The period's first and last day; neither for all of the history.
    first_day: date | None
    last_day: date | None
    # How many runs both forms are read from.
    runs: int
    # Hill-corrected, the distance the same effort would have covered on the flat. Shortest
    # duration first, up to the longest any run of the period reaches.
    flat: list[PacePoint]
    # As recorded, of the same runs.
    recorded: list[PacePoint]


class FittedPacePoint(BaseModel):
    seconds: int
    # To one decimal.
    metres: float
    pace: int


class CriticalSpeedFit(BaseModel):
    """The fit of the hill-corrected best efforts from 3 to 30 minutes."""

    # The pace of the critical speed, in whole seconds per kilometre, a half going to the slower.
    pace: int
    # The distance above it, in whole metres, a half going up.
    d_prime_metres: int
    # The efforts fitted, shortest first.
    efforts: list[PacePoint]
    # What the fit gives from the shortest of them to the longest.
    fitted: list[FittedPacePoint]


class CriticalSpeedReading(BaseModel):
    """Critical speed read from the efforts the threshold pace's proposal reads (spec 8.3). A
    reading of best efforts: no threshold, and no plan reads it."""

    # The period read: the last 90 days, both days included.
    first_day: date
    last_day: date
    # Null when no fit stands; `no_fit` then has the case and `why` its sentence, both null
    # otherwise.
    fit: CriticalSpeedFit | None
    no_fit: critical_speed.NoFit | None
    why: Sentence | None


class PaceCurve(BaseModel):
    # The day the periods end on: today on the athlete's calendar. Null before the first sync.
    today: date | None
    # The last 90 days, the 90 before them, and all of the history, in that order.
    curves: list[WindowPaceCurve]
    # Over the last 90 days. Null before the first sync.
    critical_speed: CriticalSpeedReading | None
    # Outdoor runs of the last 90 days whose recording is still to fetch or to work out: the
    # next sync may change their curve and the reading.
    waiting: int


@router.get("/pace-curve")
def get_pace_curve(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> PaceCurve:
    """The best pace held for each length of time from 3 to 30 minutes, from the outdoor runs.

    The best of the stored curves over three periods, hill-corrected and as recorded, with
    the critical speed of the last 90 days. It is worked out here because the periods end
    today: a best effort leaves the last 90 days as the days pass, synced or not.
    """
    if athlete is None:
        return PaceCurve(today=None, curves=[], critical_speed=None, waiting=0)

    today = request.app.state.clock().astimezone(ZoneInfo(athlete.timezone)).date()
    last_90_days, before, all_time = windows(today)
    # Of the runs the proposal's way reads, and of no other, whichever the form.
    runs = [
        run
        for run in critical_speed.stored_runs(session, athlete.id, all_time)
        if curves_for(WAY, [run])
    ]
    curves = []
    for window in (last_90_days, before, all_time):
        held = [run for run in runs if window.holds(run.day)]
        curves.append(
            WindowPaceCurve(
                window=window.name,
                first_day=window.first_day,
                last_day=window.last_day,
                runs=len(held),
                flat=_points(critical_speed.best_efforts(curves_for(WAY, held))),
                recorded=_points(
                    critical_speed.best_efforts(
                        DistanceCurve(run.day, run.recorded) for run in held
                    )
                ),
            )
        )
    evidence = critical_speed.evidence(session, athlete.id, today)
    return PaceCurve(
        today=today, curves=curves, critical_speed=_reading(evidence), waiting=evidence.waiting
    )


def _points(efforts: Iterable[RunEffort]) -> list[PacePoint]:
    """The efforts as the answer has them. One that covered no distance has no pace, and is
    left out."""
    points = []
    for one in efforts:
        pace = critical_speed.pace_over(one.metres, one.seconds)
        if pace is not None:
            points.append(
                PacePoint(seconds=one.seconds, metres=round(one.metres, 1), pace=pace, day=one.day)
            )
    return points


def _reading(evidence: critical_speed.Evidence) -> CriticalSpeedReading:
    found = critical_speed.fit_or_why(evidence.efforts)
    if not isinstance(found, critical_speed.Fit):
        return CriticalSpeedReading(
            first_day=evidence.first_day,
            last_day=evidence.last_day,
            fit=None,
            no_fit=found,
            why=critical_speed.NO_FIT_SENTENCES[found],
        )
    return CriticalSpeedReading(
        first_day=evidence.first_day,
        last_day=evidence.last_day,
        fit=CriticalSpeedFit(
            pace=critical_speed.pace_of(found.critical_speed),
            d_prime_metres=found.d_prime_metres,
            efforts=_points(found.efforts),
            fitted=[
                FittedPacePoint(seconds=one.seconds, metres=round(one.metres, 1), pace=one.pace)
                for one in critical_speed.fitted_curve(found)
            ],
        ),
        no_fit=None,
        why=None,
    )
