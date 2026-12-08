"""The athlete's goal: the event they train for, setting one, changing it (spec 3, 16).

One event is in force at a time; without one the athlete trains for a base,
which is worked out when read. A goal is never deleted, so there is no route
that deletes one: an event that no longer holds is set aside, and may be taken
back. The rules, and the order the refusals come in, are
`app.athlete.goals`'s; here they become answers.
"""

import datetime as dt
import uuid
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
    discipline: Literal["cycling"] | None
    sports: list[SportName]
    # The day of the event, on the athlete's calendar. Null for the base.
    date: dt.date | None
    distance_km: float | None
    # Hours without a leading zero and two digits of minutes: "5:30".
    duration: str | None
    priority: rules.Priority | None
    # Set aside, its day not passed, and no event in force.
    can_take_back: bool


class Range(BaseModel):
    min: int
    max: int


class DurationRange(BaseModel):
    min: str
    max: str


class GoalBounds(BaseModel):
    """What may be sent at all. Outside them an event is refused with a fixed sentence."""

    distance_km: Range
    duration: DurationRange
    name_length: Range


class Goals(BaseModel):
    # Today on the athlete's calendar: the first day an event may be on. Null
    # before there is an athlete.
    today: dt.date | None
    # The latest day an event may be on. Null before there is an athlete.
    last_day: dt.date | None
    bounds: GoalBounds
    # The event in force, else the base. Null before there is an athlete.
    in_force: Goal | None
    # Past and set-aside events, latest event day first, then latest created first.
    earlier: list[Goal]


class EventSent(BaseModel):
    """An event the athlete sets. A cycling event so far."""

    type: Literal["event"]
    name: str
    discipline: Literal["cycling"]
    date: dt.date
    # Not a number and the infinities reach the rule, which refuses them with
    # its sentence: the framework's own answer would repeat them, and cannot.
    distance_km: float | None = None
    # Hours and minutes: "5:30".
    duration: str | None = None
    priority: rules.Priority = "A"


class EventChanged(EventSent):
    """An event as the athlete changes it: its fields, and whether it is set aside."""

    status: rules.Status


BOUNDS = GoalBounds(
    distance_km=Range(min=rules.DISTANCE_KM_MIN, max=rules.DISTANCE_KM_MAX),
    duration=DurationRange(min=rules.DURATION_MIN, max=rules.DURATION_MAX),
    name_length=Range(min=1, max=rules.NAME_LENGTH_MAX),
)

# The base as the bike alone sees it; `_base` names the athlete's sports in it.
BASE = Goal(
    id=None,
    type="base",
    state="in_force",
    name=None,
    discipline=None,
    sports=["bike"],
    date=None,
    distance_km=None,
    duration=None,
    priority=None,
    can_take_back=False,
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
    """The event in force, or the base, and the events before it. Writes nothing."""
    return read_goals(session, the_athlete(session), request.app.state.clock())


@router.post("/goals", responses=_REFUSALS)
def set_goal(said: EventSent, request: Request) -> Goals:
    """Set the event in force. Answers with the goals as they then stand.

    The same event as the one in force writes nothing, so this is safe to send
    twice; a different one answers 409 until the one in force is changed or
    set aside.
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

    The same content as stored writes nothing.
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
        event_format=None,
        legs=None,
        distance_km=said.distance_km,
        duration=said.duration,
        priority=said.priority,
    )


def read_goals(session: Session, athlete: Athlete | None, now: dt.datetime) -> Goals:
    """What `GET /goals` answers; the coach's tools read it too."""
    if athlete is None:
        return Goals(today=None, last_day=None, bounds=BOUNDS, in_force=None, earlier=[])
    today = today_of(athlete, now)
    stored = rules.events(session, athlete.id)
    current = rules.in_force(stored, today)
    return Goals(
        today=today,
        last_day=rules.last_day(today),
        bounds=BOUNDS,
        in_force=_goal(current, stored, today) if current is not None else _base(athlete),
        earlier=[_goal(one, stored, today) for one in stored if one is not current],
    )


def _base(athlete: Athlete) -> Goal:
    """The base, naming the sports of the athlete's profile, which Generate plans
    (decided by the athlete on 2026-12-07, step 10 of stage 3)."""
    return BASE.model_copy(update={"sports": list(sports_of(athlete))})


def _goal(one: StoredGoal, stored: list[StoredGoal], today: dt.date) -> Goal:
    return Goal(
        id=one.id,
        type="event",
        state=rules.state_of(one.status, one.event_date, today=today),
        name=one.name,
        # The application stores only cycling events, which train the bike.
        discipline=cast(Literal["cycling"], one.discipline),
        sports=cast(list[SportName], one.sports),
        date=one.event_date,
        distance_km=one.distance_m / 1000 if one.distance_m is not None else None,
        duration=rules.duration_text(one.duration_s) if one.duration_s is not None else None,
        # The table takes only A, B and C.
        priority=cast(rules.Priority, one.priority),
        can_take_back=rules.can_take_back(one, stored, today),
    )
