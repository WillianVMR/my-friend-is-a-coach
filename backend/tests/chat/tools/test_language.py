"""The coach is shown English, whatever language the athlete's request asks for."""

import uuid
from typing import Any

import pytest
from sqlalchemy import Engine

from app.api.athlete import NO_ATHLETE
from app.chat.tool import Tool
from app.chat.tools.athlete_state import GET_ATHLETE_STATE
from app.chat.tools.plan import GET_PLAN
from app.methodology.loader import Installed
from app.words.languages import LANGUAGES, Language
from app.words.wording import in_language, speaking
from tests.chat.tools.world import refusal

pytestmark = pytest.mark.db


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
