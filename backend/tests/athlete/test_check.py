"""Our numbers next to Intervals.icu's, reported as counts only (spec 8.8)."""

import io
import re
import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete.check import (
    Agreement,
    compare_curves,
    compare_numbers,
    run_check,
)
from app.db.models import Activity, ActivityCurve, Athlete
from app.ingestion import schemas
from app.ingestion.intervals import IntervalsClient
from tests.ingestion.fake import FakeIntervals

pytestmark = pytest.mark.db

TODAY = date(2026, 11, 22)


def add_ride(
    session: Session,
    athlete: Athlete,
    intervals_id: str,
    *,
    ours: tuple[float | None, float | None] = (200.0, 64.0),
    theirs: tuple[int | None, int | None] = (200, 64),
    curve: dict[int, float] | None = None,
    day: int = 21,
    **values: Any,
) -> None:
    """A trainer ride with our normalized power and load, and Intervals.icu's."""
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id=intervals_id,
        sport="bike",
        type="VirtualRide",
        start_time=datetime(2026, 11, day, 10, 5, tzinfo=UTC),
        local_date=date(2026, 11, day),
        raw={},
        normalized_watts=ours[0],
        load=ours[1],
        intervals_weighted_watts=theirs[0],
        intervals_load=theirs[1],
        **values,
    )
    session.add(activity)
    session.flush()
    if curve is not None:
        session.add(
            ActivityCurve(
                activity_id=activity.id,
                kind="power",
                durations=list(curve),
                best_values=list(curve.values()),
            )
        )


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def curves(*rides: tuple[str, list[int | None]]) -> schemas.ActivityPowerCurves:
    return schemas.ActivityPowerCurves.model_validate(
        {
            "secs": [5, 60, 300, 1200, 3600],
            "curves": [{"id": name, "watts": watts} for name, watts in rides],
        }
    )


# --- normalized power and load ---------------------------------------------------------------


