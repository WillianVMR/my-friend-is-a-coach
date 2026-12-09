"""Properties of the week builder with double threshold days wished (double-threshold days,
stage 3, piece 4), over made-up inputs.

The examples come from `tests.strategies.doubles_week_inputs`, which draws a week of
`bricks_week_inputs` or `sports_week_inputs`, lays a `double_days` block on its file
(often the shipped Norwegian one) and wishes one to three days, often with a morning
and an evening window; every number in them is made up. The number of examples is the
suite's profile's, as the neighbouring properties of bricks and briefs. The cases
worked out by hand are in `test_week_doubles.py`.
"""

from collections import Counter
from dataclasses import replace

from hypothesis import assume, given

from app.athlete.availability import WEEKDAYS
from app.methodology.primitives import MinHoursBetweenKeySessions
from app.planner.doubles import double_days
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import WeekContext, validate_week
from tests.strategies import (
    bricks_week_inputs,
    double_days_laid,
    doubles_week_inputs,
    sports_week_inputs,
)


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


@given(doubles_week_inputs())
def test_the_builder_never_raises_and_a_built_week_passes_every_check(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek):
        assert validate_week(answer.week, context_of(inputs)) == []


@given(doubles_week_inputs())
def test_every_day_of_two_key_sessions_is_a_wished_double_day(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    assume(isinstance(answer, BuiltWeek))
    assert isinstance(answer, BuiltWeek)
    phase = inputs.methodology.phase(inputs.week.phase)
    doubles = double_days(answer.week.sessions, phase)

    by_day = Counter(one.day for one in answer.week.sessions if one.key)
    for day, count in by_day.items():
        if count > 1:
            assert WEEKDAYS[day.weekday()] in inputs.doubles
            assert day in doubles


@given(doubles_week_inputs())
def test_a_built_week_holding_a_double_day_is_never_above_its_target(inputs: WeekInputs) -> None:
    # A try with double days is answered only with a week within its target; the last
    # try, with none, may be above it (the checker's ruling of piece 6).
    answer = build_week(inputs)
    assume(isinstance(answer, BuiltWeek))
    assert isinstance(answer, BuiltWeek)
    phase = inputs.methodology.phase(inputs.week.phase)

    if double_days(answer.week.sessions, phase):
        assert not answer.above_target


@given(doubles_week_inputs())
def test_wishing_days_never_turns_a_built_week_into_a_refusal(inputs: WeekInputs) -> None:
    if isinstance(build_week(replace(inputs, doubles=())), BuiltWeek):
        assert isinstance(build_week(inputs), BuiltWeek)


def _spaced_a_day(inputs: WeekInputs) -> bool:
    rule = inputs.methodology.phase(inputs.week.phase).constraint(MinHoursBetweenKeySessions)
    return rule is not None and rule.value >= 24


@given(sports_week_inputs())
def test_with_the_block_and_no_day_wished_a_week_is_as_without_it(inputs: WeekInputs) -> None:
    # Only on a file whose hours between key sessions are at least a day: a file with
    # the block always has such a rule (the cross-check of the block), and with it
    # W-SPACING kept two key sessions off one day before the block, as the builder
    # now does on a file with it (R4).
    assume(_spaced_a_day(inputs))

    laid = replace(inputs, methodology=double_days_laid(inputs.methodology))

    assert build_week(laid) == build_week(inputs)


@given(bricks_week_inputs())
def test_with_the_block_and_no_day_wished_a_week_with_bricks_is_as_without_it(
    inputs: WeekInputs,
) -> None:
    # As above, for weeks with bricks asked.
    assume(_spaced_a_day(inputs))

    laid = replace(inputs, methodology=double_days_laid(inputs.methodology))

    assert build_week(laid) == build_week(inputs)
