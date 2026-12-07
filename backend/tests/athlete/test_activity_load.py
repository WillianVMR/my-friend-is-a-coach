"""Rebuilding the stored load of every activity from its stored numbers (spec 8.5 and 8.9).

Every value is made up. A ride's load is hours x (normalized power / FTP)^2 x
100, a run's hours x (speed / threshold speed)^2 x 100 and a swim's hours x
(speed / CSS speed)^3 x 100, worked out by hand next to each test.
"""

import threading
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select, text, update
from sqlalchemy.orm import Session

from app.athlete import thresholds
from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.availability import Sport
from app.athlete.power import load
from app.athlete.thresholds import Kind
from app.db.models import Activity, Athlete, Threshold

pytestmark = pytest.mark.db

# Noon on 22 November in São Paulo.
NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
    return athlete


def add(
    engine: Engine,
    athlete: Athlete,
    day: int,
    *,
    normalized_watts: float | None = 200.0,
    moving_seconds: int | None = 3600,
    intervals_ftp: int | None = 250,
    **values: Any,
) -> str:
    """A ride on a day of November 2026: an hour at 200 W, and Intervals.icu's FTP of 250."""
    name = f"i{uuid.uuid4().hex[:8]}"
    with Session(engine) as session, session.begin():
        session.add(
            Activity(
                athlete_id=athlete.id,
                intervals_id=name,
                sport="bike",
                type="VirtualRide",
                start_time=datetime(2026, 11, day, 10, 0, tzinfo=UTC),
                local_date=date(2026, 11, day),
                raw={},
                normalized_watts=normalized_watts,
                moving_seconds=moving_seconds,
                intervals_ftp=intervals_ftp,
                **values,
            )
        )
    return name


def confirm(
    engine: Engine,
    athlete: Athlete,
    value: float,
    valid_from: date,
    *,
    sport: Sport = "bike",
    kind: Kind = "ftp",
    now: datetime = NOW,
) -> None:
    with Session(engine) as session, session.begin():
        thresholds.confirm(
            session,
            athlete,
            sport=sport,
            kind=kind,
            value=value,
            valid_from=valid_from,
            source="manual",
            now=now,
        )


def stored(engine: Engine, name: str) -> tuple[object, object, object]:
    """An activity's load of ours, the FTP it was worked out with, and whose.

    As objects, so that a load can be compared with `pytest.approx`.
    """
    with Session(engine) as session:
        activity = session.scalars(select(Activity).where(Activity.intervals_id == name)).one()
        return activity.load, activity.load_ftp, activity.load_ftp_source


def updated(engine: Engine) -> dict[str, datetime]:
    with Session(engine) as session:
        return {
            row.intervals_id: row.updated_at
            for row in session.execute(select(Activity.intervals_id, Activity.updated_at))
        }


def november(day: int) -> date:
    return date(2026, 11, day)


# --- which FTP, and what load ------------------------------------------------------------------


def test_without_a_confirmed_ftp_a_ride_goes_by_intervals_icus(
    engine: Engine, athlete: Athlete
) -> None:
    ride = add(engine, athlete, 20)

    assert rebuild_activity_loads(engine) == 1

    # 1 h x (200 / 250)^2 x 100 = 64.
    assert stored(engine, ride) == (pytest.approx(64.0), 250, "intervals")


def test_a_confirmed_ftp_reaches_the_rides_from_its_first_day_on(
    engine: Engine, athlete: Athlete
) -> None:
    confirm(engine, athlete, 200, november(20))
    before = add(engine, athlete, 19)
    on_the_day = add(engine, athlete, 20)
    after = add(engine, athlete, 21, normalized_watts=240.0, moving_seconds=1800)

    assert rebuild_activity_loads(engine) == 3

    # 1 h x (200 / 250)^2 x 100 = 64, with Intervals.icu's FTP: none of the
    # athlete's held yet.
    assert stored(engine, before) == (pytest.approx(64.0), 250, "intervals")
    # 1 h x (200 / 200)^2 x 100 = 100.
    assert stored(engine, on_the_day) == (pytest.approx(100.0), 200, "ours")
    # 0.5 h x (240 / 200)^2 x 100 = 72.
    assert stored(engine, after) == (pytest.approx(72.0), 200, "ours")


