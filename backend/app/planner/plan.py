"""The plan made from its inputs: the ceilings, the outline and the first week (step 11 of stage 2).

A pure function of what its caller read, `make_plan`: no table, no clock, no
request. Whoever calls it reads the athlete's inputs and the stored numbers
(`app.planner.reads`) and passes them in; storing what it makes is the
caller's.

The athlete decided on 2026-12-04 the points said to be decided here; a point
marked "a ruling" is the planner's of step 11, not the athlete's.

Since the week brief (stage 3) a plan may be made with a brief of its first
week (`PlanInputs.brief`): checked against the limits of that week
(`brief_reading`), its load is the first week's target and the rest is what
the week builder reads (`week_brief`). With no brief a week holds its bricks
every second week, as decided by the athlete on 2026-12-08.

A load a brief asks is taken as typed (decided by the athlete on 2026-12-11):
above the most the methodology would ask it is the first week's target, and the
week is built with W-RAMP a warning (`MadePlan.load_as_typed`,
`BuiltWeek.warnings`). Since step C4 of the coach a brief the coach fills is taken
the same way.

Since step B4 a plan may be made while a benchmark series runs
(`PlanInputs.benchmark`; the athlete's approval of 2026-12-30): its week is asked
for the benchmark ride when it is a week that wishes one (`benchmark_asked`, by
`app.planner.benchmarks.wished`: a recovery week), and whether the week made holds
it is `benchmark_left_out`. A plan made with none is the plan of before.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from typing import Literal

from app.athlete.availability import WEEKDAYS, Limits, Weekday, Window
from app.athlete.bricks import BRICKS, BrickKind
from app.athlete.preferences import Preferences
from app.athlete.split import SENTENCES as SPLIT_SENTENCES
from app.athlete.split import fault, names_exactly
from app.athlete.week import Week
from app.methodology import benchmark_rides
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import (
    PHASE_NAMES,
    FillTemplate,
    KeyTemplate,
    NamedFormat,
    PhaseName,
    Sport,
)
from app.methodology.threshold_tests import LoadedThresholdTests, ThresholdTest
from app.planner import benchmarks, focus
from app.planner import brief as briefs
from app.planner.brief import BriefCase, BriefLimits, WeekBrief, bricks_by_default, limits_of
from app.planner.ceiling import ceilings, why_empty
from app.planner.distance import hold_distance, planned_phase
from app.planner.doubles import wished
from app.planner.events import after_an_a_event
from app.planner.fill import planned_shares
from app.planner.model import EventDay, MarkerGoalRead, PlannedSession, Snapshot
from app.planner.outline import FirstWeek, Outline, OutlineInputs, build_outline, first_week
from app.planner.reads import cycle_weeks
from app.planner.week import (
    BIKE,
    SENTENCES,
    SPORTS,
    BuiltWeek,
    Refusal,
    RefusalCase,
    WeekInputs,
    build_week,
    hold_events,
)
from app.validation.violation import INVARIANTS, InvariantId

# Who filled a week's brief (the week brief, stage 3): the athlete, or the coach, whose
# draft the athlete generated from (step C3 of the coach).
BriefBy = Literal["athlete", "coach"]

# Whose the shares a week aims at with no brief are (events, stage 3): the athlete's own
# split, or the default (`SHARES` through `planned_shares`).
SharesBy = Literal["athlete", "default"]


@dataclass(frozen=True)
class Event:
    """The A event the outline counts back from."""

    name: str
    day: date


@dataclass(frozen=True)
class Before:
    """The week just before the one generated, as the newest plan that generated it left it.

    `plan` names that stored plan, and the copy of the inputs
    (`app.planner.stored.parameters`) holds it in place of the sessions. Its
    place is the plan's; its sessions, since step 11 of stage 3, are those that
    stand as edited, which the name alone does not say (spec R61).
    `position` is its place in the cycle when that plan had no event, None when
    it had one.
    """

    plan: str
    position: int | None
    sessions: tuple[PlannedSession, ...]

    def __post_init__(self) -> None:
        if not self.plan.strip():
            raise ValueError("a week before names the stored plan it comes from")


@dataclass(frozen=True)
class PlanInputs:
    """What a plan is made from.

    `template` is the weekly template, which the ceilings read; `windows` the
    generated week's days with the windows that hold on them. `fitness` is
    fitness on the day before the week. `series_last_day`, the day the stored
    daily series ends, is said on the screen and changes no number here.
    `sports` are the sports the plan is made for, as the week builder takes
    them (`WeekInputs.sports`): the bike alone unless told otherwise (step 9
    of stage 3). The ceilings and the first week are planned for them, and a
    value the week builder refuses is its ValueError, raised by `make_plan`.

    `brief` is the brief of the week (the week brief, stage 3), None for none;
    a brief whose every field is None (`WeekBrief.empty`) is no brief. Who
    filled it (`brief_by`) and why (`brief_why`) are read only with a brief.
    Why changes no number of the plan. Who decides only whether a load above the
    most is refused (the coach's) or taken as typed (the athlete's; decided by the
    athlete on 2026-12-11), so a plan both can make is the same plan whoever filled
    its brief.

    `split` is the athlete's own split (events, stage 3): pairs of a sport and
    its whole percent, in the order bike, run, swim, or None, the default, for
    `SHARES`. Its caller passes it only when it names exactly `sports`
    (`app.athlete.split.names_exactly`); one that does not, that is not in that
    order or not whole percents, or that the rule of `app.athlete.split` faults
    is a ValueError here. It is the shares of every week the plan builds, the
    ceilings' and the first week's, but in a first week whose brief sets a split,
    which wins (`shares_of`).

    `events` are the events near the plan's weeks, by their day (`EventDay`, step
    15 of stage 3, part 2), none by default: the outline weighs its weeks by them
    (`OutlineInputs.events`), and every week the plan builds takes them with the
    plan's own A event (`events_of`). `event` stays the A event the outline counts
    back from. The day of a B or a C event is closed by the caller: windows on it,
    or events that are not a tuple of `EventDay`, are a ValueError.

    `doubles` are the athlete's double threshold days as the plan reads them
    (double-threshold days, stage 3): weekdays in weekday order, each once, or a
    ValueError; none by default. Its caller passes them only for a methodology
    whose file has a `double_days` block (`app.planner.store.own_doubles`).
    Every week the plan builds is asked for them by its kind (`wished`: a build
    week only); the ceilings never read them.

    `goal` is the marker goal the plan reads (step 16 of stage 3, part 2), None by
    default, with `test`, the goal's test from the threshold tests' file, and
    `tests_sha256`, that file's hash: all three or none. Its caller decides which
    goal is read (`app.planner.store.goal_read`); here a goal beside an A event
    whose test week is after the event's week (`focus.read_beside_event`, step 17 of
    stage 3, part 2), a goal of a sport not among `sports` or one `focus.read_for`
    does not read for `week`, a goal without its test or the hash, either of those
    without a goal, and a test of another marker than the goal's are a ValueError.
    With no event the outline counts its weeks back from the goal's test week
    (`OutlineInputs.goal`); beside an A event the outline is the event's, its phases
    split by the focus. The week takes its focus (`focus.focus_beside_event`, which
    is `focus.focus_of` with no event) and its test only when it is asked
    (`focus.asks_test`, which is `focus.holds_test` with no event), both with the
    phase of the outline's first week; the ceilings never read a goal.

    `distance` is the plan's distance (long distance, stage 3): a named triathlon
    format, or None, the default; anything else is a ValueError. Its caller decides
    it (`app.planner.store.own_distance`): the format of the plan's own A event when
    that event is a triathlon of a named format that some key template of the
    methodology carries, else None. The ceilings, the brief's limits and every week the plan
    builds read the key templates a plan of that distance takes
    (`app.planner.distance.planned_phase`).

    `raise_held` holds the raise for the plan's first week when it is a build week
    (`OutlineInputs.raise_held`; step 7 of stage 4): the weekly rules' `Basis.raise_held`
    after a week above its target, as Generate reads it. False by default.

    `benchmark` is the benchmark ride of the athlete's running series and the FTP of
    that series in whole watts (`app.planner.benchmarks.Asked`; step B4, the athlete's
    approval of 2026-12-30), None, the default, with no series running: a shipped
    benchmark, an FTP that is a whole number above zero and the bike among `sports`,
    or a ValueError. Its caller reads the series; the week the plan builds is asked for
    the ride only when it wishes one (`benchmark_asked`), and the ceilings never read
    it.
    """

    today: date
    week: Week
    methodology: LoadedMethodology
    event: Event | None
    template: Mapping[Weekday, Sequence[Window]]
    windows: Mapping[date, Sequence[Window]]
    limits: Limits
    preferences: Preferences
    snapshot: Snapshot
    levels: Mapping[str, int]
    reference_load: float
    fitness: float
    series_last_day: date | None
    before: Before | None
    sports: tuple[Sport, ...] = (BIKE,)
    brief: WeekBrief | None = None
    brief_by: BriefBy = "athlete"
    brief_why: str | None = None
    split: tuple[tuple[Sport, int], ...] | None = None
    events: tuple[EventDay, ...] = ()
    doubles: tuple[Weekday, ...] = ()
    goal: MarkerGoalRead | None = None
    test: ThresholdTest | None = None
    tests_sha256: str | None = None
    distance: NamedFormat | None = None
    raise_held: bool = False
    benchmark: benchmarks.Asked | None = None

    def __post_init__(self) -> None:
        hold_distance(self.distance)
        if self.split is not None:
            _hold_split(self.split, self.sports)
        hold_events(self.events, self.windows)
        _hold_doubles(self.doubles)
        _hold_goal(self)
        benchmarks.hold_benchmark(self.benchmark, self.sports)


def _hold_goal(inputs: PlanInputs) -> None:
    """Refuse, with a ValueError, a marker goal a plan cannot read (`PlanInputs.goal`)."""
    goal = inputs.goal
    if goal is None:
        if inputs.test is not None or inputs.tests_sha256 is not None:
            raise ValueError("a threshold test and the tests' hash come only with a marker goal")
        return
    if not isinstance(goal, MarkerGoalRead):
        raise ValueError("a plan's marker goal is a MarkerGoalRead")
    if inputs.event is not None and not focus.read_beside_event(goal, inputs.event.day):
        raise ValueError(
            "a plan reads a marker goal whose test week is not after its A event's week"
        )
    if not focus.read_for(goal, inputs.week, inputs.sports):
        raise ValueError(
            "a plan reads a marker goal of one of its sports whose test week is not before its week"
        )
    if not isinstance(inputs.test, ThresholdTest) or not (
        isinstance(inputs.tests_sha256, str) and inputs.tests_sha256
    ):
        raise ValueError("a plan's marker goal comes with its threshold test and the tests' hash")
    if inputs.test.marker != goal.marker:
        raise ValueError("a plan's threshold test is of its marker goal's marker")


def events_of(inputs: PlanInputs) -> tuple[EventDay, ...]:
    """The events every week the plan builds takes (`WeekInputs.events`): the plan's
    events, then its own A event (`event`) as an event of priority A, so its day is a
    hard day for the days beside it, once, whether or not the events already hold it
    (`with_own_event`). The outline takes the plan's events alone, and the ceilings
    none."""
    return with_own_event(inputs.events, None if inputs.event is None else inputs.event.day)


def with_own_event(events: tuple[EventDay, ...], own_day: date | None) -> tuple[EventDay, ...]:
    """`events`, then the plan's own A event on `own_day` as an event of priority A, once,
    whether or not `events` already hold it; `events` alone for a plan with no A event.
    The one place that says it, for the inputs (`events_of`) and for a stored plan's
    copy (`app.planner.stored.events_built`)."""
    if own_day is None:
        return events
    own = EventDay(day=own_day, priority="A")
    if own in events:
        return events
    return (*events, own)


def _hold_doubles(doubles: object) -> None:
    """Refuse, with a ValueError, double days a plan cannot read (`PlanInputs.doubles`)."""
    if (
        not isinstance(doubles, tuple)
        or not all(isinstance(one, str) and one in WEEKDAYS for one in doubles)
        or [WEEKDAYS.index(one) for one in doubles]
        != sorted({WEEKDAYS.index(one) for one in doubles})
    ):
        raise ValueError("the athlete's double days are weekdays in weekday order, each once")


def _hold_split(split: object, sports: Sequence[Sport]) -> None:
    """Refuse, with a ValueError, an athlete's split a plan cannot read (`PlanInputs.split`)."""
    if (
        not isinstance(split, tuple)
        or not split
        or not all(
            isinstance(one, tuple)
            and len(one) == 2
            and one[0] in SPORTS
            # True is an int to Python, and never a percent.
            and isinstance(one[1], int)
            and not isinstance(one[1], bool)
            for one in split
        )
    ):
        raise ValueError("the athlete's split is pairs of a sport and a whole percent")
    named = [sport for sport, _ in split]
    if named != [sport for sport in SPORTS if sport in named]:
        raise ValueError("the athlete's split names each sport once, in the order bike, run, swim")
    if not names_exactly(split, sports):
        raise ValueError("the athlete's split names every sport of the plan, and no other")
    found = fault(share for _, share in split)
    if found is not None:
        raise ValueError(SPLIT_SENTENCES[found])


