"""Properties of the week builder with a focus and a test (step 16 of stage 3, part 2), over
made-up inputs.

The examples come from `tests.strategies.focus_week_inputs`, which draws a week of
`sports_week_inputs` or `bricks_week_inputs`, then a focus among its sports or none, and
with a focus whether the week holds the shipped test of that sport (a recovery week);
every number in them is made up. The number of examples is the suite's profile's, as the
neighbouring properties of bricks and double days. The cases worked out by hand are in
`test_week_focus.py`.
"""

from dataclasses import replace
from datetime import timedelta

from hypothesis import given

from app.planner import focus
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week, key_cycle
from app.validation.week import validate_week
from tests.planner.test_week_bricks_properties import context_of
from tests.strategies import focus_week_inputs


@given(focus_week_inputs())
def test_the_builder_never_raises_and_a_built_week_passes_every_check(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek):
        assert validate_week(answer.week, context_of(inputs)) == []


@given(focus_week_inputs())
def test_a_week_with_a_focus_holds_a_key_session_of_its_sport(inputs: WeekInputs) -> None:
    # No brief's key sessions and no kept session in these inputs, and no double day
    # wished: whenever the week holds a key session that is not the test, one of them
    # is of the focus sport, if that sport has a key template in the phase and may
    # hold one. A week with no focus, or no week, says nothing here: they are
    # passed over rather than filtered out, which would draw too few.
    assert inputs.brief is None
    assert inputs.kept == ()
    assert inputs.doubles == ()
    if inputs.focus is None:
        return
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    phase = inputs.methodology.phase(inputs.week.phase)
    keys = [
        one
        for one in answer.week.sessions
        if one.key and (inputs.test is None or one.template_id != inputs.test.id)
    ]
    if (
        keys
        and key_cycle(phase, (inputs.focus,))
        and phase.key_sessions.per_sport_max.get(inputs.focus, 0) >= 1
    ):
        assert any(one.sport == inputs.focus for one in keys)


@given(focus_week_inputs())
def test_a_test_week_holds_its_test_alone_or_is_the_week_without_it(inputs: WeekInputs) -> None:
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
        assert tests[0].key
        # The week adds no key session but the test (no kept session is drawn here).
        assert [one for one in answer.week.sessions if one.key] == tests
        assert focus.test_held(answer.week.sessions, test)
    else:
        assert answer == build_week(replace(inputs, test=None))


@given(focus_week_inputs())
def test_a_week_with_neither_is_the_week_of_the_defaults(inputs: WeekInputs) -> None:
    if inputs.focus is not None or inputs.test is not None:
        return
    plain = WeekInputs(
        methodology=inputs.methodology,
        week=inputs.week,
        windows=inputs.windows,
        limits=inputs.limits,
        preferences=inputs.preferences,
        snapshot=inputs.snapshot,
        levels=inputs.levels,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        sports=inputs.sports,
        brief=inputs.brief,
        kept=inputs.kept,
        shares=inputs.shares,
        events=inputs.events,
        doubles=inputs.doubles,
    )
    assert build_week(inputs) == build_week(plain)


@given(focus_week_inputs())
def test_the_eve_of_a_held_test_holds_no_long_session_and_no_brick(inputs: WeekInputs) -> None:
    # The day before the test, when it is a planned day of the week, is a light day (the
    # athlete's decision of 2026-12-10): no session the builder made on it is called long
    # or is a leg of a brick (no kept session is drawn here, so every session is the
    # builder's). Whether its easy sessions last their least is held by hand in
    # `test_week_focus.py`: a week the light eve leaves with no week is made as before.
    test = inputs.test
    if test is None:
        return
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    tests = [one.day for one in answer.week.sessions if one.template_id == test.id]
    if not tests:
        return
    eve = tests[0] - timedelta(days=1)
    if eve not in inputs.week.week.days[: inputs.week.planned_days]:
        return
    on_eve = [one for one in answer.week.sessions if one.day == eve]
    assert all(one.reason != "long" for one in on_eve), on_eve
    assert all(one.brick is None for one in on_eve), on_eve
