"""What the FTP estimate stands on, read from the stored curves (spec 8.2).

Every ride and value here is made up.
"""

import itertools
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION, POWER_CURVE
from app.athlete.curve import BestEffort, windows
from app.athlete.ftp import Evidence, Ride, evidence
from app.db.models import Activity, ActivityCurve, Athlete

pytestmark = pytest.mark.db

TODAY = date(2026, 12, 1)
FETCHED = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)

# Intervals.icu's ids, unique within an athlete.
NUMBERS = itertools.count(1)


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
    return athlete


def add(
    session: Session,
    athlete: Athlete,
    *,
    days_ago: int,
    curve: dict[int, float] | None = None,
    sport: str = "bike",
    streams: str = "computed",
    hour: int = 10,
    **values: Any,
) -> uuid.UUID:
    """An activity `days_ago` days before TODAY, with its stored power curve if it has one.

    `streams` is where it stands: "computed" (streams read, numbers of the
    current formulas), "to_fetch" (streams still to read) or "refused" (streams
    Intervals.icu refused). It starts at `hour` in UTC. `values` sets any other
    column. Answers with our id of the activity.
    """
    day = TODAY - timedelta(days=days_ago)
    states: dict[str, dict[str, Any]] = {
        "computed": {"streams_fetched_at": FETCHED, "model_version": MODEL_VERSION},
        "to_fetch": {"streams_fetched_at": None, "model_version": None},
        "refused": {"streams_fetched_at": None, "model_version": None, "streams_error": "HTTP 404"},
    }
    state = states[streams]
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id=f"i{next(NUMBERS)}",
        sport=sport,
        type="VirtualRide" if sport == "bike" else "Run",
        start_time=datetime(day.year, day.month, day.day, hour, 0, tzinfo=UTC),
        local_date=day,
        raw={},
        **(state | values),
    )
    session.add(activity)
    session.flush()
    if curve is not None:
        session.add(
            ActivityCurve(
                activity_id=activity.id,
                kind=POWER_CURVE,
                durations=list(curve),
                best_values=list(curve.values()),
            )
        )
    return activity.id


def read(engine: Engine, athlete: Athlete, today: date = TODAY) -> Evidence:
    with Session(engine) as session:
        return evidence(session, athlete.id, today)


def days_ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def test_with_no_rides_there_is_nothing_but_the_period_is_still_given(
    engine: Engine, athlete: Athlete
) -> None:
    assert read(engine, athlete) == Evidence(
        first_day=date(2026, 9, 3),
        last_day=TODAY,
        efforts=(),
        rides=0,
        waiting=0,
        estimate_ride=None,
    )


@pytest.mark.parametrize("today", [TODAY, date(2026, 3, 1), date(2028, 2, 29)])
def test_the_period_is_the_last_90_days_as_the_statistics_screen_has_them(
    engine: Engine, athlete: Athlete, today: date
) -> None:
    found = read(engine, athlete, today)
    last_90_days = windows(today)[0]

    assert (found.first_day, found.last_day) == (last_90_days.first_day, last_90_days.last_day)


