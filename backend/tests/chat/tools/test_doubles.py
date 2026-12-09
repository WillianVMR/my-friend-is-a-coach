"""The coach's tools say double threshold days (spec 15; double-threshold days, stage 3,
piece 7). Every row, brief and reason here is made up.

On the made-up cyclist of `tests.planner.test_store_doubles`: an FTP of 250 W and an
LTHR of 160 bpm, a second window on Tuesday and Thursday, the shipped Norwegian file with
its block (2 a week, 6 hours apart), Generate on Wednesday 13 January 2027 making the
build week of Monday the 18th. With Tuesday and Thursday wished, that week holds a double
day on each; with Tuesday and Wednesday wished, it holds Tuesday's and leaves Wednesday's
out, since Wednesday has one window (the routes' own tests, `tests.api.test_doubles`).

Each tool's field is read from the screens' own reads, so each test holds the tool and
the route saying the same.
"""

import uuid
from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import Engine

from app.chat.tools import TOOLS
from app.methodology.loader import Installed
from app.planner import doubles
from tests.api.test_doubles import FIRST, SECOND, THE_WEEK, an_api
from tests.chat.tools.test_propose_brief import as_the_tool, generated_by_the_coach, stored_week
from tests.chat.tools.world import assert_nothing_never_returned, call, every_row
from tests.conftest import TEST_PASSWORD
from tests.planner.test_store import generated
from tests.planner.test_store_doubles import (
    LAID,
    THURSDAY,
    TUESDAY,
    WITH_THE_BLOCK,
    WITHOUT_THE_BLOCK,
    a_cyclist,
)

pytestmark = pytest.mark.db

# Any day of the week of the 18th.
A_DAY = {"day": "2027-01-20"}
WEDNESDAY_LEFT_OUT = [{"day": "wed", "sentence": doubles.LEFT_OUT}]
WHY = "A made-up reason in plain words."


def planned_of(week: dict[str, Any]) -> list[dict[str, Any]]:
    """The planned sessions of a `get_week` result, by day then start, each with its day."""
    return [{**one, "day": day["day"]} for day in week["days"] for one in day["planned"]]


def keys_on(sessions: list[dict[str, Any]], day: Any) -> list[dict[str, Any]]:
    return [one for one in sessions if one["day"] == day.isoformat() and one["key"]]


def the_routes_week(installed: Installed, migrated_database: str) -> dict[str, Any]:
    """The week of the 18th as `GET /plan/weeks` answers it."""
    with an_api(migrated_database, installed) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        (week,) = client.get("/api/v1/plan/weeks", params=THE_WEEK).json()["weeks"]
    return dict(week)


# --- get_week and get_planned_session ------------------------------------------------------


