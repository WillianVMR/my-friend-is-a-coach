"""A generated week asked for the benchmark ride, made again (`RegenerateWeek`; step B4, part
2), and its thresholds applied: what the editing store reads of the ride for the week
builder (`_benchmark_rebuilt`) and what the commands then make of it.

The cyclist is `tests.planner.benchmark_plans`'s, her week the one Generate stores on
Wednesday 13 January 2027: Monday 18 to Sunday 24, the recovery week of her base phase,
with the ride on its Sunday at 07:00, on the 230 W of her series while her plan is on 250
W. Nothing here is stored by hand but a session's status: the week is Generate's own.
Every row is made up.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Athlete, Plan
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import (
    AddSession,
    ApplyThreshold,
    Command,
    DeleteSession,
    Held,
    Refusal,
    RegenerateWeek,
    ReplaceSession,
    SkipSession,
    apply,
)
from app.editing.store import WeekToEdit, apply_change, preview_change, read_week
from app.methodology.benchmark_rides import LoadedBenchmarks, shipped
from app.planner import benchmarks
from app.planner.store import benchmark_left_out_of, generated_week, session_values
from app.publishing.events import event_for, sent_hash
from tests.planner.benchmark_plans import (
    A_WEEK_LATER,
    RIDE_DAY,
    RIDE_START,
    SERIES_FTP,
    a_series,
    another_ride,
    end_the_series,
    with_a_series,
)
from tests.planner.test_store import (
    INSTALLED,
    MONDAY,
    NOW,
    a_threshold,
    an_event,
    generated,
)
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

RIDE = shipped().ride
ASKED = (RIDE, SERIES_FTP)
RIDE_ID = "benchmark_ride"
# Wednesday the 20th at 12:00 in São Paulo: the week under way, Monday and Tuesday gone by.
WEDNESDAY_NOON = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    """The cyclist with her series running and her recovery week generated."""
    found = with_a_series(engine)
    generated(engine, found)
    return found


def read(
    engine: Engine,
    athlete_id: uuid.UUID,
    *,
    now: datetime = NOW,
    loaded: LoadedBenchmarks | None = None,
) -> WeekToEdit:
    with Session(engine, expire_on_commit=False) as session:
        return read_week(
            session,
            session.get_one(Athlete, athlete_id),
            INSTALLED,
            shipped_threshold_tests(),
            now,
            MONDAY,
            benchmarks=loaded,
        )


def rows_of(engine: Engine, athlete_id: uuid.UUID) -> list[PlannedSessionRow]:
    """Every stored session of the week, deleted ones included, by day and start."""
    return sorted(read(engine, athlete_id).rows, key=lambda one: (one.local_date, one.start_time))


def the_ride(engine: Engine, athlete_id: uuid.UUID) -> PlannedSessionRow:
    [found] = [one for one in rows_of(engine, athlete_id) if one.template_id == RIDE_ID]
    return found


def set_on(engine: Engine, session_id: uuid.UUID, **values: object) -> None:
    with Session(engine) as session, session.begin():
        found = session.get_one(PlannedSessionRow, session_id)
        for name, value in values.items():
            setattr(found, name, value)


def made_again(found: WeekToEdit) -> tuple[Held, ...]:
    after = apply(found.held, [RegenerateWeek()], found.editing)
    assert not isinstance(after, Refusal), after
    return after


def standing_rides(after: Sequence[Held]) -> list[Held]:
    return [one for one in after if one.status == "planned" and one.session.template_id == RIDE_ID]


def changed(
    engine: Engine, athlete_id: uuid.UUID, commands: list[Command], *, now: datetime = NOW
) -> None:
    """Preview and apply the commands through the store, as the routes do, with the
    installed benchmark rides handed."""
    tests = shipped_threshold_tests()
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        token = preview_change(
            session, athlete, INSTALLED, tests, now, MONDAY, commands, benchmarks=shipped()
        ).token
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        apply_change(
            session, athlete, INSTALLED, tests, now, MONDAY, commands, token, benchmarks=shipped()
        )


# --- what the rebuild reads -------------------------------------------------------------------


def test_the_rebuild_is_asked_for_the_ride_the_plan_was_asked_for(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    found = read(engine, athlete_id)

    assert found.editing.rebuild is not None
    assert found.editing.rebuild.benchmark == ASKED
    # Read without the installed rides, as the coach and the engine read the week: the
    # same week to make again, on the file that ships, and no benchmark to add by hand.
    assert found.editing.benchmark is None
    handed = read(engine, athlete_id, loaded=shipped())
    assert handed.editing.rebuild == found.editing.rebuild
    assert handed.editing.benchmark == ASKED


def test_a_plan_asked_for_none_is_made_again_with_none(engine: Engine) -> None:
    # Her event a week later: the week of the 18th is a build week, her series running.
    athlete_id = with_a_series(engine, event_day=A_WEEK_LATER)
    generated(engine, athlete_id)

    found = read(engine, athlete_id, loaded=shipped())

    assert found.editing.rebuild is not None
    assert found.editing.rebuild.benchmark is None
    # The ride can still be added by hand.
    assert found.editing.benchmark == ASKED


def test_the_series_is_not_read_again(engine: Engine, athlete_id: uuid.UUID) -> None:
    # Ended, then started anew on the 250 W in force today: the copy binds the rebuild.
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        end_the_series(session, athlete)
    ended = read(engine, athlete_id, loaded=shipped())
    assert ended.editing.rebuild is not None
    assert ended.editing.rebuild.benchmark == ASKED
    assert ended.editing.benchmark is None

    with Session(engine) as session, session.begin():
        a_series(session, session.get_one(Athlete, athlete_id), day=date(2027, 1, 13))
    anew = read(engine, athlete_id, loaded=shipped())
    assert anew.editing.rebuild is not None
    assert anew.editing.rebuild.benchmark == ASKED
    assert anew.editing.benchmark == (RIDE, 250)


def test_a_ride_whose_numbers_changed_since_is_not_planned_again(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    set_on(engine, the_ride(engine, athlete_id).id, status="deleted")

    found = read(engine, athlete_id, loaded=another_ride())

    assert found.editing.rebuild is not None
    assert found.editing.rebuild.benchmark is None
    assert not standing_rides(made_again(found))


def test_an_event_added_to_the_week_since_takes_the_ride_out_of_the_rebuild(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    set_on(engine, the_ride(engine, athlete_id).id, status="deleted")
    with Session(engine) as session, session.begin():
        an_event(
            session,
            session.get_one(Athlete, athlete_id),
            date(2027, 1, 23),
            priority="C",
            name="Another made-up race",
        )

    found = read(engine, athlete_id)

    assert found.editing.rebuild is not None
    assert [one.day for one in found.editing.rebuild.events if one.priority == "C"] == [
        date(2027, 1, 23)
    ]
    assert found.editing.rebuild.benchmark is None


# --- the three cases --------------------------------------------------------------------------


def test_a_standing_ride_is_kept_and_no_second_is_planned(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    ride = the_ride(engine, athlete_id)
    assert (ride.locked, ride.status) == (False, "planned")
    # Another session of the week deleted, so that the week made again differs.
    other = next(one for one in rows_of(engine, athlete_id) if one.template_id != RIDE_ID)
    set_on(engine, other.id, status="deleted")
    found = read(engine, athlete_id)
    assert found.editing.rebuild is not None
    assert found.editing.rebuild.benchmark == ASKED

    after = made_again(found)

    [kept] = standing_rides(after)
    assert kept.id == ride.id
    assert (kept.session.day, kept.session.start, kept.locked, kept.origin) == (
        RIDE_DAY,
        RIDE_START,
        False,
        "engine",
    )


def test_a_standing_ride_on_a_day_gone_by_is_kept_too(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    # Moved by hand to the Monday, then read on the Wednesday of the week.
    ride = the_ride(engine, athlete_id)
    set_on(engine, ride.id, local_date=MONDAY, origin="manual", locked=True)

    after = made_again(read(engine, athlete_id, now=WEDNESDAY_NOON))

    assert [one.id for one in standing_rides(after)] == [ride.id]


def test_a_deleted_ride_is_planned_again_on_the_series_ftp(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    ride = the_ride(engine, athlete_id)
    before = session_values([ride])[0]
    set_on(engine, ride.id, status="deleted")
    found = read(engine, athlete_id)
    assert found.editing.rebuild is not None
    assert found.editing.rebuild.benchmark == ASKED

    after = made_again(found)

    [again] = standing_rides(after)
    # A session of its own, the engine's, not locked, named as the ride is.
    assert (again.id, again.origin, again.locked, again.title) == (
        None,
        "engine",
        False,
        "Benchmark ride",
    )
    # The very ride Generate planned: on the 230 W of the series, on the Sunday.
    assert again.session == before
    assert again.session.snapshot.ftp == 230.0
    assert benchmarks.held([one.session for one in after if one.status == "planned"])


def test_a_ride_replaced_by_hand_is_planned_again(engine: Engine, athlete_id: uuid.UUID) -> None:
    ride = the_ride(engine, athlete_id)
    changed(engine, athlete_id, [ReplaceSession(ride.id, "bike_endurance_trainer", None)])
    # Unlocked, so that the week made again may take its place.
    set_on(engine, ride.id, locked=False)
    found = read(engine, athlete_id)
    assert not [one for one in found.rows if one.template_id == RIDE_ID]

    after = made_again(found)

    assert [one.id for one in standing_rides(after)] == [None]


def test_a_skipped_ride_is_not_planned_again(engine: Engine, athlete_id: uuid.UUID) -> None:
    ride = the_ride(engine, athlete_id)
    changed(engine, athlete_id, [SkipSession(ride.id)])

    found = read(engine, athlete_id)

    assert found.editing.rebuild is not None
    assert found.editing.rebuild.benchmark is None
    after = made_again(found)
    assert not standing_rides(after)
    # The skipped ride stays as it is, skipped.
    assert [(one.id, one.status) for one in after if one.session.template_id == RIDE_ID] == [
        (ride.id, "skipped")
    ]


# --- through the store ------------------------------------------------------------------------


def test_a_deleted_ride_made_again_is_stored_and_the_week_says_nothing_left_out(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    ride = the_ride(engine, athlete_id)
    changed(engine, athlete_id, [DeleteSession(ride.id)])
    assert not [
        one
        for one in rows_of(engine, athlete_id)
        if one.template_id == RIDE_ID and one.status == "planned"
    ]

    changed(engine, athlete_id, [RegenerateWeek()])

    rides = [one for one in rows_of(engine, athlete_id) if one.template_id == RIDE_ID]
    assert sorted((one.status, one.origin, one.locked) for one in rides) == [
        ("deleted", "engine", False),
        ("planned", "engine", False),
    ]
    [again] = [one for one in rides if one.status == "planned"]
    assert (again.local_date, again.start_time, again.title) == (
        RIDE_DAY,
        RIDE_START,
        "Benchmark ride",
    )
    assert again.id != ride.id
    with Session(engine) as session:
        plan = session.get_one(Plan, read(engine, athlete_id).plan.id)
        week = generated_week(session, plan)
        # The week is the athlete's once edited: nothing is said of a ride left out.
        assert week.edited
        assert not benchmark_left_out_of(week)


def test_thresholds_applied_leave_the_ride_on_the_watts_of_its_series(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    ride = the_ride(engine, athlete_id)
    steps = ride.steps
    with Session(engine) as session, session.begin():
        a_threshold(session, session.get_one(Athlete, athlete_id), "ftp", 270.0, date(2027, 1, 10))
    found = read(engine, athlete_id, loaded=shipped())
    assert found.editing.thresholds is not None
    assert (found.editing.snapshot.ftp, found.editing.thresholds.ftp) == (250.0, 270.0)

    changed(engine, athlete_id, [ApplyThreshold()])

    after = {one.id: one for one in rows_of(engine, athlete_id)}
    # The ride as Generate planned it, byte for byte: its steady part at 161 W.
    assert after[ride.id].steps == steps
    assert (after[ride.id].origin, after[ride.id].locked) == ("engine", False)
    values = session_values([after[ride.id]])[0]
    assert values.snapshot.ftp == 230.0
    # Every other ride of the week is on the 270 W now.
    others = session_values([one for one in after.values() if one.id != ride.id])
    assert others
    assert {one.snapshot.ftp for one in others} == {270.0}


# --- the ride the builder planned beside one added by hand ------------------------------------


def test_the_ride_generate_planned_is_the_ride_added_by_hand_and_is_published_as_it_is(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    planned = the_ride(engine, athlete_id)
    built = session_values([planned])[0]
    # What the planner makes of the ride, on the week's thresholds with her series' FTP.
    found = read(engine, athlete_id, loaded=shipped())
    assert built == benchmarks.ride_of(
        ASKED, found.editing.snapshot, day=RIDE_DAY, start=RIDE_START
    )

    # Removed, then added by hand on the same day at the same start, her series running.
    set_on(engine, planned.id, status="deleted")
    found = read(engine, athlete_id, loaded=shipped())
    after = apply(
        found.held, [AddSession(RIDE_DAY, RIDE_START, RIDE_ID, None, None)], found.editing
    )
    assert not isinstance(after, Refusal), after
    [by_hand] = standing_rides(after)

    assert (by_hand.id, by_hand.origin, by_hand.locked) == (None, "manual", True)
    assert by_hand.session == built
    assert by_hand.title == planned.title == "Benchmark ride"
    # One event for both: the publisher reads a session and its title, never who made it.
    session_id = uuid.uuid4()
    sent = event_for(session_id, planned.title, built)
    assert sent is not None
    other = event_for(session_id, by_hand.title, by_hand.session)
    assert other is not None
    assert sent == other
    assert sent_hash(sent) == sent_hash(other)
    assert (sent.type, sent.indoor, sent.name) == ("Ride", True, "Benchmark ride")
    # Its text says the watts of the series, 70% of 230 W for the hour.
    assert "161" in sent.description
