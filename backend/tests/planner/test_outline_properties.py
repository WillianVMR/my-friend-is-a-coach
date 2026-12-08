"""Properties of the outline builder (spec 10.1), over made-up methodologies and inputs.

The examples come from `tests.strategies`; every number in them is made up.
The cases worked out by hand are in `tests.planner.test_outline`: these hold
for every input the constructors accept.
"""

import math
from dataclasses import replace
from datetime import timedelta
from itertools import pairwise

from hypothesis import given
from hypothesis import strategies as st

from app.methodology.primitives import MaxFitnessRampPerWeek
from app.methodology.schema import PHASE_NAMES
from app.planner.outline import (
    WEEKS_WITHOUT_EVENT,
    Outline,
    OutlineInputs,
    build_outline,
    first_week,
    fitness_after,
    spread,
)
from app.validation.outline import validate_outline
from tests.strategies import LOADS, hundredths, outline_inputs

# How far a target may be from the ceiling it sits on, and a gain from the
# ramp it sits on: the first is one comparison of floats, the second a week of
# fitness stepped day by day.
ON_THE_CEILING = 1e-9
ON_THE_RAMP = 1e-6


def weeks_of_each_phase(outline: Outline) -> dict[str, int]:
    return {name: sum(one.phase == name for one in outline.weeks) for name in PHASE_NAMES}


@given(outline_inputs())
def test_the_builders_outline_passes_its_own_checks(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)

    assert validate_outline(built, inputs.methodology, inputs.fitness) == []


@given(outline_inputs())
def test_the_same_inputs_give_an_equal_outline(inputs: OutlineInputs) -> None:
    assert build_outline(inputs) == build_outline(inputs)


@given(outline_inputs())
def test_the_weeks_run_from_the_first_to_the_events_or_for_eight_weeks(
    inputs: OutlineInputs,
) -> None:
    built = build_outline(inputs)
    mondays = [one.week.first_day for one in built.weeks]

    assert mondays[0] == inputs.first_week.first_day
    assert all(later - earlier == timedelta(weeks=1) for earlier, later in pairwise(mondays))
    if inputs.event_day is None:
        assert len(built.weeks) == WEEKS_WITHOUT_EVENT
    else:
        last = built.weeks[-1].week
        assert last.first_day <= inputs.event_day <= last.last_day


@given(outline_inputs())
def test_the_phases_are_counted_back_from_the_event(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)
    methodology = inputs.methodology
    count = len(built.weeks)
    weeks = weeks_of_each_phase(built)
    names = [one.phase for one in built.weeks]

    # In the order base, build, peak, taper, each phase's weeks together.
    assert names == sorted(names, key=PHASE_NAMES.index)
    assert [one.name for one in built.phases] == [name for name in PHASE_NAMES if weeks[name]]
    if inputs.event_day is None:
        assert names == ["base"] * count
        return
    lengths = {name: methodology.weeks(name) or 0 for name in ("build", "peak", "taper")}
    assert weeks["taper"] == min(lengths["taper"], count)
    assert weeks["peak"] <= lengths["peak"]
    assert weeks["build"] <= lengths["build"]
    # A phase is cut short or left out only when every phase before it, in the
    # order base, build, peak, taper, is left out.
    for index, name in enumerate(("build", "peak", "taper"), start=1):
        if weeks[name] < lengths[name]:
            assert all(weeks[before] == 0 for before in PHASE_NAMES[:index])


@given(outline_inputs())
def test_the_week_before_the_taper_is_a_build_week(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)
    first_taper = next(
        (index for index, one in enumerate(built.weeks) if one.phase == "taper"), None
    )

    if first_taper is not None and first_taper > 0:
        assert built.weeks[first_taper - 1].kind == "build"


@given(outline_inputs())
def test_every_target_is_from_zero_and_under_its_phases_ceiling(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)

    for one in built.weeks:
        assert one.target_load >= 0
        ceiling = inputs.ceilings.get(one.phase)
        if ceiling is not None:
            assert one.target_load <= ceiling * one.planned_days / 7 + ON_THE_CEILING
        if one.planned_days == 0:
            assert one.target_load == 0


@given(outline_inputs())
def test_set_by_names_what_the_target_sits_on(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)
    fitness = inputs.fitness

    for one in built.weeks:
        after = fitness_after(fitness, spread(one.target_load, one.planned_days))
        if one.set_by == "ramp":
            ramp = inputs.methodology.phase(one.phase).constraint(MaxFitnessRampPerWeek)
            assert ramp is not None
            assert abs((after - fitness) - ramp.value) <= ON_THE_RAMP
        if one.set_by == "ceiling":
            ceiling = inputs.ceilings.get(one.phase)
            assert ceiling is not None
            assert abs(one.target_load - ceiling * one.planned_days / 7) <= ON_THE_CEILING
        fitness = after


# --- the first week and its brief (the week brief, decided by the athlete on 2026-12-08) ---


@given(outline_inputs())
def test_first_week_is_the_first_week_of_the_outline_built_with_no_load_asked(
    inputs: OutlineInputs,
) -> None:
    found = first_week(inputs)
    first = build_outline(inputs).weeks[0]

    assert (found.kind, found.planned_days, found.target, found.set_by) == (
        first.kind,
        first.planned_days,
        first.target_load,
        first.set_by,
    )


@given(outline_inputs())
def test_a_first_target_of_none_builds_the_outline_built_without_one(
    inputs: OutlineInputs,
) -> None:
    assert build_outline(replace(inputs, first_target=None)) == build_outline(inputs)


@given(outline_inputs(), st.data())
def test_an_outline_with_a_first_target_up_to_the_most_passes_its_own_checks(
    inputs: OutlineInputs, data: st.DataObject
) -> None:
    most = first_week(inputs).most
    # A load is 0 or at least 1, never between; with no most, any load drawn.
    if most is None:
        target = data.draw(LOADS)
    elif most < 1:
        target = 0.0
    else:
        target = data.draw(st.just(0.0) | st.just(most) | hundredths(100, math.floor(most * 100)))
    asked = replace(inputs, first_target=target)

    built = build_outline(asked)

    assert (built.weeks[0].target_load, built.weeks[0].set_by) == (target, "brief")
    assert validate_outline(built, asked.methodology, asked.fitness) == []