def shares_of(inputs: PlanInputs) -> Mapping[Sport, Fraction] | None:
    """The athlete's own split of the inputs as the week builder takes it
    (`WeekInputs.shares`), exact fractions by sport (`app.planner.brief.shares`), or None
    without one."""
    if inputs.split is None:
        return None
    return briefs.shares(dict(inputs.split))


@dataclass(frozen=True)
class MadePlan:
    """A plan made: its inputs, the ceilings, the outline and its first week built.

    `empty_phases` holds every phase of the outline whose ceiling is 0.0, with
    `why_empty` of it: the refusal of its week, or None when its only week is
    empty. `bricks_asked` are the bricks the first week was asked to hold (the
    week brief, stage 3): those of its brief (`week_brief`) whose kind's sports
    are all among the plan's sports, in weekday order; empty when the week was
    built with no brief. `load_as_typed` says that the first week aims at a load its
    brief asked, the athlete's or the coach's, above the most the methodology would ask
    (`app.planner.brief.load_as_typed`; decided by the athlete on 2026-12-11): its
    week was built with W-RAMP a warning (`BuiltWeek.warnings`). False for every
    other plan.
    """

    inputs: PlanInputs
    first_position: int
    ceilings: Mapping[PhaseName, float]
    outline: Outline
    built: BuiltWeek
    empty_phases: Mapping[PhaseName, Refusal | None]
    bricks_asked: tuple[tuple[Weekday, BrickKind], ...] = ()
    load_as_typed: bool = False