def test_a_weeks_and_a_sessions_double_are_the_routes(
    engine: Engine, migrated_database: str
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    sessions = planned_of(call(engine, WITH_THE_BLOCK, athlete_id, TOOLS["get_week"], A_DAY))

    # Tuesday and Thursday each hold two key sessions, the earlier first.
    for day in (TUESDAY, THURSDAY):
        assert [one["double"] for one in keys_on(sessions, day)] == [FIRST, SECOND]
    others = [
        one
        for one in sessions
        if not (one["key"] and one["day"] in {TUESDAY.isoformat(), THURSDAY.isoformat()})
    ]
    assert others
    assert all(one["double"] is None for one in others)
    # The route's, session by session.
    route = the_routes_week(WITH_THE_BLOCK, migrated_database)["sessions"]
    assert [(one["id"], one["double"]) for one in sessions] == [
        (one["id"], one["double"]) for one in route
    ]
    # A session's own page says the same place as its week.
    for one in sessions:
        page = call(
            engine,
            WITH_THE_BLOCK,
            athlete_id,
            TOOLS["get_planned_session"],
            {"session_id": one["id"]},
        )
        assert page["double"] == one["double"]


def test_on_a_file_without_the_block_no_session_says_a_double_day(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    generated(engine, athlete_id, installed=WITHOUT_THE_BLOCK)

    sessions = planned_of(call(engine, WITHOUT_THE_BLOCK, athlete_id, TOOLS["get_week"], A_DAY))
    pages = [
        call(
            engine,
            WITHOUT_THE_BLOCK,
            athlete_id,
            TOOLS["get_planned_session"],
            {"session_id": one["id"]},
        )
        for one in sessions
    ]
    plan = call(engine, WITHOUT_THE_BLOCK, athlete_id, TOOLS["get_plan"], {})

    assert sessions
    assert all(one["double"] is None for one in sessions)
    assert all(one["double"] is None for one in pages)
    assert plan["plan"]["doubles_left_out"] == []


def test_a_file_no_longer_installed_as_it_was_says_no_double_day(engine: Engine) -> None:
    # The week was made with the block; the file now installed has another hash.
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    other = Installed([replace(LAID, sha256="0" * 64)])

    sessions = planned_of(call(engine, other, athlete_id, TOOLS["get_week"], A_DAY))
    tuesday = keys_on(sessions, TUESDAY)
    page = call(
        engine, other, athlete_id, TOOLS["get_planned_session"], {"session_id": tuesday[0]["id"]}
    )

    assert all(one["double"] is None for one in sessions)
    assert page["double"] is None


# --- get_plan ---------------------------------------------------------------------------


def test_the_plan_says_the_double_days_its_week_left_out_as_the_route(
    engine: Engine, migrated_database: str
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "wed"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    plan = call(engine, WITH_THE_BLOCK, athlete_id, TOOLS["get_plan"], {})

    assert plan["plan"]["doubles_left_out"] == WEDNESDAY_LEFT_OUT
    assert the_routes_week(WITH_THE_BLOCK, migrated_database)["doubles_left_out"] == (
        WEDNESDAY_LEFT_OUT
    )
    # Tuesday's is held.
    sessions = planned_of(call(engine, WITH_THE_BLOCK, athlete_id, TOOLS["get_week"], A_DAY))
    assert [one["double"] for one in keys_on(sessions, TUESDAY)] == [FIRST, SECOND]


def test_a_plan_that_holds_every_wished_double_day_leaves_none_out(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)

    plan = call(engine, WITH_THE_BLOCK, athlete_id, TOOLS["get_plan"], {})

    assert plan["plan"]["doubles_left_out"] == []


# --- get_methodology --------------------------------------------------------------------


def test_the_methodology_gives_its_block_on_the_file_and_every_phase(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, [])
    block = LAID.methodology.key_sessions.double_days
    assert block is not None

    result = call(engine, WITH_THE_BLOCK, athlete_id, TOOLS["get_methodology"], {})

    # The two numbers the athlete accepted on 2026-12-09, and the block's own sentence.
    expected = {"per_week_max": 2, "hours_between_min": 6, "sentence": block.describe()}
    assert result["key_sessions"]["double_days"] == expected
    assert result["phases"]
    assert all(one["double_days"] == expected for one in result["phases"])


def test_a_methodology_without_the_block_gives_none(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, [])

    result = call(engine, WITHOUT_THE_BLOCK, athlete_id, TOOLS["get_methodology"], {})

    assert result["key_sessions"]["double_days"] is None
    assert all(one["double_days"] is None for one in result["phases"])


# --- propose_brief ----------------------------------------------------------------------


def a_draft(engine: Engine, installed: Installed, athlete_id: uuid.UUID) -> dict[str, Any]:
    """A draft that names no key session: the load the methodology fills, as
    `get_brief_options` gives it, so the week is the one Generate makes with no brief."""
    options = call(engine, installed, athlete_id, TOOLS["get_brief_options"], {})
    return {
        "load": round(options["load"]["methodology"]),
        "split": None,
        "bricks": None,
        "days": None,
        "keys": None,
        "long": None,
        "why": WHY,
    }


def as_the_tool_with_doubles(stored: dict[str, Any]) -> dict[str, Any]:
    """A stored week as the tool shows a week built, with its double days: a session's
    `double` only for one, the double days left out only when there is one."""
    shown = as_the_tool(stored)
    for session, one in zip(shown["week"]["sessions"], stored["sessions"], strict=True):
        if one["double"] is not None:
            session["double"] = one["double"]
    if stored["doubles_left_out"]:
        shown["week"]["doubles_left_out"] = stored["doubles_left_out"]
    return shown


def test_a_draft_reads_the_wished_double_days_as_generate_and_is_the_week_it_stores(
    engine: Engine,
) -> None:
    athlete_id = a_cyclist(engine, ["tue", "wed"])
    draft = a_draft(engine, WITH_THE_BLOCK, athlete_id)
    before = every_row(engine)

    result = call(engine, WITH_THE_BLOCK, athlete_id, TOOLS["propose_brief"], draft)

    assert every_row(engine) == before
    assert result["refused"] is None
    week = result["week"]
    assert week["doubles_left_out"] == WEDNESDAY_LEFT_OUT
    tuesday = [one for one in week["sessions"] if one["day"] == TUESDAY.isoformat()]
    assert [one.get("double") for one in tuesday if one["key"]] == [FIRST, SECOND]
    # A session of no double day carries no `double`.
    assert all(
        "double" not in one
        for one in week["sessions"]
        if not (one["key"] and one["day"] == TUESDAY.isoformat())
    )

    assert generated_by_the_coach(WITH_THE_BLOCK, engine, draft) == (200, "")
    stored = stored_week(engine, WITH_THE_BLOCK, athlete_id)
    assert as_the_tool_with_doubles(stored) == {"brief": result["brief"], "week": week}


def test_a_draft_on_a_file_without_the_block_writes_neither_field(engine: Engine) -> None:
    athlete_id = a_cyclist(engine, ["tue", "thu"])
    draft = a_draft(engine, WITHOUT_THE_BLOCK, athlete_id)

    result = call(engine, WITHOUT_THE_BLOCK, athlete_id, TOOLS["propose_brief"], draft)

    week = result["week"]
    assert week is not None
    assert "doubles_left_out" not in week
    assert all("double" not in one for one in week["sessions"])


# --- what holds of every tool, on a week with double days ---------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "get_athlete_state",
        "get_week",
        "get_planned_session",
        "get_plan",
        "get_methodology",
        "get_brief_options",
        "propose_brief",
    ],
)
def test_no_tool_stores_anything_on_a_week_with_double_days(engine: Engine, name: str) -> None:
    athlete_id = a_cyclist(engine, ["tue", "wed"])
    generated(engine, athlete_id, installed=WITH_THE_BLOCK)
    sessions = planned_of(call(engine, WITH_THE_BLOCK, athlete_id, TOOLS["get_week"], A_DAY))
    arguments: dict[str, Any] = {}
    if name == "get_week":
        arguments = A_DAY
    elif name == "get_planned_session":
        arguments = {"session_id": keys_on(sessions, TUESDAY)[0]["id"]}
    elif name == "propose_brief":
        arguments = a_draft(engine, WITH_THE_BLOCK, athlete_id)
    before = every_row(engine)

    result = call(engine, WITH_THE_BLOCK, athlete_id, TOOLS[name], arguments)

    assert every_row(engine) == before
    assert_nothing_never_returned(result)
