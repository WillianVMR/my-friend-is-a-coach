"""The week's checks that read events: W-KEYS, W-HARDROW and W-EVENT (step 15 of stage 3).

The made-up file asks for 1 to 2 key sessions a week in the build phase, as
the shipped files do, at most 2 of them on the bike, and holds at most 2 hard
days in a row unless a test changes it. Every number and day is made up, and
each expected answer is worked out from the rule by hand.
"""

from datetime import timedelta
from pathlib import Path

import pytest

from app.planner.model import EventDay
from tests.validation.weeks import (
    BEFORE,
    MONDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    key_ride,
    methodology,
    planned,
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