@dataclass(frozen=True)
class BriefRefusal:
    """Why the brief of a plan's week cannot be: the first case `brief.check` found (the
    week brief, stage 3)."""

    case: BriefCase

    @property
    def sentence(self) -> str:
        """The case's fixed sentence (`app.planner.brief.SENTENCES`)."""
        return briefs.SENTENCES[self.case]


@dataclass(frozen=True)
class BriefReading:
    """What a brief of a plan's week is held against, and what the methodology fills in
    that week (the week brief, stage 3).

    `ceilings`, `first_position` and `outline` are what `make_plan` works out
    with no load asked; `first` is `app.planner.outline.first_week` of the same
    inputs (the target, whose it is and the most the methodology would ask); `limits` the limits of
    the week (`brief.limits_of`) with the merged view of the first week's phase
    and `first.most`; `bricks` the bricks the week holds with no brief, those of
    `week_brief(None, ...)` whose kind's sports are all planned, in weekday
    order (the empty tuple for none); `built` the week built with no brief, or
    its refusal. `shares` are the shares the week aims at with no brief, by sport
    in the order bike, run, swim: the athlete's own split when the plan has one,
    else `SHARES` of the plan's sports (`planned_shares`), and `shares_by` says
    which (events, stage 3).
    """

    ceilings: Mapping[PhaseName, float]
    first_position: int
    outline: Outline
    first: FirstWeek
    limits: BriefLimits
    bricks: tuple[tuple[Weekday, BrickKind], ...]
    built: BuiltWeek | Refusal
    shares: Mapping[Sport, Fraction]
    shares_by: SharesBy


