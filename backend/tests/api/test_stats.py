"""What the Statistics screen reads (spec 4.3 and 16). Every number here is made up."""

import math
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION
from app.athlete.daily import rebuild_daily_load
from app.db.models import (
    Activity,
    ActivityCurve,
    ActivityFlag,
    Athlete,
    DailyLoad,
    WellnessDay,
)
from app.ingestion.encoding import encode_hr_time
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.accounts import whose
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion.fake import API_KEY, FakeIntervals

pytestmark = pytest.mark.db

LOAD = "/api/v1/stats/load"
POWER_CURVE = "/api/v1/stats/power-curve"
DATA_CHECK = "/api/v1/stats/data-check"
CURVE_CHECK = "/api/v1/stats/data-check/power-curve"

# Noon on 30 November where the athlete lives (America/Sao_Paulo, three hours behind UTC).
NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
TODAY = date(2026, 11, 30)

FIRST_DAY = date(2026, 1, 1)


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def anonymous(migrated_database: str, server: FakeIntervals) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in.

    It is noon on TODAY, and Intervals.icu is a stand-in.
    """
    app = create_app(make_settings(database_url=migrated_database, intervals_api_key=API_KEY))
    app.state.clock = lambda: NOW
    app.state.intervals_client_factory = lambda key: IntervalsClient(
        key.get_secret_value(), transport=httpx2.MockTransport(server.handle), sleep=server.sleep
    )
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def add_day(
    session: Session,
    athlete: Athlete,
    number: int,
    *,
    sport: str = "all",
    load: float = 0.0,
    fitness: float = 50.0,
    fatigue: float = 60.0,
) -> None:
    """Day `number` of a stored series, counted from FIRST_DAY."""
    session.add(
        DailyLoad(
            athlete_id=athlete.id,
            local_date=FIRST_DAY + timedelta(days=number),
            sport=sport,
            load=load,
            fitness_load=load,
            fitness=fitness,
            fatigue=fatigue,
            form=fitness - fatigue,
        )
    )


# --- load, fitness, fatigue and form ----------------------------------------------------------


def test_the_series_needs_a_login(anonymous: TestClient) -> None:
    assert anonymous.get(LOAD).status_code == 401


def test_before_the_first_sync_there_is_no_series(api: TestClient) -> None:
    response = api.get(LOAD)

    assert response.status_code == 200
    assert response.json() == {
        "sport": "all",
        "sports": [],
        "first_day": None,
        "last_day": None,
        "days": [],
    }


def test_the_series_of_all_sports_comes_oldest_day_first(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # Stored in no particular order.
        add_day(session, athlete, 1, load=0.0, fitness=2.0, fatigue=11.5)
        add_day(session, athlete, 0, load=80.0, fitness=2.5, fatigue=13.0)

    body = api.get(LOAD).json()

    assert body["sport"] == "all"
    assert body["first_day"] == "2026-01-01"
    assert body["last_day"] == "2026-01-02"
    assert body["days"] == [
        {
            "day": "2026-01-01",
            "load": 80.0,
            "fitness": 2.5,
            "fatigue": 13.0,
            "form": -10.5,
            "ramp": 2.5,
        },
        {
            "day": "2026-01-02",
            "load": 0.0,
            "fitness": 2.0,
            "fatigue": 11.5,
            "form": -9.5,
            "ramp": 2.0,
        },
    ]


def test_ramp_is_the_change_in_fitness_over_seven_days(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(9):
            add_day(session, athlete, number, fitness=10.0 + 2 * number)

    days = api.get(LOAD).json()["days"]

    # Day 7 against day 0, day 8 against day 1.
    assert [day["ramp"] for day in days[7:]] == [14.0, 14.0]
    # The first week is measured against the zero every series starts from.
    assert days[6]["ramp"] == 22.0


def test_one_sport_can_be_asked_for_and_the_series_there_are_are_listed(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_day(session, athlete, 0, fitness=5.0)
        add_day(session, athlete, 0, sport="swim", fitness=1.0)
        add_day(session, athlete, 0, sport="bike", fitness=4.0)

    body = api.get(LOAD, params={"sport": "bike"}).json()

    assert body["sport"] == "bike"
    # All sports together first, then the sports by name.
    assert body["sports"] == ["all", "bike", "swim"]
    assert [day["fitness"] for day in body["days"]] == [4.0]


def test_a_sport_without_a_series_has_no_days(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_day(session, athlete, 0)

    body = api.get(LOAD, params={"sport": "run"}).json()

    assert body["sports"] == ["all"]
    assert body["first_day"] is None
    assert body["days"] == []


def test_a_period_can_be_asked_for_and_ramp_still_looks_before_it(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(12):
            add_day(session, athlete, number, fitness=10.0 + number)

    body = api.get(LOAD, params={"from": "2026-01-09", "to": "2026-01-10"}).json()

    assert [day["day"] for day in body["days"]] == ["2026-01-09", "2026-01-10"]
    # 9 January is day 8: measured against day 1, which the period leaves out.
    assert [day["ramp"] for day in body["days"]] == [7.0, 7.0]
    # The first and last day are those of the stored series, not of the period.
    assert body["first_day"] == "2026-01-01"
    assert body["last_day"] == "2026-01-12"


def test_a_period_can_be_open_at_either_end(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(4):
            add_day(session, athlete, number)

    since = api.get(LOAD, params={"from": "2026-01-03"}).json()
    until = api.get(LOAD, params={"to": "2026-01-02"}).json()

    assert [day["day"] for day in since["days"]] == ["2026-01-03", "2026-01-04"]
    assert [day["day"] for day in until["days"]] == ["2026-01-01", "2026-01-02"]


def test_an_unknown_sport_is_refused(api: TestClient) -> None:
    assert api.get(LOAD, params={"sport": "chess"}).status_code == 422


def test_a_period_that_ends_before_it_starts_is_refused(api: TestClient) -> None:
    response = api.get(LOAD, params={"from": "2026-02-01", "to": "2026-01-01"})

    assert response.status_code == 422


# --- power curve ------------------------------------------------------------------------------


def add_ride(
    session: Session,
    athlete: Athlete,
    name: str,
    days_ago: int,
    curve: dict[int, float] | None,
    **values: object,
) -> None:
    """A ride `days_ago` days before TODAY, with its best watts by duration in seconds."""
    day = TODAY - timedelta(days=days_ago)
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id=name,
        sport="bike",
        type="VirtualRide",
        name=name,
        start_time=datetime(day.year, day.month, day.day, 10, 0, tzinfo=UTC),
        local_date=day,
        raw={},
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


def test_the_power_curve_needs_a_login(anonymous: TestClient) -> None:
    assert anonymous.get(POWER_CURVE).status_code == 401


def test_before_the_first_sync_there_is_no_power_curve(api: TestClient) -> None:
    response = api.get(POWER_CURVE)

    assert response.status_code == 200
    assert response.json() == {"today": None, "curves": []}


def test_the_power_curve_comes_for_the_last_90_days_the_90_before_and_all_time(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "this week", 2, {5: 700.0, 60: 380.0})
        add_ride(session, athlete, "last month", 40, {5: 650.0, 60: 410.0, 1200: 250.0})
        add_ride(session, athlete, "in the summer", 100, {5: 720.0, 60: 400.0})
        add_ride(session, athlete, "long ago", 300, {5: 600.0, 60: 430.0, 3600: 200.0})

    body = api.get(POWER_CURVE).json()

    assert body["today"] == "2026-11-30"
    last, previous, all_time = body["curves"]
    assert last == {
        "window": "last_90_days",
        "first_day": "2026-09-02",
        "last_day": "2026-11-30",
        "rides": 2,
        "points": [
            {"seconds": 5, "watts": 700.0, "day": "2026-11-28"},
            {"seconds": 60, "watts": 410.0, "day": "2026-10-21"},
            {"seconds": 1200, "watts": 250.0, "day": "2026-10-21"},
        ],
    }
    assert previous == {
        "window": "previous_90_days",
        "first_day": "2026-06-04",
        "last_day": "2026-09-01",
        "rides": 1,
        "points": [
            {"seconds": 5, "watts": 720.0, "day": "2026-08-22"},
            {"seconds": 60, "watts": 400.0, "day": "2026-08-22"},
        ],
    }
    assert all_time == {
        "window": "all_time",
        "first_day": None,
        "last_day": None,
        "rides": 4,
        "points": [
            {"seconds": 5, "watts": 720.0, "day": "2026-08-22"},
            {"seconds": 60, "watts": 430.0, "day": "2026-02-03"},
            {"seconds": 1200, "watts": 250.0, "day": "2026-10-21"},
            {"seconds": 3600, "watts": 200.0, "day": "2026-02-03"},
        ],
    }


def test_only_rides_that_count_and_have_a_curve_are_in_the_power_curve(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_ride(session, athlete, "counted", 5, {5: 500.0})
        add_ride(session, athlete, "deleted", 4, {5: 900.0}, deleted_at=NOW)
        add_ride(
            session, athlete, "a copy", 3, {5: 900.0}, is_canonical=False, dedup_group_id=athlete.id
        )
        add_ride(session, athlete, "outdoors, no curve", 2, None)

    last, _, all_time = api.get(POWER_CURVE).json()["curves"]

    assert last["rides"] == all_time["rides"] == 1
    assert last["points"] == [{"seconds": 5, "watts": 500.0, "day": "2026-11-25"}]


def test_an_athlete_without_a_ride_with_power_has_three_empty_curves(
    api: TestClient, athlete: Athlete
) -> None:
    body = api.get(POWER_CURVE).json()

    assert body["today"] == "2026-11-30"
    assert [(curve["window"], curve["rides"], curve["points"]) for curve in body["curves"]] == [
        ("last_90_days", 0, []),
        ("previous_90_days", 0, []),
        ("all_time", 0, []),
    ]


def test_the_periods_end_today_on_the_athletes_own_calendar(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Half past one at night in UTC on 1 December: still 30 November in Sao Paulo.
    api.app.state.clock = lambda: datetime(2026, 12, 1, 1, 30, tzinfo=UTC)  # type: ignore[attr-defined]
    with Session(engine) as session, session.begin():
        # 2 September is the 90th day back from 30 November, and the 91st from 1 December.
        add_ride(session, athlete, "on the edge", 89, {5: 500.0})

    body = api.get(POWER_CURVE).json()

    assert body["today"] == "2026-11-30"
    assert body["curves"][0]["rides"] == 1
    assert body["curves"][1]["rides"] == 0


# --- data check: our numbers next to Intervals.icu's ------------------------------------------


def add_their_day(
    session: Session, athlete: Athlete, number: int, fitness: float | None, fatigue: float | None
) -> None:
    """Intervals.icu's own fitness and fatigue for day `number`."""
    session.add(
        WellnessDay(
            athlete_id=athlete.id,
            local_date=FIRST_DAY + timedelta(days=number),
            intervals_fitness=fitness,
            intervals_fatigue=fatigue,
        )
    )


