"""The athlete's preferences for planning (spec 3 and 16). Every day here is made up."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.base import Base
from app.db.models import Athlete, PlanningSetting
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

PREFERENCES = "/api/v1/preferences"
AVAILABILITY = "/api/v1/availability"

SATURDAY_LONG = {"long_ride_day": "sat", "rest_day": "mon", "easy_rides": "outdoor"}
DEFAULTS = {"long_ride_day": None, "rest_day": None, "easy_rides": "trainer"}


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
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


def put(api: TestClient, sent: dict[str, Any]) -> dict[str, Any]:
    response = api.put(PREFERENCES, json=sent)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def limits(max_sessions_per_day: int, weekly_hours_max: float | None) -> dict[str, Any]:
    return {
        "week": [
            {"day": day, "windows": []} for day in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
        ],
        "max_sessions_per_day": max_sessions_per_day,
        "weekly_hours_max": weekly_hours_max,
    }


def rows(engine: Engine) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(PlanningSetting.__table__))]


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def test_every_route_needs_a_login(anonymous: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert anonymous.get(PREFERENCES).status_code == 401
    assert anonymous.put(PREFERENCES, json=SATURDAY_LONG).status_code == 401
    assert rows(engine) == []


def test_every_answer_is_not_to_be_stored(api: TestClient, athlete: Athlete) -> None:
    for response in (
        api.get(PREFERENCES),
        api.put(PREFERENCES, json=SATURDAY_LONG),
        api.put(PREFERENCES, json=SATURDAY_LONG | {"rest_day": "sat"}),
    ):
        assert response.headers["cache-control"] == "no-store"


def test_before_there_is_an_athlete_the_defaults_say_so(api: TestClient) -> None:
    response = api.get(PREFERENCES)

    assert response.status_code == 200
    assert response.json() == {"athlete": False, **DEFAULTS}


def test_before_anything_is_saved_the_defaults_hold(api: TestClient, athlete: Athlete) -> None:
    assert api.get(PREFERENCES).json() == {"athlete": True, **DEFAULTS}


def test_preferences_go_round(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    after = put(api, SATURDAY_LONG)

    assert after == {"athlete": True, **SATURDAY_LONG}
    assert api.get(PREFERENCES).json() == after
    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (row.athlete_id, row.long_ride_day, row.rest_day, row.easy_rides) == (
            athlete.id,
            "sat",
            "mon",
            "outdoor",
        )
        # The limits made with the row are their defaults.
        assert (row.max_sessions_per_day, row.weekly_minutes_max) == (2, None)


def test_a_preference_can_be_taken_away(api: TestClient, athlete: Athlete) -> None:
    put(api, SATURDAY_LONG)

    after = put(api, {"long_ride_day": None, "rest_day": "mon", "easy_rides": "trainer"})

    assert after == {
        "athlete": True,
        "long_ride_day": None,
        "rest_day": "mon",
        "easy_rides": "trainer",
    }


def test_the_defaults_sent_make_no_row(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert put(api, DEFAULTS) == {"athlete": True, **DEFAULTS}
    assert rows(engine) == []


def test_the_same_preferences_twice_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, SATURDAY_LONG)
    before = every_table(engine)

    assert put(api, SATURDAY_LONG) == first
    # Every column, `updated_at` among them, is as it was.
    assert every_table(engine) == before


def test_the_preferences_leave_the_limits_as_they_were(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    assert api.put(AVAILABILITY, json=limits(1, 10.5)).status_code == 200

    put(api, SATURDAY_LONG)

    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        # 10.5 hours is 630 minutes.
        assert (row.max_sessions_per_day, row.weekly_minutes_max) == (1, 630)
        assert (row.long_ride_day, row.rest_day, row.easy_rides) == ("sat", "mon", "outdoor")
    availability = api.get(AVAILABILITY).json()
    assert (availability["max_sessions_per_day"], availability["weekly_hours_max"]) == (1, 10.5)


def test_without_an_athlete_nothing_can_be_saved(api: TestClient, engine: Engine) -> None:
    assert (api.put(PREFERENCES, json=SATURDAY_LONG).status_code, rows(engine)) == (409, [])
    # Before the days are looked at.
    response = api.put(PREFERENCES, json=SATURDAY_LONG | {"rest_day": "sat"})
    assert (response.status_code, response.json()["detail"]) == (409, NO_ATHLETE)


def test_the_long_ride_and_the_rest_day_cannot_be_the_same_day(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, SATURDAY_LONG)
    before = every_table(engine)

    response = api.put(PREFERENCES, json=SATURDAY_LONG | {"rest_day": "sat"})

    assert (response.status_code, response.json()["detail"]) == (
        422,
        "The long ride and the rest day cannot be the same day",
    )
    assert every_table(engine) == before


def test_a_read_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    put(api, SATURDAY_LONG)
    before = every_table(engine)

    assert api.get(PREFERENCES).status_code == 200
    assert every_table(engine) == before


@pytest.mark.parametrize(
    "sent",
    [
        SATURDAY_LONG | {"long_ride_day": "saturday"},
        SATURDAY_LONG | {"rest_day": "someday"},
        SATURDAY_LONG | {"easy_rides": "indoor"},
        {"long_ride_day": "sat", "rest_day": "mon"},
    ],
)
def test_what_the_framework_refuses_is_its_own_list(
    api: TestClient, athlete: Athlete, engine: Engine, sent: dict[str, Any]
) -> None:
    response = api.put(PREFERENCES, json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert rows(engine) == []