def first_position(inputs: PlanInputs) -> int:
    """The first week's place in the cycle (spec 10.1, 10.2).

    Decided by the athlete on 2026-12-04. With an event, 0: the outline counts
    the places back from it. Without one, the place after the week before's
    when that week comes from a plan without an event, `(position + 1)` modulo
    the cycle's length (`cycle_weeks`), so the recovery weeks still come;
    otherwise 0, the first build week. With a marker goal (step 16 of stage 3,
    part 2), 0 as with an event: the outline counts the places back from its test
    week. Without either, a week after an A event (`after_an_a_event` over the
    plan's events, step 17 of stage 3, pick 3) takes the cycle's last place, a
    recovery week, whatever place the week before's copy keeps (the checker's
    ruling of 2026-12-10), so the week after it is the first build week of a
    cycle that goes on whole; with either, the outline makes that week a
    recovery week.
    """
    if inputs.event is not None or inputs.goal is not None:
        return 0
    if after_an_a_event(inputs.events, inputs.week):
        return cycle_weeks(inputs.methodology) - 1
    before = inputs.before
    if before is None or before.position is None:
        return 0
    return (before.position + 1) % cycle_weeks(inputs.methodology)


def week_brief(
    brief: WeekBrief | None,
    preferences: Preferences,
    before: Sequence[PlannedSession] | None,
) -> WeekBrief | None:
    """The brief a week is built with (`WeekInputs.brief`; the week brief, stage 3).

    Its bricks are the brief's when the brief sets them, else
    `bricks_by_default(preferences.bricks, before)`: the preferences' bricks every
    second week, and none in a week with no generated week before it (decided by
    the athlete on 2026-12-08). `before` is the sessions that stand of the
    generated week just before, None when there is none. Every other field is the
    brief's. A brief whose every field is None is no brief: with no brief and no
    brick in the preferences the answer is None, so such a week is built exactly
    as before the brief.
    """
    if brief is not None and brief.empty:
        brief = None
    if brief is None and not preferences.bricks:
        return None
    if brief is not None and brief.bricks is not None:
        return brief
    bricks = bricks_by_default(preferences.bricks, before)
    return WeekBrief(bricks=bricks) if brief is None else replace(brief, bricks=bricks)


