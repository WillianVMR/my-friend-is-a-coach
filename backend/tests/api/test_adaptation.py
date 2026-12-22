"""The weekly adaptation report's routes and its job (spec 13.3, 5.5, 16; step 6 of stage 4).

`GET /adaptation/report` and `POST /adaptation/run` are behind the login; the job,
`POST /api/internal/jobs/adapt`, takes the job secret and answers 204 with no body. The
job and the run share `adapt_once`. Nothing here reaches Intervals.icu: the job asks
nothing of it. Every athlete, plan, ride and secret is made up; the week judged is that
of Monday 11 January 2027, as in `tests/adaptation/test_report_store.py`.
"""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, select
from sqlalchemy.orm import Session

from app.adaptation.weekly import (
    BASIS_SENTENCES,
    COUNTS_SENTENCE,
    CSS_PROPOSAL_SENTENCE,
    LEVEL_SENTENCES,
    PACE_PROPOSAL_SENTENCE,
    PROPOSAL_SENTENCES,
)
from app.api.adaptation import NO_METHODOLOGY, NO_REPORT, NOT_A_MONDAY, NOT_GENERATED
from app.api.athlete import NO_ATHLETE
from app.db.models import AdaptationReport, Athlete, PlannedSession
from app.main import create_app
from tests.adaptation.test_report_store import (
    MONDAY,
    NOW,
    POLARIZED,
    an_athlete,
    the_week,
)
from tests.adaptation.test_weekly_reads import (
    SHORT,
    a_run,
    a_swim,
    a_week,
    fill,
    in_force,
    ridden,
    three_weeks,
)
from tests.api.test_jobs import JOB_SECRET, WITH_THE_SECRET
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

JOB = "/api/internal/jobs/adapt"
REPORT = "/api/v1/adaptation/report"
RUN = "/api/v1/adaptation/run"
LOGIN = "/api/v1/auth/login"


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def make_api(migrated_database: str, clock: Clock) -> Iterator[Callable[..., TestClient]]:
    """The application on the test database, with the installed methodologies and a job
    secret set. Nobody is logged in unless asked."""
    clients: list[TestClient] = []

    def make(*, logged_in: bool = True, **settings: object) -> TestClient:
        settings.setdefault("job_secret", JOB_SECRET)
        app = create_app(make_settings(database_url=migrated_database, **settings))
        app.state.clock = clock
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        if logged_in:
            assert client.post(LOGIN, json={"password": TEST_PASSWORD}).is_success
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def api(make_api: Callable[..., TestClient]) -> TestClient:
    return make_api()


@pytest.fixture
def job(make_api: Callable[..., TestClient]) -> TestClient:
    return make_api(logged_in=False)


def call(client: TestClient) -> httpx2.Response:
    return client.post(JOB, headers=WITH_THE_SECRET)


def assert_no_body(response: httpx2.Response) -> None:
    # A status and nothing else: the caller's log is public (spec 5.5).
    assert response.status_code == 204
    assert response.content == b""
    assert response.headers["cache-control"] == "no-store"


def stored(engine: Engine) -> list[AdaptationReport]:
    with Session(engine) as session:
        return list(session.scalars(select(AdaptationReport).order_by(AdaptationReport.made_at)))


def refused(response: httpx2.Response, status: int, sentence: str) -> None:
    assert response.status_code == status
    assert response.json() == {"detail": sentence}
    assert response.headers["cache-control"] == "no-store"


# --- the job ---------------------------------------------------------------------------------


def test_the_job_stores_the_report_and_answers_with_no_body(
    job: TestClient, engine: Engine
) -> None:
    athlete = an_athlete(engine)
    the_week(engine, athlete)

    assert_no_body(call(job))

    (row,) = stored(engine)
    assert (row.week_start, row.made_at) == (MONDAY, NOW)


def test_a_second_job_call_stores_nothing(job: TestClient, engine: Engine, clock: Clock) -> None:
    the_week(engine, an_athlete(engine))
    call(job)
    clock.now = NOW + timedelta(hours=1)

    assert_no_body(call(job))
    assert len(stored(engine)) == 1


