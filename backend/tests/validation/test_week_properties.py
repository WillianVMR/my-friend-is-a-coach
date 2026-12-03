"""Properties of the week's checks (spec 11.1), over made-up weeks and contexts.

The examples come from `tests.strategies`; every number in them is made up.
The cases worked out by hand are in the other tests of this folder: these hold
for every week and context the constructors accept.
"""

import re
from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from app.validation.violation import CASES, case_of, in_order
from app.validation.week import validate_week
from tests.strategies import CheckedWeek, checked_weeks, later_sessions

_SENTENCES = {(one.invariant, one.name): one.sentence for one in CASES}

# The W-* checks a week of no sessions cannot break, since each needs something
# planned. W-KEYS can: a phase may ask for a key session. No S-* check has a
# session to look at either.
_NOTHING_TO_BREAK = {"W-DIST", "W-SPACING", "W-HARDROW", "W-RAMP", "W-HOURS", "W-CROSS"}


@given(checked_weeks())
def test_every_violation_is_a_case_of_the_table_with_its_sentence(checked: CheckedWeek) -> None:
    found = validate_week(checked.week, checked.context)

    for one in found:
        assert _SENTENCES[(one.invariant, one.case)] == one.sentence
        assert not re.search(r"\d", one.sentence)
        # A case with a unit has both numbers, a case without one neither.
        has_numbers = case_of(one.invariant, one.case).unit is not None
        assert (one.measured is not None) is has_numbers
        assert (one.bound is not None) is has_numbers


@given(checked_weeks())
def test_every_violation_is_placed_in_the_week(checked: CheckedWeek) -> None:
    week = checked.week.week

    for one in validate_week(checked.week, checked.context):
        assert one.where.week_first_day == week.first_day
        assert one.where.day is None or week.first_day <= one.where.day <= week.last_day


@given(checked_weeks(), st.data())
def test_the_answer_is_in_order_whatever_the_order_of_the_sessions_and_windows(
    checked: CheckedWeek, data: st.DataObject
) -> None:
    found = validate_week(checked.week, checked.context)
    shuffled_week = replace(
        checked.week, sessions=tuple(data.draw(st.permutations(checked.week.sessions)))
    )
    shuffled_context = replace(
        checked.context,
        windows={
            day: data.draw(st.permutations(windows))
            for day, windows in checked.context.windows.items()
        },
        before=tuple(data.draw(st.permutations(checked.context.before))),
    )

    assert in_order(found) == found
    assert validate_week(shuffled_week, shuffled_context) == found


@given(checked_weeks(), st.data())
def test_a_session_of_before_on_or_after_the_monday_changes_nothing(
    checked: CheckedWeek, data: st.DataObject
) -> None:
    later = data.draw(st.lists(later_sessions(checked.week.week), min_size=1, max_size=3))
    context = replace(checked.context, before=(*checked.context.before, *later))

    assert validate_week(checked.week, context) == validate_week(checked.week, checked.context)


@given(checked_weeks())
def test_a_week_of_no_sessions_breaks_nothing_planned(checked: CheckedWeek) -> None:
    empty = replace(checked.week, sessions=())

    for one in validate_week(empty, checked.context):
        assert one.invariant not in _NOTHING_TO_BREAK
        assert not one.invariant.startswith("S-")


@given(checked_weeks(exact=True, both=True))
def test_steps_resolved_as_resolve_gives_have_no_target_fault(checked: CheckedWeek) -> None:
    # Every step carries what `resolve` gives, every snapshot holds both
    # thresholds, and every target is inside the sane bounds (`tests.strategies`).
    found = validate_week(checked.week, checked.context)

    assert [one for one in found if one.invariant == "S-TARGET"] == []
