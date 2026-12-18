"""The outline of a plan: its phases and, week by week, the load each week aims at (spec 10.1).

`build_outline` is pure and deterministic: the same inputs give an equal
outline. It reads the methodology through its primitives (`StepCycle`,
`Taper`) and its lengths (`LoadedMethodology.weeks`), and projects fitness with
the formula of spec 8.6 (`app.athlete.fitness.averaged`); it does no
arithmetic of theirs again. Where the reference load and the fitness come from
is the caller's (step 11).

What the spec left open was settled on 2026-12-03 (step 9 of stage 2), and
spec 10.2 says each point, and which the athlete decided.

- Weeks (spec 10.2) run Monday to Sunday (`app.athlete.week`): from the first
  week to the event's week, to a marker goal's test week with one, or
  `WEEKS_WITHOUT_EVENT` without either.
- Phases (spec 9.2, 10.2) are counted back from the event: the taper takes at
  most its weeks, keeping its last ones when it is cut short; then the peak,
  then the build, each what is left up to its length; the base takes the rest.
  A phase of no weeks is left out. Without an event the outline is one base,
  or two with a marker goal (below).
- A week before the taper is a build or a recovery week by its place in the
  cycle (spec 10.2): with an event, week n counted back from the taper (1 is
  the week just before it) has the place (build_weeks - n) mod the cycle's
  length, so the week before the taper is the last build week of a cycle;
  without one, the first week has the place `first_position` and the places
  run forward.
- A marker goal (step 16 of stage 3, part 2, approved by the athlete on
  2026-12-10; its rules are `app.planner.focus`) makes every week a base week.
  The outline is a plain base up to the day before the goal's focus block and a
  base with the goal's sport as its `focus` from the block's first day to the
  test week's Sunday, or that one phase alone when the block began at or
  before the first week: a block cut short at its start is not refused. The
  test week is the last place of a cycle, a recovery week, and week n counted
  back from it (0 is the test week) has the place (length - 1 - n) mod the
  cycle's length.
- A marker goal beside an A event (step 17 of stage 3, part 2, approved by the
  athlete on 2026-12-11) changes nothing but the phases' focus: the weeks, their
  phases, places, kinds and loads are the event's. A phase is split where the
  focus begins and ends (`app.planner.focus.focus_beside_event`: weeks of the
  block in a base or a build, never the event's week). `cycle_week` answers a
  week's phase and kind in an event's cycle by the same counting, without an
  outline.
- The week after the week of an A event (decided by the athlete on 2026-12-10,
  step 17 of stage 3, pick 3) is a recovery week when it is the outline's first
  week, whatever its place, unless it is a taper week; the weeks after it keep
  their places. The plan's events reach from the Monday before its first week
  (`app.planner.reads.events_span`), so such an event is among `events`.
- Loads (spec 10.2) walk forward from the reference load, which stands in for
  the last build week before the outline. A build week is the last build week
  raised by its phase's cycle, a recovery week that week eased by it. The first
  taper week is its factor times the last build week; each later one the taper
  week before it times the ratio of their factors. The event's week aims at its
  planned days' share of a full week.
- B and C events (decided by the athlete on 2026-12-08, step 15 of stage 3,
  part 2) weigh a week's days (`app.planner.events.day_weights`): a B or C
  event's day weighs nothing, a lighter day the file's last taper factor
  (`lighter_day_weight`), any other planned day one. Such a week aims at its
  weights added up over its planned days (`events_ratio`) of what it would aim
  at without its events, whichever candidate set it. A week with no closed or
  lighter day among its planned days is weighed by them alone, exactly as before.
- Cuts (spec 10.2) take the lowest of the progression, the most the phase's
  ramp allows, and the phase's ceiling when it has one. What later weeks build
  on is the value as cut.

The week brief (decided by the athlete on 2026-12-08) may set the first week's
load (`OutlineInputs.first_target`): that week aims at it, `set_by` says
`brief`, and the weeks after follow from it as from any first week's target.
`first_week` says what the methodology would fill in that week and the most it
would ask of it; the caller checks a brief against that most before it builds
the outline. A load a brief asks above it, the athlete's or since step C4 of the
coach the coach's, is taken as typed (`OutlineInputs.first_target_as_typed`;
decided by the athlete on 2026-12-11), unless the week aims at nothing.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import groupby, pairwise
from typing import Literal, get_args

from app.athlete.fitness import FITNESS_DAYS, averaged
from app.athlete.week import DAYS_IN_A_WEEK, Week, week_of
from app.methodology.loader import LoadedMethodology
from app.methodology.primitives import MaxFitnessRampPerWeek, StepCycle, Taper
from app.methodology.schema import PHASE_NAMES, Methodology, PhaseName, Sport
from app.planner import focus
from app.planner.events import after_an_a_event, day_weights
from app.planner.model import EventDay, MarkerGoalRead

# How many weeks an outline without an event runs (spec 10.2).
WEEKS_WITHOUT_EVENT = 8

# Two values within this of each other are tied, and the one first in the
# order progression, ramp, ceiling sets the week (spec 10.2). It is the
# validator's allowance on a bound (`app.validation.week.ON_THE_BOUND`), so a
# tie taken by the progression never puts a week over its ramp.
TIED = 1e-9

WeekKind = Literal["build", "recovery", "taper"]
# `brief`: the week's load was set in its brief (the week brief, decided by the
# athlete on 2026-12-08); only the first week of an outline can be.
SetBy = Literal["progression", "ramp", "ceiling", "brief"]

# The phases a step cycle runs through: every one but the taper (spec 9.4).
_CYCLED: tuple[PhaseName, ...] = ("base", "build", "peak")
# The phases that may have a marker goal's focus: a base, or beside an A event a build
# (step 17 of stage 3, part 2, ruling 6 and the checker's ruling R-a).
_FOCUSED: tuple[PhaseName, ...] = ("base", "build")


def _number(value: object) -> bool:
    # True and False are numbers to Python, and never a load or a fitness.
    return isinstance(value, int | float) and not isinstance(value, bool)


def _whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _from_zero(value: float, what: str) -> None:
    if not (_number(value) and math.isfinite(value) and value >= 0):
        raise ValueError(f"{what} is a finite number from zero")


def _a_whole_week(week: Week) -> bool:
    return week == week_of(week.first_day)


def planned_days(week: Week, event_day: date | None) -> int:
    """The days of a week that are planned: those before the event in its week, else all seven.

    An event on Monday leaves its week none; on Sunday, six.
    """
    if event_day is not None and week.first_day <= event_day <= week.last_day:
        return (event_day - week.first_day).days
    return DAYS_IN_A_WEEK


def weeks_counted(
    first_week: Week, event_day: date | None, goal: MarkerGoalRead | None = None
) -> int:
    """How many weeks an outline from `first_week` runs: up to the week of its A event
    `event_day`, that week included, or `WEEKS_WITHOUT_EVENT` without one (spec 10.2).

    With a marker goal `goal` and no A event (step 16 of stage 3, part 2), up to
    its test week, that week included; beside an A event (step 17 of stage 3,
    part 2) up to the event's week, as without the goal. The outline lays out its
    weeks by it, and what Generate reads over a plan's weeks asks it too
    (`app.planner.reads.events_span`), so the two cannot differ.
    """
    if goal is not None and event_day is None:
        return (focus.test_week(goal).first_day - first_week.first_day).days // DAYS_IN_A_WEEK + 1
    if event_day is None:
        return WEEKS_WITHOUT_EVENT
    return (week_of(event_day).first_day - first_week.first_day).days // DAYS_IN_A_WEEK + 1


def share_of(days: int, weights: Sequence[float] | None) -> float:
    """The share of a full week a week aims at: its `days` planned days over seven, or with
    weights (`app.planner.events.day_weights`) its weights added up over seven.

    Every target scaled to a week, or put back in full-week terms, asks this.
    """
    if weights is None:
        return days / DAYS_IN_A_WEEK
    return sum(weights) / DAYS_IN_A_WEEK


def events_ratio(days: int, weights: Sequence[float]) -> float:
    """What a week with weights aims at, as a share of what it would aim at without its
    B and C events: its weights added up over its `days` planned days (above 0).

    The athlete's rule is about the week's target (2026-12-08): the outline works
    the week out as without its events, every candidate and the one that sets it,
    then takes this share of it (`_weighed`); B-TAPER divides by it to compare the
    week as without its events. The sum of the weights over the planned days is
    one division, so weights that come to the planned days give exactly 1.
    """
    return sum(weights) / days


def spread(target: float, days: int, weights: Sequence[float] | None = None) -> tuple[float, ...]:
    """A week's daily loads: the target evenly over its first `days` days, zero on the rest.

    How a week's load is spread for the ramp, in the builder and the validator
    alike (spec 10.2, 11.1). A week of no planned days has no load on any day.
    With weights, each day carries the target over the weights added up times
    its own weight, and a week whose weights add up to 0 has no load on any day.
    """
    if weights is None:
        share = target / days if days else 0.0
        return tuple(share if day < days else 0.0 for day in range(DAYS_IN_A_WEEK))
    total = sum(weights)
    return tuple((target / total) * weight if total else 0.0 for weight in weights)


def fitness_after(fitness: float, loads: Sequence[float]) -> float:
    """Fitness after the days of `loads`, from `fitness` on the day before (spec 8.6)."""
    for load in loads:
        fitness = averaged(fitness, load, FITNESS_DAYS)
    return fitness


def most_under_ramp(fitness: float, ramp: float, days: int) -> float:
    """The most load a week can carry with a gain of fitness of at most `ramp`, found exactly.

    The gain after the week's Sunday is linear in its load L: drift + slope x L,
    where drift is the gain of a week of no load from `fitness` and slope the
    gain of a load of 1 from a fitness of 0, both stepped by `fitness_after`
    over the week spread by `spread`. So the most is (ramp - drift) / slope.
    `days` is at least one.
    """
    drift = fitness_after(fitness, spread(0.0, days)) - fitness
    slope = fitness_after(0.0, spread(1.0, days))
    return (ramp - drift) / slope


def lighter_day_weight(methodology: LoadedMethodology) -> float:
    """What a lighter day before a B event weighs in its week's target, as a share of a day.

    The taper's last factor (`Taper.last_factor`), decided by the athlete on
    2026-12-08. A file whose taper phase keeps the step cycle has no taper and
    so no factor to read: a lighter day then weighs 1, since the plan makes up
    no number a file does not hold (D1). The B event's day alone, at 0, lowers
    that week's target, and the lighter days are still held to their least by
    W-EVENT (a ruling of the checker, 2026-12-09).
    """
    weekly_load = methodology.phase("taper").progression.weekly_load
    return weekly_load.last_factor() if isinstance(weekly_load, Taper) else 1.0


def step_cycle(phase: Methodology) -> StepCycle:
    """The step cycle a phase loads by; ValueError when it loads by anything else."""
    weekly_load = phase.progression.weekly_load
    if not isinstance(weekly_load, StepCycle):
        raise ValueError("the base, build and peak load by a step cycle")
    return weekly_load


@dataclass(frozen=True)
class OutlineInputs:
    """What an outline is built from.

    `event_day` is the day of an A event, None for the base and for B and C
    events (spec 10.1). `reference_load` is the completed load of the last
    build week before the outline, `fitness` the fitness on the day before the
    first week, and `ceilings`, by phase, the most load a week of that phase can
    carry (`app.planner.ceiling` works them out); a phase it does not name has
    no ceiling. `first_position` is the first week's place in the cycle without
    an event, and 0 with one (spec 10.1). `first_target` is the load the first
    week aims at when its brief sets one, None when the methodology fills it
    (the week brief, decided by the athlete on 2026-12-08). `first_target_as_typed`
    says that `first_target` is a load a brief asked above the most of
    `first_week` and is taken as typed (decided by the athlete on 2026-12-11), False by
    default; only with a `first_target`. `events` are the
    events near the outline's weeks, of any priority, read by their day: the
    days of B and C events and the lighter days before a B event weigh its
    weeks' days (step 15 of stage 3, part 2); none by default. `goal` is the
    marker goal the plan reads (`app.planner.focus.read_for`, the caller's to
    ask, since the outline does not know the sports), None by default: with one
    its test week is not before the first week, and `first_position` is 0,
    since the places come from counting back from the test week (step 16 of
    stage 3, part 2), or from the event beside one. Beside an A event its test
    week is not after the event's week (`app.planner.focus.read_beside_event`,
    step 17 of stage 3, part 2).

    `raise_held` holds the raise for the first week (step 7 of stage 4, ruling 2 of the
    checker): when that week is a build week, the progression aims it at the reference
    load itself, not the reference load raised by its cycle. The ramp and the ceiling
    still cut it, a brief's `first_target` still wins, a recovery or a taper first week
    is unchanged, and the weeks after build on the first week's target as always. False
    by default. The weekly rules set it after a week above its target
    (`app.adaptation.weekly.Basis.raise_held`).
    """

    methodology: LoadedMethodology
    first_week: Week
    event_day: date | None
    reference_load: float
    fitness: float
    ceilings: Mapping[PhaseName, float] = field(default_factory=dict)
    first_position: int = 0
    first_target: float | None = None
    first_target_as_typed: bool = False
    events: tuple[EventDay, ...] = ()
    goal: MarkerGoalRead | None = None
    raise_held: bool = False

    def __post_init__(self) -> None:
        if not _a_whole_week(self.first_week):
            raise ValueError("the first week runs from a Monday to the Sunday after it")
        if self.event_day is not None and self.event_day < self.first_week.first_day:
            raise ValueError("the event is not before the first week")
        _from_zero(self.reference_load, "the reference load")
        _from_zero(self.fitness, "the fitness")
        for name, ceiling in self.ceilings.items():
            if name not in PHASE_NAMES:
                raise ValueError("a ceiling is for a phase: base, build, peak or taper")
            _from_zero(ceiling, "a phase's ceiling")
        cycle = step_cycle(self.methodology.methodology)
        for name in _CYCLED:
            step_cycle(self.methodology.phase(name))
        length = cycle.params.build_weeks + cycle.params.recovery_weeks
        if not _whole(self.first_position) or not 0 <= self.first_position < length:
            raise ValueError(
                "the first_position is a place in the cycle, from 0 to below its length"
            )
        if self.event_day is not None and self.first_position != 0:
            raise ValueError(
                "with an event the places come from counting back: first_position is 0"
            )
        if self.first_target is not None:
            _from_zero(self.first_target, "the first week's target")
        if not isinstance(self.raise_held, bool):
            raise ValueError("whether the first week's raise is held is true or false")
        if not isinstance(self.first_target_as_typed, bool):
            raise ValueError("whether the first week's target is taken as typed is true or false")
        if self.first_target_as_typed and self.first_target is None:
            raise ValueError("only a first week's target is taken as typed")
        if not isinstance(self.events, tuple) or not all(
            isinstance(one, EventDay) for one in self.events
        ):
            raise ValueError("the events are a tuple of EventDay")
        if self.goal is not None:
            if not isinstance(self.goal, MarkerGoalRead):
                raise ValueError("the goal is a MarkerGoalRead")
            if self.event_day is not None and not focus.read_beside_event(
                self.goal, self.event_day
            ):
                raise ValueError("the goal's test week is not after the A event's week")
            if focus.test_week(self.goal).first_day < self.first_week.first_day:
                raise ValueError("the goal's test week is not before the first week")
            if self.first_position != 0:
                raise ValueError(
                    "with a goal the places come from counting back: first_position is 0"
                )


@dataclass(frozen=True)
class PlanPhase:
    """A phase of the outline, from its first day to its last, both included.

    `focus` is the sport of a marker goal's focus block, on a base phase (step
    16 of stage 3, part 2) or, beside an A event, a build phase (step 17 of
    stage 3, part 2), never a peak or a taper; None otherwise and by default.
    """

    name: PhaseName
    first_day: date
    last_day: date
    focus: Sport | None = None

    def __post_init__(self) -> None:
        if self.name not in PHASE_NAMES:
            raise ValueError("a phase is base, build, peak or taper")
        if self.last_day < self.first_day:
            raise ValueError("a phase ends on or after the day it starts")
        if self.focus is not None:
            if self.focus not in get_args(Sport):
                raise ValueError("a phase's focus is a sport: bike, run or swim")
            if self.name not in _FOCUSED:
                raise ValueError("only a base or a build phase has a focus")


@dataclass(frozen=True)
class OutlineWeek:
    """One week of the outline: its phase, its kind, its planned days and the load it aims at.

    `set_by` names which of the progression, the ramp and the ceiling gave the
    target (spec 10.2), or `brief` when the week's brief set it. `weights` are
    what its seven days weigh (`app.planner.events.day_weights`), None when
    every planned day weighs one; a week whose weights add up to 0 aims at no
    load, as a week of no planned days.
    """

    week: Week
    phase: PhaseName
    kind: WeekKind
    planned_days: int
    target_load: float
    set_by: SetBy
    weights: tuple[float, ...] | None = None

    def __post_init__(self) -> None:
        if not _a_whole_week(self.week):
            raise ValueError("an outline week runs from a Monday to the Sunday after it")
        if self.phase not in PHASE_NAMES:
            raise ValueError("a week's phase is base, build, peak or taper")
        if self.kind not in get_args(WeekKind):
            raise ValueError("a week's kind is build, recovery or taper")
        if not _whole(self.planned_days) or not 0 <= self.planned_days <= DAYS_IN_A_WEEK:
            raise ValueError("a week's planned days are a whole number from 0 to 7")
        _from_zero(self.target_load, "a week's target")
        if self.planned_days == 0 and self.target_load != 0:
            raise ValueError("a week with no planned days aims at no load")
        if self.set_by not in get_args(SetBy):
            raise ValueError("a week's target is set by progression, ramp, ceiling or brief")
        if self.weights is not None:
            if (
                not isinstance(self.weights, tuple)
                or len(self.weights) != DAYS_IN_A_WEEK
                or not all(
                    _number(one) and math.isfinite(one) and 0 <= one <= 1 for one in self.weights
                )
            ):
                raise ValueError("a week's weights are seven finite numbers from 0 to 1")
            if any(one != 0 for one in self.weights[self.planned_days :]):
                raise ValueError("a day that is not planned weighs nothing")
            if sum(self.weights) == 0 and self.target_load != 0:
                raise ValueError("a week whose days weigh nothing aims at no load")

    @property
    def aims_at_nothing(self) -> bool:
        """Whether the week aims at no load whatever is asked: it has no planned day, or its
        days weigh nothing (spec 10.2)."""
        return share_of(self.planned_days, self.weights) == 0


def spread_week(week: OutlineWeek) -> tuple[float, ...]:
    """An outline week's daily loads: its target spread by its own planned days and weights."""
    return spread(week.target_load, week.planned_days, week.weights)


