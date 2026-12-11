"""What the plan does not plan yet, said from the server (step 17 of stage 3, part 1; the
athlete's picks 1, 2 and 5 of 2026-12-10): the later A events a plan's outline names
(`later_events`) and why a goal in force is not planned by the week Generate makes now
(`not_planned_yet`).

The athlete is the made-up reference cyclist of `tests.planner.test_store`, who practises
the bike alone, in São Paulo. On Wednesday 13 January 2027 (`NOW`) Generate makes the week
of Monday 18 January. Every row is made up.
"""

import uuid
from datetime import date

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Athlete
from app.planner.plan import Event
from app.planner.store import (
    WAITS_FOR_A_MARKER_GOAL,
    WAITS_FOR_AN_A_EVENT,
    later_events,
    not_planned_yet,
)
from tests.planner.test_store import EVENT_DAY, NOW, TODAY, a_ready_athlete
from tests.planner.test_store_events import an_event
from tests.planner.test_store_goal import a_marker_goal
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

TESTS = shipped_threshold_tests()

# Sundays after the A event of 28 March.
MAY_30 = date(2027, 5, 30)
AUGUST_29 = date(2027, 8, 29)


@pytest.fixture
def cyclist(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


def said(engine: Engine, athlete_id: uuid.UUID) -> dict[uuid.UUID, str]:
    with Session(engine) as session:
        return not_planned_yet(session, session.get_one(Athlete, athlete_id), TESTS, NOW)


def later(engine: Engine, athlete_id: uuid.UUID, after: date = EVENT_DAY) -> tuple[Event, ...]:
    with Session(engine) as session:
        return later_events(session, athlete_id, after, TODAY)


# --- not_planned_yet ----------------------------------------------------------------------


def test_with_no_goal_nothing_is_said(engine: Engine, cyclist: uuid.UUID) -> None:
    assert said(engine, cyclist) == {}


def test_an_a_event_after_the_plans_own_waits_for_it_and_the_plans_own_says_nothing(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        # Stored first, so the rule and not the table's order decides.
        second = an_event(session, athlete, MAY_30, "A", name="A later race")
        third = an_event(session, athlete, AUGUST_29, "A", name="The last race")
        an_event(session, athlete, EVENT_DAY, "A")

    assert said(engine, cyclist) == {second: WAITS_FOR_AN_A_EVENT, third: WAITS_FOR_AN_A_EVENT}


@pytest.mark.parametrize("priority", ["B", "C"])
def test_a_b_or_a_c_event_is_said_nothing_of_beside_an_a_event_or_alone(
    engine: Engine, cyclist: uuid.UUID, priority: str
) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, MAY_30, priority, light_days=3 if priority == "B" else None)
    assert said(engine, cyclist) == {}

    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), EVENT_DAY, "A")
    assert said(engine, cyclist) == {}


def test_an_a_event_in_force_before_the_week_generate_makes_is_said_nothing_of(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Friday 15 January has not passed on the 13th, but it is before the week of the 18th:
    # no plan of that week aims at it, and none before it waits for it either.
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, date(2027, 1, 15), "A", name="A race this week")
        an_event(session, athlete, EVENT_DAY, "A")

    assert said(engine, cyclist) == {}


def test_a_marker_goal_read_beside_an_a_event_says_nothing(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Before part 2 of step 17 it said it was not read beside an A event; now its test
    # week, that of 22 February, is before the event's week, and the plan reads it.
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), EVENT_DAY, "A")
        a_marker_goal(session, cyclist, date(2027, 2, 24))

    assert said(engine, cyclist) == {}


def test_a_marker_goal_whose_test_week_is_after_the_a_events_week_waits_for_it(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Ruling 9: its test week, that of 26 April, is after the event's week of 22 March.
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), EVENT_DAY, "A")
        goal = a_marker_goal(session, cyclist, date(2027, 4, 28))

    assert said(engine, cyclist) == {goal: WAITS_FOR_AN_A_EVENT}