def test_the_athletes_ftp_is_used_where_intervals_icu_recorded_none(
    engine: Engine, athlete: Athlete
) -> None:
    confirm(engine, athlete, 200, november(20))
    ride = add(engine, athlete, 20, intervals_ftp=None)

    rebuild_activity_loads(engine)

    # 1 h x (200 / 200)^2 x 100 = 100.
    assert stored(engine, ride) == (pytest.approx(100.0), 200, "ours")


def test_the_formulas_version_plays_no_part(engine: Engine, athlete: Athlete) -> None:
    # Whether a load of ours is used is for `load_brought` to say, not for
    # the rebuild: it keeps every stored load what its numbers give.
    ride = add(engine, athlete, 20, model_version=None)

    rebuild_activity_loads(engine)

    assert stored(engine, ride) == (pytest.approx(64.0), 250, "intervals")


# --- written only where it differs -------------------------------------------------------------


def test_a_second_run_writes_nothing(engine: Engine, athlete: Athlete) -> None:
    confirm(engine, athlete, 200, november(20))
    add(engine, athlete, 19)
    add(engine, athlete, 20)
    rebuild_activity_loads(engine)
    before = updated(engine)

    assert rebuild_activity_loads(engine) == 0

    assert updated(engine) == before


def test_a_load_that_is_already_what_its_numbers_give_is_not_written(
    engine: Engine, athlete: Athlete
) -> None:
    # As the pass stored it and the migration completed it: worked out from
    # the same stored numbers, and compared exactly.
    ride = add(
        engine,
        athlete,
        20,
        normalized_watts=203.7,
        moving_seconds=3725,
        load=load(3725, 203.7, 250),
        load_ftp=250,
        load_ftp_source="intervals",
    )
    before = updated(engine)

    assert rebuild_activity_loads(engine) == 0

    assert updated(engine) == before
    assert stored(engine, ride) == (load(3725, 203.7, 250), 250, "intervals")


def test_an_ftp_confirmed_for_an_earlier_first_day_rewrites_the_rides_it_reaches_only(
    engine: Engine, athlete: Athlete
) -> None:
    confirm(engine, athlete, 200, november(20))
    earlier = add(engine, athlete, 10)
    reached = [add(engine, athlete, 15), add(engine, athlete, 17)]
    later = [add(engine, athlete, 20), add(engine, athlete, 21)]
    rebuild_activity_loads(engine)
    before = updated(engine)

    # Confirmed afterwards, to hold from the 15th: until the 20th, when the
    # value confirmed first takes over again.
    confirm(engine, athlete, 225, november(15), now=NOW + timedelta(hours=1))
    written = rebuild_activity_loads(engine)

    assert written == 2
    after = updated(engine)
    assert {name for name in after if after[name] != before[name]} == set(reached)
    # 1 h x (200 / 225)^2 x 100 = 6400 / 81 = 79.01...
    for ride in reached:
        assert stored(engine, ride) == (pytest.approx(6400 / 81), 225, "ours")
    assert stored(engine, earlier) == (pytest.approx(64.0), 250, "intervals")
    for ride in later:
        assert stored(engine, ride) == (pytest.approx(100.0), 200, "ours")


def test_an_activity_without_normalized_power_has_no_load_of_ours(
    engine: Engine, athlete: Athlete
) -> None:
    never = add(engine, athlete, 19, normalized_watts=None)
    # Its normalized power was cleared, by streams read again without power.
    lost = add(
        engine,
        athlete,
        20,
        normalized_watts=None,
        load=64.0,
        load_ftp=250,
        load_ftp_source="intervals",
    )

    assert rebuild_activity_loads(engine) == 1

    assert stored(engine, never) == (None, None, None)
    assert stored(engine, lost) == (None, None, None)