def test_a_ride_89_days_ago_is_in_the_period_and_one_90_days_ago_or_after_today_is_not(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add(session, athlete, days_ago=89, curve={1200: 250.0})
        add(session, athlete, days_ago=90, curve={1200: 300.0})
        add(session, athlete, days_ago=-1, curve={1200: 320.0})

    found = read(engine, athlete)

    assert found.efforts == (BestEffort(seconds=1200, watts=250.0, day=days_ago(89)),)
    assert found.rides == 1


def test_a_copy_set_aside_and_a_deleted_activity_are_left_out(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add(session, athlete, days_ago=5, curve={1200: 240.0})
        add(session, athlete, days_ago=5, curve={1200: 300.0}, is_canonical=False)
        add(session, athlete, days_ago=6, curve={1200: 310.0}, deleted_at=FETCHED)
        # Neither waits either, whatever is left to do for them.
        add(session, athlete, days_ago=7, streams="to_fetch", is_canonical=False)
        add(session, athlete, days_ago=8, streams="to_fetch", deleted_at=FETCHED)

    found = read(engine, athlete)

    assert found.efforts == (BestEffort(seconds=1200, watts=240.0, day=days_ago(5)),)
    assert (found.rides, found.waiting) == (1, 0)


def test_a_ride_with_numbers_of_older_formulas_is_left_out_and_waits(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add(session, athlete, days_ago=3, curve={1200: 260.0})
        add(session, athlete, days_ago=4, curve={1200: 300.0}, model_version=MODEL_VERSION - 1)

    found = read(engine, athlete)

    assert found.efforts == (BestEffort(seconds=1200, watts=260.0, day=days_ago(3)),)
    assert (found.rides, found.waiting) == (1, 1)


def test_only_rides_of_the_period_whose_streams_are_still_to_fetch_wait(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add(session, athlete, days_ago=2, streams="to_fetch")
        # Intervals.icu refused its streams: nothing will come of waiting.
        add(session, athlete, days_ago=2, streams="refused")
        # Only rides make a curve.
        add(session, athlete, days_ago=2, streams="to_fetch", sport="run")
        # Outside the period, either side.
        add(session, athlete, days_ago=90, streams="to_fetch")
        add(session, athlete, days_ago=-1, streams="to_fetch")

    found = read(engine, athlete)

    assert (found.efforts, found.rides, found.waiting) == ((), 0, 1)


def test_another_athletes_rides_are_neither_among_the_efforts_nor_waiting(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Other Athlete")
        session.add(other)
        session.flush()
        add(session, other, days_ago=3, curve={1200: 300.0})
        add(session, other, days_ago=4, streams="to_fetch")

    assert read(engine, athlete) == Evidence(
        first_day=date(2026, 9, 3),
        last_day=TODAY,
        efforts=(),
        rides=0,
        waiting=0,
        estimate_ride=None,
    )
    assert read(engine, other).rides == 1


def test_the_best_at_each_duration_is_taken_across_the_rides_with_the_day_that_held_it(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add(session, athlete, days_ago=10, curve={5: 700.0, 1200: 250.0})
        add(session, athlete, days_ago=3, curve={5: 650.0, 1200: 260.0, 3600: 200.0})

    found = read(engine, athlete)

    assert found.efforts == (
        BestEffort(seconds=5, watts=700.0, day=days_ago(10)),
        BestEffort(seconds=1200, watts=260.0, day=days_ago(3)),
        BestEffort(seconds=3600, watts=200.0, day=days_ago(3)),
    )
    assert (found.rides, found.waiting) == (2, 0)


# --- the ride of the best 20 minutes --------------------------------------------------------


def test_the_ride_that_held_the_best_20_minutes_is_named_with_our_id_and_its_name(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add(session, athlete, days_ago=12, curve={1200: 255.0}, name="Made-up tempo")
        held = add(session, athlete, days_ago=20, curve={1200: 270.0}, name="Made-up hill repeats")
        # Higher at five minutes, but the estimate comes from twenty.
        add(session, athlete, days_ago=5, curve={300: 330.0, 1200: 250.0}, name="Made-up sprints")

    found = read(engine, athlete)

    assert found.estimate_ride == Ride(activity_id=held, name="Made-up hill repeats")
    # It is the ride of the effort the estimate comes from.
    assert BestEffort(seconds=1200, watts=270.0, day=days_ago(20)) in found.efforts


def test_a_ride_without_a_name_is_named_by_its_id_alone(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        held = add(session, athlete, days_ago=3, curve={1200: 260.0})

    assert read(engine, athlete).estimate_ride == Ride(activity_id=held, name=None)


def test_of_two_rides_that_tie_the_later_day_holds_the_best_20_minutes(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        later = add(session, athlete, days_ago=3, curve={1200: 260.0}, name="Later")
        add(session, athlete, days_ago=10, curve={1200: 260.0}, name="Earlier")

    found = read(engine, athlete)

    assert found.estimate_ride == Ride(activity_id=later, name="Later")
    # The same day as the effort's, as `best_efforts` picks it.
    assert found.efforts == (BestEffort(seconds=1200, watts=260.0, day=days_ago(3)),)


def test_of_two_rides_that_tie_on_the_same_day_the_later_start_holds_it(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add(session, athlete, days_ago=4, curve={1200: 260.0}, hour=8, name="Morning")
        evening = add(session, athlete, days_ago=4, curve={1200: 260.0}, hour=18, name="Evening")
        add(session, athlete, days_ago=4, curve={1200: 260.0}, hour=12, name="Noon")

    assert read(engine, athlete).estimate_ride == Ride(activity_id=evening, name="Evening")


def test_with_no_ride_that_reaches_20_minutes_no_ride_is_named(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add(session, athlete, days_ago=3, curve={300: 320.0, 600: 290.0})
        add(session, athlete, days_ago=4, streams="to_fetch")

    found = read(engine, athlete)

    assert found.estimate_ride is None
    assert (found.rides, found.waiting) == (1, 1)


def test_a_ride_left_out_of_the_efforts_is_never_the_one_named(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        held = add(session, athlete, days_ago=6, curve={1200: 240.0}, name="Counts")
        # Every one of these is higher, and none of them is read.
        add(
            session,
            athlete,
            days_ago=5,
            curve={1200: 300.0},
            model_version=MODEL_VERSION - 1,
            name="Older formulas",
        )
        add(session, athlete, days_ago=5, curve={1200: 310.0}, is_canonical=False, name="A copy")
        add(session, athlete, days_ago=5, curve={1200: 320.0}, deleted_at=FETCHED, name="Deleted")
        add(session, athlete, days_ago=90, curve={1200: 330.0}, name="Before the period")
        add(session, athlete, days_ago=-1, curve={1200: 340.0}, name="After today")

    found = read(engine, athlete)

    assert found.estimate_ride == Ride(activity_id=held, name="Counts")
    assert found.efforts == (BestEffort(seconds=1200, watts=240.0, day=days_ago(6)),)
