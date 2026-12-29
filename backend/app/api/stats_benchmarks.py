"""The benchmark rides done, as Statistics compares them (spec 4.3, 16; step B3).

`GET /stats/benchmarks` reads stored rows, writes nothing and asks Intervals.icu nothing. The
rules of a comparison are `app.adaptation.benchmarks`'; what is read, and how:

1. **The benchmarks** are the planned sessions of the benchmark's template that stand, of the
   newest plan of their week, that the matching pairs with an activity. The pair is the
   matching's (`app.adaptation.reads.matches`), so it is the one the session's page names. A
   benchmark not ridden, or ridden with no planned session, is not listed.
2. **Why one is left off the line** is the first of these that holds: it belongs to no series;
   it was not on the trainer; its recording has something the page of the ride says too
   (`app.api.steady.recorded`); then the cases of `app.adaptation.benchmarks.ridden`. What
   was measured is given all the same, wherever the hour was.
3. **The numbers** are rounded by the functions of the page of the ride, and only once
   everything is decided.
4. **Beside each** stand the temperature and the effort of that workout, as their own modules
   give them. Neither is judged.

The recordings are read one after the other, three channels each, and none is kept.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.benchmarks import (
    CUT_SHORT,
    HELD_WITHIN,
    NO_SERIES,
    NOT_ON_THE_TRAINER,
    OTHER_WATTS,
    LeftOffCase,
    ridden,
    series_of,
    steady_hour,
    steady_part,
)
from app.adaptation.reads import matches
from app.api.benchmarks import BenchmarkNamed
from app.api.steady import WHY, percent_of, recorded, whole
from app.athlete import benchmark_series, check_in, conditions
from app.athlete.decoupling import Steady
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, Athlete, Plan, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.db.session import get_session
from app.ingestion.sport import Sport
from app.methodology.benchmark_rides import LoadedBenchmarks
from app.planner.model import PlannedSession
from app.planner.store import session_values
from app.planner.targets import nearest_whole
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/stats", tags=["statistics"], dependencies=[Depends(require_session)]
)

# The fixed sentence of each case the hour itself can have.
_LEFT_OFF: dict[LeftOffCase, str] = {
    "cut_short": CUT_SHORT,
    "holes": WHY["holes"],
    "too_short": WHY["too_short"],
    "not_steady": WHY["not_steady"],
    "other_watts": OTHER_WATTS,
}


@dataclass(frozen=True)
class _Ride:
    """What is read of the activity that carried out a benchmark."""

    id: uuid.UUID
    # The table takes only the four.
    sport: Sport
    local_date: date
    start_time: datetime
    indoor: bool | None
    measured_power: bool | None
    streams_error: str | None
    streams_fetched_at: datetime | None
    dedup_group_id: uuid.UUID | None
    average_temp: float | None
    average_weather_temp: float | None
    average_altitude: float | None


class BenchmarkPoint(BaseModel):
    """A benchmark done."""

    activity_id: uuid.UUID
    session_id: uuid.UUID
    # The activity's day.
    ridden_on: date
    on_the_line: bool
    # Of the steady hour. All three null when it could not be measured.
    steady_heart_rate_bpm: int | None
    # As the page of the ride says it: below zero when power over heart rate rose.
    steady_decoupling_percent: float | None
    held_w: int | None
    # Why it is off the line. Null for one on it.
    left_off: Sentence | None
    # The one temperature shown of the workout, and the effort the athlete rated it.
    temperature_c: int | None
    effort_given: int | None


class BenchmarkSeriesPoints(BaseModel):
    """A series, and the benchmarks done of it, oldest first."""

    id: uuid.UUID
    started_on: date
    # Null while it is open.
    ended_on: date | None
    ftp_w: int
    steady_w: int
    points: list[BenchmarkPoint]


class BenchmarkPoints(BaseModel):
    benchmark: BenchmarkNamed
    # How far from its series' watts a benchmark on the line may have been held.
    held_within_percent: int
    # Newest first.
    series: list[BenchmarkSeriesPoints]
    # The benchmarks done that belong to no series, oldest first.
    no_series: list[BenchmarkPoint]


@router.get("/benchmarks")
def get_benchmark_points(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> BenchmarkPoints:
    """Each benchmark ride done, on the line of its series or with why it is not."""
    loaded: LoadedBenchmarks = request.app.state.benchmarks
    ride = loaded.ride
    answer = BenchmarkPoints(
        benchmark=BenchmarkNamed(id=ride.id, name=ride.name),
        held_within_percent=nearest_whole(HELD_WITHIN * 100),
        series=[],
        no_series=[],
    )
    if athlete is None:
        return answer

    stored = [
        one for one in benchmark_series.series(session, athlete.id) if one.benchmark_id == ride.id
    ]
    by_series: dict[uuid.UUID, list[BenchmarkPoint]] = {one.id: [] for one in stored}
    today = today_of(athlete, request.app.state.clock())
    done = _done(session, athlete, ride.id, today=today)
    beside = _beside(session, athlete, [activity for _, activity in done])
    for row, activity in done:
        (value,) = session_values([row])
        part = steady_part(value)
        series = series_of(part, value.day, stored)
        steady, left_off = _ridden(session, value, part.watts, activity)
        if series is None:
            left_off = NO_SERIES
        means = None if steady is None else whole(steady.whole)
        temperature, effort = beside[activity.id]
        point = BenchmarkPoint(
            activity_id=activity.id,
            session_id=row.id,
            ridden_on=activity.local_date,
            on_the_line=left_off is None,
            steady_heart_rate_bpm=None if means is None else means.heart_rate_bpm,
            steady_decoupling_percent=None if steady is None else percent_of(steady),
            held_w=None if means is None else means.power_watts,
            left_off=left_off,
            temperature_c=temperature,
            effort_given=effort,
        )
        (answer.no_series if series is None else by_series[series.id]).append(point)

    answer.series = [
        BenchmarkSeriesPoints(
            id=one.id,
            started_on=one.started_on,
            ended_on=one.ended_on,
            ftp_w=one.ftp,
            steady_w=one.steady_w,
            points=by_series[one.id],
        )
        for one in stored
    ]
    return answer


def _done(
    session: Session, athlete: Athlete, template_id: str, *, today: date
) -> list[tuple[PlannedSessionRow, _Ride]]:
    """The benchmarks done, each with the activity it is paired with, oldest first.

    The benchmarks planned are read in one query, whatever plan of their week they are of: the
    matching reads the newest alone, so one of an earlier plan is in no pair. It is asked once,
    from the first benchmark's day to the last's, and answers what it answers for each day
    alone."""
    rows = {
        row.id: row
        for row in session.scalars(
            select(PlannedSessionRow)
            .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
            .join(Plan, Plan.id == PlanWeek.plan_id)
            .where(
                Plan.athlete_id == athlete.id,
                PlannedSessionRow.template_id == template_id,
                PlannedSessionRow.stands,
            )
        )
    }
    if not rows:
        return []
    days = [row.local_date for row in rows.values()]
    pairs = {
        one.pair.done_id: rows[one.planned.id]
        for one in matches(session, athlete, min(days), max(days), today=today).sessions
        if one.pair is not None and one.planned.id in rows
    }
    if not pairs:
        return []
    activities = [
        _Ride(**row._mapping)
        for row in session.execute(
            select(
                Activity.id,
                Activity.sport,
                Activity.local_date,
                Activity.start_time,
                Activity.indoor,
                Activity.measured_power,
                Activity.streams_error,
                Activity.streams_fetched_at,
                Activity.dedup_group_id,
                Activity.average_temp,
                Activity.average_weather_temp,
                Activity.average_altitude,
            )
            .where(Activity.id.in_(pairs))
            .order_by(Activity.start_time, Activity.id)
        )
    ]
    return [(pairs[one.id], one) for one in activities]


def _ridden(
    session: Session, planned: PlannedSession, steady_w: int, activity: _Ride
) -> tuple[Steady | None, str | None]:
    """The steady hour of a benchmark as it was ridden, None when it could not be measured,
    and the sentence of why the ride is off the line, None when nothing in it is."""
    recording = recorded(
        session,
        activity.id,
        sport=activity.sport,
        indoor=activity.indoor,
        measured_power=activity.measured_power,
        streams_error=activity.streams_error,
        streams_fetched_at=activity.streams_fetched_at,
    )
    if recording is None:
        return None, NOT_ON_THE_TRAINER
    if isinstance(recording, str):
        return None, recording
    found = ridden(
        steady_hour(
            planned.steps,
            recording.time,
            recording.power,
            recording.heart_rate,
            flagged=recording.flagged,
        ),
        steady_w,
    )
    return found.steady, None if found.left_off is None else _LEFT_OFF[found.left_off]


def _beside(
    session: Session, athlete: Athlete, activities: Sequence[_Ride]
) -> dict[uuid.UUID, tuple[int | None, int | None]]:
    """The temperature and the effort of each activity's workout, by the activity's id. Two
    queries for all of them, and none for none."""
    recordings = [
        check_in.Recording(
            id=one.id, sport=one.sport, day=one.local_date, counts=True, group=one.dedup_group_id
        )
        for one in activities
    ]
    said = conditions.said_of(session, athlete.id, recordings)
    answers = check_in.answers_of(session, athlete.id, recordings)
    lines = conditions.lines_of(athlete)
    beside = {}
    for one in activities:
        answer = answers.get(one.id)
        shown = conditions.conditions_of(
            conditions.Stored(
                average_temp=one.average_temp,
                average_weather_temp=one.average_weather_temp,
                average_altitude=one.average_altitude,
                indoor=one.indoor,
            ),
            said.get(one.id, conditions.NOTHING),
            heat_in_check_in=answer is not None and "heat" in answer.rating.reasons,
            lines=lines,
            sport=one.sport,
        )
        beside[one.id] = (
            shown.temperature_c,
            None if answer is None else answer.rating.effort,
        )
    return beside
