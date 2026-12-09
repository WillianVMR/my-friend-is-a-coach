"""Made-up inputs and outlines for the tests of the outline and of its checks.

Every number is invented. Every outline starts on Monday 4 January 2027,
week 0; week n starts n weeks later. The made-up file of
`tests.methodology.documents` has a step cycle of 2 build weeks and 1 recovery
week, each build week 5% above the one before and a recovery week at 70% of
the last build week; a ramp of at most 4 a week; and a recovery week at least
every 3 weeks.

How a week moves fitness (spec 8.6), worked out once here for every test:
with a = 1 - e^(-1/42), one day's step is f <- f + (x - f) a, so after the
seven days of a week whose load L is spread evenly over its first d days
(spec 10.2),

    f7 = (1 - a)^7 f + sum over k < d of a (1 - a)^(6 - k) L / d
       = e^(-1/6) f + (e^(-(7 - d)/42) - e^(-1/6)) L / d,

since 1 - a = e^(-1/42) and the sum is geometric. The gain f7 - f is linear in
the load: slope(d) L + drift f, with

    slope(d) = (e^(-(7 - d)/42) - e^(-1/6)) / d,   drift = e^(-1/6) - 1.

For a full week, slope(7) = (1 - e^(-1/6)) / 7 = c / 7, with
c = 1 - e^(-1/6) = 0.15351827510938593..., and the gain is c (L / 7 - f).
"""

import math
from collections.abc import Callable, Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.athlete.week import Week, week_of
from app.methodology.loader import LoadedMethodology, load_file
from app.methodology.schema import PhaseName
from app.planner.outline import (
    Outline,
    OutlineInputs,
    OutlineWeek,
    PlanPhase,
    SetBy,
    WeekKind,
)
from tests.methodology.documents import document, write
from tests.methodology.test_schema import a_taper

FIRST = date(2027, 1, 4)

# c = 1 - e^(-1/6): the share of the gap between fitness and a week's daily
# load that a full week closes.
C = 1 - math.exp(-1 / 6)
DRIFT = math.exp(-1 / 6) - 1


def monday(n: int) -> date:
    return FIRST + timedelta(weeks=n)


def sunday(n: int) -> date:
    return monday(n) + timedelta(days=6)


def week(n: int) -> Week:
    return week_of(monday(n))


def slope(days: int) -> float:
    """What a load of 1 spread over the week's first `days` days adds to fitness by Sunday."""
    return (math.exp(-(7 - days) / 42) - math.exp(-1 / 6)) / days


def gain(fitness: float, load: float, days: int = 7) -> float:
    """The week's gain of fitness: slope(days) load + drift fitness."""
    return slope(days) * load + DRIFT * fitness


def most_under(ramp: float, fitness: float, days: int = 7) -> float:
    """The load whose gain is exactly `ramp`: (ramp - drift fitness) / slope(days)."""
    return (ramp - DRIFT * fitness) / slope(days)


def loaded(
    tmp_path: Path, change: Callable[[dict[str, Any]], None] | None = None
) -> LoadedMethodology:
    """The made-up file, changed, loaded."""
    data = document()
    if change is not None:
        change(data)
    return load_file(write(tmp_path, data))


def set_rule(data: dict[str, Any], rule: str, value: Any = None) -> None:
    """The file's constraint `rule` with `value`; None for value removes it."""
    kept = [one for one in data["constraints"] if one["rule"] != rule]
    if value is not None:
        kept.append({"rule": rule, "value": value})
    data["constraints"] = kept


def no_ramp(data: dict[str, Any]) -> None:
    set_rule(data, "max_fitness_ramp_per_week")


def phased(
    data: dict[str, Any],
    *,
    build: int | None = 3,
    peak: int | None = 2,
    taper: tuple[float, ...] | None = (0.75, 0.5),
) -> None:
    """The file with a build and a peak of so many weeks and a taper of these factors;
    None leaves a phase out. The base keeps its override."""
    if build is not None:
        data["phases"]["build"] = {"weeks": build}
    if peak is not None:
        data["phases"]["peak"] = {"weeks": peak}
    if taper is not None:
        data["phases"]["taper"] = {"progression": {"weekly_load": a_taper(list(taper))}}


def four_phases(data: dict[str, Any]) -> None:
    """Build 3 weeks, peak 2, taper 2 at 75% then 50%, and no ramp."""
    phased(data)
    no_ramp(data)


def inputs(
    methodology: LoadedMethodology,
    *,
    event_day: date | None = None,
    reference_load: float = 100.0,
    fitness: float = 40.0,
    ceilings: Mapping[PhaseName, float] | None = None,
    first_position: int = 0,
) -> OutlineInputs:
    return OutlineInputs(
        methodology=methodology,
        first_week=week(0),
        event_day=event_day,
        reference_load=reference_load,
        fitness=fitness,
        ceilings=ceilings if ceilings is not None else {},
        first_position=first_position,
    )


def outline_week(
    n: int,
    phase: PhaseName = "base",
    kind: WeekKind = "build",
    target: float = 100.0,
    *,
    planned_days: int = 7,
    set_by: SetBy = "progression",
    weights: tuple[float, ...] | None = None,
) -> OutlineWeek:
    """Week n of a hand-made outline."""
    return OutlineWeek(
        week=week(n),
        phase=phase,
        kind=kind,
        planned_days=planned_days,
        target_load=target,
        set_by=set_by,
        weights=weights,
    )


def phase(name: PhaseName, first_day: date, last_day: date) -> PlanPhase:
    return PlanPhase(name=name, first_day=first_day, last_day=last_day)


def outline(
    phases: tuple[PlanPhase, ...],
    *weeks: OutlineWeek,
    event_day: date | None = None,
) -> Outline:
    return Outline(phases=phases, weeks=weeks, event_day=event_day)


def as_rows(built: Outline) -> list[tuple[Any, ...]]:
    """Each week as (phase, kind, planned days, set by)."""
    return [(one.phase, one.kind, one.planned_days, one.set_by) for one in built.weeks]


def targets(built: Outline) -> list[float]:
    return [one.target_load for one in built.weeks]
