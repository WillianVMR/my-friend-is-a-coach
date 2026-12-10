"""The routes say double threshold days (spec 4.1, 4.2, 9.5, 16; double-threshold days,
stage 3, piece 5).

A session that is one of a double day's two says its place (`double`), worked out when
read by the planner's own rule over the sessions of its day that stand, and only when
the plan's file is installed as it was. A generated week says the double days it was
wished and does not hold (`doubles_left_out`), and a methodology its block.

On the made-up cyclist of `tests.planner.test_store_doubles`, on the test database:
an FTP of 250 W and an LTHR of 160 bpm, a second window on Tuesday and Thursday, the
shipped Norwegian file with its block (2 a week, 6 hours apart), Generate on Wednesday
13 January 2027 making the build week of Monday the 18th. With Tuesday and Thursday
wished, that week holds a double day on each (piece 4b's test). Every row is made up.
"""

from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.plan import made_week, planned_week
from app.api.planned import SessionDouble
from app.db.models import Athlete, Plan
from app.editing.commands import SkipSession
from app.main import create_app
from app.methodology.loader import Installed
from app.planner import doubles
from app.planner.plan import MadePlan
from app.planner.store import draft_week, generated_week
from tests.api.test_made_week import shared
from tests.conftest import TEST_PASSWORD, make_settings
from tests.planner.test_store import NOW, generated
from tests.planner.test_store_doubles import (
    LAID,
    THURSDAY,
    TUESDAY,
    WITH_THE_BLOCK,
    WITHOUT_THE_BLOCK,
    a_cyclist,
    changed,
    rows_of,
)
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

WEEKS = "/api/v1/plan/weeks"
CALENDAR = "/api/v1/calendar"
PREVIEW = "/api/v1/commands/preview"
CHANGES = "/api/v1/changes"
THE_WEEK = {"from": "2027-01-18", "to": "2027-01-24"}
MONDAY = "2027-01-18"

FIRST = {"session": 1, "sessions": 2}
SECOND = {"session": 2, "sessions": 2}


class Clock:
    def __call__(self) -> Any:
        return NOW


def an_api(migrated_database: str, installed: Installed) -> TestClient:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = Clock()
    app.state.methodologies = installed
    return TestClient(app)


@pytest.fixture
def api(migrated_database: str) -> Iterator[TestClient]:
    with an_api(migrated_database, WITH_THE_BLOCK) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


def the_week(api: TestClient) -> dict[str, Any]:
    (week,) = api.get(WEEKS, params=THE_WEEK).json()["weeks"]
    return cast(dict[str, Any], week)


def doubles_by_day(sessions: list[dict[str, Any]]) -> dict[str, list[Any]]:
    """Each day's sessions' `double`, in the order answered (day, then start)."""
    found: dict[str, list[Any]] = {}
    for one in sessions:
        found.setdefault(one["day"], []).append(one["double"])
    return found


def keys_of(sessions: list[dict[str, Any]], day: date) -> list[dict[str, Any]]:
    return [one for one in sessions if one["day"] == day.isoformat() and one["key"]]


# --- a session's place in a double day ---------------------------------------------------------


