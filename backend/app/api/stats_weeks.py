"""What the Statistics screen reads by week (spec 4.3 and 16).

Reads only, and stores nothing: a week's sums follow at once from stored numbers
(spec 8.9). The answer is whole weeks, the ones that end with the week holding the
athlete's today, oldest first; the frontend never works out a week. Each week also
says its four weeks, itself and the three before it, so three weeks more than those
answered are read.
"""

from datetime import date, datetime
from typing import Annotated, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.load import Source, load_brought
from app.athlete.volume import FOUR, Done, Sport, by_week, four_weeks, sports_present
from app.athlete.week import duration, weeks_ending
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, Athlete
from app.db.session import get_session
from app.planner.store import planned_totals

router = APIRouter(
    prefix="/api/v1/stats", tags=["statistics"], dependencies=[Depends(require_session)]
)

# How many weeks are answered unless asked otherwise, and at most.
DEFAULT_WEEKS = 12
MAX_WEEKS = 52

Weeks = Annotated[int, Query(ge=1, le=MAX_WEEKS)]


class SportAmount(BaseModel):
    """What one sport adds up to in a week, from its activities that count."""

    sport: Sport
    activities: int
    seconds: int
    load: float


class PlannedAmount(BaseModel):
    """What a generated week's sessions that stand add up to."""

    sessions: int
    seconds: int
    load: float


class SportAverage(BaseModel):
    sport: Sport
    seconds: int
    load: float


class FourWeekVolume(BaseModel):
    """The average per week of a week and the three before it."""

    seconds: int
    load: float
    # The answer's `sports`, in that order, zeros included.
    by_sport: list[SportAverage]


class VolumeWeek(BaseModel):
    first_day: date
    last_day: date
    # The week that holds today.
    under_way: bool
    # The Calendar's sums of the same week.
    activities: int
    seconds: int
    load: float
    # The answer's `sports`, in that order, zeros included.
    by_sport: list[SportAmount]
    # Null for a week no plan generated.
    planned: PlannedAmount | None
    four_weeks: FourWeekVolume


class Volume(BaseModel):
    # Today on the athlete's calendar. Null before the first sync.
    today: date | None
    # The sports with an activity in any week read, those before the first week
    # answered included.
    sports: list[Sport]
    # Oldest first.
    weeks: list[VolumeWeek]


@router.get("/volume")
def get_volume(
    request: Request,
    weeks: Weeks = DEFAULT_WEEKS,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Volume:
    """The hours and the load of each week by sport, beside what was planned."""
    return read_volume(session, athlete, weeks, now=request.app.state.clock())


def read_volume(session: Session, athlete: Athlete | None, weeks: int, *, now: datetime) -> Volume:
    """The `weeks` weeks that end with the one holding `now`, as `GET /stats/volume` answers."""
    if athlete is None:
        return Volume(today=None, sports=[], weeks=[])

    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    read = weeks_ending(today, weeks + FOUR - 1)
    volumes = by_week(read, _done(session, athlete, read[0].first_day, read[-1].last_day))
    sports = sports_present(volumes)
    first = FOUR - 1
    planned = planned_totals(session, athlete.id, read[first].first_day, read[-1].first_day)

    answered = []
    for index in range(first, len(volumes)):
        volume = volumes[index]
        four = four_weeks(volumes, index)
        total = planned.get(volume.week.first_day)
        answered.append(
            VolumeWeek(
                first_day=volume.week.first_day,
                last_day=volume.week.last_day,
                under_way=volume.week.first_day <= today <= volume.week.last_day,
                activities=volume.total.activities,
                seconds=volume.total.seconds,
                load=volume.total.load,
                by_sport=[
                    SportAmount(
                        sport=sport,
                        activities=volume.by_sport[sport].activities,
                        seconds=volume.by_sport[sport].seconds,
                        load=volume.by_sport[sport].load,
                    )
                    for sport in sports
                ],
                planned=None
                if total is None
                else PlannedAmount(sessions=total.sessions, seconds=total.seconds, load=total.load),
                four_weeks=FourWeekVolume(
                    seconds=four.total.seconds,
                    load=four.total.load,
                    by_sport=[
                        SportAverage(
                            sport=sport,
                            seconds=four.by_sport[sport].seconds,
                            load=four.by_sport[sport].load,
                        )
                        for sport in sports
                    ],
                ),
            )
        )
    return Volume(today=today, sports=sports, weeks=answered)


def _done(session: Session, athlete: Athlete, first_day: date, last_day: date) -> list[Done]:
    """The activities that count, of every sport, from `first_day` to `last_day`.

    A few columns, not the rows: an activity's stored payload is large.
    """
    rows = session.execute(
        select(
            Activity.local_date,
            Activity.sport,
            Activity.moving_seconds,
            Activity.elapsed_seconds,
            Activity.load,
            Activity.model_version,
            Activity.intervals_load,
            Activity.load_pace_source,
            Activity.load_hr_source,
        ).where(
            Activity.athlete_id == athlete.id,
            Activity.counts,
            Activity.local_date.between(first_day, last_day),
        )
    )
    return [
        Done(
            day=row.local_date,
            sport=row.sport,
            seconds=duration(
                moving_seconds=row.moving_seconds, elapsed_seconds=row.elapsed_seconds
            ),
            brought=load_brought(
                sport=row.sport,
                ours=row.load,
                model_version=row.model_version,
                intervals=row.intervals_load,
                # The table takes only the two words.
                pace_source=cast(Source | None, row.load_pace_source),
                hr_source=cast(Source | None, row.load_hr_source),
            ),
        )
        for row in rows
    ]
