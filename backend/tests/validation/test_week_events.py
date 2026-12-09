"""The week's checks that read events: W-KEYS, W-HARDROW and W-EVENT (step 15 of stage 3).

The made-up file asks for 1 to 2 key sessions a week in the build phase, as
the shipped files do, at most 2 of them on the bike, and holds at most 2 hard
days in a row unless a test changes it. Every number and day is made up, and
each expected answer is worked out from the rule by hand.
"""

from datetime import date, timedelta
from pathlib import Path

import pytest

from app.methodology.loader import LoadedMethodology
from app.planner.model import EventDay, PlannedSession
from tests.validation.weeks import (
    BEFORE,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    high,
    key_ride,
    low,
    methodology,
    planned,
    ride,
    set_rule,
)


def an(day: object, priority: str = "C", light_days: int = 0) -> EventDay:
    return EventDay(day=day, priority=priority, light_days=light_days)  # type: ignore[arg-type]


# --- the context ------------------------------------------------------------------------


def test_a_context_has_no_events_unless_told(tmp_path: Path) -> None:
    assert context(methodology(tmp_path)).events == ()


def test_a_context_refuses_events_that_are_not_a_tuple_of_event_days(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="tuple of EventDay"):
        context(methodology(tmp_path), events=[an(THURSDAY)])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="tuple of EventDay"):
        context(methodology(tmp_path), events=(THURSDAY,))  # type: ignore[arg-type]


# --- W-KEYS -----------------------------------------------------------------------------


def test_a_c_events_week_with_no_key_session_passes(tmp_path: Path) -> None:
    # 0 key sessions and the C event: 1, the least.
    week = planned()

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY),)), "W-KEYS") == []


def test_a_c_events_week_with_one_key_session_passes(tmp_path: Path) -> None:
    # 1 key session and the C event: 2, the most.
    week = planned(key_ride(MONDAY))

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY),)), "W-KEYS") == []


def test_a_c_events_week_with_two_key_sessions_has_one_too_many(tmp_path: Path) -> None:
    # 2 key sessions and the C event: 3, over the most of 2. On the bike there
    # are 2, the bike's most, so no case of the sport.
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY))

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY),)), "W-KEYS") == [
        ("above_max", None, None, 3, 2)
    ]


def test_a_b_event_counts_as_a_c_event_does(tmp_path: Path) -> None:
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY))
    events = (an(THURSDAY, "B", 3),)

    assert check(week, context(methodology(tmp_path), events=events), "W-KEYS") == [
        ("above_max", None, None, 3, 2)
    ]


def test_an_a_event_near_a_week_of_two_key_sessions_is_as_without_it(tmp_path: Path) -> None:
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY))

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY, "A"),)), "W-KEYS") == []
    assert check(week, context(methodology(tmp_path), events=(an(SUNDAY, "A"),)), "W-KEYS") == []


def test_an_a_event_does_not_count_toward_the_least(tmp_path: Path) -> None:
    # No key session and an A event: 0, under the least of 1, as without it.
    week = planned()

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY, "A"),)), "W-KEYS") == [
        ("below_min", None, None, 0, 1)
    ]


def test_only_the_events_on_the_weeks_days_are_counted(tmp_path: Path) -> None:
    # A C event on the Sunday before and one on the Monday after count for
    # nothing here: 0 key sessions, under the least.
    week = planned()
    events = (an(BEFORE[6]), an(SUNDAY + timedelta(days=1)))

    assert check(week, context(methodology(tmp_path), events=events), "W-KEYS") == [
        ("below_min", None, None, 0, 1)
    ]


def test_two_events_in_the_week_count_as_two(tmp_path: Path) -> None:
    # A C event on Tuesday and a B event on Thursday, with no key session: 2, the most.
    week = planned()
    events = (an(TUESDAY), an(THURSDAY, "B", 1))

    assert check(week, context(methodology(tmp_path), events=events), "W-KEYS") == []


def test_the_least_still_holds_only_in_a_week_of_seven_planned_days(tmp_path: Path) -> None:
    week = planned()

    assert check(week, context(methodology(tmp_path), planned_days=4), "W-KEYS") == []


def test_the_per_sport_most_reads_no_event(tmp_path: Path) -> None:
    # Three key rides over the bike's most of 2 and the C event: the overall
    # count is 4 over 2, the bike's 3 over 2, events left out.
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY), key_ride(SUNDAY))

    assert check(week, context(methodology(tmp_path), events=(an(THURSDAY),)), "W-KEYS") == [
        ("above_max", None, None, 4, 2),
        ("bike_above_max", None, None, 3, 2),
    ]


# --- W-HARDROW --------------------------------------------------------------------------


def most_in_row(tmp_path: Path, value: int = 1) -> LoadedMethodology:
    return methodology(tmp_path, lambda data: set_rule(data, "max_hard_days_in_row", value))


def hard(day: date) -> PlannedSession:
    return ride(high(), day=day, key=True, category="high")


def easy(day: date) -> PlannedSession:
    return ride(low(), day=day)


