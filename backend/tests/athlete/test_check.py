"""Our numbers next to Intervals.icu's, reported as counts only (spec 8.8)."""

import io
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete import compute
from app.athlete.check import (
    Agreement,
    CurveValue,
    DayComparison,
    RideComparison,
    best_of_each_side,
    compare_curves,
    compare_days,
    compare_numbers,
    count_load_sources,
    curve_is_met,
    day_comparisons,
    enough_rides_agree,
    every_day_agrees,
    ride_comparisons,
    ride_curves,
    run_check,
)
from app.db.models import Activity, ActivityCurve, ActivityFlag, Athlete, DailyLoad, WellnessDay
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
    model_version_override: bool = False,
    flagged: str | None = None,
    **values: Any,
) -> None:
    """A trainer ride with our normalized power and load, and Intervals.icu's.

    With `model_version_override`, our numbers are there but due again. With
    `flagged`, a stream check flagged a stretch of it, of that kind.
    """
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
        model_version=(
            compute.MODEL_VERSION if ours[1] is not None and not model_version_override else None
        ),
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
    if flagged is not None:
        session.add(
            ActivityFlag(
                activity_id=activity.id, kind=flagged, start_seconds=30.0, end_seconds=30.0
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


def test_each_ride_comes_with_both_sides_newest_first(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "older", day=19, ours=(200.4, 64.5), theirs=(200, 62))
        add_ride(session, athlete, "newer", day=21, name="Tempo on the trainer")
        add_ride(session, athlete, "between", day=20)

    with Session(engine) as session:
        rides = ride_comparisons(session)

    assert [ride.intervals_id for ride in rides] == ["newer", "between", "older"]
    assert rides[0].name == "Tempo on the trainer"
    assert rides[2] == RideComparison(
        day=date(2026, 11, 19),
        name=None,
        intervals_id="older",
        normalized_watts=200.4,
        intervals_normalized_watts=200,
        load=64.5,
        intervals_load=62,
    )


def test_a_ride_knows_how_far_apart_the_two_sides_are_and_whether_they_agree() -> None:
    def ride(ours: tuple[float, float], theirs: tuple[int, int]) -> RideComparison:
        return RideComparison(
            day=date(2026, 11, 21),
            name=None,
            intervals_id="i1",
            normalized_watts=ours[0],
            intervals_normalized_watts=theirs[0],
            load=ours[1],
            intervals_load=theirs[1],
        )

    apart = ride(ours=(201.6, 64.5), theirs=(200, 62))
    # Intervals.icu gives whole watts, so ours is rounded the same way first:
    # 202 against 200. The difference is the one that is judged.
    assert apart.normalized_watts_difference == 2
    assert not apart.normalized_watts_agrees
    assert apart.load_difference == pytest.approx(2.5)
    assert not apart.load_agrees

    close = ride(ours=(198.6, 60.0), theirs=(200, 62))
    assert close.normalized_watts_difference == -1  # 199 against 200
    assert close.normalized_watts_agrees
    assert close.load_agrees  # two points: still fine

    # On a big ride three percent is more than two points.
    assert ride(ours=(200.0, 206.0), theirs=(200, 200)).load_agrees
    assert not ride(ours=(200.0, 206.5), theirs=(200, 200)).load_agrees


def test_enough_rides_agree_on_load_when_95_in_100_do() -> None:
    assert enough_rides_agree(Agreement(compared=100, agreeing=95))
    assert not enough_rides_agree(Agreement(compared=100, agreeing=94))
    assert not enough_rides_agree(Agreement(compared=0, agreeing=0))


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


def test_each_rides_curve_comes_with_both_sides_where_both_have_a_value(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(
            session,
            athlete,
            "long",
            day=21,
            name="Long ride",
            curve={5: 700.0, 60: 400.0, 300: 300.0, 1200: 250.0, 3600: 200.0},
        )
        add_ride(session, athlete, "short", day=20, curve={5: 650.0, 60: 380.0})
        add_ride(session, athlete, "ours only", day=19, curve={5: 600.0})

    theirs = curves(
        ("short", [650, 390, None, None, None]),
        # They have nothing at five minutes for this one.
        ("long", [705, 400, None, 250, 199]),
        ("theirs only", [500, 400, 300, 200, 100]),
    )
    with Session(engine) as session:
        rides = ride_curves(session, theirs)

    assert [ride.intervals_id for ride in rides] == ["long", "short"]  # newest first
    assert (rides[0].day, rides[0].name) == (date(2026, 11, 21), "Long ride")
    assert rides[0].values == (
        CurveValue(seconds=5, ours=700.0, theirs=705),
        CurveValue(seconds=60, ours=400.0, theirs=400),
        CurveValue(seconds=1200, ours=250.0, theirs=250),
        CurveValue(seconds=3600, ours=200.0, theirs=199),
    )
    assert rides[1].values == (
        CurveValue(seconds=5, ours=650.0, theirs=650),
        CurveValue(seconds=60, ours=380.0, theirs=390),
    )


def test_a_curve_value_agrees_within_one_percent() -> None:
    assert CurveValue(seconds=60, ours=404.0, theirs=400).agrees
    assert not CurveValue(seconds=60, ours=404.1, theirs=400).agrees
    assert CurveValue(seconds=60, ours=396.0, theirs=400).agrees
    assert not CurveValue(seconds=60, ours=395.9, theirs=400).agrees
    assert CurveValue(seconds=60, ours=404.0, theirs=400).difference == pytest.approx(4.0)


def test_the_best_of_each_side_is_taken_over_all_rides_at_each_checked_duration(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "a", curve={5: 700.0, 60: 400.0})
        add_ride(session, athlete, "b", curve={5: 650.0, 60: 420.0})

    theirs = curves(("a", [690, 404, None, None, None]), ("b", [710, 410, None, None, None]))
    with Session(engine) as session:
        best = best_of_each_side(ride_curves(session, theirs))

    # Each side's own best, which need not come from the same ride.
    assert best == {
        5: CurveValue(seconds=5, ours=700.0, theirs=710),
        60: CurveValue(seconds=60, ours=420.0, theirs=410),
        300: None,
        1200: None,
        3600: None,
    }


def test_a_ride_with_flagged_power_is_set_aside_and_counted_neither_way(
    engine: Engine, athlete: Athlete
) -> None:
    # A spike counts as no power in our curve (spec 7.4), and Intervals.icu
    # keeps it: the two differ on purpose, at whatever duration holds it.
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "clean", day=21, curve={5: 600.0, 60: 400.0})
        add_ride(
            session,
            athlete,
            "spiked",
            day=20,
            curve={5: 200.0, 60: 197.0},
            flagged="power_spike",
        )
    theirs = curves(
        ("clean", [603, 400, None, None, None]), ("spiked", [1160, 277, None, None, None])
    )

    with Session(engine) as session:
        rides = ride_curves(session, theirs)
        by_ride, best = compare_curves(session, theirs)

    # It is still listed, with both sides, and says that it is set aside.
    assert [(ride.intervals_id, ride.set_aside) for ride in rides] == [
        ("clean", False),
        ("spiked", True),
    ]
    assert rides[1].values == (
        CurveValue(seconds=5, ours=200.0, theirs=1160),
        CurveValue(seconds=60, ours=197.0, theirs=277),
    )
    # It is no ride that agrees and none that does not.
    assert by_ride[5] == Agreement(compared=1, agreeing=1)
    assert by_ride[60] == Agreement(compared=1, agreeing=1)
    # And neither side's best is taken from it: theirs would be the spike.
    assert best_of_each_side(rides)[5] == CurveValue(seconds=5, ours=600.0, theirs=603)
    assert best == {5: True, 60: True, 300: None, 1200: None, 3600: None}


@pytest.mark.parametrize("kind", ["hr_dropout", "gap"])
def test_a_ride_flagged_for_something_else_than_its_power_is_compared_like_any_other(
    engine: Engine, athlete: Athlete, kind: str
) -> None:
    # Neither of those changes the curve.
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", curve={5: 600.0}, flagged=kind)
    theirs = curves(("i1", [650, None, None, None, None]))

    with Session(engine) as session:
        rides = ride_curves(session, theirs)
        by_ride, _ = compare_curves(session, theirs)

    assert [ride.set_aside for ride in rides] == [False]
    assert by_ride[5] == Agreement(compared=1, agreeing=0)


def test_with_every_ride_set_aside_there_is_nothing_to_compare(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", curve={5: 600.0}, flagged="power_spike")
    theirs = curves(("i1", [600, None, None, None, None]))

    with Session(engine) as session:
        best = best_of_each_side(ride_curves(session, theirs))

    assert best[5] is None
    assert not curve_is_met(best)


def test_the_curve_is_met_when_every_best_there_is_agrees() -> None:
    agrees, differs = (
        CurveValue(seconds=5, ours=700.0, theirs=700),
        CurveValue(seconds=5, ours=700.0, theirs=600),
    )

    assert curve_is_met({5: agrees, 60: None})
    assert not curve_is_met({5: agrees, 60: differs})
    # With nothing to compare, nothing is shown to agree.
    assert not curve_is_met({5: None, 60: None})


# --- fitness and fatigue -----------------------------------------------------------------------

FIRST_DAY = date(2026, 1, 1)


def add_day(
    session: Session,
    athlete: Athlete,
    number: int,
    *,
    ours: tuple[float, float] = (50.0, 60.0),
    theirs: tuple[float | None, float | None] = (50.0, 60.0),
    sport: str = "all",
) -> None:
    """Day `number` of a series: our fitness and fatigue, and Intervals.icu's."""
    day = FIRST_DAY + timedelta(days=number)
    session.add(
        DailyLoad(
            athlete_id=athlete.id,
            local_date=day,
            sport=sport,
            load=0.0,
            fitness_load=0.0,
            fitness=ours[0],
            fatigue=ours[1],
            form=ours[0] - ours[1],
        )
    )
    if sport == "all":
        session.add(
            WellnessDay(
                athlete_id=athlete.id,
                local_date=day,
                intervals_fitness=theirs[0],
                intervals_fatigue=theirs[1],
            )
        )


def test_days_are_compared_within_one_point_after_a_90_day_warm_up(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # Both series start from nothing and need time to find each other.
        for number in range(90):
            add_day(session, athlete, number, ours=(10.0, 10.0), theirs=(40.0, 40.0))
        add_day(session, athlete, 90, ours=(50.9, 60.0))
        add_day(session, athlete, 91, ours=(51.0, 59.0))  # exactly one point: still fine
        add_day(session, athlete, 92, ours=(51.1, 60.0))  # fitness too far
        add_day(session, athlete, 93, ours=(50.0, 62.0))  # fatigue too far
        add_day(session, athlete, 94)

    with Session(engine) as session:
        fitness, fatigue = compare_days(session)

    assert fitness == Agreement(compared=5, agreeing=4)
    assert fatigue == Agreement(compared=5, agreeing=4)


def test_days_without_a_value_from_intervals_and_other_series_are_not_compared(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(90):
            add_day(session, athlete, number)
        add_day(session, athlete, 90)
        add_day(session, athlete, 91, theirs=(None, None))
        # The bike's own series has nothing to be compared with.
        add_day(session, athlete, 90, ours=(5.0, 5.0), sport="bike")

    with Session(engine) as session:
        fitness, fatigue = compare_days(session)

    assert fitness == Agreement(compared=1, agreeing=1)
    assert fatigue == Agreement(compared=1, agreeing=1)


def test_no_series_no_days_to_compare(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session:
        assert compare_days(session) == (Agreement(0, 0), Agreement(0, 0))


def test_each_day_comes_with_both_sides_oldest_first_and_says_if_it_is_warm_up(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_day(session, athlete, 90, ours=(50.5, 61.0), theirs=(50.0, 60.0))
        for number in range(90):
            add_day(session, athlete, number, ours=(10.0, 12.0), theirs=(40.0, 44.0))

    with Session(engine) as session:
        days = day_comparisons(session)

    assert [day.day for day in days] == [FIRST_DAY + timedelta(days=n) for n in range(91)]
    assert days[89] == DayComparison(
        day=FIRST_DAY + timedelta(days=89),
        in_warm_up=True,
        fitness=10.0,
        intervals_fitness=40.0,
        fatigue=12.0,
        intervals_fatigue=44.0,
    )
    assert days[90] == DayComparison(
        day=FIRST_DAY + timedelta(days=90),
        in_warm_up=False,
        fitness=50.5,
        intervals_fitness=50.0,
        fatigue=61.0,
        intervals_fatigue=60.0,
    )


def test_a_day_knows_how_far_apart_the_two_sides_are_and_whether_that_is_within_a_point() -> None:
    def day(ours: tuple[float, float], theirs: tuple[float, float]) -> DayComparison:
        return DayComparison(
            day=FIRST_DAY,
            in_warm_up=False,
            fitness=ours[0],
            intervals_fitness=theirs[0],
            fatigue=ours[1],
            intervals_fatigue=theirs[1],
        )

    lower = day(ours=(49.0, 62.5), theirs=(50.0, 60.0))
    assert lower.fitness_difference == -1.0  # ours minus theirs
    assert lower.fatigue_difference == 2.5
    assert lower.fitness_agrees  # exactly one point: still fine
    assert not lower.fatigue_agrees

    higher = day(ours=(51.5, 59.5), theirs=(50.0, 60.0))
    assert not higher.fitness_agrees
    assert higher.fatigue_agrees


def test_days_without_a_value_from_intervals_and_other_series_are_left_out_of_the_days(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_day(session, athlete, 0)
        add_day(session, athlete, 1, theirs=(None, 60.0))
        add_day(session, athlete, 2, theirs=(50.0, None))
        add_day(session, athlete, 0, ours=(5.0, 5.0), sport="bike")

    with Session(engine) as session:
        days = day_comparisons(session)

    assert [day.day for day in days] == [FIRST_DAY]


def test_every_day_must_agree_and_there_must_be_days() -> None:
    assert every_day_agrees(Agreement(compared=5, agreeing=5))
    assert not every_day_agrees(Agreement(compared=5, agreeing=4))
    assert not every_day_agrees(Agreement(compared=0, agreeing=0))


def test_load_sources_count_the_activities_whose_load_is_our_own(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "ours")
        add_ride(session, athlete, "theirs only", ours=(None, None))
        add_ride(session, athlete, "from older formulas", model_version_override=True)
        add_ride(session, athlete, "no load at all", ours=(None, None), theirs=(None, None))
        add_ride(session, athlete, "a copy", is_canonical=False, dedup_group_id=uuid.uuid7())

    with Session(engine) as session:
        assert count_load_sources(session) == (1, 3)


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
        "Rides set aside from the power curve, with flagged power: 0",
        "Power curve, rides within 1% at each duration:",
        "  5 s: 2 of 2 (100%)",
        "  1 min: 1 of 1 (100%)",
        "  5 min: 1 of 1 (100%)",
        "  20 min: nothing to compare",
        "  60 min: nothing to compare",
        "Best power over all rides within 1%: 5 s yes, 1 min yes, 5 min yes, 20 min -, 60 min -;"
        " spec 8.8: met",
        "Activities whose load is our own: 2 of 2",
        "Fitness within 1.0 after 90 days: nothing to compare; spec 8.8: not met",
        "Fatigue within 1.0 after 90 days: nothing to compare; spec 8.8: not met",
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


def test_the_check_says_how_many_rides_are_set_aside_and_compares_the_rest(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "clean", curve={5: 600.0})
        add_ride(session, athlete, "spiked", curve={5: 200.0}, flagged="power_spike")
    serve_curves(
        server, ("clean", [600, None, None, None, None]), ("spiked", [1160, None, None, None, None])
    )

    _, lines = report(engine, client)

    assert "Rides set aside from the power curve, with flagged power: 1" in lines
    assert "  5 s: 1 of 1 (100%)" in lines
    assert (
        "Best power over all rides within 1%: 5 s yes, 1 min -, 5 min -, 20 min -, 60 min -;"
        " spec 8.8: met"
    ) in lines


def test_the_check_is_met_when_enough_rides_agree(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(20):
            off = (200.0, 80.0) if number == 0 else (200.0, 64.0)
            add_ride(session, athlete, f"i{number}", ours=off, curve={5: 600.0})
        # One activity whose load is Intervals.icu's, as for a swim.
        add_ride(session, athlete, "swim", ours=(None, None))
        for number in range(100):
            add_day(session, athlete, number)
    serve_curves(server, *[(f"i{number}", [600, None, None, None, None]) for number in range(20)])

    met, lines = report(engine, client)

    assert lines[2] == "Load within 3% or 2 points: 19 of 20 (95%); spec 8.8 asks for 95%: met"
    assert lines[-3:] == [
        "Activities whose load is our own: 20 of 21",
        "Fitness within 1.0 after 90 days: 10 of 10 (100%); spec 8.8: met",
        "Fatigue within 1.0 after 90 days: 10 of 10 (100%); spec 8.8: met",
    ]
    assert met is True


def test_a_load_from_older_formulas_is_not_counted_as_our_own(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "current", curve={5: 600.0})
        add_ride(session, athlete, "due again", model_version_override=True)
    serve_curves(server, ("current", [600, None, None, None, None]))

    _, lines = report(engine, client)

    # The daily series falls back on Intervals.icu's load for the second ride.
    assert "Activities whose load is our own: 1 of 2" in lines


def test_the_check_is_not_met_when_one_day_of_fitness_is_off(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", curve={5: 600.0})
        for number in range(99):
            add_day(session, athlete, number)
        add_day(session, athlete, 99, ours=(52.0, 60.0))
    serve_curves(server, ("i1", [600, None, None, None, None]))

    met, lines = report(engine, client)

    # Every day, the spec says: one is enough.
    assert lines[-2:] == [
        "Fitness within 1.0 after 90 days: 9 of 10 (90%); spec 8.8: not met",
        "Fatigue within 1.0 after 90 days: 10 of 10 (100%); spec 8.8: met",
    ]
    assert met is False


def test_the_check_is_not_met_when_the_best_power_is_off_at_one_duration(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", curve={5: 600.0, 60: 400.0})
    serve_curves(server, ("i1", [600, 430, None, None, None]))

    met, lines = report(engine, client)

    # Normalized power and load agree; the one-minute power does not.
    assert lines[2].endswith(": met")
    assert (
        "Best power over all rides within 1%: 5 s yes, 1 min no, 5 min -, 20 min -, 60 min -;"
        " spec 8.8: not met"
    ) in lines
    assert met is False


def test_the_check_with_no_ride_to_compare_says_so_and_asks_intervals_nothing(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    met, lines = report(engine, client)

    assert lines == [
        "Rides with our numbers and Intervals.icu's: 0",
        "No ride to compare yet.",
        "Activities whose load is our own: 0 of 0",
        "Fitness within 1.0 after 90 days: nothing to compare; spec 8.8: not met",
        "Fatigue within 1.0 after 90 days: nothing to compare; spec 8.8: not met",
    ]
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
