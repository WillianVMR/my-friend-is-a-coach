"""The coach is shown the methodologies' texts, the templates' names and the sessions' titles
in English, whatever language the athlete's request asks for (step 9 of the languages).

`propose_changes`, which answers with the editor's own preview, is held to it by a whole turn
in `tests/api/test_coach_changes_drafts.py`. Everything here is made up.
"""

import json
from functools import partial
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.chat.tool import Tool
from app.chat.tools.activity import GET_ACTIVITY
from app.chat.tools.adaptation_report import GET_ADAPTATION_REPORT
from app.chat.tools.brief_options import GET_BRIEF_OPTIONS
from app.chat.tools.methodology import GET_METHODOLOGY
from app.chat.tools.plan import GET_PLAN
from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.chat.tools.propose_brief import PROPOSE_BRIEF
from app.chat.tools.propose_sessions import PROPOSE_SESSIONS
from app.chat.tools.week import GET_WEEK
from app.db.models import Athlete
from app.methodology.loader import INSTALLED_DIR, Installed, load_installed
from tests.api import test_matched as matched
from tests.api.test_week_marks import the_week
from tests.chat.tools.test_adaptation_report import a_report
from tests.chat.tools.test_language import the_same_in_every_language
from tests.chat.tools.test_propose_brief import A_DRAFT
from tests.chat.tools.test_propose_sessions import arguments as sessions_draft
from tests.chat.tools.test_propose_sessions import generated
from tests.chat.tools.world import MONDAY, Rows, call
from tests.planner import reference

pytestmark = pytest.mark.db

athlete = matched.athlete

POLARIZED = reference.polarized()


def test_the_methodology_chosen(engine: Engine, rows: Rows) -> None:
    ask = partial(call, engine, load_installed(INSTALLED_DIR), rows.athlete_id, GET_METHODOLOGY, {})
    texts = {POLARIZED.methodology.name, POLARIZED.methodology.summary}
    key = POLARIZED.phase("build").key_sessions.templates[0]

    # The file's texts end in a line break, which JSON writes as two characters.
    sentences = {one.rstrip("\n") for one in texts | {key.name, key.description}}
    the_same_in_every_language(ask, sentences)


def test_a_week_planned(engine: Engine, installed: Installed, rows: Rows, api: TestClient) -> None:
    generated(api)
    sessions = the_week(api)["sessions"]
    (key,) = [one for one in sessions if one["key"]]
    titles = {one["title"] for one in sessions}
    asked: list[tuple[Tool[Any], dict[str, Any], set[str]]] = [
        (GET_PLAN, {}, {POLARIZED.methodology.name}),
        (GET_WEEK, {"day": MONDAY.isoformat()}, titles),
        (GET_PLANNED_SESSION, {"session_id": key["id"]}, {key["title"]}),
        (GET_BRIEF_OPTIONS, {}, {"Long intervals", "Short intervals"}),
        (PROPOSE_BRIEF, A_DRAFT, {"Long intervals"}),
        (PROPOSE_SESSIONS, sessions_draft(), titles),
    ]

    for tool, arguments, sentences in asked:
        the_same_in_every_language(
            partial(call, engine, installed, rows.athlete_id, tool, arguments), sentences
        )


def test_the_brief_of_a_plan(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    brief = {"keys": [{"template": "bike_long_intervals", "level": 1}]}
    made = api.post(
        "/api/v1/plan/generate", json={"week_start": MONDAY.isoformat(), "brief": brief}
    )
    assert made.status_code == 200, made.text

    ask = partial(call, engine, installed, rows.athlete_id, GET_PLAN, {})
    the_same_in_every_language(ask, {"Long intervals"})


def test_the_weekly_report(engine: Engine, installed: Installed, rows: Rows) -> None:
    a_report(engine, rows.athlete_id, methodology=(POLARIZED.methodology.id, POLARIZED.sha256))
    ask = partial(call, engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, {"week": None})
    names = {one["name"] for one in ask()["changes"] if one.get("name") is not None}

    assert names
    the_same_in_every_language(ask, names)


def test_an_activity_that_carried_out_a_session(engine: Engine, athlete: Athlete) -> None:
    week = matched.Week(engine, athlete)
    arguments = {"activity_id": str(week.tue_ride)}
    ask = partial(call, engine, Installed([]), athlete.id, GET_ACTIVITY, arguments)

    assert "Short intervals" in json.dumps(ask())
    the_same_in_every_language(ask, {"Short intervals"})