@pytest.mark.parametrize(
    "numbers",
    [
        pytest.param({"intervals_ftp": None}, id="no FTP from either side"),
        pytest.param({"intervals_ftp": 0}, id="Intervals.icu's zero for no FTP"),
        pytest.param({"moving_seconds": None}, id="no moving time"),
        pytest.param({"moving_seconds": 0}, id="a moving time of zero"),
    ],
)
def test_without_an_ftp_or_a_moving_time_there_is_no_load_of_ours(
    engine: Engine, athlete: Athlete, numbers: dict[str, Any]
) -> None:
    # A value left from before, so that clearing it shows.
    ride = add(engine, athlete, 20, load=64.0, load_ftp=250, load_ftp_source="intervals", **numbers)

    assert rebuild_activity_loads(engine) == 1

    assert stored(engine, ride) == (None, None, None)


def test_a_copy_set_aside_and_a_deleted_activity_are_kept_right_too(
    engine: Engine, athlete: Athlete
) -> None:
    # Either may count again tomorrow.
    confirm(engine, athlete, 200, november(20))
    copy = add(engine, athlete, 20, is_canonical=False, dedup_group_id=uuid.uuid7())
    deleted = add(engine, athlete, 21, deleted_at=NOW)

    assert rebuild_activity_loads(engine) == 2

    # 1 h x (200 / 200)^2 x 100 = 100.
    assert stored(engine, copy) == (pytest.approx(100.0), 200, "ours")
    assert stored(engine, deleted) == (pytest.approx(100.0), 200, "ours")


def test_each_athlete_goes_by_their_own_ftps(engine: Engine, athlete: Athlete) -> None:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Someone Else", timezone="Europe/Lisbon")
        session.add(other)
    confirm(engine, athlete, 200, november(20))
    confirm(engine, other, 225, november(18))
    mine = add(engine, athlete, 19)
    theirs = add(engine, other, 19)

    rebuild_activity_loads(engine)

    # Mine on the 19th: none of my FTPs held, 1 h x (200 / 250)^2 x 100 = 64.
    assert stored(engine, mine) == (pytest.approx(64.0), 250, "intervals")
    # Theirs: 1 h x (200 / 225)^2 x 100 = 6400 / 81.
    assert stored(engine, theirs) == (pytest.approx(6400 / 81), 225, "ours")


def test_a_confirmed_heart_rate_changes_no_load(engine: Engine, athlete: Athlete) -> None:
    ride = add(engine, athlete, 20)
    rebuild_activity_loads(engine)
    before = updated(engine)

    confirm(engine, athlete, 172, november(1), kind="lthr")
    confirm(engine, athlete, 190, november(1), kind="max_hr")

    assert rebuild_activity_loads(engine) == 0
    assert updated(engine) == before
    assert stored(engine, ride) == (pytest.approx(64.0), 250, "intervals")


def test_the_runs_and_the_swims_thresholds_change_no_rides_load(
    engine: Engine, athlete: Athlete
) -> None:
    ride = add(engine, athlete, 20)
    rebuild_activity_loads(engine)
    before = updated(engine)

    confirm(engine, athlete, 245, november(1), sport="run", kind="threshold_pace")
    confirm(engine, athlete, 172, november(1), sport="run", kind="lthr")
    confirm(engine, athlete, 100.5, november(1), sport="swim", kind="css")
    confirm(engine, athlete, 150, november(1), sport="swim", kind="lthr")
    confirm(engine, athlete, 180, november(1), sport="swim", kind="max_hr")

    assert rebuild_activity_loads(engine) == 0
    assert updated(engine) == before
    assert stored(engine, ride) == (pytest.approx(64.0), 250, "intervals")


