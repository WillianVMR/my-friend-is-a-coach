"""The athlete's goal: the event they train for, or the threshold they raise (spec 3, 6).

A goal is an event or, since step 16 of stage 3, a marker goal: one threshold
to raise, the bike's FTP, the run's threshold pace or the swim's CSS, with a
day that names its test week and a focus block of 6 to 8 weeks ending with
that week. Any number of goals may be in force at once, events and marker
goals, and the one thing refused is a second event on a day that already holds
an event in force (step 17 of stage 3, part 1; the athlete's pick 1 of
2026-12-10). Without one the athlete trains for a base, which is worked out
when read and is no stored row.
A goal is never deleted: one that no longer holds is set aside, and may be
taken back while its day is still to come; a goal whose day has passed stays
`active` in storage and is past only when read. So whether a goal is in force,
past or set aside is worked out here, from its status, its day and today, and
never written. A goal never changes its kind.

The rules are pure functions. The functions at the end read and write rows;
every write locks the athlete's row first, so two of them cannot each find a
day free and each store an event on it. The planner reads events through
`events` and a marker goal through its own read (`app.planner.store`).

An event is of one discipline: cycling, running, swimming or triathlon. The
server sets the sports of each (`SPORTS`); they are information, and the plan
trains the sports of the athlete's profile whatever the event (decided by the
athlete on 2026-12-07). A triathlon has a format: one of the named formats,
whose legs are the standard distances of `FORMATS`, or custom, whose legs the
athlete gives. Its distance is its three legs added up.

The API speaks kilometres and a duration written as hours and minutes; the
table keeps whole metres and seconds.
"""

import math
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete import pace, thresholds
from app.athlete.inputs import lock_athlete
from app.athlete.markers import MARKERS as MARKERS
from app.athlete.markers import Marker as Marker
from app.athlete.week import block_last_day_from
from app.db.models import Athlete, Goal

State = Literal["in_force", "past", "set_aside"]
Status = Literal["active", "set_aside"]
Priority = Literal["A", "B", "C"]
Discipline = Literal["cycling", "running", "swimming", "triathlon"]
NamedFormat = Literal["sprint", "olympic", "half", "full"]
Format = NamedFormat | Literal["custom"]
Sport = Literal["bike", "run", "swim"]

EVENT = "event"
MARKER = "marker"
TRIATHLON = "triathlon"
SWIMMING = "swimming"

# The sports of each discipline, set by the server, in the order bike, run, swim.
SPORTS: dict[Discipline, tuple[Sport, ...]] = {
    "cycling": ("bike",),
    "running": ("run",),
    "swimming": ("swim",),
    "triathlon": ("bike", "run", "swim"),
}


# The thresholds a marker goal may raise and the sport of each, `Marker` and
# `MARKERS`, stand in `app.athlete.markers`, which loads no database code, and
# are exported here under the same names.
# The paces among them, whose target is sent as text and is better when lower.
PACE_MARKERS: frozenset[Marker] = frozenset({"threshold_pace", "css"})

# How many weeks a marker goal's focus block lasts, ending with its test week:
# the least, the most, and the length when none is said. Defaults no source
# backs until the athlete has reviewed them (R9): the range is spec 10.2's,
# the default the athlete's pick 3 of step 16 of stage 3.
FOCUS_WEEKS_MIN = 6
FOCUS_WEEKS_MAX = 8
FOCUS_WEEKS_DEFAULT = 8
FOCUS_WEEKS: tuple[int, ...] = tuple(range(FOCUS_WEEKS_MIN, FOCUS_WEEKS_MAX + 1))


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
# A marker goal's, in this order; then its target, in the threshold's own
# sentences (`app.athlete.thresholds.check`, `app.athlete.pace`).
MARKER_DAY_HAS_PASSED = "A marker goal's test cannot be on a day that has passed"
MARKER_TOO_FAR_AHEAD = "A marker goal's test can be at most two years ahead"
FOCUS_WEEKS_OUT_OF_BOUNDS = "A focus block lasts 6, 7 or 8 weeks"

# Fixed sentences for what cannot be written now, rather than never.
ALREADY_AN_EVENT_THAT_DAY = "There is already an event on that day"
NO_SUCH_GOAL = "There is no such goal"
THE_DAY_HAS_PASSED = "This event's day has passed"
THE_TEST_DAY_HAS_PASSED = "This goal's test day has passed"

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


