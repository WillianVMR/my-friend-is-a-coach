"""The events a plan reads from the tables, by their day (step 15 of stage 3, part 2).

Every row here is made up: the athlete, the thresholds, the windows, the events.
The athlete is the reference cyclist of `tests.planner.reference` (spec 11.3),
ready to generate, as `tests.planner.test_store` makes her.
"""

import uuid
from datetime import date

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete.week import week_of
from app.db.models import Athlete, Goal
from app.planner.model import EventDay
from app.planner.plan import Event
from app.planner.store import event_and_closed, events_near
from tests.planner.test_store import (
    EVENT_DAY,
    MONDAY,
    TODAY,
    a_ready_athlete,
    inputs_of,
)

pytestmark = pytest.mark.db


def an_event(
    session: Session,
    athlete: Athlete,
    day: date,
    priority: str,
    *,
    light_days: int | None = None,
    status: str = "active",
    name: str = "A made-up race",
) -> uuid.UUID:
    """A made-up cycling event of 100 km on `day`."""
    goal = Goal(
        athlete_id=athlete.id,
        type="event",
        name=name,
        discipline="cycling",
        sports=["bike"],
        event_date=day,
        distance_m=100_000,
        priority=priority,
        light_days=light_days,
        status=status,
    )
    session.add(goal)
    session.flush()
    return goal.id


# --- the reader -----------------------------------------------------------------------------


def test_the_events_of_a_span_are_read_by_their_day_in_day_order(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        # Written latest first, so the order read is the reader's.
        an_event(session, athlete, date(2027, 2, 7), "B", light_days=5)
        an_event(session, athlete, date(2027, 1, 31), "B")
        an_event(session, athlete, date(2027, 1, 23), "A")
        # A C event whose day has passed (today is 13 January) is still read.
        an_event(session, athlete, date(2027, 1, 10), "C")
        athlete_id = athlete.id

    with Session(engine) as session:
        found = events_near(session, athlete_id, date(2027, 1, 4), date(2027, 2, 7))

    assert found == (
        EventDay(day=date(2027, 1, 10), priority="C"),
        EventDay(day=date(2027, 1, 23), priority="A"),
        # A B event stored with no lighter days has the default, 3.
        EventDay(day=date(2027, 1, 31), priority="B", light_days=3),
        EventDay(day=date(2027, 2, 7), priority="B", light_days=5),
    )


def test_an_event_set_aside_or_outside_the_span_is_not_read(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, date(2027, 1, 20), "B", status="set_aside")
        # The day before the first and the day after the last.
        an_event(session, athlete, date(2027, 1, 3), "C")
        an_event(session, athlete, date(2027, 2, 8), "C")
        # On the first day and on the last: both read.
        an_event(session, athlete, date(2027, 1, 4), "C")
        an_event(session, athlete, date(2027, 2, 7), "C")
        athlete_id = athlete.id

    with Session(engine) as session:
        found = events_near(session, athlete_id, date(2027, 1, 4), date(2027, 2, 7))

    assert found == (
        EventDay(day=date(2027, 1, 4), priority="C"),
        EventDay(day=date(2027, 2, 7), priority="C"),
    )


def test_another_athletes_events_are_not_read(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        other = a_ready_athlete(session)
        an_event(session, other, date(2027, 1, 20), "C")
        athlete_id = athlete.id

    with Session(engine) as session:
        assert events_near(session, athlete_id, date(2027, 1, 4), date(2027, 2, 7)) == ()


# --- the closed days ------------------------------------------------------------------------


def test_a_passed_b_or_c_events_day_in_the_week_is_closed(engine: Engine) -> None:
    # Today is Wednesday 13 January; the week of 11 January is under way.
    this_week = date(2027, 1, 11)
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, date(2027, 1, 12), "C")
        an_event(session, athlete, date(2027, 1, 16), "B", light_days=4)
        athlete_id = athlete.id

    with Session(engine) as session:
        event, closed = event_and_closed(session, athlete_id, TODAY, week_of(this_week))

    assert event is None
    assert closed == frozenset({date(2027, 1, 12), date(2027, 1, 16)})


def test_an_event_set_aside_closes_no_day(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, date(2027, 1, 20), "C", status="set_aside")
        athlete_id = athlete.id

    with Session(engine) as session:
        assert event_and_closed(session, athlete_id, TODAY, week_of(MONDAY)) == (
            None,
            frozenset(),
        )


# --- what Generate reads --------------------------------------------------------------------


def test_a_base_plan_reads_the_events_of_its_eight_weeks_and_one_either_side(
    engine: Engine,
) -> None:
    # The week of 18 January: eight weeks end on Sunday 14 March, so from Monday 11
    # January to Sunday 21 March.
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, date(2027, 1, 10), "C")
        # Passed today (13 January), and read.
        an_event(session, athlete, date(2027, 1, 11), "C")
        an_event(session, athlete, date(2027, 3, 21), "B", light_days=4)
        an_event(session, athlete, date(2027, 3, 22), "C")
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id)

    assert inputs.event is None
    assert inputs.events == (
        EventDay(day=date(2027, 1, 11), priority="C"),
        EventDay(day=date(2027, 3, 21), priority="B", light_days=4),
    )


def test_a_plan_for_an_a_event_reads_up_to_the_sunday_after_its_week_its_own_among_them(
    engine: Engine,
) -> None:
    # The A event on Sunday 28 March: up to Sunday 4 April. One event in force is the
    # application's rule, not the table's: here the earliest in force is the A event.
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, EVENT_DAY, "A")
        an_event(session, athlete, date(2027, 4, 1), "B")
        an_event(session, athlete, date(2027, 4, 5), "C")
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id)

    assert inputs.event == Event(name="A made-up race", day=EVENT_DAY)
    assert inputs.events == (
        EventDay(day=EVENT_DAY, priority="A"),
        EventDay(day=date(2027, 4, 1), priority="B", light_days=3),
    )
