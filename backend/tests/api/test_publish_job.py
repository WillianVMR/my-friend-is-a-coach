"""The scheduled publish job (spec 5.5, a ruling of step 14 of stage 2).

It shares `publish_once` with Planning's Publish, as the sync job shares
`sync_once` with Sync now, and answers with a status and no body. Nothing here
reaches Intervals.icu: every client is the stand-in calendar's, through the
fixtures of `test_publish.py`, and every athlete, plan, session, event id and
secret is made up.

Today is Wednesday 13 January 2027, as in `test_publish.py`: a publish sends
the sessions from the 13th to the 26th, both included.
"""

import uuid
from collections.abc import Callable
from datetime import date, datetime, time, timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

from app.db.locks import wait_for_lock
from tests.accounts import whose
from tests.api import test_publish as publishing
from tests.api.made_up_plans import store_plan
from tests.api.test_jobs import JOB_SECRET, WITH_THE_SECRET
from tests.api.test_publish import (
    MADE_AT,
    NEXT_MONDAY,
    NOT_PUBLISHED,
    NOW,
    Clock,
    Connections,
    Weeks,
    easy,
    hash_of,
    published,
)
from tests.conftest import TEST_PASSWORD
from tests.ingestion.fake_calendar import FIRST_EVENT_ID, FakeCalendar, Fault

pytestmark = pytest.mark.db

# The fixtures of Publish's own tests: the stand-in calendar, the clock, the
# clients built, the application, and the made-up athlete and weeks. Pytest
# finds a fixture by the name it has in this module.
calendar = publishing.calendar
clock = publishing.clock
connections = publishing.connections
make_api = publishing.make_api
athlete_id = publishing.athlete_id
weeks = publishing.weeks

JOB = "/api/internal/jobs/publish"
RUN = "/api/v1/publish/run"
STATUS = "/api/v1/publish/status"
LOGIN = "/api/v1/auth/login"

# What the stand-in may say in a reply, which must never reach the job's answer.
WHAT_THE_FAR_SIDE_SAID = "made-up words of the far side: resting HR 47 for Test Athlete"


@pytest.fixture
def job(make_api: Callable[..., TestClient]) -> TestClient:
    """The application with writes on and a job secret set. Nobody is logged in."""
    return make_api(job_secret=JOB_SECRET, logged_in=False)


def call(client: TestClient) -> httpx2.Response:
    """Call the job as the workflow does, with the secret."""
    return client.post(JOB, headers=WITH_THE_SECRET)


def assert_no_body(response: httpx2.Response, status: int) -> None:
    # A status and nothing else: the caller's log is public (spec 5.5).
    assert response.status_code == status
    assert response.content == b""


# --- what it does -------------------------------------------------------------------------


