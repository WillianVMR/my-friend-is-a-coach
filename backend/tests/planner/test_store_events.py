"""The events a plan reads from the tables, by their day (step 15 of stage 3, part 2).

Every row here is made up: the athlete, the thresholds, the windows, the events.
The athlete is the reference cyclist of `tests.planner.reference` (spec 11.3),
ready to generate, as `tests.planner.test_store` makes her.
"""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.athlete.inputs import Refused
from app.athlete.week import week_of
from app.db.models import Athlete, Goal, Plan
from app.planner.model import EventDay, PlannedWeek
from app.planner.plan import Event
from app.planner.store import (
    ALREADY_PLANNED,
    event_and_closed,
    events_near,
    generated_weeks,
    session_values,
)
from app.planner.stored import parameters
from app.planner.zones import time_in_zones
from app.validation.week import WeekContext, easy_least, validate_week
from tests.planner import reference
from tests.planner.test_store import (
    EVENT_DAY,
    MONDAY,
    NEXT_MONDAY,
    TODAY,
    a_day,
    a_ready_athlete,
    generated,
    inputs_of,
    made_from,
    synced,
)

pytestmark = pytest.mark.db

WEDNESDAY = date(2027, 1, 20)
SATURDAY = date(2027, 1, 23)
SUNDAY = date(2027, 1, 24)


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
    # The A event on Sunday 28 March: up to Sunday 4 April. A B and a C event after it
    # stand in force beside it (step 17 of stage 3, part 1); the plan aims at the A event.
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


# --- the plan's A event in a season (step 17 of stage 3, part 1) ---------------------------

LATER_EVENT_DAY = date(2027, 5, 30)  # A Sunday, nine weeks after the A event of 28 March.


def test_of_two_a_events_the_plan_aims_at_the_nearer_and_its_outline_ends_with_it(
    engine: Engine,
) -> None:
    # Stored the later first, so the order read is the rule's, not the table's.
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, LATER_EVENT_DAY, "A", name="A later race")
        an_event(session, athlete, EVENT_DAY, "A")
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id)

    assert inputs.event == Event(name="A made-up race", day=EVENT_DAY)
    # Read up to the Sunday after the event's week, 4 April: the later one is not near.
    assert inputs.events == (EventDay(day=EVENT_DAY, priority="A"),)
    plan = made_from(inputs)
    assert plan.outline.weeks[-1].week == week_of(EVENT_DAY)
    assert plan.outline.weeks[0].week == week_of(MONDAY)


def test_the_week_after_the_first_a_event_aims_at_the_second(engine: Engine) -> None:
    # On Wednesday 31 March, after a sync that day, Generate makes the week of 5 April:
    # the A event of 28 March is before its Monday, so the plan aims at 30 May.
    later = datetime(2027, 3, 31, 15, 0, tzinfo=UTC)
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, EVENT_DAY, "A")
        an_event(session, athlete, LATER_EVENT_DAY, "A", name="A later race")
        synced(session, athlete, later)
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id, later)

    assert inputs.week == week_of(date(2027, 4, 5))
    assert inputs.event == Event(name="A later race", day=LATER_EVENT_DAY)
    # Read from Monday 29 March: the first A event, on the Sunday before, is not read.
    assert inputs.events == (EventDay(day=LATER_EVENT_DAY, priority="A"),)
    assert made_from(inputs).outline.weeks[-1].week == week_of(LATER_EVENT_DAY)


def test_a_b_and_a_c_event_beside_the_a_event_are_read_as_the_reference_triathletes(
    engine: Engine,
) -> None:
    # The eighth reference athlete's events (`reference.TRIATHLON_EVENTS`): a C event on
    # Sunday 7 February and a B event with 3 lighter days on Saturday 6 March, before the
    # A event of 28 March, all three in force at once.
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, EVENT_DAY, "A")
        an_event(session, athlete, reference.C_EVENT_DAY, "C", name="A made-up C race")
        an_event(
            session,
            athlete,
            reference.B_EVENT_DAY,
            "B",
            light_days=reference.B_LIGHT_DAYS,
            name="A made-up B race",
        )
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id)

    assert inputs.event == Event(name="A made-up race", day=EVENT_DAY)
    assert inputs.events == (*reference.TRIATHLON_EVENTS, EventDay(day=EVENT_DAY, priority="A"))


