"""The coach's drafts of a change through the editor's commands in its conversation, their
standing beside the drafts of a brief and of sessions, and the route that applies one (spec
15, 16; step 9 of stage 4, "the coach asks the editor").

Written as the drafts of sessions are tested (`tests/api/test_coach_sessions_drafts.py`),
on the same reference cyclist: noon on Wednesday 13 January 2027 in São Paulo, the week of
Monday the 18th generated first. Each draft's result is the tool's own, run as the loop
runs it. No model is asked. Every athlete, conversation, session and reason is made up.
"""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.coach import NEWER_DRAFT, NO_SUCH_DRAFT, SENT_BY_TOOL, sent_to_provider
from app.chat import store
from app.chat.contract import TextPiece, ToolCall, ToolCallReady, ToolResult
from app.chat.drafts import changes_drafts_of
from app.chat.tools import TOOLS
from app.chat.tools.propose_changes import PROPOSE_CHANGES, TRAINED
from app.db.models import Plan, PlannedSession
from app.editing.commands import SENTENCES, MoveSession
from app.editing.store import COACH, FILE_CHANGED, WEEK_CHANGED
from app.main import create_app
from app.methodology.loader import Installed
from app.words.languages import LANGUAGES
from app.words.wording import in_language
from tests.api.coach_made_up import CONNECTED, join_turns, messages_url, provide
from tests.api.test_coach_sessions_drafts import (
    A_BRIEF,
    A_DRAFT,
    CONVERSATIONS,
    FEBRUARY_NOW,
    Drafting,
    a_ride_for,
    anonymous,
    api,
    athlete_id,
    changes,
    clock,
    drafting,
    generated,
    installed,
    refused,
    shown,
    the_week,
)
from tests.api.test_plan import Clock
from tests.api.test_week_marks import one_of, preview_and_apply
from tests.chat.standin import end
from tests.chat.tools.world import every_row
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

__all__ = ["anonymous", "api", "athlete_id", "clock", "drafting", "installed"]

MONDAY = "2027-01-18"
WHY = "The easy ride moves to the free evening, as the athlete asked."
OTHER_WHY = "The easy ride moves to the morning instead."
PREVIEW = "/api/v1/commands/preview"


# --- the commands, from the week as the editor offers it ---------------------------------------


def options(api: TestClient) -> dict[str, Any]:
    response = api.get("/api/v1/commands/options", params={"week_start": MONDAY})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def taking(api: TestClient, command: str) -> list[dict[str, Any]]:
    """The sessions of the week that take `command` now, as the editor offers them."""
    return [one for one in options(api)["sessions"] if command in one["takes"]]


def a_move(api: TestClient, day: str = "2027-01-24", start: str = "05:00") -> dict[str, Any]:
    session = taking(api, "move_session")[0]["id"]
    return {"type": "move_session", "session": session, "day": day, "start": start}


def a_swap(api: TestClient) -> dict[str, Any]:
    week = {one["id"]: one for one in the_week(api)["sessions"]}
    takes = [one["id"] for one in taking(api, "swap_sessions")]
    first = takes[0]
    other = next(one for one in takes if week[one]["day"] != week[first]["day"])
    return {"type": "swap_sessions", "one": first, "other": other}


def a_resize(api: TestClient) -> dict[str, Any]:
    week = {one["id"]: one for one in the_week(api)["sessions"]}
    one = taking(api, "resize_session")[0]
    seconds = next(each for each in one["lengths"] if each != week[one["id"]]["seconds"])
    return {"type": "resize_session", "session": one["id"], "seconds": seconds}


def an_add(api: TestClient) -> dict[str, Any]:
    template = next(one for one in options(api)["templates"] if not one["key"])
    return {
        "type": "add_session",
        "day": "2027-01-22",
        "start": "17:15",
        "template": template["id"],
        "level": None,
        "seconds": template["lengths"][0],
    }


def a_skip(api: TestClient) -> dict[str, Any]:
    return one_of("skip_session", uuid.UUID(taking(api, "skip_session")[-1]["id"]))


FULLER_DAYS = ("2027-01-20", "2027-01-21", "2027-01-23", "2027-01-24", "2027-01-18")