def add_activity(
    session: Session, athlete: Athlete, name: str, *, ours: float | None, theirs: int | None
) -> None:
    """An activity with a load of ours, of Intervals.icu's, or both."""
    session.add(
        Activity(
            athlete_id=athlete.id,
            intervals_id=name,
            sport="bike",
            type="VirtualRide",
            start_time=datetime(2026, 1, 1, 10, 0, tzinfo=UTC),
            local_date=FIRST_DAY,
            raw={},
            load=ours,
            model_version=MODEL_VERSION if ours is not None else None,
            intervals_load=theirs,
        )
    )


def add_load(session: Session, athlete: Athlete, number: int, load: int) -> None:
    """An activity on day `number` that brings Intervals.icu's load alone: a ride without power."""
    day = FIRST_DAY + timedelta(days=number)
    session.add(
        Activity(
            athlete_id=athlete.id,
            intervals_id=f"no power {number}",
            sport="bike",
            type="Ride",
            start_time=datetime(day.year, day.month, day.day, 10, 0, tzinfo=UTC),
            local_date=day,
            raw={},
            intervals_load=load,
        )
    )


def store_series(engine: Engine, last: int) -> None:
    """Store the daily series as the rebuild leaves it, from the stored loads, up to day `last`."""
    day = FIRST_DAY + timedelta(days=last)
    # Three in the afternoon in UTC is noon of that day where the athlete lives.
    rebuild_daily_load(
        engine, whose(engine), now=datetime(day.year, day.month, day.day, 15, 0, tzinfo=UTC)
    )