@dataclass(frozen=True)
class Outline:
    """The phases and the weeks of a plan, up to the event, up to a marker goal's test week,
    or for `WEEKS_WITHOUT_EVENT`.

    The weeks follow one another; with an event, it is in the last week, and
    every week plans the days before it (`planned_days`). The phases are
    whatever they are: whether they hold together is the validator's
    (P-PHASES), so that it can find a fault in an outline the builder did not
    make.
    """

    phases: tuple[PlanPhase, ...]
    weeks: tuple[OutlineWeek, ...]
    event_day: date | None

    def __post_init__(self) -> None:
        if not self.weeks:
            raise ValueError("an outline has at least one week")
        for earlier, later in pairwise(self.weeks):
            if later.week.first_day != earlier.week.first_day + timedelta(days=DAYS_IN_A_WEEK):
                raise ValueError("an outline's weeks follow one another")
        last = self.weeks[-1].week
        if self.event_day is not None and not last.first_day <= self.event_day <= last.last_day:
            raise ValueError("the event is in the outline's last week")
        for one in self.weeks:
            if one.planned_days != planned_days(one.week, self.event_day):
                raise ValueError(
                    "a week's planned days are the days before the event in its week, else seven"
                )


def _phase_counted_back(methodology: LoadedMethodology, ahead: int) -> PhaseName:
    """The phase of a week `ahead` weeks before the event's week (0 is that week), counted
    back from the event (spec 10.2): the taper takes the last of its weeks, then the peak,
    then the build, each its length; the base the rest. A week of the outline has the
    same phase whatever the outline's first week, since the base takes what is left."""
    for name in ("taper", "peak", "build"):
        length = methodology.weeks(name) or 0
        if ahead < length:
            return name
        ahead -= length
    return "base"


