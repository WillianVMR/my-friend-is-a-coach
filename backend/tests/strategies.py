"""Hypothesis strategies for the property tests of the planner and the validator.

Every number drawn is made up. A methodology is the made-up file of
`tests.methodology.documents`, changed by drawn values that keep it valid, and
every number of a file is drawn from a grid, as a person writes one:
hundredths for shares and factors, whole numbers for counts, hours and minutes.

Hypothesis draws the ends of a range and the first of several choices more
often than the rest, so where one choice should be common it comes first.

Loads are drawn as 0 or from 1, never between: a week's load is a sum of
session loads, so a load a plan holds is 0 or at least 1, the scale at which
the float allowances of the checks (1e-9) mean nothing.
"""

import copy
import functools
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, time, timedelta
from pathlib import Path
from types import MappingProxyType
from typing import Any, get_args
from uuid import UUID

from hypothesis import assume
from hypothesis import strategies as st

from app.athlete.availability import SPORTS as WINDOW_SPORTS
from app.athlete.availability import WEEKDAYS, Limits, Weekday, Window
from app.athlete.bricks import BRICKS, BrickKind
from app.athlete.goals import FOCUS_WEEKS_MAX, FOCUS_WEEKS_MIN
from app.athlete.markers import MARKERS
from app.athlete.preferences import EasyRides, Preferences, check, in_weekday_order
from app.athlete.week import Week, week_of
from app.editing.commands import (
    AddSession,
    ChangeLevel,
    Command,
    DeleteSession,
    Editing,
    Held,
    LockSession,
    MoveSession,
    Origin,
    Refusal,
    ReplaceSession,
    ResizeSession,
    SkipSession,
    Status,
    SwapSessions,
    UnlockSession,
    apply,
)
from app.editing.options import (
    SessionCommand,
    SessionOption,
    TemplateOption,
    WeekOptions,
    options,
)
from app.editing.preview import Checked
from app.methodology.benchmark_rides import is_benchmark
from app.methodology.benchmark_rides import shipped as shipped_benchmarks
from app.methodology.errors import Problem
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import (
    ANCHORS,
    ENVIRONMENTS,
    LONG_BESIDE_DOUBLE_DAYS,
    PHASE_NAMES,
    Category,
    DoubleDays,
    Environment,
    FillTemplate,
    HrCeiling,
    KeyTemplate,
    MeantFor,
    Methodology,
    NamedFormat,
    PhaseName,
    Repeat,
    Sport,
    cross_checks,
)
from app.methodology.threshold_tests import LoadedThresholdTests, load_threshold_tests
from app.planner.brief import (
    LEAST_PERCENT,
    STEP_PERCENT,
    BriefLimits,
    KeyChoice,
    WeekBrief,
    limits_of,
)
from app.planner.brief import check as check_brief
from app.planner.events import closed_days
from app.planner.fill import LONG_SPORTS, STEP
from app.planner.focus import test_week as the_test_week
from app.planner.model import (
    SECONDS_IN_A_DAY,
    Anchor,
    EventDay,
    EventPriority,
    Item,
    MarkerGoalRead,
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    PlannedWeek,
    Snapshot,
    StepKind,
)
from app.planner.outline import (
    WEEKS_WITHOUT_EVENT,
    OutlineInputs,
    OutlineWeek,
    SetBy,
    WeekKind,
)
from app.planner.plan import Before, Event, PlanInputs
from app.planner.reads import cycle_weeks
from app.planner.sessions import (
    anchors,
    benchmark_session,
    can_resolve,
    fill_session,
    key_session,
)
from app.planner.targets import hr_ceiling_beats, resolve, seconds_by_distance
from app.planner.week import BuiltWeek, WeekInputs, build_week
from app.validation.week import WeekContext
from tests.methodology.documents import document, write
from tests.planner.templates import template_of

# --- grids ------------------------------------------------------------------------------


def hundredths(low: int, high: int) -> st.SearchStrategy[float]:
    """A number from low / 100 to high / 100, in hundredths."""
    return st.integers(low, high).map(lambda whole: whole / 100)


# A load drawn as 0 or from 1 to 2,000, in hundredths: a load is a sum of
# session loads, so nothing between 0 and 1 is drawn (see above).
LOADS: st.SearchStrategy[float] = st.one_of(st.just(0.0), hundredths(100, 200_000))


# --- a made-up methodology --------------------------------------------------------------

# (min, target, max) of low, moderate and high, in hundredths of the week's time.
Shares = tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]


@dataclass(frozen=True)
class PhaseRules:
    """The constraints a phase writes of its own: the file's, with these two changed.

    For each, None leaves it as the file has it, 0 removes it, and a number
    sets it.
    """

    ramp: float | None
    recovery_week_every: int | None


@dataclass(frozen=True)
class MadeUp:
    """The drawn values a made-up methodology is the file of `documents` changed by.

    Hashable, so a methodology is loaded once for each set of values drawn.
    """

    build_weeks: int
    recovery_weeks: int
    increase: float
    recovery_factor: float
    # The file's own; None leaves the rule out of the file.
    ramp: float | None
    recovery_week_every: int | None
    # A build or a peak of so many weeks, or None for no such phase.
    build: int | None
    peak: int | None
    # The taper's falling factors; () for a taper phase that loads by the
    # file's step cycle and so lasts no weeks; None for no taper phase.
    taper: tuple[float, ...] | None
    # A build phase's own increase and recovery factor, or None.
    build_cycle: tuple[float, float] | None
    # Each phase's constraints of its own, for the phases that have them.
    rules: tuple[tuple[PhaseName, PhaseRules], ...]
    # What the week builder reads and the file of `documents` holds fixed.
    # The shares of time of low, moderate and high, each (min, target, max) in
    # hundredths, for the file and for its base phase, which writes its own.
    zones: Shares
    base_zones: Shares
    # A short week: under so many hours, the shares may miss by so many minutes.
    short_week: tuple[int, int]
    # Key sessions a week (min, max), for the file and its base phase, and
    # the most of the bike.
    keys: tuple[int, int]
    base_keys: tuple[int, int]
    bike_max: int
    # The file's rules between key sessions and of a day; None leaves one out.
    spacing: int | None
    hard_row: int | None
    day_max: int | None
    # The long ride's share of the week, or None for no long ride.
    long_share: float | None
    # The least and most of the easy ride indoors and outdoors, in minutes.
    trainer_minutes: tuple[int, int]
    outdoor_minutes: tuple[int, int]


# The rules `made_up_document` writes from drawn values, each left out or set.
_DRAWN_RULES = (
    "max_fitness_ramp_per_week",
    "recovery_week_every",
    "min_hours_between_key_sessions",
    "max_hard_days_in_row",
    "max_sessions_per_day",
)


def _zones(shares: Shares) -> dict[str, Any]:
    return {
        name: {"min": low / 100, "target": target / 100, "max": high / 100}
        for name, (low, target, high) in zip(("low", "moderate", "high"), shares, strict=True)
    }


def _per_week(keys: tuple[int, int]) -> dict[str, int]:
    return {"min": keys[0], "max": keys[1]}


def _constraints(base: list[dict[str, Any]], rules: PhaseRules) -> list[dict[str, Any]]:
    changed = copy.deepcopy(base)
    for name, value in (
        ("max_fitness_ramp_per_week", rules.ramp),
        ("recovery_week_every", rules.recovery_week_every),
    ):
        if value is None:
            continue
        changed = [one for one in changed if one["rule"] != name]
        if value:
            changed.append({"rule": name, "value": value})
    return changed


def made_up_document(made: MadeUp) -> dict[str, Any]:
    """The file of `documents` as `made` changes it."""
    data = document()
    data["progression"]["weekly_load"]["params"] = {
        "build_weeks": made.build_weeks,
        "recovery_weeks": made.recovery_weeks,
        "increase": made.increase,
        "recovery_factor": made.recovery_factor,
    }
    constraints = [one for one in data["constraints"] if one["rule"] not in _DRAWN_RULES]
    for rule, value in zip(
        _DRAWN_RULES,
        (made.ramp, made.recovery_week_every, made.spacing, made.hard_row, made.day_max),
        strict=True,
    ):
        if value is not None:
            constraints.append({"rule": rule, "value": value})
    data["constraints"] = constraints
    data["intensity_distribution"]["zones"] = _zones(made.zones)
    under, tolerance = made.short_week
    data["intensity_distribution"]["short_week"] = {
        "under": f"{under}h",
        "tolerance": f"{tolerance}m",
    }
    data["key_sessions"]["per_week"] = _per_week(made.keys)
    data["key_sessions"]["per_sport_max"] = {"bike": made.bike_max}
    trainer, outdoor = data["fill_sessions"]["templates"]
    for template, (least, most) in (
        (trainer, made.trainer_minutes),
        (outdoor, made.outdoor_minutes),
    ):
        template["duration"] = {"min": f"{least}m", "max": f"{most}m"}
    data["fill_sessions"]["long_session"] = (
        {} if made.long_share is None else {"bike": {"max_share_of_week": made.long_share}}
    )
    phases: dict[str, Any] = data["phases"]
    phases["base"] = {
        "intensity_distribution": {"zones": _zones(made.base_zones)},
        "key_sessions": {"per_week": _per_week(made.base_keys)},
    }
    if made.build is not None:
        phases["build"] = {"weeks": made.build}
        if made.build_cycle is not None:
            increase, recovery_factor = made.build_cycle
            phases["build"]["progression"] = {
                "weekly_load": {
                    "strategy": "step_cycle",
                    "params": {
                        "build_weeks": made.build_weeks,
                        "recovery_weeks": made.recovery_weeks,
                        "increase": increase,
                        "recovery_factor": recovery_factor,
                    },
                }
            }
    if made.peak is not None:
        phases["peak"] = {"weeks": made.peak}
    if made.taper is not None:
        phases["taper"] = {}
        if made.taper:
            phases["taper"]["progression"] = {
                "weekly_load": {
                    "strategy": "taper",
                    "params": {
                        "weeks": len(made.taper),
                        "volume_factors": list(made.taper),
                        "keep_intensity": True,
                    },
                }
            }
    for name, rules in made.rules:
        phases.setdefault(name, {})["constraints"] = _constraints(constraints, rules)
    return data


@functools.cache
def load_made_up(made: MadeUp) -> LoadedMethodology:
    """The made-up methodology, loaded once from a temporary directory of its own.

    Not from pytest's `tmp_path`: a fixture of one test is shared by every
    example Hypothesis runs in it.
    """
    with tempfile.TemporaryDirectory() as directory:
        return load_file(write(Path(directory), made_up_document(made)))


def _falling(count: int) -> st.SearchStrategy[tuple[float, ...]]:
    # Distinct hundredths from 0.01 to 0.99, highest first: each below the one before.
    return st.lists(st.integers(1, 99), min_size=count, max_size=count, unique=True).map(
        lambda wholes: tuple(whole / 100 for whole in sorted(wholes, reverse=True))
    )


@st.composite
def _shares(draw: st.DrawFn) -> Shares:
    """Targets of low, moderate and high that make a whole, in hundredths, each between a
    min and a max up to 30 hundredths away, within 0 and 1. Low aims at 60 to 100
    hundredths, as a file for endurance riding does: below that, an easy ride would
    seldom keep a week within its shares."""
    low = draw(st.integers(60, 100))
    moderate = draw(st.integers(0, 100 - low))
    drawn = []
    for target in (low, moderate, 100 - low - moderate):
        below, above = draw(st.integers(0, 30)), draw(st.integers(0, 30))
        drawn.append((max(target - below, 0), target, min(target + above, 100)))
    return (drawn[0], drawn[1], drawn[2])


def _key_counts(most: int) -> st.SearchStrategy[tuple[int, int]]:
    """Key sessions a week, (min, max), the max at most `most` as per_sport_max requires.
    The min is the max (the first of two choices) or any from 0 to the max: a week held
    to several key sessions is the one whose windows may fail to hold them."""
    return st.integers(0, most).flatmap(
        lambda high: st.tuples(st.just(high) | st.integers(0, high), st.just(high))
    )


def _minutes() -> st.SearchStrategy[tuple[int, int]]:
    """An easy ride's least and most, whole minutes, the least at most the most; not all on
    five minutes, so that the builder's rounding to its steps is drawn."""
    return st.integers(15, 120).flatmap(
        lambda least: st.tuples(st.just(least), st.integers(least, 300))
    )


@st.composite
def made_up(draw: st.DrawFn) -> MadeUp:
    """A made-up methodology's values, every one a file would accept."""
    build_weeks = draw(st.integers(1, 4))
    recovery_weeks = draw(st.integers(1, 2))
    # A ramp in fitness a week: tenths from 0.5 to 10.
    ramps = st.integers(5, 100).map(lambda whole: whole / 10)
    # Above the cycle's build weeks, as the file's cross-check requires.
    every = st.integers(build_weeks + 1, build_weeks + 4)
    build = draw(st.none() | st.integers(1, 8))
    peak = draw(st.none() | st.integers(1, 4))
    taper = draw(st.none() | st.just(()) | st.integers(1, 4).flatmap(_falling))
    present: list[PhaseName] = ["base"]
    present += ["build"] if build is not None else []
    present += ["peak"] if peak is not None else []
    present += ["taper"] if taper is not None else []
    rules: list[tuple[PhaseName, PhaseRules]] = []
    for name in present:
        if draw(st.booleans()):
            rules.append(
                (
                    name,
                    PhaseRules(
                        ramp=draw(st.none() | st.just(0.0) | ramps),
                        recovery_week_every=draw(st.none() | st.just(0) | every),
                    ),
                )
            )
    return MadeUp(
        build_weeks=build_weeks,
        recovery_weeks=recovery_weeks,
        increase=draw(hundredths(1, 20)),
        recovery_factor=draw(hundredths(40, 95)),
        # A ramp first, since Hypothesis draws the first choice more often and a
        # week held by its ramp needs one.
        ramp=draw(ramps | st.none()),
        recovery_week_every=draw(st.none() | every),
        build=build,
        peak=peak,
        taper=taper,
        build_cycle=(
            draw(st.none() | st.tuples(hundredths(1, 20), hundredths(40, 95)))
            if build is not None
            else None
        ),
        rules=tuple(rules),
        # Drawn after the values above, which the outline reads.
        zones=draw(_shares()),
        base_zones=draw(_shares()),
        short_week=(draw(st.integers(1, 4)), draw(st.integers(1, 20))),
        # At most two or three key sessions of the bike, as the files have, from
        # either choice; one, or none, which leaves a week no key session, from the
        # first only.
        keys=draw(_key_counts(bike_max := draw(st.integers(0, 3) | st.integers(2, 3)))),
        base_keys=draw(_key_counts(bike_max)),
        bike_max=bike_max,
        spacing=draw(st.none() | st.integers(12, 96)),
        hard_row=draw(st.none() | st.integers(1, 3)),
        day_max=draw(st.none() | st.integers(1, 2)),
        long_share=draw(st.none() | hundredths(15, 100)),
        trainer_minutes=draw(_minutes()),
        outdoor_minutes=draw(_minutes()),
    )


def methodologies() -> st.SearchStrategy[LoadedMethodology]:
    return made_up().map(load_made_up)


# --- outline inputs ---------------------------------------------------------------------

# A Monday from which first weeks are drawn, a few years either way.
A_MONDAY = date(2027, 1, 4)


def mondays() -> st.SearchStrategy[date]:
    return st.integers(-260, 260).map(lambda weeks: A_MONDAY + timedelta(weeks=weeks))


# How far ahead of the first week a drawn marker goal's test week may be, in weeks.
_GOAL_WEEKS_AHEAD_MAX = 20


@st.composite
def a_marker_goal(draw: st.DrawFn, first_week: Week) -> MarkerGoalRead:
    """A marker goal as the planner reads it, its test week from `first_week` to
    `_GOAL_WEEKS_AHEAD_MAX` weeks on, its day any day of that week, its block 6, 7 or 8
    weeks (`FOCUS_WEEKS_MIN` to `FOCUS_WEEKS_MAX`), the goal's own bounds."""
    marker = draw(st.sampled_from(tuple(MARKERS)))
    ahead = draw(st.integers(0, _GOAL_WEEKS_AHEAD_MAX))
    day = first_week.first_day + timedelta(weeks=ahead, days=draw(st.integers(0, 6)))
    return MarkerGoalRead(
        marker, MARKERS[marker], day, draw(st.integers(FOCUS_WEEKS_MIN, FOCUS_WEEKS_MAX))
    )


