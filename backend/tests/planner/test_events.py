"""An event as the planner reads it, and what its day makes of the days around it.

Step 15 of stage 3, part 2: `EventDay` (`app.planner.model`) and the rules of
`app.planner.events`. Every day is made up; each expected set is worked out
from the rule by hand.
"""

from datetime import date, timedelta
from typing import Any

import pytest

from app.planner.events import (
    closed_days,
    day_weights,
    event_days,
    keys_given_up,
    light_days,
)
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


# --- the weights of a week's days -------------------------------------------------------

# The last taper factor of the shipped files, as an example.
LIGHTER = 0.45


def days_from(monday: date) -> list[date]:
    return [monday + timedelta(days=index) for index in range(7)]


# The week of Monday 1 March 2027, and the week after it.
WEEK = days_from(MONDAY)
NEXT_WEEK = days_from(date(2027, 3, 8))


def test_a_saturday_b_event_with_three_lighter_days() -> None:
    # Saturday 6 March: Wednesday, Thursday and Friday are lighter, Saturday
    # weighs nothing, and the week aims at (3 + 3 x 0.45) / 7 of a full one.
    events = (EventDay(day=date(2027, 3, 6), priority="B", light_days=3),)

    weights = day_weights(WEEK, 7, events, LIGHTER)

    assert weights == (1.0, 1.0, 0.45, 0.45, 0.45, 0.0, 1.0)
    assert weights is not None
    assert sum(weights) / 7 == pytest.approx(4.35 / 7)


def test_a_c_event_on_a_wednesday_weighs_its_day_nothing() -> None:
    events = (EventDay(day=date(2027, 3, 3), priority="C"),)

    assert day_weights(WEEK, 7, events, LIGHTER) == (1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0)


def test_a_b_events_lighter_days_fall_in_the_week_before_too() -> None:
    # A B event on Tuesday 9 March with three lighter days: Saturday 6 and
    # Sunday 7 in the week before, Monday 8 in its own week.
    events = (EventDay(day=date(2027, 3, 9), priority="B", light_days=3),)

    assert day_weights(WEEK, 7, events, LIGHTER) == (1.0, 1.0, 1.0, 1.0, 1.0, 0.45, 0.45)
    assert day_weights(NEXT_WEEK, 7, events, LIGHTER) == (0.45, 0.0, 1.0, 1.0, 1.0, 1.0, 1.0)


def test_an_a_event_alone_leaves_its_week_weighed_by_its_planned_days() -> None:
    events = (EventDay(day=date(2027, 3, 7), priority="A"),)

    assert day_weights(WEEK, 6, events, LIGHTER) is None


def test_only_planned_days_count_after_an_a_events_day() -> None:
    # An A event on Wednesday 3 March plans Monday and Tuesday; a B event on
    # Saturday has its lighter days on Thursday and Friday (Wednesday is the A
    # event's day), all after the planned days: the week is weighed as before.
    events = (
        EventDay(day=date(2027, 3, 3), priority="A"),
        EventDay(day=date(2027, 3, 6), priority="B", light_days=3),
    )

    assert day_weights(WEEK, 2, events, LIGHTER) is None


def test_a_closed_day_among_the_planned_days_weighs_the_days_after_them_nothing() -> None:
    # An A event on Sunday 7 March plans six days; a C event on Thursday.
    events = (
        EventDay(day=date(2027, 3, 7), priority="A"),
        EventDay(day=date(2027, 3, 4), priority="C"),
    )

    assert day_weights(WEEK, 6, events, LIGHTER) == (1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 0.0)


def test_no_events_leave_every_week_as_before() -> None:
    assert day_weights(WEEK, 7, (), LIGHTER) is None
    assert day_weights(WEEK, 0, (), LIGHTER) is None


def test_an_event_far_from_the_week_leaves_it_as_before() -> None:
    events = (EventDay(day=date(2027, 3, 20), priority="B", light_days=5),)

    assert day_weights(WEEK, 7, events, LIGHTER) is None


def test_lighter_days_that_weigh_one_leave_the_week_as_before() -> None:
    # A file with no taper weighs a lighter day 1: a B event on Monday 8 March
    # puts its lighter days on Friday to Sunday of the week before, which then
    # weighs every planned day 1, and is weighed as before; its own week has
    # its closed day.
    events = (EventDay(day=date(2027, 3, 8), priority="B", light_days=3),)

    assert day_weights(WEEK, 7, events, 1.0) is None
    assert day_weights(NEXT_WEEK, 7, events, 1.0) == (0.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0)
