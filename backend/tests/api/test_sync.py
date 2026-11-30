from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals

pytestmark = pytest.mark.db

RUN = "/api/v1/sync/run"
STATUS = "/api/v1/sync/status"
NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)

NOTHING = {
    "activities_created": 0,
    "activities_updated": 0,
    "activities_unchanged": 0,
    "activities_deleted": 0,
    "stubs_skipped": 0,
    "wellness_created": 0,
    "wellness_updated": 0,
    "wellness_unchanged": 0,
}


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def make_app_client(
    migrated_database: str, server: FakeIntervals
) -> Iterator[Callable[..., TestClient]]:
    """The application on a real database, talking to a fake Intervals.icu."""
    clients: list[TestClient] = []

    def make(*, logged_in: bool = True, **settings: object) -> TestClient:
        settings.setdefault("intervals_api_key", API_KEY)
        app = create_app(make_settings(database_url=migrated_database, **settings))
        if settings["intervals_api_key"] is not None:
            app.state.intervals_client_factory = lambda: IntervalsClient(
                API_KEY, transport=httpx2.MockTransport(server.handle), sleep=server.sleep
            )
        app.state.clock = lambda: NOW
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        if logged_in:
            assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def api(make_app_client: Callable[..., TestClient]) -> TestClient:
    return make_app_client()


def serve_a_sync(server: FakeIntervals) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    server.reply([payloads.WELLNESS_DAY])


# --- behind the login -------------------------------------------------------------------


def test_sync_routes_need_a_session(
    make_app_client: Callable[..., TestClient], server: FakeIntervals
) -> None:
    anonymous = make_app_client(logged_in=False)

    assert anonymous.post(RUN).status_code == 401
    assert anonymous.get(STATUS).status_code == 401
    assert server.requests == []


# --- running a sync ---------------------------------------------------------------------


def test_run_reconciles_and_reports_what_it_did(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)

    response = api.post(RUN)

    assert response.status_code == 200
    assert response.json() == {**NOTHING, "activities_created": 2, "wellness_created": 1}


def test_running_again_changes_nothing(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)
    api.post(RUN)

    serve_a_sync(server)
    response = api.post(RUN)

    assert response.json() == {**NOTHING, "activities_unchanged": 2, "wellness_unchanged": 1}


# --- status -----------------------------------------------------------------------------


def test_status_before_any_sync(api: TestClient) -> None:
    assert api.get(STATUS).json() == {
        "configured": True,
        "last_succeeded_at": None,
        "last_failed_at": None,
        "last_error": None,
        "last_result": None,
    }


def test_status_after_a_sync(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)
    api.post(RUN)

    status = api.get(STATUS).json()

    assert status["configured"] is True
    assert datetime.fromisoformat(status["last_succeeded_at"]) == NOW
    assert status["last_error"] is None
    assert status["last_result"] == {**NOTHING, "activities_created": 2, "wellness_created": 1}


def test_status_after_a_failed_sync_keeps_the_last_success(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_sync(server)
    api.post(RUN)

    server.reply(status=503, text="down")
    api.post(RUN)

    status = api.get(STATUS).json()
    assert datetime.fromisoformat(status["last_succeeded_at"]) == NOW
    assert datetime.fromisoformat(status["last_failed_at"]) == NOW
    assert status["last_error"] == "/athlete/0: HTTP 503"


# --- when it cannot run -----------------------------------------------------------------


def test_without_an_api_key_the_sync_says_so(
    make_app_client: Callable[..., TestClient], server: FakeIntervals
) -> None:
    api = make_app_client(intervals_api_key=None)

    response = api.post(RUN)

    assert response.status_code == 409
    assert "INTERVALS_API_KEY" in response.json()["detail"]
    assert api.get(STATUS).json()["configured"] is False
    assert server.requests == []


def test_key_refused_by_intervals_is_a_502_that_says_so(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply({"error": "nope"}, status=401)

    response = api.post(RUN)

    assert response.status_code == 502
    assert response.json()["detail"] == "Intervals.icu did not accept the API key"


def test_intervals_being_down_is_a_502(api: TestClient, server: FakeIntervals) -> None:
    server.reply(status=503, text="down")

    response = api.post(RUN)

    assert response.status_code == 502
    assert response.json()["detail"] == "Intervals.icu could not be reached"


def test_rate_limit_is_a_503_that_says_when_to_come_back(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "370"})

    response = api.post(RUN)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "370"


def test_second_sync_while_one_runs_is_refused(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    engine = create_engine(migrated_database)
    with engine.connect() as other:
        other.execute(text("select pg_advisory_xact_lock(hashtext('intervals-sync'))"))

        response = api.post(RUN)

    engine.dispose()
    assert response.status_code == 409
    assert response.json()["detail"] == "A sync is already running"
    assert server.requests == []


def test_error_replies_do_not_carry_what_intervals_sent(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=500, text="resting HR 47 for Test Athlete")

    response = api.post(RUN)

    assert "Test Athlete" not in response.text
    assert "47" not in response.text
