"""The plan in memory: a week of sessions, each a list of steps at resolved targets (spec 10).

Plain frozen values with no behaviour beyond sums. The constructors refuse what
no plan can hold, such as a step of no time, a target whose low end is above
its high end, or a session whose environment or anchors are not its sport's,
so the validator (spec 11) never meets it: what the validator reports is a
plan that breaks a rule, never one that makes no sense.

A session is a ride, a run or a swim. A ride's steps are against FTP or LTHR,
a run's against threshold pace and a swim's against CSS, as in a methodology
file (spec 9.2, `ANCHORS` and `ENVIRONMENTS` of its schema).

A session's start is a time on the athlete's clock, which has no zone (spec
3.3), and its end is counted in seconds from that day's midnight: a ride that
starts late may end past 86,400, and that is kept as it is rather than wrapped
to the next day, so the validator can see the overlap.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Literal, get_args

from app.athlete.bricks import BRICKS
from app.athlete.markers import MARKERS, Marker
from app.athlete.week import Week, week_of
from app.methodology.schema import (
    ANCHORS,
    ENVIRONMENTS,
    PHASE_NAMES,
    Category,
    Environment,
    PhaseName,
    Sport,
)

StepKind = Literal["warmup", "work", "recovery", "cooldown"]
Anchor = Literal["ftp", "lthr", "threshold_pace", "css"]
# A target as its anchor measures it, the smaller number first: fractions of
# FTP, LTHR or threshold speed, or, against CSS, an offset in seconds per 100 m
# from the CSS pace, which may be zero or below (faster than CSS).
TargetRange = tuple[float, float]
# A range of fractions of an anchor, low end first: a step's power equivalent.
Fractions = tuple[float, float]
# A target resolved, two whole numbers, the smaller first: watts against FTP,
# beats per minute against LTHR, seconds per kilometre against threshold pace
# and seconds per 100 m against CSS. So a resolved pace has its faster end first.
Resolved = tuple[int, int]

SECONDS_IN_A_DAY = 86_400
# The most legs a brick has, three: swim, bike and run (`app.athlete.bricks.BRICKS`).
BRICK_LEGS_MAX = max(len(legs) for legs in BRICKS.values())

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
# The same sentences by the session's sport: a ruling of the planner of step 9 of
# stage 3. The bike's are `REASONS` itself. The table is total, though no week has
# a long swim (`app.planner.fill.LONG_SPORTS`).
REASONS_BY_SPORT: dict[Sport, dict[Reason, str]] = {
    "bike": REASONS,
    "run": {
        "key": "One of the week's key sessions.",
        "long": "The week's long run.",
        "fill": "Easy running that brings the week to its load.",
    },
    "swim": {
        "key": "One of the week's key sessions.",
        "long": "The week's long swim.",
        "fill": "Easy swimming that brings the week to its load.",
    },
}


# The longest title and purpose of a session the coach writes (step C4 of the coach),
# each one line of at least one character that is not a space.
WRITTEN_TITLE_MAX = 60
WRITTEN_PURPOSE_MAX = 240


def one_line(text: object, most: int) -> bool:
    """Whether `text` is one line of 1 to `most` characters, not only spaces: a written
    session's title or purpose (`Written`)."""
    return (
        isinstance(text, str)
        and 1 <= len(text) <= most
        and bool(text.strip())
        and "\n" not in text
        and "\r" not in text
    )


def reason_sentence(reason: Reason, sport: Sport) -> str:
    """The fixed sentence of why a session of the sport is in its week (`REASONS_BY_SPORT`):
    for a ride, `REASONS`'s own."""
    return REASONS_BY_SPORT[sport][reason]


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


def _offsets(bounds: TargetRange) -> None:
    low, high = bounds
    if not (math.isfinite(low) and math.isfinite(high) and low <= high):
        raise ValueError("a step's range against css keeps low <= high, both finite")


@dataclass(frozen=True)
class Snapshot:
    """The thresholds in force on a session's day, as confirmed (spec 3.1).

    `ftp` in watts and `lthr` in beats per minute, both the bike's;
    `threshold_pace` the run's threshold pace in seconds per kilometre; `css`
    the swim's critical swim speed as a pace, in seconds per 100 m; `run_lthr`
    the run's LTHR in beats per minute, which only a run's heart rate ceiling
    reads (`PlannedHrCeiling`; the Norwegian step of stage 3).

    Any may be missing: an athlete who has confirmed no LTHR yet can still be
    given rides by power. Whether a step's own anchor is there is the
    validator's (`S-TARGET`).
    """

    ftp: float | None
    lthr: float | None
    threshold_pace: float | None = None
    css: float | None = None
    run_lthr: float | None = None

    def __post_init__(self) -> None:
        _positive(self.ftp, "ftp")
        _positive(self.lthr, "lthr")
        _positive(self.threshold_pace, "threshold_pace")
        _positive(self.css, "css")
        _positive(self.run_lthr, "run_lthr")