def _bricks_planned(
    brief: WeekBrief | None, sports: Sequence[Sport]
) -> tuple[tuple[Weekday, BrickKind], ...]:
    """The bricks of a week's brief whose kind's sports are all among `sports`, in weekday
    order; none without a brief or with no bricks set."""
    if brief is None or brief.bricks is None:
        return ()
    return tuple(
        (day, kind) for day, kind in brief.bricks if all(sport in sports for sport in BRICKS[kind])
    )


def _before_sessions(inputs: PlanInputs) -> tuple[PlannedSession, ...] | None:
    """The sessions of the week before as `week_brief` takes them: None without one."""
    return None if inputs.before is None else inputs.before.sessions


@dataclass(frozen=True)
class _Held:
    """What a plan's first week is worked out from before any brief is read: the ceilings,
    the first position, the outline's inputs and the outline with no load asked, what the
    methodology fills in the first week and the limits a brief of it is held against."""

    ceilings: dict[PhaseName, float]
    first_position: int
    outline_inputs: OutlineInputs
    outline: Outline
    first: FirstWeek
    limits: BriefLimits


def _held(inputs: PlanInputs) -> _Held:
    # The ceilings read the athlete's split, never a brief's: a brief is of one week.
    found = ceilings(
        methodology=inputs.methodology,
        template=inputs.template,
        limits=inputs.limits,
        preferences=inputs.preferences,
        snapshot=inputs.snapshot,
        levels=inputs.levels,
        sports=inputs.sports,
        shares=shares_of(inputs),
        distance=inputs.distance,
    )
    position = first_position(inputs)
    outline_inputs = OutlineInputs(
        methodology=inputs.methodology,
        first_week=inputs.week,
        event_day=_event_day(inputs),
        reference_load=inputs.reference_load,
        fitness=inputs.fitness,
        ceilings=found,
        first_position=position,
        events=inputs.events,
        goal=inputs.goal,
        raise_held=inputs.raise_held,
    )
    outline = build_outline(outline_inputs)
    first = first_week(outline_inputs)
    return _Held(
        ceilings=found,
        first_position=position,
        outline_inputs=outline_inputs,
        outline=outline,
        first=first,
        limits=limits_of(
            phase=planned_phase(inputs.methodology, outline.weeks[0].phase, inputs.distance),
            sports=inputs.sports,
            week=inputs.week,
            planned_days=first.planned_days,
            windows=inputs.windows,
            preferences=inputs.preferences,
            load_most=first.most,
            events=inputs.events,
            test=_test_asked(inputs, outline),
            aims_at_nothing=outline.weeks[0].aims_at_nothing,
        ),
    )


def _event_day(inputs: PlanInputs) -> date | None:
    """The day of the plan's own A event, None with none."""
    return None if inputs.event is None else inputs.event.day


