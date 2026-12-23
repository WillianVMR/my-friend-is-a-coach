"""Our numbers next to Intervals.icu's, reported as counts only (spec 8.8)."""

import io
import math
import re
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.athlete import compute
from app.athlete.check import (
    Agreement,
    CurveValue,
    DayComparison,
    HeartRateComparison,
    PacedComparison,
    RideComparison,
    best_of_each_side,
    compare_curves,
    compare_days,
    compare_numbers,
    compare_series,
    count_agreeing_heart_rate,
    count_agreeing_paced,
    count_grade_adjusted,
    count_load_sources,
    count_on_other_heart_rates,
    count_paced_on_another_threshold,
    count_rides_on_another_ftp,
    curve_is_met,
    day_comparisons,
    enough_rides_agree,
    every_day_agrees,
    grade_adjusted_comparisons,
    heart_rate_comparisons,
    heart_rate_group,
    hr_comparison_load,
    hr_weighting_set,
    paced_comparison_load,
    paced_comparisons,
    ride_comparisons,
    ride_curves,
    run_check,
)
from app.athlete.daily import rebuild_daily_load
from app.athlete.fitness import ActivityLoad
from app.db.models import Activity, ActivityCurve, ActivityFlag, Athlete, DailyLoad, WellnessDay
from app.ingestion import schemas
from app.ingestion.encoding import encode_hr_time
from app.ingestion.intervals import IntervalsClient
from app.ingestion.origin import FILE
from tests.accounts import whose
from tests.ingestion.fake import FakeIntervals

pytestmark = pytest.mark.db

TODAY = date(2026, 11, 22)


def add_ride(
    session: Session,
    athlete: Athlete,
    intervals_id: str,
    *,
    watts: float | None = 200.0,
    seconds: int | None = 3600,
    ftp: int | None = 250,
    theirs: tuple[int | None, int | None] = (200, 64),
    athlete_ftp: int | None = None,
    stored: bool = True,
    curve: dict[int, float] | None = None,
    day: int = 21,
    on: date | None = None,
    model_version_override: bool = False,
    flagged: str | None = None,
    **values: Any,
) -> None:
    """A trainer ride with our normalized power, and Intervals.icu's numbers and FTP.

    By default an hour at 200 W on Intervals.icu's FTP of 250: a load of
    1 h x (200 / 250)^2 x 100 = 64 on both sides. It is on `day` of November,
    or `on` that date.

    Its stored load is what the rebuild of the loads leaves (spec 8.5), worked
    out here from the definition: with `athlete_ftp` where one is given, as on
    a day where an FTP of the athlete's holds, and with Intervals.icu's `ftp`
    above zero otherwise. Without `stored`, the ride has no stored load yet.
    With `model_version_override`, our numbers are there but due again. With
    `flagged`, a stream check flagged a stretch of it, of that kind.
    """
    used, source = (athlete_ftp, "ours") if athlete_ftp is not None else (ftp, "intervals")
    load = None
    if stored and watts is not None and seconds and used is not None and used > 0:
        # hours x (normalized power / FTP)^2 x 100
        load = seconds / 3600 * (watts / used) ** 2 * 100
    local_date = on or date(2026, 11, day)
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id=intervals_id,
        sport="bike",
        type="VirtualRide",
        start_time=datetime.combine(local_date, time(10, 5), tzinfo=UTC),
        local_date=local_date,
        raw={},
        moving_seconds=seconds,
        normalized_watts=watts,
        load=load,
        load_ftp=used if load is not None else None,
        load_ftp_source=source if load is not None else None,
        model_version=(
            compute.MODEL_VERSION if watts is not None and not model_version_override else None
        ),
        intervals_ftp=ftp,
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
        add_ride(session, athlete, "same", watts=200.4, theirs=(200, 64))
        add_ride(session, athlete, "one off", watts=201.4, theirs=(200, 64))
        add_ride(session, athlete, "two off", watts=201.6, theirs=(200, 64))

    with Session(engine) as session:
        normalized_power, _ = compare_numbers(session, whose(session))

    assert normalized_power == Agreement(compared=3, agreeing=2)


def test_load_agrees_within_three_percent_or_two_points(engine: Engine, athlete: Athlete) -> None:
    # At 200 W on an FTP of 200 the load is seconds / 3600 x (200 / 200)^2 x 100
    # = seconds / 36.
    with Session(engine) as session, session.begin():
        # 2304 / 36 = 64.0 against 62: two points, still fine.
        add_ride(session, athlete, "two points", seconds=2304, ftp=200, theirs=(200, 62))
        # 2308 / 36 = 64.11 against 62: 2.11 points, and 3% of 62 is 1.86.
        add_ride(session, athlete, "over two points", seconds=2308, ftp=200, theirs=(200, 62))
        # 428 / 36 = 11.89 against 10: 1.89 points, though 3% of 10 is 0.3.
        add_ride(session, athlete, "small ride", seconds=428, ftp=200, theirs=(200, 10))
        # 7416 / 36 = 206.0 against 200: 6 points, which is 3% of 200.
        add_ride(session, athlete, "three percent", seconds=7416, ftp=200, theirs=(200, 200))
        # 7420 / 36 = 206.11 against 200: 6.11 points, over the 6.
        add_ride(session, athlete, "over three percent", seconds=7420, ftp=200, theirs=(200, 200))

    with Session(engine) as session:
        _, load = compare_numbers(session, whose(session))

    assert load == Agreement(compared=5, agreeing=3)


def test_only_rides_that_count_and_have_both_numbers_are_compared(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "compared")
        add_ride(session, athlete, "deleted", deleted_at=datetime(2026, 11, 22, tzinfo=UTC))
        add_ride(session, athlete, "a copy", is_canonical=False, dedup_group_id=uuid.uuid7())
        add_ride(session, athlete, "no numbers of ours", watts=None)
        add_ride(session, athlete, "no numbers of theirs", theirs=(None, None))

    with Session(engine) as session:
        normalized_power, load = compare_numbers(session, whose(session))

    assert normalized_power == Agreement(compared=1, agreeing=1)
    assert load == Agreement(compared=1, agreeing=1)