@dataclass(frozen=True)
class PlannedHrCeiling:
    """A heart rate a work step stays at or below (spec 9.5; the Norwegian step of stage 3).

    `below_lthr` is how many beats below the LTHR of the session's sport, as
    its template says: a whole number, at least 1. `beats` is the ceiling in
    beats per minute against the snapshot's LTHR of that sport
    (`app.planner.targets.hr_ceiling_beats`), a whole number, or None when the
    snapshot holds no such LTHR. Whether `beats` is what the snapshot gives and
    within sane bounds is the validator's (`S-TARGET`), not checked here.
    """

    below_lthr: int
    beats: int | None

    def __post_init__(self) -> None:
        if not _whole(self.below_lthr) or self.below_lthr < 1:
            raise ValueError("a heart rate ceiling is a whole number of beats below LTHR, from 1")
        if self.beats is not None and not _whole(self.beats):
            raise ValueError("a heart rate ceiling's beats are a whole number, or none")


@dataclass(frozen=True)
class PlannedStep:
    """A stretch of a session at one target, resolved against the session's snapshot.

    `range` is the target as its anchor measures it, the smaller number first
    (`TargetRange`): 0 < low <= high against FTP, LTHR or threshold pace;
    low <= high, either end possibly zero or below, against CSS.

    `power_equivalent` is the range of FTP an LTHR step stands for, from which
    the planned load of a ride by heart rate is worked out (spec 8.5): there
    exactly when the anchor is LTHR, as in a methodology file (spec 9.2).

    `metres` is the length of a step measured by distance, which only a step
    against CSS may be; `seconds` is then the time the step takes
    (`app.planner.targets.seconds_by_distance`). Every step has its seconds.

    `hr_ceiling` is the heart rate the step stays at or below, or None: only a
    work step has one, and never one against CSS or LTHR (a swim has none, and
    a target by heart rate needs none), as in a methodology file (spec 9.5).
    """

    kind: StepKind
    seconds: int
    anchor: Anchor
    range: TargetRange
    power_equivalent: Fractions | None
    resolved: Resolved
    metres: int | None = None
    hr_ceiling: PlannedHrCeiling | None = None

    def __post_init__(self) -> None:
        if self.kind not in get_args(StepKind):
            raise ValueError("a step's kind is warmup, work, recovery or cooldown")
        if not _whole(self.seconds) or self.seconds < 1:
            raise ValueError("a step lasts a whole number of seconds, at least one second")
        if self.anchor not in get_args(Anchor):
            raise ValueError("a step's anchor is ftp, lthr, threshold_pace or css")
        if self.anchor == "css":
            _offsets(self.range)
        else:
            _fractions(self.range, "range")
        if self.anchor == "lthr" and self.power_equivalent is None:
            raise ValueError("a step at lthr has a power_equivalent")
        if self.anchor != "lthr" and self.power_equivalent is not None:
            raise ValueError("only a step at lthr has a power_equivalent")
        if self.power_equivalent is not None:
            _fractions(self.power_equivalent, "power_equivalent")
        low, high = self.resolved
        if not (_whole(low) and _whole(high) and low <= high):
            raise ValueError("a step's resolved numbers are whole, low <= high")
        if self.metres is not None:
            if not _whole(self.metres) or self.metres < 1:
                raise ValueError("a step's metres are a whole number, at least 1, or none")
            if self.anchor != "css":
                raise ValueError("only a step at css is measured in metres")
        if self.hr_ceiling is not None:
            if not isinstance(self.hr_ceiling, PlannedHrCeiling):
                raise ValueError("a step's heart rate ceiling is a PlannedHrCeiling, or none")
            if self.kind != "work":
                raise ValueError("only a work step has a heart rate ceiling")
            if self.anchor in ("css", "lthr"):
                raise ValueError("a step at css or lthr has no heart rate ceiling")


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


