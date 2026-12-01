"""The athlete's thresholds (spec 3.1, 4.4 and 16). Every value here is made up."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.db.models import Athlete, Threshold
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals

pytestmark = pytest.mark.db

THRESHOLDS = "/api/v1/athlete/thresholds"
AT_INTERVALS = "/api/v1/athlete/thresholds/intervals"

# Noon on 1 December where the athlete lives (America/Sao_Paulo, three hours behind UTC).
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = "2026-12-01"

NOTHING_HOLDS = [
    {"sport": "bike", "kind": "ftp", "lowest": 50, "highest": 600, "in_force": None, "earlier": []},
    {
        "sport": "bike",
        "kind": "lthr",
        "lowest": 80,
        "highest": 220,
        "in_force": None,
        "earlier": [],
    },
    {
        "sport": "bike",
        "kind": "max_hr",
        "lowest": 100,
        "highest": 240,
        "in_force": None,
        "earlier": [],
    },
]


class Clock:
    """The time the application reads. A test moves it forward."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def anonymous(migrated_database: str, server: FakeIntervals, clock: Clock) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in, and a stand-in Intervals.icu."""
    app = create_app(make_settings(database_url=migrated_database, intervals_api_key=API_KEY))
    app.state.clock = clock
    app.state.intervals_client_factory = lambda: IntervalsClient(
        API_KEY, transport=httpx2.MockTransport(server.handle), sleep=server.sleep
    )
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


def confirm(api: TestClient, **said: Any) -> dict[str, Any]:
    """Confirm one value, and answer with the thresholds as they are afterwards."""
    said.setdefault("sport", "bike")
    said.setdefault("kind", "ftp")
    said.setdefault("source", "manual")
    response = api.post(THRESHOLDS, json=said)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def refusal(api: TestClient, **said: Any) -> tuple[int, Any]:
    said.setdefault("sport", "bike")
    said.setdefault("kind", "ftp")
    said.setdefault("source", "manual")
    response = api.post(THRESHOLDS, json=said)
    return response.status_code, response.json()["detail"]


def of(thresholds: dict[str, Any], kind: str) -> dict[str, Any]:
    found: dict[str, Any] = next(one for one in thresholds["thresholds"] if one["kind"] == kind)
    return found


