"""Work that a schedule starts, not a person (spec 5.5).

Every activity here is made up, and so is the secret.
"""

import logging
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any, get_args

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from app.api import jobs
from app.db.locks import wait_for_lock
from app.db.models import GarminTry
from app.ingestion.garmin import Answer, GarminReads, Outcome, ask_for_a_token
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.accounts import an_athlete
from tests.conftest import TEST_PASSWORD, GarminGuard, make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals

pytestmark = pytest.mark.db

JOB = "/api/internal/jobs/sync"
RUN = "/api/v1/sync/run"
BACKFILL = "/api/v1/sync/backfill"
STATUS = "/api/v1/sync/status"
LOGIN = "/api/v1/auth/login"
NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)

JOB_SECRET = "a-job-secret-made-up-for-the-tests-0123456789"
WITH_THE_SECRET = {"Authorization": f"Bearer {JOB_SECRET}"}


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def make_app_client(
    migrated_database: str, server: FakeIntervals
) -> Iterator[Callable[..., TestClient]]:
    """The application on a real database, talking to a fake Intervals.icu. Nobody is logged in."""
    clients: list[TestClient] = []

    def make(**settings: object) -> TestClient:
        settings.setdefault("intervals_api_key", API_KEY)
        settings.setdefault("job_secret", JOB_SECRET)
        app = create_app(make_settings(database_url=migrated_database, **settings))
        if settings["intervals_api_key"] is not None:
            app.state.intervals_client_factory = lambda key: IntervalsClient(
                key.get_secret_value(),
                transport=httpx2.MockTransport(server.handle),
                sleep=server.sleep,
            )
        app.state.clock = lambda: NOW
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def api(make_app_client: Callable[..., TestClient]) -> TestClient:
    """The application with a job secret set."""
    return make_app_client()


def serve_a_sync(server: FakeIntervals, *, streams: bool = True) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    server.reply([payloads.WELLNESS_DAY])
    if streams:
        # A sync goes on to fetch the streams of both rides, the newer one first.
        server.reply(payloads.OUTDOOR_RIDE_STREAMS)
        server.reply(payloads.TRAINER_RIDE_STREAMS)


def status_as_the_athlete(client: TestClient) -> dict[str, Any]:
    """What the Settings screen would show. It takes the login; the job secret would not do."""
    assert client.post(LOGIN, json={"password": TEST_PASSWORD}).is_success
    status: dict[str, Any] = client.get(STATUS).json()
    return status


# --- who may call -----------------------------------------------------------------------


def test_while_no_secret_is_set_every_job_call_is_refused(
    make_app_client: Callable[..., TestClient], server: FakeIntervals
) -> None:
    unset = make_app_client(job_secret=None)

    for headers in ({}, WITH_THE_SECRET, {"Authorization": "Bearer "}):
        response = unset.post(JOB, headers=headers)

        # Not 401: nothing the caller could send would be right.
        assert response.status_code == 403
        assert response.json() == {"detail": "Jobs are not set up: JOB_SECRET is not set"}
    assert server.requests == []


def test_a_call_without_the_secret_is_refused(api: TestClient, server: FakeIntervals) -> None:
    response = api.post(JOB)

    assert response.status_code == 401
    assert response.json() == {"detail": "The job secret is missing or wrong"}
    assert response.headers["www-authenticate"] == "Bearer"
    assert server.requests == []


@pytest.mark.parametrize(
    "authorization",
    [
        "Bearer not-the-secret-but-as-long-as-one-0123456789",
        f"Bearer {JOB_SECRET}x",
        f"Bearer {JOB_SECRET[:-1]}",
        f"Bearer {JOB_SECRET.upper()}",
        "Bearer ",
        "Bearer",
        # The right secret, sent the wrong way.
        f"Basic {JOB_SECRET}",
        JOB_SECRET,
        # Bytes that are not ASCII must be refused, not trip the comparison.
        "Bearer sécret-with-an-accent-0123456789-abcdef".encode(),
    ],
)
def test_a_call_with_anything_but_the_secret_is_refused(
    api: TestClient, server: FakeIntervals, authorization: str | bytes
) -> None:
    sent = authorization if isinstance(authorization, bytes) else authorization.encode()

    response = api.post(JOB, headers=[(b"Authorization", sent)])

    assert response.status_code == 401
    assert server.requests == []


def test_a_session_does_not_open_a_job(api: TestClient, server: FakeIntervals) -> None:
    assert api.post(LOGIN, json={"password": TEST_PASSWORD}).is_success

    response = api.post(JOB)

    assert response.status_code == 401
    assert server.requests == []