@st.composite
def outline_inputs(
    draw: st.DrawFn, events: str | None = None, goal: bool = False, beside_event: bool = False
) -> OutlineInputs:
    """Inputs an outline is built from, every one in its range.

    `events` (step 15 of stage 3, part 2), off by default, drawn last so every
    other value is drawn as before: `"near"` draws up to three events of any
    priority from the week before the first to the week after the last,
    `"far"` one to three whose days and lighter days all fall before the first
    Monday or after the last Sunday.

    `goal` (step 16 of stage 3, part 2), off by default, drawn after everything
    else so every value drawn without it is drawn as before: a marker goal
    (`a_marker_goal`) whose test week is from the first week to
    `_GOAL_WEEKS_AHEAD_MAX` weeks on. With one the inputs have no A event and
    `first_position` 0, as the outline's constructor asks; the events drawn, if
    any, stay as drawn.

    `beside_event` (step 17 of stage 3, part 2), off by default and drawn last,
    after `goal`, which it does not take: a marker goal beside the A event, the
    event drawn first when there was none (from the first Monday to 40 weeks on,
    as above), then a goal whose test week is from the first week to the event's
    week (`focus.read_beside_event`), its day any day of that week and its block
    6, 7 or 8 weeks. The events drawn, if any, stay as drawn.
    """
    if goal and beside_event:
        raise ValueError("goal and beside_event are two ways of drawing a goal: ask one")
    made = draw(made_up())
    methodology = load_made_up(made)
    first = draw(mondays())
    # An event from the first Monday to 40 weeks on, on any weekday.
    event = draw(st.none() | st.integers(0, 40 * 7 + 6).map(lambda days: first + timedelta(days)))
    length = made.build_weeks + made.recovery_weeks
    drawn = OutlineInputs(
        methodology=methodology,
        first_week=week_of(first),
        event_day=event,
        reference_load=draw(LOADS),
        fitness=draw(hundredths(0, 15_000)),
        # Each phase with a ceiling or without, on its own.
        ceilings={name: draw(LOADS) for name in PHASE_NAMES if draw(st.booleans())},
        first_position=0 if event is not None else draw(st.integers(0, length - 1)),
    )
    if events is not None:
        drawn = _with_events(draw, drawn, events, first, event)
    if goal:
        drawn = replace(
            drawn, event_day=None, first_position=0, goal=draw(a_marker_goal(drawn.first_week))
        )
    if beside_event:
        drawn = _beside_event(draw, drawn, first)
    return drawn


def _beside_event(draw: st.DrawFn, drawn: OutlineInputs, first: date) -> OutlineInputs:
    # The A event and the goal of `outline_inputs(beside_event=True)`.
    event = drawn.event_day
    if event is None:
        event = first + timedelta(days=draw(st.integers(0, 40 * 7 + 6)))
    marker = draw(st.sampled_from(tuple(MARKERS)))
    weeks_to_event = (week_of(event).first_day - first).days // 7
    day = first + timedelta(
        weeks=draw(st.integers(0, weeks_to_event)), days=draw(st.integers(0, 6))
    )
    goal = MarkerGoalRead(
        marker, MARKERS[marker], day, draw(st.integers(FOCUS_WEEKS_MIN, FOCUS_WEEKS_MAX))
    )
    return replace(drawn, event_day=event, first_position=0, goal=goal)


def _with_events(
    draw: st.DrawFn, drawn: OutlineInputs, events: str, first: date, event: date | None
) -> OutlineInputs:
    # The events of `outline_inputs`, drawn as they always were.
    last = (
        week_of(event).last_day
        if event is not None
        else first + timedelta(weeks=WEEKS_WITHOUT_EVENT, days=-1)
    )
    if events == "near":
        days = [first + timedelta(days=offset) for offset in range(-7, (last - first).days + 8)]
        found = draw(st.lists(an_event(days), max_size=_EVENTS_MAX))
    else:
        # Before the first Monday, or far enough after the last Sunday that five
        # lighter days still fall after it.
        days = [first - timedelta(days=offset) for offset in range(1, 29)] + [
            last + timedelta(days=offset) for offset in range(6, 34)
        ]
        found = draw(st.lists(an_event(days), min_size=1, max_size=_EVENTS_MAX))
    return replace(drawn, events=tuple(found))


# --- a planned week ---------------------------------------------------------------------

STEP_KINDS: tuple[StepKind, ...] = get_args(StepKind)
SPORTS: tuple[Sport, ...] = get_args(Sport)
# A planned session's environment is one of its sport's, and its steps are
# against its sport's anchors (`app.planner.model`), as the schema has them. The
# schema's are sets; sorted here, so that a derandomized draw is the same on
# every run whatever the order of a set.
SPORT_ENVIRONMENTS: dict[Sport, tuple[Environment, ...]] = {
    sport: tuple(sorted(ENVIRONMENTS[sport])) for sport in SPORTS
}
SPORT_ANCHORS: dict[Sport, tuple[Anchor, ...]] = {
    sport: tuple(anchor for anchor in sorted(get_args(Anchor)) if anchor in ANCHORS[sport])
    for sport in SPORTS
}
CATEGORIES: tuple[Category, ...] = get_args(Category)
# A swim step by distance is so many metres, as a person writes a set.
METRES: tuple[int, ...] = (25, 50, 100, 200, 400, 800, 1_500)


def _range(low: int, high: int) -> st.SearchStrategy[tuple[float, float]]:
    # A target as fractions, low end first, in hundredths.
    return st.tuples(st.integers(low, high), st.integers(low, high)).map(
        lambda ends: (min(ends) / 100, max(ends) / 100)
    )


def _offsets(low: int, high: int) -> st.SearchStrategy[tuple[float, float]]:
    # A target against CSS as offsets in whole seconds per 100 m, low end first.
    return st.tuples(st.integers(low, high), st.integers(low, high)).map(
        lambda ends: (float(min(ends)), float(max(ends)))
    )


# The grid of an LTHR, the bike's or the run's: whole beats per minute within the
# bounds of `app.athlete.thresholds`.
LTHRS: st.SearchStrategy[float] = st.integers(80, 220).map(float)


def snapshots(*, every: bool = False, run_lthr: bool = False) -> st.SearchStrategy[Snapshot]:
    """Thresholds as a confirmed one may be, each there or not unless `every`.

    The FTP and the LTHR are whole numbers within the bounds of
    `app.athlete.thresholds`. The threshold pace, whole seconds per kilometre
    from 150 (2:30/km) to 600 (10:00/km), and the CSS, whole seconds per 100 m
    from 50 (0:50) to 200 (3:20), are this file's own grids: what a confirmed
    threshold pace or CSS can be is step 3.2's to bound.

    `run_lthr` also draws the run's LTHR (the Norwegian step of stage 3), on the
    grid of the bike's, there or not unless `every`, after everything else: a
    draw without it is drawn as it was, and the run's LTHR is in no snapshot.
    """
    ftp = st.integers(50, 600).map(float)
    lthr = LTHRS
    threshold_pace = st.integers(150, 600).map(float)
    css = st.integers(50, 200).map(float)
    if every:
        drawn = st.builds(Snapshot, ftp=ftp, lthr=lthr, threshold_pace=threshold_pace, css=css)
    else:
        drawn = st.builds(
            Snapshot,
            ftp=st.none() | ftp,
            lthr=st.none() | lthr,
            threshold_pace=st.none() | threshold_pace,
            css=st.none() | css,
        )
    if not run_lthr:
        return drawn
    runs = LTHRS if every else st.none() | LTHRS
    return drawn.flatmap(lambda one: runs.map(lambda value: replace(one, run_lthr=value)))


def _threshold(anchor: Anchor, snapshot: Snapshot) -> float | None:
    return {
        "ftp": snapshot.ftp,
        "lthr": snapshot.lthr,
        "threshold_pace": snapshot.threshold_pace,
        "css": snapshot.css,
    }[anchor]


def _target(anchor: Anchor, exact: bool) -> st.SearchStrategy[tuple[float, float]]:
    """A target range by anchor, with `exact` inside the sane bounds of S-TARGET
    (`app.validation.week`) against any threshold `snapshots` draws.

    - FTP, hundredths from 30% to 160%: from 50 x 0.30 = 15 W to 600 x 1.60 =
      960 W, inside the sane bounds of 1 to 2,000 W.
    - LTHR, hundredths from 50%, 80 x 0.50 = 40 bpm, above the 30 bpm bound; to
      120%, whose 220 x 1.20 = 264 bpm passes the 250 bpm bound, or, with
      `exact`, to 113%, whose 220 x 1.13 = 248.6 resolves to 249 bpm, inside it.
    - Threshold pace, hundredths of threshold speed from 30% to 160%: from
      150 / 1.60 = 93.75 -> 94 s/km, faster than the 120 bound, to
      600 / 0.30 = 2,000 s/km, slower than the 1,200 bound; with `exact`
      from 50% to 125%, 150 / 1.25 = 120 and 600 / 0.50 = 1,200, both on the
      bounds.
    - CSS, whole seconds of offset from -15 to 40: from 50 - 15 = 35 s/100 m,
      faster than the 40 bound, to 200 + 40 = 240; with `exact` from -10,
      50 - 10 = 40, on the bound. No draw reaches the 600 bound.
    """
    if anchor == "ftp":
        return _range(30, 160)
    if anchor == "lthr":
        return _range(50, 113 if exact else 120)
    if anchor == "threshold_pace":
        return _range(50, 125) if exact else _range(30, 160)
    return _offsets(-10 if exact else -15, 40)


def _one_off(draw: st.DrawFn, exact: bool, value: int) -> int:
    # Unless `exact`, a number one off some of the time.
    if exact:
        return value
    return value + draw(st.sampled_from((0, -1, 1)))


# A heart rate ceiling's beats below LTHR, as a file writes them: 1 to 20. With an
# LTHR of `LTHRS`, from 80 - 20 = 60 to 220 - 1 = 219 bpm, inside the sane bounds of
# S-TARGET (30 to 250).
BELOW_LTHR: st.SearchStrategy[int] = st.integers(1, 20)


def _may_have_hr_ceiling(one: PlannedStep) -> bool:
    # A work step against FTP or threshold pace: what the model lets have a ceiling.
    return one.kind == "work" and one.anchor in ("ftp", "threshold_pace")


def _with_hr_ceiling(
    draw: st.DrawFn, one: PlannedStep, sport: Sport, snapshot: Snapshot, exact: bool
) -> PlannedStep:
    """The step with a heart rate ceiling or none, when it may have one: its beats below
    LTHR from `BELOW_LTHR` and its beats what `hr_ceiling_beats` gives against the
    session's snapshot, or, unless `exact`, one off some of the time."""
    if not _may_have_hr_ceiling(one):
        return one
    below = draw(st.none() | BELOW_LTHR)
    if below is None:
        return one
    beats = hr_ceiling_beats(sport, below, snapshot)
    if beats is not None:
        beats = _one_off(draw, exact, beats)
    return replace(one, hr_ceiling=PlannedHrCeiling(below_lthr=below, beats=beats))


def _with_hr_ceilings(draw: st.DrawFn, session: PlannedSession, exact: bool) -> PlannedSession:
    """The session with a heart rate ceiling or none drawn for each step that may have one
    (`_with_hr_ceiling`), in the order of its steps, a repeat's steps once."""

    def ceiled(one: PlannedStep) -> PlannedStep:
        return _with_hr_ceiling(draw, one, session.sport, session.snapshot, exact)

    return replace(
        session,
        steps=tuple(
            PlannedRepeat(item.count, tuple(ceiled(one) for one in item.steps))
            if isinstance(item, PlannedRepeat)
            else ceiled(item)
            for item in session.steps
        ),
    )


@st.composite
def steps(
    draw: st.DrawFn,
    snapshot: Snapshot,
    *,
    sport: Sport = "bike",
    exact: bool = False,
    hr_ceiling: bool = False,
) -> PlannedStep:
    """A step against one of the sport's anchors whose `resolved` is what `resolve`
    gives, or, unless `exact`, one off.

    With `exact`, every target is inside the sane bounds of S-TARGET too.

    Where the snapshot lacks the anchor's threshold, the step is resolved
    against a made-up one, as if it had been resolved against another day's.

    A step against CSS is by distance some of the time: metres of `METRES`, and
    the seconds `seconds_by_distance` gives against the snapshot it was
    resolved against, or, unless `exact`, one off some of the time, never
    below 1. A step by time lasts 1 to 1,800 seconds.

    `hr_ceiling` draws, last, a heart rate ceiling or none for a work step that
    may have one (`_with_hr_ceiling`), against `snapshot`: off by default, so a
    draw without it is drawn as before the Norwegian step of stage 3.
    """
    anchor: Anchor = draw(st.sampled_from(SPORT_ANCHORS[sport]))
    bounds = draw(_target(anchor, exact))
    against = snapshot
    if _threshold(anchor, snapshot) is None:
        against = draw(snapshots(every=True))
    derived = resolve(anchor, bounds, against)
    assert derived is not None
    low, high = derived
    if not exact:
        off = draw(st.sampled_from(("none", "low", "high")))
        by = draw(st.sampled_from((-1, 1)))
        if off == "low" and low + by <= high:
            low += by
        elif off == "high" and high + by >= low:
            high += by
    metres: int | None = None
    if anchor == "css" and draw(st.booleans()):
        metres = draw(st.sampled_from(METRES))
        assert against.css is not None
        # At least 25 m at 35 s/100 m: 25 x 35 / 100 = 8.75 -> 9 s, so one off is
        # at least 8; the floor of 1 only keeps the model's rule in sight.
        taken = seconds_by_distance(metres, bounds, against.css)
        seconds = max(1, _one_off(draw, exact, taken))
    else:
        seconds = draw(st.integers(1, 1_800))
    drawn = PlannedStep(
        kind=draw(st.sampled_from(STEP_KINDS)),
        seconds=seconds,
        anchor=anchor,
        range=bounds,
        power_equivalent=draw(_range(30, 160)) if anchor == "lthr" else None,
        resolved=(low, high),
        metres=metres,
    )
    if not hr_ceiling:
        return drawn
    return _with_hr_ceiling(draw, drawn, sport, snapshot, exact)


@st.composite
def items(
    draw: st.DrawFn,
    snapshot: Snapshot,
    *,
    sport: Sport = "bike",
    exact: bool = False,
    hr_ceiling: bool = False,
) -> Item:
    """A step or a repeat of one to three steps (`steps`); `hr_ceiling` as `steps` says."""
    one = steps(snapshot, sport=sport, exact=exact, hr_ceiling=hr_ceiling)
    if draw(st.booleans()):
        return draw(one)
    inner = draw(st.lists(one, min_size=1, max_size=3))
    return PlannedRepeat(count=draw(st.integers(1, 5)), steps=tuple(inner))


# The ids of the made-up file's fill templates (`tests.methodology.documents`).
FILL_IDS: tuple[str, ...] = tuple(one["id"] for one in document()["fill_sessions"]["templates"])