# What one day adds: 1 - e^(-1/42) of the gap to fitness, 1 - e^(-1/7) to fatigue (spec 8.6).
FITNESS_STEP = 1 - math.exp(-1 / 42)  # 0.023528
FATIGUE_STEP = 1 - math.exp(-1 / 7)  # 0.133122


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


def test_the_data_check_needs_a_login(anonymous: TestClient) -> None:
    assert anonymous.get(DATA_CHECK).status_code == 401


def test_with_nothing_stored_the_data_check_compares_nothing_and_is_not_met(
    api: TestClient,
) -> None:
    response = api.get(DATA_CHECK)

    assert response.status_code == 200
    nothing = {"compared": 0, "agreeing": 0, "met": False}
    assert response.json() == {
        "model_version": MODEL_VERSION,
        "load_sources": {"ours": 0, "total": 0},
        "daily": {
            "tolerance": 1.0,
            "warm_up_days": 90,
            "fitness": nothing,
            "fatigue": nothing,
            "days": [],
        },
        "rides": {
            "normalized_power_tolerance_watts": 1,
            "load_tolerance_share": 0.03,
            "load_tolerance_points": 2.0,
            "load_required_share": 0.95,
            "normalized_power": {"compared": 0, "agreeing": 0},
            "load": nothing,
            "rides_on_another_ftp": 0,
            "rides": [],
        },
        "runs_and_swims": {
            "load_tolerance_share": 0.03,
            "load_tolerance_points": 2.0,
            "runs": {"compared": 0, "agreeing": 0},
            "swims": {"compared": 0, "agreeing": 0},
            "on_another_threshold": 0,
            "activities": [],
        },
        "grade_adjusted_pace": {
            "pace_tolerance_share": 0.02,
            "load_tolerance_share": 0.03,
            "load_tolerance_points": 2.0,
            "paces": {"compared": 0, "agreeing": 0},
            "loads_on_recorded_distance": {"compared": 0, "agreeing": 0},
            "loads_on_graded_distance": {"compared": 0, "agreeing": 0},
            "runs": [],
        },
        "heart_rate": {
            "weighting_set": False,
            "load_tolerance_share": 0.03,
            "load_tolerance_points": 2.0,
            "rides_with_power": {"compared": 0, "agreeing": 0},
            "outdoor_rides": {"compared": 0, "agreeing": 0},
            "runs": {"compared": 0, "agreeing": 0},
            "swims": {"compared": 0, "agreeing": 0},
            "others": {"compared": 0, "agreeing": 0},
            "on_other_heart_rates": 0,
            "activities": [],
        },
    }


