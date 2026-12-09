"""The week builder and the events near a week (`app.planner.week`, step 15 of stage 3,
part 2).

The Polarized file, the usual week and the usual preferences of
`tests.planner.week_inputs` unless a test says otherwise: the week of Monday 23
November 2026, the long ride on Saturday, Friday to rest, easy rides outdoors (1 h
to 5 h), short intervals at level 1 (70 min, 20 high) and long intervals at level 0
(65 min, 24 high), one or two key sessions, one hard day in a row. Every event is
made up; every day and count expected is worked out by hand beside it.
"""

from datetime import date, timedelta
from typing import Any

import pytest

from app.planner.model import EventDay
from app.planner.week import BuiltWeek, Refusal, build_week, weeks_by_count
from app.planner.zones import time_in_zones
from tests.planner.week_inputs import USUAL, built, inputs
from tests.validation.weeks import MONDAY, SUNDAY, THURSDAY, TUESDAY, WEDNESDAY


def closed(day: date) -> dict[date, Any]:
    """The usual windows, with none on `day`, as the store closes a B or a C event's day."""
    return {one: windows for one, windows in USUAL.items() if one != day}


# --- the inputs ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "events", [[EventDay(day=WEDNESDAY, priority="C")], (WEDNESDAY,), ("C",), None]
)
def test_events_that_are_not_a_tuple_of_event_days_are_refused(events: Any) -> None:
    with pytest.raises(ValueError, match="tuple of EventDay"):
        inputs(events=events)


@pytest.mark.parametrize(
    "event",
    [EventDay(day=WEDNESDAY, priority="C"), EventDay(day=WEDNESDAY, priority="B", light_days=3)],
)
def test_windows_on_a_b_or_c_events_day_are_refused(event: EventDay) -> None:
    # The usual week has a window on Wednesday.
    with pytest.raises(ValueError, match="no window"):
        inputs(events=(event,))


def test_a_b_or_c_events_day_with_no_window_or_an_empty_one_is_taken() -> None:
    event = EventDay(day=WEDNESDAY, priority="C")

    inputs(windows=closed(WEDNESDAY), events=(event,))
    inputs(windows={**closed(WEDNESDAY), WEDNESDAY: []}, events=(event,))


def test_windows_on_an_a_events_day_are_the_callers_and_taken() -> None:
    # An A event's day is not closed: the week of the A event plans none of its days
    # from that day on, which the outline's planned days say.
    inputs(events=(EventDay(day=WEDNESDAY, priority="A"),))


def test_the_events_reach_the_checks_of_the_week() -> None:
    # A C event on Wednesday: built and checked with it, the week passes every check
    # with the event among them (`built` checks it against the same context).
    given = inputs(windows=closed(WEDNESDAY), events=(EventDay(day=WEDNESDAY, priority="C"),))

    built(build_week(given), given)


@pytest.mark.parametrize(
    "far",
    [
        (EventDay(day=MONDAY - timedelta(days=9), priority="C"),),
        (EventDay(day=SUNDAY + timedelta(days=9), priority="B", light_days=5),),
        (
            EventDay(day=MONDAY - timedelta(days=20), priority="A"),
            EventDay(day=SUNDAY + timedelta(days=15), priority="B", light_days=3),
        ),
    ],
)
def test_events_far_from_the_week_change_nothing(far: tuple[EventDay, ...]) -> None:
    # A B event 9 days after Sunday has its fifth lighter day 4 days after it.
    assert build_week(inputs(events=far)) == build_week(inputs())


# --- the count of key sessions -------------------------------------------------------------


def keys_of(answer: object) -> list[date]:
    assert isinstance(answer, BuiltWeek), answer
    return [one.day for one in answer.week.sessions if one.key]


def hard_days(answer: object) -> set[date]:
    assert isinstance(answer, BuiltWeek), answer
    return {
        one.day
        for one in answer.week.sessions
        if time_in_zones(one.steps).moderate + time_in_zones(one.steps).high > 0
    }


def test_a_c_event_on_wednesday_gives_up_one_key_session() -> None:
    # The phase takes one to two key sessions; the C event stands for one, so one to
    # none are tried. Without it the week holds two, Monday and Wednesday.
    event = EventDay(day=WEDNESDAY, priority="C")
    given = inputs(windows=closed(WEDNESDAY), events=(event,))

    counts = weeks_by_count(given, target=480.0, judge_ramp=True, first=None)
    plain = weeks_by_count(inputs(), target=480.0, judge_ramp=True, first=None)

    assert not isinstance(counts, Refusal)
    assert not isinstance(plain, Refusal)
    assert [one.count for one in counts] == [1, 0]
    assert [one.count for one in plain] == [2, 1]
    assert keys_of(build_week(inputs())) == [MONDAY, WEDNESDAY]
    week = built(build_week(given), given)
    assert len(keys_of(week)) == 1
    # One hard day in a row and the event's day a hard day: neither Tuesday nor
    # Thursday holds a hard session, nor Wednesday any session.
    assert not hard_days(week) & {TUESDAY, THURSDAY}
    assert all(one.day != WEDNESDAY for one in week.week.sessions)


def test_events_never_lower_the_count_below_none() -> None:
    # Three C events stand for three key sessions, more than the most of two: only
    # none is tried, and the week is built with no key session.
    events = tuple(EventDay(day=one, priority="C") for one in (MONDAY, WEDNESDAY, THURSDAY))
    windows = {
        one: of_day for one, of_day in USUAL.items() if one not in (MONDAY, WEDNESDAY, THURSDAY)
    }
    given = inputs(windows=windows, events=events)

    counts = weeks_by_count(given, target=480.0, judge_ramp=True, first=None)

    assert not isinstance(counts, Refusal)
    assert [one.count for one in counts] == [0]
    assert keys_of(built(build_week(given), given)) == []
