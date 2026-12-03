"""The plan in memory: a week of sessions, each a list of steps at resolved targets (spec 10).

Plain frozen values with no behaviour beyond sums. The constructors refuse what
no plan can hold, such as a step of no time or a target whose low end is above
its high end, so the validator (spec 11) never meets it: what the validator
reports is a plan that breaks a rule, never one that makes no sense.

A session's start is a time on the athlete's clock, which has no zone (spec
3.3), and its end is counted in seconds from that day's midnight: a ride that
starts late may end past 86,400, and that is kept as it is rather than wrapped
to the next day, so the validator can see the overlap.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, time
from typing import Literal, get_args

from app.athlete.week import Week, week_of
from app.methodology.schema import PHASE_NAMES, Category, Environment, PhaseName, Sport

StepKind = Literal["warmup", "work", "recovery", "cooldown"]
Anchor = Literal["ftp", "lthr"]
# A target as fractions of its anchor, low end first.
Fractions = tuple[float, float]
# A target resolved: whole watts for FTP, whole beats per minute for LTHR.
Resolved = tuple[int, int]

SECONDS_IN_A_DAY = 86_400

# Why a session is in its week (spec 10.1: a rationale for every session): one of
# the week's key sessions, its long ride, or easy riding that fills the rest.
Reason = Literal["key", "long", "fill"]
# One fixed sentence a reason, in plain English, with no number and nothing of the
# athlete's, as the sentences of a violation (`app.validation.violation`).
REASONS: dict[Reason, str] = {
    "key": "One of the week's key sessions.",
    "long": "The week's long ride.",
    "fill": "Easy riding that brings the week to its load.",
}


def _positive(value: float | None, name: str) -> None:
    if value is None:
        return
    # True is a number to Python, and never a threshold.
    if isinstance(value, bool) or not (math.isfinite(value) and value > 0):
        raise ValueError(f"a snapshot's {name} is a number above zero, or none")


def _whole(value: object) -> bool:
    # True and False are ints to Python, and never a count or a number of seconds.
    return isinstance(value, int) and not isinstance(value, bool)


def _fractions(bounds: Fractions, name: str) -> None:
    low, high = bounds
    if not (math.isfinite(low) and math.isfinite(high) and 0 < low <= high):
        raise ValueError(f"a step's {name} keeps 0 < low <= high, both finite")


@dataclass(frozen=True)
class Snapshot:
    """The thresholds in force on a session's day, as confirmed (spec 3.1).

    Either may be missing: an athlete who has confirmed no LTHR yet can still be
    given rides by power. Whether a step's own anchor is there is the
    validator's (`S-TARGET`).
    """

    ftp: float | None
    lthr: float | None

    def __post_init__(self) -> None:
        _positive(self.ftp, "ftp")
        _positive(self.lthr, "lthr")


@dataclass(frozen=True)
class PlannedStep:
    """A stretch of a session at one target, resolved against the session's snapshot.

    `power_equivalent` is the range of FTP an LTHR step stands for, from which
    the planned load of a ride by heart rate is worked out (spec 8.5): there
    exactly when the anchor is LTHR, as in a methodology file (spec 9.2).
    """

    kind: StepKind
    seconds: int
    anchor: Anchor
    fraction: Fractions
    power_equivalent: Fractions | None
    resolved: Resolved

    def __post_init__(self) -> None:
        if self.kind not in get_args(StepKind):
            raise ValueError("a step's kind is warmup, work, recovery or cooldown")
        if not _whole(self.seconds) or self.seconds < 1:
            raise ValueError("a step lasts a whole number of seconds, at least one second")
        if self.anchor not in get_args(Anchor):
            raise ValueError("a step's anchor is ftp or lthr")
        _fractions(self.fraction, "fraction")
        if self.anchor == "lthr" and self.power_equivalent is None:
            raise ValueError("a step at lthr has a power_equivalent")
        if self.anchor == "ftp" and self.power_equivalent is not None:
            raise ValueError("a step at ftp has no power_equivalent")
        if self.power_equivalent is not None:
            _fractions(self.power_equivalent, "power_equivalent")
        low, high = self.resolved
        if not (_whole(low) and _whole(high) and low <= high):
            raise ValueError("a step's resolved numbers are whole, low <= high")


@dataclass(frozen=True)
class PlannedRepeat:
    """Steps done `count` times over. A repeat holds no repeat, as in a file (spec 9.2)."""

    count: int
    steps: tuple[PlannedStep, ...]

    def __post_init__(self) -> None:
        if not _whole(self.count) or self.count < 1:
            raise ValueError("a repeat's count is a whole number, at least 1")
        if not self.steps:
            raise ValueError("a repeat holds at least one step")
        if not all(isinstance(one, PlannedStep) for one in self.steps):
            raise ValueError("a repeat holds steps only, never another repeat")


Item = PlannedStep | PlannedRepeat


def flat_steps(items: Iterable[Item]) -> tuple[PlannedStep, ...]:
    """Every step in the order it is ridden, each repeat unrolled."""
    flat: list[PlannedStep] = []
    for item in items:
        if isinstance(item, PlannedRepeat):
            flat.extend(item.steps * item.count)
        else:
            flat.append(item)
    return tuple(flat)


@dataclass(frozen=True)
class PlannedSession:
    """One session of a plan, on a day and at a start on the athlete's clock.

    `level` is the index of the template's level, or None for a template
    without levels; `category` is the template's. `reason` says why the
    session is in its week (spec 10.1): `key` for a key session, and only for
    one; `long` or `fill` for any other. `load` is the planned load,
    which the week builder works out (step 10) and the validator only reads.
    `snapshot` holds the thresholds the targets were resolved against (spec
    10.2 step 7).
    """

    day: date
    start: time
    sport: Sport
    environment: Environment
    template_id: str
    level: int | None
    key: bool
    reason: Reason
    category: Category
    steps: tuple[Item, ...]
    load: float
    snapshot: Snapshot

    def __post_init__(self) -> None:
        if self.start.tzinfo is not None or self.start.microsecond:
            raise ValueError("a session's start is a whole second on a clock with no zone")
        if self.sport not in get_args(Sport):
            raise ValueError("a session's sport is one the plan knows")
        if self.environment not in get_args(Environment):
            raise ValueError("a session's environment is trainer or outdoor")
        if not self.template_id.strip():
            raise ValueError("a session names its template")
        if self.level is not None and (not _whole(self.level) or self.level < 0):
            raise ValueError("a session's level is an index from 0, or none")
        if not isinstance(self.key, bool):
            raise ValueError("a session's key is true or false")
        if self.reason not in get_args(Reason):
            raise ValueError("a session's reason is key, long or fill")
        if (self.reason == "key") != self.key:
            raise ValueError("a key session's reason is key, and no other session's is")
        if self.category not in get_args(Category):
            raise ValueError("a session's category is low, moderate or high")
        if not self.steps:
            raise ValueError("a session has at least one step")
        if not all(isinstance(one, PlannedStep | PlannedRepeat) for one in self.steps):
            raise ValueError("a session holds steps and repeats only")
        if not (math.isfinite(self.load) and self.load >= 0):
            raise ValueError("a session's load is a number from zero")

    @property
    def seconds(self) -> int:
        """How long the session lasts: its flat steps' seconds."""
        return sum(one.seconds for one in flat_steps(self.steps))

    @property
    def start_seconds(self) -> int:
        """The start, in seconds from the day's midnight."""
        return self.start.hour * 3_600 + self.start.minute * 60 + self.start.second

    @property
    def end_seconds(self) -> int:
        """The end, in seconds from the day's midnight: past `SECONDS_IN_A_DAY` when it
        passes midnight, never wrapped."""
        return self.start_seconds + self.seconds


@dataclass(frozen=True)
class PlannedWeek:
    """A training week, Monday to Sunday (`app.athlete.week`), in one phase (spec 10.2)."""

    week: Week
    phase: PhaseName
    sessions: tuple[PlannedSession, ...]

    def __post_init__(self) -> None:
        if self.week != week_of(self.week.first_day):
            raise ValueError("a planned week runs from a Monday to the Sunday after it")
        if self.phase not in PHASE_NAMES:
            raise ValueError("a week's phase is base, build, peak or taper")
        for session in self.sessions:
            if not self.week.first_day <= session.day <= self.week.last_day:
                raise ValueError("every session's day is a day of its week")
