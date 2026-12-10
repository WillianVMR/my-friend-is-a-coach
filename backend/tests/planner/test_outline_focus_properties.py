"""Properties of the outline with a marker goal (step 16 of stage 3, part 2), over made-up
methodologies and inputs.

The examples come from `tests.strategies` (`outline_inputs(goal=True)`, with
events near the weeks or none); every number in them is made up. The cases worked
out by hand are in `tests.planner.test_outline_focus`.
"""

from datetime import timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.planner import focus
from app.planner.events import after_an_a_event
from app.planner.outline import OutlineInputs, PlanPhase, build_outline, step_cycle
from app.validation.outline import validate_outline
from tests.strategies import outline_inputs

GOALS = outline_inputs(goal=True) | outline_inputs(events="near", goal=True)


@given(GOALS)
def test_with_a_goal_the_builders_outline_passes_its_own_checks(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)

    assert validate_outline(built, inputs.methodology, inputs.fitness) == []


@given(GOALS)
def test_with_a_goal_the_last_week_is_the_test_week_and_a_recovery_week(
    inputs: OutlineInputs,
) -> None:
    assert inputs.goal is not None
    built = build_outline(inputs)

    assert built.weeks[0].week == inputs.first_week
    assert built.weeks[-1].week == focus.test_week(inputs.goal)
    assert built.weeks[-1].kind == "recovery"
    assert built.event_day is None


@given(GOALS)
def test_with_a_goal_every_week_is_a_base_week(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)

    assert {one.phase for one in built.weeks} == {"base"}
    assert {one.planned_days for one in built.weeks} == {7}


@given(GOALS)
def test_with_a_goal_the_phases_are_a_plain_base_then_the_block(inputs: OutlineInputs) -> None:
    goal = inputs.goal
    assert goal is not None
    built = build_outline(inputs)
    first, last = inputs.first_week.first_day, built.weeks[-1].week.last_day
    block = focus.block_first_day(goal)

    if block > first:
        assert built.phases == (
            PlanPhase("base", first, block - timedelta(days=1)),
            PlanPhase("base", block, last, goal.sport),
        )
    else:
        assert built.phases == (PlanPhase("base", first, last, goal.sport),)
    assert built.phases[-1].focus == goal.sport


@given(GOALS)
def test_with_a_goal_each_weeks_kind_is_the_cycles_for_its_place_counted_back(
    inputs: OutlineInputs,
) -> None:
    built = build_outline(inputs)
    cycle = step_cycle(inputs.methodology.methodology)
    length = cycle.params.build_weeks + cycle.params.recovery_weeks
    last = len(built.weeks) - 1
    # The week after an A event is a recovery week whatever its place (step 17 of stage
    # 3, the athlete's pick 3): with a goal there is no taper to keep it one.
    after = after_an_a_event(inputs.events, inputs.first_week)

    for index, one in enumerate(built.weeks):
        place = (length - 1 - (last - index)) % length
        counted = "recovery" if place >= cycle.params.build_weeks else "build"
        expected = "recovery" if index == 0 and after else counted
        assert one.kind == expected


@given(GOALS)
def test_with_a_goal_the_same_inputs_give_an_equal_outline(inputs: OutlineInputs) -> None:
    assert build_outline(inputs) == build_outline(inputs)


@given(st.one_of(outline_inputs(), outline_inputs(events="near"), outline_inputs(events="far")))
def test_without_a_goal_no_phase_has_a_focus(inputs: OutlineInputs) -> None:
    assert inputs.goal is None
    assert all(one.focus is None for one in build_outline(inputs).phases)