def _week_focus(inputs: PlanInputs, outline: Outline) -> Sport | None:
    """The focus of the plan's week (`focus.focus_beside_event` with the phase of the
    outline's first week and the plan's A event, `focus.focus_of` exactly with no
    event); None with no goal."""
    if inputs.goal is None:
        return None
    return focus.focus_beside_event(
        inputs.goal, inputs.week, outline.weeks[0].phase, _event_day(inputs)
    )


def _test_asked(inputs: PlanInputs, outline: Outline) -> bool:
    """Whether the plan's week asks its marker goal's test (`focus.asks_test` with the
    phase of the outline's first week and the plan's A event, `focus.holds_test`
    exactly with no event); False with no goal. The one place that says it, for the
    week built and the brief's limits (`BriefLimits.test`)."""
    if inputs.goal is None:
        return False
    return focus.asks_test(inputs.goal, inputs.week, outline.weeks[0].phase, _event_day(inputs))


def benchmark_asked(inputs: PlanInputs, outline: Outline) -> benchmarks.Asked | None:
    """The benchmark the plan's week is asked for (`WeekInputs.benchmark`; step B4): the
    plan's (`PlanInputs.benchmark`) when the outline's first week wishes the ride
    (`app.planner.benchmarks.wished`, with the week's kind and phase, the plan's sports,
    the events every week of the plan takes and its marker goal), None otherwise and
    with no series running. The one place the plan says it, for the week built and for
    whoever reads the plan made (`benchmark_left_out`)."""
    first = outline.weeks[0]
    return benchmarks.wished(
        inputs.benchmark,
        kind=first.kind,
        phase=first.phase,
        week=inputs.week,
        sports=inputs.sports,
        events=events_of(inputs),
        goal=inputs.goal,
    )


def benchmark_left_out(made: MadePlan) -> bool:
    """Whether the plan's week wished the benchmark ride and was built without it
    (`app.planner.benchmarks.left_out`, whose sentence is `benchmarks.LEFT_OUT`; step
    B4, the athlete's pick 3): worked out from the plan made, its inputs, its outline
    and its week's sessions, and stored nowhere. False for a plan with no series
    running and for a week that wished none."""
    return benchmarks.left_out(benchmark_asked(made.inputs, made.outline), made.built.week.sessions)


def _built(
    inputs: PlanInputs, outline: Outline, brief: WeekBrief | None, load_as_typed: bool = False
) -> BuiltWeek | Refusal:
    """The outline's first week built from the week's own windows, the fitness and the
    week before's sessions (none without a week before), with `brief` and the athlete's
    split (`shares_of`), which a split of the brief's comes before, the athlete's
    double days as the week's kind wishes them (`wished`), with a marker goal the
    week's focus (`_week_focus`) and, when the week asks it, its test (`_test_asked`),
    with the benchmark ride when the week wishes it (`benchmark_asked`; step B4),
    and with W-RAMP a warning when its load is its brief's as typed (`load_as_typed`)."""
    return build_week(
        WeekInputs(
            methodology=inputs.methodology,
            week=outline.weeks[0],
            windows=inputs.windows,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            levels=inputs.levels,
            fitness_before=inputs.fitness,
            before=() if inputs.before is None else inputs.before.sessions,
            sports=inputs.sports,
            brief=brief,
            shares=shares_of(inputs),
            events=events_of(inputs),
            doubles=wished(inputs.doubles, outline.weeks[0].kind),
            focus=_week_focus(inputs, outline),
            test=inputs.test if _test_asked(inputs, outline) else None,
            distance=inputs.distance,
            load_as_typed=load_as_typed,
            benchmark=benchmark_asked(inputs, outline),
        )
    )


def brief_reading(inputs: PlanInputs) -> BriefReading:
    """What a brief of the plan's week is held against and what the methodology fills in
    it (`BriefReading`), `inputs.brief` not looked at (the week brief, stage 3).

    Pure, like `make_plan`, and worked out the same way: the ceilings once, the
    first position, the outline with no load asked, `first_week`, the limits,
    and the week built with the brief of `week_brief(None, ...)`, all with the
    athlete's own split when the plan has one, and the shares the week aims at
    with no brief, saying whose they are. A value the week builder refuses is its
    ValueError.
    """
    held = _held(inputs)
    default = week_brief(None, inputs.preferences, _before_sessions(inputs))
    own = shares_of(inputs)
    return BriefReading(
        ceilings=held.ceilings,
        first_position=held.first_position,
        outline=held.outline,
        first=held.first,
        limits=held.limits,
        bricks=_bricks_planned(default, inputs.sports),
        built=_built(inputs, held.outline, default),
        shares=planned_shares(inputs.sports) if own is None else own,
        shares_by="default" if own is None else "athlete",
    )