def fuller(api: TestClient, count: int) -> None:
    """The generated week, which holds one key ride, with `count` easy rides added by hand
    through the editor (at most two a day), so a swap and a resize have sessions to name."""
    commands = [
        {
            "type": "add_session",
            "day": FULLER_DAYS[place % len(FULLER_DAYS)],
            "start": "06:00" if place < len(FULLER_DAYS) else "18:00",
            "template": "bike_endurance_trainer",
            "level": None,
            "seconds": 3600,
        }
        for place in range(count)
    ]
    preview_and_apply(api, commands)


def changes_draft(commands: list[dict[str, Any]], **changes: Any) -> dict[str, Any]:
    return {"week_start": MONDAY, "why": WHY, "commands": commands, **changes}


def answered(drafting: Drafting, arguments: dict[str, Any]) -> dict[str, Any]:
    result = drafting.result(PROPOSE_CHANGES.name, arguments)
    assert not result.is_error, result.content
    found: dict[str, Any] = json.loads(result.content)
    return found


def draft_of(drafting: Drafting, conversation: uuid.UUID, arguments: dict[str, Any]) -> uuid.UUID:
    (row,) = drafting.turn(conversation, [(PROPOSE_CHANGES.name, arguments, None)])
    return row


def changes_shown(api: TestClient, conversation: uuid.UUID) -> list[dict[str, Any]]:
    return [
        one for message in shown(api, conversation)["messages"] for one in message["changes_drafts"]
    ]


def every_draft(api: TestClient, conversation: uuid.UUID) -> list[tuple[str, str, str]]:
    """Each draft shown, of any kind, in the order shown: its kind, id and standing."""
    found: list[tuple[str, str, str]] = []
    for message in shown(api, conversation)["messages"]:
        for kind, field in (
            ("brief", "drafts"),
            ("sessions", "sessions_drafts"),
            ("changes", "changes_drafts"),
        ):
            found.extend((kind, one["id"], one["standing"]) for one in message[field])
    return found


def standing_of(api: TestClient, conversation: uuid.UUID, row: uuid.UUID) -> str:
    (standing,) = [one for _, each, one in every_draft(api, conversation) if each == str(row)]
    return standing


def use(api: TestClient, conversation: uuid.UUID, row: uuid.UUID) -> Any:
    return api.post(f"{CONVERSATIONS}/{conversation}/changes-drafts/{row}/use")


# --- the tool's preview is the route's ---------------------------------------------------------

KINDS = {
    "a move": lambda api: [a_move(api)],
    "a swap": lambda api: [a_swap(api)],
    "a resize": lambda api: [a_resize(api)],
    "an add": lambda api: [an_add(api)],
    "a skip": lambda api: [a_skip(api)],
    "two commands together": lambda api: [a_move(api), an_add(api)],
}


@pytest.mark.parametrize("kind", list(KINDS))
def test_the_tools_before_and_after_are_the_preview_routes_field_for_field(
    api: TestClient, drafting: Drafting, engine: Engine, kind: str
) -> None:
    generated(api)
    fuller(api, 3)
    commands = KINDS[kind](api)
    rows = every_row(engine)

    result = answered(drafting, changes_draft(commands))
    preview = api.post(PREVIEW, json={"week_start": MONDAY, "commands": commands})

    assert preview.status_code == 200, preview.text
    assert result["refused"] is None
    draft = result["draft"]
    assert draft["before"] == preview.json()["before"]
    assert draft["after"] == preview.json()["after"]
    assert (result["week_start"], result["week_end"], result["why"]) == (
        MONDAY,
        "2027-01-24",
        WHY,
    )
    # The tool stores nothing.
    assert every_row(engine) == rows


def test_the_result_on_a_full_week_and_its_size(api: TestClient, drafting: Drafting) -> None:
    # What a call costs the athlete: the reference week, its sessions before and after.
    # Eight sessions: the key ride and seven easy rides.
    generated(api)
    fuller(api, 7)
    content = drafting.result(PROPOSE_CHANGES.name, changes_draft([a_move(api)])).content

    assert len(json.loads(content)["draft"]["before"]["sessions"]) == 8
    # 10,537 characters when written (step 9 of stage 4).
    assert len(content) < 20_000, len(content)


