"""What the Statistics screen reads (spec 4.3 and 16). Every number here is made up."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION
from app.db.models import (
    Activity,
    ActivityCurve,
    ActivityFlag,
    Athlete,
    DailyLoad,
    WellnessDay,
)
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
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
    app.state.intervals_client_factory = lambda: IntervalsClient(
        API_KEY, transport=httpx2.MockTransport(server.handle), sleep=server.sleep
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
            "rides": [],
        },
    }


def test_the_data_check_gives_each_day_with_both_sides_and_their_difference(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(90):
            add_day(session, athlete, number, fitness=10.0, fatigue=12.0)
            add_their_day(session, athlete, number, 40.0, 44.0)
        add_day(session, athlete, 90, fitness=50.5, fatigue=62.5)
        add_their_day(session, athlete, 90, 50.0, 60.0)

    days = api.get(DATA_CHECK).json()["daily"]["days"]

    assert len(days) == 91
    assert days[0] == {
        "day": "2026-01-01",
        "in_warm_up": True,
        "fitness": 10.0,
        "intervals_fitness": 40.0,
        "fitness_difference": -30.0,
        "fitness_agrees": False,
        "fatigue": 12.0,
        "intervals_fatigue": 44.0,
        "fatigue_difference": -32.0,
        "fatigue_agrees": False,
    }
    assert days[90] == {
        "day": "2026-04-01",
        "in_warm_up": False,
        "fitness": 50.5,
        "intervals_fitness": 50.0,
        "fitness_difference": 0.5,
        "fitness_agrees": True,
        "fatigue": 62.5,
        "intervals_fatigue": 60.0,
        "fatigue_difference": 2.5,
        "fatigue_agrees": False,
    }


def test_the_data_check_counts_the_days_after_the_warm_up_and_asks_for_every_one(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(93):
            add_day(session, athlete, number, fitness=50.0, fatigue=60.0)
            # Fitness agrees on all three counted days; fatigue is off on the last.
            add_their_day(session, athlete, number, 50.0, 60.0 if number < 92 else 63.0)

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
    ours: tuple[float, float],
    theirs: tuple[int, int],
    curve: dict[int, float] | None = None,
) -> None:
    """A ride with our normalized power and load, and Intervals.icu's."""
    add_ride(
        session,
        athlete,
        name,
        days_ago,
        curve,
        normalized_watts=ours[0],
        load=ours[1],
        model_version=MODEL_VERSION,
        intervals_weighted_watts=theirs[0],
        intervals_load=theirs[1],
    )


def test_the_data_check_gives_each_ride_with_both_sides_newest_first(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        add_compared_ride(session, athlete, "older ride", 9, ours=(201.6, 64.5), theirs=(200, 62))
        add_compared_ride(session, athlete, "newer ride", 2, ours=(180.2, 50.0), theirs=(180, 50))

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
            "load": 50.0,
            "intervals_load": 50,
            "load_difference": 0.0,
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
            "load": 64.5,
            "intervals_load": 62,
            "load_difference": 2.5,
            "load_agrees": False,
        },
    ]


def test_the_data_check_counts_the_rides_and_asks_for_95_in_100_on_load(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        for number in range(19):
            add_compared_ride(
                session, athlete, f"ride {number}", number, ours=(200.0, 60.0), theirs=(200, 60)
            )
        # Load five points off; normalized power the same on both sides.
        add_compared_ride(session, athlete, "the odd one", 30, ours=(200.0, 65.0), theirs=(200, 60))

    rides = api.get(DATA_CHECK).json()["rides"]

    assert rides["normalized_power"] == {"compared": 20, "agreeing": 20}
    assert rides["load"] == {"compared": 20, "agreeing": 19, "met": True}

    with Session(engine) as session, session.begin():
        add_compared_ride(session, athlete, "another", 31, ours=(200.0, 70.0), theirs=(200, 60))

    # 19 of 21 is under 95%.
    assert api.get(DATA_CHECK).json()["rides"]["load"] == {
        "compared": 21,
        "agreeing": 19,
        "met": False,
    }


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
        add_compared_ride(
            session, athlete, "long", 2, ours=(200.0, 60.0), theirs=(200, 60), curve=FULL
        )
        add_compared_ride(
            session,
            athlete,
            "short",
            9,
            ours=(200.0, 60.0),
            theirs=(200, 60),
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
        add_compared_ride(
            session, athlete, "clean", 2, ours=(200.0, 60.0), theirs=(200, 60), curve=FULL
        )
        # Our curve counts the spike as no power; Intervals.icu's keeps it.
        add_compared_ride(
            session,
            athlete,
            "spiked",
            9,
            ours=(200.0, 60.0),
            theirs=(200, 60),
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
        add_compared_ride(
            session, athlete, "a", 2, ours=(200.0, 60.0), theirs=(200, 60), curve=FULL
        )
        add_compared_ride(
            session, athlete, "b", 40, ours=(200.0, 60.0), theirs=(200, 60), curve=FULL
        )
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
        add_compared_ride(
            session, athlete, "a", 2, ours=(200.0, 60.0), theirs=(200, 60), curve=FULL
        )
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
        add_compared_ride(
            session, athlete, "a", 2, ours=(200.0, 60.0), theirs=(200, 60), curve=FULL
        )


def test_without_an_api_key_the_curve_check_says_so(
    migrated_database: str, engine: Engine, athlete: Athlete
) -> None:
    one_ride(engine, athlete)
    with TestClient(create_app(make_settings(database_url=migrated_database))) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success

        response = client.get(CURVE_CHECK)

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Intervals.icu is not connected: INTERVALS_API_KEY is not set"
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
