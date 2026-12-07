"""Properties of the week's checks over weeks with legs of bricks drawn anyhow (the brick
step of stage 3).

The examples come from `tests.strategies` with `bricks=True`; every number in
them is made up. A week with no leg is judged as before bricks: the properties
of `test_week_properties.py`, drawn without bricks, hold that unchanged.
"""

import re
from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from app.validation.violation import case_of, in_order
from app.validation.week import sessions_per_day_max, validate_week
from tests.strategies import CheckedWeek, a_brick, checked_weeks


@given(checked_weeks(bricks=True))
def test_weeks_with_legs_drawn_anyhow_get_cases_of_the_table_and_never_raise(
    checked: CheckedWeek,
) -> None:
    found = validate_week(checked.week, checked.context)

    assert in_order(found) == found
    for one in found:
        case = case_of(one.invariant, one.case)
        assert one.sentence == case.sentence
        assert not re.search(r"\d", one.sentence)
        assert (one.measured is not None) is (case.unit is not None)
        assert one.where.week_first_day == checked.week.week.first_day


@given(checked_weeks(bricks=True), st.data())
def test_the_answer_with_legs_is_the_same_whatever_the_order_of_the_sessions(
    checked: CheckedWeek, data: st.DataObject
) -> None:
    shuffled = replace(
        checked.week, sessions=tuple(data.draw(st.permutations(checked.week.sessions)))
    )

    assert validate_week(shuffled, checked.context) == validate_week(checked.week, checked.context)


@given(checked_weeks(bricks=True))
def test_s_brick_is_reported_only_on_days_with_a_leg(checked: CheckedWeek) -> None:
    with_legs = {one.day for one in checked.week.sessions if one.brick is not None}

    for one in validate_week(checked.week, checked.context):
        if one.invariant == "S-BRICK":
            assert one.where.day in with_legs


@given(checked_weeks(bricks=True))
def test_a_ride_and_a_run_on_one_day_are_reported_unless_all_are_legs(
    checked: CheckedWeek,
) -> None:
    expected = []
    for day in checked.week.week.days:
        of_day = [one for one in checked.week.sessions if one.day == day]
        both = {"bike", "run"} <= {one.sport for one in of_day}
        all_legs = all(one.brick is not None for one in of_day if one.sport in ("bike", "run"))
        if both and not all_legs:
            expected.append(day)
    found = [
        one.where.day
        for one in validate_week(checked.week, checked.context)
        if (one.invariant, one.case) == ("W-CROSS", "ride_and_run_same_day")
    ]

    assert found == expected


@given(checked_weeks(bricks=True))
def test_a_day_counts_its_sessions_that_are_no_leg_and_its_brick_as_one(
    checked: CheckedWeek,
) -> None:
    phase = checked.context.methodology.phase(checked.week.phase)
    most = sessions_per_day_max(phase, checked.context.limits)
    expected = []
    for day in checked.week.week.days:
        of_day = [one for one in checked.week.sessions if one.day == day]
        count = sum(one.brick is None for one in of_day) + any(
            one.brick is not None for one in of_day
        )
        if count > most:
            expected.append((day, count, most))
    found = [
        (one.where.day, one.measured, one.bound)
        for one in validate_week(checked.week, checked.context)
        if one.invariant == "S-DAYMAX"
    ]

    assert found == expected


@given(checked_weeks(), st.data())
def test_a_brick_alone_on_its_day_is_numbered_of_a_kind_back_to_back_and_has_no_key_leg(
    checked: CheckedWeek, data: st.DataObject
) -> None:
    # The legs `a_brick` draws, on a day the week leaves empty: S-BRICK may say
    # only that they are not in one window, or not back to back when a leg ends
    # past midnight.
    days = checked.week.week.days
    brick = data.draw(a_brick(days, checked.context.windows))
    day = brick[0].day
    others = tuple(one for one in checked.week.sessions if one.day != day)
    week = replace(checked.week, sessions=(*others, *brick))

    cases = {one.case for one in validate_week(week, checked.context) if one.invariant == "S-BRICK"}

    assert cases <= {"not_one_window", "not_back_to_back"}
    if all(one.end_seconds < 86_400 for one in brick[:-1]):
        assert "not_back_to_back" not in cases