class Kinded(Dated, Protocol):
    """A goal as far as its state and its kind go: whether it may be taken back is asked of it."""

    @property
    def type(self) -> str: ...


@dataclass(frozen=True)
class StoredEvent:
    """A goal as far as its state and its kind go: an event unless said otherwise."""

    status: str
    event_date: date | None
    type: str = "event"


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
    """One goal in force on `today` among `events`, or None: the last of them given.

    Going: since several goals may be in force (step 17 of stage 3, part 1),
    `all_in_force` says them all. The routes and the planner still call this
    one until pieces 2 and 3 of that step take its last callers.
    """
    found = None
    for event in events:
        if state_of(event.status, event.event_date, today=today) == "in_force":
            found = event
    return found


def all_in_force[G: Dated](goals: Sequence[G], today: date) -> list[G]:
    """Every goal of `goals` in force on `today`, earliest day first.

    Among goals of one day the order given is reversed, so goals given as
    `goals` reads them (latest created first) come out earliest created first.
    A goal with no day, which the application never stores, comes last. Step
    17 of stage 3, part 1; the athlete's pick 1 of 2026-12-10.
    """
    held = [
        one
        for one in reversed(goals)
        if state_of(one.status, one.event_date, today=today) == "in_force"
    ]
    # A stable sort: goals of one day keep the reversed order.
    return sorted(held, key=lambda one: (one.event_date is None, one.event_date or date.min))


def _holds_the_day(others: Sequence[Kinded], day: date | None, today: date) -> bool:
    """Whether an event in force among `others` is on `day`. A marker goal holds no day."""
    return any(one.type == EVENT and one.event_date == day for one in all_in_force(others, today))


