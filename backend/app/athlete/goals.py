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

An event is of one discipline: cycling, running, swimming or triathlon. The
server sets the sports of each (`SPORTS`); they are information, and the plan
trains the sports of the athlete's profile whatever the event (decided by the
athlete on 2026-12-07). A triathlon has a format: one of the named formats,
whose legs are the standard distances of `FORMATS`, or custom, whose legs the
athlete gives. Its distance is its three legs added up.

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

from app.athlete.inputs import lock_athlete
from app.db.models import Athlete, Goal

State = Literal["in_force", "past", "set_aside"]
Status = Literal["active", "set_aside"]
Priority = Literal["A", "B", "C"]
Discipline = Literal["cycling", "running", "swimming", "triathlon"]
NamedFormat = Literal["sprint", "olympic", "half", "full"]
Format = NamedFormat | Literal["custom"]
Sport = Literal["bike", "run", "swim"]

EVENT = "event"
TRIATHLON = "triathlon"
SWIMMING = "swimming"

# The sports of each discipline, set by the server, in the order bike, run, swim.
SPORTS: dict[Discipline, tuple[Sport, ...]] = {
    "cycling": ("bike",),
    "running": ("run",),
    "swimming": ("swim",),
    "triathlon": ("bike", "run", "swim"),
}


@dataclass(frozen=True)
class Legs:
    """A triathlon's three legs, in whole metres."""

    swim_m: int
    bike_m: int
    run_m: int

    @property
    def total_m(self) -> int:
        return self.swim_m + self.bike_m + self.run_m


# The legs of the named formats of a triathlon, in the order the API lists
# them: the standard distances, rounded as written here. They are a default
# until the athlete has reviewed them (R9).
FORMATS: dict[NamedFormat, Legs] = {
    "sprint": Legs(swim_m=750, bike_m=20_000, run_m=5_000),
    "olympic": Legs(swim_m=1_500, bike_m=40_000, run_m=10_000),
    "half": Legs(swim_m=1_900, bike_m=90_000, run_m=21_100),
    "full": Legs(swim_m=3_800, bike_m=180_000, run_m=42_200),
}

# Bounds that catch a slip of the finger, like a missing digit, and judge
# nobody's plans. The day of an event is from today to `DAYS_AHEAD` days on,
# both included.
DAYS_AHEAD = 730
NAME_LENGTH_MAX = 80
DISTANCE_KM_MIN = 1
DISTANCE_KM_MAX = 1_000
# A swimming event's distance and a custom triathlon's swim leg.
SWIM_KM_MIN = 0.1
SWIM_KM_MAX = 100
DURATION_MIN = "0:10"
DURATION_MAX = "48:00"
DURATION_S_MIN = 10 * 60
DURATION_S_MAX = 48 * 60 * 60
# How many lighter days a B event has just before its day: the athlete's choice
# from the least to the most, the default when none is said. Defaults no source
# backs (R96). An A or a C event has none.
LIGHT_DAYS_MIN = 3
LIGHT_DAYS_MAX = 5
LIGHT_DAYS_DEFAULT = 3
B_EVENT = "B"

# Fixed sentences for a screen, in the order they are checked. No full stop:
# the frontend adds it. None holds a value the athlete typed.
NEEDS_A_NAME = "An event needs a name"
NAME_TOO_LONG = "An event's name can have at most 80 characters"
DAY_HAS_PASSED = "An event cannot be on a day that has passed"
TOO_FAR_AHEAD = "An event can be at most two years ahead"
# A triathlon's, in this order.
NEEDS_A_FORMAT = "A triathlon needs a format"
NEEDS_EACH_LEG = "A custom triathlon needs the distance of each leg"
SWIM_OUT_OF_BOUNDS = "The swim has to be between 0.1 and 100 km"
RIDE_OUT_OF_BOUNDS = "The ride has to be between 1 and 1,000 km"
RUN_OUT_OF_BOUNDS = "The run has to be between 1 and 1,000 km"
# Any other discipline's, in this order.
NEEDS_A_SIZE = "An event needs a distance or a duration"
SWIM_DISTANCE_OUT_OF_BOUNDS = "The distance of a swim has to be between 0.1 and 100 km"
DISTANCE_OUT_OF_BOUNDS = "The distance has to be between 1 and 1,000 km"
DURATION_NOT_WRITTEN = "A duration is written as hours and minutes, like 5:30"
DURATION_OUT_OF_BOUNDS = "The duration has to be between 0:10 and 48:00"
# A B event's, last of all.
LIGHT_DAYS_OUT_OF_BOUNDS = "A B event has 3, 4 or 5 lighter days before it"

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
class LegsSent:
    """A triathlon's three legs as sent, in kilometres, each perhaps missing."""

    swim_km: float | None
    bike_km: float | None
    run_km: float | None


