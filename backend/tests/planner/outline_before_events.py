"""The outline's arithmetic as it stood before B and C events (`main` at 8afefaa), the oracle.

Step 15 of stage 3, part 2 weighs a week's days by the events near it. A week
with no closed or lighter day among its planned days must aim at exactly what
it aimed at before, float for float: the properties of
`test_outline_events_properties.py` hold the outline against this copy of the
code as it was. Only what the step changed is written out again here, the
spread, the ramp's most, the candidates, `first_week`, `build_outline`, W-RAMP
and B-TAPER; the parts the step did not touch (the layout, the progression,
the lowest of the candidates, the planned days, B-RECOVERY, P-PHASES) are the
module's own.
"""

from collections.abc import Iterator
from itertools import pairwise

from app.athlete.week import DAYS_IN_A_WEEK
from app.methodology.loader import LoadedMethodology
from app.methodology.primitives import MaxFitnessRampPerWeek
from app.methodology.schema import PhaseName
from app.planner.outline import (
    TIED,
    FirstWeek,
    Outline,
    OutlineInputs,
    OutlineWeek,
    SetBy,
    _layout,
    _lowest,
    _progression,
    fitness_after,
    planned_days,
)
from app.validation.outline import _phases, _recovery
from app.validation.violation import Violation, Where, in_order, violation
from app.validation.week import ON_THE_BOUND


def spread(target: float, days: int) -> tuple[float, ...]:
    share = target / days if days else 0.0
    return tuple(share if day < days else 0.0 for day in range(DAYS_IN_A_WEEK))


def most_under_ramp(fitness: float, ramp: float, days: int) -> float:
    drift = fitness_after(fitness, spread(0.0, days)) - fitness
    slope = fitness_after(0.0, spread(1.0, days))
    return (ramp - drift) / slope


def _candidates(
    inputs: OutlineInputs, name: PhaseName, full: float, days: int, fitness: float
) -> list[tuple[SetBy, float]]:
    share = days / DAYS_IN_A_WEEK
    candidates: list[tuple[SetBy, float]] = [("progression", full * share)]
    ramp = inputs.methodology.phase(name).constraint(MaxFitnessRampPerWeek)
    if ramp is not None:
        candidates.append(("ramp", most_under_ramp(fitness, ramp.value, days)))
    ceiling = inputs.ceilings.get(name)
    if ceiling is not None:
        candidates.append(("ceiling", ceiling * share))
    return candidates


def first_week(inputs: OutlineInputs) -> FirstWeek:
    layout = _layout(inputs)
    days = planned_days(layout.weeks[0], inputs.event_day)
    kind, full, _ = _progression(inputs, layout, 0, inputs.reference_load, None)
    if days == 0:
        return FirstWeek(kind, days, 0.0, "progression", 0.0)
    candidates = _candidates(inputs, layout.names[0], full, days, inputs.fitness)
    set_by, target = _lowest(candidates)
    most: float | None
    if kind == "build":
        bounds = [value for name, value in candidates if name != "progression"]
        most = min(bounds) if bounds else None
    else:
        most = target
    return FirstWeek(kind, days, target, set_by, most)


def build_outline(inputs: OutlineInputs) -> Outline:
    event = inputs.event_day
    if inputs.first_target is not None:
        most = first_week(inputs).most
        if most is not None and inputs.first_target > most + TIED:
            raise ValueError("the first week's target is above the most its brief may ask")
    layout = _layout(inputs)

    fitness = inputs.fitness
    last_build = inputs.reference_load
    taper_before: tuple[float, float] | None = None
    built: list[OutlineWeek] = []
    for index, (week, name) in enumerate(zip(layout.weeks, layout.names, strict=True)):
        days = planned_days(week, event)
        share = days / DAYS_IN_A_WEEK
        kind, full, factor = _progression(inputs, layout, index, last_build, taper_before)

        set_by: SetBy
        if index == 0 and inputs.first_target is not None:
            set_by, target = "brief", inputs.first_target if days != 0 else 0.0
        elif days == 0:
            set_by, target = "progression", 0.0
        else:
            set_by, target = _lowest(_candidates(inputs, name, full, days, fitness))
        if days != 0:
            if kind == "build":
                last_build = target / share
            elif kind == "taper":
                taper_before = (target / share, factor)

        built.append(OutlineWeek(week, name, kind, days, target, set_by))
        fitness = fitness_after(fitness, spread(target, days))

    return Outline(phases=layout.phases, weeks=tuple(built), event_day=event)


def _ramp(outline: Outline, methodology: LoadedMethodology, fitness: float) -> Iterator[Violation]:
    for week in outline.weeks:
        after = fitness_after(fitness, spread(week.target_load, week.planned_days))
        rule = methodology.phase(week.phase).constraint(MaxFitnessRampPerWeek)
        gain = after - fitness
        if rule is not None and gain > rule.value + ON_THE_BOUND:
            yield violation(
                "W-RAMP", "above_max", Where(week.week.first_day), measured=gain, bound=rule.value
            )
        fitness = after


def _taper(outline: Outline) -> Iterator[Violation]:
    for before, week in pairwise(outline.weeks):
        if week.kind != "taper":
            continue
        if before.target_load == 0 and week.target_load == 0:
            continue
        if week.target_load >= before.target_load - ON_THE_BOUND:
            yield violation(
                "B-TAPER",
                "not_below_week_before",
                Where(week.week.first_day),
                measured=week.target_load,
                bound=before.target_load,
            )


def validate_outline(
    outline: Outline, methodology: LoadedMethodology, fitness: float
) -> list[Violation]:
    found = [
        *_ramp(outline, methodology, fitness),
        *_recovery(outline, methodology),
        *_taper(outline),
        *_phases(outline),
    ]
    return in_order(found)