def test_an_a_event_whose_day_passed_in_the_plans_week_is_still_its_event(
    engine: Engine,
) -> None:
    # Today is Wednesday 13 January; an A event on Tuesday the 12th, in the week of the
    # 11th, has passed. Read by its day (ruling 5), it is that week's plan's event; before
    # step 17 it was read among the goals in force today, and counted as none. For the
    # week of the 18th it is before the Monday, so none.
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, date(2027, 1, 12), "A")
        athlete_id = athlete.id

    with Session(engine) as session:
        this_week = event_and_closed(session, athlete_id, TODAY, week_of(date(2027, 1, 11)))
        next_week = event_and_closed(session, athlete_id, TODAY, week_of(MONDAY))

    assert this_week == (Event(name="A made-up race", day=date(2027, 1, 12)), frozenset())
    assert next_week == (None, frozenset())


def test_an_a_event_set_aside_is_not_the_plans_and_the_next_one_is(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, EVENT_DAY, "A", status="set_aside")
        an_event(session, athlete, LATER_EVENT_DAY, "A", name="A later race")
        athlete_id = athlete.id

    assert inputs_of(engine, athlete_id).event == Event(name="A later race", day=LATER_EVENT_DAY)


def test_a_b_event_before_the_a_event_is_never_the_plans_event(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_ready_athlete(session)
        an_event(session, athlete, date(2027, 1, 20), "B")
        an_event(session, athlete, EVENT_DAY, "A")
        athlete_id = athlete.id

    with Session(engine) as session:
        event, closed = event_and_closed(session, athlete_id, TODAY, week_of(MONDAY))

    assert event == Event(name="A made-up race", day=EVENT_DAY)
    assert closed == frozenset({date(2027, 1, 20)})


# --- Generate -------------------------------------------------------------------------------


def stored_week(engine: Engine, athlete_id: uuid.UUID, monday: date = MONDAY) -> Any:
    """The newest plan of the week from `monday`, its copy and its sessions as values."""
    with Session(engine) as session:
        (week,) = generated_weeks(session, athlete_id, monday, monday)
        return week.plan.id, dict(week.plan.parameters), session_values(week.rows)


def a_trained_athlete(session: Session) -> Athlete:
    """The ready cyclist with no event and a made-up bike series to today, Wednesday 13
    January, heavy enough that her week of the 18th holds two key sessions, the most of
    a base week of the Polarized file."""
    athlete = a_ready_athlete(session)
    for day, load in (
        (date(2026, 12, 22), 150.0),
        (date(2026, 12, 26), 300.0),
        (date(2026, 12, 29), 165.0),
        (date(2027, 1, 2), 360.0),
        (date(2027, 1, 5), 150.0),
        (date(2027, 1, 9), 345.0),
        (date(2027, 1, 12), 135.0),
    ):
        a_day(session, athlete, day, load)
    a_day(session, athlete, TODAY, 90.0, fitness=67.5)
    return athlete


def fill_least(template_id: str) -> int:
    """The least the week builder gives a slot of a fill template of the Polarized file's
    base phase (`easy_least`)."""
    (template,) = [
        one
        for one in reference.polarized().phase("base").fill_sessions.templates
        if one.id == template_id
    ]
    return easy_least(template)


def plans_stored(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(Plan)) or 0


def test_a_c_event_in_the_week_closes_its_day_and_stands_for_a_key_session(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        plain = a_trained_athlete(session).id
        athlete = a_trained_athlete(session)
        an_event(session, athlete, WEDNESDAY, "C")
        athlete_id = athlete.id
    generated(engine, plain)

    plan_id = generated(engine, athlete_id)

    _, _, without = stored_week(engine, plain)
    _, copy, sessions = stored_week(engine, athlete_id)
    assert [one.day for one in without if one.key] == [date(2027, 1, 19), date(2027, 1, 21)]
    assert not [one for one in sessions if one.day == WEDNESDAY]
    assert sum(one.key for one in sessions) == 1
    assert copy["events"] == [["2027-01-20", "C", 0]]
    assert copy["windows"]["2027-01-20"] == []
    # The same request again stores nothing more and answers the same plan.
    stored = plans_stored(engine)
    assert generated(engine, athlete_id) == plan_id
    assert plans_stored(engine) == stored


def test_the_lighter_days_before_a_b_event_the_week_after_are_in_the_generated_week(
    engine: Engine,
) -> None:
    # A B event on Tuesday 26 January with the default three lighter days: Saturday 23,
    # Sunday 24 and Monday 25 January.
    with Session(engine) as session, session.begin():
        athlete = a_trained_athlete(session)
        an_event(session, athlete, date(2027, 1, 26), "B")
        athlete_id = athlete.id

    generated(engine, athlete_id)

    _, copy, sessions = stored_week(engine, athlete_id)
    weekend = [one for one in sessions if one.day in (SATURDAY, SUNDAY)]
    assert weekend
    assert not [one for one in weekend if one.key]
    assert all(one.seconds == fill_least(one.template_id) for one in weekend)
    # The long ride is never on a lighter day.
    assert all(one.reason != "long" for one in weekend)
    # Its day is outside the week, and the copy holds it.
    assert copy["events"] == [["2027-01-26", "B", 3]]


def test_a_passed_c_event_on_the_sunday_before_is_a_hard_day_for_the_next_week(
    engine: Engine,
) -> None:
    # On Monday 25 January Generate makes that week; the C event of Sunday 24 has passed.
    monday_after = datetime(2027, 1, 25, 15, 0, tzinfo=UTC)
    sunday = date(2027, 1, 24)
    with Session(engine) as session, session.begin():
        athlete = a_trained_athlete(session)
        an_event(session, athlete, sunday, "C")
        synced(session, athlete, monday_after)
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id, monday_after)
    plan_id = generated(engine, athlete_id, monday_after, week_start=NEXT_MONDAY)

    assert inputs.events == (EventDay(day=sunday, priority="C"),)
    with Session(engine) as session:
        (week,) = generated_weeks(session, athlete_id, NEXT_MONDAY, NEXT_MONDAY)
        assert week.plan.id == plan_id
        sessions = session_values(week.rows)
        assert week.plan.parameters["events"] == [["2027-01-24", "C", 0]]
    # The file allows one hard day in a row: the Monday after the event holds no hard
    # session (the reference template has no window on Monday, her rest day, too).
    on_monday = [time_in_zones(one.steps) for one in sessions if one.day == NEXT_MONDAY]
    assert not [one for one in on_monday if one.moderate or one.high]
    context = WeekContext(
        methodology=reference.polarized(),
        windows=inputs.windows,
        limits=inputs.limits,
        fitness_before=inputs.fitness,
        events=inputs.events,
    )
    hard = [
        one
        for one in validate_week(PlannedWeek(week_of(NEXT_MONDAY), "base", sessions), context)
        if one.invariant == "W-HARDROW"
    ]
    assert hard == []


def test_an_event_set_aside_is_not_read_by_generate(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_trained_athlete(session)
        an_event(session, athlete, WEDNESDAY, "C", status="set_aside")
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id)
    generated(engine, athlete_id)

    assert inputs.events == ()
    _, copy, sessions = stored_week(engine, athlete_id)
    assert "events" not in copy
    assert [one for one in sessions if one.day == WEDNESDAY]


def test_a_b_events_lighter_days_changed_make_generate_store_a_new_plan(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = a_trained_athlete(session)
        goal_id = an_event(session, athlete, date(2027, 1, 26), "B")
        athlete_id = athlete.id
    first = generated(engine, athlete_id)
    with Session(engine) as session, session.begin():
        session.get_one(Goal, goal_id).light_days = 5

    # The week is planned and not begun: Generate again refuses without replace.
    with pytest.raises(Refused) as caught:
        generated(engine, athlete_id)
    assert caught.value.sentence == ALREADY_PLANNED
    second = generated(engine, athlete_id, replace=True)

    assert second != first
    _, copy, _ = stored_week(engine, athlete_id)
    assert copy["events"] == [["2027-01-26", "B", 5]]


def test_a_plan_with_no_event_near_writes_no_events_and_its_copy_as_before(
    engine: Engine,
) -> None:
    # Far events: the day before the Monday before the week, and a day after the Sunday
    # after its eight weeks (Sunday 21 March).
    with Session(engine) as session, session.begin():
        athlete = a_trained_athlete(session)
        an_event(session, athlete, date(2027, 1, 10), "C")
        an_event(session, athlete, date(2027, 3, 22), "B")
        athlete_id = athlete.id

    inputs = inputs_of(engine, athlete_id)
    generated(engine, athlete_id)

    _, copy, _ = stored_week(engine, athlete_id)
    assert inputs.events == ()
    assert "events" not in copy
    # What the weekly rules changed is written beside the copy since step 7 of stage 4,
    # and not compared: here nothing acted.
    assert copy == parameters(made_from(replace(inputs, events=()))) | {"rules_changed": []}