def test_a_ride_on_the_athletes_ftp_is_compared_by_our_formula_with_intervals_ftp(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # An hour at 200 W. The athlete's FTP of 200 holds on its day, so its
        # stored load is 1 h x (200 / 200)^2 x 100 = 100. Intervals.icu used
        # 250, and gives 1 h x (200 / 250)^2 x 100 = 64.
        add_ride(session, athlete, "on my FTP", athlete_ftp=200, ftp=250, theirs=(200, 64))

    with Session(engine) as session:
        stored = session.scalars(select(Activity.load)).one()
        (ride,) = ride_comparisons(session, whose(session))
        _, load = compare_numbers(session, whose(session))

    # The stored load would be 100 - 64 = 36 points off, where max(2, 3% of 64) = 2 is allowed.
    assert stored == pytest.approx(100.0)
    # What is compared is the formula with Intervals.icu's FTP: 64, against its 64.
    assert ride.load == pytest.approx(64.0)
    assert ride.load_difference == pytest.approx(0.0)
    assert ride.load_agrees
    assert load == Agreement(compared=1, agreeing=1)


def test_a_ride_with_no_stored_load_but_what_the_formula_needs_is_compared(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # Half an hour at 200 W on Intervals.icu's 250: 0.5 h x (200 / 250)^2 x 100 = 32.
        add_ride(session, athlete, "not stored yet", seconds=1800, stored=False, theirs=(200, 32))

    with Session(engine) as session:
        (ride,) = ride_comparisons(session, whose(session))

    assert ride.load == pytest.approx(32.0)
    assert ride.load_agrees


@pytest.mark.parametrize(
    ("seconds", "ftp"),
    [(None, 250), (0, 250), (3600, None), (3600, 0), (3600, -250)],
    ids=["no moving time", "no time moving", "no FTP", "an FTP of zero", "an FTP below zero"],
)
def test_a_ride_whose_load_cannot_be_worked_out_with_intervals_ftp_is_not_compared(
    engine: Engine, athlete: Athlete, seconds: int | None, ftp: int | None
) -> None:
    with Session(engine) as session, session.begin():
        # The athlete's FTP gives it a stored load where a moving time is
        # there: that plays no part in which rides are compared.
        add_ride(
            session, athlete, "i1", seconds=seconds, ftp=ftp, athlete_ftp=200, curve={5: 600.0}
        )
    theirs = curves(("i1", [600, None, None, None, None]))

    with Session(engine) as session:
        assert ride_comparisons(session, whose(session)) == []
        assert compare_numbers(session, whose(session)) == (Agreement(0, 0), Agreement(0, 0))
        # Nor is its power curve: the curve compares the rides the load does.
        assert ride_curves(session, whose(session), theirs) == []


def test_rides_whose_stored_load_used_another_ftp_than_intervals_are_counted(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # Stored with the athlete's 200, Intervals.icu used 250: another FTP.
        add_ride(session, athlete, "another", day=21, athlete_ftp=200, ftp=250)
        # Stored with Intervals.icu's own 250.
        add_ride(session, athlete, "intervals", day=20, ftp=250)
        # The athlete's FTP, but the same 250 as Intervals.icu's.
        add_ride(session, athlete, "the same", day=19, athlete_ftp=250, ftp=250)
        # No stored load, so no stored FTP.
        add_ride(session, athlete, "no stored FTP", day=18, stored=False)
        # Another FTP, but not compared: Intervals.icu recorded none.
        add_ride(session, athlete, "not compared", day=17, athlete_ftp=200, ftp=None)

    with Session(engine) as session:
        rides = ride_comparisons(session, whose(session))

    assert [(ride.intervals_id, ride.stored_load_on_another_ftp) for ride in rides] == [
        ("another", True),
        ("intervals", False),
        ("the same", False),
        ("no stored FTP", False),
    ]
    assert count_rides_on_another_ftp(rides) == 1


def test_agreement_knows_its_share() -> None:
    assert Agreement(compared=134, agreeing=133).share == pytest.approx(0.9925, abs=0.0001)
    assert Agreement(compared=0, agreeing=0).share is None


def test_each_ride_comes_with_both_sides_newest_first(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        # 2322 s at 200 W on an FTP of 200: 2322 / 3600 x (200 / 200)^2 x 100 = 64.5.
        add_ride(session, athlete, "older", day=19, seconds=2322, ftp=200, theirs=(201, 62))
        add_ride(session, athlete, "newer", day=21, name="Tempo on the trainer")
        add_ride(session, athlete, "between", day=20)

    with Session(engine) as session:
        rides = ride_comparisons(session, whose(session))

    assert [ride.intervals_id for ride in rides] == ["newer", "between", "older"]
    assert rides[0].name == "Tempo on the trainer"
    assert rides[2] == RideComparison(
        day=date(2026, 11, 19),
        name=None,
        intervals_id="older",
        normalized_watts=200.0,
        intervals_normalized_watts=201,
        load=64.5,
        intervals_load=62,
        intervals_ftp=200,
        # Stored with Intervals.icu's FTP, as no FTP of the athlete's holds.
        stored_load_ftp=200,
    )


def test_a_ride_knows_whether_its_stored_load_used_another_ftp() -> None:
    def ride(stored_load_ftp: int | None) -> RideComparison:
        return RideComparison(
            day=date(2026, 11, 21),
            name=None,
            intervals_id="i1",
            normalized_watts=200.0,
            intervals_normalized_watts=200,
            load=64.0,
            intervals_load=64,
            intervals_ftp=250,
            stored_load_ftp=stored_load_ftp,
        )

    assert ride(stored_load_ftp=200).stored_load_on_another_ftp
    assert not ride(stored_load_ftp=250).stored_load_on_another_ftp
    assert not ride(stored_load_ftp=None).stored_load_on_another_ftp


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
            intervals_ftp=250,
            stored_load_ftp=250,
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
        by_ride, _ = compare_curves(session, whose(session), theirs)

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
        _, best = compare_curves(session, whose(session), theirs)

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
        rides = ride_curves(session, whose(session), theirs)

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
        best = best_of_each_side(ride_curves(session, whose(session), theirs))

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
        rides = ride_curves(session, whose(session), theirs)
        by_ride, best = compare_curves(session, whose(session), theirs)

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
        rides = ride_curves(session, whose(session), theirs)
        by_ride, _ = compare_curves(session, whose(session), theirs)

    assert [ride.set_aside for ride in rides] == [False]
    assert by_ride[5] == Agreement(compared=1, agreeing=0)


def test_with_every_ride_set_aside_there_is_nothing_to_compare(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "i1", curve={5: 600.0}, flagged="power_spike")
    theirs = curves(("i1", [600, None, None, None, None]))

    with Session(engine) as session:
        best = best_of_each_side(ride_curves(session, whose(session), theirs))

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


# --- runs and swims ----------------------------------------------------------------------------


def add_paced(
    session: Session,
    athlete: Athlete,
    intervals_id: str,
    *,
    sport: str = "swim",
    seconds: int | None = 1800,
    distance: float | None = 1500.0,
    speed: float | None = 1.0,
    pace_load: float | None = 29.0,
    stored: tuple[float, str] | None = None,
    day: int = 21,
    **values: Any,
) -> None:
    """A made-up run or swim with Intervals.icu's threshold `speed` (m/s) and pace load.

    By default a swim of 1500 m in 1800 s on Intervals.icu's threshold of
    1.0 m/s, a CSS of 100 / 1.0 = 100 s per 100 m: our load is
    0.5 h x ((1500 / 1800) / 1.0)^3 x 100 = 0.5 x 125 / 216 x 100 = 28.935,
    against a pace load of 29. With `stored`, its stored load was worked out
    with that threshold pace and source; its value plays no part here.
    """
    local_date = date(2026, 11, day)
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id=intervals_id,
        sport=sport,
        type="Swim" if sport == "swim" else "Run",
        start_time=datetime.combine(local_date, time(7, 0), tzinfo=UTC),
        local_date=local_date,
        raw={},
        moving_seconds=seconds,
        distance_m=distance,
        intervals_threshold_pace=speed,
        intervals_pace_load=pace_load,
        intervals_load=40,
        load=30.0 if stored is not None else None,
        load_pace=stored[0] if stored is not None else None,
        load_pace_source=stored[1] if stored is not None else None,
        **values,
    )
    session.add(activity)


def a_run(**values: Any) -> dict[str, Any]:
    """10 km in an hour on Intervals.icu's 3.125 m/s, a threshold pace of 1000 / 3.125 = 320 s/km.

    1 h x ((10000 / 3600) / 3.125)^2 x 100 = (8 / 9)^2 x 100 = 79.012.
    """
    return {"sport": "run", "seconds": 3600, "distance": 10000.0, "speed": 3.125} | values


def test_runs_and_swims_are_compared_with_our_formula_on_intervals_threshold_newest_first(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_paced(session, athlete, "swim", day=19, name="Pool")
        # Stored with the athlete's own threshold pace: that plays no part in the load compared.
        add_paced(session, athlete, "run", day=21, stored=(300.0, "ours"), **a_run(pace_load=79.0))
        add_paced(session, athlete, "slow run", day=20, **a_run(pace_load=70.0))

    with Session(engine) as session:
        compared = paced_comparisons(session, whose(session))

    assert [one.intervals_id for one in compared] == ["run", "slow run", "swim"]
    run, slow, swim = compared
    assert run.sport == "run"
    assert run.load == pytest.approx(79.0123, abs=0.0001)
    assert run.intervals_pace == pytest.approx(320.0)
    assert run.load_difference == pytest.approx(0.0123, abs=0.0001)
    assert run.load_agrees
    # 79.012 - 70 = 9.012 points, where max(2, 3% of 70 = 2.1) is allowed.
    assert slow.load_difference == pytest.approx(9.0123, abs=0.0001)
    assert not slow.load_agrees
    assert swim == PacedComparison(
        day=date(2026, 11, 19),
        name="Pool",
        intervals_id="swim",
        sport="swim",
        load=pytest.approx(28.9352, abs=0.0001),  # type: ignore[arg-type]
        intervals_pace_load=29.0,
        intervals_pace=100.0,
        stored_load_pace=None,
        stored_load_pace_source=None,
    )
    assert swim.load_agrees


def test_runs_and_swims_are_counted_apart(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        add_paced(session, athlete, "swim 1")
        # 28.935 against 32: 3.065 points off, over 2 and 3% of 32 (0.96).
        add_paced(session, athlete, "swim 2", pace_load=32.0)
        add_paced(session, athlete, "run", **a_run(pace_load=80.0))
        # A ride is not among them, whatever it holds.
        add_ride(session, athlete, "ride")

    with Session(engine) as session:
        counted = count_agreeing_paced(paced_comparisons(session, whose(session)))

    assert counted == {
        "run": Agreement(compared=1, agreeing=1),
        "swim": Agreement(compared=2, agreeing=1),
    }


def test_with_nothing_to_compare_both_sports_are_counted_as_none(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session:
        assert count_agreeing_paced(paced_comparisons(session, whose(session))) == {
            "run": Agreement(0, 0),
            "swim": Agreement(0, 0),
        }


@pytest.mark.parametrize(
    "values",
    [
        {"pace_load": None},
        {"speed": None},
        {"speed": 0.0},
        {"speed": -1.0},
        {"speed": math.nan},
        {"seconds": None},
        {"seconds": 0},
        {"distance": None},
        {"distance": 0.0},
        {"is_canonical": False, "dedup_group_id": uuid.UUID(int=1)},
        {"deleted_at": datetime(2026, 11, 22, tzinfo=UTC)},
        {"sport": "other"},
    ],
    ids=[
        "no pace load",
        "no threshold",
        "a threshold of zero",
        "a threshold below zero",
        "a threshold that is not a number",
        "no moving time",
        "no time moving",
        "no distance",
        "a distance of zero",
        "a copy",
        "deleted",
        "another sport",
    ],
)
def test_a_run_or_swim_without_what_the_comparison_needs_is_not_compared(
    engine: Engine, athlete: Athlete, values: dict[str, Any]
) -> None:
    with Session(engine) as session, session.begin():
        add_paced(session, athlete, "i1", **values)

    with Session(engine) as session:
        assert paced_comparisons(session, whose(session)) == []


def test_runs_and_swims_whose_stored_load_used_another_threshold_are_counted(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # The athlete's CSS of 95 s per 100 m, where Intervals.icu's is 100.
        add_paced(session, athlete, "another", day=21, stored=(95.0, "ours"))
        # Stored on Intervals.icu's own threshold.
        add_paced(session, athlete, "intervals", day=20, stored=(100.0, "intervals"))
        # The athlete's own, and the same 320 s/km as Intervals.icu's 3.125 m/s.
        add_paced(session, athlete, "the same", day=19, stored=(320.0, "ours"), **a_run())
        # No stored load.
        add_paced(session, athlete, "none", day=18)

    with Session(engine) as session:
        compared = paced_comparisons(session, whose(session))

    assert [(one.intervals_id, one.stored_load_on_another_threshold) for one in compared] == [
        ("another", True),
        ("intervals", False),
        ("the same", False),
        ("none", False),
    ]
    assert count_paced_on_another_threshold(compared) == 1


def test_a_pace_less_than_half_a_second_from_intervals_is_the_same_threshold() -> None:
    def swim(stored: float) -> PacedComparison:
        # Intervals.icu's 1.003 m/s is 100 / 1.003 = 99.70 s per 100 m.
        return PacedComparison(
            day=date(2026, 11, 21),
            name=None,
            intervals_id="i1",
            sport="swim",
            load=29.0,
            intervals_pace_load=29.0,
            intervals_pace=100 / 1.003,
            stored_load_pace=stored,
            stored_load_pace_source="ours",
        )

    # The athlete's paces are whole or half seconds: 100 is the same as 99.70.
    assert not swim(100.0).stored_load_on_another_threshold
    assert swim(100.5).stored_load_on_another_threshold
    assert swim(99.0).stored_load_on_another_threshold


def test_the_load_compared_needs_a_paced_sport_and_what_the_formula_needs() -> None:
    # 1 h x ((10000 / 3600) / 3.125)^2 x 100 = 79.012, on 1000 / 3.125 = 320 s/km.
    worked_out = paced_comparison_load("run", 3600, 10000.0, 3.125)
    assert worked_out is not None
    assert worked_out[0] == pytest.approx(79.0123, abs=0.0001)
    assert worked_out[1] == pytest.approx(320.0)
    assert paced_comparison_load("bike", 3600, 10000.0, 3.125) is None
    assert paced_comparison_load("run", 3600, 10000.0, None) is None
    assert paced_comparison_load("swim", None, 1500.0, 1.0) is None


# --- fitness and fatigue -----------------------------------------------------------------------

FIRST_DAY = date(2026, 1, 1)


# What one day adds: 1 - e^(-1/42) of the gap to fitness, 1 - e^(-1/7) to fatigue
# (spec 8.6, worked out as in test_fitness.py).
FITNESS_STEP = 1 - math.exp(-1 / 42)  # 0.023528
FATIGUE_STEP = 1 - math.exp(-1 / 7)  # 0.133122


def day_number(number: int) -> date:
    return FIRST_DAY + timedelta(days=number)


def steady(number: int, load: float = 100.0) -> tuple[float, float]:
    """Fitness and fatigue on day `number` of a series with `load` on every day from day 0.

    Each day closes 1 - e^(-1/days) of the gap to the load, from zero, so after
    n + 1 days e^(-(n + 1)/days) of the gap is left: load x (1 - e^(-(n + 1)/days)).
    """
    return (
        load * (1 - math.exp(-(number + 1) / 42)),
        load * (1 - math.exp(-(number + 1) / 7)),
    )


def after_one(number: int, load: float) -> tuple[float, float]:
    """Fitness and fatigue on day `number` of a series with one `load` on day 0 and none after.

    Day 0 takes 1 - e^(-1/days) of the load, and each day after keeps e^(-1/days)
    of the day before: load x (1 - e^(-1/days)) x e^(-n/days).
    """
    return (
        load * FITNESS_STEP * math.exp(-number / 42),
        load * FATIGUE_STEP * math.exp(-number / 7),
    )


def add_load(session: Session, athlete: Athlete, number: int, load: int) -> None:
    """An activity on day `number` that brings Intervals.icu's load alone: a ride without power."""
    session.add(
        Activity(
            athlete_id=athlete.id,
            intervals_id=f"no power {number}",
            sport="bike",
            type="Ride",
            start_time=datetime.combine(day_number(number), time(10, 5), tzinfo=UTC),
            local_date=day_number(number),
            raw={},
            intervals_load=load,
        )
    )


def add_their_day(
    session: Session, athlete: Athlete, number: int, fitness: float | None, fatigue: float | None
) -> None:
    """Intervals.icu's own fitness and fatigue for day `number`."""
    session.add(
        WellnessDay(
            athlete_id=athlete.id,
            local_date=day_number(number),
            intervals_fitness=fitness,
            intervals_fatigue=fatigue,
        )
    )


def store_series(engine: Engine, last: int) -> None:
    """Store the daily series as the rebuild leaves it, from the stored loads, up to day `last`."""
    # Three in the afternoon in UTC is noon of that day where the athlete lives (America/Sao_Paulo).
    rebuild_daily_load(
        engine, whose(engine), now=datetime.combine(day_number(last), time(15), tzinfo=UTC)
    )


def test_days_are_compared_within_one_point_after_a_90_day_warm_up(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(95):
            add_load(session, athlete, number, 100)
        # Both series start from nothing and need time to find each other.
        for number in range(90):
            add_their_day(session, athlete, number, 40.0, 40.0)
        # Ours is steady(n): fitness 88.54 to 89.58 and fatigue 99.9998 over days 90 to 94.
        fitness, fatigue = steady(90)
        add_their_day(session, athlete, 90, fitness - 0.9, fatigue)  # ours 0.9 above
        fitness, fatigue = steady(91)
        add_their_day(session, athlete, 91, fitness + 0.9, fatigue - 0.9)  # 0.9 below, 0.9 above
        fitness, fatigue = steady(92)
        add_their_day(session, athlete, 92, fitness - 1.1, fatigue)  # fitness too far
        fitness, fatigue = steady(93)
        add_their_day(session, athlete, 93, fitness, fatigue + 2.0)  # fatigue too far
        add_their_day(session, athlete, 94, *steady(94))
    store_series(engine, 94)

    with Session(engine) as session:
        fitness_agreement, fatigue_agreement = compare_days(session, whose(session))

    assert fitness_agreement == Agreement(compared=5, agreeing=4)
    assert fatigue_agreement == Agreement(compared=5, agreeing=4)


def test_days_without_a_value_from_intervals_and_other_series_are_not_compared(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(92):
            add_load(session, athlete, number, 100)
        for number in range(91):
            add_their_day(session, athlete, number, *steady(number))
        add_their_day(session, athlete, 91, None, None)
    store_series(engine, 91)
    with Session(engine) as session, session.begin():
        # The bike's own series reaches a day after the series of all sports,
        # far from a value of Intervals.icu's: the series compared still ends
        # on the last day of all sports together.
        session.add(
            DailyLoad(
                athlete_id=athlete.id,
                local_date=day_number(92),
                sport="bike",
                load=0.0,
                fitness_load=0.0,
                fitness=88.0,
                fatigue=99.0,
                form=-11.0,
            )
        )
        add_their_day(session, athlete, 92, 0.0, 0.0)

    with Session(engine) as session:
        fitness, fatigue = compare_days(session, whose(session))
        days = day_comparisons(session, whose(session))

    assert fitness == Agreement(compared=1, agreeing=1)
    assert fatigue == Agreement(compared=1, agreeing=1)
    assert days[-1].day == day_number(90)


def test_no_series_no_days_to_compare(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session:
        assert compare_days(session, whose(session)) == (Agreement(0, 0), Agreement(0, 0))


def test_without_a_stored_series_activities_give_no_days_to_compare(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_load(session, athlete, 0, 100)
        add_their_day(session, athlete, 0, *steady(0))

    with Session(engine) as session:
        assert day_comparisons(session, whose(session)) == []


def test_each_day_comes_with_both_sides_oldest_first_and_says_if_it_is_warm_up(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_their_day(session, athlete, 90, 88.0, 99.0)
        for number in range(91):
            add_load(session, athlete, number, 100)
        for number in range(90):
            add_their_day(session, athlete, number, 40.0, 44.0)
    store_series(engine, 90)

    with Session(engine) as session:
        days = day_comparisons(session, whose(session))

    assert [day.day for day in days] == [day_number(n) for n in range(91)]
    warm_up, first_counted = days[89], days[90]
    assert (warm_up.day, warm_up.in_warm_up) == (day_number(89), True)
    # 100 x (1 - e^(-90/42)) = 88.27 and 100 x (1 - e^(-90/7)) = 99.9997.
    assert (warm_up.fitness, warm_up.fatigue) == pytest.approx(steady(89))
    assert (warm_up.intervals_fitness, warm_up.intervals_fatigue) == (40.0, 44.0)
    assert (first_counted.day, first_counted.in_warm_up) == (day_number(90), False)
    # 100 x (1 - e^(-91/42)) = 88.54 and 100 x (1 - e^(-91/7)) = 99.9998.
    assert (first_counted.fitness, first_counted.fatigue) == pytest.approx(steady(90))
    assert (first_counted.intervals_fitness, first_counted.intervals_fatigue) == (88.0, 99.0)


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
        for number in range(3):
            add_load(session, athlete, number, 100)
        add_their_day(session, athlete, 0, *steady(0))
        add_their_day(session, athlete, 1, None, 60.0)
        add_their_day(session, athlete, 2, 50.0, None)
    # The rebuild stores the bike's own series next to the one of all sports.
    store_series(engine, 2)

    with Session(engine) as session:
        days = day_comparisons(session, whose(session))

    assert [day.day for day in days] == [FIRST_DAY]


# A ride without power on day 0, which brings Intervals.icu's 50 to every series,
# and two hours at 200 W on day 90. The athlete's FTP of 200 holds that day, so
# the ride's stored load is 2 h x (200 / 200)^2 x 100 = 200. Intervals.icu used
# its FTP of 250: 2 h x (200 / 250)^2 x 100 = 2 x 0.64 x 100 = 128.
#
# Day 90 of a series is what is left of day 0 after 90 days, as in after_one,
# plus that day's own load times one step:
#   Intervals.icu's, with 128: fitness 50 x 0.023528 x e^(-90/42) + 128 x 0.023528
#                                     = 0.1380 + 3.0116 = 3.1496
#                              fatigue 50 x 0.133122 x e^(-90/7) + 128 x 0.133122
#                                     = 0.0000174 + 17.0396 = 17.0396
#   the stored series, with 200: fitness 0.1380 + 200 x 0.023528 = 4.8437
#                                fatigue 0.0000174 + 200 x 0.133122 = 26.6244
THEIRS_ON_DAY_90 = (
    after_one(90, 50)[0] + 128 * FITNESS_STEP,
    after_one(90, 50)[1] + 128 * FATIGUE_STEP,
)


def add_a_ride_on_the_athletes_ftp(session: Session, athlete: Athlete) -> None:
    """The activities above, and Intervals.icu's daily values as its own loads give them."""
    add_load(session, athlete, 0, 50)
    add_ride(
        session,
        athlete,
        "two hours on my FTP",
        on=day_number(90),
        seconds=7200,
        ftp=250,
        athlete_ftp=200,
        theirs=(200, 128),
    )
    for number in range(90):
        add_their_day(session, athlete, number, *after_one(number, 50))
    add_their_day(session, athlete, 90, *THEIRS_ON_DAY_90)


def test_with_an_ftp_of_the_athletes_the_days_are_compared_on_a_series_with_intervals_ftp(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_a_ride_on_the_athletes_ftp(session, athlete)
    store_series(engine, 90)

    with Session(engine) as session:
        stored = session.scalars(
            select(DailyLoad).where(
                DailyLoad.sport == "all", DailyLoad.local_date == day_number(90)
            )
        ).one()
        days = day_comparisons(session, whose(session))
        fitness, fatigue = compare_days(session, whose(session))

    # The stored series is 72 x 0.023528 = 1.69 above in fitness and 72 x 0.133122
    # = 9.58 above in fatigue (200 - 128 = 72): both more than the point allowed.
    assert stored.fitness - THEIRS_ON_DAY_90[0] == pytest.approx(72 * FITNESS_STEP)
    assert stored.fatigue - THEIRS_ON_DAY_90[1] == pytest.approx(72 * FATIGUE_STEP)
    assert stored.fitness - THEIRS_ON_DAY_90[0] > 1.0
    assert stored.fatigue - THEIRS_ON_DAY_90[1] > 1.0
    # The comparison holds the series built with Intervals.icu's FTP against them.
    day_90 = days[-1]
    assert (day_90.day, day_90.in_warm_up) == (day_number(90), False)
    assert (day_90.fitness, day_90.fatigue) == pytest.approx(THEIRS_ON_DAY_90)
    assert day_90.fitness_agrees
    assert day_90.fatigue_agrees
    assert (fitness, fatigue) == (Agreement(1, 1), Agreement(1, 1))


def test_with_no_ftp_of_the_athletes_the_days_compared_are_the_stored_series(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_load(session, athlete, 0, 50)
        # 1 h x (200 / 200)^2 x 100 = 100 and 0.5 h x (200 / 200)^2 x 100 = 50, stored
        # with Intervals.icu's FTP.
        add_ride(session, athlete, "an hour", on=day_number(30), seconds=3600, ftp=200)
        add_ride(session, athlete, "half an hour", on=day_number(60), seconds=1800, ftp=200)
        for number in range(91):
            add_their_day(session, athlete, number, 0.0, 0.0)
    store_series(engine, 90)

    with Session(engine) as session:
        stored = {
            row.local_date: (row.fitness, row.fatigue)
            for row in session.scalars(select(DailyLoad).where(DailyLoad.sport == "all"))
        }
        days = day_comparisons(session, whose(session))

    # Exactly the same, to the last bit, on every one of the 91 days.
    assert len(stored) == 91
    assert {day.day: (day.fitness, day.fatigue) for day in days} == stored


def test_a_ride_whose_numbers_are_of_older_formulas_brings_intervals_load_to_the_days(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # Our formula would give 1 h x (200 / 200)^2 x 100 = 100, but the
        # normalized power is due again: Intervals.icu's 90 is brought, as in
        # the stored series.
        add_ride(
            session,
            athlete,
            "due again",
            on=FIRST_DAY,
            seconds=3600,
            ftp=200,
            theirs=(200, 90),
            model_version_override=True,
        )
        add_their_day(session, athlete, 0, 0.0, 0.0)
    store_series(engine, 0)

    with Session(engine) as session:
        (day,) = day_comparisons(session, whose(session))

    # 90 x 0.023528 = 2.12 and 90 x 0.133122 = 11.98.
    assert (day.fitness, day.fatigue) == pytest.approx((90 * FITNESS_STEP, 90 * FATIGUE_STEP))


def test_the_days_compared_are_a_function_of_plain_values() -> None:
    activities = [
        ActivityLoad(day=FIRST_DAY, sport="bike", type="Ride", load=50.0),
        ActivityLoad(day=day_number(90), sport="bike", type="VirtualRide", load=128.0),
        # After the last day: left out.
        ActivityLoad(day=day_number(92), sport="bike", type="VirtualRide", load=500.0),
    ]
    theirs: dict[date, tuple[float | None, float | None]] = {
        # Before the series starts: there is no day of ours to compare it with.
        day_number(-1): (1.0, 1.0),
        **{day_number(n): after_one(n, 50) for n in range(90)},
        day_number(90): THEIRS_ON_DAY_90,
        day_number(91): (None, 3.0),
    }

    days = compare_series(activities, theirs, last_day=day_number(91))

    assert [day.day for day in days] == [day_number(n) for n in range(91)]
    # The warm-up is counted from the first day of the series: days 0 to 89.
    assert [day.in_warm_up for day in days] == [True] * 90 + [False]
    # 50 x 0.023528 = 1.18 and 50 x 0.133122 = 6.66 on day 0.
    assert (days[0].fitness, days[0].fatigue) == pytest.approx(after_one(0, 50))
    assert (days[90].fitness, days[90].fatigue) == pytest.approx(THEIRS_ON_DAY_90)
    assert all(day.fitness_agrees and day.fatigue_agrees for day in days)


def test_the_warm_up_is_counted_from_the_first_activity() -> None:
    activities = [ActivityLoad(day=day_number(10), sport="bike", type="Ride", load=100.0)]
    theirs: dict[date, tuple[float | None, float | None]] = {
        day_number(n): (0.0, 0.0) for n in range(101)
    }

    days = compare_series(activities, theirs, last_day=day_number(100))

    # The series starts on day 10, so days 10 to 99 are its warm-up and day 100 is counted.
    assert days[0].day == day_number(10)
    assert [day.day for day in days if not day.in_warm_up] == [day_number(100)]


def test_with_no_activity_up_to_the_last_day_there_are_no_days_to_compare() -> None:
    theirs: dict[date, tuple[float | None, float | None]] = {FIRST_DAY: (1.0, 1.0)}

    assert compare_series([], theirs, last_day=FIRST_DAY) == []
    activity = ActivityLoad(day=day_number(1), sport="bike", type="Ride", load=100.0)
    assert compare_series([activity], theirs, last_day=FIRST_DAY) == []


def test_every_day_must_agree_and_there_must_be_days() -> None:
    assert every_day_agrees(Agreement(compared=5, agreeing=5))
    assert not every_day_agrees(Agreement(compared=5, agreeing=4))
    assert not every_day_agrees(Agreement(compared=0, agreeing=0))


def test_load_sources_count_the_activities_whose_load_is_our_own(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "ours")
        add_ride(session, athlete, "theirs only", watts=None)
        add_ride(session, athlete, "from older formulas", model_version_override=True)
        add_ride(session, athlete, "no load at all", watts=None, theirs=(None, None))
        add_ride(session, athlete, "a copy", is_canonical=False, dedup_group_id=uuid.uuid7())

    with Session(engine) as session:
        assert count_load_sources(session, whose(session)) == (1, 3)


def test_load_sources_count_a_run_or_swim_load_of_ours_only_on_the_athletes_own_threshold(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # No streams behind it, so no formulas version: on the athlete's own
        # threshold it is ours all the same, as the daily series takes it
        # (`load_brought`). On Intervals.icu's it is stored and not brought.
        add_paced(session, athlete, "swim on their CSS", stored=(100.0, "intervals"))
        add_paced(session, athlete, "swim on the athlete's CSS", stored=(100.0, "ours"))
        add_paced(session, athlete, "run of ours", stored=(320.0, "ours"), **a_run())
        add_paced(session, athlete, "theirs only")
        add_ride(session, athlete, "from older formulas", model_version_override=True)

    with Session(engine) as session:
        assert count_load_sources(session, whose(session)) == (2, 5)


def add_by_heart_rate(
    session: Session,
    athlete: Athlete,
    intervals_id: str,
    *,
    sport: str = "bike",
    source: str,
    version: int | None = compute.MODEL_VERSION,
) -> None:
    """An activity whose stored load of ours is a heart-rate load on `source`'s heart rates."""
    local_date = date(2026, 11, 21)
    session.add(
        Activity(
            athlete_id=athlete.id,
            intervals_id=intervals_id,
            sport=sport,
            type={"bike": "Ride", "run": "Run", "swim": "Swim"}.get(sport, "Pilates"),
            start_time=datetime.combine(local_date, time(9, 0), tzinfo=UTC),
            local_date=local_date,
            raw={},
            measured_power=False,
            intervals_load=40,
            load=50.0,
            load_lthr=160.0,
            load_max_hr=190.0,
            load_rest_hr=50.0,
            load_hr_source=source,
            model_version=version,
        )
    )


def test_load_sources_count_a_heart_rate_load_of_ours_only_when_it_counts(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_by_heart_rate(session, athlete, "outdoor ride", source="ours")
        add_by_heart_rate(session, athlete, "Pilates", sport="other", source="ours")
        # A run's or a swim's counts as a heart-rate load, whatever its pace.
        add_by_heart_rate(session, athlete, "run", sport="run", source="ours")
        add_by_heart_rate(session, athlete, "on their heart rates", source="intervals")
        add_by_heart_rate(
            session, athlete, "swim of older formulas", sport="swim", source="ours", version=None
        )

    with Session(engine) as session:
        assert count_load_sources(session, whose(session)) == (3, 5)


# --- the heart-rate load -----------------------------------------------------------------------

# Intervals.icu's heart rates on the made-up activities below, in beats per minute.
LTHR, MAX_HR, REST = 160.0, 190.0, 50.0


def at_beat(beat: int, seconds: float = 3600.0) -> bytes:
    """A stored time at each heart rate: `seconds` at `beat` beats a minute, none at any other."""
    return encode_hr_time([0.0] * beat + [seconds])


def weigh(engine: Engine, athlete: Athlete, weighting: float | None) -> None:
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).hr_weighting = weighting


def add_hr(
    session: Session,
    athlete: Athlete,
    intervals_id: str,
    *,
    sport: str = "bike",
    hr_time: bytes | None = at_beat(160),
    hr_load: float | None = 100.0,
    lthr: float | None = LTHR,
    max_hr: float | None = MAX_HR,
    rest: float | None = REST,
    stored: tuple[float, float, str] | None = None,
    on: date | None = None,
    day: int = 21,
    version: int | None = compute.MODEL_VERSION,
    **values: Any,
) -> None:
    """A made-up activity with a time at each heart rate and Intervals.icu's heart-rate load.

    By default an outdoor ride of an hour at 160, Intervals.icu's LTHR: one
    hour at LTHR scores 100 whatever the weighting, against Intervals.icu's
    100. With `stored`, its stored load of ours is a heart-rate load on that
    LTHR, maximum heart rate and source; its value plays no part here.
    """
    local_date = on or date(2026, 11, day)
    session.add(
        Activity(
            athlete_id=athlete.id,
            intervals_id=intervals_id,
            sport=sport,
            type={"bike": "Ride", "run": "Run", "swim": "Swim"}.get(sport, "Pilates"),
            start_time=datetime.combine(local_date, time(8, 0), tzinfo=UTC),
            local_date=local_date,
            raw={},
            hr_time=hr_time,
            model_version=version,
            intervals_load=40,
            intervals_hr_load=hr_load,
            intervals_lthr=lthr,
            intervals_max_hr=max_hr,
            intervals_resting_hr=rest,
            load=55.0 if stored is not None else None,
            load_lthr=stored[0] if stored is not None else None,
            load_max_hr=stored[1] if stored is not None else None,
            load_rest_hr=REST if stored is not None else None,
            load_hr_source=stored[2] if stored is not None else None,
            **values,
        )
    )


# An hour at 120: x = (120 - 50) / (190 - 50) = 0.5 and xL = (160 - 50) / 140 = 110 / 140, so
# 100 x 3600 x 0.5 x 0.64 x e^(k x 0.5) / (3600 x 110/140 x 0.64 x e^(k x 110/140)).
def an_hour_at_120(k: float) -> float:
    return 100 * 0.5 * math.exp(k * 0.5) / (110 / 140 * math.exp(k * 110 / 140))


def test_heart_rate_loads_are_compared_on_intervals_heart_rates_and_the_weighting_newest_first(
    engine: Engine, athlete: Athlete
) -> None:
    weigh(engine, athlete, 1.92)
    with Session(engine) as session, session.begin():
        add_hr(session, athlete, "outdoor", day=21, name="Hills")
        # Stored on the athlete's own heart rates: they play no part in the load compared.
        add_hr(
            session,
            athlete,
            "run",
            sport="run",
            day=20,
            hr_time=at_beat(120),
            hr_load=60.0,
            stored=(170.0, 195.0, "ours"),
        )
        add_hr(session, athlete, "ride with power", day=19, measured_power=True)
        add_hr(session, athlete, "swim", sport="swim", day=18, hr_time=at_beat(160, 1800.0))
        add_hr(session, athlete, "Pilates", sport="other", day=17, hr_load=97.0)

    with Session(engine) as session:
        compared = heart_rate_comparisons(session, whose(session))

    assert [(one.intervals_id, one.group) for one in compared] == [
        ("outdoor", "outdoor_ride"),
        ("run", "run"),
        ("ride with power", "ride_with_power"),
        ("swim", "swim"),
        ("Pilates", "other"),
    ]
    outdoor, run, power, swim, pilates = compared
    assert outdoor == HeartRateComparison(
        day=date(2026, 11, 21),
        name="Hills",
        intervals_id="outdoor",
        group="outdoor_ride",
        load=pytest.approx(100.0),  # type: ignore[arg-type]
        intervals_hr_load=100.0,
        intervals_lthr=LTHR,
        intervals_max_hr=MAX_HR,
        stored_load_lthr=None,
        stored_load_max_hr=None,
        stored_load_hr_source=None,
    )
    # With the weighting of 1.92: 100 x 0.5 x e^0.96 / (0.7857 x e^1.5086) = 36.77.
    assert run.load == pytest.approx(an_hour_at_120(1.92))
    assert run.load == pytest.approx(36.77, abs=0.01)
    assert run.load_difference == pytest.approx(an_hour_at_120(1.92) - 60.0)
    assert not run.load_agrees
    assert power.load == pytest.approx(100.0)
    # Half an hour at LTHR: 50, against 100.
    assert swim.load == pytest.approx(50.0)
    assert not swim.load_agrees
    # 100 against 97: 3 points, where max(2, 3% of 97 = 2.91) is allowed.
    assert pilates.load_difference == pytest.approx(3.0)
    assert not pilates.load_agrees


def test_the_heart_rate_load_compared_takes_the_athletes_weighting(
    engine: Engine, athlete: Athlete
) -> None:
    weigh(engine, athlete, 1.67)
    with Session(engine) as session, session.begin():
        add_hr(session, athlete, "i1", hr_time=at_beat(120))

    with Session(engine) as session:
        (one,) = heart_rate_comparisons(session, whose(session))

    # 100 x 0.5 x e^0.835 / (0.7857 x e^1.3121) = 39.49.
    assert one.load == pytest.approx(an_hour_at_120(1.67))
    assert one.load == pytest.approx(39.49, abs=0.01)


def test_without_a_weighting_no_heart_rate_load_is_compared(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_hr(session, athlete, "i1")

    with Session(engine) as session:
        assert not hr_weighting_set(session, whose(session))
        assert heart_rate_comparisons(session, whose(session)) == []

    weigh(engine, athlete, 1.92)
    with Session(engine) as session:
        assert hr_weighting_set(session, whose(session))
        assert [one.intervals_id for one in heart_rate_comparisons(session, whose(session))] == [
            "i1"
        ]


@pytest.mark.parametrize(
    "values",
    [
        {"hr_load": None},
        {"hr_time": None},
        {"version": None},
        {"version": compute.MODEL_VERSION - 1},
        {"lthr": None},
        {"max_hr": None},
        {"rest": None},
        {"rest": 0.0},
        {"rest": 160.0},
        {"lthr": 190.0},
        {"lthr": math.nan},
        {"is_canonical": False, "dedup_group_id": uuid.UUID(int=1)},
        {"deleted_at": datetime(2026, 11, 22, tzinfo=UTC)},
    ],
    ids=[
        "no heart-rate load of theirs",
        "no time at each heart rate",
        "not worked out",
        "of older formulas",
        "no LTHR",
        "no maximum heart rate",
        "no resting heart rate",
        "a resting heart rate of zero",
        "a resting heart rate at LTHR",
        "an LTHR at the maximum",
        "an LTHR that is not a number",
        "a copy",
        "deleted",
    ],
)
def test_an_activity_without_what_the_heart_rate_comparison_needs_is_not_compared(
    engine: Engine, athlete: Athlete, values: dict[str, Any]
) -> None:
    weigh(engine, athlete, 1.92)
    with Session(engine) as session, session.begin():
        add_hr(session, athlete, "i1", **values)

    with Session(engine) as session:
        assert heart_rate_comparisons(session, whose(session)) == []


def test_heart_rate_loads_are_counted_per_group(engine: Engine, athlete: Athlete) -> None:
    weigh(engine, athlete, 1.92)
    with Session(engine) as session, session.begin():
        add_hr(session, athlete, "outdoor 1")
        add_hr(session, athlete, "outdoor 2", hr_load=90.0)
        add_hr(session, athlete, "run", sport="run")
        add_hr(session, athlete, "virtual ride", normalized_watts=200.0)

    with Session(engine) as session:
        counted = count_agreeing_heart_rate(heart_rate_comparisons(session, whose(session)))

    assert counted == {
        "ride_with_power": Agreement(1, 1),
        "outdoor_ride": Agreement(2, 1),
        "run": Agreement(1, 1),
        "swim": Agreement(0, 0),
        "other": Agreement(0, 0),
    }


def test_heart_rate_loads_whose_stored_load_used_other_heart_rates_are_counted(
    engine: Engine, athlete: Athlete
) -> None:
    weigh(engine, athlete, 1.92)
    with Session(engine) as session, session.begin():
        add_hr(session, athlete, "another LTHR", day=21, stored=(165.0, MAX_HR, "ours"))
        add_hr(session, athlete, "another maximum", day=20, stored=(LTHR, 195.0, "ours"))
        add_hr(session, athlete, "the same", day=19, stored=(LTHR, MAX_HR, "ours"))
        add_hr(session, athlete, "theirs", day=18, stored=(LTHR, MAX_HR, "intervals"))
        add_hr(session, athlete, "none", day=17)

    with Session(engine) as session:
        compared = heart_rate_comparisons(session, whose(session))

    assert [(one.intervals_id, one.stored_load_on_other_heart_rates) for one in compared] == [
        ("another LTHR", True),
        ("another maximum", True),
        ("the same", False),
        ("theirs", False),
        ("none", False),
    ]
    assert count_on_other_heart_rates(compared) == 2


def test_the_heart_rate_load_compared_needs_the_time_the_weighting_and_heart_rates() -> None:
    hour = at_beat(160)
    heart_rates = {"intervals_lthr": LTHR, "intervals_max_hr": MAX_HR, "intervals_resting_hr": REST}
    current = compute.MODEL_VERSION
    assert hr_comparison_load(hour, current, weighting=1.92, **heart_rates) == pytest.approx(100.0)
    assert hr_comparison_load(hour, current, weighting=None, **heart_rates) is None
    assert hr_comparison_load(None, current, weighting=1.92, **heart_rates) is None
    assert hr_comparison_load(hour, None, weighting=1.92, **heart_rates) is None
    assert hr_comparison_load(hour, current, weighting=2.0, **heart_rates) is None
    no_rest = heart_rates | {"intervals_resting_hr": None}
    assert hr_comparison_load(hour, current, weighting=1.92, **no_rest) is None


def test_the_group_of_a_heart_rate_load_follows_the_sport_and_the_power() -> None:
    assert heart_rate_group("bike", True, None) == "ride_with_power"
    assert heart_rate_group("bike", None, 200.0) == "ride_with_power"
    assert heart_rate_group("bike", False, None) == "outdoor_ride"
    assert heart_rate_group("bike", None, None) == "outdoor_ride"
    assert heart_rate_group("run", True, 200.0) == "run"
    assert heart_rate_group("swim", None, None) == "swim"
    assert heart_rate_group("other", True, 200.0) == "other"


def test_the_days_compared_take_our_heart_rate_load_for_outdoor_rides_and_other_sports(
    engine: Engine, athlete: Athlete
) -> None:
    weigh(engine, athlete, 1.92)
    with Session(engine) as session, session.begin():
        # Ours is 100 (an hour at LTHR) where Intervals.icu's load is 40.
        add_hr(session, athlete, "outdoor", on=FIRST_DAY)
        add_hr(session, athlete, "Pilates", sport="other", on=FIRST_DAY)
        # A run keeps Intervals.icu's 40, whatever its heart rates give.
        add_hr(session, athlete, "run", sport="run", on=FIRST_DAY)
        # No resting heart rate recorded: Intervals.icu's 40.
        add_hr(session, athlete, "no rest", rest=None, on=FIRST_DAY)
        add_their_day(session, athlete, 0, 0.0, 0.0)
    store_series(engine, 0)

    with Session(engine) as session:
        (day,) = day_comparisons(session, whose(session))

    # 100 + 100 + 40 + 40 = 280 on the day.
    assert (day.fitness, day.fatigue) == pytest.approx((280 * FITNESS_STEP, 280 * FATIGUE_STEP))

    weigh(engine, athlete, None)
    with Session(engine) as session:
        (day,) = day_comparisons(session, whose(session))

    # Without a weighting every one brings Intervals.icu's 40: 160.
    assert (day.fitness, day.fatigue) == pytest.approx((160 * FITNESS_STEP, 160 * FATIGUE_STEP))


# --- uploads, which Intervals.icu has no numbers of -------------------------------------------


def add_uploads(session: Session, athlete: Athlete) -> None:
    """A trainer ride, a run and an outdoor ride from files, each counting with a load of ours.

    They are of the day before the first compared, so that one that entered the days would
    move the warm-up too.
    """
    day = FIRST_DAY - timedelta(days=1)
    kinds: list[dict[str, Any]] = [
        {
            "sport": "bike",
            "type": "VirtualRide",
            "indoor": True,
            "measured_power": True,
            "normalized_watts": 200.0,
            "load": 100.0,
            "load_ftp": 200,
            "load_ftp_source": "ours",
        },
        {
            "sport": "run",
            "type": "Run",
            "distance_m": 10000.0,
            "grade_factor": 1.1,
            "load": 80.0,
            "load_pace": 300.0,
            "load_pace_source": "ours",
        },
        {
            "sport": "bike",
            "type": "Ride",
            "hr_time": at_beat(160),
            "load": 100.0,
            "load_lthr": LTHR,
            "load_max_hr": MAX_HR,
            "load_rest_hr": REST,
            "load_hr_source": "ours",
        },
    ]
    for place, kind in enumerate(kinds, start=1):
        upload = Activity(
            athlete_id=athlete.id,
            origin=FILE,
            origin_id=f"made-up:{place}",
            start_time=datetime.combine(day, time(6 + place), tzinfo=UTC),
            local_date=day,
            raw={},
            moving_seconds=3600,
            model_version=compute.MODEL_VERSION,
            **kind,
        )
        session.add(upload)
        session.flush()
        if kind["type"] == "VirtualRide":
            session.add(
                ActivityCurve(
                    activity_id=upload.id, kind="power", durations=[5], best_values=[900.0]
                )
            )


def test_uploads_change_nothing_of_what_is_compared(engine: Engine, athlete: Athlete) -> None:
    weigh(engine, athlete, 1.92)
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "ride", on=FIRST_DAY, curve={5: 600.0})
        add_paced(session, athlete, "run", **a_hilly_run())
        add_hr(session, athlete, "outdoor", on=FIRST_DAY)
        add_their_day(session, athlete, 0, 0.0, 0.0)
        add_their_day(session, athlete, 95, *THEIRS_ON_DAY_90)
    store_series(engine, 95)

    def everything() -> dict[str, list[Any]]:
        with Session(engine) as session:
            of = whose(session)
            return {
                "rides": list(ride_comparisons(session, of)),
                "runs and swims": list(paced_comparisons(session, of)),
                "grade": list(grade_adjusted_comparisons(session, of)),
                "heart rates": list(heart_rate_comparisons(session, of)),
                "curves": list(ride_curves(session, of, curves(("ride", [600] * 5)))),
                "days": list(day_comparisons(session, of)),
            }

    before = everything()
    assert all(before.values())

    with Session(engine) as session, session.begin():
        add_uploads(session, athlete)
    store_series(engine, 95)

    assert everything() == before
    with Session(engine) as session:
        # The stored series, which the other screens show, does hold them.
        first = session.scalars(select(func.min(DailyLoad.local_date))).one()
    assert first == FIRST_DAY - timedelta(days=1)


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
        # 232 W against 230, and 1 h x (231.7 / 250)^2 x 100 = 85.90 against 70.
        add_ride(session, athlete, "i2", watts=231.7, theirs=(230, 70), curve={5: 650.0})
    serve_curves(server, ("i1", [603, 398, 300, None, None]), ("i2", [652, None, None, None, None]))

    met, lines = report(engine, client)

    assert lines == [
        "Rides with our numbers and Intervals.icu's: 2",
        "Normalized power within 1 W: 1 of 2 (50%)",
        "Load with Intervals.icu's FTP within 3% or 2 points: 1 of 2 (50%);"
        " spec 8.8 asks for 95%: not met",
        "Rides whose stored load used another FTP than Intervals.icu's: 0",
        "Rides set aside from the power curve, with flagged power: 0",
        "Power curve, rides within 1% at each duration:",
        "  5 s: 2 of 2 (100%)",
        "  1 min: 1 of 1 (100%)",
        "  5 min: 1 of 1 (100%)",
        "  20 min: nothing to compare",
        "  60 min: nothing to compare",
        "Best power over all rides within 1%: 5 s yes, 1 min yes, 5 min yes, 20 min -, 60 min -;"
        " spec 8.8: met",
        "Runs compared with Intervals.icu's pace load, within 3% or 2 points: nothing to compare;"
        " reported, judged against nothing",
        "Swims compared with Intervals.icu's pace load, within 3% or 2 points: nothing to compare;"
        " reported, judged against nothing",
        "Runs and swims whose stored load used another threshold than Intervals.icu's: 0",
        "Runs' grade-adjusted pace within 2% of Intervals.icu's: nothing to compare;"
        " reported, judged against nothing",
        "Runs' pace load within 3% or 2 points, our formula on the recorded distance:"
        " nothing to compare; on the distance on the flat: nothing to compare",
        "Heart-rate load: the weighting is not set, so nothing is compared",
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
            # The odd one is 1.25 h x (200 / 250)^2 x 100 = 80 against 64; the others 64.
            seconds = 4500 if number == 0 else 3600
            add_ride(session, athlete, f"i{number}", seconds=seconds, curve={5: 600.0})
        # One activity whose load is Intervals.icu's, as for a swim: 100 on day 0.
        add_load(session, athlete, 0, 100)
        for number in range(100):
            add_their_day(session, athlete, number, *after_one(number, 100))
    # The series of all sports ends on day 99; the rides in November are after it.
    store_series(engine, 99)
    serve_curves(server, *[(f"i{number}", [600, None, None, None, None]) for number in range(20)])

    met, lines = report(engine, client)

    assert lines[2] == (
        "Load with Intervals.icu's FTP within 3% or 2 points: 19 of 20 (95%);"
        " spec 8.8 asks for 95%: met"
    )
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
        add_load(session, athlete, 0, 100)
        for number in range(99):
            add_their_day(session, athlete, number, *after_one(number, 100))
        fitness, fatigue = after_one(99, 100)
        # Ours is 2 points below theirs on day 99.
        add_their_day(session, athlete, 99, fitness + 2.0, fatigue)
    store_series(engine, 99)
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
        "Runs compared with Intervals.icu's pace load, within 3% or 2 points: nothing to compare;"
        " reported, judged against nothing",
        "Swims compared with Intervals.icu's pace load, within 3% or 2 points: nothing to compare;"
        " reported, judged against nothing",
        "Runs and swims whose stored load used another threshold than Intervals.icu's: 0",
        "Runs' grade-adjusted pace within 2% of Intervals.icu's: nothing to compare;"
        " reported, judged against nothing",
        "Runs' pace load within 3% or 2 points, our formula on the recorded distance:"
        " nothing to compare; on the distance on the flat: nothing to compare",
        "Heart-rate load: the weighting is not set, so nothing is compared",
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
        # Stored with the athlete's 200: 1 h x (231.7 / 200)^2 x 100 = 134.21. With
        # Intervals.icu's 250: 1 h x (231.7 / 250)^2 x 100 = 85.90, against its 86.
        add_ride(
            session,
            athlete,
            "i1",
            watts=231.7,
            athlete_ftp=200,
            theirs=(233, 86),
            curve={5: 612.0},
        )
    serve_curves(server, ("i1", [617, None, None, None, None]))

    _, lines = report(engine, client)

    output = "\n".join(lines)
    # The count of rides on another FTP is printed, and no FTP.
    assert "Rides whose stored load used another FTP than Intervals.icu's: 1" in lines
    measurements = ("231", "232", "233", "134", "85", "86", "200", "250", "612", "617", "i1")
    for measurement in measurements:
        assert not re.search(rf"\b{re.escape(measurement)}\b", output), measurement


def test_the_check_compares_rides_and_days_on_intervals_ftp_and_prints_counts_only(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_a_ride_on_the_athletes_ftp(session, athlete)
    store_series(engine, 90)
    serve_curves(server)

    met, lines = report(engine, client)

    assert lines == [
        "Rides with our numbers and Intervals.icu's: 1",
        "Normalized power within 1 W: 1 of 1 (100%)",
        # 128 against Intervals.icu's 128, where the stored load is 200.
        "Load with Intervals.icu's FTP within 3% or 2 points: 1 of 1 (100%);"
        " spec 8.8 asks for 95%: met",
        "Rides whose stored load used another FTP than Intervals.icu's: 1",
        "Rides set aside from the power curve, with flagged power: 0",
        "Power curve, rides within 1% at each duration:",
        "  5 s: nothing to compare",
        "  1 min: nothing to compare",
        "  5 min: nothing to compare",
        "  20 min: nothing to compare",
        "  60 min: nothing to compare",
        "Best power over all rides within 1%: 5 s -, 1 min -, 5 min -, 20 min -, 60 min -;"
        " spec 8.8: not met",
        "Runs compared with Intervals.icu's pace load, within 3% or 2 points: nothing to compare;"
        " reported, judged against nothing",
        "Swims compared with Intervals.icu's pace load, within 3% or 2 points: nothing to compare;"
        " reported, judged against nothing",
        "Runs and swims whose stored load used another threshold than Intervals.icu's: 0",
        "Runs' grade-adjusted pace within 2% of Intervals.icu's: nothing to compare;"
        " reported, judged against nothing",
        "Runs' pace load within 3% or 2 points, our formula on the recorded distance:"
        " nothing to compare; on the distance on the flat: nothing to compare",
        "Heart-rate load: the weighting is not set, so nothing is compared",
        "Activities whose load is our own: 1 of 2",
        # Day 90 agrees on the series built with 128, where the stored one does not.
        "Fitness within 1.0 after 90 days: 1 of 1 (100%); spec 8.8: met",
        "Fatigue within 1.0 after 90 days: 1 of 1 (100%); spec 8.8: met",
    ]
    assert met is False  # for want of a power curve alone
    # None of the day's values: 3.1496 and 17.0396, or the stored 4.8437 and 26.6244.
    output = "\n".join(lines)
    for value in ("3.1", "17.0", "4.8", "26.6", "128"):
        assert value not in output, value


def test_the_check_counts_runs_and_swims_apart_and_prints_no_measurement(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        # 28.935 against 29, and against 32 (3.065 points off).
        add_paced(session, athlete, "swim 1", name="Morning pool", stored=(93.0, "ours"))
        add_paced(session, athlete, "swim 2", pace_load=32.0)
        # 79.012 against 79.
        add_paced(session, athlete, "run 1", **a_run(pace_load=79.0))
        add_ride(session, athlete, "i1", curve={5: 600.0})
    serve_curves(server, ("i1", [600, None, None, None, None]))

    met, lines = report(engine, client)

    start = lines.index("Activities whose load is our own: 2 of 4") - 6
    assert lines[start : start + 3] == [
        "Runs compared with Intervals.icu's pace load, within 3% or 2 points: 1 of 1 (100%);"
        " reported, judged against nothing",
        "Swims compared with Intervals.icu's pace load, within 3% or 2 points: 1 of 2 (50%);"
        " reported, judged against nothing",
        # The first swim's CSS of 93 against Intervals.icu's 100.
        "Runs and swims whose stored load used another threshold than Intervals.icu's: 1",
    ]
    # The runs and swims change nothing in what the check returns: the ride
    # meets its rows, and there are no days.
    assert met is False
    assert lines[2].endswith(": met")
    output = "\n".join(lines)
    for measurement in ("28", "29", "32", "79", "93", "320", "Morning", "swim 1", "run 1"):
        assert not re.search(rf"\b{re.escape(measurement)}\b", output), measurement


def test_the_check_counts_heart_rate_loads_per_group_and_prints_no_measurement(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    weigh(engine, athlete, 1.92)
    with Session(engine) as session, session.begin():
        add_hr(session, athlete, "outdoor 1", name="Coffee ride", stored=(165.0, 192.0, "ours"))
        # 100 against 93.
        add_hr(session, athlete, "outdoor 2", hr_load=93.0)
        add_hr(session, athlete, "run 1", sport="run")
        add_hr(session, athlete, "swim 1", sport="swim")
        add_hr(session, athlete, "Pilates", sport="other")
        add_ride(session, athlete, "i1", curve={5: 600.0})
    serve_curves(server, ("i1", [600, None, None, None, None]))

    met, lines = report(engine, client)

    start = lines.index("Activities whose load is our own: 2 of 6") - 6
    assert lines[start : start + 6] == [
        # The ride with power has no heart-rate load of Intervals.icu's.
        "Rides with power compared with Intervals.icu's heart-rate load, within 3% or 2 points:"
        " nothing to compare; reported, judged against nothing",
        "Outdoor rides compared with Intervals.icu's heart-rate load, within 3% or 2 points:"
        " 1 of 2 (50%); reported, judged against nothing",
        "Runs compared with Intervals.icu's heart-rate load, within 3% or 2 points:"
        " 1 of 1 (100%); reported, judged against nothing",
        "Swims compared with Intervals.icu's heart-rate load, within 3% or 2 points:"
        " 1 of 1 (100%); reported, judged against nothing",
        "Other activities compared with Intervals.icu's heart-rate load, within 3% or 2 points:"
        " 1 of 1 (100%); reported, judged against nothing",
        "Activities whose stored heart-rate load used other heart rates than Intervals.icu's: 1",
    ]
    # Nothing here changes what the check returns: the ride meets its rows,
    # and there are no days.
    assert met is False
    assert lines[2].endswith(": met")
    output = "\n".join(lines)
    # Not 100, which every share of all agreeing prints.
    measurements = ("1.92", "1.67", "93", "160", "165", "190", "192", "Coffee", "outdoor")
    for measurement in measurements:
        assert not re.search(rf"\b{re.escape(measurement)}\b", output), measurement


def test_the_check_says_the_weighting_is_not_set_and_never_its_value(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_hr(session, athlete, "outdoor")

    _, lines = report(engine, client)

    assert "Heart-rate load: the weighting is not set, so nothing is compared" in lines
    assert not any("heart-rate load, within" in line for line in lines)


# --- grade-adjusted pace (step A1 of stage 5) -------------------------------------------------


def a_hilly_run(**values: Any) -> dict[str, Any]:
    """`a_run` with a grade factor of 1.1 of the current formulas and Intervals.icu's gap.

    Its pace is 3600 / 10 = 360 s/km, 360 / 1.1 = 327.2727 on the flat. Intervals.icu's
    3.05 m/s is 1000 / 3.05 = 327.8689 s/km: 0.5962 faster, within 2% (6.557). Its loads
    with Intervals.icu's 3.125 m/s: 79.012 on the recorded 10 km, and on 11 km,
    (11000 / 3600 / 3.125)^2 x 100 = 0.977778^2 x 100 = 95.6049.
    """
    return a_run(grade_factor=1.1, model_version=compute.MODEL_VERSION, intervals_gap=3.05) | values


def test_each_run_outdoors_is_compared_by_grade_adjusted_pace_and_load_newest_first(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_paced(session, athlete, "hilly", day=21, **a_hilly_run(pace_load=95.0))
        # Intervals.icu's 2.5 m/s is 400 s/km: 72.7 s slower; no load from pace.
        add_paced(
            session, athlete, "far off", day=20, **a_hilly_run(pace_load=None, intervals_gap=2.5)
        )
        # None of these is compared.
        add_paced(session, athlete, "indoors", **a_hilly_run(indoor=True))
        add_paced(session, athlete, "older", **a_hilly_run(model_version=compute.MODEL_VERSION - 1))
        add_paced(session, athlete, "no factor", **a_hilly_run(grade_factor=None))
        add_paced(session, athlete, "neither", **a_hilly_run(intervals_gap=None, pace_load=None))
        add_paced(session, athlete, "swim", grade_factor=1.1, intervals_gap=1.0)

    with Session(engine) as session:
        compared = grade_adjusted_comparisons(session, whose(session))

    assert [one.intervals_id for one in compared] == ["hilly", "far off"]
    hilly, far = compared
    assert hilly.grade_factor == 1.1
    assert hilly.grade_adjusted_pace == pytest.approx(327.2727, abs=0.0001)
    assert hilly.intervals_grade_adjusted_pace == pytest.approx(327.8689, abs=0.0001)
    assert hilly.pace_difference == pytest.approx(-0.5962, abs=0.0001)
    assert hilly.pace_agrees
    assert hilly.intervals_pace_load == 95.0
    assert hilly.load_on_recorded_distance == pytest.approx(79.0123, abs=0.0001)
    assert hilly.load_on_recorded_distance_agrees is False
    assert hilly.load_on_graded_distance == pytest.approx(95.6049, abs=0.0001)
    assert hilly.load_on_graded_distance_agrees is True
    assert far.pace_agrees is False
    assert (far.intervals_pace_load, far.load_on_recorded_distance) == (None, None)
    assert far.load_on_graded_distance_agrees is None
    assert count_grade_adjusted(compared) == (Agreement(2, 1), Agreement(1, 0), Agreement(1, 1))


def test_a_run_with_a_load_from_pace_and_no_gap_is_compared_by_its_load_alone(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_paced(session, athlete, "run", **a_hilly_run(intervals_gap=None, pace_load=79.0))

    with Session(engine) as session:
        (run,) = grade_adjusted_comparisons(session, whose(session))

    assert (run.intervals_grade_adjusted_pace, run.pace_agrees) == (None, None)
    assert run.load_on_recorded_distance_agrees is True
    assert run.load_on_graded_distance_agrees is False
    assert count_grade_adjusted([run]) == (Agreement(0, 0), Agreement(1, 1), Agreement(1, 0))


def test_the_check_prints_the_grade_adjusted_counts_and_no_measurement(
    engine: Engine, athlete: Athlete, client: IntervalsClient, server: FakeIntervals
) -> None:
    with Session(engine) as session, session.begin():
        add_paced(session, athlete, "hilly", name="Hill repeats", **a_hilly_run(pace_load=95.0))
        add_paced(session, athlete, "far off", **a_hilly_run(pace_load=None, intervals_gap=2.5))

    _, lines = report(engine, client)

    assert "Runs' grade-adjusted pace within 2% of Intervals.icu's: 1 of 2 (50%);" in "\n".join(
        lines
    )
    assert (
        "Runs' pace load within 3% or 2 points, our formula on the recorded distance:"
        " 0 of 1 (0%); on the distance on the flat: 1 of 1 (100%)"
    ) in lines
    output = "\n".join(lines)
    for measurement in ("327", "328", "95", "79", "1.1", "Hill repeats", "hilly"):
        assert measurement not in output, measurement
