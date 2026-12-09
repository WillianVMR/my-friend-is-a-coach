"""Properties of the week's checks with double threshold days (double-threshold days of
stage 3, spec 9.5, 11.1, R77).

The examples come from `tests.strategies`: `checked_weeks(doubles=True)`, whose
weeks often hold days of two threshold sessions, and a `double_days` block of
drawn numbers laid on the drawn file (`double_days_laid`). Every number in them
is made up. Each property compares the same week on the same file with and
without the block: a file without it is judged exactly as before.
"""

import re
from collections import defaultdict
from dataclasses import replace

from hypothesis import assume, given
from hypothesis import strategies as st

from app.planner.doubles import double_days
from app.validation.violation import Violation, case_of, in_order
from app.validation.week import WeekContext, validate_week
from tests.strategies import CheckedWeek, checked_weeks, double_days_laid

# The block's two numbers, on the grid a file writes: at most 1 to 3 double days a
# week, 1 to 12 hours apart.
PER_WEEK_MAX = st.integers(1, 3)
HOURS_BETWEEN_MIN = st.integers(1, 12)

# What laying the block on may change besides W-DOUBLE: a double day counts once.
COUNTS_ONCE = ("W-SPACING", "W-KEYS")


def with_block(checked: CheckedWeek, per_week_max: int, hours: int) -> WeekContext:
    laid = double_days_laid(checked.context.methodology, per_week_max, hours)
    return replace(checked.context, methodology=laid)


def place(one: Violation) -> tuple[object, ...]:
    return (one.invariant, one.case, one.where)


def no_day_of_two_keys(checked: CheckedWeek) -> bool:
    """No day of the week, nor of the week before, holds two key sessions or more."""
    keys: dict[object, int] = defaultdict(int)
    for one in (*checked.context.before, *checked.week.sessions):
        if one.key:
            keys[one.day] += 1
    return all(count < 2 for count in keys.values())


@given(checked_weeks(doubles=True), PER_WEEK_MAX, HOURS_BETWEEN_MIN)
def test_with_no_day_of_two_key_sessions_the_block_changes_nothing(
    checked: CheckedWeek, per_week_max: int, hours: int
) -> None:
    assume(no_day_of_two_keys(checked))

    assert validate_week(checked.week, with_block(checked, per_week_max, hours)) == validate_week(
        checked.week, checked.context
    )


@given(checked_weeks(doubles=True), PER_WEEK_MAX, HOURS_BETWEEN_MIN)
def test_the_block_adds_only_w_double_and_takes_away_only_spacing_and_keys(
    checked: CheckedWeek, per_week_max: int, hours: int
) -> None:
    without = validate_week(checked.week, checked.context)
    found = validate_week(checked.week, with_block(checked, per_week_max, hours))

    # Every other invariant is judged exactly as without the block.
    def others(violations: list[Violation]) -> list[Violation]:
        return [one for one in violations if one.invariant not in ("W-DOUBLE", *COUNTS_ONCE)]

    assert others(found) == others(without)
    # W-SPACING: taking a double day's second session out of the pairs only
    # lengthens a gap, so no place is new, and each kept one measures as much or more.
    spacing_without = {place(one): one for one in without if one.invariant == "W-SPACING"}
    for one in found:
        if one.invariant == "W-SPACING":
            assert place(one) in spacing_without
            assert one.measured is not None
            before = spacing_without[place(one)].measured
            assert before is not None
            assert one.measured >= before
    # W-KEYS: a double day counts once, so the counts only fall. No most is newly
    # broken; the least may be, which is what counting a double day once means
    # (a week of two double days alone is two key sessions, not four).
    keys_without = {place(one): one for one in without if one.invariant == "W-KEYS"}
    for one in found:
        if one.invariant == "W-KEYS" and one.case != "below_min":
            assert place(one) in keys_without
            assert one.measured is not None
            before = keys_without[place(one)].measured
            assert before is not None
            assert one.measured <= before


@given(checked_weeks(doubles=True))
def test_without_the_block_there_is_no_w_double(checked: CheckedWeek) -> None:
    found = validate_week(checked.week, checked.context)

    assert all(one.invariant != "W-DOUBLE" for one in found)


@given(checked_weeks(doubles=True), PER_WEEK_MAX, HOURS_BETWEEN_MIN, st.data())
def test_with_the_block_cases_are_of_the_table_in_order_whatever_the_order_given(
    checked: CheckedWeek, per_week_max: int, hours: int, data: st.DataObject
) -> None:
    context = with_block(checked, per_week_max, hours)
    found = validate_week(checked.week, context)
    shuffled = replace(
        checked.week, sessions=tuple(data.draw(st.permutations(checked.week.sessions)))
    )

    assert validate_week(shuffled, context) == found
    assert in_order(found) == found
    for one in found:
        case = case_of(one.invariant, one.case)
        assert one.sentence == case.sentence
        assert not re.search(r"\d", one.sentence)
        assert (one.measured is not None) is (case.unit is not None)


@given(checked_weeks(doubles=True), PER_WEEK_MAX, HOURS_BETWEEN_MIN)
def test_w_double_is_reported_only_on_the_week_s_days_of_two_key_sessions_or_more(
    checked: CheckedWeek, per_week_max: int, hours: int
) -> None:
    context = with_block(checked, per_week_max, hours)
    keys: dict[object, int] = defaultdict(int)
    for session in checked.week.sessions:
        if session.key:
            keys[session.day] += 1
    doubles = double_days(checked.week.sessions, context.methodology.phase(checked.week.phase))

    for one in validate_week(checked.week, context):
        if one.invariant != "W-DOUBLE":
            continue
        if one.case == "too_many_days":
            assert one.where.day is None
            assert len(doubles) > per_week_max
        else:
            day = one.where.day
            assert day is not None
            assert keys[day] >= 2
            assert checked.week.week.first_day <= day <= checked.week.week.last_day