def test_the_data_check_gives_each_day_with_both_sides_and_their_difference(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(91):
            add_load(session, athlete, number, 100)
        for number in range(90):
            add_their_day(session, athlete, number, 40.0, 44.0)
        fitness, fatigue = steady(90)
        # Ours is 0.5 above theirs in fitness and 2.5 above in fatigue.
        add_their_day(session, athlete, 90, fitness - 0.5, fatigue - 2.5)
    store_series(engine, 90)

    days = api.get(DATA_CHECK).json()["daily"]["days"]

    assert len(days) == 91
    # 100 x (1 - e^(-1/42)) = 2.3528 and 100 x (1 - e^(-1/7)) = 13.3122.
    first_fitness, first_fatigue = steady(0)
    assert days[0] == {
        "day": "2026-01-01",
        "in_warm_up": True,
        "fitness": pytest.approx(first_fitness),
        "intervals_fitness": 40.0,
        "fitness_difference": pytest.approx(first_fitness - 40.0),  # -37.65
        "fitness_agrees": False,
        "fatigue": pytest.approx(first_fatigue),
        "intervals_fatigue": 44.0,
        "fatigue_difference": pytest.approx(first_fatigue - 44.0),  # -30.69
        "fatigue_agrees": False,
    }
    # 100 x (1 - e^(-91/42)) = 88.5441 and 100 x (1 - e^(-91/7)) = 99.9998.
    assert days[90] == {
        "day": "2026-04-01",
        "in_warm_up": False,
        "fitness": pytest.approx(fitness),
        "intervals_fitness": pytest.approx(fitness - 0.5),
        "fitness_difference": pytest.approx(0.5),
        "fitness_agrees": True,
        "fatigue": pytest.approx(fatigue),
        "intervals_fatigue": pytest.approx(fatigue - 2.5),
        "fatigue_difference": pytest.approx(2.5),
        "fatigue_agrees": False,
    }


def test_the_data_check_counts_the_days_after_the_warm_up_and_asks_for_every_one(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(93):
            add_load(session, athlete, number, 100)
            fitness, fatigue = steady(number)
            # Fitness agrees on all three counted days; fatigue is 3 off on the last.
            add_their_day(
                session, athlete, number, fitness, fatigue if number < 92 else fatigue + 3
            )
    store_series(engine, 92)

    daily = api.get(DATA_CHECK).json()["daily"]

    assert daily["fitness"] == {"compared": 3, "agreeing": 3, "met": True}
    assert daily["fatigue"] == {"compared": 3, "agreeing": 2, "met": False}


def test_the_data_check_says_how_many_activities_bring_a_load_of_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_activity(session, athlete, "ours", ours=64.2, theirs=64)
        add_activity(session, athlete, "a run", ours=None, theirs=40)
        add_activity(session, athlete, "a swim", ours=None, theirs=30)

    assert api.get(DATA_CHECK).json()["load_sources"] == {"ours": 1, "total": 3}


def add_compared_ride(
    session: Session,
    athlete: Athlete,
    name: str,
    days_ago: int,
    *,
    watts: float = 200.0,
    seconds: int = 2160,
    ftp: int = 200,
    theirs: tuple[int, int] = (200, 60),
    athlete_ftp: int | None = None,
    curve: dict[int, float] | None = None,
) -> None:
    """A ride with our normalized power, and Intervals.icu's numbers and FTP.

    By default 2160 s at 200 W on Intervals.icu's FTP of 200: a load of
    2160 / 3600 x (200 / 200)^2 x 100 = 60 on both sides. Its stored load is
    what the rebuild of the loads leaves, worked out here from the definition:
    with `athlete_ftp` where one is given, and with Intervals.icu's `ftp`
    otherwise.
    """
    used, source = (athlete_ftp, "ours") if athlete_ftp is not None else (ftp, "intervals")
    add_ride(
        session,
        athlete,
        name,
        days_ago,
        curve,
        moving_seconds=seconds,
        normalized_watts=watts,
        # hours x (normalized power / FTP)^2 x 100
        load=seconds / 3600 * (watts / used) ** 2 * 100,
        load_ftp=used,
        load_ftp_source=source,
        model_version=MODEL_VERSION,
        intervals_ftp=ftp,
        intervals_weighted_watts=theirs[0],
        intervals_load=theirs[1],
    )


def test_the_data_check_gives_each_ride_with_both_sides_newest_first(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # 1 h x (201.6 / 240)^2 x 100 = 0.84^2 x 100 = 70.56, against 62.
        add_compared_ride(
            session, athlete, "older ride", 9, watts=201.6, seconds=3600, ftp=240, theirs=(200, 62)
        )
        # 1 h x (180.2 / 200)^2 x 100 = 0.901^2 x 100 = 81.1801, against 81.
        add_compared_ride(
            session, athlete, "newer ride", 2, watts=180.2, seconds=3600, ftp=200, theirs=(180, 81)
        )

    rides = api.get(DATA_CHECK).json()["rides"]["rides"]

    assert rides == [
        {
            "day": "2026-11-28",
            "name": "newer ride",
            "intervals_id": "newer ride",
            "normalized_watts": 180.2,
            "intervals_normalized_watts": 180,
            "normalized_watts_difference": 0,
            "normalized_watts_agrees": True,
            "load": pytest.approx(81.1801),
            "intervals_load": 81,
            "load_difference": pytest.approx(0.1801),
            # Within max(2, 3% of 81 = 2.43) = 2.43.
            "load_agrees": True,
        },
        {
            "day": "2026-11-21",
            "name": "older ride",
            "intervals_id": "older ride",
            "normalized_watts": 201.6,
            "intervals_normalized_watts": 200,
            "normalized_watts_difference": 2,
            "normalized_watts_agrees": False,
            "load": pytest.approx(70.56),
            "intervals_load": 62,
            "load_difference": pytest.approx(8.56),
            "load_agrees": False,
        },
    ]


def test_the_data_check_counts_the_rides_and_asks_for_95_in_100_on_load(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(19):
            # 2160 / 3600 x (200 / 200)^2 x 100 = 60, against 60.
            add_compared_ride(session, athlete, f"ride {number}", number, theirs=(200, 60))
        # 2340 / 3600 x 100 = 65: load five points off; normalized power the same on both sides.
        add_compared_ride(session, athlete, "the odd one", 30, seconds=2340, theirs=(200, 60))

    rides = api.get(DATA_CHECK).json()["rides"]

    assert rides["normalized_power"] == {"compared": 20, "agreeing": 20}
    assert rides["load"] == {"compared": 20, "agreeing": 19, "met": True}

    with Session(engine) as session, session.begin():
        # 2520 / 3600 x 100 = 70: ten points off.
        add_compared_ride(session, athlete, "another", 31, seconds=2520, theirs=(200, 60))

    # 19 of 21 is under 95%.
    assert api.get(DATA_CHECK).json()["rides"]["load"] == {
        "compared": 21,
        "agreeing": 19,
        "met": False,
    }


# A ride without power on day 0, which brings Intervals.icu's 50 to every series,
# and two hours at 200 W on day 90, 2026-04-01. The athlete's FTP of 200 holds
# that day, so the ride's stored load is 2 h x (200 / 200)^2 x 100 = 200.
# Intervals.icu used its FTP of 250: 2 h x (200 / 250)^2 x 100 = 2 x 0.64 x 100 = 128.
#
# Intervals.icu's day 90, from its own loads: what is left of day 0, as in
# after_one, plus 128 times one step:
#   fitness 50 x 0.023528 x e^(-90/42) + 128 x 0.023528 = 0.1380 + 3.0116 = 3.1496
#   fatigue 50 x 0.133122 x e^(-90/7) + 128 x 0.133122 = 0.0000174 + 17.0396 = 17.0396
# The stored series, with 200, has 72 x 0.023528 = 1.69 more fitness and
# 72 x 0.133122 = 9.58 more fatigue.
THEIRS_ON_DAY_90 = (
    after_one(90, 50)[0] + 128 * FITNESS_STEP,
    after_one(90, 50)[1] + 128 * FATIGUE_STEP,
)


def add_a_ride_on_the_athletes_ftp(engine: Engine, athlete: Athlete) -> None:
    """The activities above, Intervals.icu's daily values from its loads, and the stored series."""
    with Session(engine) as session, session.begin():
        add_load(session, athlete, 0, 50)
        add_compared_ride(
            session,
            athlete,
            "two hours on my FTP",
            (TODAY - (FIRST_DAY + timedelta(days=90))).days,
            seconds=7200,
            ftp=250,
            athlete_ftp=200,
            theirs=(200, 128),
        )
        for number in range(90):
            add_their_day(session, athlete, number, *after_one(number, 50))
        add_their_day(session, athlete, 90, *THEIRS_ON_DAY_90)
    store_series(engine, 90)


def test_the_data_check_compares_rides_and_days_on_intervals_ftp_and_counts_another_ftp(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add_a_ride_on_the_athletes_ftp(engine, athlete)

    body = api.get(DATA_CHECK).json()

    rides = body["rides"]
    # The one ride compared: stored with the athlete's 200, where Intervals.icu used 250.
    assert rides["rides_on_another_ftp"] == 1
    assert rides["load"] == {"compared": 1, "agreeing": 1, "met": True}
    (ride,) = rides["rides"]
    assert ride["day"] == "2026-04-01"
    # 128 against Intervals.icu's 128, where the stored load is 200.
    assert ride["load"] == pytest.approx(128.0)
    assert ride["intervals_load"] == 128
    assert ride["load_difference"] == pytest.approx(0.0)
    assert ride["load_agrees"] is True

    daily = body["daily"]
    assert daily["fitness"] == {"compared": 1, "agreeing": 1, "met": True}
    assert daily["fatigue"] == {"compared": 1, "agreeing": 1, "met": True}
    day_90 = daily["days"][-1]
    assert day_90["day"] == "2026-04-01"
    assert day_90["in_warm_up"] is False
    assert day_90["fitness"] == pytest.approx(THEIRS_ON_DAY_90[0])  # 3.1496, not 4.8437
    assert day_90["fatigue"] == pytest.approx(THEIRS_ON_DAY_90[1])  # 17.0396, not 26.6244
    assert day_90["fitness_agrees"] is True
    assert day_90["fatigue_agrees"] is True
    # The stored series, which the other screens show, is not what is compared.
    stored = api.get(LOAD).json()["days"]
    assert stored[-1]["day"] == "2026-04-01"
    assert stored[-1]["fitness"] - THEIRS_ON_DAY_90[0] == pytest.approx(72 * FITNESS_STEP)
    assert stored[-1]["fatigue"] - THEIRS_ON_DAY_90[1] == pytest.approx(72 * FATIGUE_STEP)


def add_paced(
    session: Session,
    athlete: Athlete,
    intervals_id: str,
    *,
    sport: str,
    day: date,
    seconds: int,
    distance: float,
    speed: float,
    pace_load: float,
    stored: tuple[float, str] | None = None,
    **values: object,
) -> None:
    """A made-up run or swim with Intervals.icu's threshold `speed` (m/s) and pace load."""
    session.add(
        Activity(
            athlete_id=athlete.id,
            intervals_id=intervals_id,
            sport=sport,
            type="Swim" if sport == "swim" else "Run",
            start_time=datetime.combine(day, datetime.min.time(), tzinfo=UTC),
            local_date=day,
            raw={},
            moving_seconds=seconds,
            distance_m=distance,
            intervals_threshold_pace=speed,
            intervals_pace_load=pace_load,
            load=30.0 if stored is not None else None,
            load_pace=stored[0] if stored is not None else None,
            load_pace_source=stored[1] if stored is not None else None,
            **values,
        )
    )


def test_the_data_check_gives_each_run_and_swim_against_intervals_pace_load_newest_first(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        # 1500 m in 1800 s on Intervals.icu's 1.0 m/s, a CSS of 100 s per 100 m:
        # 0.5 h x ((1500 / 1800) / 1.0)^3 x 100 = 0.5 x 125 / 216 x 100 = 28.935.
        # Stored with the athlete's CSS of 93: another threshold.
        add_paced(
            session,
            athlete,
            "swim",
            sport="swim",
            day=date(2026, 11, 19),
            seconds=1800,
            distance=1500.0,
            speed=1.0,
            pace_load=29.0,
            stored=(93.0, "ours"),
            name="Pool",
        )
        # 10 km in an hour on Intervals.icu's 3.125 m/s, a threshold pace of 320 s/km:
        # 1 h x ((10000 / 3600) / 3.125)^2 x 100 = (8 / 9)^2 x 100 = 79.012,
        # against 70: 9.012 points off, where max(2, 3% of 70) = 2.1 is allowed.
        add_paced(
            session,
            athlete,
            "run",
            sport="run",
            day=date(2026, 11, 21),
            seconds=3600,
            distance=10000.0,
            speed=3.125,
            pace_load=70.0,
        )
        # Not compared: Intervals.icu recorded no threshold.
        add_paced(
            session,
            athlete,
            "no threshold",
            sport="run",
            day=date(2026, 11, 20),
            seconds=3600,
            distance=10000.0,
            speed=0.0,
            pace_load=70.0,
        )

    body = api.get(DATA_CHECK).json()["runs_and_swims"]

    activities = body.pop("activities")
    assert body == {
        "load_tolerance_share": 0.03,
        "load_tolerance_points": 2.0,
        "runs": {"compared": 1, "agreeing": 0},
        "swims": {"compared": 1, "agreeing": 1},
        "on_another_threshold": 1,
    }
    assert [one["intervals_id"] for one in activities] == ["run", "swim"]
    run, swim = activities
    assert run["load"] == pytest.approx(6400 / 81)
    assert run["load_difference"] == pytest.approx(6400 / 81 - 70)
    assert run["load_agrees"] is False
    assert swim == {
        "day": "2026-11-19",
        "name": "Pool",
        "intervals_id": "swim",
        "sport": "swim",
        "load": pytest.approx(6250 / 216),
        "intervals_pace_load": 29.0,
        "load_difference": pytest.approx(6250 / 216 - 29),
        "load_agrees": True,
    }


def test_the_data_check_gives_each_run_outdoors_by_grade_adjusted_pace_newest_first(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """Step A1 of stage 5. 10 km in an hour, a grade factor of 1.1 of the current formulas:
    360 s/km, 360 / 1.1 = 327.2727 on the flat. Intervals.icu's gap of 3.05 m/s is
    327.8689 s/km. On Intervals.icu's 3.125 m/s, the load on 10 km is 6400 / 81 = 79.012,
    on 11 km (11000 / 3600 / 3.125)^2 x 100 = 95.6049, against Intervals.icu's 95."""
    hilly: dict[str, Any] = {
        "sport": "run",
        "seconds": 3600,
        "distance": 10000.0,
        "speed": 3.125,
        "grade_factor": 1.1,
        "model_version": MODEL_VERSION,
        "intervals_gap": 3.05,
    }
    with Session(engine) as session, session.begin():
        add_paced(
            session, athlete, "hilly", day=date(2026, 11, 21), pace_load=95.0, name="Hills", **hilly
        )
        # Intervals.icu's 2.5 m/s is 400 s/km, 72.7 off. Its pace load of 70 is
        # compared too, on both distances.
        add_paced(
            session,
            athlete,
            "far off",
            day=date(2026, 11, 20),
            pace_load=70.0,
            **{**hilly, "intervals_gap": 2.5},
        )
        # Not compared: indoors.
        add_paced(
            session,
            athlete,
            "treadmill",
            day=date(2026, 11, 19),
            pace_load=95.0,
            **{**hilly, "indoor": True},
        )

    body = api.get(DATA_CHECK).json()["grade_adjusted_pace"]

    runs = body.pop("runs")
    assert body == {
        "pace_tolerance_share": 0.02,
        "load_tolerance_share": 0.03,
        "load_tolerance_points": 2.0,
        "paces": {"compared": 2, "agreeing": 1},
        "loads_on_recorded_distance": {"compared": 2, "agreeing": 0},
        "loads_on_graded_distance": {"compared": 2, "agreeing": 1},
    }
    assert [one["intervals_id"] for one in runs] == ["hilly", "far off"]
    assert runs[0] == {
        "day": "2026-11-21",
        "name": "Hills",
        "intervals_id": "hilly",
        "grade_factor": 1.1,
        "grade_adjusted_pace": pytest.approx(3600 / 11),
        "intervals_grade_adjusted_pace": pytest.approx(1000 / 3.05),
        "pace_difference": pytest.approx(3600 / 11 - 1000 / 3.05),
        "pace_agrees": True,
        "intervals_pace_load": 95.0,
        "load_on_recorded_distance": pytest.approx(6400 / 81),
        "load_on_recorded_distance_agrees": False,
        "load_on_graded_distance": pytest.approx((11000 / 3600 / 3.125) ** 2 * 100),
        "load_on_graded_distance_agrees": True,
    }
    assert runs[1]["pace_agrees"] is False
    assert runs[1]["intervals_grade_adjusted_pace"] == pytest.approx(400.0)


def at_beat(beat: int, seconds: float = 3600.0) -> bytes:
    """A stored time at each heart rate: `seconds` at `beat` beats a minute, none at any other."""
    return encode_hr_time([0.0] * beat + [seconds])


def add_by_heart_rate(
    session: Session,
    athlete: Athlete,
    intervals_id: str,
    *,
    sport: str,
    day: date,
    hr_time: bytes,
    hr_load: float,
    stored: tuple[float, float, str] | None = None,
    **values: object,
) -> None:
    """A made-up activity with Intervals.icu's heart-rate load, LTHR 160, maximum 190, rest 50."""
    session.add(
        Activity(
            athlete_id=athlete.id,
            intervals_id=intervals_id,
            sport=sport,
            type={"bike": "Ride", "run": "Run", "swim": "Swim"}.get(sport, "Pilates"),
            start_time=datetime.combine(day, datetime.min.time(), tzinfo=UTC),
            local_date=day,
            raw={},
            hr_time=hr_time,
            model_version=MODEL_VERSION,
            intervals_hr_load=hr_load,
            intervals_lthr=160.0,
            intervals_max_hr=190.0,
            intervals_resting_hr=50.0,
            load=55.0 if stored is not None else None,
            load_lthr=stored[0] if stored is not None else None,
            load_max_hr=stored[1] if stored is not None else None,
            load_rest_hr=50.0 if stored is not None else None,
            load_hr_source=stored[2] if stored is not None else None,
            **values,
        )
    )


def add_heart_rate_activities(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        # An hour at LTHR scores 100 whatever the weighting, against 100. Stored on
        # the athlete's own LTHR of 165: other heart rates.
        add_by_heart_rate(
            session,
            athlete,
            "outdoor",
            sport="bike",
            day=date(2026, 11, 21),
            hr_time=at_beat(160),
            hr_load=100.0,
            stored=(165.0, 190.0, "ours"),
            name="Hills",
        )
        # An hour at 120: x = 70 / 140 = 0.5, xL = 110 / 140, so with 1.92
        # 100 x 0.5 x e^(1.92 x 0.5) / (110/140 x e^(1.92 x 110/140)) = 36.77, against 30.
        add_by_heart_rate(
            session,
            athlete,
            "run",
            sport="run",
            day=date(2026, 11, 20),
            hr_time=at_beat(120),
            hr_load=30.0,
        )
        # Half an hour at LTHR: 50, against 49.
        add_by_heart_rate(
            session,
            athlete,
            "trainer",
            sport="bike",
            day=date(2026, 11, 19),
            hr_time=at_beat(160, 1800.0),
            hr_load=49.0,
            measured_power=True,
        )


def test_the_data_check_gives_each_heart_rate_load_against_intervals_newest_first(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).hr_weighting = 1.92
    add_heart_rate_activities(engine, athlete)

    body = api.get(DATA_CHECK).json()["heart_rate"]

    activities = body.pop("activities")
    assert body == {
        "weighting_set": True,
        "load_tolerance_share": 0.03,
        "load_tolerance_points": 2.0,
        "rides_with_power": {"compared": 1, "agreeing": 1},
        "outdoor_rides": {"compared": 1, "agreeing": 1},
        "runs": {"compared": 1, "agreeing": 0},
        "swims": {"compared": 0, "agreeing": 0},
        "others": {"compared": 0, "agreeing": 0},
        "on_other_heart_rates": 1,
    }
    assert [(one["intervals_id"], one["group"]) for one in activities] == [
        ("outdoor", "outdoor_ride"),
        ("run", "run"),
        ("trainer", "ride_with_power"),
    ]
    outdoor, run, trainer = activities
    assert outdoor == {
        "day": "2026-11-21",
        "name": "Hills",
        "intervals_id": "outdoor",
        "group": "outdoor_ride",
        "load": pytest.approx(100.0),
        "intervals_hr_load": 100.0,
        "load_difference": pytest.approx(0.0),
        "load_agrees": True,
    }
    ours = 100 * 0.5 * math.exp(1.92 * 0.5) / (110 / 140 * math.exp(1.92 * 110 / 140))
    assert run["load"] == pytest.approx(ours)
    assert run["load_difference"] == pytest.approx(ours - 30.0)
    assert run["load_agrees"] is False
    assert trainer["load"] == pytest.approx(50.0)


def test_without_a_weighting_the_data_check_says_so_and_compares_no_heart_rate_load(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    add_heart_rate_activities(engine, athlete)

    body = api.get(DATA_CHECK).json()["heart_rate"]

    assert body["weighting_set"] is False
    assert body["activities"] == []
    assert body["outdoor_rides"] == {"compared": 0, "agreeing": 0}
    assert body["on_other_heart_rates"] == 0
    # Which weighting there is, once there is one, is the profile's to say.
    assert "weighting" not in body


def what_is_stored(engine: Engine) -> dict[str, list[tuple[object, ...]]]:
    """Every row of the tables the data check reads, oldest first."""
    with engine.connect() as connection:
        return {
            "activity": [
                tuple(row)
                for row in connection.execute(select(Activity.__table__).order_by(Activity.id))
            ],
            "daily_load": [
                tuple(row)
                for row in connection.execute(select(DailyLoad.__table__).order_by(DailyLoad.id))
            ],
            "wellness_day": [
                tuple(row)
                for row in connection.execute(
                    select(WellnessDay.__table__).order_by(WellnessDay.id)
                )
            ],
        }


def test_the_data_check_writes_nothing(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    add_a_ride_on_the_athletes_ftp(engine, athlete)
    before = what_is_stored(engine)

    assert api.get(DATA_CHECK).status_code == 200

    assert what_is_stored(engine) == before
    # Two activities, 91 days of two series (all sports and the bike), and 91 days of theirs.
    assert [len(rows) for rows in before.values()] == [2, 182, 91]


# --- data check: the power curve, asked of Intervals.icu --------------------------------------

FULL = {5: 700.0, 60: 400.0, 300: 300.0, 1200: 250.0, 3600: 200.0}


def serve_curves(server: FakeIntervals, *rides: tuple[str, list[int | None]]) -> None:
    """What Intervals.icu answers: each ride's best watts at the five checked durations."""
    server.reply(
        {
            "secs": [5, 60, 300, 1200, 3600],
            "curves": [{"id": name, "watts": watts} for name, watts in rides],
        }
    )


def test_the_curve_check_needs_a_login(anonymous: TestClient, server: FakeIntervals) -> None:
    assert anonymous.get(CURVE_CHECK).status_code == 401
    assert server.requests == []


def test_with_no_ride_to_compare_the_curve_check_asks_intervals_nothing(
    api: TestClient, server: FakeIntervals, athlete: Athlete
) -> None:
    response = api.get(CURVE_CHECK)

    assert response.status_code == 200
    assert response.json() == {
        "tolerance_share": 0.01,
        "met": False,
        "durations": [
            {
                "seconds": seconds,
                "ours": None,
                "intervals": None,
                "difference": None,
                "agrees": None,
                "rides_compared": 0,
                "rides_agreeing": 0,
            }
            for seconds in (5, 60, 300, 1200, 3600)
        ],
        "rides_outside": [],
        "rides_set_aside": [],
    }
    assert server.requests == []


def test_the_curve_check_compares_each_sides_best_and_lists_the_rides_outside(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_compared_ride(session, athlete, "long", 2, curve=FULL)
        add_compared_ride(
            session,
            athlete,
            "short",
            9,
            curve={5: 650.0, 60: 380.0},
        )
    serve_curves(
        server,
        ("long", [700, 400, 300, 250, 200]),
        # Ten watts apart at one minute: more than one percent.
        ("short", [650, 390, None, None, None]),
    )

    body = api.get(CURVE_CHECK).json()

    assert body["met"] is True
    assert body["durations"] == [
        {
            "seconds": 5,
            "ours": 700.0,
            "intervals": 700,
            "difference": 0.0,
            "agrees": True,
            "rides_compared": 2,
            "rides_agreeing": 2,
        },
        {
            "seconds": 60,
            "ours": 400.0,
            "intervals": 400,
            "difference": 0.0,
            "agrees": True,
            "rides_compared": 2,
            "rides_agreeing": 1,
        },
        *(
            {
                "seconds": seconds,
                "ours": watts,
                "intervals": int(watts),
                "difference": 0.0,
                "agrees": True,
                "rides_compared": 1,
                "rides_agreeing": 1,
            }
            for seconds, watts in ((300, 300.0), (1200, 250.0), (3600, 200.0))
        ),
    ]
    assert body["rides_outside"] == [
        {
            "day": "2026-11-21",
            "name": "short",
            "intervals_id": "short",
            "values": [
                {"seconds": 5, "ours": 650.0, "intervals": 650, "difference": 0.0, "agrees": True},
                {
                    "seconds": 60,
                    "ours": 380.0,
                    "intervals": 390,
                    "difference": -10.0,
                    "agrees": False,
                },
            ],
        }
    ]


def flag_the_power_of(session: Session, name: str) -> None:
    """Say that a stream check flagged a spike in the ride of that name (spec 7.4)."""
    ride = session.scalars(select(Activity).where(Activity.intervals_id == name)).one()
    session.add(
        ActivityFlag(activity_id=ride.id, kind="power_spike", start_seconds=30.0, end_seconds=30.0)
    )


def test_the_curve_check_sets_a_ride_with_flagged_power_aside_and_lists_it(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_compared_ride(session, athlete, "clean", 2, curve=FULL)
        # Our curve counts the spike as no power; Intervals.icu's keeps it.
        add_compared_ride(
            session,
            athlete,
            "spiked",
            9,
            curve={5: 200.0, 60: 197.0},
        )
        flag_the_power_of(session, "spiked")
    serve_curves(
        server,
        ("clean", [700, 400, 300, 250, 200]),
        ("spiked", [1160, 277, None, None, None]),
    )

    body = api.get(CURVE_CHECK).json()

    # Neither side's best comes from it, and it is no ride that disagrees.
    assert body["met"] is True
    assert body["durations"][0] == {
        "seconds": 5,
        "ours": 700.0,
        "intervals": 700,
        "difference": 0.0,
        "agrees": True,
        "rides_compared": 1,
        "rides_agreeing": 1,
    }
    assert body["rides_outside"] == []
    assert body["rides_set_aside"] == [
        {
            "day": "2026-11-21",
            "name": "spiked",
            "intervals_id": "spiked",
            "values": [
                {
                    "seconds": 5,
                    "ours": 200.0,
                    "intervals": 1160,
                    "difference": -960.0,
                    "agrees": False,
                },
                {
                    "seconds": 60,
                    "ours": 197.0,
                    "intervals": 277,
                    "difference": -80.0,
                    "agrees": False,
                },
            ],
        }
    ]


def test_the_curve_check_asks_for_the_days_of_the_compared_rides_up_to_today(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_compared_ride(session, athlete, "a", 2, curve=FULL)
        add_compared_ride(session, athlete, "b", 40, curve=FULL)
    serve_curves(server)

    api.get(CURVE_CHECK)

    (request,) = server.requests
    # The athlete's own id: this call refuses the "0" the others accept.
    assert request.url.path == "/api/v1/athlete/i0001/activity-power-curves"
    assert dict(request.url.params) == {
        "oldest": "2026-10-21",
        "newest": "2026-11-30",
        "type": "Ride",
        "secs": "5,60,300,1200,3600",
    }


def test_the_curve_check_is_not_met_when_a_best_is_more_than_one_percent_off(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_compared_ride(session, athlete, "a", 2, curve=FULL)
    serve_curves(server, ("a", [700, 400, 300, 250, 190]))

    body = api.get(CURVE_CHECK).json()

    assert body["met"] is False
    assert body["durations"][4] == {
        "seconds": 3600,
        "ours": 200.0,
        "intervals": 190,
        "difference": 10.0,
        "agrees": False,
        "rides_compared": 1,
        "rides_agreeing": 0,
    }


def one_ride(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        add_compared_ride(session, athlete, "a", 2, curve=FULL)


def test_without_an_api_key_the_curve_check_says_so(
    migrated_database: str, engine: Engine, athlete: Athlete
) -> None:
    one_ride(engine, athlete)
    with TestClient(create_app(make_settings(database_url=migrated_database))) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success

        response = client.get(CURVE_CHECK)

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Intervals.icu is not connected: no API key is set for this account."
    }


def test_a_key_intervals_refuses_is_a_502(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    one_ride(engine, athlete)
    server.reply(status=401, text="Unauthorized")

    response = api.get(CURVE_CHECK)

    assert response.status_code == 502
    assert response.json() == {"detail": "Intervals.icu did not accept the API key"}


def test_an_intervals_that_fails_is_a_502_that_repeats_nothing_it_said(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    one_ride(engine, athlete)
    server.reply(status=500, text="best 20 minutes 251 W for Test Athlete")

    response = api.get(CURVE_CHECK)

    assert response.status_code == 502
    assert response.json() == {"detail": "Intervals.icu could not be reached"}


def test_the_intervals_rate_limit_is_a_503_that_says_when_to_come_back(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    one_ride(engine, athlete)
    server.reply(status=429, headers={"Retry-After": "370"})

    response = api.get(CURVE_CHECK)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "370"
    assert response.json() == {"detail": "Intervals.icu rate limit reached"}
