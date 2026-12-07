"""Properties of the week builder with bricks (the brick step of stage 3), over made-up
inputs.

The examples come from `tests.strategies.bricks_week_inputs`, which draws a week of
any set of sports and one or two brick days the athlete may pick; every number in
them is made up. The cases worked out by hand are in `test_week_bricks.py`.
"""

from dataclasses import replace

from hypothesis import given

from app.athlete.bricks import BRICKS
from app.planner.bricks import Asked, asked, left_out
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import WeekContext, validate_week
from tests.strategies import bricks_week_inputs


def context_of(inputs: WeekInputs) -> WeekContext:
    days = inputs.week.week.days[: inputs.week.planned_days]
    return WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in days},
        limits=inputs.limits,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        planned_days=inputs.week.planned_days,
    )


def asked_of(inputs: WeekInputs) -> tuple[Asked, ...]:
    wishes = inputs.preferences
    return asked(
        wishes.bricks, inputs.week.week, inputs.week.planned_days, wishes.rest_day, inputs.sports
    )


def without_bricks(inputs: WeekInputs) -> WeekInputs:
    return replace(inputs, preferences=replace(inputs.preferences, bricks=()))


@given(bricks_week_inputs())
def test_the_answer_is_a_week_or_a_refusal_and_never_an_exception(inputs: WeekInputs) -> None:
    assert isinstance(build_week(inputs), BuiltWeek | Refusal)


@given(bricks_week_inputs())
def test_a_built_week_with_bricks_passes_every_check(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return

    assert validate_week(answer.week, context_of(inputs)) == []


@given(bricks_week_inputs())
def test_every_asked_brick_is_whole_on_its_day_or_left_out_never_both(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    sessions = answer.week.sessions
    wishes = inputs.preferences
    out = left_out(
        wishes.bricks,
        inputs.week.week,
        inputs.week.planned_days,
        wishes.rest_day,
        inputs.sports,
        sessions,
    )

    for day, kind in asked_of(inputs):
        of_day = sorted(
            (one for one in sessions if one.day == day), key=lambda one: one.start_seconds
        )
        whole = [one.sport for one in of_day] == list(BRICKS[kind]) and [
            one.brick for one in of_day
        ] == list(range(1, len(BRICKS[kind]) + 1))
        assert whole != ((day, kind) in out)
    # No leg on a day with no brick asked.
    days_asked = {day for day, _ in asked_of(inputs)}
    assert {one.day for one in sessions if one.brick is not None} <= days_asked


@given(bricks_week_inputs())
def test_bricks_never_take_a_week_away(inputs: WeekInputs) -> None:
    if not isinstance(build_week(without_bricks(inputs)), BuiltWeek):
        return

    assert isinstance(build_week(inputs), BuiltWeek)


@given(bricks_week_inputs())
def test_with_no_brick_asked_the_answer_is_the_one_without_bricks(inputs: WeekInputs) -> None:
    if asked_of(inputs):
        return

    assert build_week(inputs) == build_week(without_bricks(inputs))
