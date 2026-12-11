"""Properties of the outline with a marker goal beside an A event (step 17 of stage 3, part
2), and of a week's phase and kind in an event's cycle (`cycle_week`), over made-up
methodologies and inputs.

The examples come from `tests.strategies` (`outline_inputs(beside_event=True)`, with
events near the weeks or none, and `outline_inputs` with an A event for `cycle_week`);
every number in them is made up. The cases worked out by hand are in
`tests.planner.test_outline_focus_event`.
"""

from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from app.planner import focus
from app.planner.events import after_an_a_event
from app.planner.outline import (
    CycleWeek,
    OutlineInputs,
    build_outline,
    cycle_week,
    first_week,
)
from app.validation.outline import validate_outline
from tests.strategies import outline_inputs

BESIDE = outline_inputs(beside_event=True) | outline_inputs(events="near", beside_event=True)
WITH_AN_EVENT = st.one_of(
    outline_inputs(),
    outline_inputs(events="near"),
    outline_inputs(beside_event=True),
    outline_inputs(events="near", beside_event=True),
).filter(lambda inputs: inputs.event_day is not None)


@given(BESIDE)
def test_beside_an_event_the_builders_outline_passes_its_own_checks(
    inputs: OutlineInputs,
) -> None:
    built = build_outline(inputs)

    assert validate_outline(built, inputs.methodology, inputs.fitness) == []


@given(BESIDE)
def test_beside_an_event_the_goal_changes_no_week(inputs: OutlineInputs) -> None:
    without = replace(inputs, goal=None)
    built = build_outline(inputs)

    assert built.weeks == build_outline(without).weeks
    assert built.event_day == inputs.event_day
    assert first_week(inputs) == first_week(without)


@given(BESIDE)
def test_beside_an_event_the_phases_are_the_events_split_by_the_focus(
    inputs: OutlineInputs,
) -> None:
    goal, event = inputs.goal, inputs.event_day
    assert goal is not None
    assert event is not None
    built = build_outline(inputs)
    without = build_outline(replace(inputs, goal=None))

    # Each week lies in a phase of its own phase name, whose focus is the rule's.
    for one in built.weeks:
        holding = next(
            phase
            for phase in built.phases
            if phase.first_day <= one.week.first_day <= phase.last_day
        )
        assert holding.name == one.phase
        assert holding.focus == focus.focus_beside_event(goal, one.week, one.phase, event)
    # Two phases in a row of one name differ by their focus, and the same names in the
    # same order, run together, are the outline's without the goal.
    for before, after in zip(built.phases, built.phases[1:], strict=False):
        if before.name == after.name:
            assert (before.focus is None) != (after.focus is None)
    names = [phase.name for phase in built.phases]
    merged = [name for at, name in enumerate(names) if at == 0 or names[at - 1] != name]
    assert merged == [phase.name for phase in without.phases]
    assert built.phases[-1].last_day == event
    assert all(phase.focus in (None, goal.sport) for phase in built.phases)


@given(WITH_AN_EVENT)
def test_every_week_has_the_phase_and_kind_of_its_place_in_the_events_cycle(
    inputs: OutlineInputs,
) -> None:
    event = inputs.event_day
    assert event is not None
    built = build_outline(inputs)

    for index, one in enumerate(built.weeks):
        if index == 0 and after_an_a_event(inputs.events, one.week):
            # The week after an A event's week: the outline's rule, not `cycle_week`'s.
            continue
        assert cycle_week(inputs.methodology, event, one.week) == CycleWeek(one.phase, one.kind)
