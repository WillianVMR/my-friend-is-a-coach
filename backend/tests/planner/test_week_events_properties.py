"""Properties of the week builder and the plan with the events near a week (step 15 of
stage 3, part 2), over made-up inputs.

The weeks come from `tests.strategies.week_inputs`, `sports_week_inputs` and
`bricks_week_inputs` with `events=True`, which draws, last, up to three events of any
priority within eight days of the week and closes the day of each B or C event; the
plans from `plan_inputs` with events near the week or far from every week of the
outline. Every number in them is made up. The cases worked out by hand are in
`test_week_events.py` and `test_plan.py`.
"""

from dataclasses import replace
from datetime import timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.methodology.primitives import MaxHardDaysInRow
from app.planner.events import closed_days, event_days, keys_given_up, light_days
from app.planner.model import EventDay, PlannedSession
from app.planner.plan import (
    BriefRefusal,
    MadePlan,
    PlanInputs,
    brief_reading,
    events_of,
    make_plan,
)
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week, weeks_by_count
from app.planner.zones import time_in_zones
from app.validation.week import WeekContext, easy_least, validate_week
from tests.planner.templates import template_of
from tests.strategies import (
    bricks_week_inputs,
    plan_inputs,
    sports_week_inputs,
    week_inputs,
    with_events_far,
)

# Drawn weeks with events near them, of the bike alone, of any sports, and with bricks.
NEAR = st.one_of(
    week_inputs(events=True),
    sports_week_inputs(events=True),
    bricks_week_inputs(events=True),
)


def context_of(inputs: WeekInputs) -> WeekContext:
    """What the week is checked against, as the builder checks it, its events included."""
    days = inputs.week.week.days[: inputs.week.planned_days]
    return WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in days},
        limits=inputs.limits,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        planned_days=inputs.week.planned_days,
        events=inputs.events,
    )


@given(NEAR)
def test_a_week_with_events_passes_every_check_or_is_refused_and_never_raises(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek):
        # W-EVENT and W-HARDROW read the events through the context.
        assert validate_week(answer.week, context_of(inputs)) == []


@given(NEAR)
def test_no_session_on_a_closed_day_and_lighter_days_hold_only_easy_sessions_at_their_least(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    closed = closed_days(inputs.events)
    lighter = light_days(inputs.events)
    fills = {
        one.id: one for one in inputs.methodology.phase(inputs.week.phase).fill_sessions.templates
    }
    for session in answer.week.sessions:
        assert session.day not in closed
        if session.day in lighter:
            assert not session.key
            assert session.brick is None
            assert session.seconds == easy_least(fills[template_of(session)])
            # Never the week's long ride or long run (ruling 18).
            assert session.reason != "long"


@given(NEAR)
def test_key_sessions_and_events_are_never_above_the_most_but_with_no_key_session(
    inputs: WeekInputs,
) -> None:
    # A week whose B and C events alone are above the most has no key session to
    # give up (the checker's ruling 11); any other holds both under the most.
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    keys = sum(one.key for one in answer.week.sessions)
    given_up = keys_given_up(inputs.events, inputs.week.week.days)
    most = inputs.methodology.phase(inputs.week.phase).key_sessions.per_week.max
    assert keys == 0 or keys + given_up <= most


@given(NEAR)
def test_no_hard_session_beside_an_events_day_when_the_file_allows_one_hard_day(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)
    rule = inputs.methodology.phase(inputs.week.phase).constraint(MaxHardDaysInRow)
    if not isinstance(answer, BuiltWeek) or rule is None or rule.value != 1:
        return
    beside = {day + timedelta(days=step) for day in event_days(inputs.events) for step in (-1, 1)}
    for session in answer.week.sessions:
        if session.day in beside:
            assert not _hard(session)


def _hard(session: PlannedSession) -> bool:
    zones = time_in_zones(session.steps)
    return zones.moderate + zones.high > 0


# --- far events change nothing ---------------------------------------------------------


@given(
    st.one_of(week_inputs(), sports_week_inputs(), bricks_week_inputs()).flatmap(
        lambda inputs: st.tuples(st.just(inputs), with_events_far(inputs))
    )
)
def test_a_week_built_with_far_events_is_the_week_built_with_none(
    pair: tuple[WeekInputs, WeekInputs],
) -> None:
    plain, far = pair

    assert build_week(far) == build_week(plain)
    # The heaviest week whatever the target and the fitness, as the ceilings ask it.
    assert weeks_by_count(far, target=None, judge_ramp=False, first=None) == weeks_by_count(
        plain, target=None, judge_ramp=False, first=None
    )


@given(plan_inputs(events="far"))
def test_a_plan_with_far_events_is_the_plan_with_none(inputs: PlanInputs) -> None:
    plain = replace(inputs, events=())

    made = make_plan(inputs)
    before = make_plan(plain)

    if isinstance(made, MadePlan):
        assert isinstance(before, MadePlan)
        assert replace(made, inputs=plain) == before
    else:
        assert made == before
    reading, reading_before = brief_reading(inputs), brief_reading(plain)
    assert reading == reading_before


# --- plans with events near --------------------------------------------------------------


@given(plan_inputs(events="near"))
def test_a_plan_with_events_never_raises(inputs: PlanInputs) -> None:
    answer = make_plan(inputs)

    assert isinstance(answer, MadePlan | Refusal | BriefRefusal)
    brief_reading(inputs)


@given(plan_inputs(events="near"))
def test_a_plan_given_its_own_a_event_among_its_events_is_the_plan_without_that_copy(
    inputs: PlanInputs,
) -> None:
    if inputs.event is None:
        return
    own = EventDay(day=inputs.event.day, priority="A")
    copied = replace(inputs, events=(*inputs.events, own))
    assert own in events_of(copied)

    made = make_plan(inputs)
    with_copy = make_plan(copied)

    if isinstance(made, MadePlan):
        assert isinstance(with_copy, MadePlan)
        assert replace(with_copy, inputs=inputs) == made
    else:
        assert with_copy == made
