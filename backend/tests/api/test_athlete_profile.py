"""The athlete's profile: the time zone shown, the sports practiced (spec 3.1 and 16).

Every athlete here is made up.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.db.base import Base
from app.db.models import Athlete
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

PROFILE = "/api/v1/athlete"


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(
            name="Test Athlete", intervals_athlete_id="i0001", timezone="Europe/Lisbon"
        )
        session.add(athlete)
    return athlete


def put(api: TestClient, sent: dict[str, Any]) -> dict[str, Any]:
    response = api.put(PROFILE, json=sent)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def stored(engine: Engine) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(Athlete.__table__))]


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


def test_both_routes_need_a_login(anonymous: TestClient, athlete: Athlete, engine: Engine) -> None:
    before = every_table(engine)

    assert anonymous.get(PROFILE).status_code == 401
    assert anonymous.put(PROFILE, json={"sports": ["run"]}).status_code == 401
    assert every_table(engine) == before


def test_every_answer_is_not_to_be_stored(api: TestClient, athlete: Athlete) -> None:
    for response in (
        api.get(PROFILE),
        api.put(PROFILE, json={"sports": ["bike", "run"]}),
        api.put(PROFILE, json={"sports": []}),
    ):
        assert response.headers["cache-control"] == "no-store"


def test_before_there_is_an_athlete_the_profile_is_empty(api: TestClient, engine: Engine) -> None:
    response = api.get(PROFILE)

    assert response.status_code == 200
    assert response.json() == {"timezone": None, "sports": []}
    assert stored(engine) == []


def test_before_there_is_an_athlete_nothing_can_be_saved(api: TestClient, engine: Engine) -> None:
    response = api.put(PROFILE, json={"sports": ["bike", "run"]})

    assert (response.status_code, response.json()["detail"]) == (409, NO_ATHLETE)
    assert stored(engine) == []


@pytest.mark.parametrize(
    "sent",
    [{"sports": []}, {"sports": ["bike"], "timezone": "Europe/Lisbon"}, {}],
)
def test_before_there_is_an_athlete_a_body_it_cannot_take_is_still_the_frameworks_422(
    api: TestClient, engine: Engine, sent: dict[str, Any]
) -> None:
    # The framework reads the body before the route runs, so its own 422 comes
    # before the route's 409 (spec 16).
    response = api.put(PROFILE, json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert stored(engine) == []


def test_the_athlete_practices_the_bike_alone_until_they_say_otherwise(
    api: TestClient, athlete: Athlete
) -> None:
    assert api.get(PROFILE).json() == {"timezone": "Europe/Lisbon", "sports": ["bike"]}


def test_the_sports_are_stored_and_answered_in_the_order_bike_run_swim(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = put(api, {"sports": ["swim", "bike"]})

    assert after == {"timezone": "Europe/Lisbon", "sports": ["bike", "swim"]}
    assert api.get(PROFILE).json() == after
    with Session(engine) as session:
        assert session.get_one(Athlete, athlete.id).sports == ["bike", "swim"]


def test_a_save_is_just_the_new_set(api: TestClient, athlete: Athlete) -> None:
    put(api, {"sports": ["bike", "run", "swim"]})

    assert put(api, {"sports": ["run"]})["sports"] == ["run"]
    assert api.get(PROFILE).json()["sports"] == ["run"]


def test_the_same_sports_twice_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = put(api, {"sports": ["swim", "bike"]})
    before = every_table(engine)

    # In another order: the same set.
    assert put(api, {"sports": ["bike", "swim"]}) == first
    # Every column, `updated_at` among them, is as it was.
    assert every_table(engine) == before


def test_the_sports_the_athlete_starts_with_sent_again_write_nothing(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    before = every_table(engine)

    assert put(api, {"sports": ["bike"]})["sports"] == ["bike"]
    assert every_table(engine) == before


def test_a_read_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    put(api, {"sports": ["bike", "run"]})
    before = every_table(engine)

    assert api.get(PROFILE).status_code == 200
    assert every_table(engine) == before


@pytest.mark.parametrize(
    "sent",
    [
        {"sports": []},
        {"sports": ["bike", "bike"]},
        {"sports": ["ski"]},
        {"sports": ["bike", None]},
        {"sports": "bike"},
        # The time zone is changed in Intervals.icu, not here (decided by the
        # athlete on 2026-12-05, step 1 of stage 3), and no other field is taken.
        {"sports": ["bike"], "timezone": "Europe/Lisbon"},
        {"sports": ["bike"], "units": "metric"},
        {"timezone": "Europe/Lisbon"},
        {},
    ],
)
def test_what_the_framework_refuses_is_its_own_list(
    api: TestClient, athlete: Athlete, engine: Engine, sent: dict[str, Any]
) -> None:
    before = every_table(engine)

    response = api.put(PROFILE, json=sent)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert every_table(engine) == before


def test_the_profile_is_in_the_openapi_document(api: TestClient) -> None:
    described = api.get("/api/openapi.json").json()
    routes = described["paths"][PROFILE]

    assert routes["get"]["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/Profile"
    }
    assert routes["put"]["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ProfileSent"
    }
    assert set(routes["put"]["responses"]) == {"200", "409", "422"}
    sent = described["components"]["schemas"]["ProfileSent"]
    assert (sent["required"], sent["additionalProperties"]) == (["sports"], False)