def test_a_rides_load_reads_the_bikes_ftp_and_no_other_sports(
    engine: Engine, athlete: Athlete
) -> None:
    # An FTP for the run is no threshold the application stores; written here
    # by hand, from before the bike's, it must still not reach a ride.
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=athlete.id,
                sport="run",
                kind="ftp",
                value=160.0,
                source="manual",
                valid_from=november(1),
                confirmed_at=NOW,
            )
        )
    confirm(engine, athlete, 200, november(20))
    before = add(engine, athlete, 19)
    on_the_day = add(engine, athlete, 20)

    assert rebuild_activity_loads(engine) == 2

    # Before the bike's FTP, Intervals.icu's: 1 h x (200 / 250)^2 x 100 = 64.
    assert stored(engine, before) == (pytest.approx(64.0), 250, "intervals")
    # From it, the bike's: 1 h x (200 / 200)^2 x 100 = 100.
    assert stored(engine, on_the_day) == (pytest.approx(100.0), 200, "ours")


# --- runs and swims -------------------------------------------------------------------------


def add_paced(
    engine: Engine,
    athlete: Athlete,
    day: int,
    sport: str,
    *,
    moving_seconds: int | None = 3600,
    distance_m: float | None,
    intervals_threshold_pace: float | None = None,
    **values: Any,
) -> str:
    """A run or a swim on a day of November 2026."""
    name = f"i{uuid.uuid4().hex[:8]}"
    with Session(engine) as session, session.begin():
        session.add(
            Activity(
                athlete_id=athlete.id,
                intervals_id=name,
                sport=sport,
                type={"run": "Run", "swim": "Swim"}.get(sport, "Walk"),
                start_time=datetime(2026, 11, day, 7, 0, tzinfo=UTC),
                local_date=date(2026, 11, day),
                raw={},
                moving_seconds=moving_seconds,
                distance_m=distance_m,
                intervals_threshold_pace=intervals_threshold_pace,
                **values,
            )
        )
    return name


def paced(engine: Engine, name: str) -> tuple[object, ...]:
    """An activity's load of ours, its FTP and whose, its threshold pace and whose."""
    with Session(engine) as session:
        activity = session.scalars(select(Activity).where(Activity.intervals_id == name)).one()
        return (
            activity.load,
            activity.load_ftp,
            activity.load_ftp_source,
            activity.load_pace,
            activity.load_pace_source,
        )


def test_a_swim_with_only_intervals_icus_threshold_goes_by_it(
    engine: Engine, athlete: Athlete
) -> None:
    # Intervals.icu's 1.25 m/s is 100 / 1.25 = 80 s per 100 m. An hour over
    # 4,050 m is 1.125 m/s: 1 x (1.125 / 1.25)^3 x 100 = 0.9^3 x 100 = 72.9.
    swim = add_paced(engine, athlete, 20, "swim", distance_m=4050.0, intervals_threshold_pace=1.25)

    assert rebuild_activity_loads(engine) == 1

    assert paced(engine, swim) == (pytest.approx(72.9), None, None, 80.0, "intervals")


def test_a_run_goes_by_the_athletes_threshold_pace_over_intervals_icus(
    engine: Engine, athlete: Athlete
) -> None:
    confirm(engine, athlete, 250, november(1), sport="run", kind="threshold_pace")
    # 250 s/km is 4 m/s. 45 minutes over 9,720 m is 3.6 m/s:
    # 0.75 x (3.6 / 4)^2 x 100 = 0.75 x 0.81 x 100 = 60.75.
    run = add_paced(
        engine,
        athlete,
        20,
        "run",
        moving_seconds=2700,
        distance_m=9720.0,
        intervals_threshold_pace=3.0,
    )

    assert rebuild_activity_loads(engine) == 1

    assert paced(engine, run) == (pytest.approx(60.75), None, None, 250.0, "ours")


