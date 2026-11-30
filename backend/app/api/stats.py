"""What the Statistics screen reads (spec 4.3 and 16).

Reads only. Everything here was computed and stored by the passes that follow a
sync (spec 8.9); a request works nothing out but ramp and the distance between
our value and Intervals.icu's, each the difference between two stored numbers.

The data check gives real values of single days. That is the athlete's own
data shown to the athlete, behind the login, like every other screen. The
command of the same comparison (`app.athlete.check`) stays with counts,
because its output leaves the application (spec 8.8).
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.check import (
    DAILY_POINTS,
    WARM_UP_DAYS,
    count_agreeing_days,
    count_load_sources,
    day_comparisons,
    every_day_agrees,
)
from app.athlete.check import Agreement as Counted
from app.athlete.compute import MODEL_VERSION
from app.athlete.fitness import ALL_SPORTS, ramp
from app.auth.session import require_session
from app.db.models import Athlete, DailyLoad
from app.db.session import get_session

router = APIRouter(
    prefix="/api/v1/stats", tags=["statistics"], dependencies=[Depends(require_session)]
)

# Every sport together, or one of them (spec 8.6).
Series = Literal["all", "bike", "run", "swim", "other"]


class LoadDay(BaseModel):
    day: date
    load: float
    fitness: float
    fatigue: float
    form: float
    # How far fitness moved in the seven days up to this one.
    ramp: float


class LoadSeries(BaseModel):
    """One series of daily load, fitness, fatigue and form (spec 8.6)."""

    sport: Series
    # The series there are: all sports together, and each sport with an activity.
    sports: list[Series]
    # The first and last day of the whole stored series, whatever period was
    # asked for. The last is the day of the last sync, not always today.
    first_day: date | None
    last_day: date | None
    days: list[LoadDay]


@router.get("/load")
def get_load(
    sport: Series = "all",
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    session: Session = Depends(get_session),  # noqa: B008
) -> LoadSeries:
    """Daily load, fitness, fatigue, form and ramp of one series, oldest day first.

    `from` and `to` are days on the athlete's calendar, both included; without
    them the whole series comes back.
    """
    if start is not None and end is not None and start > end:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The period ends before it starts"
        )
    # Version 1 has one athlete (decision D5); it exists after the first sync.
    athlete = session.scalars(select(Athlete)).first()
    if athlete is None:
        return LoadSeries(sport=sport, sports=[], first_day=None, last_day=None, days=[])

    sports = session.scalars(
        select(DailyLoad.sport).where(DailyLoad.athlete_id == athlete.id).distinct()
    ).all()
    rows = session.scalars(
        select(DailyLoad)
        .where(DailyLoad.athlete_id == athlete.id, DailyLoad.sport == sport)
        .order_by(DailyLoad.local_date)
    ).all()
    # Over the whole series, so the first days of a period find the week before them.
    ramps = ramp({row.local_date: row.fitness for row in rows})
    return LoadSeries(
        sport=sport,
        # The same order as the series are built in: all sports first, then by name.
        sports=sorted(sports, key=lambda name: (name != ALL_SPORTS, name)),
        first_day=rows[0].local_date if rows else None,
        last_day=rows[-1].local_date if rows else None,
        days=[
            LoadDay(
                day=row.local_date,
                load=row.load,
                fitness=row.fitness,
                fatigue=row.fatigue,
                form=row.form,
                ramp=ramps[row.local_date],
            )
            for row in rows
            if (start is None or row.local_date >= start) and (end is None or row.local_date <= end)
        ],
    )


class Agreement(BaseModel):
    """How many of the things compared are within tolerance, and whether that is enough."""

    compared: int
    agreeing: int
    met: bool


class LoadSources(BaseModel):
    """Of the activities behind the daily series, how many bring a load of ours.

    The others bring Intervals.icu's own, until their sport has a model (spec 8.9).
    """

    ours: int
    total: int


class DayCheck(BaseModel):
    day: date
    # The first days of both series say little: shown, not counted.
    in_warm_up: bool
    fitness: float
    intervals_fitness: float
    # Ours minus theirs.
    fitness_difference: float
    fitness_agrees: bool
    fatigue: float
    intervals_fatigue: float
    fatigue_difference: float
    fatigue_agrees: bool


class DailyCheck(BaseModel):
    """Fitness and fatigue of all sports together against Intervals.icu's daily values."""

    # How far apart a day's two values may be, and how many days are left out first.
    tolerance: float
    warm_up_days: int
    fitness: Agreement
    fatigue: Agreement
    # Every day Intervals.icu gave values for, oldest first.
    days: list[DayCheck]


class DataCheck(BaseModel):
    """Our numbers next to Intervals.icu's (spec 8.8)."""

    # The version of the formulas the numbers come from.
    model_version: int
    load_sources: LoadSources
    daily: DailyCheck


@router.get("/data-check")
def get_data_check(session: Session = Depends(get_session)) -> DataCheck:  # noqa: B008
    """Our fitness and fatigue next to Intervals.icu's, day by day, and how many days agree."""
    days = day_comparisons(session)
    fitness, fatigue = count_agreeing_days(days)
    ours, total = count_load_sources(session)
    return DataCheck(
        model_version=MODEL_VERSION,
        load_sources=LoadSources(ours=ours, total=total),
        daily=DailyCheck(
            tolerance=DAILY_POINTS,
            warm_up_days=WARM_UP_DAYS,
            fitness=_every_day(fitness),
            fatigue=_every_day(fatigue),
            days=[
                DayCheck(
                    day=day.day,
                    in_warm_up=day.in_warm_up,
                    fitness=day.fitness,
                    intervals_fitness=day.intervals_fitness,
                    fitness_difference=day.fitness_difference,
                    fitness_agrees=day.fitness_agrees,
                    fatigue=day.fatigue,
                    intervals_fatigue=day.intervals_fatigue,
                    fatigue_difference=day.fatigue_difference,
                    fatigue_agrees=day.fatigue_agrees,
                )
                for day in days
            ],
        ),
    )


def _every_day(counted: Counted) -> Agreement:
    return Agreement(
        compared=counted.compared, agreeing=counted.agreeing, met=every_day_agrees(counted)
    )