@pytest.mark.parametrize("case", ["no_athlete", "no_methodology", "not_generated"])
def test_with_nothing_to_write_the_job_answers_204_and_writes_nothing(
    job: TestClient, engine: Engine, case: str
) -> None:
    if case == "no_methodology":
        the_week(engine, an_athlete(engine, choose=False))
    elif case == "not_generated":
        an_athlete(engine)

    assert_no_body(call(job))
    assert stored(engine) == []


@pytest.mark.parametrize(
    "timezone",
    [
        # Sunday 17 January at 21:27: the week that holds today.
        "America/Sao_Paulo",
        # Monday 18 January at 09:27: the week before.
        "Asia/Tokyo",
    ],
)
def test_the_sunday_night_run_judges_the_same_week_on_either_side_of_midnight(
    job: TestClient, engine: Engine, clock: Clock, timezone: str
) -> None:
    the_week(engine, an_athlete(engine, timezone=timezone))
    # The schedule's first run: Monday 00:27 in UTC.
    clock.now = datetime(2027, 1, 18, 0, 27, tzinfo=UTC)

    assert_no_body(call(job))

    (row,) = stored(engine)
    assert row.week_start == MONDAY


def test_who_may_call_the_job(make_api: Callable[..., TestClient], engine: Engine) -> None:
    the_week(engine, an_athlete(engine))
    unset = make_api(logged_in=False, job_secret=None)
    assert unset.post(JOB, headers=WITH_THE_SECRET).status_code == 403
    job = make_api(logged_in=False)
    assert job.post(JOB).status_code == 401
    assert job.post(JOB, headers={"Authorization": "Bearer not-the-secret"}).status_code == 401
    # A session does not open a job.
    logged_in = make_api()
    assert logged_in.post(JOB).status_code == 401
    assert stored(engine) == []


def test_the_job_secret_opens_neither_route(job: TestClient, engine: Engine) -> None:
    the_week(engine, an_athlete(engine))

    assert job.get(REPORT, headers=WITH_THE_SECRET).status_code == 401
    assert job.post(RUN, headers=WITH_THE_SECRET).status_code == 401
    assert stored(engine) == []


def test_the_api_describes_the_job_with_three_answers_and_no_body(job: TestClient) -> None:
    described = job.get("/api/openapi.json").json()

    answers = described["paths"][JOB]["post"]["responses"]
    assert set(answers) == {"204", "401", "403"}
    assert all("content" not in answer for answer in answers.values())


# --- the routes --------------------------------------------------------------------------------


def test_the_routes_need_the_session(job: TestClient) -> None:
    assert job.get(REPORT).status_code == 401
    assert job.post(RUN).status_code == 401


def test_a_run_stores_the_report_and_answers_it(api: TestClient, engine: Engine) -> None:
    athlete = an_athlete(engine)
    intervals, easy = the_week(engine, athlete)

    response = api.post(RUN)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    answer = response.json()
    assert answer["stored"] is True
    report = answer["report"]
    (row,) = stored(engine)
    assert report["id"] == str(row.id)
    assert datetime.fromisoformat(report["made_at"]) == NOW
    assert (report["methodology_id"], report["methodology_hash"]) == (
        POLARIZED.methodology.id,
        POLARIZED.sha256,
    )
    assert (report["week_start"], report["week_end"], report["next_week"]) == (
        "2027-01-11",
        "2027-01-17",
        "2027-01-18",
    )
    assert report["load"] == {
        "target": 300.0,
        "done": 50.0,
        "ratio": 50.0 / 300.0,
        "verdict": "below",
        "unjudged": None,
    }
    first, second = report["sessions"]
    assert (first["id"], first["start"], first["kind"], first["template_id"], first["key"]) == (
        str(intervals),
        "07:00",
        "done_as_planned",
        SHORT,
        True,
    )
    assert first["done"]["adjacent"] is False
    assert (second["id"], second["kind"], second["done"]) == (str(easy), "missed", None)
    assert report["unplanned"] == []
    basis, short = report["changes"]
    assert (basis["part"], basis["rule"], basis["sentence"]) == (
        "basis",
        "builds_on_done",
        BASIS_SENTENCES["builds_on_done"],
    )
    assert (short["part"], short["rule"], short["sentence"], short["template_id"]) == (
        "template",
        "holds",
        LEVEL_SENTENCES["holds"],
        SHORT,
    )
    assert report["what_counts"] == COUNTS_SENTENCE
    assert report["levels"] == {SHORT: 1}
    assert "readiness" not in report