def can_take_back(goal: Kinded, goals: Sequence[Kinded], today: date) -> bool:
    """Whether a set-aside goal may be put back in force.

    It may while its day is still to come, today included; an event, also only
    while no event in force among `goals` is on its day (a set-aside goal is
    in force for none, so it is never its own way). A marker goal, and any
    goal on another day, stands in nobody's way. Step 17 of stage 3, part 1;
    the athlete's pick 1 of 2026-12-10.
    """
    return (
        goal.status == "set_aside"
        and goal.event_date is not None
        and goal.event_date >= today
        and not (goal.type == EVENT and _holds_the_day(goals, goal.event_date, today))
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


# --- a marker goal --------------------------------------------------------------------------


@dataclass(frozen=True)
class CheckedMarker:
    """A marker goal as sent, checked, in the units stored."""

    marker: Marker
    # Set by the server from the marker.
    sport: Sport
    # The day that names the test week.
    day: date
    focus_weeks: int
    # In the threshold's own unit: watts, seconds per kilometre, seconds per
    # 100 m (whole or half). None when no target was sent.
    target_value: float | None


def check_marker(
    *,
    marker: Marker,
    day: date,
    focus_weeks: int | None,
    target_value: float | None,
    target_pace: str | None,
    today: date,
) -> CheckedMarker:
    """What was sent for a marker goal, in the units stored; or Refused for the first fault.

    In this order: the day has passed, the day is more than `DAYS_AHEAD` days
    ahead, the block's length (none said is `FOCUS_WEEKS_DEFAULT`), then the
    target by its threshold's own rule and sentences: a pace's text read as
    `POST /athlete/thresholds` reads it (`app.athlete.pace.read_pace`, a half
    second for a CSS alone), then whole or half, then the threshold's bounds
    (`app.athlete.thresholds.check`). A target is `target_pace`, a text, when
    one is sent, else `target_value`, a number; neither is no target. A
    number that is not finite is refused with the threshold's sentence for the
    form of the number (`thresholds.form_sentence`).
    `today` is today on the athlete's calendar.
    """
    if day < today:
        raise Refused(MARKER_DAY_HAS_PASSED)
    if day > last_day(today):
        raise Refused(MARKER_TOO_FAR_AHEAD)
    weeks = FOCUS_WEEKS_DEFAULT if focus_weeks is None else focus_weeks
    # A bool is no number of weeks, though Python counts it an int.
    if isinstance(weeks, bool) or not isinstance(weeks, int) or weeks not in FOCUS_WEEKS:
        raise Refused(FOCUS_WEEKS_OUT_OF_BOUNDS)
    sport = MARKERS[marker]
    target = target_value
    try:
        if target_pace is not None:
            target = pace.read_pace(target_pace, half=marker == "css")
        if target is not None and not math.isfinite(target):
            # Not a number and the infinities are off every step: the threshold's own
            # sentence for the form of the number, before its rule, which cannot take them.
            raise Refused(thresholds.form_sentence(marker))
        if target is not None:
            # The day a threshold holds from is no part of a target: today passes it.
            thresholds.check(sport, marker, target, valid_from=today, today=today)
    except pace.Refused as refused:
        raise Refused(refused.sentence) from None
    return CheckedMarker(
        marker=marker, sport=sport, day=day, focus_weeks=weeks, target_value=target
    )


def reached(marker: Marker, target: float | None, threshold_now: float | None) -> bool | None:
    """Whether the threshold in force is at or past a marker goal's target. Worked out when read.

    An FTP reaches its target at or above it, a pace (the run's threshold pace,
    the swim's CSS) at or below it. None without a target, or without a value
    of the athlete's own in force for the marker. Nothing predicts whether or
    when a target is reached (D1, D2).
    """
    if target is None or threshold_now is None:
        return None
    if marker in PACE_MARKERS:
        return threshold_now <= target
    return threshold_now >= target


def form_test_days(today: date) -> dict[int, date]:
    """The day a marker goal's form starts from, for each length of block, shortest first.

    The last day of a block of that many weeks counted from next week
    (`app.athlete.week.block_last_day_from`). Worked out when read.
    """
    return {weeks: block_last_day_from(today, weeks) for weeks in FOCUS_WEEKS}


def _marker_columns(said: CheckedMarker) -> dict[str, object]:
    """What a checked marker goal writes in the goal's columns: what it is, and null in what an
    event alone has. The name is the empty text, the column taking no null: a marker goal is
    named by its threshold."""
    return {
        "name": "",
        "event_date": said.day,
        "discipline": None,
        "sports": [said.sport],
        "format": None,
        "swim_m": None,
        "bike_m": None,
        "run_m": None,
        "distance_m": None,
        "duration_s": None,
        "priority": None,
        "light_days": None,
        "marker": said.marker,
        "target_value": said.target_value,
        "focus_weeks": said.focus_weeks,
    }


def _same_marker(goal: Goal, said: CheckedMarker) -> bool:
    """Whether a stored marker goal holds what was sent: the marker, the day, the block and the
    target (and the sport, which follows the marker)."""
    return goal.type == MARKER and all(
        getattr(goal, field) == value for field, value in _marker_columns(said).items()
    )


# --- stored ---------------------------------------------------------------------------------


def events(session: Session, athlete_id: uuid.UUID) -> list[Goal]:
    """The athlete's events, latest day first, then latest created first. The planner's read."""
    return _of_types(session, athlete_id, (EVENT,))


def goals(session: Session, athlete_id: uuid.UUID) -> list[Goal]:
    """The athlete's events and marker goals together, latest day first, then latest created
    first."""
    return _of_types(session, athlete_id, (EVENT, MARKER))


def _of_types(session: Session, athlete_id: uuid.UUID, types: tuple[str, ...]) -> list[Goal]:
    return list(
        session.scalars(
            select(Goal)
            .where(Goal.athlete_id == athlete_id, Goal.type.in_(types))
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

    Raises Refused for the first fault in what was sent. Then, if any event in
    force is the same in every field (the trimmed name, the day, the
    discipline, the format, the legs and the distance in whole metres, the
    duration in seconds, the priority, the lighter days), nothing is written,
    so the same event sent twice leaves things as they are. Then NotNow with
    `ALREADY_AN_EVENT_THAT_DAY` when an event in force is on its day. Events in
    force on other days and marker goals in force stand in its way no more
    (step 17 of stage 3, part 1; the athlete's pick 1 of 2026-12-10). Either
    refusal writes nothing. `today` is today on the athlete's calendar.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    said = _checked(sent, today)
    held = all_in_force(events(session, athlete.id), today)
    if any(_same(one, said) for one in held):
        return False
    if _holds_the_day(held, said.day, today):
        raise NotNow(ALREADY_AN_EVENT_THAT_DAY)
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
    the status; then, only when the status sent is `active` (a change of an
    event in force, or a set-aside one taken back), NotNow with
    `ALREADY_AN_EVENT_THAT_DAY` when another event in force is on the day sent.
    Setting an event aside is never refused for a day, and a marker goal is in
    no event's way (step 17 of stage 3, part 1; the athlete's pick 1 of
    2026-12-10). A marker goal's id is no such goal: a goal never changes its
    kind. Only the fields that differ are written, so the same content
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
    _hold_the_day_free(session, athlete, goal, said.day, status, today)
    return _write(goal, {**_columns(said), "status": status})


def _hold_the_day_free(
    session: Session, athlete: Athlete, goal: Goal, day: date, status: Status, today: date
) -> None:
    """Raise NotNow when an event kept or put in force would share its day with another.

    Asked only when the status sent is `active`; over the athlete's events in
    force but `goal` itself.
    """
    if status != "active":
        return
    others = [one for one in events(session, athlete.id) if one.id != goal.id]
    if _holds_the_day(others, day, today):
        raise NotNow(ALREADY_AN_EVENT_THAT_DAY)


def _write(goal: Goal, wanted: dict[str, object]) -> bool:
    """Write only the fields that differ; whether any did."""
    changed = False
    for field, value in wanted.items():
        if getattr(goal, field) != value:
            setattr(goal, field, value)
            changed = True
    return changed


@dataclass(frozen=True)
class MarkerSent:
    """What was sent for a marker goal, unchecked. A target is a number (`target_value`, an
    FTP in watts) or a pace as text (`target_pace`), as `POST /athlete/thresholds` takes a
    value of that threshold."""

    marker: Marker
    day: date
    focus_weeks: int | None
    target_value: float | None
    target_pace: str | None


def _checked_marker(sent: MarkerSent, today: date) -> CheckedMarker:
    return check_marker(
        marker=sent.marker,
        day=sent.day,
        focus_weeks=sent.focus_weeks,
        target_value=sent.target_value,
        target_pace=sent.target_pace,
        today=today,
    )


def set_marker(session: Session, athlete: Athlete, sent: MarkerSent, *, today: date) -> bool:
    """Store a marker goal to be in force. False when it already is, and nothing was written.

    Raises Refused for the first fault in what was sent. If any marker goal in
    force is the same in every field (the marker, the day, the block's length,
    the target), nothing is written, so the same goal sent twice leaves things
    as they are. Nothing else stands in its way: other marker goals and events
    in force, on its day or not (step 17 of stage 3, part 1; the athlete's pick
    1 of 2026-12-10). `today` is today on the athlete's calendar.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    said = _checked_marker(sent, today)
    if any(_same_marker(one, said) for one in all_in_force(goals(session, athlete.id), today)):
        return False
    session.add(Goal(athlete_id=athlete.id, type=MARKER, status="active", **_marker_columns(said)))
    return True


def change_marker(
    session: Session,
    athlete: Athlete,
    goal_id: uuid.UUID,
    sent: MarkerSent,
    status: Status,
    *,
    today: date,
) -> bool:
    """Change a stored marker goal, set it aside or take it back. False when nothing changed.

    Refused in `change_event`'s order, each having written nothing: NoSuchGoal
    when the athlete has no marker goal with that id (an event's id, or
    another athlete's goal, is no such goal); NotNow with
    `THE_TEST_DAY_HAS_PASSED` when the stored goal's day has passed; Refused
    for the first fault in what was sent, whatever the status. Taking a
    set-aside marker goal back is refused for no other goal in force (step 17
    of stage 3, part 1; the athlete's pick 1 of 2026-12-10). Only the fields
    that differ are written, so the same content twice writes nothing.
    The marker may change; the sport follows in the same write.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    goal = session.scalars(
        select(Goal).where(Goal.id == goal_id, Goal.athlete_id == athlete.id, Goal.type == MARKER)
    ).first()
    if goal is None:
        raise NoSuchGoal
    if goal.event_date is not None and goal.event_date < today:
        raise NotNow(THE_TEST_DAY_HAS_PASSED)
    said = _checked_marker(sent, today)
    return _write(goal, {**_marker_columns(said), "status": status})
