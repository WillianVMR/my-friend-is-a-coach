"""The coach is shown English, whatever language the athlete's request asks for."""

import json
import uuid
from datetime import date
from typing import Any

import pytest
from sqlalchemy import Engine

from app.api.athlete import NO_ATHLETE
from app.api.calendar import NO_TARGET
from app.api.matched import CEILING_UNCHECKED, WORK_UNMEASURED
from app.api.race_day import BASIS
from app.athlete.recovery import LABEL, STATE_SENTENCES
from app.chat.tool import Tool
from app.chat.tools.athlete_state import GET_ATHLETE_STATE
from app.chat.tools.plan import GET_PLAN
from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.chat.tools.race_day import GET_RACE_DAY
from app.chat.tools.week import GET_WEEK
from app.db.models import Athlete
from app.methodology.loader import Installed
from app.planner.model import REASONS
from app.planner.race import MISSING
from app.words.languages import LANGUAGES, Language
from app.words.wording import in_language, speaking
from tests.api import test_matched as matched
from tests.api.test_measured_session import stored, work
from tests.api.test_race_day import add_event
from tests.chat.tools.world import TODAY, call, refusal

pytestmark = pytest.mark.db

athlete = matched.athlete


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("tool", [GET_PLAN, GET_ATHLETE_STATE], ids=lambda one: one.name)
def test_a_tool_refuses_in_english(
    engine: Engine, installed: Installed, tool: Tool[Any], language: Language
) -> None:
    with speaking(language):
        # The door has words for it in this language, which the tool does not use.
        assert (in_language(NO_ATHLETE, language) == NO_ATHLETE) == (language == "en")
        said = refusal(engine, installed, uuid.uuid7(), tool, {})

    assert said.encode() == b"There is no athlete yet. Sync with Intervals.icu first"


def test_what_the_calendars_pages_say_is_read_in_english(engine: Engine, athlete: Athlete) -> None:
    """The routes word these sentences; the tools give the same bytes in every language."""
    # A key ride whose plan held no LTHR, its recording still to be fetched, in a week whose
    # methodology is not installed; no wellness day; an event with no threshold confirmed.
    session_id = stored(engine, athlete, work(20, no_beats=True), fetched=False)
    add_event(engine, athlete, discipline="cycling", duration_s=7_200, day=date(2027, 6, 13))
    asked: list[tuple[Tool[Any], dict[str, Any], set[str]]] = [
        (GET_WEEK, {"day": TODAY.isoformat()}, {STATE_SENTENCES["no_recent_data"], LABEL}),
        (GET_WEEK, {"day": matched.day(1).isoformat()}, {REASONS["key"], NO_TARGET["gone"]}),
        (
            GET_PLANNED_SESSION,
            {"session_id": str(session_id)},
            {REASONS["key"], WORK_UNMEASURED["not_fetched"], CEILING_UNCHECKED["no_lthr"]},
        ),
        (GET_RACE_DAY, {"day": None}, {BASIS, MISSING["ftp"], MISSING["lthr"]}),
    ]
    for tool, arguments, sentences in asked:
        given = {}
        for language in LANGUAGES:
            with speaking(language):
                result = call(engine, Installed([]), athlete.id, tool, arguments)
            given[language] = json.dumps(result, ensure_ascii=False)

        assert all(sentence in given["en"] for sentence in sentences), given["en"]
        assert given["pt"] == given["en"]
        assert given["es"] == given["en"]
