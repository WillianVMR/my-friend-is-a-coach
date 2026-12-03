"""Hypothesis strategies for the property tests of the planner and the validator.

Every number drawn is made up. A methodology is the made-up file of
`tests.methodology.documents`, changed by drawn values that keep it valid, and
every number of a file is drawn from a grid, as a person writes one:
hundredths for shares and factors, whole numbers for counts.

Loads are drawn as 0 or from 1, never between: a week's load is a sum of
session loads, so a load a plan holds is 0 or at least 1, the scale at which
the float allowances of the checks (1e-9) mean nothing.
"""

import copy
import functools
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from pathlib import Path
from typing import Any, get_args

from hypothesis import strategies as st

from app.athlete.availability import SPORTS as WINDOW_SPORTS
from app.athlete.availability import Limits, Window
from app.athlete.week import Week, week_of
from app.methodology.loader import LoadedMethodology, load_file
from app.methodology.schema import PHASE_NAMES, Category, Environment, PhaseName, Sport
from app.planner.model import (
    Anchor,
    Item,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    PlannedWeek,
    Snapshot,
    StepKind,
)
from app.planner.outline import OutlineInputs
from app.planner.targets import resolve
from app.validation.week import WeekContext
from tests.methodology.documents import document, write

# --- grids ------------------------------------------------------------------------------


def hundredths(low: int, high: int) -> st.SearchStrategy[float]:
    """A number from low / 100 to high / 100, in hundredths."""
    return st.integers(low, high).map(lambda whole: whole / 100)


# A load drawn as 0 or from 1 to 2,000, in hundredths: a load is a sum of
# session loads, so nothing between 0 and 1 is drawn (see above).
LOADS: st.SearchStrategy[float] = st.one_of(st.just(0.0), hundredths(100, 200_000))


# --- a made-up methodology --------------------------------------------------------------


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
    constraints = [
        one
        for one in data["constraints"]
        if one["rule"] not in ("max_fitness_ramp_per_week", "recovery_week_every")
    ]
    if made.ramp is not None:
        constraints.append({"rule": "max_fitness_ramp_per_week", "value": made.ramp})
    if made.recovery_week_every is not None:
        constraints.append({"rule": "recovery_week_every", "value": made.recovery_week_every})
    data["constraints"] = constraints
    phases: dict[str, Any] = data["phases"]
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
        ramp=draw(st.none() | ramps),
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
    )


def methodologies() -> st.SearchStrategy[LoadedMethodology]:
    return made_up().map(load_made_up)


# --- outline inputs ---------------------------------------------------------------------

# A Monday from which first weeks are drawn, a few years either way.
A_MONDAY = date(2027, 1, 4)


def mondays() -> st.SearchStrategy[date]:
    return st.integers(-260, 260).map(lambda weeks: A_MONDAY + timedelta(weeks=weeks))


@st.composite
def outline_inputs(draw: st.DrawFn) -> OutlineInputs:
    """Inputs an outline is built from, every one in its range."""
    made = draw(made_up())
    methodology = load_made_up(made)
    first = draw(mondays())
    # An event from the first Monday to 40 weeks on, on any weekday.
    event = draw(st.none() | st.integers(0, 40 * 7 + 6).map(lambda days: first + timedelta(days)))
    length = made.build_weeks + made.recovery_weeks
    return OutlineInputs(
        methodology=methodology,
        first_week=week_of(first),
        event_day=event,
        reference_load=draw(LOADS),
        fitness=draw(hundredths(0, 15_000)),
        # Each phase with a ceiling or without, on its own.
        ceilings={name: draw(LOADS) for name in PHASE_NAMES if draw(st.booleans())},
        first_position=0 if event is not None else draw(st.integers(0, length - 1)),
    )


# --- a planned week ---------------------------------------------------------------------

STEP_KINDS: tuple[StepKind, ...] = get_args(StepKind)
SPORTS: tuple[Sport, ...] = get_args(Sport)
ENVIRONMENTS: tuple[Environment, ...] = get_args(Environment)
CATEGORIES: tuple[Category, ...] = get_args(Category)


def _range(low: int, high: int) -> st.SearchStrategy[tuple[float, float]]:
    # A target as fractions, low end first, in hundredths.
    return st.tuples(st.integers(low, high), st.integers(low, high)).map(
        lambda ends: (min(ends) / 100, max(ends) / 100)
    )


def snapshots(*, both: bool = False) -> st.SearchStrategy[Snapshot]:
    """Thresholds as a confirmed one may be: whole numbers within the bounds of
    `app.athlete.thresholds`, each there or not unless `both`."""
    ftp = st.integers(50, 600).map(float)
    lthr = st.integers(80, 220).map(float)
    if both:
        return st.builds(Snapshot, ftp=ftp, lthr=lthr)
    return st.builds(Snapshot, ftp=st.none() | ftp, lthr=st.none() | lthr)


