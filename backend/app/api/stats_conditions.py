"""The log of workouts marked hot or at altitude on the Statistics screen (spec 4.3 and 16).

Reads only, and stores nothing. A mark is decided by `app.athlete.conditions` and read through
`app.api.marked`, as the other sections read it. It is a record: no number of the training
reads it, and nothing is advised by it.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.marked import marked_workouts
from app.api.stats_weeks import DEFAULT_WEEKS, Weeks
from app.athlete.conditions import Mark, MarkedBy, TemperatureSource
from app.athlete.conditions_log import (
    CONDITIONS_NOTE,
    LONG_DAYS,
    SHORT_DAYS,
    Workout,
    count_ending,
)
from app.athlete.week import weeks_ending
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session
from app.ingestion.sport import Sport
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/stats", tags=["statistics"], dependencies=[Depends(require_session)]
)


class MarkedCount(BaseModel):
    """The workouts with the mark in the last 14 and the last 28 days, today included."""

    days_14: int
    days_28: int


class LoggedMark(BaseModel):
    marked: bool
    # What put it there: the athlete's hand, heat in the check-in, or the athlete's number.
    # Null when it is not marked.
    by: MarkedBy | None


class MarkedSession(BaseModel):
    """A workout that counts and has at least one mark."""

    activity_id: uuid.UUID
    # The day on the athlete's calendar.
    day: date
    # The instant, as a card of the Calendar gives it.
    start: datetime
    sport: Sport
    # Intervals.icu's finer name: VirtualRide, OpenWaterSwim, WeightTraining, ...
    type: str
    name: str | None
    hot: LoggedMark
    at_altitude: LoggedMark
    # As the workout's own page shows them, with whose the temperature is.
    temperature_c: int | None
    temperature_source: TemperatureSource | None
    altitude_m: int | None


class ConditionsLog(BaseModel):
    # Today on the athlete's calendar. Null before the first sync.
    today: date | None
    # The athlete's two numbers, as the profile holds them.
    hot_from_c: int | None
    altitude_from_m: int | None
    # Said wherever the log is shown.
    note: Sentence
    # Whatever weeks were asked for.
    hot: MarkedCount
    at_altitude: MarkedCount
    # Of the weeks asked for, newest first.
    sessions: list[MarkedSession]


@router.get("/conditions")
def get_conditions_log(
    request: Request,
    weeks: Weeks = DEFAULT_WEEKS,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> ConditionsLog:
    """The workouts marked hot or at altitude, and how many there were lately."""
    return read_conditions_log(session, athlete, weeks, now=request.app.state.clock())


def read_conditions_log(
    session: Session, athlete: Athlete | None, weeks: int, *, now: datetime
) -> ConditionsLog:
    """The `weeks` weeks that end with the one holding `now`, as `GET /stats/conditions` answers."""
    if athlete is None:
        none = MarkedCount(days_14=0, days_28=0)
        return ConditionsLog(
            today=None,
            hot_from_c=None,
            altitude_from_m=None,
            note=CONDITIONS_NOTE,
            hot=none,
            at_altitude=none,
            sessions=[],
        )

    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    answered = weeks_ending(today, weeks)
    first_day = answered[0].first_day
    # Once, for the longer of the weeks answered and the days counted.
    marked = marked_workouts(
        session,
        athlete,
        min(first_day, today - timedelta(days=LONG_DAYS - 1)),
        answered[-1].last_day,
    )
    short = count_ending(marked, today, SHORT_DAYS)
    long = count_ending(marked, today, LONG_DAYS)
    return ConditionsLog(
        today=today,
        hot_from_c=athlete.hot_from_c,
        altitude_from_m=athlete.altitude_from_m,
        note=CONDITIONS_NOTE,
        hot=MarkedCount(days_14=short.hot, days_28=long.hot),
        at_altitude=MarkedCount(days_14=short.at_altitude, days_28=long.at_altitude),
        sessions=[_session(one) for one in marked if one.day >= first_day],
    )


def _session(one: Workout) -> MarkedSession:
    shown = one.conditions
    return MarkedSession(
        activity_id=one.activity_id,
        day=one.day,
        # The same instant whatever time zone the database session answers in.
        start=one.start.astimezone(UTC),
        sport=one.sport,
        type=one.type,
        name=one.name,
        hot=_mark(shown.hot),
        at_altitude=_mark(shown.at_altitude),
        temperature_c=shown.temperature_c,
        temperature_source=shown.temperature_source,
        altitude_m=shown.altitude_m,
    )


def _mark(mark: Mark) -> LoggedMark:
    return LoggedMark(marked=mark.marked, by=mark.by)
