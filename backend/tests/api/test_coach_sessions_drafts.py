"""The coach's drafts of a week's sessions in its conversation, their standing beside the
drafts of a brief, and the route that uses one (spec 15, 16; step C4 of the coach).

The conversations are written with the chat store, as the coach's other route tests write
them, and each draft's result is the tool's own, run as the loop runs it on the reference
cyclist of the plan's route tests: noon on Wednesday 13 January 2027 in São Paulo, when
Generate makes the week of Monday the 18th. No model is asked. Every athlete,
conversation, session and reason is made up.
"""

import json
import uuid
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.coach import NEWER_DRAFT, NO_SUCH_DRAFT, SENT_BY_TOOL, sent_to_provider
from app.chat import store
from app.chat.contract import Message, Text, ToolCall, ToolResult, Usage
from app.chat.drafts import sessions_drafts_of
from app.chat.tool import ToolContext, ToolRefusal
from app.chat.tools import TOOLS
from app.chat.tools.propose_brief import PROPOSE_BRIEF
from app.chat.tools.propose_sessions import PROPOSE_SESSIONS, UNMADE
from app.db.models import Activity, Athlete, Plan, PlanChange
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.store import COACH, WEEK_CHANGED
from app.main import create_app
from app.methodology.loader import Installed
from app.planner import written
from tests.api.coach_made_up import a_conversation
from tests.api.test_plan import MONDAY, NOW, Clock, a_ready_athlete, a_threshold, synced, weeks_of
from tests.api.test_week_marks import one_of, preview_and_apply
from tests.chat.standin import MODEL
from tests.chat.tools.world import every_row
from tests.conftest import TEST_PASSWORD, make_settings
from tests.planner import reference
from tests.planner.test_store import lock_one
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

CONVERSATIONS = "/api/v1/coach/conversations"
GENERATE = "/api/v1/plan/generate"
WHY = "One steady ride added early, as the athlete asked."
OTHER_WHY = "A different steady ride, later in the day."
# Tuesday the 19th, 12:00 in São Paulo.
TUESDAY_NOW = datetime(2027, 1, 19, 15, 0, tzinfo=UTC)
# Monday 1 February, 12:00 in São Paulo: the week of the 18th is over.
FEBRUARY_NOW = datetime(2027, 2, 1, 15, 0, tzinfo=UTC)

USAGE = Usage(input_tokens=10, output_tokens=5, cache_read_tokens=0, cache_write_tokens=0)


def a_step(**changes: Any) -> dict[str, Any]:
    return {
        "kind": "work",
        "seconds": 3600,
        "metres": None,
        "anchor": "ftp",
        "range": [0.6, 0.7],
        "power_equivalent": None,
        **changes,
    }


def a_session(**changes: Any) -> dict[str, Any]:
    return {
        "day": "2027-01-19",
        "start": "05:00",
        "sport": "bike",
        "environment": "trainer",
        "title": "Made-up steady ride",
        "purpose": "A made-up purpose: steady aerobic time.",
        "long": False,
        "steps": [a_step()],
        **changes,
    }


def sessions_draft(**changes: Any) -> dict[str, Any]:
    return {"remove_all": False, "remove": [], "add": [a_session()], "why": WHY, **changes}


A_DRAFT = sessions_draft()
OTHER_DRAFT = sessions_draft(add=[a_session(start="04:00")], why=OTHER_WHY)
# A brief the week takes: one key session at its second level.
A_BRIEF: dict[str, Any] = {
    "load": None,
    "split": None,
    "bricks": None,
    "days": None,
    "keys": [{"template": "bike_long_intervals", "level": 1}],
    "long": None,
    "why": "A lighter week before a made-up trip, with the long intervals kept.",
}


# --- the application and the rows ---------------------------------------------------------


@pytest.fixture
def clock() -> Clock:
    return Clock(NOW)


@pytest.fixture
def installed() -> Installed:
    return Installed([reference.polarized()])