def _place_counted_back(build_weeks: int, length: int, ahead: int, taper_weeks: int) -> int:
    """The place in the cycle of a week before the taper `ahead` weeks before the event's
    week, with `taper_weeks` taper weeks (spec 10.2): week n counted back from the taper
    (1 is the week just before it, n = ahead + 1 - taper_weeks) has the place
    (build_weeks - n) mod the cycle's `length`."""
    return (build_weeks - (ahead + 1 - taper_weeks)) % length


def _phase_of_each_week(methodology: LoadedMethodology, count: int, event: bool) -> list[PhaseName]:
    """Each week's phase, counted back from the event (spec 10.2, `_phase_counted_back`);
    every one a base without one, a marker goal's weeks with no event included."""
    if not event:
        return ["base"] * count
    return [_phase_counted_back(methodology, count - 1 - index) for index in range(count)]


def _phases(
    names: list[PhaseName],
    weeks: list[Week],
    last_day: date,
    focuses: list[Sport | None] | None = None,
) -> tuple[PlanPhase, ...]:
    """The phases of the weeks: each from its first Monday to its last Sunday, the last to
    `last_day`. Phases change on Mondays.

    With `focuses`, each week's focus (step 17 of stage 3, part 2, ruling 6), a phase
    is split where the focus begins and ends: weeks in a row of one name and one focus
    make one phase. Without, every week's focus is None."""
    marks = focuses if focuses is not None else [None] * len(names)
    phases: list[PlanPhase] = []
    index = 0
    for (name, sport), group in groupby(zip(names, marks, strict=True)):
        length = len(list(group))
        phases.append(
            PlanPhase(name, weeks[index].first_day, weeks[index + length - 1].last_day, sport)
        )
        index += length
    last = phases[-1]
    phases[-1] = PlanPhase(last.name, last.first_day, last_day, last.focus)
    return tuple(phases)


