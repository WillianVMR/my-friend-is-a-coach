"""The athlete's goal: the event they train for, and what may be sent for one (spec 3, 6).

One event is in force at a time. Without one the athlete trains for a base,
which is worked out when read and is no stored row. A goal is never deleted:
one that no longer holds is set aside, and may be taken back while its day is
still to come; an event whose day has passed stays `active` in storage and is
past only when read. So whether an event is in force, past or set aside is
worked out here, from its status, its day and today, and never written.

The rules are pure functions. The functions at the end read and write rows;
both writes lock the athlete's row first, so two of them cannot each find no
event in force and each store one.

The API speaks kilometres and a duration written as hours and minutes; the
table keeps whole metres and seconds.
"""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Athlete, Goal

State = Literal["in_force", "past", "set_aside"]
Status = Literal["active", "set_aside"]
Priority = Literal["A", "B", "C"]

EVENT = "event"
CYCLING = "cycling"
# The sports a cycling event trains, set by the server.
CYCLING_SPORTS = ["bike"]

# Bounds that catch a slip of the finger, like a missing digit, and judge
# nobody's plans. The day of an event is from today to `DAYS_AHEAD` days on,
# both included.
DAYS_AHEAD = 730
NAME_LENGTH_MAX = 80
DISTANCE_KM_MIN = 1
DISTANCE_KM_MAX = 1_000
DURATION_MIN = "0:10"
DURATION_MAX = "48:00"
DURATION_S_MIN = 10 * 60
DURATION_S_MAX = 48 * 60 * 60

# Fixed sentences for a screen, in the order they are checked. No full stop:
# the frontend adds it. None holds a value the athlete typed.
NEEDS_A_NAME = "An event needs a name"
NAME_TOO_LONG = "An event's name can have at most 80 characters"
DAY_HAS_PASSED = "An event cannot be on a day that has passed"
TOO_FAR_AHEAD = "An event can be at most two years ahead"
NEEDS_A_SIZE = "An event needs a distance or a duration"
DISTANCE_OUT_OF_BOUNDS = "The distance has to be between 1 and 1,000 km"
DURATION_NOT_WRITTEN = "A duration is written as hours and minutes, like 5:30"
DURATION_OUT_OF_BOUNDS = "The duration has to be between 0:10 and 48:00"

# Fixed sentences for what cannot be written now, rather than never.
ALREADY_AN_EVENT = "There is already an event. Change it or set it aside first"
NO_SUCH_GOAL = "There is no such goal"
THE_DAY_HAS_PASSED = "This event's day has passed"

# One or two digits of hours, two of minutes from 00 to 59. Only the digits 0
# to 9: Python's \d takes the digits of every script.
_DURATION = re.compile(r"([0-9]{1,2}):([0-5][0-9])")


class Refused(Exception):
    """What was sent cannot be an event. `sentence` says why, in words for a screen."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


class NotNow(Exception):
    """What was sent cannot be written while things stand as they do. `sentence` says why."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


class NoSuchGoal(Exception):
    """No goal of the athlete's has the id asked for."""

    def __init__(self) -> None:
        super().__init__(NO_SUCH_GOAL)
        self.sentence = NO_SUCH_GOAL


class Dated(Protocol):
    """What the state of an event is worked out from: a stored goal, or a made-up one."""

    @property
    def status(self) -> str: ...

    @property
    def event_date(self) -> date | None: ...


@dataclass(frozen=True)
class StoredEvent:
    """An event as far as its state goes."""

    status: str
    event_date: date | None


def state_of(status: str, event_date: date | None, *, today: date) -> State:
    """Set aside if the athlete put it aside; else past once its day is over; else in force.

    On its own day an event is still in force: it is the day it was trained for.
    """
    if status == "set_aside":
        return "set_aside"
    if event_date is not None and event_date < today:
        return "past"
    return "in_force"


def in_force[G: Dated](events: Sequence[G], today: date) -> G | None:
    """The event in force on `today`, or None.

    The application never stores two in force, but should it find several,
    the last of `events` is the one.
    """
    found = None
    for event in events:
        if state_of(event.status, event.event_date, today=today) == "in_force":
            found = event
    return found


def can_take_back(event: Dated, events: Sequence[Dated], today: date) -> bool:
    """Whether a set-aside event may be put back in force.

    It may while its day is still to come, today included, and no other event
    is in force.
    """
    return (
        event.status == "set_aside"
        and event.event_date is not None
        and event.event_date >= today
        and in_force(events, today) is None
    )


def last_day(today: date) -> date:
    """The latest day an event may be on."""
    return today + timedelta(days=DAYS_AHEAD)


def metres(km: float) -> int:
    """Kilometres as the whole metres stored."""
    return round(km * 1000)


def seconds(text: str) -> int | None:
    """A duration written as hours and minutes ("5:30") in seconds, or None if not written so."""
    found = _DURATION.fullmatch(text)
    if found is None:
        return None
    return int(found[1]) * 3600 + int(found[2]) * 60


def duration_text(stored: int) -> str:
    """Seconds as hours, without a leading zero, and two digits of minutes: "5:30", "0:45"."""
    hours, rest = divmod(stored, 3600)
    return f"{hours}:{rest // 60:02d}"


@dataclass(frozen=True)
class Checked:
    """What was sent, checked, in the units stored."""

    name: str
    day: date
    distance_m: int | None
    duration_s: int | None
    priority: str