@st.composite
def sessions(
    draw: st.DrawFn,
    days: Sequence[date],
    windows: Mapping[date, Sequence[Window]] | None = None,
    *,
    exact: bool = False,
    every: bool = False,
    key: bool | None = None,
    sports: Sequence[Sport] = SPORTS,
    bricks: bool = False,
    hr_ceiling: bool = False,
) -> PlannedSession:
    """A session of one of `sports` on one of `days`, starting on a quarter hour, or at
    the start of one of its day's `windows`, so that some sessions lie inside a window.
    Its environment is one of its sport's and its steps are against its sport's
    anchors. `key` makes it a key session or not; None draws it.

    `bricks` also draws its place among the legs of a brick, none or 1 to 3, after
    everything else, so a draw without it is drawn as it was before bricks.

    `hr_ceiling` draws, after that, the run's LTHR into the snapshot (there or not,
    as the other thresholds) and then a heart rate ceiling or none for each work
    step that may have one, against the snapshot (`_with_hr_ceilings`): off by
    default, so a draw without it is drawn as before the Norwegian step."""
    sport: Sport = draw(st.sampled_from(tuple(sports)))
    snapshot = draw(snapshots(every=every))
    day = draw(st.sampled_from(days))
    in_reach: Sequence[Window] = windows.get(day, ()) if windows is not None else ()
    at_a_window: bool = bool(in_reach) and draw(st.booleans())
    if at_a_window:
        start = draw(st.sampled_from(in_reach)).start
    else:
        start = time(draw(st.integers(0, 23)), draw(st.sampled_from((0, 15, 30, 45))))
    drawn = PlannedSession(
        day=day,
        start=start,
        sport=sport,
        environment=draw(st.sampled_from(SPORT_ENVIRONMENTS[sport])),
        # Some of the time a fill template of the made-up file, whose sessions S-LENGTH
        # holds to the template's least and most.
        template_id=draw(st.sampled_from(("made_up_a", "made_up_b", "made_up_c", *FILL_IDS))),
        level=draw(st.none() | st.integers(0, 3)),
        key=(keyed := draw(st.booleans()) if key is None else key),
        # A session that is not a key session is fill or the week's long ride. Drawing
        # the reason and the fill templates changed the examples every property of the
        # checks draws; none depends on particular examples.
        reason="key" if keyed else draw(st.sampled_from(("fill", "long"))),
        category=draw(st.sampled_from(CATEGORIES)),
        steps=tuple(
            draw(st.lists(items(snapshot, sport=sport, exact=exact), min_size=1, max_size=4))
        ),
        load=draw(LOADS),
        snapshot=snapshot,
    )
    if bricks:
        drawn = replace(drawn, brick=draw(st.none() | st.integers(1, 3)))
    if not hr_ceiling:
        return drawn
    run_lthr = draw(LTHRS if every else st.none() | LTHRS)
    drawn = replace(drawn, snapshot=replace(snapshot, run_lthr=run_lthr))
    return _with_hr_ceilings(draw, drawn, exact)