def make_plan(inputs: PlanInputs) -> MadePlan | Refusal | BriefRefusal:
    """The plan of the inputs, the refusal of its brief or the refusal of its first week.

    Everything is planned for `inputs.sports`, with the athlete's own split when
    there is one (`PlanInputs.split`), which a brief's split comes before in the
    first week. The ceilings of the phases from
    the weekly template (`ceilings`); the outline from the week, the event's
    day, the reference load, the fitness, those ceilings and `first_position`,
    with no load asked, and what the methodology fills in its first week
    (`first_week`). With a brief (the week brief, stage 3), `brief.check`
    against the limits of that week (`brief_reading` says them), whoever filled
    it (`brief_by`; the coach's too since step C4 of the coach): the first case
    it finds is the answer (`BriefRefusal`) and nothing else is made; a load the
    brief sets is the first week's target, and the outline is built again with
    it (`first_target`). A load the brief asks above the most is taken as
    typed (decided by the athlete on 2026-12-11, `brief.load_as_typed`): the
    outline's first week aims at it (`first_target_as_typed`), the week is built
    with W-RAMP a warning, and the plan says so (`MadePlan.load_as_typed`). Then
    the outline's first week built from the week's own windows, the fitness, the
    week before's sessions (none without a week before) and the week's brief
    (`week_brief`, which holds the bricks every second week when the brief does
    not set them). While a benchmark series runs (`PlanInputs.benchmark`; step B4)
    a week that wishes the ride is asked for it (`benchmark_asked`); the week made
    holds it or is the week made without it (`benchmark_left_out`), and is never
    refused because of it.

    A refusal of that week is the answer, and nothing else is made (decided by
    the athlete on 2026-12-04: a refusal stores nothing). A phase of the
    outline whose ceiling is 0.0 does not refuse the plan: it is marked in
    `empty_phases` with `why_empty` of it (decided the same day). A week above
    its target is made like any other, and says so (`BuiltWeek.above_target`;
    decided the same day, R36).

    It never raises on inputs the builder accepts, a brief included: one the
    check passes is one the week builder accepts. An event before the week is
    the caller's fault: the outline's ValueError passes through.
    """
    held = _held(inputs)
    brief = inputs.brief if inputs.brief is not None and not inputs.brief.empty else None
    outline = held.outline
    typed = False
    if brief is not None:
        case = briefs.check(brief, held.limits)
        if case is not None:
            return BriefRefusal(case)
        typed = briefs.load_as_typed(brief, held.limits)
        if brief.load is not None:
            outline = build_outline(
                replace(held.outline_inputs, first_target=brief.load, first_target_as_typed=typed)
            )
    asked = week_brief(brief, inputs.preferences, _before_sessions(inputs))
    built = _built(inputs, outline, asked, typed)
    if isinstance(built, Refusal):
        return built
    empty = {
        phase.name: why_empty(
            phase.name,
            methodology=inputs.methodology,
            template=inputs.template,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            levels=inputs.levels,
            sports=inputs.sports,
            shares=shares_of(inputs),
            distance=inputs.distance,
        )
        for phase in outline.phases
        if held.ceilings[phase.name] == 0.0
    }
    return MadePlan(
        inputs=inputs,
        first_position=held.first_position,
        ceilings=held.ceilings,
        outline=outline,
        built=built,
        empty_phases=empty,
        bricks_asked=_bricks_planned(asked, inputs.sports),
        load_as_typed=typed,
    )


# --- the sentences ------------------------------------------------------------------------

# The case and the fixed sentence of a phase whose weeks can only be empty: its
# ceiling is 0.0 and its week is built, with no session (`why_empty` answers
# None). A ruling made after the plan of the step.
NOTHING_FITS: Literal["nothing_fits"] = "nothing_fits"
NOTHING_FITS_SENTENCE = "No session of this phase fits the windows of the weekly template."