def test_the_job_publishes_what_publish_would_and_answers_with_no_body(
    job: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    response = call(job)

    assert_no_body(response, 204)
    assert response.headers["cache-control"] == "no-store"
    # What POST /publish/run would answer as created 4, cannot 1: the 14th, the
    # 19th, the 21st and the 26th, in one upsert, ids 5001 to 5004; the mixed
    # ride of the 15th cannot be sent.
    (write,) = calendar.writes
    assert (write.method, write.url.path) == ("POST", "/api/v1/athlete/0/events/bulk")
    assert [event["external_id"] for event in calendar.events] == [
        str(weeks.a),
        str(weeks.b),
        str(weeks.c),
        str(weeks.d),
    ]
    first = FIRST_EVENT_ID
    # 45 minutes is 2,700 s and 45 points; 30 minutes is 1,800 s and 30.
    assert published(engine, weeks.a) == (first, hash_of(engine, weeks.a), NOW, 2_700, 45)
    assert published(engine, weeks.b) == (first + 1, hash_of(engine, weeks.b), NOW, 1_800, 30)
    assert published(engine, weeks.c) == (first + 2, hash_of(engine, weeks.c), NOW, 2_700, 45)
    assert published(engine, weeks.d) == (first + 3, hash_of(engine, weeks.d), NOW, 1_800, 30)
    for one in (weeks.yesterday, weeks.after, weeks.mixed):
        assert published(engine, one) == NOT_PUBLISHED


def test_planning_shows_what_the_job_published(
    job: TestClient, calendar: FakeCalendar, weeks: Weeks
) -> None:
    call(job)

    # What Planning reads, behind the login: the four sent and unchanged now,
    # and "Last published on" the job's time.
    assert job.post(LOGIN, json={"password": TEST_PASSWORD}).is_success
    status = job.get(STATUS).json()
    assert (status["unchanged"], status["cannot"], status["pending"]) == (4, 1, False)
    assert datetime.fromisoformat(status["last_published_at"]) == NOW


def test_a_second_job_call_sends_nothing(
    job: TestClient, engine: Engine, calendar: FakeCalendar, clock: Clock, weeks: Weeks
) -> None:
    call(job)
    requests = len(calendar.requests)
    stored = [published(engine, one) for one in (weeks.a, weeks.b, weeks.c, weeks.d)]
    clock.now = NOW + timedelta(minutes=5)

    response = call(job)

    assert_no_body(response, 204)
    # Nothing sent: the one read of the check for outside edits after the publish
    # (step 21 of stage 3).
    assert [(one.method, one.url.path) for one in calendar.requests[requests:]] == [
        ("GET", "/api/v1/athlete/0/events")
    ]
    assert [published(engine, one) for one in (weeks.a, weeks.b, weeks.c, weeks.d)] == stored


def test_before_there_is_an_athlete_the_job_does_nothing(
    job: TestClient, calendar: FakeCalendar, connections: Connections
) -> None:
    assert_no_body(call(job), 204)
    assert calendar.requests == []
    assert connections.clients == 0


def test_with_nothing_in_the_window_the_job_builds_no_client(
    job: TestClient,
    engine: Engine,
    calendar: FakeCalendar,
    connections: Connections,
    athlete_id: uuid.UUID,
) -> None:
    # The 27th is after the window's last day, the 26th.
    store_plan(
        engine,
        athlete_id,
        NEXT_MONDAY,
        [easy(date(2027, 1, 27), time(18, 0), 30, "Made-up ride of the 27th")],
        made_at=MADE_AT,
    )

    assert_no_body(call(job), 204)
    assert calendar.requests == []
    assert connections.clients == 0


def test_a_publish_that_is_already_running_is_not_a_failure(
    job: TestClient, migrated_database: str, calendar: FakeCalendar, weeks: Weeks
) -> None:
    other_engine = create_engine(migrated_database)
    with other_engine.connect() as other:
        # Someone pressed Publish at this moment: the work is being done.
        wait_for_lock(other, "intervals-publish", whose(other_engine))

        response = call(job)

    other_engine.dispose()
    assert_no_body(response, 204)
    assert calendar.requests == []


# --- when the work fails ------------------------------------------------------------------
#
# The status is the one Publish would get, and there is still no body. Why it
# failed is on Planning and Settings, behind the login.


def test_with_writes_off_the_job_answers_409_and_asks_nothing(
    make_api: Callable[..., TestClient],
    engine: Engine,
    calendar: FakeCalendar,
    connections: Connections,
    weeks: Weeks,
) -> None:
    off = make_api(writes=False, job_secret=JOB_SECRET, logged_in=False)

    assert_no_body(call(off), 409)
    assert calendar.requests == []
    assert connections.clients == 0
    assert published(engine, weeks.a) == NOT_PUBLISHED


def test_with_no_api_key_and_something_to_send_the_job_answers_409(
    make_api: Callable[..., TestClient], engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    unconnected = make_api(key=False, job_secret=JOB_SECRET, logged_in=False)

    assert_no_body(call(unconnected), 409)
    assert calendar.requests == []
    assert published(engine, weeks.a) == NOT_PUBLISHED


@pytest.mark.parametrize(
    "fault",
    [
        # The key refused.
        Fault.answer(401),
        # Down, or not answering.
        Fault.answer(500),
        Fault.before(httpx2.ConnectError("made up: refused")),
        # An answer that is not what was asked, with words of its own.
        Fault.garbled(text=WHAT_THE_FAR_SIDE_SAID),
    ],
    ids=["key refused", "a 500", "not reached", "garbled"],
)
def test_intervals_refusing_the_key_or_failing_is_a_502_and_nothing_else(
    job: TestClient, calendar: FakeCalendar, weeks: Weeks, fault: Fault
) -> None:
    calendar.fault_every("upsert_events", fault)

    response = call(job)

    assert_no_body(response, 502)
    assert WHAT_THE_FAR_SIDE_SAID not in response.text
    assert "Intervals.icu" not in response.text


def test_an_answer_that_lacks_an_event_sent_is_a_502(
    job: TestClient, engine: Engine, calendar: FakeCalendar, weeks: Weeks
) -> None:
    # Applied, and answered with the 14th's event alone.
    calendar.fault_every(
        "upsert_events",
        Fault.garbled([{"id": FIRST_EVENT_ID, "external_id": str(weeks.a)}]),
    )

    assert_no_body(call(job), 502)
    assert published(engine, weeks.a)[0] == FIRST_EVENT_ID
    assert published(engine, weeks.b) == NOT_PUBLISHED


def test_a_rate_limit_is_a_503_that_says_when_to_come_back(
    job: TestClient, calendar: FakeCalendar, weeks: Weeks
) -> None:
    calendar.fault_every("upsert_events", Fault.answer(429, headers={"Retry-After": "120"}))

    response = call(job)

    assert_no_body(response, 503)
    assert response.headers["retry-after"] == "120"


# --- who may call -------------------------------------------------------------------------
#
# The parametrized refusals of test_jobs.py call the sync job; these call this one.


def test_while_no_secret_is_set_the_publish_job_is_refused(
    make_api: Callable[..., TestClient], calendar: FakeCalendar, weeks: Weeks
) -> None:
    unset = make_api(logged_in=False)

    response = call(unset)

    assert response.status_code == 403
    assert calendar.requests == []


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer not-the-secret-but-as-long-as-one-0123456789"}],
    ids=["no secret", "a wrong one"],
)
def test_the_publish_job_without_the_secret_is_refused(
    job: TestClient, calendar: FakeCalendar, weeks: Weeks, headers: dict[str, str]
) -> None:
    response = job.post(JOB, headers=headers)

    assert response.status_code == 401
    assert calendar.requests == []


def test_a_session_does_not_open_the_publish_job(
    job: TestClient, calendar: FakeCalendar, weeks: Weeks
) -> None:
    assert job.post(LOGIN, json={"password": TEST_PASSWORD}).is_success

    response = job.post(JOB)

    assert response.status_code == 401
    assert calendar.requests == []


def test_the_job_secret_does_not_open_publish(
    job: TestClient, calendar: FakeCalendar, weeks: Weeks
) -> None:
    assert job.post(RUN, headers=WITH_THE_SECRET).status_code == 401
    assert job.get(STATUS, headers=WITH_THE_SECRET).status_code == 401
    assert calendar.requests == []


# --- how it describes itself --------------------------------------------------------------


def test_the_api_describes_the_publish_job(job: TestClient) -> None:
    described = job.get("/api/openapi.json").json()

    answers = described["paths"][JOB]["post"]["responses"]
    assert set(answers) >= {"204", "401", "403", "409", "502", "503"}
    # No answer of the job has a body to describe.
    assert all("content" not in answer for answer in answers.values())
    assert "publish" in answers["204"]["description"]
    conflict = answers["409"]["description"]
    assert "turned off" in conflict
    assert "API key" in conflict
    assert "Planning and Settings" in conflict
    assert described["paths"][JOB]["post"]["security"]