@dataclass(frozen=True)
class Checked:
    """What was sent, checked, in the units stored."""

    name: str
    day: date
    discipline: Discipline
    # Set by the server from the discipline.
    sports: tuple[Sport, ...]
    # A triathlon's format and legs; None for any other discipline.
    format: Format | None
    legs: Legs | None
    # A triathlon's legs added up.
    distance_m: int | None
    duration_s: int | None
    priority: str
    # A B event's lighter days, the default when none was sent; None for any
    # other priority.
    light_days: int | None


def _within(km: float, least: float, most: float) -> bool:
    """Whether `km` is within its bounds. Not a number is within none."""
    return least <= km <= most


def _triathlon_legs(event_format: Format | None, legs: LegsSent | None) -> tuple[Format, Legs]:
    """A triathlon's format and legs in whole metres; or Refused for the first fault.

    The legs sent are read only for a custom format: a named format's are the
    standard distances of `FORMATS`.
    """
    if event_format is None:
        raise Refused(NEEDS_A_FORMAT)
    if event_format != "custom":
        return event_format, FORMATS[event_format]
    if legs is None or legs.swim_km is None or legs.bike_km is None or legs.run_km is None:
        raise Refused(NEEDS_EACH_LEG)
    if not _within(legs.swim_km, SWIM_KM_MIN, SWIM_KM_MAX):
        raise Refused(SWIM_OUT_OF_BOUNDS)
    if not _within(legs.bike_km, DISTANCE_KM_MIN, DISTANCE_KM_MAX):
        raise Refused(RIDE_OUT_OF_BOUNDS)
    if not _within(legs.run_km, DISTANCE_KM_MIN, DISTANCE_KM_MAX):
        raise Refused(RUN_OUT_OF_BOUNDS)
    return event_format, Legs(
        swim_m=metres(legs.swim_km), bike_m=metres(legs.bike_km), run_m=metres(legs.run_km)
    )