@st.composite
def steps(draw: st.DrawFn, snapshot: Snapshot, *, exact: bool = False) -> PlannedStep:
    """A step whose `resolved` is what `resolve` gives, or, unless `exact`, one off.

    With `exact`, every target is inside the sane bounds of S-TARGET too.

    Where the snapshot lacks the anchor's threshold, the step is resolved
    against a made-up one, as if it had been resolved against another day's.
    """
    anchor: Anchor = draw(st.sampled_from(("ftp", "lthr")))
    # Hundredths of FTP, from 30% to 160%: from 50 x 0.30 = 15 W to
    # 600 x 1.60 = 960 W, inside the sane bounds of 1 to 2,000 W. Hundredths of
    # LTHR from 50%, 80 x 0.50 = 40 bpm, above the 30 bpm bound; to 120%, whose
    # 220 x 1.20 = 264 bpm passes the 250 bpm bound, or, with `exact`, to 113%,
    # whose 220 x 1.13 = 248.6 resolves to 249 bpm, inside it.
    fraction = draw(_range(30, 160) if anchor == "ftp" else _range(50, 113 if exact else 120))
    against = snapshot
    if (anchor == "ftp" and snapshot.ftp is None) or (anchor == "lthr" and snapshot.lthr is None):
        against = draw(snapshots(both=True))
    derived = resolve(anchor, fraction, against)
    assert derived is not None
    low, high = derived
    if not exact:
        off = draw(st.sampled_from(("none", "low", "high")))
        by = draw(st.sampled_from((-1, 1)))
        if off == "low" and low + by <= high:
            low += by
        elif off == "high" and high + by >= low:
            high += by
    return PlannedStep(
        kind=draw(st.sampled_from(STEP_KINDS)),
        seconds=draw(st.integers(1, 1_800)),
        anchor=anchor,
        fraction=fraction,
        power_equivalent=draw(_range(30, 160)) if anchor == "lthr" else None,
        resolved=(low, high),
    )


@st.composite
def items(draw: st.DrawFn, snapshot: Snapshot, *, exact: bool = False) -> Item:
    if draw(st.booleans()):
        return draw(steps(snapshot, exact=exact))
    inner = draw(st.lists(steps(snapshot, exact=exact), min_size=1, max_size=3))
    return PlannedRepeat(count=draw(st.integers(1, 5)), steps=tuple(inner))


@st.composite
def sessions(
    draw: st.DrawFn,
    days: Sequence[date],
    windows: Mapping[date, Sequence[Window]] | None = None,
    *,
    exact: bool = False,
    both: bool = False,
    key: bool | None = None,
) -> PlannedSession:
    """A session on one of `days`, starting on a quarter hour, or at the start of one of
    its day's `windows`, so that some sessions lie inside a window. `key` makes it a key
    session or not; None draws it."""
    snapshot = draw(snapshots(both=both))
    day = draw(st.sampled_from(days))
    in_reach: Sequence[Window] = windows.get(day, ()) if windows is not None else ()
    at_a_window: bool = bool(in_reach) and draw(st.booleans())
    if at_a_window:
        start = draw(st.sampled_from(in_reach)).start
    else:
        start = time(draw(st.integers(0, 23)), draw(st.sampled_from((0, 15, 30, 45))))
    return PlannedSession(
        day=day,
        start=start,
        sport=draw(st.sampled_from(SPORTS)),
        environment=draw(st.sampled_from(ENVIRONMENTS)),
        template_id=draw(st.sampled_from(("made_up_a", "made_up_b", "made_up_c"))),
        level=draw(st.none() | st.integers(0, 3)),
        # Drawn where it was, so the examples are those drawn before reasons existed.
        key=(keyed := draw(st.booleans()) if key is None else key),
        # Not drawn, for the same reason: the validator does not read it.
        reason="key" if keyed else "fill",
        category=draw(st.sampled_from(CATEGORIES)),
        steps=tuple(draw(st.lists(items(snapshot, exact=exact), min_size=1, max_size=4))),
        load=draw(LOADS),
        snapshot=snapshot,
    )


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
def checked_weeks(draw: st.DrawFn, *, exact: bool = False, both: bool = False) -> CheckedWeek:
    """A planned week of up to ten sessions and a context for it, which plans
    all seven days or fewer.

    `exact` draws every step resolved as `resolve` gives it; `both`, every
    snapshot with both thresholds.
    """
    methodology = draw(methodologies())
    week: Week = week_of(draw(mondays()))
    days = week.days
    before_days = [day - timedelta(days=7) for day in days]
    windows = {day: draw(day_windows()) for day in days}
    drawn = draw(st.lists(sessions(days, windows, exact=exact, both=both), min_size=0, max_size=10))
    # One week in ten also has a key session on every day, which W-CROSS refuses
    # and which sessions drawn one by one almost never make.
    if draw(st.integers(0, 9)) == 0:
        drawn += [draw(sessions([day], windows, exact=exact, both=both, key=True)) for day in days]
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
        before=tuple(draw(st.lists(sessions(before_days), min_size=0, max_size=4))),
        # Most often all seven; fewer in the week of an event (spec 10.2). Drawn
        # last, so that every value drawn before it is drawn as it was.
        planned_days=draw(st.just(7) | st.integers(0, 6)),
    )
    return CheckedWeek(planned, context)


def later_sessions(week: Week) -> st.SearchStrategy[PlannedSession]:
    """A session dated on or after the week's Monday, which a context's `before` ignores."""
    return sessions([*week.days, week.last_day + timedelta(days=1)])
