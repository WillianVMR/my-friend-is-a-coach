"""When the athlete can train: the weekly template, the limits, the single days (spec 3, 16).

Save replaces the whole week, so the week is sent whole. A single day of the
calendar may have windows of its own in place of the template's: an override,
set, replaced and given back to the template one day at a time. The rules, and the
order the refusals come in, are `app.athlete.availability`'s; here they become
answers. What the screen cannot send at all (a week without each of its seven
days once, a time not written "HH:MM", a sport unknown or named twice, more
than two sessions a day) is the framework's own 422.
"""

import datetime as dt
from collections.abc import Mapping, Sequence
from typing import Annotated, Literal, Self, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, StringConstraints, field_validator, model_validator
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.goals import Range
from app.api.intervals import athlete_id_of
from app.athlete import availability as rules
from app.athlete.inputs import Refused
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session

router = APIRouter(prefix="/api/v1", tags=["availability"], dependencies=[Depends(require_session)])

# Hours from 00 to 23 and minutes from 00 to 59, two ASCII digits each, so the
# latest a window can end is 23:59. Only the digits 0 to 9: \d takes the
# digits of every script.
ClockTime = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class Window(BaseModel):
    """A stretch of a day when the athlete can train, on their own clock."""

    start: ClockTime
    end: ClockTime
    # The sports that fit, answered in the order bike, run, swim. Null: any sport.
    sports: list[rules.Sport] | None

    @field_validator("sports")
    @classmethod
    def _each_sport_once(cls, sports: list[rules.Sport] | None) -> list[rules.Sport] | None:
        if sports is not None and len(set(sports)) != len(sports):
            raise ValueError("each sport is named at most once")
        return sports


class Day(BaseModel):
    day: rules.Weekday
    # Ordered by start in an answer.
    windows: list[Window]


class AvailabilityBounds(BaseModel):
    """What may be sent at all. Outside them the week is refused with a fixed sentence."""

    weekly_hours_max: Range
    window_minutes_min: int
    windows_per_day_max: int


class Availability(BaseModel):
    # The athlete's time zone, whose clock the windows are on. Null before
    # there is an athlete.
    timezone: str | None
    # Always the seven days, Monday first.
    week: list[Day]
    max_sessions_per_day: Literal[1, 2]
    # In half hours. Null: the windows are the limit.
    weekly_hours_max: float | None
    # The lengths of the template's windows added up.
    windows_seconds: int
    bounds: AvailabilityBounds


class AvailabilitySent(BaseModel):
    """The whole week and its limits, as Save sends them."""

    # Each of the seven days once, in any order.
    week: list[Day]
    max_sessions_per_day: Literal[1, 2]
    # Not a number and the infinities reach the rule, which refuses them with
    # its sentence: the framework's own answer would repeat them, and cannot.
    weekly_hours_max: float | None

    @model_validator(mode="after")
    def _each_day_once(self) -> Self:
        if sorted(day.day for day in self.week) != sorted(rules.WEEKDAYS):
            raise ValueError("the week lists each of its seven days once")
        return self


class Override(BaseModel):
    """One day of the calendar with windows of its own, in place of the template's."""

    date: dt.date
    # Ordered by start. Empty: the athlete cannot train that day.
    windows: list[Window]


class Overrides(BaseModel):
    # Today on the athlete's calendar: the first day that may be set. Null
    # before there is an athlete.
    today: dt.date | None
    # The latest day that may be set. Null before there is an athlete.
    last_day: dt.date | None
    # From today on, oldest first. The ones whose day has passed stay stored
    # and are not listed.
    overrides: list[Override]


class OverrideSent(BaseModel):
    """The windows of one day. An empty list: the athlete cannot train that day."""

    windows: list[Window]


BOUNDS = AvailabilityBounds(
    weekly_hours_max=Range(min=rules.WEEKLY_HOURS_MIN, max=rules.WEEKLY_HOURS_MAX),
    window_minutes_min=rules.WINDOW_MINUTES_MIN,
    windows_per_day_max=rules.WINDOWS_PER_DAY_MAX,
)

_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {"description": "There is no athlete yet"},
    422: {"description": "What was sent cannot be a week; the sentence says why"},
}