def check(
    *,
    name: str,
    day: date,
    discipline: Discipline,
    event_format: Format | None,
    legs: LegsSent | None,
    distance_km: float | None,
    duration: str | None,
    priority: str,
    light_days: int | None,
    today: date,
) -> Checked:
    """What was sent for an event, in the units stored; or Refused for the first fault.

    The faults are looked for in a fixed order, and the first found is the one
    said: the name, the day, then a triathlon's format and legs or another
    discipline's size, then the duration, then a B event's lighter days. What
    a discipline does not have is not read: a triathlon's `distance_km`, which
    is its legs added up, and its `legs` unless its format is custom; another
    discipline's `event_format` and `legs`. Nor what a priority does not have:
    `light_days` is read for a B event alone, None there being the default, and
    an A or a C event keeps None whatever was sent. A distance or a leg is held
    to its bounds as sent, before it is rounded to metres, so 0.9996 km is
    refused rather than stored as 1,000 m.
    The name and the duration are read without the spaces around them.
    `today` is today on the athlete's calendar.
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
    kept_format: Format | None = None
    kept_legs: Legs | None = None
    if discipline == TRIATHLON:
        kept_format, kept_legs = _triathlon_legs(event_format, legs)
        distance_m: int | None = kept_legs.total_m
    else:
        if distance_km is None and duration is None:
            raise Refused(NEEDS_A_SIZE)
        if discipline == SWIMMING:
            if distance_km is not None and not _within(distance_km, SWIM_KM_MIN, SWIM_KM_MAX):
                raise Refused(SWIM_DISTANCE_OUT_OF_BOUNDS)
        elif distance_km is not None and not _within(distance_km, DISTANCE_KM_MIN, DISTANCE_KM_MAX):
            raise Refused(DISTANCE_OUT_OF_BOUNDS)
        distance_m = metres(distance_km) if distance_km is not None else None
    duration_s = None
    if duration is not None:
        # Trimmed like the name: spaces around it are no fault of the writing.
        duration_s = seconds(duration.strip())
        if duration_s is None:
            raise Refused(DURATION_NOT_WRITTEN)
        if not DURATION_S_MIN <= duration_s <= DURATION_S_MAX:
            raise Refused(DURATION_OUT_OF_BOUNDS)
    kept_light_days = _light_days(priority, light_days)
    return Checked(
        name=trimmed,
        day=day,
        discipline=discipline,
        sports=SPORTS[discipline],
        format=kept_format,
        legs=kept_legs,
        distance_m=distance_m,
        duration_s=duration_s,
        priority=priority,
        light_days=kept_light_days,
    )


def _light_days(priority: str, light_days: int | None) -> int | None:
    """A B event's lighter days as sent, the default for none; None for another priority.

    Refused unless a whole number from the least to the most. A bool is no
    number of days, though Python counts it an int.
    """
    if priority != B_EVENT:
        return None
    if light_days is None:
        return LIGHT_DAYS_DEFAULT
    if (
        isinstance(light_days, bool)
        or not isinstance(light_days, int)
        or not LIGHT_DAYS_MIN <= light_days <= LIGHT_DAYS_MAX
    ):
        raise Refused(LIGHT_DAYS_OUT_OF_BOUNDS)
    return light_days


class _Prioritized(Protocol):
    """What the lighter days of an event are read from: a stored goal, or a made-up one."""

    @property
    def priority(self) -> str | None: ...

    @property
    def light_days(self) -> int | None: ...


def light_days_of(goal: _Prioritized) -> int:
    """How many lighter days an event has just before its day: the one place that says it.

    A B event's stored number, or the default when none is stored (a B event
    stored before the lighter days were kept); 0 for any other priority.
    """
    if goal.priority != B_EVENT:
        return 0
    return LIGHT_DAYS_DEFAULT if goal.light_days is None else goal.light_days


def _columns(said: Checked) -> dict[str, object]:
    """What a checked event writes in the goal's columns, the server-set ones among them."""
    return {
        "name": said.name,
        "event_date": said.day,
        "discipline": said.discipline,
        "sports": list(said.sports),
        "format": said.format,
        "swim_m": said.legs.swim_m if said.legs is not None else None,
        "bike_m": said.legs.bike_m if said.legs is not None else None,
        "run_m": said.legs.run_m if said.legs is not None else None,
        "distance_m": said.distance_m,
        "duration_s": said.duration_s,
        "priority": said.priority,
        "light_days": said.light_days,
    }


def _same(goal: Goal, said: Checked) -> bool:
    """Whether a stored event holds what was sent in every field: the name, the day, the
    discipline, the format, the legs, the distance, the duration, the priority and the lighter
    days (and the sports, which follow the discipline)."""
    return all(getattr(goal, field) == value for field, value in _columns(said).items())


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


@dataclass(frozen=True)
class Sent:
    """What was sent for an event, unchecked, in the units of the API."""

    name: str
    day: date
    discipline: Discipline
    event_format: Format | None
    legs: LegsSent | None
    distance_km: float | None
    duration: str | None
    priority: str
    light_days: int | None


def _checked(sent: Sent, today: date) -> Checked:
    return check(
        name=sent.name,
        day=sent.day,
        discipline=sent.discipline,
        event_format=sent.event_format,
        legs=sent.legs,
        distance_km=sent.distance_km,
        duration=sent.duration,
        priority=sent.priority,
        light_days=sent.light_days,
        today=today,
    )


def set_event(session: Session, athlete: Athlete, sent: Sent, *, today: date) -> bool:
    """Store an event to be in force. False when it already is, and nothing was written.

    Raises Refused for the first fault in what was sent. If an event is in
    force and is the same in every field (the trimmed name, the day, the
    discipline, the format, the legs and the distance in whole metres, the
    duration in seconds, the priority, the lighter days), nothing
    is written, so the same event sent twice leaves things as they are; if it
    differs, NotNow is raised. Either refusal writes nothing. `today` is today
    on the athlete's calendar.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    said = _checked(sent, today)
    current = in_force(events(session, athlete.id), today)
    if current is not None:
        if _same(current, said):
            return False
        raise NotNow(ALREADY_AN_EVENT)
    session.add(Goal(athlete_id=athlete.id, type=EVENT, status="active", **_columns(said)))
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
    twice writes nothing and leaves `updated_at` where it was. The discipline
    and the format may change; the fields the server sets (the sports, a named
    format's legs, a triathlon's distance) follow in the same write.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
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
    wanted = {**_columns(said), "status": status}
    changed = False
    for field, value in wanted.items():
        if getattr(goal, field) != value:
            setattr(goal, field, value)
            changed = True
    return changed
