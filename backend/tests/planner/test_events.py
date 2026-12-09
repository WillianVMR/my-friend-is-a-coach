"""An event as the planner reads it, and what its day makes of the days around it.

Step 15 of stage 3, part 2: `EventDay` (`app.planner.model`) and the rules of
`app.planner.events`. Every day is made up; each expected set is worked out
from the rule by hand.
"""

from datetime import date
from typing import Any

import pytest

from app.planner.events import closed_days, event_days, keys_given_up, light_days
from app.planner.model import EventDay

# Tuesday 2 March 2027; the days before it, by name.
TUESDAY = date(2027, 3, 2)
MONDAY = date(2027, 3, 1)
SUNDAY = date(2027, 2, 28)
SATURDAY = date(2027, 2, 27)
FRIDAY = date(2027, 2, 26)
THURSDAY = date(2027, 2, 25)


# --- EventDay ---------------------------------------------------------------------------


def test_an_event_holds_its_day_priority_and_lighter_days() -> None:
    event = EventDay(day=TUESDAY, priority="B", light_days=3)

    assert (event.day, event.priority, event.light_days) == (TUESDAY, "B", 3)


def test_an_event_has_no_lighter_days_unless_told() -> None:
    for priority in ("A", "B", "C"):
        assert EventDay(day=TUESDAY, priority=priority).light_days == 0


def test_an_event_refuses_a_priority_that_is_not_a_b_or_c() -> None:
    with pytest.raises(ValueError, match="priority is A, B or C"):
        EventDay(day=TUESDAY, priority="D")  # type: ignore[arg-type]


@pytest.mark.parametrize("light", [-1, 2.0, 3.5, True, "3", None])
def test_an_event_refuses_lighter_days_that_are_not_a_whole_number_from_0(light: Any) -> None:
    with pytest.raises(ValueError, match="whole number from 0"):
        EventDay(day=TUESDAY, priority="B", light_days=light)


@pytest.mark.parametrize("priority", ["A", "C"])
def test_only_a_b_event_has_lighter_days(priority: Any) -> None:
    with pytest.raises(ValueError, match="only a B event"):
        EventDay(day=TUESDAY, priority=priority, light_days=1)


def test_the_model_does_not_hold_the_goals_bounds_of_lighter_days() -> None:
    # 3 to 5 is the goal's rule; the model takes any whole number from 0.
    assert EventDay(day=TUESDAY, priority="B", light_days=0).light_days == 0
    assert EventDay(day=TUESDAY, priority="B", light_days=9).light_days == 9


# --- the rules --------------------------------------------------------------------------


def test_no_events_make_no_days_and_give_up_no_key_session() -> None:
    assert event_days(()) == frozenset()
    assert closed_days(()) == frozenset()
    assert light_days(()) == frozenset()
    assert keys_given_up((), [TUESDAY]) == 0


def test_a_b_event_on_a_tuesday_with_three_lighter_days() -> None:
    # Three days just before Tuesday 2 March: Saturday, Sunday and Monday.
    events = (EventDay(day=TUESDAY, priority="B", light_days=3),)

    assert light_days(events) == {SATURDAY, SUNDAY, MONDAY}
    assert event_days(events) == {TUESDAY}
    assert closed_days(events) == {TUESDAY}
    assert keys_given_up(events, [MONDAY, TUESDAY]) == 1
    assert keys_given_up(events, [SATURDAY, SUNDAY, MONDAY]) == 0


def test_lighter_days_that_run_into_another_events_day_leave_that_day_out() -> None:
    # A B event on Tuesday with five lighter days, Thursday to Monday, and a C
    # event on Saturday: Saturday is an event's day, so it is no lighter day.
    events = (
        EventDay(day=TUESDAY, priority="B", light_days=5),
        EventDay(day=SATURDAY, priority="C"),
    )

    assert light_days(events) == {THURSDAY, FRIDAY, SUNDAY, MONDAY}
    assert event_days(events) == {TUESDAY, SATURDAY}
    assert closed_days(events) == {TUESDAY, SATURDAY}
    assert keys_given_up(events, [SATURDAY, SUNDAY, MONDAY, TUESDAY]) == 2


def test_an_a_events_day_is_no_lighter_day_either() -> None:
    # An A event's day, too, is an event's day, and so no lighter day.
    events = (
        EventDay(day=TUESDAY, priority="B", light_days=3),
        EventDay(day=SUNDAY, priority="A"),
    )

    assert light_days(events) == {SATURDAY, MONDAY}


def test_an_a_and_a_c_event_have_no_lighter_days() -> None:
    events = (EventDay(day=TUESDAY, priority="A"), EventDay(day=SATURDAY, priority="C"))

    assert light_days(events) == frozenset()
    assert event_days(events) == {TUESDAY, SATURDAY}
    # Only the C event's day is closed, and only it gives up a key session.
    assert closed_days(events) == {SATURDAY}
    assert keys_given_up(events, [SATURDAY, SUNDAY, MONDAY, TUESDAY]) == 1
    assert keys_given_up(events, [TUESDAY]) == 0
