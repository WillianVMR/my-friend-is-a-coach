"""The name a session is published under: its title, in the language stored for the account
(step 13 of the languages).

The rows and the stand-in for Intervals.icu are those of Publish's own tests, and nothing
here reaches the real one. Everything is made up. Today is Wednesday 13 January 2027: a
publish sends the rides of the 14th, the 19th, the 21st and the 26th as events 5001 to
5004, and the mixed ride of the 15th cannot be sent. Two of the rides are named after
templates, which the catalogs know; one is the coach's and one has a name of no template.
"""

import uuid
from collections.abc import Callable
from datetime import date, time
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import PlannedSession as PlannedSessionRow
from app.ingestion.intervals import IntervalsClient
from tests.accounts import TwoAccounts
from tests.api import test_publish as publishing
from tests.api.made_up_plans import edited, store_plan
from tests.api.plan_side import at, ok
from tests.api.test_jobs import JOB_SECRET, WITH_THE_SECRET
from tests.api.test_publish import (
    CHECK_READ,
    MADE_AT,
    NOW,
    RUN,
    STATUS,
    THIS_MONDAY,
    Weeks,
    counts,
    easy,
    reads_since,
)
from tests.api.test_publish_outside import CHECK, EVENT_A, EVENT_B, JOB, answer
from tests.api.test_publish_race_legs import add_event, every_threshold
from tests.api.two_keys import CREDENTIALS_KEY, type_a_key
from tests.ingestion.fake import API_KEY
from tests.ingestion.fake_calendar import FakeCalendar

pytestmark = pytest.mark.db

# The fixtures of Publish's own tests. Pytest finds a fixture by its name in this module.
calendar = publishing.calendar
clock = publishing.clock
connections = publishing.connections
make_api = publishing.make_api
athlete_id = publishing.athlete_id
weeks = publishing.weeks

LANGUAGE = "/api/v1/language"

SHORT = {"en": "Short intervals", "pt": "Intervalos curtos", "es": "Intervalos cortos"}
OUTDOORS = {
    "en": "Endurance ride outdoors",
    "pt": "Pedal de endurance ao ar livre",
    "es": "Resistencia en bici al aire libre",
}
COACHS = "Made-up steady ride"
OTHER = "Made-up ride of the 26th"

# A header in another language than the account's, or none.
HEADERS: list[dict[str, str]] = [{}, {"Accept-Language": "pt"}, {"Accept-Language": "es"}]
any_header = pytest.mark.parametrize("header", HEADERS, ids=["none", "pt", "es"])

started_by = pytest.mark.parametrize("start", ["the button", "the job"])


@pytest.fixture
def api(make_api: Callable[..., TestClient]) -> TestClient:
    """The application with writes on and a job secret set, the owner logged in."""
    return make_api(job_secret=JOB_SECRET)


@pytest.fixture
def named(engine: Engine, weeks: Weeks) -> Weeks:
    edited(engine, weeks.a, title=SHORT["en"])
    edited(engine, weeks.b, title=OUTDOORS["en"])
    edited(
        engine,
        weeks.c,
        title=COACHS,
        origin="coach",
        template_id=None,
        level=None,
        purpose="A made-up purpose: steady aerobic time.",
    )
    return weeks


def choose(api: TestClient, language: str) -> None:
    ok(api.put(LANGUAGE, json={"language": language}))


def publish(api: TestClient, start: str, header: dict[str, str]) -> None:
    if start == "the button":
        ok(api.post(RUN, headers=header))
    else:
        assert api.post(JOB, headers={**WITH_THE_SECRET, **header}).status_code == 204


def names(calendar: FakeCalendar) -> list[str]:
    return [event["name"] for event in calendar.events]


def names_in(language: str) -> list[str]:
    return [SHORT[language], OUTDOORS[language], COACHS, OTHER]


def to_do(api: TestClient, header: dict[str, str] | None = None) -> tuple[int, int, bool]:
    status = ok(api.get(STATUS, headers=header or {}))
    return status["to_update"], status["unchanged"], status["pending"]


# --- the language ---------------------------------------------------------------------------------


@started_by
@any_header
@pytest.mark.parametrize("language", ["en", "pt", "es"])
def test_a_session_is_sent_under_its_title_in_the_accounts_language(
    api: TestClient,
    calendar: FakeCalendar,
    named: Weeks,
    language: str,
    header: dict[str, str],
    start: str,
) -> None:
    """Whatever the request asks for. A title with no words, the coach's among them, is sent
    as written."""
    choose(api, language)

    publish(api, start, header)

    assert names(calendar) == names_in(language)
    # The status, in any language, finds nothing changed; the check looks at all four.
    for asked in HEADERS:
        assert to_do(api, asked) == (0, 4, False)
        assert ok(api.post(CHECK, headers=asked)) == {
            "looked": True,
            "sessions": 4,
            "edited_outside": 0,
            "warning": 0,
        }


@started_by
@any_header
def test_an_account_that_stores_no_language_sends_english(
    api: TestClient, calendar: FakeCalendar, named: Weeks, header: dict[str, str], start: str
) -> None:
    publish(api, start, header)

    assert names(calendar) == names_in("en")
    assert to_do(api, header) == (0, 4, False)


