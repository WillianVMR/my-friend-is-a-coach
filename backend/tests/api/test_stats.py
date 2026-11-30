"""What the Statistics screen reads (spec 4.3 and 16). Every number here is made up."""

from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Athlete, DailyLoad
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

LOAD = "/api/v1/stats/load"

FIRST_DAY = date(2026, 1, 1)


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in."""
    with TestClient(create_app(make_settings(database_url=migrated_database))) as client:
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