def _goal_phases(goal: MarkerGoalRead, weeks: list[Week]) -> tuple[PlanPhase, ...]:
    """The phases with a marker goal: a plain base up to the day before its block, when the
    block begins after the first week's Monday, then a base with the goal's sport as its
    focus to the test week's Sunday, the outline's last day."""
    first, last = weeks[0].first_day, weeks[-1].last_day
    block = focus.block_first_day(goal)
    if block > first:
        return (
            PlanPhase("base", first, block - timedelta(days=1)),
            PlanPhase("base", block, last, goal.sport),
        )
    return (PlanPhase("base", first, last, goal.sport),)


def _lowest(candidates: list[tuple[SetBy, float]]) -> tuple[SetBy, float]:
    """The lowest value, and whose it is; within `TIED` of it, the first in order."""
    lowest = min(value for _, value in candidates)
    return next((name, value) for name, value in candidates if value <= lowest + TIED)


@dataclass(frozen=True)
class _Layout:
    """What an outline's inputs lay out before any load: its weeks, each one's phase, the
    phases, and what places a week in the cycle and the taper. With a marker goal, the
    weeks end with its test week, which is the last of them."""

    weeks: tuple[Week, ...]
    names: tuple[PhaseName, ...]
    phases: tuple[PlanPhase, ...]
    build_weeks: int
    length: int
    before_taper: int
    taper: Taper | None
    first_factor: int