@dataclass(frozen=True)
class Written:
    """What the coach wrote of a session it wrote itself (step C4 of the coach): the title
    the session is shown by and the purpose its page shows, each one line
    (`WRITTEN_TITLE_MAX`, `WRITTEN_PURPOSE_MAX`). Its steps are the session's own."""

    title: str
    purpose: str

    def __post_init__(self) -> None:
        if not one_line(self.title, WRITTEN_TITLE_MAX):
            raise ValueError("a written session's title is one line of 1 to 60 characters")
        if not one_line(self.purpose, WRITTEN_PURPOSE_MAX):
            raise ValueError("a written session's purpose is one line of 1 to 240 characters")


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

    Its environment is one of its sport's, and every step, inside a repeat too,
    is against one of its sport's anchors (`ENVIRONMENTS`, `ANCHORS`).

    `level` is the index of the template's level, or None for a template
    without levels; `category` is the template's. `reason` says why the
    session is in its week (spec 10.1): `key` for a key session, and only for
    one; `long` or `fill` for any other. `load` is the planned load,
    which the week builder works out (step 10) and the validator only reads.
    `snapshot` holds the thresholds the targets were resolved against (spec
    10.2 step 7).

    `brick` is the session's place among the legs of its day's brick, from 1,
    or None for a session that is no leg (`app.athlete.bricks`; the athlete,
    2026-12-07, the brick step of stage 3). A brick has at most three legs.
    Whether the legs of a day make a brick is the validator's (`S-BRICK`).

    `template_id` names the methodology's template the session was made from, or
    is None for a session the coach wrote (step C4 of the coach), whose `written`
    holds its title and purpose: exactly one of the two is set. A written session
    has no level; its category, key and reason are worked out from its steps
    (`app.planner.written`).
    """

    day: date
    start: time
    sport: Sport
    environment: Environment
    template_id: str | None
    level: int | None
    key: bool
    reason: Reason
    category: Category
    steps: tuple[Item, ...]
    load: float
    snapshot: Snapshot
    brick: int | None = None
    written: Written | None = None

    def __post_init__(self) -> None:
        if self.start.tzinfo is not None or self.start.microsecond:
            raise ValueError("a session's start is a whole second on a clock with no zone")
        if self.sport not in get_args(Sport):
            raise ValueError("a session's sport is one the plan knows")
        if self.environment not in ENVIRONMENTS[self.sport]:
            raise ValueError("a session's environment is one of its sport's")
        if (self.template_id is None) == (self.written is None):
            raise ValueError("a session names its template or is written, one of the two")
        if self.template_id is not None and not self.template_id.strip():
            raise ValueError("a session names its template")
        if self.written is not None:
            if not isinstance(self.written, Written):
                raise ValueError("a written session's text is a Written")
            if self.level is not None:
                raise ValueError("a written session has no level")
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
        if any(one.anchor not in ANCHORS[self.sport] for one in flat_steps(self.steps)):
            raise ValueError("a session's steps are against its sport's anchors")
        if not (math.isfinite(self.load) and self.load >= 0):
            raise ValueError("a session's load is a number from zero")
        if self.brick is not None and (
            not _whole(self.brick) or not 1 <= self.brick <= BRICK_LEGS_MAX
        ):
            raise ValueError("a session's place in a brick is a whole number from 1 to 3, or none")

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


# An event's priority, as the athlete gives it (spec 3.2). Written here again
# rather than read from `app.athlete.goals.Priority`, which would bring the
# tables into the pure planner.
EventPriority = Literal["A", "B", "C"]


@dataclass(frozen=True)
class EventDay:
    """An event as the planner reads it: its day, its priority and its lighter days.

    `light_days` is how many days just before a B event's day are lighter days
    (step 15 of stage 3, decided by the athlete on 2026-12-08): a whole number,
    0 or more, and 0 for an A or a C event, which have none. How many a B event
    may have is the goal's rule, not this one's. What the days mean is
    `app.planner.events`.
    """

    day: date
    priority: EventPriority
    light_days: int = 0

    def __post_init__(self) -> None:
        if self.priority not in get_args(EventPriority):
            raise ValueError("an event's priority is A, B or C")
        if not _whole(self.light_days) or self.light_days < 0:
            raise ValueError("an event's lighter days are a whole number from 0")
        if self.light_days > 0 and self.priority != "B":
            raise ValueError("only a B event has lighter days")


@dataclass(frozen=True)
class MarkerGoalRead:
    """A marker goal as the planner reads it (step 16 of stage 3, part 2).

    `marker` is the threshold it raises, `sport` that threshold's sport
    (`app.athlete.markers.MARKERS`), `day` the day that names its test week and
    `focus_weeks` how many weeks its focus block lasts, ending with that week: a
    whole number from 1. How long a block may be is the goal's rule
    (`app.athlete.goals`), not this one's, as `EventDay` leaves the bounds of
    its lighter days to the goals. What the goal means for a plan is
    `app.planner.focus`.
    """

    marker: Marker
    sport: Sport
    day: date
    focus_weeks: int

    def __post_init__(self) -> None:
        if not isinstance(self.marker, str) or self.marker not in MARKERS:
            raise ValueError("a marker goal's marker is ftp, threshold_pace or css")
        if self.sport != MARKERS[self.marker]:
            raise ValueError("a marker goal's sport is its marker's")
        if not isinstance(self.day, date) or isinstance(self.day, datetime):
            raise ValueError("a marker goal's day is a date")
        if not _whole(self.focus_weeks) or self.focus_weeks < 1:
            raise ValueError("a marker goal's focus block is a whole number of weeks from 1")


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