def test_a_swim_goes_by_the_athletes_css(engine: Engine, athlete: Athlete) -> None:
    confirm(engine, athlete, 100.5, november(1), sport="swim", kind="css")
    # 1,800 m in 1,809 s is exactly 100.5 s per 100 m: 1809 / 3600 x 1^3 x 100.
    swim = add_paced(engine, athlete, 20, "swim", moving_seconds=1809, distance_m=1800.0)

    assert rebuild_activity_loads(engine) == 1

    assert paced(engine, swim) == (pytest.approx(1809 / 36), None, None, 100.5, "ours")


def test_a_run_without_a_threshold_from_either_side_has_no_load_of_ours(
    engine: Engine, athlete: Athlete
) -> None:
    # A heart rate of the run, and a swim's CSS and heart rates, are no threshold
    # for its load.
    confirm(engine, athlete, 172, november(1), sport="run", kind="lthr")
    confirm(engine, athlete, 100.5, november(1), sport="swim", kind="css")
    confirm(engine, athlete, 150, november(1), sport="swim", kind="lthr")
    confirm(engine, athlete, 180, november(1), sport="swim", kind="max_hr")
    never = add_paced(engine, athlete, 20, "run", distance_m=10_000.0)
    zero = add_paced(engine, athlete, 21, "run", distance_m=10_000.0, intervals_threshold_pace=0.0)

    assert rebuild_activity_loads(engine) == 0

    assert paced(engine, never) == (None, None, None, None, None)
    assert paced(engine, zero) == (None, None, None, None, None)


@pytest.mark.parametrize(
    "numbers",
    [
        pytest.param({"distance_m": None}, id="no distance"),
        pytest.param({"distance_m": 0.0}, id="a distance of zero"),
        pytest.param({"distance_m": 2000.0, "moving_seconds": None}, id="no moving time"),
        pytest.param({"distance_m": 2000.0, "moving_seconds": 0}, id="a moving time of zero"),
    ],
)
def test_a_swim_without_a_distance_or_a_moving_time_has_no_load_of_ours(
    engine: Engine, athlete: Athlete, numbers: dict[str, Any]
) -> None:
    # A value left from before, so that clearing it shows.
    swim = add_paced(
        engine,
        athlete,
        20,
        "swim",
        intervals_threshold_pace=1.25,
        load=50.0,
        load_pace=80.0,
        load_pace_source="intervals",
        **numbers,
    )

    assert rebuild_activity_loads(engine) == 1

    assert paced(engine, swim) == (None, None, None, None, None)


def test_a_threshold_pace_confirmed_later_for_an_earlier_day_reaches_the_runs_from_that_day(
    engine: Engine, athlete: Athlete
) -> None:
    # An hour over 14,400 m is 4 m/s. Intervals.icu's 4 m/s is 250 s/km: 100.
    before = add_paced(engine, athlete, 9, "run", distance_m=14_400.0, intervals_threshold_pace=4.0)
    reached = [
        add_paced(engine, athlete, day, "run", distance_m=14_400.0, intervals_threshold_pace=4.0)
        for day in (10, 21)
    ]
    rebuild_activity_loads(engine)
    confirm(engine, athlete, 240, november(15), sport="run", kind="threshold_pace", now=NOW)
    # Confirmed after the one above, for an earlier first day.
    confirm(
        engine,
        athlete,
        200,
        november(10),
        sport="run",
        kind="threshold_pace",
        now=NOW + timedelta(minutes=1),
    )

    assert rebuild_activity_loads(engine) == 2

    assert paced(engine, before) == (pytest.approx(100.0), None, None, 250.0, "intervals")
    # From the 10th, 200 s/km is 5 m/s: 1 x (4 / 5)^2 x 100 = 64.
    assert paced(engine, reached[0]) == (pytest.approx(64.0), None, None, 200.0, "ours")
    # From the 15th, 240 s/km is 1000 / 240 m/s: 1 x (4 x 240 / 1000)^2 x 100 = 92.16.
    assert paced(engine, reached[1]) == (pytest.approx(92.16), None, None, 240.0, "ours")


