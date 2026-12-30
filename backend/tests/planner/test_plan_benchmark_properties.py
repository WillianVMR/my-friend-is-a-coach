"""Properties of the plan made with a running benchmark series (spec 10.8; step B4, part
1), over made-up inputs drawn by `plan_inputs(benchmark=True)`, alone, with events near
the week and with a marker goal.

A series changes one thing of a plan, the week built, and only in a week that wishes the
ride and holds it: these properties hold that such a plan never raises, that its
outline, its ceilings and its place in the cycle are the plan's without the series, and
that its week is the week without the series unless it holds the ride. About one plan
drawn in ten holds the ride, the others having no bike, a first week that is no
recovery week, no room for the ride or a refusal; the week that holds it is held to
every rule on three times as many examples by the week builder's own properties
(`test_week_benchmark_properties.py`). The cases are worked out by hand in
`test_plan_benchmark.py` and `test_benchmarks_week.py`.
"""

from dataclasses import replace

from hypothesis import given

from app.planner import benchmarks, focus
from app.planner.events import after_an_a_event, event_days
from app.planner.plan import (
    BriefRefusal,
    MadePlan,
    PlanInputs,
    benchmark_asked,
    benchmark_left_out,
    events_of,
    make_plan,
)
from app.planner.week import Refusal
from tests.strategies import plan_inputs


def without(inputs: PlanInputs) -> PlanInputs:
    return replace(inputs, benchmark=None)


def _is_the_plan_without_but_for_a_ride_held(inputs: PlanInputs) -> None:
    answer = make_plan(inputs)
    plain = make_plan(without(inputs))

    assert isinstance(answer, MadePlan | Refusal | BriefRefusal)
    if not isinstance(plain, MadePlan):
        # A plan refused without the series is refused the same with it.
        assert answer == plain
        return
    # A plan made without the series is never refused for it.
    assert isinstance(answer, MadePlan)
    assert benchmark_asked(plain.inputs, plain.outline) is None
    assert not benchmark_left_out(plain)
    # The outline, the ceilings, the cycle's place, the phases with no week and the
    # bricks asked read no benchmark.
    assert replace(answer, inputs=plain.inputs, built=plain.built) == plain

    asked = benchmark_asked(inputs, answer.outline)
    sessions = answer.built.week.sessions
    rides = benchmarks.rides(sessions)
    if asked is None:
        assert answer.built == plain.built
        assert rides == ()
        assert not benchmark_left_out(answer)
        return
    assert asked == inputs.benchmark
    first = answer.outline.weeks[0]
    assert first.kind == "recovery"
    assert first.phase != "taper"
    assert "bike" in inputs.sports
    if not rides:
        # Left out: the week of the plan without the series, field for field.
        assert answer.built == plain.built
        assert benchmark_left_out(answer)
        return
    assert not benchmark_left_out(answer)
    [ride] = rides
    assert ride == benchmarks.ride_of(asked, inputs.snapshot, day=ride.day, start=ride.start)
    before = () if inputs.before is None else inputs.before.sessions
    assert benchmarks.held(sessions, before)
    assert [one for one in sessions if one.day == ride.day] == [ride]
    assert not answer.built.above_target
    assert sum(one.key for one in sessions) >= sum(one.key for one in plain.built.week.sessions)


@given(plan_inputs(benchmark=True))
def test_a_plan_with_a_series_is_the_plan_without_it_but_for_a_ride_its_week_holds(
    inputs: PlanInputs,
) -> None:
    _is_the_plan_without_but_for_a_ride_held(inputs)


@given(plan_inputs(events="near", benchmark=True))
def test_a_plan_with_a_series_and_events_near_is_the_plan_without_it_but_for_a_ride(
    inputs: PlanInputs,
) -> None:
    _is_the_plan_without_but_for_a_ride_held(inputs)


@given(plan_inputs(goal=True, benchmark=True))
def test_a_plan_with_a_series_and_a_marker_goal_is_the_plan_without_it_but_for_a_ride(
    inputs: PlanInputs,
) -> None:
    _is_the_plan_without_but_for_a_ride_held(inputs)


@given(plan_inputs(events="near", benchmark=True))
def test_a_week_of_an_event_or_after_an_a_event_is_asked_for_no_ride(
    inputs: PlanInputs,
) -> None:
    answer = make_plan(inputs)
    if not isinstance(answer, MadePlan):
        return
    events = events_of(inputs)
    in_the_week = any(day in inputs.week.days for day in event_days(events))

    if in_the_week or after_an_a_event(events, inputs.week):
        assert benchmark_asked(inputs, answer.outline) is None
        assert benchmarks.rides(answer.built.week.sessions) == ()


@given(plan_inputs(goal=True, benchmark=True))
def test_a_marker_goals_test_week_is_asked_for_no_ride(inputs: PlanInputs) -> None:
    answer = make_plan(inputs)
    goal = inputs.goal
    assert goal is not None
    if not isinstance(answer, MadePlan) or not focus.holds_test(goal, inputs.week):
        return

    assert benchmark_asked(inputs, answer.outline) is None
    assert benchmarks.rides(answer.built.week.sessions) == ()


@given(plan_inputs())
def test_a_plan_drawn_as_before_reads_no_benchmark(inputs: PlanInputs) -> None:
    assert inputs.benchmark is None
    answer = make_plan(inputs)
    if isinstance(answer, MadePlan):
        assert benchmark_asked(inputs, answer.outline) is None
        assert not benchmark_left_out(answer)
        assert benchmarks.rides(answer.built.week.sessions) == ()