def _layout(inputs: OutlineInputs) -> _Layout:
    loaded = inputs.methodology
    event = inputs.event_day
    first = inputs.first_week.first_day
    count = weeks_counted(inputs.first_week, event, inputs.goal)
    weeks = [week_of(first + timedelta(weeks=index)) for index in range(count)]
    names = _phase_of_each_week(loaded, count, event is not None)
    if inputs.goal is not None and event is None:
        phases = _goal_phases(inputs.goal, weeks)
    elif inputs.goal is not None and event is not None:
        # Beside an A event the phases are the event's, split where the goal's focus
        # begins and ends (step 17 of stage 3, part 2, rulings 2 and 6).
        goal = inputs.goal
        focuses = [
            focus.focus_beside_event(goal, week, name, event)
            for week, name in zip(weeks, names, strict=True)
        ]
        phases = _phases(names, weeks, event, focuses)
    else:
        phases = _phases(names, weeks, event if event is not None else weeks[-1].last_day)

    file_cycle = step_cycle(loaded.methodology).params
    taper_weeks = names.count("taper")
    weekly_load = loaded.phase("taper").progression.weekly_load
    return _Layout(
        weeks=tuple(weeks),
        names=tuple(names),
        phases=phases,
        build_weeks=file_cycle.build_weeks,
        length=file_cycle.build_weeks + file_cycle.recovery_weeks,
        before_taper=count - taper_weeks,
        # A taper phase that loads by a step cycle lasts no weeks (`LoadedMethodology.weeks`).
        taper=weekly_load if isinstance(weekly_load, Taper) else None,
        # The taper's first week in the outline: its last weeks are kept when cut short.
        first_factor=(loaded.weeks("taper") or 0) - taper_weeks,
    )