def rows(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalars(select(func.count()).select_from(Threshold)).one()


# --- reading ----------------------------------------------------------------------------------


def test_the_thresholds_need_a_login(anonymous: TestClient, server: FakeIntervals) -> None:
    assert anonymous.get(THRESHOLDS).status_code == 401
    assert anonymous.post(THRESHOLDS, json={}).status_code == 401
    assert anonymous.get(AT_INTERVALS).status_code == 401
    assert server.requests == []


def test_before_the_first_sync_there_is_no_athlete_to_hold_a_threshold(api: TestClient) -> None:
    response = api.get(THRESHOLDS)

    assert response.status_code == 200
    assert response.json() == {"today": None, "thresholds": NOTHING_HOLDS}


def test_with_nothing_confirmed_the_bikes_thresholds_are_listed_with_what_each_can_be(
    api: TestClient, athlete: Athlete
) -> None:
    response = api.get(THRESHOLDS)

    assert response.status_code == 200
    assert response.json() == {"today": TODAY, "thresholds": NOTHING_HOLDS}


def test_today_is_today_where_the_athlete_lives(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    # Half past one at night in UTC is still the evening before in Sao Paulo.
    clock.now = datetime(2026, 12, 2, 1, 30, tzinfo=UTC)

    assert api.get(THRESHOLDS).json()["today"] == "2026-12-01"


# --- confirming -------------------------------------------------------------------------------


def test_a_confirmed_value_holds_from_today_and_says_where_it_came_from(
    api: TestClient, athlete: Athlete
) -> None:
    after = confirm(api, value=250, source="imported")

    assert after["today"] == TODAY
    assert of(after, "ftp") == {
        "sport": "bike",
        "kind": "ftp",
        "lowest": 50,
        "highest": 600,
        "in_force": {
            "value": 250.0,
            "valid_from": TODAY,
            "source": "imported",
            "confirmed_at": "2026-12-01T15:00:00Z",
        },
        "earlier": [],
    }
    assert of(after, "lthr")["in_force"] is None
    # And it is what the next read says too.
    assert api.get(THRESHOLDS).json() == after


def test_a_value_can_hold_from_an_earlier_day(api: TestClient, athlete: Athlete) -> None:
    after = confirm(api, value=250, valid_from="2026-11-10")

    assert of(after, "ftp")["in_force"]["valid_from"] == "2026-11-10"


def test_today_for_a_confirmation_is_today_where_the_athlete_lives(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    clock.now = datetime(2026, 12, 2, 1, 30, tzinfo=UTC)

    after = confirm(api, value=250)

    assert of(after, "ftp")["in_force"]["valid_from"] == "2026-12-01"
    # The day after is still to come there, though it has begun in UTC.
    assert refusal(api, value=255, valid_from="2026-12-02") == (
        422,
        "A threshold cannot hold from a day that is still to come",
    )


def test_what_held_before_is_listed_newest_first(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    confirm(api, value=240, valid_from="2026-09-01")
    clock.now += timedelta(minutes=1)
    confirm(api, value=250, valid_from="2026-11-10", source="imported")
    clock.now += timedelta(minutes=1)
    after = confirm(api, value=255)

    ftp = of(after, "ftp")
    assert (ftp["in_force"]["value"], ftp["in_force"]["valid_from"]) == (255.0, TODAY)
    assert [(one["value"], one["valid_from"], one["source"]) for one in ftp["earlier"]] == [
        (250.0, "2026-11-10", "imported"),
        (240.0, "2026-09-01", "manual"),
    ]


def test_a_correction_for_the_same_day_takes_the_place_of_what_it_corrects(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    confirm(api, value=250)
    clock.now += timedelta(minutes=1)
    after = confirm(api, value=255)

    ftp = of(after, "ftp")
    assert ftp["in_force"]["value"] == 255.0
    assert ftp["earlier"] == []
    # Nothing was edited: both confirmations are on record.
    assert rows(engine) == 2


def test_a_correction_in_the_same_moment_still_holds(api: TestClient, athlete: Athlete) -> None:
    # The clock of the test stands still: the two differ only in their order.
    confirm(api, value=250)
    after = confirm(api, value=255)

    assert of(after, "ftp")["in_force"]["value"] == 255.0


def test_the_same_confirmation_twice_leaves_things_as_they_are(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    first = confirm(api, value=250, valid_from="2026-11-10")
    clock.now += timedelta(minutes=1)
    second = confirm(api, value=250, valid_from="2026-11-10")

    assert second == first
    assert rows(engine) == 1


def test_a_value_that_already_holds_on_its_day_is_not_added_again(
    api: TestClient, engine: Engine, athlete: Athlete, clock: Clock
) -> None:
    first = confirm(api, value=250, valid_from="2026-11-10")
    clock.now += timedelta(minutes=1)
    # The same value from a later day, and from another source, changes no day.
    second = confirm(api, value=250, source="imported")

    assert second == first
    assert rows(engine) == 1


def test_each_kind_is_confirmed_on_its_own(api: TestClient, athlete: Athlete) -> None:
    confirm(api, kind="ftp", value=250)
    confirm(api, kind="max_hr", value=188)
    after = confirm(api, kind="lthr", value=165)

    assert [(one["kind"], one["in_force"]["value"]) for one in after["thresholds"]] == [
        ("ftp", 250.0),
        ("lthr", 165.0),
        ("max_hr", 188.0),
    ]


# --- refusing ---------------------------------------------------------------------------------


def test_before_the_first_sync_nothing_can_be_confirmed(api: TestClient, engine: Engine) -> None:
    assert refusal(api, value=250) == (
        409,
        "There is no athlete yet. Sync with Intervals.icu first",
    )
    assert rows(engine) == 0


@pytest.mark.parametrize(
    ("said", "sentence"),
    [
        ({"value": 25}, "An FTP is between 50 and 600 watts"),
        ({"value": 2500}, "An FTP is between 50 and 600 watts"),
        ({"value": 250.5}, "An FTP is a whole number of watts"),
        ({"kind": "lthr", "value": 16}, "An LTHR is between 80 and 220 beats per minute"),
        (
            {"kind": "max_hr", "value": 1880},
            "A maximum heart rate is between 100 and 240 beats per minute",
        ),
        (
            {"value": 250, "valid_from": "2026-12-02"},
            "A threshold cannot hold from a day that is still to come",
        ),
    ],
)
def test_a_value_that_cannot_be_is_refused_in_a_sentence_and_nothing_is_written(
    api: TestClient, engine: Engine, athlete: Athlete, said: dict[str, Any], sentence: str
) -> None:
    assert refusal(api, **said) == (422, sentence)
    assert rows(engine) == 0


def test_the_two_heart_rates_are_held_against_each_other_as_they_hold_on_that_day(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    confirm(api, kind="max_hr", value=188, valid_from="2026-11-10")

    assert refusal(api, kind="lthr", value=190) == (
        422,
        "The LTHR has to be below the maximum heart rate that holds on that day",
    )
    # Before the maximum held there was nothing to hold it against.
    confirm(api, kind="lthr", value=190, valid_from="2026-11-01")
    assert rows(engine) == 2

    assert refusal(api, kind="max_hr", value=185) == (
        422,
        "The maximum heart rate has to be above the LTHR that holds on that day",
    )
    assert rows(engine) == 2


@pytest.mark.parametrize(
    "said",
    [
        {"value": 250, "sport": "run"},
        {"value": 250, "kind": "css"},
        # An estimate of ours is not something a caller can claim.
        {"value": 250, "source": "estimated"},
        {"value": "NaN"},
        {"value": None},
        {"value": 250, "valid_from": "next week"},
        {},
    ],
)
def test_what_is_not_a_confirmation_is_refused(
    api: TestClient, engine: Engine, athlete: Athlete, said: dict[str, Any]
) -> None:
    status, _ = refusal(api, **said)

    assert status == 422
    assert rows(engine) == 0


# --- what Intervals.icu holds -----------------------------------------------------------------


def test_what_intervals_icu_holds_for_the_bike_is_read_from_its_sport_settings(
    api: TestClient, server: FakeIntervals, engine: Engine, athlete: Athlete
) -> None:
    server.reply(payloads.SPORT_SETTINGS)

    response = api.get(AT_INTERVALS)

    assert response.status_code == 200
    assert response.json() == {
        "indoor_ftp": True,
        "thresholds": [
            {"sport": "bike", "kind": "ftp", "value": 245.0},
            {"sport": "bike", "kind": "lthr", "value": 165.0},
            {"sport": "bike", "kind": "max_hr", "value": 188.0},
        ],
    }
    assert [(request.method, request.url.path) for request in server.requests] == [
        ("GET", "/api/v1/athlete/0/sport-settings")
    ]
    # Looking is not confirming.
    assert rows(engine) == 0


def test_an_account_whose_settings_hold_no_bike_threshold_has_none_to_offer(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply([{"id": 12, "types": ["Run"], "lthr": 172, "max_hr": 192}])

    response = api.get(AT_INTERVALS)

    assert response.status_code == 200
    assert response.json() == {"indoor_ftp": False, "thresholds": []}


def test_without_an_api_key_there_is_nothing_to_look_up(
    migrated_database: str,
) -> None:
    with TestClient(create_app(make_settings(database_url=migrated_database))) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success

        response = client.get(AT_INTERVALS)

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Intervals.icu is not connected: INTERVALS_API_KEY is not set"
    }


def test_a_key_intervals_refuses_is_a_502(api: TestClient, server: FakeIntervals) -> None:
    server.reply(status=401, text="Unauthorized")

    response = api.get(AT_INTERVALS)

    assert response.status_code == 502
    assert response.json() == {"detail": "Intervals.icu did not accept the API key"}


def test_an_intervals_that_fails_is_a_502_that_repeats_nothing_it_said(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=500, text="FTP 251 W for Test Athlete")

    response = api.get(AT_INTERVALS)

    assert response.status_code == 502
    assert response.json() == {"detail": "Intervals.icu could not be reached"}


def test_the_intervals_rate_limit_is_a_503_that_says_when_to_come_back(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "370"})

    response = api.get(AT_INTERVALS)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "370"
    assert response.json() == {"detail": "Intervals.icu rate limit reached"}


def test_every_answer_about_thresholds_is_not_to_be_stored(
    api: TestClient, server: FakeIntervals, athlete: Athlete
) -> None:
    server.reply(payloads.SPORT_SETTINGS)

    for response in (
        api.get(THRESHOLDS),
        api.post(THRESHOLDS, json={"sport": "bike", "kind": "ftp", "value": 1, "source": "manual"}),
        api.get(AT_INTERVALS),
    ):
        assert response.headers["cache-control"] == "no-store"