def test_a_second_run_finds_the_same_report(api: TestClient, engine: Engine, clock: Clock) -> None:
    the_week(engine, an_athlete(engine))
    first = api.post(RUN).json()
    clock.now = NOW + timedelta(minutes=5)

    second = api.post(RUN).json()

    assert second["stored"] is False
    assert second["report"] == first["report"]
    assert len(stored(engine)) == 1


def test_the_route_answers_as_the_job_stored(
    api: TestClient, job: TestClient, engine: Engine
) -> None:
    the_week(engine, an_athlete(engine))
    call(job)

    answer = api.post(RUN).json()

    assert answer["stored"] is False
    assert api.get(REPORT).json() == answer["report"]


@pytest.mark.parametrize(
    ("case", "sentence"),
    [
        ("no_athlete", NO_ATHLETE),
        ("no_methodology", NO_METHODOLOGY),
        ("not_generated", NOT_GENERATED),
    ],
)
def test_a_run_with_nothing_to_write_is_refused_with_its_sentence(
    api: TestClient, engine: Engine, case: str, sentence: str
) -> None:
    if case == "no_methodology":
        the_week(engine, an_athlete(engine, choose=False))
    elif case == "not_generated":
        an_athlete(engine)

    refused(api.post(RUN), 409, sentence)
    assert stored(engine) == []


def test_the_report_of_the_latest_week_and_of_a_week_named(
    api: TestClient, engine: Engine, clock: Clock
) -> None:
    athlete = an_athlete(engine)
    the_week(engine, athlete)
    first = api.post(RUN).json()["report"]
    # A week later the week of 18 January is generated and judged too.
    a_week(engine, athlete, MONDAY + timedelta(days=7), (fill(MONDAY + timedelta(days=12)), "x"))
    clock.now = NOW + timedelta(days=7)
    later = api.post(RUN).json()["report"]
    assert later["week_start"] == "2027-01-18"

    assert api.get(REPORT).json() == later
    assert api.get(REPORT, params={"week": "2027-01-11"}).json() == first
    assert api.get(REPORT, params={"week": "2027-01-18"}).json() == later


def test_the_newest_report_of_a_week_answers(api: TestClient, engine: Engine, clock: Clock) -> None:
    athlete = an_athlete(engine)
    the_week(engine, athlete)
    api.post(RUN)
    # A ride on Wednesday synced late.
    ridden(engine, athlete, MONDAY + timedelta(days=2), at=18)
    clock.now = NOW + timedelta(hours=1)
    newer = api.post(RUN).json()
    assert newer["stored"] is True

    answer: dict[str, Any] = api.get(REPORT, params={"week": "2027-01-11"}).json()
    assert answer == newer["report"]
    assert len(answer["unplanned"]) == 1


def test_a_report_stored_before_what_counts_answers_none(api: TestClient, engine: Engine) -> None:
    the_week(engine, an_athlete(engine))
    api.post(RUN)
    with Session(engine) as session, session.begin():
        row = session.scalars(select(AdaptationReport)).one()
        row.content = {key: one for key, one in row.content.items() if key != "what_counts"}

    answer = api.get(REPORT)

    assert answer.status_code == 200
    assert answer.json()["what_counts"] is None


def test_no_report_is_a_404_with_its_sentence(api: TestClient, engine: Engine) -> None:
    refused(api.get(REPORT), 404, NO_REPORT)
    the_week(engine, an_athlete(engine))
    refused(api.get(REPORT), 404, NO_REPORT)
    api.post(RUN)
    refused(api.get(REPORT, params={"week": "2027-01-04"}), 404, NO_REPORT)


@pytest.mark.parametrize("week", ["2027-01-12", "2027-01-17"])
def test_a_week_named_by_another_day_than_its_monday_is_a_422(api: TestClient, week: str) -> None:
    refused(api.get(REPORT, params={"week": week}), 422, NOT_A_MONDAY)


def test_a_week_that_is_not_a_day_is_the_frameworks_422(api: TestClient) -> None:
    assert api.get(REPORT, params={"week": "next"}).status_code == 422


# --- every change of a report names its rule (stage 4, "Done when") ---------------------------