@router.get("/availability")
def get_availability(
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Availability:
    """The weekly template and the limits. Writes nothing."""
    return _availability(session, athlete)


@router.put("/availability", responses=_REFUSALS)
def save_availability(said: AvailabilitySent, request: Request) -> Availability:
    """Replace the week and its limits. Answers with them as they then stand.

    Only what differs is written, so the same week twice writes nothing.
    """
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                rules.save_week(
                    session,
                    athlete,
                    {day.day: [_window(one) for one in day.windows] for day in said.week},
                    max_sessions_per_day=said.max_sessions_per_day,
                    weekly_hours_max=said.weekly_hours_max,
                )
            except Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        return _availability(session, athlete)


_OVERRIDE_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {"description": "There is no athlete yet"},
    422: {"description": "The day cannot be changed, or the windows cannot be a day's"},
}


@router.get("/availability/overrides")
def get_overrides(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Overrides:
    """The single days set from today on. Writes nothing."""
    return _overrides(session, athlete, request.app.state.clock())


@router.put("/availability/overrides/{date}", responses=_OVERRIDE_REFUSALS)
def set_override(date: dt.date, said: OverrideSent, request: Request) -> Overrides:
    """Set the windows of one day, replacing what it had. Answers with the days as they then stand.

    The same windows twice write nothing.
    """
    now = request.app.state.clock()
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                rules.set_override(
                    session,
                    athlete,
                    date,
                    [_window(one) for one in said.windows],
                    today=today_of(athlete, now),
                )
            except Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        return _overrides(session, athlete, now)


@router.delete("/availability/overrides/{date}", responses=_OVERRIDE_REFUSALS)
def clear_override(date: dt.date, request: Request) -> Overrides:
    """Give one day back to the weekly template. Answers with the days as they then stand.

    A day without an override changes nothing, so this is safe to send twice.
    """
    now = request.app.state.clock()
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                rules.clear_override(session, athlete, date, today=today_of(athlete, now))
            except Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        return _overrides(session, athlete, now)


def _overrides(session: Session, athlete: Athlete | None, now: dt.datetime) -> Overrides:
    if athlete is None:
        return Overrides(today=None, last_day=None, overrides=[])
    today = today_of(athlete, now)
    return Overrides(
        today=today,
        last_day=rules.override_last_day(today),
        overrides=[
            # Read back through the model windows are sent with, so a stored
            # list answers in no other shape.
            Override(date=one.day, windows=_answered(one.windows))
            for one in rules.overrides_from(session, athlete.id, today)
        ],
    )


def _window(one: Window) -> rules.Window:
    return rules.Window(
        start=rules.clock_time(one.start),
        end=rules.clock_time(one.end),
        sports=tuple(one.sports) if one.sports is not None else None,
    )


def _answered(windows: Sequence[rules.Window]) -> list[Window]:
    return [
        Window(
            start=rules.clock_text(one.start),
            end=rules.clock_text(one.end),
            # Ordered bike, run, swim; the table takes no other sport.
            sports=cast(list[rules.Sport], list(one.sports)) if one.sports is not None else None,
        )
        for one in rules.by_start(windows)
    ]


def _week(week: Mapping[rules.Weekday, Sequence[rules.Window]]) -> list[Day]:
    return [Day(day=day, windows=_answered(week.get(day, []))) for day in rules.WEEKDAYS]


def _availability(session: Session, athlete: Athlete | None) -> Availability:
    if athlete is None:
        return Availability(
            timezone=None,
            week=_week({}),
            max_sessions_per_day=2,
            weekly_hours_max=None,
            windows_seconds=0,
            bounds=BOUNDS,
        )
    week = rules.stored_week(session, athlete.id)
    limits = rules.stored_limits(session, athlete.id)
    return Availability(
        timezone=athlete.timezone,
        week=_week(week),
        # The table takes only 1 and 2.
        max_sessions_per_day=1 if limits.max_sessions_per_day == 1 else 2,
        weekly_hours_max=rules.weekly_hours(limits.weekly_minutes_max),
        windows_seconds=rules.windows_seconds(one for day in week.values() for one in day),
        bounds=BOUNDS,
    )
