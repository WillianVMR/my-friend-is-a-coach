"""The benchmark ride in the coach's drafts and in the weeks made from them (step B4, part 2).

No tool of the coach and no model of a draft changed for it: a draft made for a recovery
week while a series runs holds the ride as one more session, in the fields a session always
had. Since the follow-up to step B4 the ride's `reason`, a sentence as every session's is,
is the ride's own, in English whatever language the request asks for, and a draft stored
before, which holds the easy rides' sentence there, still reads and is still used. The
coach's tools hand the store no benchmark rides and so read the file that ships
(`app.planner.store.benchmarks_read`, a ruling of the checker's), while the routes hand the
application's: the same file, so the week generated from a draft holds the ride the draft
showed. Only another benchmarks' file installed makes the two differ, which the last test
here does.

The conversations and the drafting are `tests.api.test_coach_sessions_drafts`'s, on the
cyclist of `tests.planner.benchmark_plans` with her series running: noon on Wednesday 13
January 2027 in São Paulo, when Generate makes her recovery week of Monday the 18th. No
model is asked. Every athlete, conversation and reason is made up.
"""

import json
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.chat.contract import ToolResult
from app.chat.drafts import drafts_of, sessions_drafts_of
from app.chat.tools.propose_brief import PROPOSE_BRIEF, ProposeResult
from app.chat.tools.propose_sessions import PROPOSE_SESSIONS, ProposeSessionsResult
from app.db.models import Athlete, Plan
from app.planner import benchmarks
from app.words.languages import LANGUAGES
from app.words.wording import in_language, speaking
from tests.api import test_coach_sessions_drafts as drafts
from tests.api.coach_made_up import stored_messages
from tests.api.test_coach_drafts import OTHER_DRAFT, from_the_card
from tests.api.test_coach_sessions_drafts import Drafting, the_week, use
from tests.chat.test_drafts import OLDER, found_in
from tests.planner.benchmark_plans import another_ride, copy_of, no_room, with_a_series

pytestmark = pytest.mark.db

clock = drafts.clock
installed = drafts.installed
anonymous = drafts.anonymous
api = drafts.api
drafting = drafts.drafting

TITLE = "Benchmark ride"
# Why the ride is in its week, as the athlete accepted it on 2026-12-30, and what it said
# before (follow-up to step B4).
REASON = "The benchmark ride of your series: the same watts each time."
EASY_RIDING = "Easy riding that brings the week to its load."
# What a session of a drafted brief's week says, and has said since step C3 of the coach.
BRIEF_SESSION_FIELDS = {
    "day",
    "start",
    "length_seconds",
    "title",
    "sport",
    "environment",
    "key",
    "level",
    "load",
    "reason",
    "brick_kind",
    "brick_leg",
    "brick_legs",
}


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    return with_a_series(engine)


