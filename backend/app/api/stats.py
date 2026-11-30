"""What the Statistics screen reads (spec 4.3 and 16).

Reads only. Everything here was computed and stored by the passes that follow a
sync (spec 8.9); a request works nothing out but ramp, which is the difference
between two stored days.
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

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
