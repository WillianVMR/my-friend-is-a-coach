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

from app.adaptation.weekly import (
    CSS_PROPOSAL_SENTENCE,
    PACE_PROPOSAL_SENTENCE,
    PROPOSAL_SENTENCES,
    CssProposal,
    PaceProposal,
    Proposal,
)
from app.api.adaptation import NO_REPORT
from app.api.athlete import NO_ATHLETE
from app.api.calendar import NO_TARGET
from app.api.matched import CEILING_UNCHECKED, WORK_UNMEASURED
from app.api.plan import DAY_WITHOUT_SPORT
from app.api.race_day import BASIS
from app.athlete.recovery import LABEL, STATE_SENTENCES
from app.athlete.week import week_of
from app.chat.tool import Tool
from app.chat.tools.adaptation_report import GET_ADAPTATION_REPORT
from app.chat.tools.athlete_state import GET_ATHLETE_STATE
from app.chat.tools.brief_options import GET_BRIEF_OPTIONS
from app.chat.tools.plan import GET_PLAN
from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.chat.tools.propose_brief import PROPOSE_BRIEF
from app.chat.tools.propose_changes import PROPOSE_CHANGES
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
from app.editing.commands import SENTENCES as COMMANDS
from app.editing.store import NOT_GENERATED
from app.methodology.loader import Installed
from app.planner import benchmarks, written
from app.planner.brief import SENTENCES as BRIEF
from app.planner.focus import TEST_LEFT_OUT
from app.planner.model import REASONS
from app.planner.plan import NOTHING_FITS_SENTENCE, empty_phase_text
from app.planner.race import MISSING
from app.planner.ready import MISSING as READY
from app.planner.store import TEST_WEEK_IN_LAST_WEEKS, WAITS_FOR_AN_A_EVENT
from app.planner.week import LIMITED_BY
from app.planner.week import SENTENCES as REFUSED
from app.validation.violation import case_of
from app.words.languages import LANGUAGES, Language
from app.words.wording import in_language, is_known, speaking
from tests.api import test_matched as matched
from tests.api.test_measured_session import stored, work
from tests.api.test_plan import a_ready_athlete, an_event
from tests.api.test_race_day import add_event
from tests.api.test_week_marks import one_of, preview_and_apply, the_week
from tests.chat.tools.test_adaptation_report import a_report
from tests.chat.tools.test_propose_brief import A_DRAFT, NOTHING, WHY, above_the_most
from tests.chat.tools.test_propose_sessions import arguments as sessions_draft
from tests.chat.tools.test_propose_sessions import generated
from tests.chat.tools.world import EVENT_DAY, MONDAY, TODAY, Rows, call, refusal
from tests.editing.test_store_marker import marker_copy
from tests.planner.benchmark_plans import with_a_series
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


def test_a_benchmark_rides_own_reason_is_read_in_english(
    engine: Engine, installed: Installed, api: TestClient
) -> None:
    """Why a benchmark ride is in its week is its own sentence since the follow-up to step
    B4, which the door words in three languages. Every tool that says a session's reason
    gives it in the planner's English: the two drafts of a week not planned yet, and, once
    the week is generated, the week, the ride's page and a drafted change's two sides."""
    athlete_id = with_a_series(engine)
    ride_said = {benchmarks.REASON}
    asking = partial(call, engine, installed, athlete_id)

    # A brief sets at least one part: her recovery week's one key session, at its first level.
    brief = {**NOTHING, "keys": [{"template": "bike_short_intervals", "level": 0}], "why": WHY}
    the_same_in_every_language(partial(asking, PROPOSE_BRIEF, brief), ride_said)
    the_same_in_every_language(partial(asking, PROPOSE_SESSIONS, sessions_draft()), ride_said)

    generated(api)
    sessions = the_week(api)["sessions"]
    (ride,) = [one for one in sessions if one["reason"]["sentence"] == benchmarks.REASON]
    another = next(one["id"] for one in sessions if one["id"] != ride["id"])
    skipping = {
        "week_start": MONDAY.isoformat(),
        "commands": [{"type": "skip_session", "session": another}],
        "why": WHY,
    }
    for tool, arguments in (
        (GET_WEEK, {"day": ride["day"]}),
        (GET_PLANNED_SESSION, {"session_id": ride["id"]}),
    ):
        the_same_in_every_language(partial(asking, tool, arguments), ride_said)

    def in_a_turn() -> object:
        # A drafted change's two sides are the routes' own models, whose sentences are
        # worded as they are written out: in English, since a turn of the coach runs
        # inside its own statement of English (`TurnStream._work`), as here.
        with speaking("en"):
            return asking(PROPOSE_CHANGES, skipping)

    the_same_in_every_language(in_a_turn, ride_said)
    # In English the ride says it once in its week, and its page says nothing else of why.
    week = asking(GET_WEEK, {"day": ride["day"]})
    assert [
        one["reason"] for day in week["days"] for one in day["planned"] if one["id"] == ride["id"]
    ] == [benchmarks.REASON]
    assert asking(GET_PLANNED_SESSION, {"session_id": ride["id"]})["reason"] == benchmarks.REASON


# --- the rules a week breaks (step 5 of the languages) -------------------------------------------


def test_get_week_reads_the_rules_a_week_breaks_in_english(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    generated(api)
    keys = [uuid.UUID(one["id"]) for one in the_week(api)["sessions"] if one["key"]]
    preview_and_apply(api, [one_of("delete_session", one) for one in keys])

    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, GET_WEEK, {"day": MONDAY.isoformat()}),
        {case_of("W-KEYS", "below_min").sentence},
    )