def test_the_job_secret_opens_nothing_behind_the_login(
    api: TestClient, server: FakeIntervals
) -> None:
    # It can start a job and read nothing (spec 5.6).
    assert api.get(STATUS, headers=WITH_THE_SECRET).status_code == 401
    assert api.post(RUN, headers=WITH_THE_SECRET).status_code == 401
    assert api.post(BACKFILL, headers=WITH_THE_SECRET).status_code == 401
    assert api.get("/api/v1/calendar", headers=WITH_THE_SECRET).status_code == 401
    assert server.requests == []


def test_a_refused_call_is_logged_with_the_caller_and_never_what_it_sent(
    make_app_client: Callable[..., TestClient], caplog: pytest.LogCaptureFixture
) -> None:
    behind_a_proxy = make_app_client(trusted_proxy_hops=1)
    guess = "a-guess-at-the-secret-0123456789-abcdefghij"

    with caplog.at_level(logging.WARNING, logger="app.auth"):
        behind_a_proxy.post(
            JOB,
            headers={"Authorization": f"Bearer {guess}", "X-Forwarded-For": "203.0.113.7"},
        )

    (record,) = caplog.records
    message = record.getMessage()
    assert "Job call refused" in message
    assert "client=203.0.113.7" in message
    assert guess not in message
    assert JOB_SECRET not in message


def test_a_call_refused_for_want_of_a_secret_on_the_service_is_logged_too(
    make_app_client: Callable[..., TestClient], caplog: pytest.LogCaptureFixture
) -> None:
    unset = make_app_client(job_secret=None)

    with caplog.at_level(logging.WARNING, logger="app.auth"):
        unset.post(JOB, headers=WITH_THE_SECRET)

    (record,) = caplog.records
    assert "JOB_SECRET is not set" in record.getMessage()
    assert JOB_SECRET not in record.getMessage()


# --- what it does -----------------------------------------------------------------------


def test_the_job_syncs_and_answers_with_no_body(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)

    response = api.post(JOB, headers=WITH_THE_SECRET)

    # A status and nothing else: the caller's log is public (spec 5.5).
    assert response.status_code == 204
    assert response.content == b""
    assert response.headers["cache-control"] == "no-store"


def test_the_job_leaves_what_sync_now_leaves(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)

    api.post(JOB, headers=WITH_THE_SECRET)

    status = status_as_the_athlete(api)
    assert datetime.fromisoformat(status["last_succeeded_at"]) == NOW
    assert status["last_error"] is None
    assert status["last_result"]["activities_created"] == 2
    assert status["last_result"]["wellness_created"] == 1
    assert status["last_result"]["oldest"] == "2026-11-08"
    # The streams of what it brought in, their numbers and the daily series, too.
    assert status["streams_pending"] == 0
    assert status["model_pending"] == 0
    assert status["daily_load_days"] == 2


def test_a_second_job_call_writes_nothing(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)
    api.post(JOB, headers=WITH_THE_SECRET)
    server.requests.clear()

    serve_a_sync(server, streams=False)
    response = api.post(JOB, headers=WITH_THE_SECRET)

    assert response.status_code == 204
    assert len(server.requests) == 3  # the profile and the two lists; no streams
    found = status_as_the_athlete(api)["last_result"]
    assert (found["activities_created"], found["activities_unchanged"]) == (0, 2)