def test_the_two_threshold_sessions_of_a_double_day_say_their_places(
    api: TestClient, engine: Engine
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    week = the_week(api)

    sessions = week["sessions"]
    # Tuesday and Thursday each hold two key sessions, the earlier first.
    for day in (TUESDAY, THURSDAY):
        assert [one["double"] for one in keys_of(sessions, day)] == [FIRST, SECOND]
    # Every other session is in no double day.
    others = [
        one
        for one in sessions
        if not (one["key"] and one["day"] in {TUESDAY.isoformat(), THURSDAY.isoformat()})
    ]
    assert others
    assert all(one["double"] is None for one in others)
    # Both wished days are held: none is left out.
    assert week["doubles_left_out"] == []


def test_the_calendar_and_a_sessions_page_say_the_same_places(
    api: TestClient, engine: Engine
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    listed = doubles_by_day(the_week(api)["sessions"])

    (calendar_week,) = api.get(CALENDAR, params=THE_WEEK).json()["weeks"]
    on_the_calendar = doubles_by_day(
        [one for day in calendar_week["days"] for one in day["planned"]]
    )

    assert on_the_calendar == listed
    for one in keys_of(the_week(api)["sessions"], TUESDAY):
        page = api.get(f"/api/v1/plan/sessions/{one['id']}").json()
        assert page["double"] == one["double"]


def test_a_sessions_page_of_no_double_day_says_none(api: TestClient, engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    sessions = the_week(api)["sessions"]
    easy = next(one for one in sessions if not one["key"])

    assert api.get(f"/api/v1/plan/sessions/{easy['id']}").json()["double"] is None


@pytest.mark.parametrize(
    "installed",
    [
        pytest.param(
            Installed([replace(LAID, sha256="0" * 64)]), id="the file installed with another hash"
        ),
        pytest.param(Installed([]), id="the file no longer installed"),
    ],
)
def test_a_file_not_installed_as_it_was_says_no_double_day(
    migrated_database: str, engine: Engine, installed: Installed
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "wed"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    with an_api(migrated_database, installed) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        week = the_week(client)
        (calendar_week,) = client.get(CALENDAR, params=THE_WEEK).json()["weeks"]
        tuesday = keys_of(week["sessions"], TUESDAY)
        page = client.get(f"/api/v1/plan/sessions/{tuesday[0]['id']}").json()

    assert all(one["double"] is None for one in week["sessions"])
    assert all(one["double"] is None for day in calendar_week["days"] for one in day["planned"])
    assert page["double"] is None
    # What a double day is depends on the file: nothing is said left out either.
    assert week["doubles_left_out"] == []


def test_a_day_with_a_skipped_session_is_no_double_day(api: TestClient, engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    plan_id = generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    morning = min(
        (row for row in rows_of(engine, plan_id) if row.local_date == TUESDAY and row.is_key),
        key=lambda row: row.start_time,
    )

    changed(engine, athlete_id, [SkipSession(morning.id)])

    week = the_week(api)
    tuesday = keys_of(week["sessions"], TUESDAY)
    # The skipped one is listed, marked, and in no double day; the other stands alone.
    assert [(one["skipped"], one["double"]) for one in tuesday] == [(True, None), (False, None)]
    page = api.get(f"/api/v1/plan/sessions/{tuesday[1]['id']}").json()
    assert page["double"] is None
    # Thursday is still one.
    assert [one["double"] for one in keys_of(week["sessions"], THURSDAY)] == [FIRST, SECOND]
    # An edited week says no double day left out, as it says no brick.
    assert week["doubles_left_out"] == []


# --- the preview and the history -----------------------------------------------------------


def test_a_preview_says_each_sides_double_days(api: TestClient, engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    morning = keys_of(the_week(api)["sessions"], TUESDAY)[0]

    found = api.post(
        PREVIEW,
        json={
            "week_start": MONDAY,
            "commands": [{"type": "skip_session", "session": morning["id"]}],
        },
    )

    assert found.status_code == 200, found.text
    before = found.json()["before"]["sessions"]
    after = found.json()["after"]["sessions"]
    assert [one["double"] for one in keys_of(before, TUESDAY)] == [FIRST, SECOND]
    assert [one["double"] for one in keys_of(after, TUESDAY)] == [None, None]
    assert [one["double"] for one in keys_of(after, THURSDAY)] == [FIRST, SECOND]


def test_a_history_entry_says_no_double_day_as_it_says_no_brick(
    api: TestClient, engine: Engine
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    plan_id = generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    morning = min(
        (row for row in rows_of(engine, plan_id) if row.local_date == TUESDAY and row.is_key),
        key=lambda row: row.start_time,
    )
    changed(engine, athlete_id, [SkipSession(morning.id)])

    history = api.get(CHANGES, params={"week_start": MONDAY}).json()

    (entry,) = history["plans"][0]["changes"]
    (one,) = entry["sessions"]
    assert one["before"]["double"] is None
    assert one["after"]["double"] is None
    assert one["before"]["brick"] is None


# --- the double days left out --------------------------------------------------------------


def test_a_week_that_holds_one_of_two_wished_days_says_the_other_left_out(
    api: TestClient, engine: Engine
) -> None:
    # Wednesday has one window, and holds no double day (piece 4b's test).
    athlete_id = a_cyclist(engine, ["tue", "wed"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    week = the_week(api)

    assert week["doubles_left_out"] == [{"day": "wed", "sentence": doubles.LEFT_OUT}]
    assert [one["double"] for one in keys_of(week["sessions"], TUESDAY)] == [FIRST, SECOND]


def test_a_week_made_and_not_stored_says_the_same_as_the_week_stored(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "wed"])
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        draft = draft_week(
            session,
            athlete,
            WITH_THE_BLOCK,
            shipped_threshold_tests(),
            NOW,
            brief=None,
            why=None,
            by="athlete",
        )
    assert isinstance(draft.made, MadePlan), draft.made
    made = made_week(draft.made, WITH_THE_BLOCK, shipped_threshold_tests())
    plan_id = generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    with Session(engine) as session:
        stored = planned_week(
            generated_week(session, session.get_one(Plan, plan_id)), WITH_THE_BLOCK
        )

    assert made.model_dump() == shared(stored)
    assert [one.day for one in made.doubles_left_out] == ["wed"]
    assert [one.double for one in made.sessions if one.double is not None] == [
        SessionDouble(**FIRST),
        SessionDouble(**SECOND),
    ]


# --- the methodology's block ---------------------------------------------------------------


def test_a_methodology_with_the_block_answers_it_on_the_file_and_every_phase(
    api: TestClient,
) -> None:
    detail = api.get("/api/v1/methodologies/norwegian").json()

    block = LAID.methodology.key_sessions.double_days
    assert block is not None
    expected = {"per_week_max": 2, "hours_between_min": 6, "sentence": block.describe()}
    assert detail["key_sessions"]["double_days"] == expected
    assert detail["phases"]
    assert all(one["double_days"] == expected for one in detail["phases"])


def test_a_methodology_without_the_block_answers_none(migrated_database: str) -> None:
    with an_api(migrated_database, WITHOUT_THE_BLOCK) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        detail = client.get("/api/v1/methodologies/norwegian").json()

    assert detail["key_sessions"]["double_days"] is None
    assert all(one["double_days"] is None for one in detail["phases"])