@dataclass(frozen=True)
class CycleWeek:
    """A week's phase and kind in the cycle of a plan towards an A event (`cycle_week`)."""

    phase: PhaseName
    kind: WeekKind


def cycle_week(methodology: LoadedMethodology, event_day: date, week: Week) -> CycleWeek:
    """The phase and the kind `week` has in the outline of a plan whose A event is on
    `event_day`, without building an outline (step 17 of stage 3, part 2, ruling 10).

    By the outline's own counting back from the event (`_phase_counted_back`,
    `_place_counted_back`), which does not depend on where the outline starts: a
    taper week is `taper`, a week before the taper `build` or `recovery` by its
    place in its phase's step cycle. `week` is a whole week not after the event's
    week, else a `ValueError`; the methodology loads its base, build and peak by a
    step cycle, as the outline asks.

    It does not know the rule of the week after an A event (step 17 of stage 3,
    part 1, the athlete's pick 3): an outline whose first week comes after an A
    event makes that week a recovery week whatever its place, and this function
    answers the place's kind. The caller that needs that rule asks
    `app.planner.events.after_an_a_event` itself.
    """
    if not _a_whole_week(week):
        raise ValueError("the week runs from a Monday to the Sunday after it")
    event_week = week_of(event_day)
    if week.first_day > event_week.first_day:
        raise ValueError("the week is not after the event's week")
    ahead = (event_week.first_day - week.first_day).days // DAYS_IN_A_WEEK
    name = _phase_counted_back(methodology, ahead)
    if name == "taper" and isinstance(methodology.phase("taper").progression.weekly_load, Taper):
        return CycleWeek(name, "taper")
    file_cycle = step_cycle(methodology.methodology).params
    place = _place_counted_back(
        file_cycle.build_weeks,
        file_cycle.build_weeks + file_cycle.recovery_weeks,
        ahead,
        methodology.weeks("taper") or 0,
    )
    recovery = step_cycle(methodology.phase(name)).is_recovery_week(place)
    return CycleWeek(name, "recovery" if recovery else "build")