def test_a_sync_that_is_already_running_is_not_a_failure(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    engine = create_engine(migrated_database)
    athlete_id = an_athlete(engine, "Test Athlete")
    with engine.connect() as other:
        # Someone pressed Sync now at this moment: the work is being done.
        wait_for_lock(other, "intervals-sync", athlete_id)

        response = api.post(JOB, headers=WITH_THE_SECRET)

    engine.dispose()
    assert response.status_code == 204
    assert response.content == b""
    assert server.requests == []


# --- when the work fails ------------------------------------------------------------------
#
# The status is the one Sync now would get, and there is still no body. Why it
# failed is on the Settings screen, behind the login.


def test_without_an_api_key_the_job_answers_409_and_nothing_else(
    make_app_client: Callable[..., TestClient], server: FakeIntervals
) -> None:
    unconnected = make_app_client(intervals_api_key=None)

    response = unconnected.post(JOB, headers=WITH_THE_SECRET)

    assert response.status_code == 409
    assert response.content == b""
    assert server.requests == []


def test_a_key_that_intervals_refuses_is_a_502_and_nothing_else(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply({"error": "nope"}, status=401)

    response = api.post(JOB, headers=WITH_THE_SECRET)

    assert response.status_code == 502
    assert response.content == b""


def test_intervals_being_down_is_a_502_and_nothing_of_what_it_sent(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=503, text="resting HR 47 for Test Athlete")

    response = api.post(JOB, headers=WITH_THE_SECRET)

    assert response.status_code == 502
    assert response.content == b""
    assert status_as_the_athlete(api)["configured"] is True


def test_a_rate_limit_is_a_503_that_says_when_to_come_back(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "370"})

    response = api.post(JOB, headers=WITH_THE_SECRET)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "370"
    assert response.content == b""


def test_a_late_sync_that_would_lose_much_answers_409_and_keeps_its_counts_to_itself(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    rides = [
        {
            **payloads.TRAINER_RIDE,
            "id": f"i5{n:05d}",
            "start_date_local": f"2026-11-{n + 9:02d}T07:00:00",
            "start_date": f"2026-11-{n + 9:02d}T10:00:00Z",
        }
        for n in range(12)
    ]
    assert api.post(LOGIN, json={"password": TEST_PASSWORD}).is_success
    server.reply(payloads.ATHLETE)
    server.reply(rides)
    server.reply([])
    assert api.post(BACKFILL).status_code == 200
    # As if the last sync had been three weeks ago: this one asks about more
    # than its usual 14 days, and so is held to the import's guard (spec 7.2).
    engine = create_engine(migrated_database)
    with engine.begin() as connection:
        connection.execute(
            text("update sync_state set last_succeeded_at = :moment"),
            {"moment": datetime(2026, 11, 1, 15, 0, tzinfo=UTC)},
        )
    engine.dispose()

    server.reply(payloads.ATHLETE)
    server.reply(rides[:1])
    server.reply([])
    response = api.post(JOB, headers=WITH_THE_SECRET)

    assert response.status_code == 409
    # "11 of the 12 activities" is for the Settings screen, not for a public log.
    assert response.content == b""
    status = api.get(STATUS).json()
    assert status["last_error"] == (
        "11 of the 12 activities stored for this period are missing from Intervals.icu. "
        "Nothing was changed."
    )
    assert (status["refused"]["gone"], status["refused"]["stored"]) == (11, 12)


# --- the try at Garmin's door ---------------------------------------------------------------
#
# After its own work the sync job asks Garmin for a token, at most once in 23 hours (spec
# 7.5). It changes nothing of what the job answers.

GARMIN_KEY = "made-up-garmin-key"


class Garmin:
    """Stands for the request, on `app`: answers one thing and keeps the keys it was given."""

    def __init__(self, app: FastAPI, answer: Answer | Exception) -> None:
        self.engine = app.state.engine
        self.answer = answer
        self.keys: list[str] = []
        app.state.ask_garmin = self.ask

    def ask(self, key: SecretStr) -> Answer:
        # The job holds no connection meanwhile.
        assert isinstance(self.engine.pool, QueuePool)
        assert self.engine.pool.checkedout() == 0
        self.keys.append(key.get_secret_value())
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def kept(self) -> list[tuple[datetime, str | None, int | None]]:
        with Session(self.engine) as session:
            rows = session.scalars(select(GarminTry))
            return [(row.tried_at, row.outcome, row.status_code) for row in rows]


@pytest.fixture
def with_garmin(
    make_app_client: Callable[..., TestClient],
) -> Callable[..., tuple[TestClient, Garmin]]:
    def make(
        answer: Answer | Exception, *, garmin_api_key: str | None = GARMIN_KEY
    ) -> tuple[TestClient, Garmin]:
        client = make_app_client(garmin_api_key=garmin_api_key)
        assert isinstance(client.app, FastAPI)
        return client, Garmin(client.app, answer)

    return make


type WithGarmin = Callable[..., tuple[TestClient, Garmin]]


def test_the_application_asks_garmin_itself(
    the_ways_to_garmin_as_shipped: None, api: TestClient
) -> None:
    assert isinstance(api.app, FastAPI)
    assert api.app.state.ask_garmin is ask_for_a_token
    assert api.app.state.open_garmin is GarminReads


def test_a_job_that_reaches_garmin_fails_its_test_though_it_answers_204(
    make_app_client: Callable[..., TestClient], server: FakeIntervals, garmin_guard: GarminGuard
) -> None:
    client = make_app_client(garmin_api_key=GARMIN_KEY)
    serve_a_sync(server)

    assert client.post(JOB, headers=WITH_THE_SECRET).status_code == 204

    # What the guard does at the end of every test.
    with pytest.raises(AssertionError, match="a test reached Garmin by ask_for_a_token") as failed:
        garmin_guard.check()
    assert GARMIN_KEY not in str(failed.value)
    garmin_guard.reached.clear()


@pytest.mark.parametrize("outcome", get_args(Outcome.__value__))
def test_the_job_tries_after_a_sync_and_answers_the_same_whatever_came_of_it(
    with_garmin: WithGarmin, server: FakeIntervals, outcome: Outcome
) -> None:
    client, garmin = with_garmin(Answer(outcome, 418))
    serve_a_sync(server)

    response = client.post(JOB, headers=WITH_THE_SECRET)

    assert (response.status_code, response.content) == (204, b"")
    assert garmin.keys == [GARMIN_KEY]
    assert garmin.kept() == [(NOW, outcome, 418)]


def test_a_second_job_call_the_same_day_does_not_try_again(
    with_garmin: WithGarmin, server: FakeIntervals
) -> None:
    client, garmin = with_garmin(Answer("granted", 200))
    serve_a_sync(server)
    client.post(JOB, headers=WITH_THE_SECRET)
    serve_a_sync(server, streams=False)

    assert client.post(JOB, headers=WITH_THE_SECRET).status_code == 204

    assert len(garmin.keys) == len(garmin.kept()) == 1


def test_a_try_that_fails_changes_no_answer_and_logs_its_class_alone(
    with_garmin: WithGarmin, server: FakeIntervals, caplog: pytest.LogCaptureFixture
) -> None:
    client, garmin = with_garmin(ValueError(f"asked with {GARMIN_KEY}"))
    serve_a_sync(server)

    with caplog.at_level(logging.DEBUG):
        response = client.post(JOB, headers=WITH_THE_SECRET)

    assert (response.status_code, response.content) == (204, b"")
    assert garmin.kept() == [(NOW, None, None)]
    (record,) = [one for one in caplog.records if one.name == "app.jobs"]
    assert record.getMessage() == "The try at Garmin's door failed: ValueError"
    assert record.exc_info is None
    assert GARMIN_KEY not in caplog.text


def test_a_sync_that_fails_answers_its_own_status_and_the_try_is_made(
    with_garmin: WithGarmin, server: FakeIntervals
) -> None:
    client, garmin = with_garmin(Answer("granted", 200))
    server.reply({"error": "nope"}, status=401)

    response = client.post(JOB, headers=WITH_THE_SECRET)

    assert (response.status_code, response.content) == (502, b"")
    assert garmin.kept() == [(NOW, "granted", 200)]


def test_without_a_garmin_key_nothing_is_tried(
    with_garmin: WithGarmin, server: FakeIntervals
) -> None:
    client, garmin = with_garmin(Answer("granted", 200), garmin_api_key=None)
    serve_a_sync(server)

    assert client.post(JOB, headers=WITH_THE_SECRET).status_code == 204

    assert garmin.keys == []
    assert garmin.kept() == []


@pytest.mark.parametrize(("gone", "tries"), [(119.9, 1), (120.0, 0)])
def test_nothing_is_tried_once_120_seconds_have_gone(
    with_garmin: WithGarmin,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
    gone: float,
    tries: int,
) -> None:
    client, garmin = with_garmin(Answer("granted", 200))
    serve_a_sync(server)
    # The clock is read when the request starts and again before the try.
    monkeypatch.setattr(jobs, "monotonic", iter([1_000.0, 1_000.0 + gone]).__next__)

    assert client.post(JOB, headers=WITH_THE_SECRET).status_code == 204

    assert len(garmin.keys) == len(garmin.kept()) == tries


# --- how it describes itself -----------------------------------------------------------------


def test_the_api_describes_the_job_and_how_to_be_let_in(api: TestClient) -> None:
    described = api.get("/api/openapi.json").json()

    job = described["paths"][JOB]["post"]
    assert set(job["responses"]) >= {"204", "401", "403", "409", "502", "503"}
    # No answer of the job has a body to describe.
    assert all("content" not in answer for answer in job["responses"].values())
    (scheme,) = job["security"]
    assert described["components"]["securitySchemes"][next(iter(scheme))] == {
        "type": "http",
        "scheme": "bearer",
        "description": "The job secret, `JOB_SECRET` on the service.",
    }