def test_a_brief_above_the_most_reads_its_broken_rule_in_english(
    engine: Engine, installed: Installed
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = a_ready_athlete(session).id
    draft = {**NOTHING, "load": above_the_most(engine, installed, athlete_id), "why": WHY}

    the_same_in_every_language(
        partial(call, engine, installed, athlete_id, PROPOSE_BRIEF, draft),
        {case_of("W-RAMP", "above_max").sentence},
    )


def test_sessions_that_break_a_rule_read_it_in_english(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # A ride at five in the morning, before any window.
    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, PROPOSE_SESSIONS, sessions_draft()),
        {case_of("S-WINDOW", "outside_window").sentence},
    )


def test_get_plan_reads_what_is_in_the_way_in_english(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    generated(api)
    broken = ["W-RAMP", "S-WINDOW"]
    with Session(engine) as session, session.begin():
        session.execute(
            update(PlanPhase).values(no_week_case="no_week_passes", no_week_broken=broken)
        )

    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, GET_PLAN, {}),
        {empty_phase_text("no_week_passes", broken)},
    )


def test_a_week_refused_for_a_rule_is_read_in_english_by_every_tool_that_plans(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # An hour a week, less than any week of the methodology takes.
    with Session(engine) as session, session.begin():
        session.execute(update(PlanningSetting).values(weekly_minutes_max=60))

    def said(*broken: str) -> set[str]:
        return {empty_phase_text("no_week_passes", broken).removesuffix(".")}

    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {}), said("W-HOURS")
    )
    # The level this draft asks takes more hard work than such a week has room for.
    the_same_in_every_language(
        partial(call, engine, installed, rows.athlete_id, PROPOSE_BRIEF, A_DRAFT),
        said("W-DIST", "W-HOURS"),
    )
    the_same_in_every_language(
        partial(refusal, engine, installed, rows.athlete_id, PROPOSE_SESSIONS, sessions_draft()),
        said("W-HOURS"),
    )


# --- the report and the refusals of a draft (step 6 of the languages) ----------------------------


def test_the_weekly_report_is_read_in_english(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    ask = partial(call, engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT)
    newest: dict[str, Any] = {"week": None}
    the_same_in_every_language(
        partial(refusal, engine, installed, rows.athlete_id, GET_ADAPTATION_REPORT, newest),
        {NO_REPORT},
    )
    a_report(
        engine,
        rows.athlete_id,
        proposal=Proposal(value=262, in_force=250.0, basis="twenty_minutes"),
        run_proposal=PaceProposal(value=278, in_force=285),
        swim_proposal=CssProposal(value=99.5, in_force=104.5),
    )

    # Every change of the report, the raise held and the level that goes up among them.
    said = {one["sentence"] for one in ask(newest)["changes"]}
    assert said >= {
        PROPOSAL_SENTENCES["proposal_stands"],
        PACE_PROPOSAL_SENTENCE,
        CSS_PROPOSAL_SENTENCE,
    }
    the_same_in_every_language(partial(ask, newest), said)


def test_a_change_refused_is_read_in_english(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    ask = partial(call, engine, installed, rows.athlete_id, PROPOSE_CHANGES)
    draft = {
        "week_start": MONDAY.isoformat(),
        "why": "A made-up reason.",
        "commands": [one_of("skip_session", uuid.uuid7())],
    }
    # A week not generated, then a session that is not in it.
    the_same_in_every_language(partial(ask, draft), {NOT_GENERATED.removesuffix(".")})
    generated(api)
    the_same_in_every_language(partial(ask, draft), {COMMANDS["no_such_session"]})


def test_a_written_session_refused_is_read_in_english(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    ask = partial(call, engine, installed, rows.athlete_id, PROPOSE_SESSIONS)
    draft = sessions_draft(remove=[str(uuid.uuid7())], add=[])
    sentence = written.SENTENCES["no_such_session"]

    # The route that uses a draft refuses with it, worded and without its last stop.
    assert is_known(sentence.removesuffix("."))
    assert ask(draft)["refused"]["sentence"] == sentence
    the_same_in_every_language(partial(ask, draft), set())


# --- the goals in force (step 8 of the languages) ------------------------------------------------


def test_the_goals_in_force_are_read_the_same_whatever_the_language(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    """Settings says a note under two of them, in the language asked for. The tool is given
    neither."""
    with Session(engine) as session, session.begin():
        an_event(session, session.get_one(Athlete, rows.athlete_id), date(2027, 8, 15))
        session.add(
            Goal(
                athlete_id=rows.athlete_id,
                type="marker",
                name="",
                sports=["bike"],
                marker="ftp",
                focus_weeks=6,
                # In the week of the A event the plan aims at.
                event_date=EVENT_DAY,
                status="active",
            )
        )
    notes = {WAITS_FOR_AN_A_EVENT, TEST_WEEK_IN_LAST_WEEKS}

    in_force = api.get("/api/v1/goals", headers={"Accept-Language": "pt"}).json()["in_force"]
    said = {one[key] for one in in_force for key in ("not_planned_yet", "test_week_note")}
    assert said - {None} == {in_language(one, "pt") for one in notes}

    ask = partial(call, engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})
    the_same_in_every_language(ask, set())
    state = ask()
    assert (len(state["events"]), len(state["marker_goals"])) == (2, 1)
    assert [one for one in notes if one in json.dumps(state)] == []