# Each part of a report's changes, with the fixed sentence of each of its rules.
SENTENCES_OF_PART: dict[str, Any] = {
    "basis": BASIS_SENTENCES,
    "template": LEVEL_SENTENCES,
    "proposal": PROPOSAL_SENTENCES,
    "run_proposal": {"pace_proposal_stands": PACE_PROPOSAL_SENTENCE},
    "swim_proposal": {"css_proposal_stands": CSS_PROPOSAL_SENTENCE},
}
SWIM = "swim_short_intervals"


def a_key_swim_at_its_top_level(engine: Engine, beside: uuid.UUID) -> None:
    """A key swim of the short swim intervals at their last level (the fourth) on Wednesday
    13 January, in the week generated beside `beside`, made from its row; no swim was done."""
    with Session(engine) as session, session.begin():
        row = session.get_one(PlannedSession, beside)
        columns = {
            one.key: getattr(row, one.key)
            for one in inspect(PlannedSession).column_attrs
            if one.key not in ("id", "created_at")
        }
        session.add(
            PlannedSession(
                **columns
                | {
                    "local_date": date(2027, 1, 13),
                    "sport": "swim",
                    "environment": "pool",
                    "template_id": SWIM,
                    "level": 3,
                    "title": "A made-up key swim",
                }
            )
        )


def test_the_job_stores_a_report_whose_every_change_names_its_rule_and_its_sentence(
    job: TestClient, engine: Engine
) -> None:
    """The made-up weeks of `tests.adaptation.test_weekly_reads.three_weeks`, with a key swim
    at its top level beside them: the week judged done above its target holds the raise
    (basis), the short intervals advance, the long ones hold and the swim stays at its top
    (template), and an FTP proposal stands (proposal), and a threshold pace proposal
    (run_proposal) and a CSS proposal (swim_proposal) stand against those in force (step A6
    of stage 5): every part, and every rule of a template, a report can hold."""
    athlete = an_athlete(engine)
    sessions = three_weeks(engine, athlete)
    a_key_swim_at_its_top_level(engine, sessions[SHORT][2])
    the_run_and_the_swim_propose(engine, athlete)

    assert_no_body(call(job))

    (row,) = stored(engine)
    changes = row.content["changes"]
    for change in changes:
        assert change["sentence"] == SENTENCES_OF_PART[change["part"]][change["rule"]]
    found = [(one["part"], one["rule"], one.get("template_id")) for one in changes]
    assert ("basis", "raise_held", None) in found
    assert {(rule, template) for part, rule, template in found if part == "template"} == {
        ("advances", SHORT),
        ("holds", "bike_long_intervals"),
        ("at_top", SWIM),
    }
    assert found[-3:] == [
        ("proposal", "proposal_stands", None),
        ("run_proposal", "pace_proposal_stands", None),
        ("swim_proposal", "css_proposal_stands", None),
    ]
    assert {part for part, _, _ in found} == set(SENTENCES_OF_PART)


def the_run_and_the_swim_propose(engine: Engine, athlete: Athlete) -> None:
    """A run and a swim on Sunday 20 December 2026, before the weeks judged, of 250 s per km
    and 94.5 s per 100 m, against 256 and 97 in force: both proposals stand."""
    in_force(engine, athlete, "run", "threshold_pace", 256)
    in_force(engine, athlete, "swim", "css", 97.0)
    a_run(engine, athlete, date(2026, 12, 20))
    a_swim(engine, athlete, date(2026, 12, 20))


def test_the_run_and_swim_proposals_are_served_after_the_bikes(
    api: TestClient, engine: Engine
) -> None:
    athlete = an_athlete(engine)
    the_week(engine, athlete)
    the_run_and_the_swim_propose(engine, athlete)

    report = api.post(RUN).json()["report"]

    assert report["changes"][-2:] == [
        {
            "part": "run_proposal",
            "rule": "pace_proposal_stands",
            "sentence": PACE_PROPOSAL_SENTENCE,
            "value": 250,
            "in_force": 256,
        },
        {
            "part": "swim_proposal",
            "rule": "css_proposal_stands",
            "sentence": CSS_PROPOSAL_SENTENCE,
            "value": 94.5,
            "in_force": 97.0,
        },
    ]
    assert api.get(REPORT).json() == report
