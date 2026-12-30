"""An uploaded recording beside Intervals.icu's copy of the same workout (spec 7.3).

Each test has the two reach the application in one order or the other, and reads what the
screens read. The run, its upload and every number are made up.
"""

import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.daily import rebuild_daily_load
from app.ingestion.dedup import mark_duplicates
from app.ingestion.fit import Recording
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.accounts import whose
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals
from tests.ingestion.fit_files import run
from tests.ingestion.test_recordings import store, the_one

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)
DAY = date(2026, 11, 19)

# 8100 m in 2700 s is 3 m/s. On a threshold of 5:00/km (3.333 m/s) its load is
# 0.75 h x (3 / 3.333)^2 x 100 = 60.75.
COPY = {**payloads.EASY_RUN, "threshold_pace": None, "pace_load": None}
COPYS_LOAD = 60.75
# The same run as its file has it, a second longer from end to end and 900 m further, so
# that the two cannot be taken for each other: 9000 m in 2700 s is on the threshold itself,
# 0.75 h x 1 x 100 = 75.
UPLOADS_LOAD = 75.0


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def api(migrated_database: str, server: FakeIntervals) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database, intervals_api_key=API_KEY))
    app.state.intervals_client_factory = lambda key: IntervalsClient(
        key.get_secret_value(),
        transport=httpx2.MockTransport(server.handle),
        sleep=server.sleep,
    )
    app.state.clock = lambda: NOW
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


def the_upload(**values: Any) -> Recording:
    # No speed among its channels, so its moving time is the watch's.
    return replace(
        the_one(run()),
        **{
            "start": datetime(2026, 11, 19, 9, 0, tzinfo=UTC),
            "local_date": DAY,
            "elapsed_seconds": payloads.EASY_RUN["elapsed_time"] + 1,
            "timer_seconds": 2700,
            "distance_m": 9000.0,
            "channels": {"time": [0.0, 1.0]},
            "laps": (),
            **values,
        },
    )


def import_history(
    api: TestClient, server: FakeIntervals, *activities: dict[str, Any], gone: int = 0
) -> None:
    """The history as Intervals.icu gives it, with no streams."""
    server.reply(payloads.ATHLETE)
    server.reply(list(activities))
    server.reply([])
    answer = api.post("/api/v1/sync/backfill", params={"confirm_deletions": gone})
    assert answer.status_code == 200, answer.text


def confirm_the_threshold(api: TestClient) -> None:
    """5:00/km from the first of the month. The route rebuilds the loads and the series."""
    pace = {
        "sport": "run",
        "kind": "threshold_pace",
        "pace": "5:00",
        "source": "manual",
        "valid_from": "2026-11-01",
    }
    assert api.post("/api/v1/athlete/thresholds", json=pace).is_success


def upload(engine: Engine, recording: Recording) -> uuid.UUID:
    """Store it and do what follows a store: the copies, the loads and the series."""
    athlete_id = whose(engine)
    assert athlete_id is not None
    stored, _ = store(engine, athlete_id, recording, now=NOW)
    with Session(engine) as session, session.begin():
        mark_duplicates(session, athlete_id)
    rebuild_activity_loads(engine, athlete_id)
    rebuild_daily_load(engine, athlete_id, now=NOW, wait=True)
    return stored


def the_calendar(api: TestClient) -> dict[str, Any]:
    answer = api.get("/api/v1/calendar", params={"from": "2026-11-16", "to": "2026-11-22"})
    assert answer.status_code == 200, answer.text
    body: dict[str, Any] = answer.json()
    return body


def cards(calendar: dict[str, Any]) -> list[dict[str, Any]]:
    return [one for week in calendar["weeks"] for day in week["days"] for one in day["activities"]]


def without_the_upload(calendar: dict[str, Any]) -> dict[str, Any]:
    """The Calendar with the uploads' cards left out, and with them the name of the group."""
    for week in calendar["weeks"]:
        for day in week["days"]:
            day["activities"] = [
                {**one, "duplicate_group": None}
                for one in day["activities"]
                if one["intervals_id"] is not None
            ]
    return calendar


def loads(api: TestClient) -> list[float | None]:
    return [one["load"] for one in cards(the_calendar(api)) if one["counts"]]


def test_the_upload_is_set_aside_beside_its_copy(
    api: TestClient, server: FakeIntervals, engine: Engine
) -> None:
    import_history(api, server, COPY)
    confirm_the_threshold(api)
    before = the_calendar(api)
    assert loads(api) == [pytest.approx(COPYS_LOAD)]

    stored = upload(engine, the_upload())

    after = the_calendar(api)
    assert [(one["intervals_id"], one["counts"]) for one in cards(after)] == [
        ("i100005", True),
        (None, False),
    ]
    # The day, the week's sums, its load and its fitness are what they were.
    assert without_the_upload(after) == before
    page = api.get(f"/api/v1/activities/{stored}").json()
    assert (page["origin"], page["intervals_id"], page["counts"]) == ("file", None, False)
    (copy,) = page["copies"]
    theirs = api.get(f"/api/v1/activities/{copy['id']}").json()
    assert (theirs["origin"], theirs["intervals_id"], theirs["counts"]) == (
        "intervals",
        "i100005",
        True,
    )


def test_the_upload_steps_aside_for_a_copy_that_comes_later(
    api: TestClient, server: FakeIntervals, engine: Engine
) -> None:
    import_history(api, server)
    confirm_the_threshold(api)
    upload(engine, the_upload())
    assert loads(api) == [pytest.approx(UPLOADS_LOAD)]

    import_history(api, server, COPY)

    assert loads(api) == [pytest.approx(COPYS_LOAD)]
    (week,) = the_calendar(api)["weeks"]
    assert week["summary"]["load"] == pytest.approx(COPYS_LOAD)


def test_the_upload_counts_when_the_copy_is_gone(
    api: TestClient, server: FakeIntervals, engine: Engine
) -> None:
    import_history(api, server, COPY)
    confirm_the_threshold(api)
    upload(engine, the_upload())

    import_history(api, server, gone=1)

    assert [(one["intervals_id"], one["counts"]) for one in cards(the_calendar(api))] == [
        (None, True)
    ]
    assert loads(api) == [pytest.approx(UPLOADS_LOAD)]


def test_the_athletes_choice_still_wins(
    api: TestClient, server: FakeIntervals, engine: Engine
) -> None:
    import_history(api, server, COPY)
    confirm_the_threshold(api)
    stored = upload(engine, the_upload())

    said = api.post(f"/api/v1/activities/{stored}/dedup", json={"choice": "counts"})

    assert (said.status_code, said.json()["counts"]) == (200, True)
    assert loads(api) == [pytest.approx(UPLOADS_LOAD)]


def test_an_upload_with_a_heart_rate_beats_a_copy_without(
    api: TestClient, server: FakeIntervals, engine: Engine
) -> None:
    import_history(api, server, {**COPY, "average_heartrate": None})
    confirm_the_threshold(api)

    upload(engine, the_upload())

    assert loads(api) == [pytest.approx(UPLOADS_LOAD)]
