"""Properties of the week's checks (spec 11.1), over made-up weeks and contexts.

The examples come from `tests.strategies`; every number in them is made up.
The cases worked out by hand are in the other tests of this folder: these hold
for every week and context the constructors accept.
"""

import re
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.planner.model import PlannedSession
from app.validation.violation import CASES, case_of, in_order
from app.validation.week import validate_week
from tests.strategies import CheckedWeek, checked_weeks, later_sessions, sessions

_SENTENCES = {(one.invariant, one.name): one.sentence for one in CASES}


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
def test_a_week_of_no_sessions_breaks_nothing_but_the_least_of_key_sessions(
    checked: CheckedWeek,
) -> None:
    # Every other check needs something planned. The least of key sessions
    # holds only in a week that plans all seven days, and a phase may ask for
    # none.
    empty = replace(checked.week, sessions=())
    least = checked.context.methodology.phase(checked.week.phase).key_sessions.per_week.min
    held = checked.context.planned_days == 7 and least > 0

    found = validate_week(empty, checked.context)

    assert [(one.invariant, one.case) for one in found] == (
        [("W-KEYS", "below_min")] if held else []
    )


@given(checked_weeks(), st.integers(0, 6))
def test_a_week_of_fewer_than_seven_planned_days_is_not_held_to_the_least_of_key_sessions(
    checked: CheckedWeek, days: int
) -> None:
    context = replace(checked.context, planned_days=days)

    for one in validate_week(checked.week, context):
        assert (one.invariant, one.case) != ("W-KEYS", "below_min")


@given(checked_weeks(exact=True, every=True))
def test_steps_resolved_as_resolve_gives_have_no_target_fault(checked: CheckedWeek) -> None:
    # Every step of the three sports carries what `resolve` gives, every snapshot
    # holds every threshold, every target is inside the sane bounds, and every
    # swim step by distance lasts what its metres take (`tests.strategies`).
    found = validate_week(checked.week, checked.context)

    assert [one for one in found if one.invariant == "S-TARGET"] == []


@given(checked_weeks(exact=True))
def test_steps_resolved_as_resolve_gives_miss_nothing_but_a_threshold(checked: CheckedWeek) -> None:
    # The same steps, with snapshots that may lack any threshold: the only fault
    # of a target left is the threshold missing, since every resolved number is
    # inside the sane bounds whatever threshold it was resolved against.
    found = validate_week(checked.week, checked.context)

    assert {one.case for one in found if one.invariant == "S-TARGET"} <= {"threshold_missing"}


# --- W-CROSS: the rules about runs of spec 10.4 ----------------------------------------


def _cross(checked: CheckedWeek, case: str) -> list[tuple[object, ...]]:
    return [
        (one.where.day, one.where.start, one.measured, one.bound)
        for one in validate_week(checked.week, checked.context)
        if (one.invariant, one.case) == ("W-CROSS", case)
    ]


def _moment(session: PlannedSession) -> datetime:
    return datetime.combine(session.day, session.start)


@given(checked_weeks(sports=("bike", "swim")))
def test_a_week_of_rides_and_swims_breaks_no_rule_about_runs(checked: CheckedWeek) -> None:
    # What the week builder plans until it plans the run: no rule about runs
    # can fail on it.
    found = validate_week(checked.week, checked.context)

    assert {one.case for one in found if one.invariant == "W-CROSS"} <= {"no_day_without_key"}


@given(checked_weeks())
def test_a_ride_and_a_run_on_one_day_are_reported_on_exactly_those_days(
    checked: CheckedWeek,
) -> None:
    both = sorted(
        day
        for day in checked.week.week.days
        if {"bike", "run"} <= {one.sport for one in checked.week.sessions if one.day == day}
    )

    assert _cross(checked, "ride_and_run_same_day") == [(day, None, None, None) for day in both]


@given(checked_weeks())
def test_the_rules_about_runs_are_placed_at_a_run_of_the_week_each_once(
    checked: CheckedWeek,
) -> None:
    runs = [one for one in checked.week.sessions if one.sport == "run"]
    key_runs = Counter((one.day, one.start) for one in runs if one.key)
    long_runs = Counter((one.day, one.start) for one in runs if one.reason == "long")

    keyed = Counter((day, start) for day, start, _, _ in _cross(checked, "key_run_after_key_ride"))
    long = Counter((day, start) for day, start, _, _ in _cross(checked, "long_run_after_long_ride"))

    assert keyed <= key_runs
    assert long <= long_runs


@given(checked_weeks(), st.data())
def test_a_key_run_fails_exactly_when_it_starts_less_than_24_hours_after_the_key_ride(
    checked: CheckedWeek, data: st.DataObject
) -> None:
    # One key ride, in the week or the week before, and one key run in the week,
    # each on a quarter hour: worked out from the two starts alone.
    days = checked.week.week.days
    before_days = [day - timedelta(days=7) for day in days]
    ride = data.draw(sessions([*before_days, *days], key=True, sports=("bike",)))
    run = data.draw(sessions(days, key=True, sports=("run",)))
    in_week = ride.day >= days[0]
    checked = CheckedWeek(
        replace(checked.week, sessions=(ride, run) if in_week else (run,)),
        replace(checked.context, before=() if in_week else (ride,)),
    )
    hours = (_moment(run) - _moment(ride)).total_seconds() / 3_600

    assert _cross(checked, "key_run_after_key_ride") == (
        [(run.day, run.start, hours, 24)] if 0 <= hours < 24 else []
    )


@given(checked_weeks(), st.data())
def test_a_long_run_fails_exactly_on_the_day_after_the_long_ride(
    checked: CheckedWeek, data: st.DataObject
) -> None:
    days = checked.week.week.days
    before_days = [day - timedelta(days=7) for day in days]
    ride = replace(
        data.draw(sessions([*before_days, *days], key=False, sports=("bike",))), reason="long"
    )
    run = replace(data.draw(sessions(days, key=False, sports=("run",))), reason="long")
    in_week = ride.day >= days[0]
    checked = CheckedWeek(
        replace(checked.week, sessions=(ride, run) if in_week else (run,)),
        replace(checked.context, before=() if in_week else (ride,)),
    )

    assert _cross(checked, "long_run_after_long_ride") == (
        [(run.day, run.start, None, None)] if run.day - ride.day == timedelta(days=1) else []
    )