def test_a_ride_is_unchanged_beside_runs_and_swims(engine: Engine, athlete: Athlete) -> None:
    confirm(engine, athlete, 250, november(1), sport="run", kind="threshold_pace")
    confirm(engine, athlete, 100.0, november(1), sport="swim", kind="css")
    ride = add(engine, athlete, 20)
    add_paced(engine, athlete, 20, "run", distance_m=14_400.0)
    add_paced(engine, athlete, 21, "swim", distance_m=3600.0)

    assert rebuild_activity_loads(engine) == 3

    # 1 h x (200 / 250)^2 x 100 = 64, with no pace beside it.
    assert paced(engine, ride) == (pytest.approx(64.0), 250, "intervals", None, None)


def test_a_second_rebuild_of_runs_and_swims_writes_nothing(
    engine: Engine, athlete: Athlete
) -> None:
    confirm(engine, athlete, 245, november(1), sport="run", kind="threshold_pace")
    add_paced(engine, athlete, 20, "run", moving_seconds=3001, distance_m=12_345.6)
    add_paced(
        engine,
        athlete,
        21,
        "swim",
        moving_seconds=2003,
        distance_m=2222.2,
        intervals_threshold_pace=1.17,
    )
    add_paced(engine, athlete, 22, "swim", distance_m=None, intervals_threshold_pace=1.17)
    assert rebuild_activity_loads(engine) == 2
    before = updated(engine)

    assert rebuild_activity_loads(engine) == 0

    assert updated(engine) == before


def test_another_sport_has_no_load_of_ours(engine: Engine, athlete: Athlete) -> None:
    confirm(engine, athlete, 245, november(1), sport="run", kind="threshold_pace")
    other = add_paced(engine, athlete, 20, "other", distance_m=5000.0, intervals_threshold_pace=2.0)

    assert rebuild_activity_loads(engine) == 0

    assert paced(engine, other) == (None, None, None, None, None)


# --- one at a time -----------------------------------------------------------------------------


def test_a_rebuild_waits_for_one_running_and_then_reads_what_it_left(
    engine: Engine, athlete: Athlete
) -> None:
    # Skipping would be wrong here: the other one may have read the thresholds
    # before an FTP was confirmed, and this one is what brings it in.
    ride = add(engine, athlete, 20)
    answers: list[int] = []
    waiting = threading.Thread(target=lambda: answers.append(rebuild_activity_loads(engine)))

    with engine.connect() as other:
        with other.begin():
            other.execute(text("select pg_advisory_xact_lock(hashtext('athlete-activity-load'))"))
            waiting.start()
            waiting.join(timeout=1.0)
            assert waiting.is_alive()
            # Confirmed, and committed with the lock released, while the
            # waiting rebuild has read nothing yet.
            other.execute(
                insert(Threshold).values(
                    athlete_id=athlete.id,
                    sport="bike",
                    kind="ftp",
                    value=200,
                    source="manual",
                    valid_from=november(20),
                    confirmed_at=NOW,
                )
            )
        waiting.join(timeout=10.0)

    assert not waiting.is_alive()
    assert answers == [1]
    # 1 h x (200 / 200)^2 x 100 = 100.
    assert stored(engine, ride) == (pytest.approx(100.0), 200, "ours")


def test_it_writes_nothing_but_the_load_columns(engine: Engine, athlete: Athlete) -> None:
    ride = add(engine, athlete, 20, intervals_load=58)
    with engine.begin() as connection:
        connection.execute(update(Activity).values(model_version=None))

    rebuild_activity_loads(engine)

    with Session(engine) as session:
        activity = session.scalars(select(Activity).where(Activity.intervals_id == ride)).one()
        assert (activity.normalized_watts, activity.intervals_load, activity.model_version) == (
            200.0,
            58,
            None,
        )