def _progression(
    inputs: OutlineInputs,
    layout: _Layout,
    index: int,
    last_build: float,
    taper_before: tuple[float, float] | None,
) -> tuple[WeekKind, float, float]:
    """Week `index`'s kind, its load by the progression in full-week terms, and its taper
    factor (1.0 unless a taper week), from the last build week and the taper week before.

    With a marker goal and no A event the places are counted back from its test week,
    the last week, which takes the cycle's last place; beside an A event they are the
    event's, and the goal moves none (step 17 of stage 3, part 2, ruling 3). A first
    week that comes after an A event
    (`after_an_a_event`) and is not a taper week is a recovery week, whatever its
    place, with or without an A event ahead or a marker goal. A first build week whose
    raise is held (`OutlineInputs.raise_held`) aims at the last build week itself, the
    reference load (step 7 of stage 4, ruling 2 of the checker)."""
    name = layout.names[index]
    kind: WeekKind
    factor = 1.0
    if name == "taper" and layout.taper is not None:
        kind = "taper"
        factor = layout.taper.factor(layout.first_factor + index - layout.before_taper)
        if taper_before is None:
            full = factor * last_build
        else:
            full = taper_before[0] * factor / taper_before[1]
    else:
        cycle = step_cycle(inputs.methodology.phase(name))
        if inputs.goal is not None and inputs.event_day is None:
            place = focus.place_of(inputs.goal, layout.weeks[index], layout.length)
        elif inputs.event_day is not None:
            count = len(layout.weeks)
            place = _place_counted_back(
                layout.build_weeks, layout.length, count - 1 - index, count - layout.before_taper
            )
        else:
            place = (inputs.first_position + index) % layout.length
        if cycle.is_recovery_week(place) or (
            index == 0 and after_an_a_event(inputs.events, layout.weeks[0])
        ):
            # The week after an A event's week is a recovery week whatever its counted
            # place (the athlete's pick 3 of 2026-12-10); the weeks after keep theirs.
            kind = "recovery"
            full = cycle.recovery_load(last_build)
        else:
            kind = "build"
            full = (
                last_build
                if index == 0 and inputs.raise_held
                else cycle.next_build_load(last_build)
            )
    return kind, full, factor


def _weights(inputs: OutlineInputs, week: Week, days: int) -> tuple[float, ...] | None:
    """What a week's days weigh, by the events near it (`day_weights`)."""
    return day_weights(week.days, days, inputs.events, lighter_day_weight(inputs.methodology))


def _candidates(
    inputs: OutlineInputs, name: PhaseName, full: float, days: int, fitness: float
) -> list[tuple[SetBy, float]]:
    """A week's candidate targets as without its B and C events, in the order progression,
    ramp, ceiling: the progression's `full` in proportion to its planned `days` (at least
    one), the most its phase's ramp allows from `fitness`, and its phase's ceiling in
    proportion, each when there is one. A week with weights takes `_weighed` of them."""
    share = share_of(days, None)
    candidates: list[tuple[SetBy, float]] = [("progression", full * share)]
    ramp = inputs.methodology.phase(name).constraint(MaxFitnessRampPerWeek)
    if ramp is not None:
        candidates.append(("ramp", most_under_ramp(fitness, ramp.value, days)))
    ceiling = inputs.ceilings.get(name)
    if ceiling is not None:
        candidates.append(("ceiling", ceiling * share))
    return candidates


def _weighed(value: float, days: int, weights: tuple[float, ...] | None) -> float:
    """A load of a week as without its B and C events, as its weights make it: unchanged
    with no weights, else times `events_ratio`.

    The ramp still holds (spec 8.6): the gain of fitness by Sunday is a drift plus
    each day's load times that day's coefficient, every coefficient above 0. Spread
    by its weights (`spread`), a weighed week carries on each day the plain week's
    load of that day times its weight, and no weight is above 1, so its gain is at
    most the plain week's, which its ramp's most holds.
    """
    if weights is None:
        return value
    return value * events_ratio(days, weights)