@started_by
def test_the_check_after_a_publish_looks_at_a_session_sent_in_another_language(
    api: TestClient, calendar: FakeCalendar, named: Weeks, start: str
) -> None:
    choose(api, "pt")
    publish(api, start, {})
    calendar.edit_as_the_athlete(EVENT_A, description="- 50m 56-75%")

    # Nothing to send, then the check.
    publish(api, start, {})

    # The text alone differs, not the name; the title shown is the stored English, worded in
    # the language the request asks for and not in the account's.
    assert len(calendar.writes) == 1
    for header, title in ((None, SHORT["en"]), ("pt", SHORT["pt"]), ("es", SHORT["es"])):
        status = ok(api.get(STATUS, headers={"Accept-Language": header} if header else {}))
        assert [(one["id"], one["title"], one["fields"]) for one in status["outside"]] == [
            (str(named.a), title, ["text"])
        ]


def test_the_job_names_each_accounts_sessions_in_its_own_language(
    make_two: Callable[..., TwoAccounts], calendar: FakeCalendar
) -> None:
    two = make_two(
        intervals_api_key=API_KEY,
        credentials_key=CREDENTIALS_KEY,
        allow_intervals_writes=True,
        job_secret=JOB_SECRET,
    )

    def factory(key: SecretStr) -> IntervalsClient:
        return IntervalsClient(
            key.get_secret_value(),
            transport=httpx2.MockTransport(calendar.handle),
            sleep=calendar.sleep,
            allow_writes=True,
        )

    two.app.state.intervals_client_factory = factory
    at(two, NOW)
    type_a_key(two, API_KEY)
    ids = {}
    for athlete, client, language in (
        (two.owner_id, two.owner, "es"),
        (two.second_id, two.second, "pt"),
    ):
        choose(client, language)
        (ids[language],) = store_plan(
            two.engine,
            athlete,
            THIS_MONDAY,
            [easy(date(2027, 1, 14), time(18, 0), 45, SHORT["en"])],
            made_at=MADE_AT,
        )

    assert two.owner.post(JOB, headers=WITH_THE_SECRET).status_code == 204

    assert {event["external_id"]: event["name"] for event in calendar.events} == {
        str(ids[language]): SHORT[language] for language in ("es", "pt")
    }
    assert to_do(two.owner) == to_do(two.second) == (0, 1, False)


# --- a language changed ---------------------------------------------------------------------------


@started_by
def test_a_language_saved_after_a_publish_sends_the_sessions_it_renames_again(
    api: TestClient, engine: Engine, calendar: FakeCalendar, named: Weeks, start: str
) -> None:
    ok(api.post(RUN))
    before = calendar.events

    choose(api, "pt")

    # The two whose title has words; saving alone sent nothing.
    assert to_do(api) == (2, 2, True)
    assert len(calendar.writes) == 1

    publish(api, start, {})

    # One upsert of those two, each the event it was, with another name and nothing else.
    (_, update) = calendar.writes
    assert [one["external_id"] for one in sent_in(update)] == [str(named.a), str(named.b)]
    changed = ("name", "updated")
    assert [without(one, *changed) for one in calendar.events] == [
        without(one, *changed) for one in before
    ]
    assert names(calendar) == names_in("pt")
    assert to_do(api) == (0, 4, False)
    # What is stored of the session is English still.
    with Session(engine) as session:
        assert session.get_one(PlannedSessionRow, named.a).title == SHORT["en"]


def sent_in(request: httpx2.Request) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = httpx2.Response(200, content=request.content).json()
    return events


def without(event: dict[str, Any], *names: str) -> dict[str, Any]:
    return {name: value for name, value in event.items() if name not in names}


def test_a_language_changed_and_changed_back_before_a_publish_sends_nothing(
    api: TestClient, calendar: FakeCalendar, named: Weeks
) -> None:
    choose(api, "pt")
    ok(api.post(RUN))
    requests = len(calendar.requests)

    choose(api, "es")
    assert to_do(api) == (2, 2, True)
    choose(api, "pt")

    assert to_do(api) == (0, 4, False)
    assert ok(api.post(RUN)) == counts(unchanged=4, cannot=1, looked=True)
    assert reads_since(calendar, requests) == [CHECK_READ]


def test_an_acknowledged_edit_is_sent_over_once_the_language_changes_the_name(
    api: TestClient, calendar: FakeCalendar, named: Weeks
) -> None:
    """An acknowledgement keeps the athlete's event only while nothing of ours changes."""
    ok(api.post(RUN))
    for event_id in (EVENT_A, EVENT_B):
        calendar.edit_as_the_athlete(event_id, description="- 50m 56-75%")
    ok(api.post(CHECK))
    for one in (named.a, named.b):
        assert answer(api, one, "acknowledged").status_code == 200
    edited_there = calendar.events
    ok(api.post(RUN))
    assert calendar.events == edited_there

    choose(api, "pt")
    assert ok(api.post(RUN)) == counts(updated=2, unchanged=2, cannot=1, looked=True)

    assert names(calendar) == names_in("pt")
    assert [event["description"] for event in calendar.events[:2]] == [
        "- 45m 56-75%",
        "- 30m 56-75%",
    ]
    assert ok(api.get(STATUS))["outside"] == []


# --- what keeps its name --------------------------------------------------------------------------


def test_a_race_legs_name_stays_as_it_is(
    api: TestClient, engine: Engine, calendar: FakeCalendar, athlete_id: uuid.UUID
) -> None:
    every_threshold(engine, athlete_id)
    add_event(
        engine,
        athlete_id,
        name="Made-up Riverside 10K",
        day=date(2027, 1, 17),
        discipline="running",
        priority="C",
    )
    choose(api, "pt")

    ok(api.post(RUN))

    assert names(calendar) == ["Made-up Riverside 10K · Run"]
    (leg,) = ok(api.get(STATUS, headers={"Accept-Language": "pt"}))["race_legs"]
    assert (leg["name"], leg["action"]) == ("Made-up Riverside 10K · Run", "unchanged")