@st.composite
def a_brick(
    draw: st.DrawFn,
    days: Sequence[date],
    windows: Mapping[date, Sequence[Window]] | None = None,
    *,
    exact: bool = False,
    every: bool = False,
) -> tuple[PlannedSession, ...]:
    """The legs of one brick of a kind of `BRICKS` on one of `days`, none of them a key
    session, each starting when the one before it ends while that is before midnight:
    a brick S-BRICK may pass, though its legs may lie outside a window or share a
    day with other sessions."""
    kind = draw(st.sampled_from(tuple(BRICKS)))
    day = draw(st.sampled_from(days))
    legs: list[PlannedSession] = []
    for place, sport in enumerate(BRICKS[kind], start=1):
        one = draw(sessions([day], windows, exact=exact, every=every, key=False, sports=(sport,)))
        if legs and legs[-1].end_seconds < SECONDS_IN_A_DAY:
            end = legs[-1].end_seconds
            one = replace(one, start=time(end // 3_600, end % 3_600 // 60, end % 60))
        legs.append(replace(one, brick=place))
    return tuple(legs)


@st.composite
def day_windows(draw: st.DrawFn) -> list[Window]:
    """A day's windows as the athlete may set them: at most four, none overlapping, each
    at least 15 minutes, on quarter hours."""
    quarters = draw(st.lists(st.integers(0, 95), min_size=0, max_size=8, unique=True).map(sorted))
    windows: list[Window] = []
    for start, end in zip(quarters[::2], quarters[1::2], strict=False):
        sports = draw(
            st.none()
            | st.lists(st.sampled_from(WINDOW_SPORTS), min_size=1, max_size=3, unique=True)
        )
        windows.append(
            Window(
                start=time(start // 4, start % 4 * 15),
                end=time(end // 4, end % 4 * 15),
                sports=tuple(sports) if sports is not None else None,
            )
        )
    return windows


@dataclass(frozen=True)
class CheckedWeek:
    """A planned week and the context it is checked in."""

    week: PlannedWeek
    context: WeekContext


@st.composite
def checked_weeks(
    draw: st.DrawFn,
    *,
    exact: bool = False,
    every: bool = False,
    sports: Sequence[Sport] = SPORTS,
    bricks: bool = False,
    hr_ceiling: bool = False,
    doubles: bool = False,
    events: bool = False,
) -> CheckedWeek:
    """A planned week of up to ten sessions of `sports` and a context for it, which
    plans all seven days or fewer.

    `exact` draws every step resolved as `resolve` gives it; `every`, every
    snapshot with every threshold. `bricks` draws each session's place in a brick
    anyhow and, last, may add the legs of a brick of every sport (`a_brick`); without
    it every value is drawn as before bricks. `hr_ceiling` draws heart rate ceilings
    in the week's sessions as `sessions` does, last in each; the week before and a
    brick's legs have none. Without it every value is drawn as before.

    `doubles` (double-threshold days of stage 3) may add, last of all, one or two
    days of the week each holding two more key sessions of category `moderate`
    (`a_double_day`), so that a day of two threshold sessions, which sessions
    drawn one by one seldom make, is often there; with the week's other sessions
    such a day may also hold more. Without it every value is drawn as before.
    `events` draws, last of all, the events near the week into the context
    (`events_near`); off by default, so a draw without it is drawn as before
    events (step 15 of stage 3).
    """
    methodology = draw(methodologies())
    week: Week = week_of(draw(mondays()))
    days = week.days
    before_days = [day - timedelta(days=7) for day in days]
    windows = {day: draw(day_windows()) for day in days}
    drawn = draw(
        st.lists(
            sessions(
                days,
                windows,
                exact=exact,
                every=every,
                sports=sports,
                bricks=bricks,
                hr_ceiling=hr_ceiling,
            ),
            min_size=0,
            max_size=10,
        )
    )
    # One week in ten also has a key session on every day, which W-CROSS refuses
    # and which sessions drawn one by one almost never make.
    if draw(st.integers(0, 9)) == 0:
        drawn += [
            draw(
                sessions(
                    [day],
                    windows,
                    exact=exact,
                    every=every,
                    key=True,
                    sports=sports,
                    bricks=bricks,
                    hr_ceiling=hr_ceiling,
                )
            )
            for day in days
        ]
    planned = PlannedWeek(
        week=week, phase=draw(st.sampled_from(PHASE_NAMES)), sessions=tuple(drawn)
    )
    context = WeekContext(
        methodology=methodology,
        windows=windows,
        limits=Limits(
            max_sessions_per_day=draw(st.integers(1, 2)),
            weekly_minutes_max=draw(st.none() | st.integers(2, 80).map(lambda half: half * 30)),
        ),
        fitness_before=draw(hundredths(0, 15_000)),
        before=tuple(draw(st.lists(sessions(before_days, sports=sports), min_size=0, max_size=4))),
        # Most often all seven; fewer in the week of an event (spec 10.2). Drawn
        # last, so that every value drawn before it is drawn as it was.
        planned_days=draw(st.just(7) | st.integers(0, 6)),
    )
    if bricks and draw(st.booleans()):
        brick = draw(a_brick(days, windows, exact=exact, every=every))
        planned = replace(planned, sessions=(*planned.sessions, *brick))
    if doubles and draw(st.booleans()):
        for day in draw(st.lists(st.sampled_from(days), min_size=1, max_size=2, unique=True)):
            pair = draw(a_double_day(day, windows, exact=exact, every=every, sports=sports))
            planned = replace(planned, sessions=(*planned.sessions, *pair))
    if events:
        context = replace(context, events=draw(events_near(week)))
    return CheckedWeek(planned, context)


@st.composite
def a_double_day(
    draw: st.DrawFn,
    day: date,
    windows: Mapping[date, Sequence[Window]] | None = None,
    *,
    exact: bool = False,
    every: bool = False,
    sports: Sequence[Sport] = SPORTS,
) -> tuple[PlannedSession, PlannedSession]:
    """Two key sessions of category `moderate` on `day`, threshold sessions
    (`app.planner.doubles.is_threshold`), each of any of `sports` and level, starting
    anywhere: what a double threshold day holds, its faults included."""
    pair = [
        replace(
            draw(sessions([day], windows, exact=exact, every=every, key=True, sports=sports)),
            category="moderate",
        )
        for _ in range(2)
    ]
    return pair[0], pair[1]


# How far from a week the events near it are, in days either side: a B event's
# lighter days, at most five, and the day of the hard session after an event
# reach no further into the week than this.
EVENTS_NEAR_DAYS = 8
# The most events drawn about a week.
_EVENTS_MAX = 3


@st.composite
def an_event(draw: st.DrawFn, days: Sequence[date]) -> EventDay:
    """An event on one of `days`: A, B or C, a B event with 3 to 5 lighter days, the
    bounds of the goal (step 15 of stage 3)."""
    day = draw(st.sampled_from(days))
    priority: EventPriority = draw(st.sampled_from(get_args(EventPriority)))
    light = draw(st.integers(3, 5)) if priority == "B" else 0
    return EventDay(day=day, priority=priority, light_days=light)


def events_near(week: Week, least: int = 0) -> st.SearchStrategy[tuple[EventDay, ...]]:
    """Up to three events within `EVENTS_NEAR_DAYS` days of the week, either side, or
    in it; at least `least` of them, none by default."""
    reach = timedelta(days=EVENTS_NEAR_DAYS)
    first = week.first_day - reach
    days = [
        first + timedelta(days=offset) for offset in range((week.last_day + reach - first).days + 1)
    ]
    return st.lists(an_event(days), min_size=least, max_size=_EVENTS_MAX).map(tuple)


def events_far(week: Week) -> st.SearchStrategy[tuple[EventDay, ...]]:
    """One to three events more than `EVENTS_NEAR_DAYS` days before the week's Monday
    or after its Sunday, up to five weeks away: none of them, nor their lighter days,
    can touch a check of the week, whose week before reaches back seven days."""
    gap = EVENTS_NEAR_DAYS + 1
    before = [week.first_day - timedelta(days=gap + offset) for offset in range(28)]
    after = [week.last_day + timedelta(days=gap + offset) for offset in range(28)]
    return st.lists(an_event([*before, *after]), min_size=1, max_size=_EVENTS_MAX).map(tuple)


def later_sessions(week: Week) -> st.SearchStrategy[PlannedSession]:
    """A session dated on or after the week's Monday, which a context's `before` ignores."""
    return sessions([*week.days, week.last_day + timedelta(days=1)])


# --- the week builder's inputs ----------------------------------------------------------


@dataclass(frozen=True, repr=False)
class Shown(LoadedMethodology):
    """A loaded methodology shown by what it was made from, so that a failing example
    reads short: the whole file's repr runs to pages."""

    shown: str = ""

    def __repr__(self) -> str:
        return self.shown

    def _repr_pretty_(self, printer: Any, cycle: bool) -> None:
        # Hypothesis prints a failing example with its own printer, which shows a
        # dataclass field by field unless the class says how.
        printer.text(self.shown)


def _shown(loaded: LoadedMethodology, shown: str) -> Shown:
    return Shown(
        methodology=loaded.methodology,
        sha256=loaded.sha256,
        file_name=loaded.file_name,
        phases=loaded.phases,
        shown=shown,
    )


@functools.cache
def shown_made_up(made: MadeUp) -> Shown:
    return _shown(load_made_up(made), repr(made))


@functools.cache
def shown_polarized() -> Shown:
    """The shipped Polarized file (spec 9.3), loaded once."""
    return _shown(load_file(INSTALLED_DIR / "polarized_80_20.yaml"), "polarized_80_20")


@functools.cache
def shown_pyramidal() -> Shown:
    """The shipped Pyramidal file (spec 9.3), loaded once. No strategy draws it: a test
    puts it in place of the drawn methodology, so every example is drawn as before."""
    return _shown(load_file(INSTALLED_DIR / "pyramidal.yaml"), "pyramidal")


@functools.cache
def shown_norwegian() -> Shown:
    """The shipped Norwegian file (spec 9.5), loaded once. No strategy draws it: a test
    puts it in place of the drawn methodology, so every example is drawn as before."""
    return _shown(load_file(INSTALLED_DIR / "norwegian.yaml"), "norwegian")


def week_methodologies() -> st.SearchStrategy[Shown]:
    """A made-up methodology for three of the four values 0 to 3, the shipped Polarized
    file for the fourth: the made-up files vary what the builder reads, and the shipped
    one is what it will plan with."""
    # A failing example shrinks towards 0, a made-up file.
    return st.integers(0, 3).flatmap(
        lambda one: st.just(shown_polarized()) if one == 3 else made_up().map(shown_made_up)
    )


def _has_work(steps: Sequence[Any]) -> bool:
    return any(
        _has_work(one.steps) if isinstance(one, Repeat) else one.type == "work" for one in steps
    )


def _ceilinged_block(block: Methodology, below: int) -> Methodology:
    """The block with a heart rate ceiling `below` LTHR on each key template a file may give
    one: of the bike or the run, with no target by heart rate and a work step."""
    templates = tuple(
        one.model_copy(update={"hr_ceiling": HrCeiling(below_lthr=below)})
        if one.sport != "swim" and "lthr" not in anchors(one) and _has_work(one.steps)
        else one
        for one in block.key_sessions.templates
    )
    key_sessions = block.key_sessions.model_copy(update={"templates": templates})
    return block.model_copy(update={"key_sessions": key_sessions})


# Ceilinged methodologies by the id of the one they were made from and the beats, which
# is kept beside them so that its id stays its own.
_CEILINGED: dict[tuple[int, int], tuple[LoadedMethodology, Shown]] = {}


def hr_ceilinged(loaded: LoadedMethodology, below: int) -> Shown:
    """The methodology with a heart rate ceiling `below` LTHR on each key template of the
    bike and the run that may have one, in the base and in every merged phase (the
    Norwegian step of stage 3). Its templates are otherwise the same, so levels drawn
    for the methodology hold for it too; it passes the file's cross-checks, and its
    merged phases find no more problems than the methodology's. Made once for each
    methodology and number."""
    key = (id(loaded), below)
    if key not in _CEILINGED:
        methodology = _ceilinged_block(loaded.methodology, below)
        assert cross_checks(methodology) == []
        made = Shown(
            methodology=methodology,
            sha256=loaded.sha256,
            file_name=loaded.file_name,
            phases=MappingProxyType(
                {name: _ceilinged_block(one, below) for name, one in loaded.phases.items()}
            ),
            shown=f"{loaded!r} with a heart rate ceiling {below} below LTHR",
        )
        # A merged phase is not a whole file (the taper's progression is a taper):
        # the ceilings add no problem to what its checks find.
        for name in PHASE_NAMES:
            assert cross_checks(made.phase(name)) == cross_checks(loaded.phase(name))
        _CEILINGED[key] = (loaded, made)
    return _CEILINGED[key][1]


def _double_days_block(block: Methodology, double_days: DoubleDays | None) -> Methodology:
    """The block with `double_days` under its key sessions (none for None), all else the
    same."""
    key_sessions = block.key_sessions.model_copy(update={"double_days": double_days})
    return block.model_copy(update={"key_sessions": key_sessions})


# Methodologies with double days laid on, by the id of the one they were made from and
# the block's two numbers, kept beside it so that its id stays its own.
_DOUBLE_DAYS: dict[tuple[int, int, int], tuple[LoadedMethodology, Shown]] = {}


def double_days_laid(
    loaded: LoadedMethodology, per_week_max: int = 2, hours_between_min: int = 6
) -> Shown:
    """The methodology with a `double_days` block of the two numbers laid on its base and
    on every merged phase (double-threshold days of stage 3), all else the same, so that
    the same week is judged on a file with and without the block. Made once for each
    methodology and pair of numbers.

    Unlike `hr_ceilinged`, the file's cross-checks are not asked: the block's own
    (two threshold templates in each sport, room among the key sessions) are the
    loader's, tested with the block in `tests/methodology/test_double_days.py`, and
    a made-up file seldom has two threshold templates in each sport. The validator
    reads the block alone, whatever the templates."""
    key = (id(loaded), per_week_max, hours_between_min)
    if key not in _DOUBLE_DAYS:
        block = DoubleDays(per_week_max=per_week_max, hours_between_min=hours_between_min)
        made = Shown(
            methodology=_double_days_block(loaded.methodology, block),
            sha256=loaded.sha256,
            file_name=loaded.file_name,
            phases=MappingProxyType(
                {name: _double_days_block(one, block) for name, one in loaded.phases.items()}
            ),
            shown=f"{loaded!r} with double days {per_week_max} a week, "
            f"{hours_between_min} hours apart",
        )
        _DOUBLE_DAYS[key] = (loaded, made)
    return _DOUBLE_DAYS[key][1]


# Methodologies with the double days taken off, by the id of the one they were made from,
# kept beside it so that its id stays its own.
_NO_DOUBLE_DAYS: dict[int, tuple[LoadedMethodology, Shown]] = {}


def without_double_days(loaded: LoadedMethodology) -> Shown:
    """The methodology with no `double_days` block on its base nor on any merged phase,
    all else the same, its hash included: the shipped Norwegian file as it was before its
    version 2 carried the block (2026-12-09), so that a week is judged on a file with and
    without it. Made once for each methodology."""
    key = id(loaded)
    if key not in _NO_DOUBLE_DAYS:
        made = Shown(
            methodology=_double_days_block(loaded.methodology, None),
            sha256=loaded.sha256,
            file_name=loaded.file_name,
            phases=MappingProxyType(
                {name: _double_days_block(one, None) for name, one in loaded.phases.items()}
            ),
            shown=f"{loaded!r} without double days",
        )
        _NO_DOUBLE_DAYS[key] = (loaded, made)
    return _NO_DOUBLE_DAYS[key][1]


def family_id(distance: NamedFormat, template_id: str) -> str:
    """The id `distances_laid` gives the copy of a key template in the family of
    `distance`: the distance, then the template's id. A prefix keeps the order of the
    ids, which a sort by id would read."""
    return f"{distance}_{template_id}"


def _families_block(block: Methodology, distances: tuple[NamedFormat, ...]) -> Methodology:
    """The block with, right after each of its key templates, a copy of it for each of
    `distances` (`family_id`, `distance`), and meant for a triathlon of those formats."""
    templates = tuple(
        copy
        for one in block.key_sessions.templates
        for copy in (
            one,
            *(
                one.model_copy(update={"id": family_id(distance, one.id), "distance": distance})
                for distance in distances
            ),
        )
    )
    key_sessions = block.key_sessions.model_copy(update={"templates": templates})
    return block.model_copy(
        update={
            "key_sessions": key_sessions,
            "meant_for": MeantFor(discipline="triathlon", formats=distances),
        }
    )


# Methodologies with families of key templates laid on, by the id of the one they were
# made from and the distances, kept beside it so that its id stays its own.
_FAMILIES: dict[tuple[int, tuple[NamedFormat, ...]], tuple[LoadedMethodology, Shown]] = {}


def distances_laid(
    loaded: LoadedMethodology, distances: tuple[NamedFormat, ...] = ("half",)
) -> Shown:
    """The methodology with a family of key templates for each of `distances` laid on its
    base and on every merged phase (long distance, stage 3): right after each key
    template, a copy of it that differs only by its id (`family_id`) and its `distance`,
    and the file meant for a triathlon of those formats. So a plan of one of those
    distances takes, in each phase, exactly the copies of the phase's own templates
    (`key_templates_for`), and a plan of none, or of another distance, takes the phase's
    own templates: a week of a distance is the week of the methodology itself with each
    key template's id given its family's. Where the methodology's cross-checks find
    nothing, in its base or a merged phase, the file's find nothing either. Made once for
    each methodology and distances."""
    key = (id(loaded), distances)
    if key not in _FAMILIES:
        methodology = _families_block(loaded.methodology, distances)
        # A drawn file with a block laid on may already fail a cross-check, which each
        # family then fails in its own words.
        if not cross_checks(loaded.methodology):
            assert cross_checks(methodology) == []
        made = Shown(
            methodology=methodology,
            sha256=loaded.sha256,
            file_name=loaded.file_name,
            phases=MappingProxyType(
                {name: _families_block(one, distances) for name, one in loaded.phases.items()}
            ),
            shown=f"{loaded!r} with families of {', '.join(distances)}",
        )
        for name in PHASE_NAMES:
            if not cross_checks(loaded.phase(name)):
                assert cross_checks(made.phase(name)) == []
        _FAMILIES[key] = (loaded, made)
    return _FAMILIES[key][1]


def _long_block(block: Methodology, at: int, sports: tuple[Sport, ...]) -> Methodology:
    """The block with, in each group of key templates a plan can take (no distance, and
    each distance its templates carry), the template number `at` of each of `sports`, the
    bike and the run alone, counted round its templates of that sport, marked `long`."""
    templates = block.key_sessions.templates
    marked: set[int] = set()
    for distance in (None, *sorted({one.distance for one in templates if one.distance})):
        group = [index for index, one in enumerate(templates) if one.distance == distance]
        for sport in sports:
            of_sport = [index for index in group if templates[index].sport == sport]
            if sport != "swim" and of_sport:
                marked.add(of_sport[at % len(of_sport)])
    laid = tuple(
        one.model_copy(update={"long": True}) if index in marked else one
        for index, one in enumerate(templates)
    )
    key_sessions = block.key_sessions.model_copy(update={"templates": laid})
    return block.model_copy(update={"key_sessions": key_sessions})


# Methodologies with the long mark laid on, by the id of the one they were made from, the
# place and the sports, kept beside it so that its id stays its own.
_LONG: dict[tuple[int, int, tuple[Sport, ...]], tuple[LoadedMethodology, Shown]] = {}


def long_laid(
    loaded: LoadedMethodology, at: int = 0, sports: tuple[Sport, ...] = ("bike", "run")
) -> Shown:
    """The methodology with one key template of each of `sports` (the bike and the run;
    a swim is never long) marked `long` in each group of its base and of every merged
    phase (long distance, stage 3): the sport's template number `at` in the group, counted
    round, all else the same, its hash included. So a week is built on a file with and
    without the mark, and its ids, templates and levels hold for both. Where the
    methodology's cross-checks find nothing, in its base or a merged phase, the file's
    find nothing either, but the one problem of a template of category moderate marked
    long beside double days (`LONG_BESIDE_DOUBLE_DAYS`, piece 4): the loader refuses
    such a file, and the mark is still laid on one with double days (the shipped
    Norwegian file drawn by `doubles_week_inputs`) so that the builder is shown to keep
    its own rules on it too, which is why the properties of the long key session set
    the double days aside. Made once for each methodology, place and sports."""
    key = (id(loaded), at, sports)
    if key not in _LONG:
        methodology = _long_block(loaded.methodology, at, sports)
        if not cross_checks(loaded.methodology):
            assert _but_long_beside_double_days(cross_checks(methodology)) == []
        made = Shown(
            methodology=methodology,
            sha256=loaded.sha256,
            file_name=loaded.file_name,
            phases=MappingProxyType(
                {name: _long_block(one, at, sports) for name, one in loaded.phases.items()}
            ),
            shown=f"{loaded!r} with template {at} of {', '.join(sports)} marked long",
        )
        for name in PHASE_NAMES:
            if not cross_checks(loaded.phase(name)):
                assert _but_long_beside_double_days(cross_checks(made.phase(name))) == []
        _LONG[key] = (loaded, made)
    return _LONG[key][1]


def _but_long_beside_double_days(problems: list[Problem]) -> list[Problem]:
    """The problems but those of a template of category moderate marked long beside
    double days, which `long_laid` may lay on purpose."""
    return [one for one in problems if one.reason != LONG_BESIDE_DOUBLE_DAYS]


def _window(start: int, end: int, sports: tuple[str, ...] | None) -> Window:
    """A window from quarter hour `start` to quarter hour `end` of the day."""
    return Window(
        start=time(start // 4, start % 4 * 15), end=time(end // 4, end % 4 * 15), sports=sports
    )


# A long window allows any sport (the first choice, as most windows do) or names
# some: the bike among others, or not the bike, which a key session or an easy
# ride cannot take.
_LONG_SPORTS: st.SearchStrategy[tuple[str, ...] | None] = st.none() | st.sampled_from(
    (("bike",), ("bike", "run"), ("run",), ("swim",))
)


@st.composite
def long_windows(draw: st.DrawFn) -> list[Window]:
    """One or two windows of one to six hours, on quarter hours, the first starting by
    16:00 and the second cut short at 23:45 (down to 15 minutes, or left out when no
    room is left): long enough for a key session or a long ride, which the many short
    windows of `day_windows` seldom are."""
    start = draw(st.integers(0, 64))
    end = start + draw(st.integers(4, 24))
    windows = [_window(start, end, draw(_LONG_SPORTS))]
    if draw(st.booleans()):
        second = end + draw(st.integers(0, 8))
        second_end = min(second + draw(st.integers(4, 24)), 95)
        if second_end - second >= 1:
            windows.append(_window(second, second_end, draw(_LONG_SPORTS)))
    return windows


@st.composite
def short_windows(draw: st.DrawFn) -> list[Window]:
    """One to four windows of 15 or 30 minutes, each starting on a different hour: too
    short for an easy ride whose least is longer than 30 minutes, and for every key
    session of the files but the made-up intervals at their first level, which last
    10 + 3 x (3 + 2) + 5 = 30 minutes (`tests.methodology.documents`) and so just fit a
    window of 30 minutes. The made-up tempo lasts 35 minutes and the shortest key
    session of the Polarized file, its short intervals at their first level,
    20 + 4 x (4 + 3) + 15 = 63 minutes."""
    hours = draw(st.lists(st.integers(0, 22), min_size=1, max_size=4, unique=True).map(sorted))
    return [_window(hour * 4, hour * 4 + draw(st.integers(1, 2)), None) for hour in hours]


def windows_of_a_day() -> st.SearchStrategy[list[Window]]:
    """A day's windows as an athlete may set them: none, the many of `day_windows`, one or
    two long ones (two of the five choices, so that key sessions and long rides fit
    often), or a few short ones. Long comes first, since Hypothesis draws the first
    choice more often than the others."""
    return st.sampled_from(("long", "drawn", "long", "short", "none")).flatmap(
        lambda kind: {
            "none": st.just([]),
            "drawn": day_windows(),
            "long": long_windows(),
            "short": short_windows(),
        }[kind]
    )


def weekly_templates() -> st.SearchStrategy[dict[Weekday, tuple[Window, ...]]]:
    """An athlete's weekly template: each weekday's windows (`windows_of_a_day`)."""
    return st.fixed_dictionaries({day: windows_of_a_day().map(tuple) for day in WEEKDAYS})


@st.composite
def limits(draw: st.DrawFn) -> Limits:
    """One to three sessions a day; no most of weekly hours, or one from 1 h to 40 h in
    half hours (`app.athlete.availability`). A most first, since Hypothesis draws the
    first choice more often and a week held by its hours needs one."""
    return Limits(
        max_sessions_per_day=draw(st.integers(1, 3)),
        weekly_minutes_max=draw(st.integers(2, 80).map(lambda half: half * 30) | st.none()),
    )


@st.composite
def preferences(draw: st.DrawFn, *, easy_rides: EasyRides | None = None) -> Preferences:
    """Each wish there or not, the long ride's day never the rest day (as `check` of
    `app.athlete.preferences` refuses), and either environment unless `easy_rides`."""
    long_ride_day = draw(st.none() | st.sampled_from(WEEKDAYS))
    rest_day = draw(st.none() | st.sampled_from(WEEKDAYS).filter(lambda day: day != long_ride_day))
    environment: EasyRides = (
        draw(st.sampled_from(("trainer", "outdoor"))) if easy_rides is None else easy_rides
    )
    return Preferences(long_ride_day=long_ride_day, rest_day=rest_day, easy_rides=environment)


def levels(methodology: LoadedMethodology) -> st.SearchStrategy[dict[str, int]]:
    """For each key template id of the file and its phases, no level or one from 0 to 6:
    past a template's last, which the builder takes as its last."""
    ids = sorted(
        {
            one.id
            for blocks in (methodology.methodology, *methodology.phases.values())
            for one in blocks.key_sessions.templates
        }
    )
    return st.fixed_dictionaries({}, optional={one: st.integers(0, 6) for one in ids})


# A target: a usual one, one far above anything a week can carry, a small one
# from 1 to 50, or none; in that order, since Hypothesis draws the first choice
# more often than the others.
TARGETS: st.SearchStrategy[float] = st.one_of(
    hundredths(5_000, 80_000), st.just(100_000.0), hundredths(100, 5_000), st.just(0.0)
)


@st.composite
def before(
    draw: st.DrawFn,
    methodology: LoadedMethodology,
    phase: PhaseName,
    monday: date,
    snapshot: Snapshot,
) -> tuple[PlannedSession, ...]:
    """The week before: none, by a drawn boolean, or one to three key sessions of the phase's
    templates of the bike that the snapshot resolves, made by `key_session` on different
    days of the week before, at a quarter hour, so that the templates going on and the
    spacing across the Monday are drawn."""
    templates = [
        one
        for one in methodology.phase(phase).key_sessions.templates
        if one.sport == "bike" and can_resolve(one, snapshot)
    ]
    if not templates or draw(st.booleans()):
        return ()
    # Days of the week before as offsets from its Monday, each from two of the
    # fourteen values 0 to 13 (6, 6, 5, 5, 4, 4, 3, 3, ...), the last day first: the
    # low end Hypothesis draws more often, and a failing example shrinks to, is the
    # Sunday, whose key session the spacing across the Monday judges.
    days = draw(
        st.lists(st.integers(0, 13).map(lambda n: 6 - n // 2), min_size=1, max_size=3, unique=True)
    )
    made: list[PlannedSession] = []
    for offset in days:
        template = draw(st.sampled_from(templates))
        level = None if template.levels is None else draw(st.integers(0, len(template.levels) - 1))
        made.append(
            key_session(
                template,
                level,
                day=monday - timedelta(days=7 - offset),
                start=time(draw(st.integers(0, 23)), draw(st.sampled_from((0, 15, 30, 45)))),
                snapshot=snapshot,
            )
        )
    return tuple(made)


# What a week's target is drawn as set by: the three there were before the week
# brief, so that every week is drawn as it was; the week builder reads no
# set_by (a ruling of the week brief step).
SET_BYS: tuple[SetBy, ...] = ("progression", "ramp", "ceiling")


@st.composite
def week_inputs(draw: st.DrawFn, *, events: bool = False) -> WeekInputs:
    """What a week is built from (`app.planner.week.WeekInputs`), every value one its
    constructor accepts, drawn wide enough that every kind of answer comes out: weeks with
    and without easy rides, weeks above their target, and each refusal.

    - The methodology: `week_methodologies`.
    - The week: a Monday of `mondays`, any phase, all seven days planned (the first of
      two choices, as in all but an event's week) or 0 to 6, a target of `TARGETS`
      (0 with no planned day, as `OutlineWeek` requires), any kind and set_by.
    - The windows: by a drawn boolean, one weekly template, each day given its
      weekday's, as the ceiling is built; or some days, each on its own, and the others
      left out of the mapping, which is a day of no windows: a week of few days is
      the one whose key sessions may find no place.
    - The limits (`limits`), the preferences (`preferences`), the snapshot: every
      threshold of `snapshots`, the bike's two kept in 4 of 8 choices, since a missing one refuses
      the week before anything else is tried; the LTHR taken away in 2 of them (it
      refuses only some weeks), the FTP in 1 and both in 1, so that `no_ftp` and
      `no_lthr` come out.
    - The levels (`levels`), a fitness from 0 to 150, and the week before (`before`).

    `events` (step 15 of stage 3, part 2), off by default and drawn last so that every
    other value is drawn as before, draws one to three events near the week
    (`events_near`) and closes the day of each B or C event among them
    (`with_events_near`).
    """
    methodology = draw(week_methodologies())
    week = week_of(draw(mondays()))
    phase: PhaseName = draw(st.sampled_from(PHASE_NAMES))
    # Fewer than seven as 6 less a number from 0 to 6: a failing example shrinks
    # towards 6 planned days. Hypothesis draws both ends of a range more often than
    # the values between, so a week of no planned day is still drawn.
    planned_days = draw(st.just(7) | st.integers(0, 6).map(lambda fewer: 6 - fewer))
    kinds: tuple[WeekKind, ...] = get_args(WeekKind)
    outline = OutlineWeek(
        week=week,
        phase=phase,
        kind=draw(st.sampled_from(kinds)),
        planned_days=planned_days,
        target_load=0.0 if planned_days == 0 else draw(TARGETS),
        set_by=draw(st.sampled_from(SET_BYS)),
    )
    windows: dict[date, tuple[Window, ...]]
    if draw(st.booleans()):
        template = draw(weekly_templates())
        windows = {day: template[WEEKDAYS[day.weekday()]] for day in week.days}
    else:
        # As many days as 7 less a number from 0 to 7, in an order drawn: a failing
        # example shrinks towards all seven days.
        kept = 7 - draw(st.integers(0, 7))
        days = sorted(draw(st.permutations(week.days))[:kept])
        windows = {day: tuple(draw(windows_of_a_day())) for day in days}
    # Every threshold drawn here; the lines below take the bike's away. A week drawn
    # here is planned for the bike alone, the default, which reads no threshold pace
    # and no CSS (`sports_week_inputs` draws the other sports).
    snapshot = draw(snapshots(every=True))
    # Of the 8 choices, 4 keep both, 2 take the LTHR away, 1 the FTP and 1 both: a
    # missing threshold refuses the week before anything else is tried. Without an
    # LTHR is the first choice after "none", since it refuses only some weeks.
    missing = draw(st.sampled_from(("none", "lthr", "none", "ftp", "none", "lthr", "none", "both")))
    if missing in ("ftp", "both"):
        snapshot = replace(snapshot, ftp=None)
    if missing in ("lthr", "both"):
        snapshot = replace(snapshot, lthr=None)
    drawn = WeekInputs(
        methodology=methodology,
        week=outline,
        windows=windows,
        limits=draw(limits()),
        preferences=draw(preferences()),
        snapshot=snapshot,
        levels=draw(levels(methodology)),
        fitness_before=draw(hundredths(0, 15_000)),
        before=draw(before(methodology, phase, week.first_day, snapshot)),
    )
    return drawn if not events else draw(with_events_near(drawn))


def closed_on(
    windows: Mapping[date, Sequence[Window]], events: Sequence[EventDay]
) -> dict[date, tuple[Window, ...]]:
    """The windows with none on the day of a B or C event, as the store closes it."""
    shut = closed_days(events)
    return {day: () if day in shut else tuple(of_day) for day, of_day in windows.items()}


@st.composite
def with_events_near(draw: st.DrawFn, inputs: WeekInputs) -> WeekInputs:
    """The week with one to three events near it (`events_near`), the day of each B or
    C event closed (`closed_on`): what the constructor of `WeekInputs` takes. A week
    with none is the week as drawn, which the properties before events hold."""
    found = draw(events_near(inputs.week.week, least=1))
    return replace(inputs, windows=closed_on(inputs.windows, found), events=found)


@st.composite
def with_events_far(draw: st.DrawFn, inputs: WeekInputs) -> WeekInputs:
    """The week with one to three events far from it (`events_far`): none of their days
    is in the week, so no window is closed."""
    return replace(inputs, events=draw(events_far(inputs.week.week)))


# Every set of sports a week may be planned for, the bike alone first: a failing
# example shrinks towards it.
SETS_OF_SPORTS: tuple[tuple[Sport, ...], ...] = (
    ("bike",),
    ("bike", "run"),
    ("bike", "swim"),
    ("bike", "run", "swim"),
    ("run",),
    ("swim",),
    ("run", "swim"),
)

# A window's sports in a week of several sports: any (the first choice), or one or
# two of the three named, so that a window one sport alone may take is drawn.
_SPORTS_OF_A_WINDOW: st.SearchStrategy[tuple[str, ...] | None] = st.none() | st.sampled_from(
    (("bike",), ("run",), ("swim",), ("bike", "run"), ("bike", "swim"), ("run", "swim"))
)


@st.composite
def sports_week_inputs(
    draw: st.DrawFn, *, hr_ceiling: bool = False, events: bool = False
) -> WeekInputs:
    """What a week of any set of sports is built from: `week_inputs`, then, drawn after
    it so that what it draws is drawn as it was,

    - the methodology: by a drawn boolean, the first choice, the shipped Polarized
      file, the only one with easy runs and swims, in place of the one drawn;
    - the sports, one of `SETS_OF_SPORTS`;
    - by a drawn boolean, each window's sports drawn again (`_SPORTS_OF_A_WINDOW`),
      since `week_inputs` seldom names the swim or two sports;
    - a snapshot with every threshold (`snapshots(every=True)`): a missing one only
      refuses the week, which `week_inputs` already draws for the bike;
    - a long run's day, none or a weekday that is neither the rest day, the long
      ride's day nor the day after it, as `check` of `app.athlete.preferences`
      refuses;
    - by a drawn boolean, a long ride on the Sunday before, of a fill template of
      the bike the snapshot resolves, so that the Monday after it is drawn.

    `hr_ceiling` draws, last, a number of beats below LTHR (`BELOW_LTHR`) and the
    run's LTHR, and puts in place of the methodology the same file with that heart
    rate ceiling on each key template of the bike and the run that may have one
    (`hr_ceilinged`), and the run's LTHR in the snapshot: off by default, so a draw
    without it is drawn as before the Norwegian step of stage 3.

    `events`, off by default and drawn last of all, draws the events near the week as
    `week_inputs` does (`with_events_near`).
    """
    base = draw(week_inputs())
    if draw(st.booleans()):
        base = replace(base, methodology=shown_polarized())
    sports = draw(st.sampled_from(SETS_OF_SPORTS))
    windows = base.windows
    if draw(st.booleans()):
        windows = {
            day: tuple(replace(one, sports=draw(_SPORTS_OF_A_WINDOW)) for one in of_day)
            for day, of_day in base.windows.items()
        }
    snapshot = draw(snapshots(every=True))
    wishes = base.preferences
    after_long_ride = (
        None
        if wishes.long_ride_day is None
        else WEEKDAYS[(WEEKDAYS.index(wishes.long_ride_day) + 1) % len(WEEKDAYS)]
    )
    long_run_day = draw(
        st.none()
        | st.sampled_from(WEEKDAYS).filter(
            lambda day: day not in (wishes.rest_day, wishes.long_ride_day, after_long_ride)
        )
    )
    before = tuple(base.before)
    rides = [
        one
        for one in base.methodology.phase(base.week.phase).fill_sessions.templates
        if one.sport == "bike" and can_resolve(one, snapshot)
    ]
    if len(rides) > 0 and draw(st.booleans()):
        before = (
            *before,
            fill_session(
                draw(st.sampled_from(rides)),
                draw(st.integers(4, 16)) * 900,
                day=base.week.week.first_day - timedelta(days=1),
                start=time(draw(st.integers(5, 12)), 0),
                snapshot=snapshot,
                long=True,
            ),
        )
    drawn = replace(
        base,
        sports=sports,
        windows=windows,
        snapshot=snapshot,
        preferences=replace(wishes, long_run_day=long_run_day),
        before=before,
    )
    if hr_ceiling:
        below = draw(BELOW_LTHR)
        drawn = replace(
            drawn,
            methodology=hr_ceilinged(drawn.methodology, below),
            snapshot=replace(snapshot, run_lthr=draw(LTHRS)),
        )
    return drawn if not events else draw(with_events_near(drawn))


def _kinds_allowed(day: Weekday, wishes: Preferences) -> list[BrickKind]:
    """The kinds of brick `check` of `app.athlete.preferences` lets the athlete pick for the
    day: none on the rest day, one with a ride on the long ride's day, the swim and then
    the run on the long run's day."""
    if day == wishes.rest_day:
        return []
    kinds: list[BrickKind] = list(BRICKS)
    if day == wishes.long_ride_day:
        kinds = [one for one in kinds if "bike" in BRICKS[one]]
    if day == wishes.long_run_day:
        kinds = [one for one in kinds if one == "swim_run"]
    return kinds


@st.composite
def bricks_week_inputs(draw: st.DrawFn, *, events: bool = False) -> WeekInputs:
    """What a week with bricks is built from: `sports_week_inputs`, then, drawn after it so
    that what it draws is drawn as it was, one or two brick days.

    By a drawn boolean, the first choice, the week is made one of the shipped
    Polarized file, the only one with easy runs and swims, and of all three sports:
    a brick needs two sports or more and their easy templates, which the weeks of
    `sports_week_inputs` seldom have together. Its snapshot already holds every
    threshold. Each brick is on a weekday drawn among those it may be on, of a kind `check` of
    `app.athlete.preferences` allows there (`_kinds_allowed`): by a drawn boolean, the
    first choice, one whose sports are all planned when there is one, so that the
    brick is asked; otherwise any. By a drawn boolean, the first choice, the brick's day
    is given one window of 3 to 6 hours from 05:00 to 14:00, on quarter hours, that
    names no sport or exactly the brick's sports, in place of its windows: long enough
    and allowing every sport of the brick, so that bricks are often held.

    `events`, off by default and drawn last of all, draws the events near the week as
    `week_inputs` does (`with_events_near`).
    """
    base = draw(sports_week_inputs())
    if draw(st.booleans()):
        base = replace(base, methodology=shown_polarized(), sports=("bike", "run", "swim"))
    wishes = base.preferences
    week = base.week.week
    windows = dict(base.windows)
    bricks: dict[Weekday, BrickKind] = {}
    for _ in range(draw(st.integers(1, 2))):
        days = [one for one in WEEKDAYS if one not in bricks and _kinds_allowed(one, wishes)]
        if not days:
            break
        day = draw(st.sampled_from(days))
        kinds = _kinds_allowed(day, wishes)
        planned = [one for one in kinds if set(BRICKS[one]) <= set(base.sports)]
        among = planned if bool(planned) and draw(st.booleans()) else kinds
        kind = draw(st.sampled_from(among))
        bricks[day] = kind
        if draw(st.booleans()):
            start = draw(st.integers(20, 56))
            end = start + draw(st.integers(12, 24))
            windows[week.days[WEEKDAYS.index(day)]] = (
                _window(start, end, draw(st.none() | st.just(BRICKS[kind]))),
            )
    ordered = in_weekday_order(bricks.items())
    check(
        long_ride_day=wishes.long_ride_day,
        rest_day=wishes.rest_day,
        long_run_day=wishes.long_run_day,
        bricks=ordered,
    )
    drawn = replace(base, windows=windows, preferences=replace(wishes, bricks=ordered))
    return drawn if not events else draw(with_events_near(drawn))


@st.composite
def double_windows(draw: st.DrawFn) -> tuple[Window, Window]:
    """A morning and an evening window, as an athlete who trains twice a day sets them:
    the first from 05:00 to 08:00 for 1 h 30 to 2 h 30, the second from 16:00 to 19:00
    for 1 h 15 to 2 h, on quarter hours (long enough for a threshold session of the
    Norwegian file, the longest 77 minutes), each naming no sport (the first choice of
    two) or some (`_SPORTS_OF_A_WINDOW`)."""
    sports = st.none() | _SPORTS_OF_A_WINDOW
    start = draw(st.integers(20, 32))
    first = _window(start, start + draw(st.integers(6, 10)), draw(sports))
    later = draw(st.integers(64, 76))
    second = _window(later, later + draw(st.integers(5, 8)), draw(sports))
    return first, second


@st.composite
def doubles_week_inputs(draw: st.DrawFn) -> WeekInputs:
    """What a week with double threshold days wished is built from (double-threshold days,
    stage 3): `bricks_week_inputs` or `sports_week_inputs`, by a drawn boolean, then,
    drawn after it so that what it draws is drawn as it was,

    - in three of four choices, the shipped Norwegian file in place of the one
      drawn: the only one with two threshold templates in every sport, which R2
      of the builder needs; the levels drawn name the other file, so its key
      templates stand at their first;
    - the file's `double_days` block laid on (`double_days_laid`), of 2 or 1 days a
      week and 6, 1 or 12 hours;
    - in two of three choices, two sessions a day as the athlete's most, which a
      double day needs;
    - one to three wished weekdays, and on each, in three of four choices, a
      morning and an evening window (`double_windows`) in place of its windows, so
      that a double day often has its two windows.
    """
    base = draw(bricks_week_inputs() if draw(st.booleans()) else sports_week_inputs())
    methodology: LoadedMethodology = base.methodology
    if draw(st.sampled_from((True, True, True, False))):
        methodology = shown_norwegian()
    laid = double_days_laid(
        methodology, draw(st.sampled_from((2, 1))), draw(st.sampled_from((6, 1, 12)))
    )
    limits = base.limits
    if draw(st.sampled_from((True, True, False))):
        limits = replace(limits, max_sessions_per_day=2)
    wished = draw(st.lists(st.sampled_from(WEEKDAYS), min_size=1, max_size=3, unique=True))
    week = base.week.week
    windows = dict(base.windows)
    for weekday in wished:
        if draw(st.sampled_from((True, True, True, False))):
            windows[week.days[WEEKDAYS.index(weekday)]] = draw(double_windows())
    return replace(
        base,
        methodology=laid,
        windows=windows,
        limits=limits,
        doubles=tuple(one for one in WEEKDAYS if one in wished),
    )


@functools.cache
def shipped_threshold_tests() -> LoadedThresholdTests:
    """The shipped threshold tests (`app/methodology/tests/threshold_tests.yaml`), loaded
    once."""
    return load_threshold_tests()


@st.composite
def focus_week_inputs(draw: st.DrawFn, *, events: bool = False) -> WeekInputs:
    """What a week of a marker goal's block is built from (step 16 of stage 3, part 2):
    `sports_week_inputs` or `bricks_week_inputs`, by a drawn boolean, then, drawn after it
    so that what it draws is drawn as it was,

    - a focus among the week's sports, or none (the last of the choices, so that most
      examples have a focus);
    - with a focus, whether the week holds the shipped test of the focus sport
      (`shipped_threshold_tests`, the first of two choices): then the week's kind is
      `recovery`, as the outline gives a test week.

    The snapshot of both strategies holds every threshold, so every test can be made.

    `events` (step 17 of stage 3, part 1), off by default and drawn last so that every
    other value is drawn as before: one to three events of any priority near the week
    (`with_events_near`), the day of each B or C event closed.
    """
    drawn = _focus_week_inputs(draw)
    return draw(with_events_near(drawn)) if events else drawn


def _focus_week_inputs(draw: st.DrawFn) -> WeekInputs:
    base = draw(sports_week_inputs() if draw(st.booleans()) else bricks_week_inputs())
    focus: Sport | None = draw(st.sampled_from((*base.sports, None)))
    if focus is None or not draw(st.sampled_from((True, False))):
        return replace(base, focus=focus)
    by_sport = {one.sport: one for one in shipped_threshold_tests().file.tests}
    return replace(
        base,
        week=replace(base.week, kind="recovery"),
        focus=focus,
        test=by_sport[focus],
    )


# The sets of two or three sports whose loads `loads_by_sport` draws.
_SEVERAL_SPORTS: tuple[tuple[Sport, ...], ...] = (
    ("bike", "run"),
    ("bike", "swim"),
    ("bike", "run", "swim"),
)


@st.composite
def loads_by_sport(draw: st.DrawFn) -> tuple[tuple[Sport, ...], dict[Sport, dict[date, float]]]:
    """Two or three sports, and for each a daily load (`LOADS`, 0 or at least 1) on every
    one of the same 1 to 120 days from `A_MONDAY`."""
    sports = draw(st.sampled_from(_SEVERAL_SPORTS))
    days = draw(st.integers(1, 120))
    return sports, {
        sport: {A_MONDAY + timedelta(days=at): draw(LOADS) for at in range(days)}
        for sport in sports
    }


# --- commands that edit a week (step 11 of stage 3) -------------------------------------

# Ids of stored sessions: the n-th session drawn is `UUID(int=n)`, from 1, so that a
# failing example reads short; `NO_SUCH_ID` is the id of no session.
NO_SUCH_ID = UUID(int=10_000)
# A template id that no methodology file has.
NO_SUCH_TEMPLATE = "no_such_template"
# The origins of a session of a template: `coach` is the origin of a session the coach
# wrote, and only of one (step C4 of the coach), which these weeks do not draw.
ORIGINS: tuple[Origin, ...] = tuple(one for one in get_args(Origin) if one != "coach")
# Planned two times in four, skipped or deleted one each.
STATUSES: tuple[Status, ...] = ("planned", "planned", "skipped", "deleted")
# The most sessions `checked_weeks` draws: ten, seven key sessions and a brick's three.
_SESSIONS_MAX = 20

# What a week is edited with is drawn before the week, and resolved against it once
# it is drawn. A week is a large draw, and Hypothesis draws what comes after a large
# draw far less varied: drawn after it, nine lists of commands in ten began with the
# first kind.

# A pick among options not yet known: (side, index). Side 3, one time in four, picks
# among the unlikely options (an id of no session, a template the file may not have,
# a day outside the week), any other side among the likely ones; the index is taken
# modulo how many there are.
Pick = tuple[int, int]
_PICKS: st.SearchStrategy[Pick] = st.tuples(st.integers(0, 3), st.integers(0, 999))


def _picked[T](pick: Pick, likely: Sequence[T], unlikely: Sequence[T]) -> T:
    side, index = pick
    options = unlikely if side == 3 or not likely else likely
    return options[index % len(options)]


@dataclass(frozen=True)
class _Drawn:
    """A command drawn before its week: its kind, one of ten, and every value any kind
    reads. Levels run from -1 to 4, past the ends of a template's levels on both
    sides; a length is whole minutes up to five hours (three times in four) or the
    bounds of a length and either side of them, or none."""

    kind: int
    session: Pick
    other: Pick
    template: Pick
    day: Pick
    start: time
    level: int | None
    seconds: int | None


_DRAWN: st.SearchStrategy[_Drawn] = st.builds(
    _Drawn,
    kind=st.integers(0, 9),
    session=_PICKS,
    other=_PICKS,
    template=_PICKS,
    day=_PICKS,
    start=st.builds(time, st.integers(0, 23), st.sampled_from((0, 15, 30, 45))),
    level=st.none() | st.integers(-1, 4),
    seconds=st.integers(0, 3).flatmap(
        lambda side: (
            st.integers(1, 300).map(lambda minutes: minutes * 60)
            if side < 3
            else st.none() | st.sampled_from((0, 59, 60, 61, 86_400, 86_460))
        )
    ),
)


def _command(
    drawn: _Drawn, ids: Sequence[UUID], templates: Sequence[str], others: Sequence[str], week: Week
) -> Command:
    """The command drawn, its picks among the week's ids (else the id of none), the
    file's templates (else `others`) and the week's days (else two either side)."""
    outside = [week.first_day + timedelta(days=offset) for offset in (-2, -1, 7, 8)]
    session = _picked(drawn.session, ids, (NO_SUCH_ID,))
    template = _picked(drawn.template, templates, others)
    day = _picked(drawn.day, week.days, outside)
    level = drawn.level
    # A length is a number of seconds to every kind but AddSession, which takes none too.
    seconds = drawn.seconds if drawn.seconds is not None else 0
    commands: tuple[Command, ...] = (
        MoveSession(session, day, drawn.start),
        SwapSessions(session, _picked(drawn.other, ids, (NO_SUCH_ID,))),
        ReplaceSession(session, template, level),
        ResizeSession(session, seconds),
        ChangeLevel(session, level if level is not None else 0),
        SkipSession(session),
        DeleteSession(session),
        LockSession(session),
        UnlockSession(session),
        AddSession(day, drawn.start, template, level, drawn.seconds),
    )
    return commands[drawn.kind]


@dataclass(frozen=True)
class _Remade:
    """Whether a session drawn is made anew from a template of the file, which one, at
    which level and of how many minutes, picks taken modulo what the file has."""

    remade: bool
    template: int
    level: int
    minutes: int


_REMADE: st.SearchStrategy[_Remade] = st.builds(
    _Remade, st.booleans(), st.integers(0, 999), st.integers(0, 999), st.integers(1, 300)
)


def _of_the_file(
    session: PlannedSession,
    remade: _Remade,
    templates: Sequence[KeyTemplate | FillTemplate],
    snapshot: Snapshot,
) -> PlannedSession:
    """The session drawn, or one made from a template of the file with the editing's
    snapshot on its day, at its start and in its place in a brick, so that a resize or
    a change of level finds its template: the sessions of a drawn week name templates
    no file has. The session drawn stays when the snapshot cannot make the template."""
    if not remade.remade or not templates:
        return session
    template = templates[remade.template % len(templates)]
    if not can_resolve(template, snapshot):
        return session
    if isinstance(template, KeyTemplate):
        levels = template.levels
        level = None if levels is None else remade.level % len(levels)
        made = key_session(template, level, day=session.day, start=session.start, snapshot=snapshot)
    else:
        made = fill_session(
            template,
            remade.minutes * 60,
            day=session.day,
            start=session.start,
            snapshot=snapshot,
            long=session.reason == "long",
        )
    return replace(made, brick=session.brick)


@dataclass(frozen=True)
class EditCase:
    """The stored sessions of a week, a list of commands and what they are applied in."""

    sessions: tuple[Held, ...]
    commands: tuple[Command, ...]
    editing: Editing


@st.composite
def edit_cases(draw: st.DrawFn, *, hr_ceiling: bool = False, benchmark: bool = False) -> EditCase:
    """A week of sessions as stored and a list of one to four commands to apply to it
    (the empty list's refusal is a test of its own). Drawn first, before the week:

    - the commands (`_Drawn`), each of any of the ten kinds;
    - today: most often from the Monday to the Thursday, else from three days before
      the week to three days after it, so that every day, none or some of the week
      has passed;
    - the sports planned: any of `SETS_OF_SPORTS`, so that a template of a sport not
      planned is drawn;
    - the snapshot: every threshold (the first choice), or any, each there or not,
      so that a template the snapshot cannot make is drawn;
    - the methodology: the shipped Polarized file, whose templates are of the three
      sports, or the made-up file of the bike alone the week is drawn with;
    - each session's origin and lock, any of them, and its status, planned most
      often, so that skipped and deleted sessions are named too;
    - for each session, whether it is made anew from a template of the file
      (`_of_the_file`), about half of them.

    Then the week: `checked_weeks` with bricks and every sport, so that legs, key
    sessions and every environment are there, and template ids that no file has.

    `hr_ceiling` draws, after the week, a number of beats below LTHR and the run's
    LTHR, and edits with the same file with that heart rate ceiling on each key
    template of the bike and the run that may have one (`hr_ceilinged`) and the
    run's LTHR in the snapshot, the sessions made anew from the file included: off
    by default, so a draw without it is drawn as before the Norwegian step.

    `benchmark` draws, last of all, whether a session of the week is the benchmark ride,
    on its day and start (step B2), whether the week offers one (`Editing.benchmark`) and
    its series' FTP; off by default, so a draw without it is drawn as before.
    """
    drawn = draw(st.lists(_DRAWN, min_size=1, max_size=4))
    today = draw(st.integers(0, 3) | st.integers(-3, 9))
    sports = draw(st.sampled_from(SETS_OF_SPORTS))
    snapshot = draw(snapshots(every=True) | snapshots())
    polarized = draw(st.booleans())
    flags = draw(
        st.lists(
            st.tuples(st.sampled_from(ORIGINS), st.booleans(), st.sampled_from(STATUSES)),
            min_size=_SESSIONS_MAX,
            max_size=_SESSIONS_MAX,
        )
    )
    remakes = draw(st.lists(_REMADE, min_size=_SESSIONS_MAX, max_size=_SESSIONS_MAX))
    checked = draw(checked_weeks(bricks=True))
    week = checked.week
    assert len(week.sessions) <= _SESSIONS_MAX, "a flag and a remake for every session"
    methodology: LoadedMethodology = shown_polarized() if polarized else checked.context.methodology
    if hr_ceiling:
        methodology = hr_ceilinged(methodology, draw(BELOW_LTHR))
        snapshot = replace(snapshot, run_lthr=draw(LTHRS))
    phase = methodology.phase(week.phase)
    file_templates: tuple[KeyTemplate | FillTemplate, ...] = (
        *phase.key_sessions.templates,
        *phase.fill_sessions.templates,
    )
    held = tuple(
        Held(
            id=UUID(int=number),
            session=_of_the_file(session, remade, file_templates, snapshot),
            title="A made-up title",
            origin=origin,
            locked=locked,
            status=status,
        )
        for number, session, (origin, locked, status), remade in zip(
            range(1, _SESSIONS_MAX + 1), week.sessions, flags, remakes, strict=False
        )
    )
    editing = Editing(
        week=week.week,
        today=week.week.first_day + timedelta(days=today),
        methodology=methodology,
        phase=week.phase,
        snapshot=snapshot,
        sports=sports,
    )
    ids = [one.id for one in held if one.id is not None]
    templates = [one.id for one in file_templates]
    others = (*(template_of(session) for session in week.sessions), NO_SUCH_TEMPLATE)
    commands = tuple(_command(one, ids, templates, others, week.week) for one in drawn)
    if benchmark:
        held, editing = _with_a_benchmark(draw, held, editing)
    return EditCase(held, commands, editing)


# How a value is drawn: `st.DataObject.draw` in a test, the `draw` of a composite strategy.
Draw = Callable[[st.SearchStrategy[Any]], Any]

# A series' FTP, in whole watts.
SERIES_FTPS = st.integers(80, 450)


def _with_a_benchmark(
    draw: Draw, held: tuple[Held, ...], editing: Editing
) -> tuple[tuple[Held, ...], Editing]:
    """The same week with one of its sessions the benchmark ride, or none, and offering one or
    not, both on drawn FTPs of a series."""
    if held and draw(st.booleans()):
        at = draw(st.integers(0, len(held) - 1))
        given = held[at].session
        stored = a_benchmark(given.day, given.start, draw(SERIES_FTPS), editing.snapshot)
        held = (*held[:at], replace(held[at], session=stored), *held[at + 1 :])
    offered = draw(st.none() | SERIES_FTPS)
    if offered is not None:
        editing = replace(editing, benchmark=(shipped_benchmarks().ride, offered))
    return held, editing


def a_benchmark(day: date, start: time, ftp: int, snapshot: Snapshot) -> PlannedSession:
    """The shipped benchmark ride on `snapshot` with a series' FTP in its place."""
    return benchmark_session(
        shipped_benchmarks().ride, replace(snapshot, ftp=float(ftp)), day=day, start=start
    )


# --- commands drawn from the options of a week (steps 12 and 13 of stage 3) ----------------

# A length a resize takes when nothing refuses it first, for a resize not listed.
_HOUR = 3_600


def session_command(
    draw: Draw,
    kind: SessionCommand,
    one: SessionOption,
    found: WeekOptions,
    held: Held,
    others: Sequence[UUID],
    every_template: Sequence[str],
) -> Command | None:
    """A command of the kind naming the session: with arguments from the options when the
    kind is listed, any otherwise. None when the options give nothing to send it with
    (a listed replace with no template, a listed resize with no length)."""
    listed = kind in one.takes
    session = held.session
    open_days = [day.day for day in found.days if day.open]
    match kind:
        case "move_session":
            day = draw(st.sampled_from(open_days)) if listed else session.day
            start = draw(st.sampled_from([session.start, time(5, 0), time(19, 30)]))
            return MoveSession(one.id, day, start)
        case "swap_sessions":
            if listed:
                return SwapSessions(one.id, draw(st.sampled_from(others)))
            other = draw(st.sampled_from([*others, one.id]))
            return SwapSessions(one.id, other)
        case "replace_session":
            if listed:
                if not found.templates:
                    return None
                template = draw(st.sampled_from(found.templates))
                level = (
                    draw(st.none() | st.integers(0, template.levels - 1))
                    if template.levels is not None
                    else None
                )
                return ReplaceSession(one.id, template.id, level)
            return ReplaceSession(one.id, draw(st.sampled_from(every_template)), None)
        case "resize_session":
            if listed:
                assert one.lengths is not None
                if not one.lengths:
                    return None
                return ResizeSession(one.id, draw(st.sampled_from(one.lengths)))
            return ResizeSession(one.id, _HOUR)
        case "change_level":
            if listed:
                assert one.levels is not None
                return ChangeLevel(one.id, draw(st.integers(0, one.levels - 1)))
            return ChangeLevel(one.id, 0)
        case "skip_session":
            return SkipSession(one.id)
        case "delete_session":
            return DeleteSession(one.id)
        case "lock_session":
            return LockSession(one.id)
        case "unlock_session":
            return UnlockSession(one.id)


def addable(found: WeekOptions) -> list[TemplateOption]:
    """The templates an add may name with arguments from the options: a key one, or an
    easy one with a length, or the benchmark ride, which takes neither."""
    return [one for one in found.templates if one.key or one.lengths or is_benchmark(one.id)]


def add_command(draw: Draw, found: WeekOptions, templates: Sequence[TemplateOption]) -> AddSession:
    """An add from the options: one of `templates` (`addable`, not empty), its level or
    one of its lengths, an open day and a start."""
    open_days = [day.day for day in found.days if day.open]
    template = draw(st.sampled_from(templates))
    if template.key:
        level = (
            None
            if template.levels is None
            else draw(st.none() | st.integers(0, template.levels - 1))
        )
        seconds = None
    elif is_benchmark(template.id):
        level = seconds = None
    else:
        assert template.lengths
        level = None
        seconds = draw(st.sampled_from(template.lengths))
    return AddSession(
        day=draw(st.sampled_from(open_days)),
        start=draw(st.sampled_from([time(5, 0), time(18, 0)])),
        template=template.id,
        level=level,
        seconds=seconds,
    )


def _offered(
    draw: Draw, sessions: Sequence[Held], editing: Editing, named: frozenset[UUID]
) -> Command | None:
    """One command the options of the week offer, a listed kind of a listed session whose id
    is among `named`, or an add when the options allow one: the first, from a drawn place in
    the list of what is offered, that the options give arguments for. None when nothing is
    offered."""
    found = options(sessions, editing, {})
    phase = editing.methodology.phase(editing.phase)
    every_template = [one.id for one in phase.key_sessions.templates] + [
        one.id for one in phase.fill_sessions.templates
    ]
    held_by_id = {one.id: one for one in sessions}
    changeable = [
        one.id for one in found.sessions if "move_session" in one.takes and one.id in named
    ]
    offered: list[tuple[SessionOption, SessionCommand] | None] = [
        (one, kind) for one in found.sessions if one.id in named for kind in one.takes
    ]
    templates = addable(found)
    if found.adds and templates:
        offered.append(None)
    if not offered:
        return None
    first = draw(st.integers(0, len(offered) - 1))
    for picked in (*offered[first:], *offered[:first]):
        if picked is None:
            return add_command(draw, found, templates)
        one, kind = picked
        others = [other for other in changeable if other != one.id]
        command = session_command(
            draw, kind, one, found, held_by_id[one.id], others, every_template
        )
        if command is not None:
            return command
    return None


@dataclass(frozen=True)
class TakenChange:
    """A change the commands take: `case`, the week and what it is applied in as
    `edit_cases` draws them, with the commands drawn from the week's options in place of
    its own; `after`, the week as the change leaves it and the store keeps it, every
    session given, then each session added with the id of its new row."""

    case: EditCase
    after: tuple[Held, ...]


# The ids of the rows of sessions a change adds: no session of a drawn week has one (theirs
# are from 1 to `_SESSIONS_MAX`, and the id of none is `NO_SUCH_ID`).
_ADDED_FROM = 20_000

# How many commands offered are tried before a week is set aside: only a change to what a
# locked session already is can be refused, and few sessions are so.
_TRIES = 3


def _with_ids(given: int, answer: tuple[Held, ...]) -> tuple[Held, ...]:
    added = tuple(
        replace(one, id=UUID(int=_ADDED_FROM + number)) for number, one in enumerate(answer[given:])
    )
    return (*answer[:given], *added)


@st.composite
def taken_changes(draw: st.DrawFn) -> TakenChange:
    """A change `apply` takes, with nothing discarded but a week that offers nothing.

    `edit_cases` is drawn first and its commands are set aside, so its own examples do
    not move. Then one command the week's options offer (a listed kind of a listed
    session with arguments from the options, or an add when the options allow one),
    which `tests/editing/test_options_properties.py` holds is applied. Then, when the
    week as that command left it offers one more for a session stored before the change
    (an added session has no id in a list sent), a second, kept when the two sent as one
    list are applied. A command listed for a session already changed by hand and locked
    may change nothing (`changes_nothing`); another offered is drawn then, up to
    `_TRIES` in all.
    """
    case = draw(edit_cases())
    sessions, editing = case.sessions, case.editing
    stored_ids = frozenset(one.id for one in sessions if one.id is not None)
    first: Command | None = None
    answer: tuple[Held, ...] | None = None
    for _ in range(_TRIES):
        command = _offered(draw, sessions, editing, stored_ids)
        if command is None:
            break
        found = apply(sessions, [command], editing)
        if not isinstance(found, Refusal):
            first, answer = command, found
            break
    # A week that offers nothing to change (every session passed, deleted or skipped and
    # no day open for an add), or only changes to what a locked session already is.
    assume(first is not None and answer is not None)
    assert first is not None
    assert answer is not None
    commands: tuple[Command, ...] = (first,)
    given = len(sessions)
    if draw(st.booleans()):
        second = _offered(draw, _with_ids(given, answer), editing, stored_ids)
        if second is not None:
            both = apply(sessions, [first, second], editing)
            if not isinstance(both, Refusal):
                commands, answer = (first, second), both
    return TakenChange(replace(case, commands=commands), _with_ids(given, answer))


@dataclass(frozen=True)
class RevertCase:
    """A change to revert and when: `taken`, a change the commands take
    (`taken_changes`); `later`, the day the revert is asked on, in days from the week's
    Monday; `named`, whether the revert names the change stored or an id no change
    has."""

    taken: TakenChange
    later: int
    named: bool


@st.composite
def revert_cases(draw: st.DrawFn) -> RevertCase:
    """A change drawn by `taken_changes`, then the day of the revert, most often the
    change's own day, else from three days before the week to three days after it, so
    that the change's sessions are ahead or passed; and whether the revert names the
    change, most often it does."""
    taken = draw(taken_changes())
    editing = taken.case.editing
    offset = (editing.today - editing.week.first_day).days
    later = draw(st.just(offset) | st.integers(-3, 9))
    named = draw(st.just(True) | st.booleans())
    return RevertCase(taken, later, named)


# --- the preview of a change (step 11 of stage 3) -------------------------------------------


@dataclass(frozen=True)
class PreviewCase:
    """The held sessions of a week and what they are checked against, with two picks
    for a test to resolve against them: a field (`field`) and a session (`session`)."""

    sessions: tuple[Held, ...]
    checked: Checked
    field: int
    session: int


@st.composite
def preview_cases(draw: st.DrawFn) -> PreviewCase:
    """A week of held sessions, each with an id and a drawn origin, lock and status, and
    what it is checked against. Drawn first, before the week, since what is drawn
    after the large draw of a week varies little in the one profile: each session's
    flags, the fatigue of the day before the week (from 0, in hundredths), and the
    two picks. Then the week: `checked_weeks` with bricks and every sport."""
    flags = draw(
        st.lists(
            st.tuples(st.sampled_from(ORIGINS), st.booleans(), st.sampled_from(STATUSES)),
            min_size=_SESSIONS_MAX,
            max_size=_SESSIONS_MAX,
        )
    )
    fatigue = draw(hundredths(0, 20_000))
    field = draw(st.integers(0, 999))
    session = draw(st.integers(0, 999))
    checked = draw(checked_weeks(bricks=True))
    week = checked.week
    assert len(week.sessions) <= _SESSIONS_MAX, "flags for every session"
    held = tuple(
        Held(
            id=UUID(int=number),
            session=one,
            title="A made-up title",
            origin=origin,
            locked=locked,
            status=status,
        )
        for number, one, (origin, locked, status) in zip(
            range(1, _SESSIONS_MAX + 1), week.sessions, flags, strict=False
        )
    )
    return PreviewCase(
        sessions=held,
        # Drawn with every sport (`checked_weeks`' default), so the plan plans all three.
        checked=Checked(
            context=checked.context,
            week=week.week,
            phase=week.phase,
            fatigue_before=fatigue,
            sports=("bike", "run", "swim"),
        ),
        field=field,
        session=session,
    )


# --- the week brief -------------------------------------------------------------------------

# A template id no methodology file has, which a brief may still ask for.
NO_SUCH_KEY = "no_such_key"


def _in_sport_order(sports: Sequence[Sport]) -> tuple[Sport, ...]:
    return tuple(one for one in get_args(Sport) if one in sports)


@st.composite
def briefs(draw: st.DrawFn, templates: Sequence[str] = ()) -> WeekBrief:
    """A week brief (`app.planner.brief.WeekBrief`), every value one its constructor accepts,
    each field None or drawn, None first since Hypothesis draws the first choice more often
    and a failing example shrinks towards it.

    - The load: 0 or from 1 to 1,000, in hundredths (see `LOADS`).
    - The split: one to three sports, each a percent on the grid of 5 from 0 to 100.
    - The bricks: up to three weekdays in weekday order, each of any kind.
    - The days: up to three weekdays, each with one to three sports in order.
    - The keys: none to four, each of `templates` or `NO_SUCH_KEY`, with no level or one
      from 0 to 3.
    - The long sessions: one or two sports, each a number of five minutes from 5 to 240
      minutes, or by a drawn boolean any whole number of seconds up to four hours.
    """
    sports = get_args(Sport)
    load = draw(st.none() | st.just(0.0) | hundredths(100, 100_000))
    split = draw(
        st.none()
        | st.dictionaries(
            st.sampled_from(sports),
            st.integers(0, 20).map(lambda fives: fives * 5),
            min_size=1,
            max_size=3,
        )
    )
    bricks = draw(
        st.none()
        | st.dictionaries(
            st.sampled_from(WEEKDAYS), st.sampled_from(tuple(BRICKS)), max_size=3
        ).map(lambda chosen: in_weekday_order(chosen.items()))
    )
    days = draw(
        st.none()
        | st.dictionaries(
            st.sampled_from(WEEKDAYS),
            st.lists(st.sampled_from(sports), min_size=1, max_size=3, unique=True).map(
                _in_sport_order
            ),
            max_size=3,
        )
    )
    keys = draw(
        st.none()
        | st.lists(
            st.builds(
                KeyChoice,
                st.sampled_from((*templates, NO_SUCH_KEY)),
                st.none() | st.integers(0, 3),
            ),
            max_size=4,
        ).map(tuple)
    )
    seconds = st.integers(1, 48).map(lambda fives: fives * 300) | st.integers(1, 14_400)
    long = draw(
        st.none() | st.dictionaries(st.sampled_from(sports), seconds, min_size=1, max_size=2)
    )
    return WeekBrief(load=load, split=split, bricks=bricks, days=days, keys=keys, long=long)


@st.composite
def brief_limits(draw: st.DrawFn) -> BriefLimits:
    """What a brief is checked against, made by `limits_of` from a week of
    `bricks_week_inputs` (its phase merged, sports, week, planned days, windows and
    preferences), with no most load (the first choice) or 0 or from 1 to 1,000."""
    inputs = draw(bricks_week_inputs())
    return limits_of(
        phase=inputs.methodology.phase(inputs.week.phase),
        sports=inputs.sports,
        week=inputs.week.week,
        planned_days=inputs.week.planned_days,
        windows=inputs.windows,
        preferences=inputs.preferences,
        load_most=draw(st.none() | st.just(0.0) | hundredths(100, 100_000)),
    )


@st.composite
def brief_week_inputs(draw: st.DrawFn) -> WeekInputs:
    """What a week with a brief is built from: `bricks_week_inputs`, then, drawn after it so
    that what it draws is drawn as it was, a brief that `check` of `app.planner.brief`
    passes against `limits_of` those inputs (with no most load, the brief's load being
    the outline's to read and left None here), drawn by `_passing_brief`.
    """
    base = draw(bricks_week_inputs())
    phase = base.methodology.phase(base.week.phase)
    bounds = limits_of(
        phase=phase,
        sports=base.sports,
        week=base.week.week,
        planned_days=base.week.planned_days,
        windows=base.windows,
        preferences=base.preferences,
        load_most=None,
    )
    return replace(base, brief=_passing_brief(draw, bounds))


def _split_on_the_steps(draw: st.DrawFn, sports: Sequence[Sport]) -> dict[Sport, int]:
    """A split of `sports` the rule of `app.athlete.split` passes, in whole percent: each
    sport a multiple of `STEP_PERCENT`, at least `LEAST_PERCENT`, in the order given, the
    last taking what is left of the whole."""
    least = LEAST_PERCENT // STEP_PERCENT
    left = 100 // STEP_PERCENT
    split: dict[Sport, int] = {}
    for at, sport in enumerate(sports):
        after = len(sports) - at - 1
        units = left if after == 0 else draw(st.integers(least, left - least * after))
        split[sport] = units * STEP_PERCENT
        left -= units
    return split


@st.composite
def athlete_splits(draw: st.DrawFn, sports: Sequence[Sport]) -> tuple[tuple[Sport, int], ...]:
    """The athlete's own split of `sports` (events, stage 3), as `PlanInputs.split` takes
    it: pairs of a sport and its whole percent, in the order of `sports`, drawn by
    `_split_on_the_steps`."""
    return tuple(_split_on_the_steps(draw, sports).items())


def _passing_brief(draw: st.DrawFn, bounds: BriefLimits) -> WeekBrief:
    """A brief that `check` of `app.planner.brief` passes against `bounds`, its load left
    None.

    Each field is None or set by a drawn boolean, None first, since Hypothesis draws
    the first choice more often and a failing example shrinks towards it:

    - the split: each sport of the week a multiple of `STEP_PERCENT`, at least
      `LEAST_PERCENT`, the last taking what is left of the whole;
    - the bricks: each of the preferences' brick days that is a planned day, by a drawn
      boolean, with a kind the preferences' rules allow there whose sports are all
      planned (`_kinds_allowed`); the empty tuple when none is kept;
    - the days: each planned day whose windows allow a planned sport, by a drawn
      boolean, with one or more of those sports;
    - the keys: a count from the least the phase asks (0 in a week of fewer than seven
      planned days) to the most its planned sports reach, each a key template of a
      planned sport still under its `per_sport_max`, with no level or one it has; None
      when the most is under the least;
    - the long sessions: each planned sport that has one and an easy template, by a
      drawn boolean, a multiple of `STEP` from the least to the most its easy templates
      last, the highest of the templates' leasts the first choice.
    """
    phase = bounds.phase
    sports = bounds.sports
    preferences = bounds.preferences
    split: dict[Sport, int] | None = None
    if draw(st.booleans()):
        split = _split_on_the_steps(draw, sports)
    bricks: tuple[tuple[Weekday, BrickKind], ...] | None = None
    if draw(st.booleans()):
        kept: list[tuple[Weekday, BrickKind]] = []
        for day, _ in preferences.bricks:
            kinds = [
                one for one in _kinds_allowed(day, preferences) if set(BRICKS[one]) <= set(sports)
            ]
            if day in bounds.days and kinds and draw(st.booleans()):
                kept.append((day, draw(st.sampled_from(kinds))))
        bricks = tuple(kept)
    days: dict[Weekday, tuple[Sport, ...]] | None = None
    if draw(st.booleans()):
        days = {}
        for day, allowed in bounds.days.items():
            if not allowed:
                continue
            if draw(st.booleans()):
                days[day] = draw(
                    st.lists(st.sampled_from(allowed), min_size=1, unique=True).map(_in_sport_order)
                )
    keys: tuple[KeyChoice, ...] | None = None
    if draw(st.booleans()):
        rules = phase.key_sessions
        templates = [one for one in rules.templates if one.sport in sports]
        reachable = sum(
            rules.per_sport_max.get(sport, 0)
            for sport in sports
            if any(one.sport == sport for one in templates)
        )
        most = min(rules.per_week.max, reachable)
        fewest = rules.per_week.min if bounds.planned_days == 7 else 0
        if fewest <= most:
            chosen: list[KeyChoice] = []
            taken: dict[Sport, int] = {}
            for _ in range(draw(st.integers(fewest, most))):
                open_ = [
                    one
                    for one in templates
                    if taken.get(one.sport, 0) < rules.per_sport_max.get(one.sport, 0)
                ]
                template = draw(st.sampled_from(open_))
                taken[template.sport] = taken.get(template.sport, 0) + 1
                level = (
                    None
                    if template.levels is None
                    else draw(st.none() | st.integers(0, len(template.levels) - 1))
                )
                chosen.append(KeyChoice(template.id, level))
            keys = tuple(chosen)
    long: dict[Sport, int] | None = None
    if draw(st.booleans()):
        long = {}
        for sport in sports:
            easy = [one for one in phase.fill_sessions.templates if one.sport == sport]
            if sport not in LONG_SPORTS or not easy:
                continue
            least = -(-min(one.duration.min for one in easy) // STEP)
            most = max(one.duration.max for one in easy) // STEP
            # The highest of the templates' leasts first: at least every template's
            # least, a long session of it fits a week far more often, and the property
            # of its length needs weeks built.
            likely = min(max(-(-one.duration.min // STEP) for one in easy), most)
            if least <= most and draw(st.booleans()):
                long[sport] = draw(st.just(likely) | st.integers(least, most)) * STEP
        if not long:
            long = None
    brief = WeekBrief(split=split, bricks=bricks, days=days, keys=keys, long=long)
    # Drawn to pass, so never refused: a refusal here is a fault of this strategy.
    assert check_brief(brief, bounds) is None, check_brief(brief, bounds)
    return brief


# --- a week built around kept sessions (step 14 of stage 3) ----------------------------------


@st.composite
def kept_week_inputs(draw: st.DrawFn, *, events: bool = False) -> WeekInputs:
    """What a week built around kept sessions is built from: `brief_week_inputs`, then,
    drawn after it, kept sessions (`WeekInputs.kept`).

    The week of those inputs is built first. When it is a week, each of its sessions is
    kept by a drawn boolean, kept the first choice, so that a week often keeps much of
    itself, as a week made again around what is locked does. When it is a refusal, or
    by a drawn boolean, one or two sessions of `sessions` on days of the week are added
    to the kept, of the week's sports and with a brick's place drawn, so that kept
    sessions that break rules, lie outside every window or are not of the methodology
    are drawn too. Then, by a drawn boolean, one kept session is moved to another day
    of the week and a quarter hour, which may break what it kept of a brick or the
    spacing. A week drawn so is never discarded: a refusal of the first build only
    means its kept sessions are drawn by `sessions`.

    `events` (step 15 of stage 3, part 2), off by default and drawn last of all, after
    the kept sessions, so that every other value is drawn as before: one to three
    events near the week as `week_inputs` draws them (`with_events_near`), the day of
    each B or C event among them closed. The kept sessions are drawn without them, so
    a kept session may stand on a lighter day, on an event's day or beside one, as one
    the athlete locked before the event was set does.
    """
    base = draw(brief_week_inputs())
    week = base.week.week
    answer = build_week(base)
    pool = answer.week.sessions if isinstance(answer, BuiltWeek) else ()
    kept: list[PlannedSession] = []
    for one in pool:
        if not draw(st.booleans()):
            kept.append(one)
    if not pool or draw(st.booleans()):
        kept.extend(
            draw(
                st.lists(
                    sessions(week.days, base.windows, sports=base.sports, bricks=True),
                    min_size=1,
                    max_size=2,
                )
            )
        )
    if len(kept) > 0 and draw(st.booleans()):
        at = draw(st.integers(0, len(kept) - 1))
        kept[at] = replace(
            kept[at],
            day=draw(st.sampled_from(week.days)),
            start=time(draw(st.integers(0, 23)), draw(st.sampled_from((0, 15, 30, 45)))),
        )
    drawn = replace(base, kept=tuple(kept))
    return drawn if not events else draw(with_events_near(drawn))


# --- a week asked for the benchmark ride (step B4) -------------------------------------------


@st.composite
def benchmark_week_inputs(draw: st.DrawFn) -> WeekInputs:
    """What a week asked for the benchmark ride is built from (step B4): a week of one of
    the strategies before it with the bike among its sports, `bricks_week_inputs` (the
    first choice) or `sports_week_inputs`, each with events near the week or without,
    `kept_week_inputs` with events or without, `focus_week_inputs` with events,
    `doubles_week_inputs` or `brief_week_inputs`, then, drawn after it so that what it
    draws is drawn as it was,

    - a recovery week, as the weeks that wish the ride are, and no test, which a week
      asked for the ride never has (the focus a test week was drawn with stays);
    - in one of two choices, for a week with no brief and no kept session, which name
      templates of their own file, a shipped file in place of the one drawn, the
      Polarized, the Pyramidal or the Norwegian one: the files the ride is planned
      with; the levels drawn name the other file, so its key templates stand at their
      first;
    - in two of three choices, for a week with a planned day, a target from 120 to 700
      in place of the one drawn: half the targets of `TARGETS` are under the ride's own
      load or far above anything a week can carry, and with those the week holds the
      ride seldom or with nothing to give way;
    - in two of three choices, one or two days of the week, each no B or C event's day,
      given one window for any sport, from 75 minutes, the ride's length, to 4 hours,
      in place of their windows: half the windows drawn are too short for the ride or
      not for the bike;
    - the shipped benchmark and the FTP of its series (`SERIES_FTPS`).

    The builder takes the benchmark as given, so a week of any phase, with events on its
    days, with bricks, a brief, kept sessions, a focus or double days wished is asked for
    it here, though a plan asks only where `app.planner.benchmarks.wished` says so.
    """
    drawn_from = draw(
        st.sampled_from(
            (
                bricks_week_inputs(),
                sports_week_inputs(),
                kept_week_inputs(),
                bricks_week_inputs(events=True),
                focus_week_inputs(events=True),
                doubles_week_inputs(),
                brief_week_inputs(),
                kept_week_inputs(events=True),
                sports_week_inputs(events=True),
            )
        )
    )
    base: WeekInputs = draw(drawn_from.filter(lambda one: "bike" in one.sports))
    week = replace(base.week, kind="recovery")
    methodology: LoadedMethodology = base.methodology
    if base.brief is None and not base.kept and draw(st.booleans()):
        methodology = draw(
            st.sampled_from((shown_polarized(), shown_pyramidal(), shown_norwegian()))
        )
    if week.planned_days > 0 and draw(st.sampled_from((True, True, False))):
        week = replace(week, target_load=draw(hundredths(12_000, 70_000)))
    windows = dict(base.windows)
    if draw(st.sampled_from((True, True, False))):
        open_days = [day for day in week.week.days if day not in closed_days(base.events)]
        for day in draw(st.lists(st.sampled_from(open_days), min_size=1, max_size=2, unique=True)):
            start = draw(st.integers(20, 72))
            windows[day] = (_window(start, start + draw(st.integers(5, 16)), None),)
    return replace(
        base,
        methodology=methodology,
        week=week,
        windows=windows,
        test=None,
        benchmark=(shipped_benchmarks().ride, draw(SERIES_FTPS)),
    )


# --- a plan's inputs (the week brief, stage 3) ------------------------------------------------

# The name of the made-up stored plan a drawn week before comes from.
A_MADE_UP_PLAN = "a made-up plan"


@st.composite
def plan_inputs(
    draw: st.DrawFn,
    events: str | None = None,
    goal: bool = False,
    beside_event: bool = False,
    benchmark: bool = False,
) -> PlanInputs:
    """What a plan is made from (`app.planner.plan.PlanInputs`), with no brief: a week of
    `bricks_week_inputs`, then, drawn after it,

    - the weekly template: each weekday the windows the week's day holds, so that the
      ceilings are worked out on the week's own windows;
    - an A event, none (the first choice) or a day from the week's Monday to 20 weeks
      on, any weekday, so that a week of no planned days and every phase are drawn;
    - the week before, none (the first choice) or one from a made-up stored plan with
      the week's sessions before, at no place in the cycle or a place from 0 to 5;
    - a reference load of `LOADS`.

    Today is the Sunday before the week, and the series ends nowhere.

    `events` (step 15 of stage 3, part 2), off by default and drawn last so that every
    other value is drawn as before: `"near"` draws one to three events near the week
    (`events_near`), the day of each B or C event among them closed in the week's
    windows (the weekly template, which the ceilings read, is left as drawn, as the
    store leaves it); `"far"` one to three events more than `EVENTS_NEAR_DAYS` days
    before the week's Monday or after the last Sunday of the plan's outline (the
    event's, else the last of `WEEKS_WITHOUT_EVENT` weeks), so that none of them,
    nor their lighter days, touches a week of the outline.

    `goal` (step 16 of stage 3, part 2), off by default and drawn after everything
    else so that every value drawn without it is drawn as before: a marker goal of one
    of the week's sports (`a_marker_goal`, its marker drawn again among those sports'
    until one fits), its shipped test (`shipped_threshold_tests`) and that file's hash,
    and no A event, since a plan reads one goal.

    Both (step 17 of stage 3, part 1): the plan without events, then the goal, then the
    events, so that `"far"` falls after the goal's test week, the last week of the
    outline with a goal. The events are of any priority: a plan never reads a marker
    goal beside an A event of its own (`PlanInputs`), but an A event among its events
    is only a hard day to it.

    `beside_event` (step 17 of stage 3, part 2), off by default and drawn last, after
    `goal`, which it does not take: a marker goal beside the plan's A event, the event
    drawn first when there was none (from the week's Monday to 20 weeks on, as above),
    then a marker of one of the week's sports, a test week from the plan's week to the
    event's week (`focus.read_beside_event`), its day any day of that week, its block
    6, 7 or 8 weeks, its shipped test and that file's hash. With `events` the plan is
    drawn without events, then the event and the goal, then the events, whose `"far"`
    falls after the event's week, the outline's last.

    `benchmark` (step B4), off by default and drawn last of all, after everything
    above, so that every value drawn without it is drawn as before: for a plan with the
    bike among its sports, the shipped benchmark and the FTP of its series
    (`SERIES_FTPS`), as a plan made while a series runs has them; a plan without the
    bike is left with none, since no series is read for it. Then, so that the plan's
    week often wishes the ride and can hold it, each in two of three choices:

    - for a plan with no event and no goal, the week before at the place before the
      cycle's last, in place of the one drawn, so that the plan's week takes the last
      place, a recovery week (`first_position`);
    - one or two days of the week, each no B or C event's day, given one window for
      any sport, from 75 minutes, the ride's length, to 4 hours, in place of their
      windows, in the week's windows and in the weekly template alike;
    - a reference load from 150 to 900 in place of the one drawn.
    """
    drawn = _plan_before_a_benchmark(draw, events, goal, beside_event)
    if not benchmark or "bike" not in drawn.sports:
        return drawn
    asked = replace(drawn, benchmark=(shipped_benchmarks().ride, draw(SERIES_FTPS)))
    often = st.sampled_from((True, True, False))
    if asked.event is None and asked.goal is None and draw(often):
        sessions = () if asked.before is None else asked.before.sessions
        asked = replace(
            asked,
            before=Before(
                plan=A_MADE_UP_PLAN,
                position=cycle_weeks(asked.methodology) - 2,
                sessions=sessions,
            ),
        )
    if draw(often):
        windows = dict(asked.windows)
        template = dict(asked.template)
        open_days = [day for day in asked.week.days if day not in closed_days(asked.events)]
        for day in draw(st.lists(st.sampled_from(open_days), min_size=1, max_size=2, unique=True)):
            start = draw(st.integers(20, 72))
            windows[day] = (_window(start, start + draw(st.integers(5, 16)), None),)
            template[WEEKDAYS[day.weekday()]] = windows[day]
        asked = replace(asked, windows=windows, template=template)
    if draw(often):
        asked = replace(asked, reference_load=draw(hundredths(15_000, 90_000)))
    return asked


def _plan_before_a_benchmark(
    draw: st.DrawFn, events: str | None, goal: bool, beside_event: bool
) -> PlanInputs:
    # `plan_inputs` as it was before step B4, drawn exactly as it was.
    if goal and beside_event:
        raise ValueError("goal and beside_event are two ways of drawing a goal: ask one")
    if beside_event:
        if events is None:
            return _plan_beside_event(draw, _plan_inputs(draw, None))
        with_both = _plan_beside_event(draw, _plan_inputs(draw, None))
        assert with_both.event is not None
        return _with_plan_events(draw, with_both, events, week_of(with_both.event.day).last_day)
    if goal and events is not None:
        with_goal = _with_goal(draw, _plan_inputs(draw, None))
        assert with_goal.goal is not None
        return _with_plan_events(draw, with_goal, events, the_test_week(with_goal.goal).last_day)
    drawn = _plan_inputs(draw, events)
    if not goal:
        return drawn
    return _with_goal(draw, drawn)


def _with_goal(draw: st.DrawFn, drawn: PlanInputs) -> PlanInputs:
    found = draw(a_marker_goal(drawn.week).filter(lambda one: one.sport in drawn.sports))
    tests = shipped_threshold_tests()
    return replace(
        drawn,
        event=None,
        goal=found,
        test=tests.by_marker[found.marker],
        tests_sha256=tests.sha256,
    )


def _plan_beside_event(draw: st.DrawFn, drawn: PlanInputs) -> PlanInputs:
    # The A event and the goal of `plan_inputs(beside_event=True)`.
    week = drawn.week
    event = drawn.event
    if event is None:
        event = Event(
            name="A made-up race",
            day=week.first_day + timedelta(days=draw(st.integers(0, 20 * 7 + 6))),
        )
    marker = draw(st.sampled_from([one for one in MARKERS if MARKERS[one] in drawn.sports]))
    weeks_to_event = (week_of(event.day).first_day - week.first_day).days // 7
    day = week.first_day + timedelta(
        weeks=draw(st.integers(0, weeks_to_event)), days=draw(st.integers(0, 6))
    )
    found = MarkerGoalRead(
        marker, MARKERS[marker], day, draw(st.integers(FOCUS_WEEKS_MIN, FOCUS_WEEKS_MAX))
    )
    tests = shipped_threshold_tests()
    return replace(
        drawn,
        event=event,
        goal=found,
        test=tests.by_marker[marker],
        tests_sha256=tests.sha256,
    )


def _plan_inputs(draw: st.DrawFn, events: str | None) -> PlanInputs:
    base = draw(bricks_week_inputs())
    week = base.week.week
    event_day = draw(
        st.none() | st.integers(0, 20 * 7 + 6).map(lambda days: week.first_day + timedelta(days))
    )
    before: Before | None = None
    if draw(st.booleans()):
        before = Before(
            plan=A_MADE_UP_PLAN,
            position=draw(st.none() | st.integers(0, 5)),
            sessions=tuple(base.before),
        )
    drawn = PlanInputs(
        today=week.first_day - timedelta(days=1),
        week=week,
        methodology=base.methodology,
        event=None if event_day is None else Event(name="A made-up race", day=event_day),
        template={WEEKDAYS[day.weekday()]: tuple(base.windows.get(day, ())) for day in week.days},
        windows=base.windows,
        limits=base.limits,
        preferences=base.preferences,
        snapshot=base.snapshot,
        levels=base.levels,
        reference_load=draw(LOADS),
        fitness=base.fitness_before,
        series_last_day=None,
        before=before,
        sports=base.sports,
    )
    if events is None:
        return drawn
    last = (
        week_of(event_day).last_day
        if event_day is not None
        else week.first_day + timedelta(weeks=WEEKS_WITHOUT_EVENT, days=-1)
    )
    return _with_plan_events(draw, drawn, events, last)


def _with_plan_events(draw: st.DrawFn, drawn: PlanInputs, events: str, last: date) -> PlanInputs:
    """The events of `plan_inputs`, drawn as they always were: `"near"` near the plan's
    week, `"far"` before it or after `last`, the last day of its outline."""
    week = drawn.week
    if events == "near":
        found = draw(events_near(week, least=1))
        return replace(drawn, windows=closed_on(drawn.windows, found), events=found)
    gap = EVENTS_NEAR_DAYS + 1
    days = [week.first_day - timedelta(days=gap + offset) for offset in range(28)] + [
        last + timedelta(days=gap + offset) for offset in range(28)
    ]
    far = tuple(draw(st.lists(an_event(days), min_size=1, max_size=_EVENTS_MAX)))
    return replace(drawn, events=far)


@st.composite
def plan_brief(draw: st.DrawFn, limits: BriefLimits) -> WeekBrief:
    """A brief of a plan's week that `check` passes against `limits`, the plan's own
    (`app.planner.plan.brief_reading`): `_passing_brief`, then a load, None (the first
    choice) or, when the week has a most, that most times a twentieth from 0 to 20, the
    most itself among them (one under 1 drawn as 0); with no most, one of `LOADS`."""
    brief = _passing_brief(draw, limits)
    most = limits.load_most
    load: float | None
    if most is None:
        load = draw(st.none() | LOADS)
    else:
        # A load between 0 and 1 is drawn as 0 (see `LOADS`).
        load = draw(
            st.none()
            | st.integers(0, 20).map(
                lambda twentieths: share if (share := most * twentieths / 20) >= 1 else 0.0
            )
        )
    made = replace(brief, load=load)
    assert check_brief(made, limits) is None, check_brief(made, limits)
    return made


# --- a week made again and thresholds applied (step 14 of stage 3) ----------------------------


@dataclass(frozen=True)
class RedoCase:
    """The stored sessions of a generated week and what a week made again and thresholds
    applied work in: an editing that holds the week as the builder takes it (`rebuild`)
    and thresholds in force (`thresholds`)."""

    sessions: tuple[Held, ...]
    editing: Editing


# The most sessions a week of `redo_cases` holds: a week the builder makes, with two
# sessions of `sessions` added.
_REDO_SESSIONS_MAX = 30


@st.composite
def redo_cases(draw: st.DrawFn) -> RedoCase:
    """A generated week as stored, drawn with the week builder's own strategies so that the
    week to build again and the sessions agree.

    First the week: `brief_week_inputs`, every sport, bricks and a brief, which is the
    editing's `rebuild` (nothing kept), its methodology, phase, sports and snapshot the
    editing's own. When the builder makes no week of it, the same inputs without the
    brief are taken, as `bricks_week_inputs` drew them, which it builds far more often.
    The sessions are the week the builder makes; when it makes none, or by a drawn
    boolean, one or two sessions of `sessions` on days of the week are added, of the
    week's sports and with a brick's place drawn, so that sessions no file has and legs
    that make no brick are stored too.

    Then today, most often from the Monday to the Thursday, else from three days before
    the week to three days after it; each session's origin and lock, any of them, and
    its status, planned most often; and the thresholds in force: the week's own (the
    first choice), every threshold, or any, each there or not. Drawn after the week as
    they are, they were measured as varied as drawn before it, and a week drawn before
    them is built as often as the builder's own strategies build it.
    """
    base = draw(brief_week_inputs())
    answer = build_week(base)
    if not isinstance(answer, BuiltWeek):
        base = replace(base, brief=None)
        answer = build_week(base)
    week = base.week.week
    stored = list(answer.week.sessions) if isinstance(answer, BuiltWeek) else []
    if not stored or draw(st.booleans()):
        stored.extend(
            draw(
                st.lists(
                    sessions(week.days, base.windows, sports=base.sports, bricks=True),
                    min_size=1,
                    max_size=2,
                )
            )
        )
    today = draw(st.integers(0, 3) | st.integers(-3, 9))
    flags = draw(
        st.lists(
            st.tuples(st.sampled_from(ORIGINS), st.booleans(), st.sampled_from(STATUSES)),
            min_size=_REDO_SESSIONS_MAX,
            max_size=_REDO_SESSIONS_MAX,
        )
    )
    in_force = draw(st.none() | snapshots(every=True) | snapshots())
    assert len(stored) <= _REDO_SESSIONS_MAX, "a flag for every session"
    held = tuple(
        Held(
            id=UUID(int=number),
            session=session,
            title="A made-up title",
            origin=origin,
            locked=locked,
            status=status,
        )
        for number, session, (origin, locked, status) in zip(
            range(1, len(stored) + 1), stored, flags, strict=False
        )
    )
    editing = Editing(
        week=week,
        today=week.first_day + timedelta(days=today),
        methodology=base.methodology,
        phase=base.week.phase,
        snapshot=base.snapshot,
        sports=base.sports,
        rebuild=base,
        thresholds=base.snapshot if in_force is None else in_force,
    )
    return RedoCase(held, editing)