# Why a phase of the outline is empty: a refusal's case, or `NOTHING_FITS`.
EmptyCase = RefusalCase | Literal["nothing_fits"]

_CHECKS: dict[InvariantId, str] = {one.id: one.check for one in INVARIANTS}
# Text read back from storage, to the names it stands for.
_IDS: dict[str, InvariantId] = {one.id: one.id for one in INVARIANTS}
_CASES: dict[str, RefusalCase] = {case: case for case in SENTENCES}


def _with_what_is_in_the_way(sentence: str, broken: Sequence[InvariantId]) -> str:
    """The sentence, then, when `broken` names any, " In the way: " and each one's
    `check` text from `INVARIANTS`, in `broken`'s order, joined by "; ", and a full stop."""
    if not broken:
        return sentence
    return f"{sentence} In the way: {'; '.join(_CHECKS[one] for one in broken)}."


def refusal_text(refusal: Refusal) -> str:
    """The one fixed sentence a refused Generate shows (decided by the athlete on
    2026-12-04, R15): the refusal's sentence, and what stood in the way when its
    `broken` names any. It holds no number."""
    return _with_what_is_in_the_way(refusal.sentence, refusal.broken)


def empty_phase(reason: Refusal | None) -> tuple[EmptyCase, str, tuple[InvariantId, ...]]:
    """What is kept and shown for a phase in `MadePlan.empty_phases`: its case, its one
    fixed sentence and the invariants that stood in the way.

    For a refusal: its case, `refusal_text` of it and its `broken`. For None:
    `NOTHING_FITS`, its sentence and no invariant. A ruling made after the plan
    of the step.
    """
    if reason is None:
        return NOTHING_FITS, NOTHING_FITS_SENTENCE, ()
    return reason.case, refusal_text(reason), reason.broken


def empty_phase_text(case: str, broken: Sequence[str]) -> str:
    """The sentence of an empty phase from its stored case and invariants: the one
    `empty_phase` gave.

    A case that is neither a refusal's nor `NOTHING_FITS`, an id that is not an
    invariant's, or an invariant stored with `NOTHING_FITS`, is a ValueError.
    """
    ids = []
    for one in broken:
        if one not in _IDS:
            raise ValueError("a stored invariant is one of the table of spec 11.1")
        ids.append(_IDS[one])
    if case == NOTHING_FITS:
        if ids:
            raise ValueError("a phase where nothing fits has no invariant in the way")
        return NOTHING_FITS_SENTENCE
    if case not in _CASES:
        raise ValueError("a stored case is a refusal's or nothing_fits")
    return _with_what_is_in_the_way(SENTENCES[_CASES[case]], ids)


def template_name(methodology: LoadedMethodology | None, template_id: str) -> str | None:
    """The `name` of a key template of `methodology` by its id, found as `title_of` finds a
    session's template (any phase's merged view); None with no file, or when the file
    holds no key template of that id (step 7 of stage 4)."""
    if methodology is None:
        return None
    for phase in PHASE_NAMES:
        for one in methodology.phase(phase).key_sessions.templates:
            if one.id == template_id:
                return one.name
    return None


def title_of(
    methodology: LoadedMethodology,
    session: PlannedSession,
    tests: LoadedThresholdTests | None = None,
) -> str:
    """The session's title: the `name` of its template in the methodology file.

    A key or a fill template of any phase, found by the session's
    `template_id`. A session of no template of the file whose `template_id` is a
    test's id among `tests` (the threshold tests' file; step 16 of stage 3, part 2)
    is titled with that test's `name`, and one whose `template_id` is a shipped
    benchmark ride's (step B2) with that ride's. A ValueError when none has that id.

    A session the coach wrote (step C4 of the coach) has its own title,
    `written.title`, and no template to look up.
    """
    if session.written is not None:
        return session.written.title
    for phase in PHASE_NAMES:
        merged = methodology.phase(phase)
        templates: tuple[KeyTemplate | FillTemplate, ...] = (
            *merged.key_sessions.templates,
            *merged.fill_sessions.templates,
        )
        for one in templates:
            if one.id == session.template_id:
                return one.name
    if tests is not None:
        for test in tests.file.tests:
            if test.id == session.template_id:
                return test.name
    for ride in benchmark_rides.shipped().file.benchmarks:
        if ride.id == session.template_id:
            return ride.name
    raise ValueError("the methodology file has no template of the session's id")