def test_the_tool_refuses_in_its_result_with_fixed_sentences(
    api: TestClient, drafting: Drafting
) -> None:
    generated(api)
    move = a_move(api)

    def refusal(arguments: dict[str, Any]) -> str | None:
        found = answered(drafting, arguments)
        assert found["draft"] is None
        sentence: str | None = found["refused"]
        return sentence

    assert refusal(changes_draft([move], why="  ")) == "A draft needs its reason"
    assert refusal(changes_draft([move], why="Move it 2 days.")) == (
        "The reason holds no number. Write it in plain words; the draft's sessions show the numbers"
    )
    # A week not generated, as the editor refuses it.
    assert refusal(changes_draft([move], week_start="2027-01-25")) == (
        "That week has not been generated"
    )
    # The editor's own sentence of a command it refuses.
    assert (
        refusal(changes_draft([{**move, "session": str(uuid.uuid7())}]))
        == (SENTENCES["no_such_session"])
    )
    assert refusal(changes_draft([{**move, "day": "2027-01-11"}])) == SENTENCES["outside_the_week"]


def test_the_tool_refuses_a_session_already_trained_and_the_editor_by_hand_does_not(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    generated(api)
    ride = the_week(api)["sessions"][0]
    clock.now = datetime.combine(date.fromisoformat(ride["day"]), time(15), tzinfo=UTC)
    a_ride_for(engine, drafting.athlete_id, ride)
    later = "2027-01-24"

    found = answered(
        drafting,
        changes_draft(
            [{"type": "move_session", "session": ride["id"], "day": later, "start": "05:00"}]
        ),
    )

    assert (found["refused"], found["draft"]) == (TRAINED, None)
    assert TRAINED == "A session already trained is not changed by the coach"
    # By hand, the editor still moves it (ruling 4 binds the coach alone).
    preview = api.post(
        PREVIEW,
        json={
            "week_start": MONDAY,
            "commands": [
                {"type": "move_session", "session": ride["id"], "day": later, "start": "05:00"}
            ],
        },
    )
    assert preview.status_code == 200, preview.text


def test_the_tool_is_registered_last_runs_once_an_answer_and_says_what_leaves() -> None:
    assert list(TOOLS)[-1] == "propose_changes"
    assert TOOLS["propose_changes"] is PROPOSE_CHANGES
    assert PROPOSE_CHANGES.once_an_answer
    assert PROPOSE_CHANGES.label == "Proposed a change"
    assert SENT_BY_TOOL["propose_changes"] in sent_to_provider()
    # Twelve since step 10 of stage 4 added get_adaptation_report among the reads, thirteen
    # since step B2 of stage 5 added get_race_day.
    assert len(list(TOOLS)) == 13


# --- what a conversation shows ------------------------------------------------------------------


def test_a_draft_is_offered_on_the_last_reply_with_its_commands_and_the_tools_preview(
    api: TestClient, drafting: Drafting
) -> None:
    generated(api)
    commands = [a_move(api, "2027-01-22", "20:30"), an_add(api)]
    arguments = changes_draft(commands)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, arguments)
    draft = answered(drafting, arguments)["draft"]

    athlete, asked, reply = shown(api, conversation)["messages"]

    assert (athlete["changes_drafts"], asked["changes_drafts"]) == ([], [])
    assert asked["tools"] == ["Proposed a change"]
    assert (reply["drafts"], reply["sessions_drafts"]) == ([], [])
    assert reply["changes_drafts"] == [
        {
            "id": str(row),
            "week_start": MONDAY,
            "week_end": "2027-01-24",
            "standing": "offered",
            "under_way": False,
            "why": WHY,
            "commands": commands,
            "before": draft["before"],
            "after": draft["after"],
        }
    ]
    # What the draft read is the server's alone.
    assert draft["read"] not in json.dumps(reply)


