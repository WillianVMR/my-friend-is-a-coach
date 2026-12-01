"""The detail of one activity (spec 4.1 and 16). Every activity and number here is made up."""

import itertools
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION
from app.db.models import Activity, Athlete
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
DAY = date(2026, 11, 24)

NOT_FOUND = {"detail": "No such activity. It may be gone from Intervals.icu"}

_numbers = itertools.count(100001)


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in."""
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: NOW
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


def add(engine: Engine, athlete: Athlete, *, at: str = "09:05:12", **values: Any) -> Activity:
    """An activity that started on DAY at `at`, in UTC."""
    values.setdefault("intervals_id", f"i{next(_numbers)}")
    values.setdefault("sport", "bike")
    values.setdefault("type", "VirtualRide")
    with Session(engine, expire_on_commit=False) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            start_time=datetime.combine(DAY, time.fromisoformat(at), tzinfo=UTC),
            local_date=DAY,
            raw={},
            **values,
        )
        session.add(activity)
    return activity


def detail(api: TestClient, activity: Activity) -> dict[str, Any]:
    response = api.get(f"/api/v1/activities/{activity.id}")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


# --- asking -----------------------------------------------------------------------------------


def test_the_detail_needs_a_login(anonymous: TestClient, engine: Engine, athlete: Athlete) -> None:
    ride = add(engine, athlete)

    assert anonymous.get(f"/api/v1/activities/{ride.id}").status_code == 401


def test_an_activity_nobody_stored_is_not_found(api: TestClient, athlete: Athlete) -> None:
    response = api.get(f"/api/v1/activities/{uuid.uuid7()}")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_before_the_first_sync_no_activity_is_found(api: TestClient) -> None:
    response = api.get(f"/api/v1/activities/{uuid.uuid7()}")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_what_is_not_an_id_is_refused(api: TestClient) -> None:
    assert api.get("/api/v1/activities/the-long-ride").status_code == 422


def test_an_activity_gone_from_intervals_icu_is_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    gone = add(engine, athlete, deleted_at=NOW)

    response = api.get(f"/api/v1/activities/{gone.id}")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


# --- what it carries --------------------------------------------------------------------------


def test_a_trainer_ride_carries_what_its_page_shows(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = add(
        engine,
        athlete,
        intervals_id="i100002",
        name="Sweet spot on the trainer",
        moving_seconds=3600,
        elapsed_seconds=3725,
        distance_m=31250.5,
        average_watts=182,
        intervals_weighted_watts=197,
        average_heartrate=141,
        intervals_load=64,
        intervals_ftp=250,
        indoor=True,
        measured_power=True,
        source="ZWIFT",
        device_name="Zwift",
        normalized_watts=195.4,
        load=61.5,
        model_version=MODEL_VERSION,
    )

    assert detail(api, ride) == {
        "id": str(ride.id),
        "intervals_id": "i100002",
        "timezone": "America/Sao_Paulo",
        "start_time": "2026-11-24T09:05:12Z",
        "day": "2026-11-24",
        "sport": "bike",
        "type": "VirtualRide",
        "name": "Sweet spot on the trainer",
        "indoor": True,
        "device": "Zwift",
        "moving_seconds": 3600,
        "elapsed_seconds": 3725,
        "distance_m": 31250.5,
        "average_heartrate": 141,
        "average_watts": 182,
        "normalized_watts": 195.4,
        "intervals_normalized_watts": 197,
        "load": 61.5,
        "load_source": "ours",
        "intervals_load": 64,
        "ftp": 250,
        "counts": True,
        "duplicate_group": None,
        "copies": [],
    }


def test_an_activity_with_little_recorded_carries_little(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    yoga = add(engine, athlete, sport="other", type="Yoga", elapsed_seconds=1800)

    body = detail(api, yoga)

    assert body["name"] is None
    assert body["indoor"] is None
    assert body["device"] is None
    assert (body["moving_seconds"], body["elapsed_seconds"]) == (None, 1800)
    assert body["distance_m"] is None
    assert (body["average_heartrate"], body["average_watts"]) == (None, None)
    assert (body["normalized_watts"], body["intervals_normalized_watts"]) == (None, None)
    assert (body["load"], body["load_source"], body["intervals_load"]) == (None, None, None)
    assert body["ftp"] is None


def test_power_that_was_not_measured_is_not_shown(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Intervals.icu estimates power for an outdoor ride. An estimate is not a
    # measurement (decision D3).
    ride = add(
        engine,
        athlete,
        type="Ride",
        measured_power=False,
        average_watts=150,
        intervals_weighted_watts=165,
    )

    body = detail(api, ride)

    assert body["average_watts"] is None
    assert body["intervals_normalized_watts"] is None


def test_normalized_power_from_older_formulas_is_not_shown_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = add(
        engine,
        athlete,
        measured_power=True,
        normalized_watts=195.4,
        intervals_weighted_watts=197,
        model_version=MODEL_VERSION - 1,
    )

    body = detail(api, ride)

    assert body["normalized_watts"] is None
    assert body["intervals_normalized_watts"] == 197


def test_the_load_is_intervals_icus_where_we_have_none_and_says_so(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    swim = add(engine, athlete, sport="swim", type="Swim", intervals_load=38)

    body = detail(api, swim)

    assert (body["load"], body["load_source"], body["intervals_load"]) == (38.0, "intervals", 38)


def test_the_ftp_is_given_only_with_a_load_it_was_used_for(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Intervals.icu holds an FTP for every ride. Only our load was worked out
    # with it here; theirs for a ride without power was not.
    watch = add(engine, athlete, type="Ride", intervals_load=58, intervals_ftp=250)

    body = detail(api, watch)

    assert body["load_source"] == "intervals"
    assert body["ftp"] is None


# --- copies of one workout --------------------------------------------------------------------


def test_the_one_that_counts_names_its_copy(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted = add(engine, athlete, at="09:05:12", name="Sweet spot on the trainer")
    copy = add(
        engine,
        athlete,
        at="09:04:40",
        type="Ride",
        name="Indoor Cycling",
        device_name="Garmin fenix 6",
        dedup_group_id=counted.id,
        is_canonical=False,
    )
    with Session(engine) as session, session.begin():
        session.get_one(Activity, counted.id).dedup_group_id = counted.id

    body = detail(api, counted)

    assert body["counts"] is True
    assert body["duplicate_group"] == str(counted.id)
    assert body["copies"] == [
        {
            "id": str(copy.id),
            "start_time": "2026-11-24T09:04:40Z",
            "type": "Ride",
            "name": "Indoor Cycling",
            "device": "Garmin fenix 6",
            "counts": False,
        }
    ]


def test_a_copy_set_aside_names_the_one_that_counts_first(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    group = uuid.uuid7()
    # Three recordings of one workout; the first to start is not the one that counts.
    other = add(engine, athlete, at="09:04:00", dedup_group_id=group, is_canonical=False)
    counted = add(engine, athlete, at="09:05:12", dedup_group_id=group)
    copy = add(engine, athlete, at="09:04:40", dedup_group_id=group, is_canonical=False)

    body = detail(api, copy)

    assert body["counts"] is False
    assert [(one["id"], one["counts"]) for one in body["copies"]] == [
        (str(counted.id), True),
        (str(other.id), False),
    ]


def test_a_copy_gone_from_intervals_icu_is_not_named(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    group = uuid.uuid7()
    counted = add(engine, athlete, dedup_group_id=group)
    add(engine, athlete, at="09:04:40", dedup_group_id=group, is_canonical=False, deleted_at=NOW)

    assert detail(api, counted)["copies"] == []
