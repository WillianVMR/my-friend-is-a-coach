"""Properties of the plan with a marker goal beside an A event (step 17 of stage 3, part 2,
rulings 2 to 8), over made-up inputs drawn by `plan_inputs(beside_event=True)`, with no
events or with events near the week.

Beside an A event the plan's outline is the event's, its first week's focus is
`focus.focus_beside_event` and its test is asked only by `focus.asks_test`: these
properties hold that such a plan never raises, that a first week with neither is built
exactly as the same inputs without the goal, and that its copy keeps the goal with no
place. The cases are worked out by hand in `test_plan_focus_event.py`.
"""

import json
from dataclasses import replace

from hypothesis import given

from app.planner import focus
from app.planner.plan import MadePlan, PlanInputs, brief_reading, make_plan
from app.planner.stored import marker_planned, parameters
from app.planner.week import SENTENCES, Refusal
from app.validation.outline import validate_outline
from tests.strategies import plan_inputs


def without_goal(inputs: PlanInputs) -> PlanInputs:
    return replace(inputs, goal=None, test=None, tests_sha256=None)


@given(plan_inputs(beside_event=True))
def test_a_plan_with_an_a_event_and_a_goal_never_raises_and_its_outline_passes(
    inputs: PlanInputs,
) -> None:
    answer = make_plan(inputs)

    assert isinstance(answer, MadePlan | Refusal)
    brief_reading(inputs)
    if not isinstance(answer, MadePlan):
        assert answer.sentence == SENTENCES[answer.case]
        return
    assert validate_outline(answer.outline, inputs.methodology, inputs.fitness) == []
    assert answer.first_position == 0


@given(plan_inputs(events="near", beside_event=True))
def test_a_plan_with_an_a_event_a_goal_and_events_never_raises(inputs: PlanInputs) -> None:
    answer = make_plan(inputs)

    assert isinstance(answer, MadePlan | Refusal)
    brief_reading(inputs)
    if isinstance(answer, MadePlan):
        assert validate_outline(answer.outline, inputs.methodology, inputs.fitness) == []


@given(plan_inputs(beside_event=True))
def test_a_first_week_with_no_focus_and_no_test_is_the_week_without_the_goal(
    inputs: PlanInputs,
) -> None:
    goal, event = inputs.goal, inputs.event
    assert goal is not None
    assert event is not None
    plain = without_goal(inputs)
    answer = make_plan(inputs)
    alone = make_plan(plain)
    # The outline's first week, which the goal does not change (ruling 3).
    phase = brief_reading(plain).outline.weeks[0].phase
    if focus.focus_beside_event(goal, inputs.week, phase, event.day) is not None:
        return
    assert not focus.asks_test(goal, inputs.week, phase, event.day)
    if isinstance(answer, Refusal) or isinstance(alone, Refusal):
        assert answer == alone
        return
    assert isinstance(answer, MadePlan)
    assert isinstance(alone, MadePlan)
    assert answer.built == alone.built
    assert answer.outline.weeks == alone.outline.weeks
    assert brief_reading(inputs).limits == brief_reading(plain).limits


@given(plan_inputs(beside_event=True))
def test_the_copy_of_a_plan_with_an_a_event_and_a_goal_gives_the_goal_back_with_no_place(
    inputs: PlanInputs,
) -> None:
    answer = make_plan(inputs)
    if not isinstance(answer, MadePlan):
        return
    planned = marker_planned(json.loads(json.dumps(parameters(answer))))

    assert planned is not None
    assert planned.goal == inputs.goal
    assert inputs.test is not None
    assert (planned.test, planned.tests_sha256, planned.place) == (
        inputs.test.id,
        inputs.tests_sha256,
        None,
    )