def test_one_ordering_of_the_three_kinds_only_the_newest_is_offered(
    api: TestClient, drafting: Drafting
) -> None:
    generated(api)
    conversation = drafting.conversation()
    brief = drafting.brief(conversation, A_BRIEF)
    first = draft_of(drafting, conversation, changes_draft([a_move(api)]))
    sessions = drafting.sessions(conversation, A_DRAFT)

    assert every_draft(api, conversation) == [
        ("brief", str(brief), "replaced"),
        ("changes", str(first), "replaced"),
        ("sessions", str(sessions), "offered"),
    ]
    assert refused(use(api, conversation, first)) == (409, NEWER_DRAFT)

    second = draft_of(drafting, conversation, changes_draft([a_move(api)], why=OTHER_WHY))

    assert [standing for *_, standing in every_draft(api, conversation)] == [
        "replaced",
        "replaced",
        "replaced",
        "offered",
    ]
    assert every_draft(api, conversation)[-1][1] == str(second)
    sessions_use = api.post(f"{CONVERSATIONS}/{conversation}/sessions-drafts/{sessions}/use")
    assert refused(sessions_use) == (409, NEWER_DRAFT)
    generate = api.post(f"{CONVERSATIONS}/{conversation}/drafts/{brief}/generate", json={})
    assert refused(generate) == (409, NEWER_DRAFT)


def test_a_draft_of_a_week_that_is_over_is_past(
    api: TestClient, drafting: Drafting, clock: Clock
) -> None:
    generated(api)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft([a_move(api)]))
    clock.now = FEBRUARY_NOW

    assert standing_of(api, conversation, row) == "past"
    (draft,) = changes_shown(api, conversation)
    assert draft["under_way"] is False


def test_a_draft_of_the_week_under_way_says_so(
    api: TestClient, drafting: Drafting, clock: Clock
) -> None:
    generated(api)
    # Tuesday the 19th, 12:00 in São Paulo.
    clock.now = datetime(2027, 1, 19, 15, 0, tzinfo=UTC)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft([a_move(api)]))

    (draft,) = changes_shown(api, conversation)
    assert (draft["id"], draft["standing"], draft["under_way"]) == (str(row), "offered", True)


