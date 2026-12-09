"""The athlete's goal: the event they train for, setting one, changing it (spec 3, 16).

One event is in force at a time; without one the athlete trains for a base,
which is worked out when read. A goal is never deleted, so there is no route
that deletes one: an event that no longer holds is set aside, and may be taken
back. An event is of one discipline, cycling, running, swimming or triathlon,
and a triathlon has a format. The rules, and the order the refusals come in,
are `app.athlete.goals`'s; here they become answers.
"""

import datetime as dt
import uuid
from collections.abc import Sequence
from typing import Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.athlete import goals as rules
from app.athlete.inputs import the_athlete
from app.athlete.profile import sports_of
from app.athlete.thresholds import today_of
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.models import Goal as StoredGoal
from app.db.session import get_session

router = APIRouter(prefix="/api/v1", tags=["goals"], dependencies=[Depends(require_session)])

SportName = Literal["bike", "run", "swim"]


class Legs(BaseModel):
    """A triathlon's three legs, in kilometres."""

    swim_km: float
    bike_km: float
    run_km: float


class Goal(BaseModel):
    """What the athlete trains for: a stored event, or the base when no event is in force."""

    # Null for the base, which is no stored row.
    id: uuid.UUID | None
    type: Literal["event", "base"]
    # Worked out when read: set aside by the athlete; else past once its day
    # is over; else in force. The base is always in force.
    state: rules.State
    # Null for the base.
    name: str | None
    # Null for the base.
    discipline: rules.Discipline | None
    # The sports of the discipline, set by the server, in the order bike, run,
    # swim; for the base, the sports of the athlete's profile.
    sports: list[SportName]
    # A triathlon's format and legs; null for any other discipline and the base.
    format: rules.Format | None
    legs: Legs | None
    # The day of the event, on the athlete's calendar. Null for the base.
    date: dt.date | None
    # For a triathlon, its three legs added up.
    distance_km: float | None
    # Hours without a leading zero and two digits of minutes: "5:30".
    duration: str | None
    priority: rules.Priority | None
    # How many lighter days a B event has just before its day; null for an A or
    # a C event and the base.
    light_days: int | None
    # Set aside, its day not passed, and no event in force.
    can_take_back: bool
    # The event's sports that the athlete's profile does not name, in the order
    # bike, run, swim; empty for the base. Worked out when read: the plan
    # trains the profile's sports whatever the event.
    not_practiced: list[SportName]


class Range(BaseModel):
    min: int
    max: int


class KmRange(BaseModel):
    min: float
    max: float


class DurationRange(BaseModel):
    min: str
    max: str


class LightDaysRange(BaseModel):
    """The lighter days a B event may have, and how many it has when none is said."""

    min: int
    max: int
    default: int


class GoalBounds(BaseModel):
    """What may be sent at all. Outside them an event is refused with a fixed sentence."""

    # Every distance and leg but a swim's.
    distance_km: Range
    # A swimming event's distance and a custom triathlon's swim leg.
    swim_km: KmRange
    duration: DurationRange
    name_length: Range
    # A B event's lighter days.
    light_days: LightDaysRange


class TriathlonFormat(BaseModel):
    """A named format of a triathlon and its legs, in kilometres."""

    id: rules.NamedFormat
    swim_km: float
    bike_km: float
    run_km: float


class Goals(BaseModel):
    # Today on the athlete's calendar: the first day an event may be on. Null
    # before there is an athlete.
    today: dt.date | None
    # The latest day an event may be on. Null before there is an athlete.
    last_day: dt.date | None
    bounds: GoalBounds
    # The named formats of a triathlon, in the order sprint, olympic, half, full.
    formats: list[TriathlonFormat]
    # The event in force, else the base. Null before there is an athlete.
    in_force: Goal | None
    # Past and set-aside events, latest event day first, then latest created first.
    earlier: list[Goal]


class LegsSent(BaseModel):
    """A custom triathlon's three legs as sent, in kilometres, each perhaps missing.

    Not a number and the infinities reach the rule, like a distance's.
    """

    swim_km: float | None = None
    bike_km: float | None = None
    run_km: float | None = None