NEXT_MONDAY = SUNDAY + timedelta(days=1)
SUNDAY_BEFORE = BEFORE[6]
BESIDE = "too_many_beside_event"


def test_a_hard_session_the_day_before_an_event_in_the_week_is_reported_there(
    tmp_path: Path,
) -> None:
    # Saturday hard, the event on Sunday: a run of 2 over 1. Sunday, beyond the
    # most, holds no hard session, so the run is reported at its last day in the
    # week that does: Saturday.
    week = planned(hard(SATURDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SUNDAY),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, SATURDAY, None, 2, 1)]


def test_a_hard_session_the_day_after_an_event_is_reported_there(tmp_path: Path) -> None:
    # The event on Saturday, Sunday hard: Sunday is beyond the most and hard.
    week = planned(hard(SUNDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SATURDAY),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, SUNDAY, None, 2, 1)]


def test_an_event_after_the_week_makes_its_sunday_one_too_many(tmp_path: Path) -> None:
    # Sunday hard, the event on the next Monday: the run's day beyond the most
    # is after the week, so it is reported at Sunday.
    week = planned(hard(SUNDAY))
    ctx = context(most_in_row(tmp_path), events=(an(NEXT_MONDAY),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, SUNDAY, None, 2, 1)]


def test_an_event_before_the_week_makes_its_monday_one_too_many(tmp_path: Path) -> None:
    week = planned(hard(MONDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SUNDAY_BEFORE),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, MONDAY, None, 2, 1)]


def test_an_event_before_the_week_and_nothing_hard_on_its_monday_is_no_run(
    tmp_path: Path,
) -> None:
    week = planned(easy(MONDAY), hard(TUESDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SUNDAY_BEFORE),))

    assert check(week, ctx, "W-HARDROW") == []


def test_a_run_with_no_hard_session_in_the_week_is_not_reported(tmp_path: Path) -> None:
    # Rule 3: the Sunday before hard, the event on Monday, nothing hard in the
    # week. A run of 2 over 1, but no session of the week could change it.
    week = planned(easy(TUESDAY))
    ctx = context(most_in_row(tmp_path), before=[hard(SUNDAY_BEFORE)], events=(an(MONDAY),))

    assert check(week, ctx, "W-HARDROW") == []


def test_a_hard_session_on_each_side_of_an_event_over_a_most_of_two(tmp_path: Path) -> None:
    # Tuesday hard, the event on Wednesday, Thursday hard: a run of 3 over 2,
    # whose day beyond the most is Thursday, the day after the event.
    week = planned(hard(TUESDAY), hard(THURSDAY))
    ctx = context(most_in_row(tmp_path, 2), events=(an(WEDNESDAY),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, THURSDAY, None, 3, 2)]


def test_low_sessions_beside_an_event_are_never_reported(tmp_path: Path) -> None:
    week = planned(easy(SATURDAY), easy(MONDAY))
    ctx = context(
        most_in_row(tmp_path), before=[easy(SUNDAY_BEFORE)], events=(an(SUNDAY), an(TUESDAY))
    )

    assert check(week, ctx, "W-HARDROW") == []


@pytest.mark.parametrize("priority", ["A", "B", "C"])
def test_every_events_day_is_a_hard_day(tmp_path: Path, priority: str) -> None:
    week = planned(hard(SATURDAY))
    light = 3 if priority == "B" else 0
    ctx = context(most_in_row(tmp_path), events=(an(SUNDAY, priority, light),))

    assert check(week, ctx, "W-HARDROW") == [(BESIDE, SATURDAY, None, 2, 1)]


def test_a_run_with_no_events_day_keeps_its_case_beside_an_event(tmp_path: Path) -> None:
    # Monday and Tuesday hard, a run of 2 over 1 at Tuesday; the event on
    # Saturday is in no run with a hard session.
    week = planned(hard(MONDAY), hard(TUESDAY))
    ctx = context(most_in_row(tmp_path), events=(an(SATURDAY),))

    assert check(week, ctx, "W-HARDROW") == [("too_many_in_row", TUESDAY, None, 2, 1)]


def test_without_events_a_run_is_reported_only_by_the_rule_before_events(
    tmp_path: Path,
) -> None:
    # Without events every hard day holds a hard session of the week before or
    # the week, so a run that reaches the week reaches it before its days beyond
    # the most end, and is reported at the first of them (rule 1, the rule
    # before events). A run wholly in the week before holds no hard session of
    # the week, rule 3, and never was reported. Rule 2 never applies.
    # Wednesday to Friday of the week before: 3 over 1, wholly before, not
    # reported. The Sunday before to Tuesday: 3 over 1, at Monday, its second day.
    before = [hard(BEFORE[2]), hard(BEFORE[3]), hard(BEFORE[4]), hard(SUNDAY_BEFORE)]
    week = planned(hard(MONDAY), hard(TUESDAY))

    assert check(week, context(most_in_row(tmp_path), before=before), "W-HARDROW") == [
        ("too_many_in_row", MONDAY, None, 3, 1)
    ]