def test_a_refused_try_an_error_a_key_too_many_or_a_model_that_no_longer_reads_is_no_draft(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    move = a_move(api)
    good = drafting.result(PROPOSE_CHANGES.name, changes_draft([move]))
    content = json.loads(good.content)
    refused_try = drafting.result(PROPOSE_CHANGES.name, changes_draft([move], why=""))
    assert json.loads(refused_try.content)["draft"] is None
    conversation = drafting.conversation()
    rows = [
        *drafting.turn(
            conversation, [(PROPOSE_CHANGES.name, changes_draft([move], why=""), refused_try)]
        ),
        *drafting.turn(
            conversation,
            [(PROPOSE_CHANGES.name, changes_draft([move]), ToolResult("x", good.content, True))],
        ),
        # A key too many in the result, and in the arguments.
        *drafting.turn(
            conversation,
            [
                (
                    PROPOSE_CHANGES.name,
                    changes_draft([move]),
                    ToolResult("x", json.dumps({**content, "mood": "fine"}), is_error=False),
                )
            ],
        ),
        *drafting.turn(
            conversation, [(PROPOSE_CHANGES.name, {**changes_draft([move]), "mood": "x"}, good)]
        ),
        # Arguments the model as it is now does not read: a command the coach may not send.
        *drafting.turn(
            conversation,
            [
                (
                    PROPOSE_CHANGES.name,
                    changes_draft([{"type": "regenerate_week"}]),
                    good,
                )
            ],
        ),
        # A result the model as it is now does not read.
        *drafting.turn(
            conversation,
            [
                (
                    PROPOSE_CHANGES.name,
                    changes_draft([move]),
                    ToolResult("x", json.dumps({**content, "draft": {"read": "x"}}), False),
                )
            ],
        ),
    ]

    assert changes_shown(api, conversation) == []
    for row in rows:
        assert refused(use(api, conversation, row)) == (404, NO_SUCH_DRAFT)
    assert changes(engine) == []


def test_a_stored_draft_is_found_with_its_turn_and_the_editors_commands(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    move = a_move(api)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft([move]))
    with Session(engine) as session:
        messages = store.read_conversation(session, drafting.athlete_id, conversation).messages

    (found,) = changes_drafts_of(messages)

    assert found.id == row
    assert found.turn == messages[0].id
    assert found.result.why == WHY
    assert found.commands == (
        MoveSession(session=uuid.UUID(move["session"]), day=date(2027, 1, 24), start=time(5, 0)),
    )


# --- applying a draft ---------------------------------------------------------------------------


def test_a_draft_applied_is_one_change_of_the_coachs_as_its_preview_showed(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    commands = [a_move(api, "2027-01-22", "20:30"), an_add(api)]
    arguments = changes_draft(commands)
    after = answered(drafting, arguments)["draft"]["after"]
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, arguments)

    response = use(api, conversation, row)

    assert response.status_code == 200, response.text
    assert response.json() == api.get("/api/v1/plan").json()
    (change,) = changes(engine)
    assert (change.actor, change.drafted_by, change.why) == ("athlete", COACH, WHY)
    assert [one["type"] for one in change.commands] == ["move_session", "add_session"]
    week = the_week(api)
    assert [(one["day"], one["start"], one["title"], one["load"]) for one in week["sessions"]] == [
        (one["day"], one["start"], one["title"], one["load"]) for one in after["sessions"]
    ]
    assert week["load"] == after["load"]
    assert standing_of(api, conversation, row) == "used"


def test_the_route_sent_twice_stores_one_change_and_answers_the_same(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft([a_skip(api)]))

    first = use(api, conversation, row)
    rows = every_row(engine)
    second = use(api, conversation, row)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert every_row(engine) == rows
    assert len(changes(engine)) == 1


def test_a_week_changed_by_hand_since_the_draft_is_past_and_refused_writing_nothing(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft([a_move(api)]))
    preview_and_apply(api, [a_skip(api)])
    rows = every_row(engine)

    assert standing_of(api, conversation, row) == "past"
    assert refused(use(api, conversation, row)) == (409, WEEK_CHANGED.removesuffix("."))
    assert every_row(engine) == rows


def test_a_session_trained_since_the_draft_is_refused_writing_nothing(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    generated(api)
    ride = the_week(api)["sessions"][0]
    conversation = drafting.conversation()
    row = draft_of(
        drafting, conversation, changes_draft([one_of("lock_session", uuid.UUID(ride["id"]))])
    )
    clock.now = datetime.combine(date.fromisoformat(ride["day"]), time(15), tzinfo=UTC)
    a_ride_for(engine, drafting.athlete_id, ride)
    rows = every_row(engine)

    assert standing_of(api, conversation, row) == "offered"
    assert refused(use(api, conversation, row)) == (409, TRAINED)
    assert every_row(engine) == rows


def test_a_draft_the_editor_refuses_now_is_its_422_with_the_editors_sentence(
    api: TestClient, drafting: Drafting, engine: Engine, clock: Clock
) -> None:
    generated(api)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft([a_move(api, "2027-01-18", "20:00")]))
    # Tuesday the 19th: Monday has passed.
    clock.now = datetime(2027, 1, 19, 15, 0, tzinfo=UTC)
    rows = every_row(engine)

    assert refused(use(api, conversation, row))[0] == 422
    assert refused(use(api, conversation, row))[1] in (
        SENTENCES["past_day"],
        SENTENCES["past_session"],
    )
    assert every_row(engine) == rows


def test_a_week_whose_file_is_gone_is_refused(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft([a_move(api)]))
    api.app.state.methodologies = Installed([])  # type: ignore[attr-defined]
    rows = every_row(engine)

    assert standing_of(api, conversation, row) == "past"
    assert refused(use(api, conversation, row)) == (409, FILE_CHANGED.removesuffix("."))
    assert every_row(engine) == rows


def test_what_is_not_a_draft_of_a_change_of_the_conversation_is_not_found(
    api: TestClient, drafting: Drafting
) -> None:
    generated(api)
    conversation = drafting.conversation()
    other = drafting.conversation()
    sessions = drafting.sessions(conversation, A_DRAFT)
    row = draft_of(drafting, other, changes_draft([a_move(api)]))

    assert refused(use(api, conversation, sessions)) == (404, NO_SUCH_DRAFT)
    assert refused(use(api, conversation, row)) == (404, NO_SUCH_DRAFT)
    assert refused(use(api, conversation, uuid.uuid7())) == (404, NO_SUCH_DRAFT)
    assert refused(use(api, uuid.uuid7(), row)) == (404, "There is no such conversation")


def test_the_route_needs_a_login(
    anonymous: TestClient, api: TestClient, drafting: Drafting
) -> None:
    generated(api)
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft([a_move(api)]))
    api.post("/api/v1/auth/logout")

    assert use(anonymous, conversation, row).status_code == 401


