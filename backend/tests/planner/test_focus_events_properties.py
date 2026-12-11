"""Properties of the week builder and the plan with events beside a focus, a test and a
marker goal (step 17 of stage 3, part 1), over made-up inputs.

A season may hold a marker goal and B and C events at once, and the plan reads the goal
whenever no A event is ahead (ruling 6), so the pure planner meets events beside a focus
and a test. Nothing new decides them (ruling 7): these properties hold that the builder
and the plan answer such inputs as they answer any. The weeks come from
`tests.strategies.focus_week_inputs`, with `events=True` (one to three events of any
priority near the week, the day of each B or C event closed) or with events far from the
week (`with_events_far`); the plans from `plan_inputs(events=..., goal=True)`, the
goal drawn before the events. Every number in them is made up. A test week whose events
leave its test out is worked out by hand in `tests/api/test_plan.py`.
"""

from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from app.planner import focus
from app.planner.plan import MadePlan, PlanInputs, brief_reading, make_plan
from app.planner.reads import cycle_weeks
from app.planner.stored import marker_planned, parameters
from app.planner.week import SENTENCES, BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.outline import validate_outline
from app.validation.week import validate_week
from tests.planner.test_week_events_properties import context_of
from tests.strategies import focus_week_inputs, plan_inputs, with_events_far

# --- a week ---------------------------------------------------------------------------------


@given(focus_week_inputs(events=True))
def test_a_week_with_a_focus_or_a_test_and_events_passes_every_check_or_is_refused(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek):
        # W-EVENT, W-HARDROW and W-KEYS read the events through the context.
        assert validate_week(answer.week, context_of(inputs)) == []
    else:
        assert answer.sentence == SENTENCES[answer.case]


@given(focus_week_inputs(events=True))
def test_a_test_week_with_events_holds_its_test_alone_or_is_the_week_without_it(
    inputs: WeekInputs,
) -> None:
    # As without events (`test_week_focus_properties.py`): the test's try is the answer
    # when it has a week, else the week is the week without a test. A B or a C event
    # stands for a key session, so a week whose events fill its most leaves the test out
    # by that same try (ruling 7: no new rule).
    test = inputs.test
    if test is None:
        return
    answer = build_week(inputs)
    tests = (
        [one for one in answer.week.sessions if one.template_id == test.id]
        if isinstance(answer, BuiltWeek)
        else []
    )
    if tests:
        assert isinstance(answer, BuiltWeek)
        assert len(tests) == 1
        assert [one for one in answer.week.sessions if one.key] == tests
        assert focus.test_held(answer.week.sessions, test)
    else:
        assert answer == build_week(replace(inputs, test=None))


@given(
    focus_week_inputs().flatmap(lambda inputs: st.tuples(st.just(inputs), with_events_far(inputs)))
)
def test_a_week_with_a_focus_or_a_test_and_far_events_is_the_week_with_none(
    pair: tuple[WeekInputs, WeekInputs],
) -> None:
    plain, far = pair

    assert build_week(far) == build_week(plain)


# --- a plan ---------------------------------------------------------------------------------


@given(plan_inputs(events="near", goal=True))
def test_a_plan_with_a_marker_goal_and_events_never_raises_and_its_outline_passes(
    inputs: PlanInputs,
) -> None:
    answer = make_plan(inputs)

    assert isinstance(answer, MadePlan | Refusal)
    brief_reading(inputs)
    if not isinstance(answer, MadePlan):
        assert answer.sentence == SENTENCES[answer.case]
        return
    goal = inputs.goal
    assert goal is not None
    assert validate_outline(answer.outline, inputs.methodology, inputs.fitness) == []
    assert answer.outline.weeks[-1].week == focus.test_week(goal)
    assert answer.outline.weeks[-1].kind == "recovery"
    planned = marker_planned(parameters(answer))
    assert planned is not None
    assert planned.goal == goal
    assert planned.place == focus.place_of(goal, inputs.week, cycle_weeks(inputs.methodology))


@given(plan_inputs(events="far", goal=True))
def test_a_plan_with_a_marker_goal_and_far_events_is_the_plan_with_none(
    inputs: PlanInputs,
) -> None:
    plain = replace(inputs, events=())

    made = make_plan(inputs)
    before = make_plan(plain)

    if isinstance(made, MadePlan):
        assert isinstance(before, MadePlan)
        assert replace(made, inputs=plain) == before
    else:
        assert made == before
    assert brief_reading(inputs) == brief_reading(plain)
