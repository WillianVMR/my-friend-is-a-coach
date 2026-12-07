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

SATURDAY_LONG: dict[str, Any] = {
    "long_ride_day": "sat",
    "rest_day": "mon",
    "easy_rides": "outdoor",
    "long_run_day": "wed",
    "bricks": {},
}
DEFAULTS: dict[str, Any] = {
    "long_ride_day": None,
    "rest_day": None,
    "easy_rides": "trainer",
    "long_run_day": None,
    "bricks": {},
}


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
        assert (
            row.athlete_id,
            row.long_ride_day,
            row.rest_day,
            row.easy_rides,
            row.long_run_day,
        ) == (athlete.id, "sat", "mon", "outdoor", "wed")
        # The limits made with the row are their defaults.
        assert (row.max_sessions_per_day, row.weekly_minutes_max) == (2, None)


def test_a_preference_can_be_taken_away(api: TestClient, athlete: Athlete) -> None:
    put(api, SATURDAY_LONG)

    after = put(
        api,
        {"long_ride_day": None, "rest_day": "mon", "easy_rides": "trainer", "long_run_day": None},
    )

    assert after == {
        "athlete": True,
        "long_ride_day": None,
        "rest_day": "mon",
        "easy_rides": "trainer",
        "long_run_day": None,
        "bricks": {},
    }


def test_a_body_without_the_long_run_day_says_none(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Absent is null: a body of the three preferences of stage 2 still works, and
    # takes a long-run day stored before away.
    put(api, SATURDAY_LONG)
    without = {key: value for key, value in SATURDAY_LONG.items() if key != "long_run_day"}

    assert put(api, without) == {"athlete": True, **without, "long_run_day": None}
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().long_run_day is None


def test_only_a_long_run_day_makes_the_row(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    assert put(api, DEFAULTS | {"long_run_day": "sun"}) == {
        "athlete": True,
        **DEFAULTS,
        "long_run_day": "sun",
    }
    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (row.long_ride_day, row.rest_day, row.easy_rides, row.long_run_day) == (
            None,
            None,
            "trainer",
            "sun",
        )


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


@pytest.mark.parametrize(
    ("days", "sentence"),
    [
        (
            {"rest_day": "wed", "long_run_day": "wed"},
            "The long run and the rest day cannot be the same day",
        ),
        (
            {"long_run_day": "sat"},
            "The long run and the long ride cannot be the same day",
        ),
        (
            {"long_run_day": "sun"},
            "The long run cannot be the day after the long ride",
        ),
        # Both the rest day's and the day after's: the rest day's comes first.
        (
            {"rest_day": "sun", "long_run_day": "sun"},
            "The long run and the rest day cannot be the same day",
        ),
        # And the long ride's and the rest day's before every rule of the long run.
        (
            {"rest_day": "sat", "long_run_day": "sat"},
            "The long ride and the rest day cannot be the same day",
        ),
    ],
)
def test_a_long_run_day_that_does_not_go_with_the_others_is_refused(
    api: TestClient, athlete: Athlete, engine: Engine, days: dict[str, str], sentence: str
) -> None:
    put(api, SATURDAY_LONG)
    before = every_table(engine)

    response = api.put(PREFERENCES, json=SATURDAY_LONG | days)

    assert (response.status_code, response.json()["detail"]) == (422, sentence)
    assert every_table(engine) == before


def test_bricks_go_round_in_weekday_order(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Sent with Sunday first; answered and read with Monday first.
    bricks = {"sun": "swim_run", "sat": "bike_run", "tue": "swim_bike"}

    after = put(api, SATURDAY_LONG | {"long_run_day": "thu", "bricks": bricks})

    assert list(after["bricks"].items()) == [
        ("tue", "swim_bike"),
        ("sat", "bike_run"),
        ("sun", "swim_run"),
    ]
    assert api.get(PREFERENCES).json() == after
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().bricks == bricks


def test_the_same_bricks_in_another_order_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, SATURDAY_LONG | {"bricks": {"tue": "swim_bike", "sat": "bike_run"}})
    before = every_table(engine)

    assert put(api, SATURDAY_LONG | {"bricks": {"sat": "bike_run", "tue": "swim_bike"}}) == first
    assert every_table(engine) == before


def test_only_a_brick_makes_the_row(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    assert put(api, DEFAULTS | {"bricks": {"fri": "swim_bike_run"}}) == {
        "athlete": True,
        **DEFAULTS,
        "bricks": {"fri": "swim_bike_run"},
    }
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().bricks == {"fri": "swim_bike_run"}


def test_a_body_without_bricks_takes_them_away(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    put(api, SATURDAY_LONG | {"bricks": {"sat": "bike_run"}})
    without = {key: value for key, value in SATURDAY_LONG.items() if key != "bricks"}

    assert put(api, without)["bricks"] == {}
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).one().bricks == {}


@pytest.mark.parametrize(
    ("bricks", "days", "sentence"),
    [
        ({"mon": "bike_run"}, {}, "A brick cannot be on the rest day"),
        ({"sat": "swim_run"}, {}, "A brick on the long ride's day must have a ride in it"),
        (
            {"wed": "bike_run"},
            {},
            "A brick on the long run's day must be a swim and then a run",
        ),
        # The long run's rules come before every brick's.
        (
            {"mon": "bike_run"},
            {"long_run_day": "sun"},
            "The long run cannot be the day after the long ride",
        ),
        # The rest day's rule on every brick, before the long ride's on any.
        (
            {"sat": "swim_run", "sun": "bike_run"},
            {"rest_day": "sun"},
            "A brick cannot be on the rest day",
        ),
    ],
)
def test_bricks_that_do_not_go_with_the_days_are_refused(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    bricks: dict[str, str],
    days: dict[str, str],
    sentence: str,
) -> None:
    put(api, SATURDAY_LONG)
    before = every_table(engine)

    response = api.put(PREFERENCES, json=SATURDAY_LONG | days | {"bricks": bricks})

    assert (response.status_code, response.json()["detail"]) == (422, sentence)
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
        SATURDAY_LONG | {"long_run_day": "wednesday"},
        SATURDAY_LONG | {"bricks": {"saturday": "bike_run"}},
        SATURDAY_LONG | {"bricks": {"sat": "run_bike"}},
        SATURDAY_LONG | {"bricks": ["sat", "bike_run"]},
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