# --- the change in History, and its revert ------------------------------------------------------


def test_the_change_is_in_history_as_any_change_and_reverts(
    api: TestClient, drafting: Drafting, engine: Engine
) -> None:
    generated(api)
    before = the_week(api)
    commands = [a_move(api, "2027-01-22", "20:30"), an_add(api)]
    conversation = drafting.conversation()
    row = draft_of(drafting, conversation, changes_draft(commands))
    assert use(api, conversation, row).status_code == 200
    (change,) = changes(engine)
    assert change.drafted_by == COACH

    history = api.get("/api/v1/changes", params={"week_start": MONDAY})

    assert history.status_code == 200, history.text
    (plan,) = history.json()["plans"]
    (entry,) = plan["changes"]
    assert entry["id"] == str(change.id)
    assert entry["actor"] == "athlete"
    assert entry["kinds"] == ["move_session", "add_session"]
    assert (entry["newest"], entry["takes_revert"], entry["refused"]) == (True, True, None)
    # The moved session, then the one added.
    assert [one["before"] is None for one in entry["sessions"]] == [False, True]

    preview_and_apply(api, [{"type": "revert_change", "change": str(change.id)}])

    after = the_week(api)
    assert [(one["id"], one["day"], one["start"]) for one in after["sessions"]] == [
        (one["id"], one["day"], one["start"]) for one in before["sessions"]
    ]
    assert after["load"] == before["load"]
    # Reverted by hand, the week reads again as the draft read it and its newest change is
    # the revert: the draft is offered again, as the wire's standings say, and applies anew.
    assert standing_of(api, conversation, row) == "offered"
    with Session(engine) as session:
        assert session.scalars(select(Plan)).one() is not None


# --- a chat request to move a session (stage 4, "Done when") -------------------------------------


@pytest.fixture
def connected(migrated_database: str, clock: Clock, installed: Installed) -> Iterator[TestClient]:
    """The application with the coach connected and logged in; its provider is the stand-in
    each test puts on it, never a model's API."""
    app = create_app(make_settings(database_url=migrated_database, **CONNECTED))
    app.state.clock = clock
    app.state.methodologies = installed
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client
        join_turns(app)