@dataclass(frozen=True)
class FirstWeek:
    """What the methodology fills in an outline's first week, and the most it would ask.

    `kind`, `planned_days`, `target` and `set_by` are what `build_outline` gives
    the first week when no load is asked. `most` is the most load the methodology
    would ask of the week (decided by the athlete on 2026-12-08): in a build week
    the lowest of what the ramp and the ceiling allow, None when its phase has
    neither; in a recovery or a taper week its own target; 0.0 in a week of no
    planned days, or whose days weigh nothing. Since 2026-12-11 (decided by the
    athlete) a load a brief asks above it is taken as typed and warned, the coach's
    too since step C4 of the coach, but in a week of no planned days or whose days weigh nothing
    (`app.planner.brief.above_most`).
    """

    kind: WeekKind
    planned_days: int
    target: float
    set_by: SetBy
    most: float | None


def first_week(inputs: OutlineInputs) -> FirstWeek:
    """What the methodology fills in the outline's first week, `first_target` not looked at."""
    layout = _layout(inputs)
    days = planned_days(layout.weeks[0], inputs.event_day)
    weights = _weights(inputs, layout.weeks[0], days)
    kind, full, _ = _progression(inputs, layout, 0, inputs.reference_load, None)
    if share_of(days, weights) == 0:
        # A week with no planned days, or whose days weigh nothing, aims at nothing
        # (spec 10.2).
        return FirstWeek(kind, days, 0.0, "progression", 0.0)
    candidates = _candidates(inputs, layout.names[0], full, days, inputs.fitness)
    set_by, plain = _lowest(candidates)
    target = _weighed(plain, days, weights)
    most: float | None
    if kind == "build":
        bounds = [value for name, value in candidates if name != "progression"]
        most = _weighed(min(bounds), days, weights) if bounds else None
    else:
        most = target
    return FirstWeek(kind, days, target, set_by, most)


def _first_aims(inputs: OutlineInputs) -> bool:
    """Whether the outline's first week aims at a load: it has a planned day whose day
    weighs something (spec 10.2)."""
    week = _layout(inputs).weeks[0]
    days = planned_days(week, inputs.event_day)
    return share_of(days, _weights(inputs, week, days)) != 0


def build_outline(inputs: OutlineInputs) -> Outline:
    """The outline the inputs give: its phases and each week's kind and target load.

    With `first_target` the first week aims at it and is set by `brief`; a
    `first_target` above `first_week`'s most by more than `TIED` is a
    `ValueError`, since the caller checks the brief first
    (`app.planner.brief.check`), unless it is taken as typed
    (`first_target_as_typed`, a load a brief asked; decided by the athlete on
    2026-12-11) and the first week aims at something. A first week of no planned
    days, or whose days weigh nothing, aims at 0.0 whatever its `first_target`,
    which that bound holds within `TIED` of it, and is still set by `brief`. A week whose days
    weigh nothing keeps its kind and its place in the cycle, and the weeks after
    it build on the last week that aimed at a load, as after a week of no
    planned days.
    """
    event = inputs.event_day
    if inputs.first_target is not None:
        most = first_week(inputs).most
        if (
            most is not None
            and inputs.first_target > most + TIED
            and not (inputs.first_target_as_typed and _first_aims(inputs))
        ):
            raise ValueError("the first week's target is above the most its brief may ask")
    layout = _layout(inputs)

    fitness = inputs.fitness
    # The last build week as cut, in full-week terms; the reference load stands in.
    last_build = inputs.reference_load
    # The taper week before, as cut and in full-week terms, with its factor.
    taper_before: tuple[float, float] | None = None
    built: list[OutlineWeek] = []
    for index, (week, name) in enumerate(zip(layout.weeks, layout.names, strict=True)):
        days = planned_days(week, event)
        weights = _weights(inputs, week, days)
        share = share_of(days, weights)
        kind, full, factor = _progression(inputs, layout, index, last_build, taper_before)

        set_by: SetBy
        if index == 0 and inputs.first_target is not None:
            # A week with no planned days, or whose days weigh nothing, aims at
            # nothing (spec 10.2), even when its brief asks a load within `TIED` of
            # 0, which the bound above lets by.
            set_by, target = "brief", inputs.first_target if share != 0 else 0.0
        elif share == 0:
            # A week with no planned days, or whose days weigh nothing, aims at
            # nothing (spec 10.2).
            set_by, target = "progression", 0.0
        else:
            # Worked out as without the week's B and C events, then weighed: the
            # target is that week's times one ratio, set by the same candidate.
            set_by, plain = _lowest(_candidates(inputs, name, full, days, fitness))
            target = _weighed(plain, days, weights)
        if share != 0:
            if kind == "build":
                last_build = target / share
            elif kind == "taper":
                taper_before = (target / share, factor)

        one = OutlineWeek(week, name, kind, days, target, set_by, weights)
        built.append(one)
        fitness = fitness_after(fitness, spread_week(one))

    return Outline(phases=layout.phases, weeks=tuple(built), event_day=event)