def check(
    *,
    name: str,
    day: date,
    distance_km: float | None,
    duration: str | None,
    priority: str,
    today: date,
) -> Checked:
    """What was sent for an event, in the units stored; or Refused for the first fault.

    The faults are looked for in a fixed order, and the first found is the one
    said. The distance is held to its bounds as sent, before it is rounded to
    metres, so 0.9996 km is refused rather than stored as 1,000 m. `today` is
    today on the athlete's calendar.
    """
    trimmed = name.strip()
    if not trimmed:
        raise Refused(NEEDS_A_NAME)
    if len(trimmed) > NAME_LENGTH_MAX:
        raise Refused(NAME_TOO_LONG)
    if day < today:
        raise Refused(DAY_HAS_PASSED)
    if day > last_day(today):
        raise Refused(TOO_FAR_AHEAD)
    if distance_km is None and duration is None:
        raise Refused(NEEDS_A_SIZE)
    if distance_km is not None and not DISTANCE_KM_MIN <= distance_km <= DISTANCE_KM_MAX:
        raise Refused(DISTANCE_OUT_OF_BOUNDS)
    duration_s = None
    if duration is not None:
        duration_s = seconds(duration)
        if duration_s is None:
            raise Refused(DURATION_NOT_WRITTEN)
        if not DURATION_S_MIN <= duration_s <= DURATION_S_MAX:
            raise Refused(DURATION_OUT_OF_BOUNDS)
    return Checked(
        name=trimmed,
        day=day,
        distance_m=metres(distance_km) if distance_km is not None else None,
        duration_s=duration_s,
        priority=priority,
    )


def _same(goal: Goal, said: Checked) -> bool:
    """Whether a stored event holds what was sent in every field the athlete gives."""
    return (goal.name, goal.event_date, goal.distance_m, goal.duration_s, goal.priority) == (
        said.name,
        said.day,
        said.distance_m,
        said.duration_s,
        said.priority,
    )


# --- stored ---------------------------------------------------------------------------------


def events(session: Session, athlete_id: uuid.UUID) -> list[Goal]:
    """The athlete's events, latest day first, then latest created first."""
    return list(
        session.scalars(
            select(Goal)
            .where(Goal.athlete_id == athlete_id, Goal.type == EVENT)
            # Ids are UUIDv7, which follow the clock: they tell apart two rows
            # created in the same transaction.
            .order_by(Goal.event_date.desc(), Goal.created_at.desc(), Goal.id.desc())
        )
    )


def _lock(session: Session, athlete: Athlete) -> None:
    """Hold the athlete's row until the transaction ends: one write at a time judges the rule."""
    session.execute(select(Athlete.id).where(Athlete.id == athlete.id).with_for_update())


@dataclass(frozen=True)
class Sent:
    """What was sent for an event, unchecked, in the units of the API."""

    name: str
    day: date
    distance_km: float | None
    duration: str | None
    priority: str


def _checked(sent: Sent, today: date) -> Checked:
    return check(
        name=sent.name,
        day=sent.day,
        distance_km=sent.distance_km,
        duration=sent.duration,
        priority=sent.priority,
        today=today,
    )


def set_event(session: Session, athlete: Athlete, sent: Sent, *, today: date) -> bool:
    """Store an event to be in force. False when it already is, and nothing was written.

    Raises Refused for the first fault in what was sent. If an event is in
    force and is the same in every field (the trimmed name, the day, the
    distance in whole metres, the duration in seconds, the priority), nothing
    is written, so the same event sent twice leaves things as they are; if it
    differs, NotNow is raised. Either refusal writes nothing. `today` is today
    on the athlete's calendar.

    The caller owns the transaction.
    """
    _lock(session, athlete)
    said = _checked(sent, today)
    current = in_force(events(session, athlete.id), today)
    if current is not None:
        if _same(current, said):
            return False
        raise NotNow(ALREADY_AN_EVENT)
    session.add(
        Goal(
            athlete_id=athlete.id,
            type=EVENT,
            name=said.name,
            discipline=CYCLING,
            sports=list(CYCLING_SPORTS),
            event_date=said.day,
            distance_m=said.distance_m,
            duration_s=said.duration_s,
            priority=said.priority,
            status="active",
        )
    )
    return True


def change_event(
    session: Session,
    athlete: Athlete,
    goal_id: uuid.UUID,
    sent: Sent,
    status: Status,
    *,
    today: date,
) -> bool:
    """Change a stored event, set it aside or take it back. False when nothing changed.

    Refused in this order, each having written nothing: NoSuchGoal when the
    athlete has no event with that id (another athlete's is no such goal);
    NotNow when the stored event's day has passed, for it is on record and
    stays as it was; Refused for the first fault in what was sent, whatever
    the status; NotNow when a set-aside event is taken back while another is
    in force. Only the fields that differ are written, so the same content
    twice writes nothing and leaves `updated_at` where it was.

    The caller owns the transaction.
    """
    _lock(session, athlete)
    goal = session.scalars(
        select(Goal).where(Goal.id == goal_id, Goal.athlete_id == athlete.id, Goal.type == EVENT)
    ).first()
    if goal is None:
        raise NoSuchGoal
    if goal.event_date is not None and goal.event_date < today:
        raise NotNow(THE_DAY_HAS_PASSED)
    said = _checked(sent, today)
    if status == "active" and goal.status == "set_aside":
        others = [one for one in events(session, athlete.id) if one.id != goal.id]
        if in_force(others, today) is not None:
            raise NotNow(ALREADY_AN_EVENT)
    wanted = {
        "name": said.name,
        "event_date": said.day,
        "distance_m": said.distance_m,
        "duration_s": said.duration_s,
        "priority": said.priority,
        "status": status,
    }
    changed = False
    for field, value in wanted.items():
        if getattr(goal, field) != value:
            setattr(goal, field, value)
            changed = True
    return changed
