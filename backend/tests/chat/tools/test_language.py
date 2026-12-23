"""The coach is shown English, whatever language the athlete's request asks for."""

import json
import uuid
from collections.abc import Callable
from datetime import date
from functools import partial
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select, update
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.calendar import NO_TARGET
from app.api.matched import CEILING_UNCHECKED, WORK_UNMEASURED
from app.api.plan import DAY_WITHOUT_SPORT
from app.api.race_day import BASIS
from app.athlete.recovery import LABEL, STATE_SENTENCES
from app.athlete.week import week_of
from app.chat.tool import Tool
from app.chat.tools.athlete_state import GET_ATHLETE_STATE
from app.chat.tools.brief_options import GET_BRIEF_OPTIONS
from app.chat.tools.plan import GET_PLAN
from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.chat.tools.propose_brief import PROPOSE_BRIEF
from app.chat.tools.propose_sessions import PROPOSE_SESSIONS
from app.chat.tools.race_day import GET_RACE_DAY
from app.chat.tools.week import GET_WEEK
from app.db.models import (
    Athlete,
    AvailabilityOverride,
    Goal,
    Plan,
    PlanningSetting,
    PlanPhase,
    Threshold,
)
from app.methodology.loader import Installed
from app.planner.brief import SENTENCES as BRIEF
from app.planner.focus import TEST_LEFT_OUT
from app.planner.model import REASONS
from app.planner.plan import NOTHING_FITS_SENTENCE
from app.planner.race import MISSING
from app.planner.ready import MISSING as READY
from app.planner.week import LIMITED_BY
from app.planner.week import SENTENCES as REFUSED
from app.words.languages import LANGUAGES, Language
from app.words.wording import in_language, speaking
from tests.api import test_matched as matched
from tests.api.test_measured_session import stored, work
from tests.api.test_race_day import add_event
from tests.chat.tools.test_propose_brief import A_DRAFT
from tests.chat.tools.test_propose_sessions import arguments as sessions_draft
from tests.chat.tools.test_propose_sessions import generated
from tests.chat.tools.world import MONDAY, TODAY, Rows, call, refusal
from tests.editing.test_store_marker import marker_copy
from tests.strategies import shipped_threshold_tests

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


# --- the plan, the brief and the drafts (step 4 of the languages) --------------------------------


def the_same_in_every_language(ask: Callable[[], object], sentences: set[str]) -> None:
    """What `ask` gives is the same bytes under every language, English, and holds these
    sentences, each of which the door has words for."""
    given = {}
    for language in LANGUAGES:
        with speaking(language):
            given[language] = json.dumps(ask(), ensure_ascii=False)
            for sentence in sentences:
                assert (in_language(sentence, language) == sentence) == (language == "en")
    assert all(sentence in given["en"] for sentence in sentences), given["en"]
    assert given["pt"].encode() == given["en"].encode()
    assert given["es"].encode() == given["en"].encode()


def test_get_plan_reads_the_plan_in_english(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    with Session(engine) as session, session.begin():
        session.execute(delete(Goal))
    generated(api)
    # Its week stored as a test week that holds no test, its phases as ones that hold no
    # week, and no methodology chosen any more.
    with Session(engine) as session, session.begin():
        plan = session.scalars(select(Plan)).one()
        plan.parameters = {**plan.parameters, "marker": marker_copy(shipped_threshold_tests())}
        session.execute(update(PlanPhase).values(no_week_case="nothing_fits"))
        session.execute(update(PlanningSetting).values(methodology_id=None))

    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, GET_PLAN, {}),
        {READY["no_methodology"], NOTHING_FITS_SENTENCE, TEST_LEFT_OUT},
    )


def test_what_is_missing_is_refused_in_english_by_every_tool_that_plans(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    with Session(engine) as session, session.begin():
        session.execute(delete(Threshold).where(Threshold.kind == "ftp"))
    sentence = READY["no_ftp"].removesuffix(".")

    asked: list[tuple[Tool[Any], dict[str, Any]]] = [
        (GET_BRIEF_OPTIONS, {}),
        (PROPOSE_BRIEF, A_DRAFT),
        (PROPOSE_SESSIONS, sessions_draft()),
    ]
    for tool, given in asked:
        the_same_in_every_language(
            partial(refusal, engine, installed, rows.athlete_id, tool, given), {sentence}
        )


def test_a_week_refused_is_read_in_english_by_every_tool_that_plans(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # Every day of the week the athlete cannot train.
    with Session(engine) as session, session.begin():
        for day in week_of(MONDAY).days:
            session.add(
                AvailabilityOverride(athlete_id=rows.athlete_id, local_date=day, windows=[])
            )
    sentence = REFUSED["no_window_for_a_key_session"].removesuffix(".")

    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {}), {sentence}
    )
    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, PROPOSE_BRIEF, A_DRAFT), {sentence}
    )
    the_same_in_every_language(
        partial(refusal, engine, installed, rows.athlete_id, PROPOSE_SESSIONS, sessions_draft()),
        {sentence},
    )


def test_the_drafts_are_read_in_english(engine: Engine, installed: Installed, rows: Rows) -> None:
    propose = partial(call, engine, installed, rows.athlete_id, PROPOSE_BRIEF)
    limited = propose(A_DRAFT)["week"]["limited_by"]
    assert limited in LIMITED_BY.values()

    # A brief the engine takes, one its shape refuses and one its check refuses.
    the_same_in_every_language(partial(propose, A_DRAFT), {limited})
    the_same_in_every_language(
        partial(
            refusal,
            engine,
            installed,
            rows.athlete_id,
            PROPOSE_BRIEF,
            {**A_DRAFT, "days": [{"day": "tue", "sports": []}]},
        ),
        {DAY_WITHOUT_SPORT},
    )
    the_same_in_every_language(
        partial(propose, {**A_DRAFT, "keys": [{"template": "bike_long_intervals", "level": 99}]}),
        {BRIEF["no_such_level"]},
    )
    # The methodology's own week with a session added.
    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, PROPOSE_SESSIONS, sessions_draft()), set()
    )