def the_plans_rows(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Every row of the plan's tables: the plans, their weeks and sessions, the changes."""
    return {name: rows for name, rows in every_row(engine).items() if name.startswith("plan")}


def test_a_chat_request_to_move_a_session_is_the_editors_preview_and_changes_nothing_until_used(
    connected: TestClient, drafting: Drafting, engine: Engine
) -> None:
    api = connected
    generated(api)
    move = a_move(api)
    conversation = drafting.conversation()
    rows = the_plans_rows(engine)
    provide(
        api.app,  # type: ignore[arg-type]
        [
            [
                ToolCallReady(ToolCall("call-1", PROPOSE_CHANGES.name, changes_draft([move]))),
                end("tool_use"),
            ],
            [TextPiece("Here is the move. Apply it from its card when you are ready."), end()],
        ],
    )

    asked = api.post(
        messages_url(conversation),
        json={"text": "Move my ride to Sunday morning, please.", "client_id": str(uuid.uuid4())},
    )

    assert asked.status_code == 200, asked.text
    # The reply holds no number, and the number check lists none.
    assert shown(api, conversation)["messages"][-1]["unsupported_numbers"] == []
    (draft,) = changes_shown(api, conversation)
    preview = api.post(PREVIEW, json={"week_start": MONDAY, "commands": [move]})
    assert preview.status_code == 200, preview.text
    assert (draft["standing"], draft["commands"]) == ("offered", [move])
    assert draft["before"] == preview.json()["before"]
    assert draft["after"] == preview.json()["after"]
    # Neither the request nor the editor's preview changed a row of the plan.
    assert the_plans_rows(engine) == rows

    used = use(api, conversation, uuid.UUID(draft["id"]))

    assert used.status_code == 200, used.text
    assert the_plans_rows(engine) != rows
    with Session(engine) as session:
        moved = session.get_one(PlannedSession, uuid.UUID(move["session"]))
        assert (moved.local_date.isoformat(), moved.start_time.isoformat("minutes")) == (
            move["day"],
            move["start"],
        )
    (change,) = changes(engine)
    assert (change.drafted_by, change.why) == (COACH, WHY)


# --- in another language (decision D23; step 3 of the languages) ----------------------------------

# A key session's reason and an easy one's, as the week of `fuller` holds them.
REASONS_SAID = {
    "en": {"One of the week's key sessions.", "Easy riding that brings the week to its load."},
    "pt": {"Um dos treinos-chave da semana.", "Pedal leve que completa a carga da semana."},
    "es": {
        "Una de las sesiones clave de la semana.",
        "Pedaleo suave que completa la carga de la semana.",
    },
}


def reasons_of(side: dict[str, Any]) -> set[str]:
    return {one["reason"]["sentence"] for one in side["sessions"]}


def stored_results(
    engine: Engine, athlete: uuid.UUID, conversation: uuid.UUID
) -> list[dict[str, Any]]:
    """The tools' results of a conversation, as their rows hold them."""
    with Session(engine) as session:
        messages = store.read_conversation(session, athlete, conversation).messages
    return [json.loads(one.content) for message in messages for one in message.message.tool_results]


@pytest.mark.parametrize("language", ["pt", "es"])
def test_a_draft_read_in_another_language_is_there_with_its_reasons_worded(
    api: TestClient, drafting: Drafting, engine: Engine, language: str
) -> None:
    """What is stored is English, and is compared in English when it is read."""
    generated(api)
    fuller(api, 2)
    conversation = drafting.conversation()
    replaced = draft_of(drafting, conversation, changes_draft([a_move(api)]))
    row = draft_of(drafting, conversation, changes_draft([a_skip(api)], why=OTHER_WHY))
    in_english = changes_shown(api, conversation)

    api.headers["Accept-Language"] = language
    drafts = changes_shown(api, conversation)

    assert [(one["id"], one["standing"]) for one in drafts] == [
        (str(replaced), "replaced"),
        (str(row), "offered"),
    ]
    for one, english in zip(drafts, in_english, strict=True):
        for side in ("before", "after"):
            assert reasons_of(one[side]) == REASONS_SAID[language]
            assert reasons_of(english[side]) == REASONS_SAID["en"]
        # The commands and the coach's own words are nobody's to translate.
        assert (one["commands"], one["why"]) == (english["commands"], english["why"])
    for stored in stored_results(engine, drafting.athlete_id, conversation):
        assert reasons_of(stored["draft"]["before"]) == REASONS_SAID["en"]


# `NEWER_DRAFT`, as the refusal says it.
NEWER_SAID = {
    "pt": "Um rascunho mais recente substituiu este",
    "es": "Un borrador más reciente reemplazó a este",
}


@pytest.mark.parametrize("language", ["pt", "es"])
def test_a_draft_used_in_another_language_is_written_as_in_english(
    api: TestClient, drafting: Drafting, engine: Engine, language: str
) -> None:
    generated(api)
    conversation = drafting.conversation()
    older = draft_of(drafting, conversation, changes_draft([a_move(api)], why=OTHER_WHY))
    row = draft_of(drafting, conversation, changes_draft([a_skip(api)]))
    api.headers["Accept-Language"] = language

    # Which draft is the newest is known in any language.
    assert refused(use(api, conversation, older)) == (409, NEWER_SAID[language])
    response = use(api, conversation, row)

    assert response.status_code == 200, response.text
    (change,) = changes(engine)
    assert (change.drafted_by, change.why) == (COACH, WHY)
    assert standing_of(api, conversation, row) == "used"


@pytest.mark.parametrize("language", ["pt", "es"])
def test_a_turn_asked_in_another_language_stores_english(
    connected: TestClient, drafting: Drafting, engine: Engine, language: str
) -> None:
    api = connected
    generated(api)
    commands = [a_move(api)]
    conversation = drafting.conversation()
    standin = provide(
        api.app,  # type: ignore[arg-type]
        [
            [
                ToolCallReady(ToolCall("call-1", PROPOSE_CHANGES.name, changes_draft(commands))),
                end("tool_use"),
            ],
            [TextPiece("Here is the move."), end()],
        ],
    )
    api.headers["Accept-Language"] = language

    asked = api.post(
        messages_url(conversation),
        json={"text": "Move my ride, please.", "client_id": str(uuid.uuid4())},
    )

    assert asked.status_code == 200, asked.text
    (stored,) = stored_results(engine, drafting.athlete_id, conversation)
    assert reasons_of(stored["draft"]["before"]) <= REASONS_SAID["en"]
    # What the model was shown is what is stored.
    (shown_to_it,) = [one for message in standin.calls[-1].messages for one in message.tool_results]
    assert json.loads(shown_to_it.content) == stored
    # And the athlete reads the draft in the language asked for.
    (draft,) = changes_shown(api, conversation)
    assert reasons_of(draft["before"]) <= REASONS_SAID[language]


def test_the_titles_of_a_turn_are_the_same_bytes_in_every_language(
    connected: TestClient, drafting: Drafting, engine: Engine
) -> None:
    """The tool answers with the editor's own preview, whose titles a route words (step 9 of
    the languages); a turn runs in English, whoever asks for it."""
    api = connected
    generated(api)
    draft = changes_draft([a_move(api)])
    title = "Short intervals"
    given = {}
    for language in LANGUAGES:
        api.headers["Accept-Language"] = language
        conversation = drafting.conversation()
        standin = provide(
            api.app,  # type: ignore[arg-type]
            [
                [ToolCallReady(ToolCall("call-1", PROPOSE_CHANGES.name, draft)), end("tool_use")],
                [TextPiece("Here is the move."), end()],
            ],
        )
        asked = api.post(
            messages_url(conversation),
            json={"text": "Move my ride, please.", "client_id": str(uuid.uuid4())},
        )
        assert asked.status_code == 200, asked.text
        (result,) = [one for sent in standin.calls[-1].messages for one in sent.tool_results]
        given[language] = result.content
        # The athlete reads the card worded.
        (card,) = changes_shown(api, conversation)
        assert in_language(title, language) in {one["title"] for one in card["before"]["sessions"]}

    assert f'"title":"{title}"' in given["en"].replace(": ", ":")
    assert given["pt"].encode() == given["en"].encode()
    assert given["es"].encode() == given["en"].encode()


# --- the rules a change breaks (step 5 of the languages) -----------------------------------------

# A ride moved to Friday at half past eight in the evening, past its window.
OUTSIDE_SAID = {
    "en": "This session does not lie inside one of the day's windows.",
    "pt": "Este treino não fica dentro de nenhuma das janelas do dia.",
    "es": "Esta sesión no queda dentro de ninguna de las franjas del día.",
}


def rules_of(side: dict[str, Any]) -> list[str]:
    return [one["sentence"] for one in side["violations"]]


@pytest.mark.parametrize("language", ["pt", "es"])
def test_a_turn_in_another_language_stores_the_broken_rules_in_english(
    connected: TestClient, drafting: Drafting, engine: Engine, language: str
) -> None:
    api = connected
    generated(api)
    commands = [a_move(api, "2027-01-22", "20:30")]
    conversation = drafting.conversation()
    standin = provide(
        api.app,  # type: ignore[arg-type]
        [
            [
                ToolCallReady(ToolCall("call-1", PROPOSE_CHANGES.name, changes_draft(commands))),
                end("tool_use"),
            ],
            [TextPiece("Here is the move."), end()],
        ],
    )
    api.headers["Accept-Language"] = language

    asked = api.post(
        messages_url(conversation),
        json={"text": "Move my ride, please.", "client_id": str(uuid.uuid4())},
    )

    assert asked.status_code == 200, asked.text
    (stored,) = stored_results(engine, drafting.athlete_id, conversation)
    assert rules_of(stored["draft"]["after"]) == [OUTSIDE_SAID["en"]]
    # What the model was shown is what is stored.
    (shown_to_it,) = [one for message in standin.calls[-1].messages for one in message.tool_results]
    assert json.loads(shown_to_it.content) == stored
    # The athlete reads the draft's rules in the language asked for, and in English with none.
    (draft,) = changes_shown(api, conversation)
    assert draft["standing"] == "offered"
    assert rules_of(draft["after"]) == [OUTSIDE_SAID[language]]
    del api.headers["Accept-Language"]
    (draft,) = changes_shown(api, conversation)
    assert rules_of(draft["after"]) == [OUTSIDE_SAID["en"]]