def titled(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    (found,) = [one for one in sessions if one["title"] == TITLE]
    return found


def newest_copy(engine: Engine) -> dict[str, Any]:
    with Session(engine) as session:
        (plan,) = session.query(Plan).all()
        return dict(plan.parameters)


# --- a draft holds the ride within the tools' current models --------------------------------


def test_a_drafted_brief_of_a_recovery_week_holds_the_ride_in_the_fields_a_session_always_had(
    drafting: Drafting, engine: Engine
) -> None:
    content = drafting.result(PROPOSE_BRIEF.name, OTHER_DRAFT).content
    result = json.loads(content)

    ride = titled(result["week"]["sessions"])
    # As the tool sends it: no field of its own, not key, of no level, a session like any.
    assert set(ride) == BRIEF_SESSION_FIELDS
    assert ride == {
        "day": "2027-01-24",
        "start": "07:00",
        "length_seconds": 4500,
        "title": TITLE,
        "sport": "bike",
        "environment": "trainer",
        "key": False,
        "level": None,
        "load": ride["load"],
        # The ride's own sentence, and no longer the easy rides' (follow-up to step B4).
        "reason": REASON,
        "brick_kind": None,
        "brick_leg": None,
        "brick_legs": None,
    }
    # 57.2: the ride's load on the 230 W of her series.
    assert ride["load"] == pytest.approx(57.17, abs=0.01)
    # The result is the tool's current model's, strictly, and says nothing of a ride left out.
    assert json.loads(
        ProposeResult.model_validate_json(content, strict=True).model_dump_json()
    ) == (result)
    assert "benchmark_left_out" not in content
    assert benchmarks.LEFT_OUT not in content


def test_a_draft_that_holds_the_ride_is_found_as_any_draft_and_one_stored_before_still_reads(
    api: TestClient, drafting: Drafting, engine: Engine, athlete_id: uuid.UUID
) -> None:
    conversation = drafting.conversation()
    row = drafting.brief(conversation, OTHER_DRAFT)

    (found,) = drafts_of(stored_messages(engine, athlete_id, conversation))

    assert found.id == row
    assert found.result.week is not None
    assert [one.title for one in found.result.week.sessions if one.title == TITLE] == [TITLE]
    # A draft as the tool stored it before this step, written out by hand
    # (`tests.chat.test_drafts`), reads exactly as written.
    (older,) = found_in(OLDER)
    assert json.loads(older.result.model_dump_json()) == json.loads(OLDER)


def test_a_draft_of_sessions_on_a_week_not_planned_holds_the_ride_within_its_current_model(
    api: TestClient, drafting: Drafting, engine: Engine, athlete_id: uuid.UUID
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, drafts.A_DRAFT)
    content = drafting.result(PROPOSE_SESSIONS.name, drafts.A_DRAFT).content

    result = json.loads(content)
    ride = titled(result["draft"]["sessions"])
    assert (ride["id"], ride["day"], ride["start"], ride["written"], ride["key"]) == (
        None,
        "2027-01-24",
        "07:00",
        False,
        False,
    )
    # Its steps as any session's: watts on the 230 W of her series, 70% for the steady hour.
    assert [
        (one["kind"], one["seconds"], one["target"], one["percent"]) for one in ride["steps"]
    ] == [
        ("warmup", 600, [115, 138], [50, 60]),
        ("work", 3600, [161, 161], [70, 70]),
        ("cooldown", 300, [104, 127], [45, 55]),
    ]
    # Why it is in its week: its own sentence, where a session of a draft says its reason.
    assert ride["reason"] == REASON
    assert json.loads(
        ProposeSessionsResult.model_validate_json(content, strict=True).model_dump_json()
    ) == (result)
    assert "benchmark_left_out" not in content
    (found,) = sessions_drafts_of(stored_messages(engine, athlete_id, conversation))
    assert found.id == row


# --- the ride's own reason in a draft (follow-up to step B4) ---------------------------------


@pytest.mark.parametrize(
    ("name", "draft", "sessions_of"),
    [
        (PROPOSE_BRIEF.name, OTHER_DRAFT, lambda result: result["week"]["sessions"]),
        (PROPOSE_SESSIONS.name, drafts.A_DRAFT, lambda result: result["draft"]["sessions"]),
    ],
    ids=["a brief", "sessions"],
)
def test_a_draft_says_the_rides_own_reason_in_english_whatever_language_is_asked_for(
    drafting: Drafting,
    name: str,
    draft: dict[str, Any],
    sessions_of: Callable[[dict[str, Any]], list[dict[str, Any]]],
) -> None:
    """The coach reads the planner's English, never the door's words: the same bytes under
    every language, the ride saying its own sentence and no other session saying it."""
    given = {}
    for language in LANGUAGES:
        with speaking(language):
            given[language] = drafting.result(name, draft).content
            # The door has words for the sentence in this language, which no tool uses.
            assert (in_language(REASON, language) == REASON) == (language == "en")

    sessions = sessions_of(json.loads(given["en"]))
    assert titled(sessions)["reason"] == REASON == benchmarks.REASON
    assert [one["reason"] for one in sessions].count(REASON) == 1
    assert EASY_RIDING not in [one["reason"] for one in sessions if one["title"] == TITLE]
    assert given["pt"].encode() == given["en"].encode()
    assert given["es"].encode() == given["en"].encode()


def as_stored_before(content: str, sessions_of: Callable[[Any], list[Any]]) -> str:
    """A draft's result as the tool stored it before the follow-up: the ride's reason the
    easy rides' sentence, and nothing else of it another."""
    result = json.loads(content)
    titled(sessions_of(result))["reason"] = EASY_RIDING
    return json.dumps(result)


def test_a_drafted_brief_stored_with_the_easy_rides_sentence_still_reads_and_makes_its_week(
    api: TestClient, drafting: Drafting, engine: Engine, athlete_id: uuid.UUID
) -> None:
    """A stored draft has no version: one made before the follow-up holds the sentence the
    ride said then. Its `reason` is text to the tool's model, so it is a draft still, read
    exactly as written; the week generated from it says the ride's own sentence."""
    made = drafting.result(PROPOSE_BRIEF.name, OTHER_DRAFT)
    before = as_stored_before(made.content, lambda result: result["week"]["sessions"])
    assert before != made.content
    conversation = drafting.conversation()
    (row,) = drafting.turn(
        conversation,
        [(PROPOSE_BRIEF.name, OTHER_DRAFT, ToolResult("unset", before, is_error=False))],
    )

    (found,) = drafts_of(stored_messages(engine, athlete_id, conversation))

    assert found.id == row
    assert json.loads(found.result.model_dump_json()) == json.loads(before)
    assert found.result.week is not None
    assert [one.reason for one in found.result.week.sessions if one.title == TITLE] == [EASY_RIDING]
    response = from_the_card(api, conversation, row)
    assert response.status_code == 200, response.text
    assert titled(the_week(api)["sessions"])["reason"] == {"case": "fill", "sentence": REASON}


def test_a_draft_of_sessions_stored_with_the_easy_rides_sentence_still_reads_and_is_used(
    api: TestClient, drafting: Drafting, engine: Engine, athlete_id: uuid.UUID
) -> None:
    made = drafting.result(PROPOSE_SESSIONS.name, drafts.A_DRAFT)
    before = as_stored_before(made.content, lambda result: result["draft"]["sessions"])
    assert before != made.content
    conversation = drafting.conversation()
    (row,) = drafting.turn(
        conversation,
        [(PROPOSE_SESSIONS.name, drafts.A_DRAFT, ToolResult("unset", before, is_error=False))],
    )

    (found,) = sessions_drafts_of(stored_messages(engine, athlete_id, conversation))

    assert found.id == row
    assert json.loads(found.result.model_dump_json()) == json.loads(before)
    # The week reads as it did when the draft was made, so the draft is used, not refused.
    response = use(api, conversation, row)
    assert response.status_code == 200, response.text
    assert titled(the_week(api)["sessions"])["reason"] == {"case": "fill", "sentence": REASON}


# --- the week made from a draft holds the ride the draft showed ------------------------------


def test_the_week_generated_from_a_drafted_brief_holds_the_ride_the_draft_showed(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    row = drafting.brief(conversation, OTHER_DRAFT)
    drafted = titled(
        json.loads(drafting.result(PROPOSE_BRIEF.name, OTHER_DRAFT).content)["week"]["sessions"]
    )

    response = from_the_card(api, conversation, row)

    assert response.status_code == 200, response.text
    week = the_week(api)
    stored = titled(week["sessions"])
    assert (stored["day"], stored["start"], stored["seconds"], stored["load"]) == (
        drafted["day"],
        drafted["start"],
        drafted["length_seconds"],
        drafted["load"],
    )
    assert (stored["sport"], stored["environment"], stored["key"], stored["level"]) == (
        drafted["sport"],
        drafted["environment"],
        drafted["key"],
        drafted["level"],
    )
    # Every session of the week, not the ride alone, is the draft's.
    shown = json.loads(drafting.result(PROPOSE_BRIEF.name, OTHER_DRAFT).content)
    assert shown["same_as_planned"] is True
    assert week["benchmark_left_out"] is None
    assert newest_copy(engine)["benchmark"] == copy_of()


def test_a_draft_of_sessions_used_on_a_week_not_planned_makes_the_week_with_the_ride(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, drafts.A_DRAFT)
    shown = json.loads(drafting.result(PROPOSE_SESSIONS.name, drafts.A_DRAFT).content)["draft"]

    response = use(api, conversation, row)

    # Generate made the week the draft was read on, the ride in it, so the draft is not
    # refused as of a week that changed.
    assert response.status_code == 200, response.text
    week = the_week(api)
    assert [(one["day"], one["start"], one["title"], one["load"]) for one in week["sessions"]] == [
        (one["day"], one["start"], one["title"], one["load"]) for one in shown["sessions"]
    ]
    assert titled(week["sessions"])["origin"] == "engine"
    assert newest_copy(engine)["benchmark"] == copy_of()
    # The week holds its ride: nothing is said of one left out.
    assert week["benchmark_left_out"] is None


# --- a week with no room: no tool says it ----------------------------------------------------


def test_a_draft_of_a_week_with_no_room_for_the_ride_says_nothing_of_it(
    drafting: Drafting, engine: Engine, athlete_id: uuid.UUID
) -> None:
    with Session(engine) as session, session.begin():
        no_room(session, session.get_one(Athlete, athlete_id))

    for name, draft in (
        (PROPOSE_BRIEF.name, OTHER_DRAFT),
        (PROPOSE_SESSIONS.name, drafts.sessions_draft(add=[drafts.a_session(start="06:00")])),
    ):
        content = drafting.result(name, draft).content

        assert TITLE not in content, name
        assert "benchmark" not in content, name
        assert benchmarks.LEFT_OUT not in content, name


# --- the one case in which a draft and its week differ ---------------------------------------


def test_only_another_benchmarks_file_installed_makes_a_draft_and_its_week_differ(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    """The coach's tools read the file that ships and the route the application's. They are
    one file wherever the application runs; here a test installs another, whose ride her
    series was not started on, and the week generated from the draft holds no ride."""
    api.app.state.benchmarks = another_ride()  # type: ignore[attr-defined]
    conversation = drafting.conversation()
    row = drafting.brief(conversation, OTHER_DRAFT)
    drafted = json.loads(drafting.result(PROPOSE_BRIEF.name, OTHER_DRAFT).content)
    assert titled(drafted["week"]["sessions"])

    response = from_the_card(api, conversation, row)

    assert response.status_code == 200, response.text
    week = the_week(api)
    assert [one for one in week["sessions"] if one["title"] == TITLE] == []
    assert "benchmark" not in newest_copy(engine)
    assert week["benchmark_left_out"] is None