@pytest.fixture
def anonymous(migrated_database: str, clock: Clock, installed: Installed) -> Iterator[TestClient]:
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
    app.state.methodologies = installed
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    # The first request brings the accounts into their table (spec 5.6), so that a test
    # that counts what a route writes does not count them.
    assert anonymous.get(CONVERSATIONS).is_success
    return anonymous


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return a_ready_athlete(session).id


class Drafting:
    """Turns of a conversation, each with the drafts of one answer, each result the tool's
    own run as the loop runs it."""

    def __init__(
        self, engine: Engine, installed: Installed, athlete_id: uuid.UUID, clock: Clock
    ) -> None:
        self.engine = engine
        self.installed = installed
        self.athlete_id = athlete_id
        self.clock = clock

    def conversation(self) -> uuid.UUID:
        return a_conversation(self.engine, self.athlete_id, started_at=self.clock.now)

    def result(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        tool = TOOLS[name]
        validated = tool.arguments.model_validate_json(json.dumps(arguments), strict=True)
        try:
            with Session(self.engine) as session:
                context = ToolContext(
                    session=session,
                    athlete_id=self.athlete_id,
                    now=self.clock.now,
                    methodologies=self.installed,
                    threshold_tests=shipped_threshold_tests(),
                )
                content = tool.run(context, validated).model_dump_json()
        except ToolRefusal as refused:
            return ToolResult("unset", json.dumps({"error": refused.sentence}), is_error=True)
        return ToolResult("unset", content, is_error=False)

    def turn(
        self,
        conversation_id: uuid.UUID,
        calls: Sequence[tuple[str, dict[str, Any], ToolResult | None]],
    ) -> list[uuid.UUID]:
        """Store a turn as the loop stores one; the rows of its results, in order."""
        now = self.clock.now
        with Session(self.engine) as session, session.begin():
            user = store.append_message(
                session,
                conversation_id,
                Message(role="user", parts=(Text("Write next week's sessions."),)),
                now=now,
                client_id=str(uuid.uuid4()),
            )
            store.name_conversation(session, conversation_id, "Write next week's sessions.")
            ids = [f"call-{place}" for place in range(len(calls))]
            store.append_message(
                session,
                conversation_id,
                Message(
                    role="assistant",
                    parts=(
                        Text("Let me write them."),
                        *(
                            ToolCall(one, name, arguments)
                            for one, (name, arguments, _) in zip(ids, calls, strict=True)
                        ),
                    ),
                    stop_reason="tool_use",
                    model=MODEL,
                ),
                now=now,
                usage=USAGE,
            )
            results = []
            for one, (name, arguments, given) in zip(ids, calls, strict=True):
                result = given if given is not None else self.result(name, arguments)
                results.append(
                    store.append_message(
                        session,
                        conversation_id,
                        Message(
                            role="tool",
                            parts=(ToolResult(one, result.content, is_error=result.is_error),),
                        ),
                        now=now,
                    ).id
                )
            store.append_message(
                session,
                conversation_id,
                Message(role="assistant", parts=(Text("Done."),), stop_reason="end", model=MODEL),
                now=now,
                usage=USAGE,
                unsupported_numbers=[],
            )
            store.end_turn(session, user.id, "end", now=now)
        return results

    def sessions(self, conversation_id: uuid.UUID, arguments: dict[str, Any]) -> uuid.UUID:
        (row,) = self.turn(conversation_id, [(PROPOSE_SESSIONS.name, arguments, None)])
        return row

    def brief(self, conversation_id: uuid.UUID, arguments: dict[str, Any]) -> uuid.UUID:
        (row,) = self.turn(conversation_id, [(PROPOSE_BRIEF.name, arguments, None)])
        return row


@pytest.fixture
def drafting(engine: Engine, installed: Installed, athlete_id: uuid.UUID, clock: Clock) -> Drafting:
    return Drafting(engine, installed, athlete_id, clock)


def shown(api: TestClient, conversation_id: uuid.UUID) -> dict[str, Any]:
    response = api.get(f"{CONVERSATIONS}/{conversation_id}")
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def every_draft(api: TestClient, conversation_id: uuid.UUID) -> list[tuple[str, str, str]]:
    """Each draft shown, of either kind, in the order shown: its kind, id and standing."""
    found: list[tuple[str, str, str]] = []
    for message in shown(api, conversation_id)["messages"]:
        found.extend(("brief", one["id"], one["standing"]) for one in message["drafts"])
        found.extend(("sessions", one["id"], one["standing"]) for one in message["sessions_drafts"])
    return found


def standing_of(api: TestClient, conversation_id: uuid.UUID, draft_id: uuid.UUID) -> str:
    (standing,) = [one for _, row, one in every_draft(api, conversation_id) if row == str(draft_id)]
    return standing


def use_url(conversation_id: uuid.UUID, draft_id: uuid.UUID) -> str:
    return f"{CONVERSATIONS}/{conversation_id}/sessions-drafts/{draft_id}/use"


def use(api: TestClient, conversation_id: uuid.UUID, draft_id: uuid.UUID) -> Any:
    return api.post(use_url(conversation_id, draft_id))


def refused(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["detail"]


def the_week(api: TestClient) -> dict[str, Any]:
    (week,) = weeks_of(api, "2027-01-18", "2027-01-24")
    return week


def changes(engine: Engine) -> list[PlanChange]:
    with Session(engine) as session:
        return list(session.scalars(select(PlanChange).order_by(PlanChange.made_at)))


def plan_count(engine: Engine) -> int:
    return len(every_row(engine)["plan"])


def generated(api: TestClient) -> None:
    response = api.post(GENERATE, json={"week_start": MONDAY.isoformat()})
    assert response.status_code == 200, response.text


# --- what a conversation shows ------------------------------------------------------------


def test_a_draft_of_sessions_is_offered_on_the_last_reply_with_the_tools_own_week(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)
    stored = json.loads(drafting.result(PROPOSE_SESSIONS.name, A_DRAFT).content)
    draft = stored["draft"]

    athlete, asked, reply = shown(api, conversation)["messages"]

    assert (athlete["sessions_drafts"], asked["sessions_drafts"]) == ([], [])
    assert asked["tools"] == [PROPOSE_SESSIONS.label]
    assert reply["drafts"] == []
    assert reply["sessions_drafts"] == [
        {
            "id": str(row),
            "week_start": "2027-01-18",
            "week_end": "2027-01-24",
            "standing": "offered",
            "under_way": False,
            "why": WHY,
            "removed": draft["removed"],
            "sessions": draft["sessions"],
            "warnings": draft["warnings"],
            "target_load": draft["target_load"],
            "load": draft["load"],
            "planned_seconds": draft["planned_seconds"],
            "by_sport": draft["by_sport"],
        }
    ]
    # What the draft read is the server's alone.
    assert draft["read"].startswith(UNMADE)
    assert draft["read"] not in json.dumps(reply)


def test_one_ordering_of_both_kinds_only_the_newest_draft_is_offered(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    first_brief = drafting.brief(conversation, A_BRIEF)
    first_sessions = drafting.sessions(conversation, A_DRAFT)
    second_brief = drafting.brief(conversation, A_BRIEF)

    assert every_draft(api, conversation) == [
        ("brief", str(first_brief), "replaced"),
        ("sessions", str(first_sessions), "replaced"),
        ("brief", str(second_brief), "offered"),
    ]
    assert refused(use(api, conversation, first_sessions)) == (409, NEWER_DRAFT)

    second_sessions = drafting.sessions(conversation, OTHER_DRAFT)

    assert every_draft(api, conversation) == [
        ("brief", str(first_brief), "replaced"),
        ("sessions", str(first_sessions), "replaced"),
        ("brief", str(second_brief), "replaced"),
        ("sessions", str(second_sessions), "offered"),
    ]
    generate = api.post(f"{CONVERSATIONS}/{conversation}/drafts/{second_brief}/generate", json={})
    assert refused(generate) == (409, NEWER_DRAFT)


def test_two_drafts_in_one_answer_show_in_the_order_made(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    brief_row, sessions_row = drafting.turn(
        conversation,
        [(PROPOSE_BRIEF.name, A_BRIEF, None), (PROPOSE_SESSIONS.name, A_DRAFT, None)],
    )

    *_, reply = shown(api, conversation)["messages"]

    assert [one["standing"] for one in reply["drafts"]] == ["replaced"]
    assert [(one["id"], one["standing"]) for one in reply["sessions_drafts"]] == [
        (str(sessions_row), "offered")
    ]
    assert reply["drafts"][0]["id"] == str(brief_row)


def test_a_draft_of_a_week_that_is_over_is_past(
    api: TestClient, drafting: Drafting, clock: Clock
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)
    clock.now = FEBRUARY_NOW

    assert standing_of(api, conversation, row) == "past"
    (shown_draft,) = shown(api, conversation)["messages"][-1]["sessions_drafts"]
    assert shown_draft["under_way"] is False


def test_a_refused_try_or_an_error_or_an_unreadable_row_is_no_draft(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    refused_try = drafting.result(PROPOSE_SESSIONS.name, sessions_draft(add=[]))
    assert json.loads(refused_try.content)["draft"] is None
    good = drafting.result(PROPOSE_SESSIONS.name, A_DRAFT)
    content = json.loads(good.content)
    rows = [
        *drafting.turn(
            conversation, [(PROPOSE_SESSIONS.name, sessions_draft(add=[]), refused_try)]
        ),
        *drafting.turn(
            conversation,
            [
                (
                    PROPOSE_SESSIONS.name,
                    A_DRAFT,
                    ToolResult("x", json.dumps({**content, "mood": "fine"}), is_error=False),
                )
            ],
        ),
        *drafting.turn(
            conversation,
            [(PROPOSE_SESSIONS.name, A_DRAFT, ToolResult("x", good.content, is_error=True))],
        ),
        # Arguments whose session the planner cannot read.
        *drafting.turn(
            conversation,
            [(PROPOSE_SESSIONS.name, sessions_draft(add=[a_session(title="")]), good)],
        ),
        *drafting.turn(conversation, [(PROPOSE_SESSIONS.name, {**A_DRAFT, "mood": "x"}, good)]),
    ]

    assert every_draft(api, conversation) == []
    for row in rows:
        assert refused(use(api, conversation, row)) == (404, NO_SUCH_DRAFT)
    with Session(engine) as session:
        athlete_id = session.scalars(select(Plan.athlete_id)).first()
        assert athlete_id is None


def test_a_stored_draft_is_found_with_its_turn_and_the_editors_command(
    drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)
    with Session(engine) as session:
        messages = store.read_conversation(session, drafting.athlete_id, conversation).messages

    (found,) = sessions_drafts_of(messages)

    assert found.id == row
    assert found.turn == messages[0].id
    assert found.result.why == WHY
    assert found.command.remove == ()
    assert found.command.remove_all is False
    assert found.command.add == (written.parse_session(a_session()),)


def test_a_call_stored_before_the_week_was_an_argument_is_still_a_draft_of_the_week_generate_makes(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    # Stored as the tool's calls were before `week` was one of its arguments (R141).
    assert "week" not in A_DRAFT
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)
    with Session(engine) as session:
        messages = store.read_conversation(session, drafting.athlete_id, conversation).messages
    assert "week" not in next(call.arguments for one in messages for call in one.message.tool_calls)

    (found,) = sessions_drafts_of(messages)

    assert found.id == row
    assert found.arguments.week == "generate"
    assert found.result.week_start == MONDAY
    assert standing_of(api, conversation, row) == "offered"
    assert use(api, conversation, row).status_code == 200


# --- using a draft ----------------------------------------------------------------------------


def test_a_draft_on_a_week_not_planned_generates_it_and_writes_the_coachs_session(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)
    shown_draft = json.loads(drafting.result(PROPOSE_SESSIONS.name, A_DRAFT).content)["draft"]

    response = use(api, conversation, row)

    assert response.status_code == 200, response.text
    assert response.json() == api.get("/api/v1/plan").json()
    assert plan_count(engine) == 1
    (change,) = changes(engine)
    assert (change.actor, change.drafted_by, change.why) == ("athlete", COACH, WHY)
    week = the_week(api)
    # The week stands as the draft showed it: the same sessions, now each with an id.
    assert [
        (one["day"], one["start"], one["title"], one["load"], one["written"])
        for one in week["sessions"]
    ] == [
        (one["day"], one["start"], one["title"], one["load"], one["written"])
        for one in shown_draft["sessions"]
    ]
    (coach,) = [one for one in week["sessions"] if one["written"]]
    assert coach["origin"] == "coach"
    assert week["load"] == shown_draft["load"]
    assert [(one["sentence"], one["day"]) for one in week["warnings"]] == [
        (one["sentence"], one["day"]) for one in shown_draft["warnings"]
    ]
    assert standing_of(api, conversation, row) == "used"


def test_the_route_sent_twice_stores_one_change_and_answers_the_same(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)

    first = use(api, conversation, row)
    rows = every_row(engine)
    second = use(api, conversation, row)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert every_row(engine) == rows
    assert len(changes(engine)) == 1


def test_a_draft_on_a_planned_week_removes_by_id_and_adds_the_coachs_session(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    before = the_week(api)["sessions"]
    gone = before[0]
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, sessions_draft(remove=[gone["id"]]))

    assert standing_of(api, conversation, row) == "offered"
    response = use(api, conversation, row)

    assert response.status_code == 200, response.text
    after = the_week(api)["sessions"]
    assert gone["id"] not in [one["id"] for one in after]
    assert {one["id"] for one in after if not one["written"]} == {one["id"] for one in before[1:]}
    (coach,) = [one for one in after if one["written"]]
    assert (coach["day"], coach["start"], coach["origin"]) == ("2027-01-19", "05:00", "coach")
    assert standing_of(api, conversation, row) == "used"
    # Changed by hand after it, the draft is no longer what the week's newest change is.
    preview_and_apply(api, [one_of("skip_session", uuid.UUID(coach["id"]))])
    assert standing_of(api, conversation, row) == "past"


def test_a_week_changed_since_the_draft_is_past_and_refused_writing_nothing(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    first = the_week(api)["sessions"][0]["id"]
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)
    preview_and_apply(api, [one_of("skip_session", uuid.UUID(first))])
    rows = every_row(engine)

    assert standing_of(api, conversation, row) == "past"
    assert refused(use(api, conversation, row)) == (409, WEEK_CHANGED.removesuffix("."))
    assert every_row(engine) == rows


def test_a_draft_on_a_week_not_planned_then_generated_from_planning_is_past_and_refused(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)
    generated(api)
    rows = every_row(engine)

    assert standing_of(api, conversation, row) == "past"
    assert refused(use(api, conversation, row)) == (409, WEEK_CHANGED.removesuffix("."))
    assert every_row(engine) == rows


def test_a_draft_whose_week_generate_now_makes_otherwise_is_refused_and_nothing_is_stored(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)
    # A new FTP in force from today: Generate's week has other targets and loads now.
    with Session(engine) as session, session.begin():
        a_threshold(session, drafting.athlete_id, "ftp", 270.0, date(2027, 1, 13))
    rows = every_row(engine)

    # Offered as far as a read can tell; the route makes the week and finds it otherwise.
    assert standing_of(api, conversation, row) == "offered"
    assert refused(use(api, conversation, row)) == (409, WEEK_CHANGED.removesuffix("."))
    assert every_row(engine) == rows


def test_a_draft_the_editor_refuses_now_is_its_422_with_the_drafts_sentence(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    generated(api)
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, sessions_draft(add=[a_session(day="2027-01-18")]))
    clock.now = TUESDAY_NOW
    rows = every_row(engine)

    assert standing_of(api, conversation, row) == "offered"
    assert refused(use(api, conversation, row)) == (
        422,
        written.SENTENCES["past_day"].removesuffix("."),
    )
    assert every_row(engine) == rows


def test_what_is_not_a_draft_of_sessions_of_the_conversation_is_not_found(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    other = drafting.conversation()
    brief = drafting.brief(conversation, A_BRIEF)
    row = drafting.sessions(other, A_DRAFT)

    assert refused(use(api, conversation, brief)) == (404, NO_SUCH_DRAFT)
    assert refused(use(api, conversation, row)) == (404, NO_SUCH_DRAFT)
    assert refused(use(api, conversation, uuid.uuid7())) == (404, NO_SUCH_DRAFT)
    assert use(api, uuid.uuid7(), row).status_code == 404


def test_the_route_needs_a_login(anonymous: TestClient, drafting: Drafting) -> None:
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, A_DRAFT)

    assert use(anonymous, conversation, row).status_code == 401


# --- the fields of a session the coach wrote, on every answer -------------------------------


def test_every_answer_says_the_session_is_the_coachs_and_its_page_its_purpose(
    api: TestClient, drafting: Drafting, engine: Engine, installed: Installed
) -> None:
    conversation = drafting.conversation()
    assert use(api, conversation, drafting.sessions(conversation, A_DRAFT)).status_code == 200
    (coach,) = [one for one in the_week(api)["sessions"] if one["written"]]
    others = [one for one in the_week(api)["sessions"] if not one["written"]]
    assert others

    page = api.get(f"/api/v1/plan/sessions/{coach['id']}").json()
    assert (page["written"], page["purpose"], page["origin"]) == (
        True,
        "A made-up purpose: steady aerobic time.",
        "coach",
    )
    other_page = api.get(f"/api/v1/plan/sessions/{others[0]['id']}").json()
    assert (other_page["written"], other_page["purpose"]) == (False, None)

    calendar = api.get("/api/v1/calendar", params={"from": "2027-01-19", "to": "2027-01-19"})
    assert calendar.status_code == 200, calendar.text
    planned = [
        one
        for week in calendar.json()["weeks"]
        for day in week["days"]
        for one in day["planned"]
        if one["id"] == coach["id"]
    ]
    assert [(one["written"], one["origin"]) for one in planned] == [(True, "coach")]

    preview = api.post(
        "/api/v1/commands/preview",
        json={
            "week_start": "2027-01-18",
            "commands": [one_of("lock_session", uuid.UUID(coach["id"]))],
        },
    )
    assert preview.status_code == 200, preview.text
    for side in ("before", "after"):
        (one,) = [x for x in preview.json()[side]["sessions"] if x["id"] == coach["id"]]
        assert one["written"] is True

    week = drafting.result("get_week", {"day": "2027-01-19"})
    (item,) = [
        one
        for day in json.loads(week.content)["days"]
        for one in day["planned"]
        if one["id"] == coach["id"]
    ]
    assert (item["written"], item["origin"]) == (True, "coach")
    session = json.loads(
        drafting.result("get_planned_session", {"session_id": coach["id"]}).content
    )
    assert (session["written"], session["purpose"]) == (
        True,
        "A made-up purpose: steady aerobic time.",
    )
    with Session(engine) as db:
        row = db.get_one(PlannedSessionRow, uuid.UUID(coach["id"]))
        assert (row.template_id, row.origin) == (None, "coach")


def test_the_edit_options_of_a_session_the_coach_wrote_take_neither_resize_nor_level(
    api: TestClient, drafting: Drafting
) -> None:
    conversation = drafting.conversation()
    assert use(api, conversation, drafting.sessions(conversation, A_DRAFT)).status_code == 200
    (coach,) = [one for one in the_week(api)["sessions"] if one["written"]]

    response = api.get("/api/v1/commands/options", params={"week_start": "2027-01-18"})

    assert response.status_code == 200, response.text
    (options,) = [one for one in response.json()["sessions"] if one["id"] == coach["id"]]
    assert "resize_session" not in options["takes"]
    assert "change_level" not in options["takes"]
    assert (options["lengths"], options["levels"]) == (None, None)
    # What the editor still offers on it.
    assert "move_session" in options["takes"]


def test_what_is_sent_names_the_new_tool_and_fields() -> None:
    assert "propose_sessions" in SENT_BY_TOOL
    assert SENT_BY_TOOL["propose_sessions"] in sent_to_provider()
    assert "whether the coach wrote it" in SENT_BY_TOOL["get_week"]
    assert "the purpose it gave" in SENT_BY_TOOL["get_planned_session"]


# --- a draft of the week under way -----------------------------------------------------------

# Noon on Wednesday the 20th in São Paulo: the week of the 18th, generated the week before, is
# under way.
WEDNESDAY_NOW = datetime(2027, 1, 20, 15, 0, tzinfo=UTC)
WEDNESDAY = "2027-01-20"
# What a session of the week is compared by, before a draft is used and after.
KEPT = ("id", "day", "start", "title", "load", "locked", "origin", "written")


def as_kept(sessions: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    return [tuple(one[key] for key in KEPT) for one in sessions]


def under_way_draft(
    engine: Engine, api: TestClient, drafting: Drafting, clock: Clock
) -> tuple[Any, ...]:
    """The week of the 18th generated on the 13th with a ride of the coach's on Thursday,
    Saturday and Sunday, its first session (the methodology's, on Tuesday) locked, then
    Wednesday the 20th: the draft takes away the first session from today on and adds a
    ride on Friday. The week's sessions before, the one taken away and the draft's
    arguments."""
    generated(api)
    earlier = drafting.conversation()
    rides = [
        a_session(day=day, start="06:00", title=f"Made-up ride, day {day[-2:]}")
        for day in ("2027-01-21", "2027-01-23", "2027-01-24")
    ]
    made = drafting.sessions(earlier, sessions_draft(add=rides))
    assert use(api, earlier, made).status_code == 200
    with Session(engine) as session:
        plan_id = session.scalars(select(Plan.id)).one()
    lock_one(engine, plan_id)
    clock.now = WEDNESDAY_NOW
    with Session(engine) as session, session.begin():
        athlete_id = session.scalars(select(Plan.athlete_id)).one()
        synced(session, athlete_id, WEDNESDAY_NOW)
    before = the_week(api)["sessions"]
    gone = next(one for one in before if one["day"] >= WEDNESDAY and not one["locked"])
    arguments = sessions_draft(
        week="under_way", remove=[gone["id"]], add=[a_session(day="2027-01-22", start="05:00")]
    )
    return before, gone, arguments


def test_a_draft_of_the_week_under_way_is_offered_and_said_under_way(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    _, gone, arguments = under_way_draft(engine, api, drafting, clock)
    conversation = drafting.conversation()

    row = drafting.sessions(conversation, arguments)

    (shown_draft,) = shown(api, conversation)["messages"][-1]["sessions_drafts"]
    assert shown_draft["id"] == str(row)
    assert (shown_draft["week_start"], shown_draft["week_end"]) == ("2027-01-18", "2027-01-24")
    assert (shown_draft["standing"], shown_draft["under_way"]) == ("offered", True)
    assert [one["id"] for one in shown_draft["removed"]] == [gone["id"]]


def test_a_draft_of_the_week_under_way_is_used_and_the_days_that_passed_stay(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    before, gone, arguments = under_way_draft(engine, api, drafting, clock)
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, arguments)

    response = use(api, conversation, row)

    assert response.status_code == 200, response.text
    after = the_week(api)["sessions"]
    # The days before today and the locked session as they were.
    assert as_kept([one for one in after if one["day"] < WEDNESDAY]) == as_kept(
        [one for one in before if one["day"] < WEDNESDAY]
    )
    assert any(one["locked"] for one in before)
    assert as_kept([one for one in after if one["locked"]]) == as_kept(
        [one for one in before if one["locked"]]
    )
    # The one taken away is gone, every other stays, and the coach's is added.
    assert gone["id"] not in [one["id"] for one in after]
    assert {one["id"] for one in after} == {
        one["id"] for one in before if one["id"] != gone["id"]
    } | {coach["id"] for coach in after if coach["day"] == "2027-01-22"}
    (coach,) = [one for one in after if one["day"] == "2027-01-22"]
    assert (coach["start"], coach["origin"], coach["written"]) == ("05:00", "coach", True)
    *_, change = changes(engine)
    assert change.drafted_by == COACH
    assert standing_of(api, conversation, row) == "used"


def test_a_draft_of_the_week_under_way_is_past_when_the_week_changes_under_it(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    before, gone, arguments = under_way_draft(engine, api, drafting, clock)
    conversation = drafting.conversation()
    row = drafting.sessions(conversation, arguments)
    other = next(
        one
        for one in before
        if one["day"] >= WEDNESDAY and not one["locked"] and one["id"] != gone["id"]
    )
    preview_and_apply(api, [one_of("skip_session", uuid.UUID(other["id"]))])
    rows = every_row(engine)

    (shown_draft,) = shown(api, conversation)["messages"][-1]["sessions_drafts"]
    assert (shown_draft["standing"], shown_draft["under_way"]) == ("past", True)
    assert refused(use(api, conversation, row)) == (409, WEEK_CHANGED.removesuffix("."))
    assert every_row(engine) == rows


# --- a session already trained (step 2 of stage 4, R265) -----------------------------------


def a_ride_for(engine: Engine, athlete_id: uuid.UUID, planned: dict[str, Any]) -> None:
    """A made-up ride that carries out the planned session `planned`: its sport, day and
    start on the athlete's clock, an hour long."""
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        local = datetime.combine(
            date.fromisoformat(planned["day"]), time.fromisoformat(planned["start"])
        ).replace(tzinfo=ZoneInfo(athlete.timezone))
        session.add(
            Activity(
                athlete_id=athlete_id,
                intervals_id="i900001",
                start_time=local.astimezone(UTC),
                local_date=local.date(),
                sport=planned["sport"],
                type="VirtualRide",
                moving_seconds=3600,
                intervals_load=50,
                raw={},
            )
        )


def test_a_draft_made_before_the_ride_and_used_after_it_is_refused(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    generated(api)
    gone = the_week(api)["sessions"][0]
    conversation = drafting.conversation()
    arguments = sessions_draft(remove=[gone["id"]], add=[])
    row = drafting.sessions(conversation, arguments)
    # The session's day comes, and the athlete rides it.
    clock.now = datetime.combine(date.fromisoformat(gone["day"]), time(15), tzinfo=UTC)
    a_ride_for(engine, drafting.athlete_id, gone)
    rows = every_row(engine)

    assert standing_of(api, conversation, row) == "offered"
    assert refused(use(api, conversation, row)) == (
        422,
        written.SENTENCES["trained_session"].removesuffix("."),
    )
    assert every_row(engine) == rows
    # The same draft asked again, now of the week under way, is refused in the tool's result
    # with the case's fixed sentence: the coach is told in words why (the prompt does not
    # name the case yet).
    answered = drafting.result(PROPOSE_SESSIONS.name, {**arguments, "week": "under_way"})
    assert not answered.is_error, answered.content
    result = json.loads(answered.content)
    assert result["refused"] == {
        "case": "trained_session",
        "sentence": "A session to remove was already trained.",
        "where": "remove[0]",
    }
    assert result["draft"] is None