def test_beside_an_a_event_a_marker_goal_not_chosen_waits_for_the_earlier_one(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Both before the event's week: the test week of 22 February is read, and the goal
    # whose test week is the event's own waits for it.
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), EVENT_DAY, "A")
        waiting = a_marker_goal(session, cyclist, date(2027, 3, 24))
        a_marker_goal(session, cyclist, date(2027, 2, 24))

    assert said(engine, cyclist) == {waiting: WAITS_FOR_A_MARKER_GOAL}


def test_a_marker_goal_of_a_sport_not_practiced_is_said_nothing_of(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    # Its `not_practiced` says it; beside an A event and alone.
    with Session(engine) as session, session.begin():
        a_marker_goal(session, cyclist, date(2027, 2, 24), marker="css")
    assert said(engine, cyclist) == {}

    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), EVENT_DAY, "A")
    assert said(engine, cyclist) == {}


def test_the_marker_goal_read_says_nothing_beside_a_b_event(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), date(2027, 2, 7), "C")
        a_marker_goal(session, cyclist, date(2027, 2, 24))

    assert said(engine, cyclist) == {}


def test_a_marker_goal_with_a_later_test_week_waits_for_the_one_read(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        # Stored first: the earlier test week, not the order stored, decides.
        waiting = a_marker_goal(session, cyclist, date(2027, 4, 25))
        a_marker_goal(session, cyclist, date(2027, 2, 24))

    assert said(engine, cyclist) == {waiting: WAITS_FOR_A_MARKER_GOAL}


def test_goals_set_aside_or_past_are_said_nothing_of(engine: Engine, cyclist: uuid.UUID) -> None:
    # An A event that passed on the 12th, another set aside after the plan's own, and a
    # marker goal set aside beside it: none of them is in force.
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, date(2027, 1, 12), "A", name="A passed race")
        an_event(session, athlete, EVENT_DAY, "A")
        an_event(session, athlete, MAY_30, "A", status="set_aside", name="A race set aside")
        a_marker_goal(session, cyclist, date(2027, 2, 24), status="set_aside")

    assert said(engine, cyclist) == {}


# --- later_events -------------------------------------------------------------------------


def test_with_no_later_a_event_none_is_named(engine: Engine, cyclist: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, cyclist), EVENT_DAY, "A")

    assert later(engine, cyclist) == ()


def test_the_later_a_events_are_named_earliest_first(engine: Engine, cyclist: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, AUGUST_29, "A", name="The last race")
        an_event(session, athlete, EVENT_DAY, "A")
        an_event(session, athlete, MAY_30, "A", name="A later race")

    assert later(engine, cyclist) == (
        Event(name="A later race", day=MAY_30),
        Event(name="The last race", day=AUGUST_29),
    )


def test_one_later_a_event_is_named(engine: Engine, cyclist: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, EVENT_DAY, "A")
        an_event(session, athlete, MAY_30, "A", name="A later race")

    assert later(engine, cyclist) == (Event(name="A later race", day=MAY_30),)


def test_a_later_b_or_c_event_and_one_set_aside_are_not_named(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, EVENT_DAY, "A")
        an_event(session, athlete, date(2027, 4, 25), "B", light_days=3, name="A B race")
        an_event(session, athlete, MAY_30, "C", name="A C race")
        an_event(session, athlete, AUGUST_29, "A", status="set_aside", name="Set aside")

    assert later(engine, cyclist) == ()


def test_a_later_a_event_whose_day_passed_is_not_named(engine: Engine, cyclist: uuid.UUID) -> None:
    # A plan made for the 10th of January: a later A event on the 12th has passed on the
    # 13th; one on the 13th itself has not.
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, date(2027, 1, 12), "A", name="A passed race")
        an_event(session, athlete, TODAY, "A", name="A race today")

    assert later(engine, cyclist, date(2027, 1, 10)) == (Event(name="A race today", day=TODAY),)


def test_an_a_event_on_the_plans_own_day_or_before_is_not_named(
    engine: Engine, cyclist: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, cyclist)
        an_event(session, athlete, date(2027, 2, 28), "A", name="An earlier race")
        an_event(session, athlete, EVENT_DAY, "A")

    assert later(engine, cyclist) == ()