class EventSent(BaseModel):
    """An event the athlete sets.

    What a discipline does not have is not read: a triathlon's `distance_km`,
    which is its legs added up, and its `legs` unless its format is custom; a
    cycling, running or swimming event's `format` and `legs`. Nor what a
    priority does not have: `light_days` is read for a B event alone, none
    said (or left out) being the default.
    """

    type: Literal["event"]
    name: str
    discipline: rules.Discipline
    date: dt.date
    format: rules.Format | None = None
    legs: LegsSent | None = None
    # Not a number and the infinities reach the rule, which refuses them with
    # its sentence: the framework's own answer would repeat them, and cannot.
    distance_km: float | None = None
    # Hours and minutes: "5:30".
    duration: str | None = None
    priority: rules.Priority = "A"
    # A B event's lighter days, 3 to 5; left out or null is none said.
    light_days: int | None = None


class EventChanged(EventSent):
    """An event as the athlete changes it: its fields, and whether it is set aside."""

    status: rules.Status


BOUNDS = GoalBounds(
    distance_km=Range(min=rules.DISTANCE_KM_MIN, max=rules.DISTANCE_KM_MAX),
    swim_km=KmRange(min=rules.SWIM_KM_MIN, max=rules.SWIM_KM_MAX),
    duration=DurationRange(min=rules.DURATION_MIN, max=rules.DURATION_MAX),
    name_length=Range(min=1, max=rules.NAME_LENGTH_MAX),
    light_days=LightDaysRange(
        min=rules.LIGHT_DAYS_MIN, max=rules.LIGHT_DAYS_MAX, default=rules.LIGHT_DAYS_DEFAULT
    ),
)


def _km(stored: int) -> float:
    """Whole metres as the kilometres answered."""
    return stored / 1000


FORMATS = [
    TriathlonFormat(
        id=name, swim_km=_km(legs.swim_m), bike_km=_km(legs.bike_m), run_km=_km(legs.run_m)
    )
    for name, legs in rules.FORMATS.items()
]

# The base as the bike alone sees it; `_base` names the athlete's sports in it.
BASE = Goal(
    id=None,
    type="base",
    state="in_force",
    name=None,
    discipline=None,
    sports=["bike"],
    format=None,
    legs=None,
    date=None,
    distance_km=None,
    duration=None,
    priority=None,
    light_days=None,
    can_take_back=False,
    not_practiced=[],
)

_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet, the event's day has passed, or another event is in"
            " force; the sentence says which"
        )
    },
    422: {"description": "What was sent cannot be an event; the sentence says why"},
}


@router.get("/goals")
def get_goals(request: Request, session: Session = Depends(get_session)) -> Goals:  # noqa: B008
    """The event in force, or the base, and the events before it. Writes nothing.

    Also the bounds of what may be sent and the named formats of a triathlon
    with their legs, before the first sync too.
    """
    return read_goals(session, the_athlete(session), request.app.state.clock())


@router.post("/goals", responses=_REFUSALS)
def set_goal(said: EventSent, request: Request) -> Goals:
    """Set the event in force. Answers with the goals as they then stand.

    The server sets the sports of the discipline, a named format's legs and a
    triathlon's distance. What a discipline does not have is not read: a
    triathlon's `distance_km`, and its `legs` unless its format is custom; a
    single sport's `format` and `legs`; an A or a C event's `light_days`, which
    is 3 for a B event when none is said. Refused in this order: 409 before the
    first sync, 422 with the first fault, 409 while another event is in
    force. The same event as the one in force, in every field, writes
    nothing, so this is safe to send twice.
    """
    now = request.app.state.clock()
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = the_athlete(session)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                rules.set_event(session, athlete, _sent(said), today=today_of(athlete, now))
            except rules.Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
            except rules.NotNow as not_now:
                raise HTTPException(status.HTTP_409_CONFLICT, not_now.sentence) from None
        return read_goals(session, athlete, now)