def test_normalized_power_agrees_within_a_watt(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        # Intervals.icu gives whole watts. Ours is rounded before the comparison.
        add_ride(session, athlete, "same", ours=(200.4, 64.0), theirs=(200, 64))
        add_ride(session, athlete, "one off", ours=(201.4, 64.0), theirs=(200, 64))
        add_ride(session, athlete, "two off", ours=(201.6, 64.0), theirs=(200, 64))

    with Session(engine) as session:
        normalized_power, _ = compare_numbers(session)

    assert normalized_power == Agreement(compared=3, agreeing=2)


def test_load_agrees_within_three_percent_or_two_points(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "two points", ours=(200.0, 64.0), theirs=(200, 62))
        add_ride(session, athlete, "over two points", ours=(200.0, 64.1), theirs=(200, 62))
        add_ride(session, athlete, "small ride", ours=(200.0, 11.9), theirs=(200, 10))
        add_ride(session, athlete, "three percent", ours=(200.0, 206.0), theirs=(200, 200))
        add_ride(session, athlete, "over three percent", ours=(200.0, 206.1), theirs=(200, 200))

    with Session(engine) as session:
        _, load = compare_numbers(session)

    assert load == Agreement(compared=5, agreeing=3)


def test_only_rides_that_count_and_have_both_numbers_are_compared(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "compared")
        add_ride(session, athlete, "deleted", deleted_at=datetime(2026, 11, 22, tzinfo=UTC))
        add_ride(session, athlete, "a copy", is_canonical=False, dedup_group_id=uuid.uuid7())
        add_ride(session, athlete, "no numbers of ours", ours=(None, None))
        add_ride(session, athlete, "no numbers of theirs", theirs=(None, None))

    with Session(engine) as session:
        normalized_power, load = compare_numbers(session)

    assert normalized_power == Agreement(compared=1, agreeing=1)
    assert load == Agreement(compared=1, agreeing=1)


def test_agreement_knows_its_share() -> None:
    assert Agreement(compared=134, agreeing=133).share == pytest.approx(0.9925, abs=0.0001)
    assert Agreement(compared=0, agreeing=0).share is None


# --- power curve -------------------------------------------------------------------------------


def test_each_ride_is_compared_at_each_duration_within_one_percent(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", curve={5: 600.0, 60: 400.0, 300: 300.0})
        add_ride(session, athlete, "i2", curve={5: 500.0, 60: 300.0})
    theirs = curves(
        ("i1", [603, 395, 300, None, None]),  # 0.5% off, 1.3% off, the same
        ("i2", [500, 303, None, None, None]),  # the same, 1.0% off
        ("not ours", [700, 500, 400, 300, 250]),
    )

    with Session(engine) as session:
        by_ride, _ = compare_curves(session, theirs)

    assert by_ride == {
        5: Agreement(compared=2, agreeing=2),
        60: Agreement(compared=2, agreeing=1),
        300: Agreement(compared=1, agreeing=1),
        # Nobody has a value here: nothing to compare.
        1200: Agreement(compared=0, agreeing=0),
        3600: Agreement(compared=0, agreeing=0),
    }


def test_the_athletes_best_is_compared_at_each_duration(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", curve={5: 600.0, 60: 400.0, 300: 300.0})
        add_ride(session, athlete, "i2", curve={5: 650.0, 60: 300.0})
    theirs = curves(("i1", [603, 420, 300, None, None]), ("i2", [652, 303, None, None, None]))

    with Session(engine) as session:
        _, best = compare_curves(session, theirs)

    # Best of ours and of theirs: 650 and 652, 400 and 420, 300 and 300.
    assert best == {5: True, 60: False, 300: True, 1200: None, 3600: None}


# --- the command -------------------------------------------------------------------------------


def serve_curves(server: FakeIntervals, *rides: tuple[str, list[int | None]]) -> None:
    server.reply(
        {
            "secs": [5, 60, 300, 1200, 3600],
            "curves": [{"id": name, "watts": watts} for name, watts in rides],
        }
    )


def report(engine: Engine, client: IntervalsClient) -> tuple[bool, list[str]]:
    output = io.StringIO()
    met = run_check(engine, client, today=TODAY, out=output)
    return met, output.getvalue().splitlines()


def test_the_check_reports_agreement_as_counts(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", day=3, curve={5: 600.0, 60: 400.0, 300: 300.0})
        add_ride(session, athlete, "i2", ours=(231.7, 80.0), theirs=(230, 70), curve={5: 650.0})
    serve_curves(server, ("i1", [603, 398, 300, None, None]), ("i2", [652, None, None, None, None]))

    met, lines = report(engine, client)

    assert lines == [
        "Rides with our numbers and Intervals.icu's: 2",
        "Normalized power within 1 W: 1 of 2 (50%)",
        "Load within 3% or 2 points: 1 of 2 (50%); spec 8.8 asks for 95%: not met",
        "Power curve, rides within 1% at each duration:",
        "  5 s: 2 of 2 (100%)",
        "  1 min: 1 of 1 (100%)",
        "  5 min: 1 of 1 (100%)",
        "  20 min: nothing to compare",
        "  60 min: nothing to compare",
        "Best power over all rides within 1%: 5 s yes, 1 min yes, 5 min yes, 20 min -, 60 min -;"
        " spec 8.8: met",
    ]
    assert met is False
    request = server.last_request
    assert request.url.path == "/api/v1/athlete/i0001/activity-power-curves"
    # From the first ride with numbers to today.
    assert dict(request.url.params) == {
        "oldest": "2026-11-03",
        "newest": "2026-11-22",
        "type": "Ride",
        "secs": "5,60,300,1200,3600",
    }


def test_the_check_is_met_when_enough_rides_agree(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(20):
            off = (200.0, 80.0) if number == 0 else (200.0, 64.0)
            add_ride(session, athlete, f"i{number}", ours=off, curve={5: 600.0})
    serve_curves(server, *[(f"i{number}", [600, None, None, None, None]) for number in range(20)])

    met, lines = report(engine, client)

    assert lines[2] == "Load within 3% or 2 points: 19 of 20 (95%); spec 8.8 asks for 95%: met"
    assert met is True


def test_the_check_is_not_met_when_the_best_power_is_off_at_one_duration(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", curve={5: 600.0, 60: 400.0})
    serve_curves(server, ("i1", [600, 430, None, None, None]))

    met, lines = report(engine, client)

    # Normalized power and load agree; the one-minute power does not.
    assert lines[2].endswith(": met")
    assert lines[-1] == (
        "Best power over all rides within 1%: 5 s yes, 1 min no, 5 min -, 20 min -, 60 min -;"
        " spec 8.8: not met"
    )
    assert met is False


def test_the_check_with_no_ride_to_compare_says_so_and_asks_intervals_nothing(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    met, lines = report(engine, client)

    assert lines == ["Rides with our numbers and Intervals.icu's: 0", "Nothing to compare yet."]
    assert met is False
    assert server.requests == []


def test_the_check_prints_no_measurement(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", ours=(231.7, 83.4), theirs=(233, 86), curve={5: 612.0})
    serve_curves(server, ("i1", [617, None, None, None, None]))

    _, lines = report(engine, client)

    output = "\n".join(lines)
    for measurement in ("231", "232", "233", "83", "86", "612", "617", "i1"):
        assert not re.search(rf"\b{re.escape(measurement)}\b", output), measurement