@router.put(
    "/goals/{goal_id}",
    responses={404: {"description": "The athlete has no such goal"}, **_REFUSALS},
)
def change_goal(goal_id: uuid.UUID, said: EventChanged, request: Request) -> Goals:
    """Change an event, set it aside, or take it back. Answers with the goals as they then stand.

    The discipline and the format may change; what is read of what was sent
    is as for `POST /goals`, and the fields the server sets follow in the same
    write. Refused in this order: 409 before the first sync, 404 for no such
    goal, 409 when its day has passed, 422 with the first fault, 409 when it
    is taken back while another event is in force. Only the fields that
    differ are written, so the same content as stored writes nothing.
    """
    now = request.app.state.clock()
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = the_athlete(session)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                rules.change_event(
                    session,
                    athlete,
                    goal_id,
                    _sent(said),
                    said.status,
                    today=today_of(athlete, now),
                )
            except rules.NoSuchGoal as missing:
                raise HTTPException(status.HTTP_404_NOT_FOUND, missing.sentence) from None
            except rules.Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
            except rules.NotNow as not_now:
                raise HTTPException(status.HTTP_409_CONFLICT, not_now.sentence) from None
        return read_goals(session, athlete, now)


def _sent(said: EventSent) -> rules.Sent:
    return rules.Sent(
        name=said.name,
        day=said.date,
        discipline=said.discipline,
        event_format=said.format,
        legs=(
            rules.LegsSent(
                swim_km=said.legs.swim_km, bike_km=said.legs.bike_km, run_km=said.legs.run_km
            )
            if said.legs is not None
            else None
        ),
        distance_km=said.distance_km,
        duration=said.duration,
        priority=said.priority,
        light_days=said.light_days,
    )


def read_goals(session: Session, athlete: Athlete | None, now: dt.datetime) -> Goals:
    """What `GET /goals` answers; the coach's tools read it too."""
    if athlete is None:
        return Goals(
            today=None, last_day=None, bounds=BOUNDS, formats=FORMATS, in_force=None, earlier=[]
        )
    today = today_of(athlete, now)
    practiced = sports_of(athlete)
    stored = rules.events(session, athlete.id)
    current = rules.in_force(stored, today)
    return Goals(
        today=today,
        last_day=rules.last_day(today),
        bounds=BOUNDS,
        formats=FORMATS,
        in_force=(
            _goal(current, stored, today, practiced) if current is not None else _base(athlete)
        ),
        earlier=[_goal(one, stored, today, practiced) for one in stored if one is not current],
    )


def _base(athlete: Athlete) -> Goal:
    """The base, naming the sports of the athlete's profile, which Generate plans
    (decided by the athlete on 2026-12-07, step 10 of stage 3)."""
    return BASE.model_copy(update={"sports": list(sports_of(athlete))})


def _goal(
    one: StoredGoal, stored: list[StoredGoal], today: dt.date, practiced: Sequence[str]
) -> Goal:
    sports = cast(list[SportName], one.sports)
    return Goal(
        id=one.id,
        type="event",
        state=rules.state_of(one.status, one.event_date, today=today),
        name=one.name,
        # The table takes only the four disciplines, and an event has one.
        discipline=cast(rules.Discipline, one.discipline),
        sports=sports,
        # The table takes only the five formats, and the three legs with one.
        format=cast(rules.Format | None, one.format),
        legs=(
            Legs(
                swim_km=_km(one.swim_m),
                bike_km=_km(one.bike_m),
                run_km=_km(one.run_m),
            )
            if one.swim_m is not None and one.bike_m is not None and one.run_m is not None
            else None
        ),
        date=one.event_date,
        distance_km=_km(one.distance_m) if one.distance_m is not None else None,
        duration=rules.duration_text(one.duration_s) if one.duration_s is not None else None,
        # The table takes only A, B and C.
        priority=cast(rules.Priority, one.priority),
        # A B event's, the default when none is stored; none for another priority.
        light_days=rules.light_days_of(one) if one.priority == rules.B_EVENT else None,
        can_take_back=rules.can_take_back(one, stored, today),
        not_practiced=[sport for sport in sports if sport not in practiced],
    )
