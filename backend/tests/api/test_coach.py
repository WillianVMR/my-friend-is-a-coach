"""The coach's routes (spec 15, 16; step C1 of the coach), on the test database with the
stand-in provider on `app.state`: the JSON routes, then the stream of a turn through the
application's test client, which runs the real loop. Every athlete, conversation and reply
is made up. The stream against a real server is `test_coach_server`."""

import json
import logging
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, get_args

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.coach import (
    INTERRUPTED,
    NEVER_SENT,
    NO_SUCH_CONVERSATION,
    NOT_CONNECTED,
    OTHER_MODEL,
    SENT_ALWAYS,
    SENT_BY_TOOL,
    TURN_RUNNING,
    UNTITLED,
    WORKOUT_GONE,
    ErrorKind,
    StoppedEvent,
    sent_to_provider,
)
from app.athlete import methodology as rules
from app.chat import store
from app.chat.contract import (
    Alive,
    ChatProvider,
    Event,
    Message,
    ProviderAuthError,
    ProviderError,
    ProviderNotConfigured,
    ProviderOverloaded,
    ProviderRateLimited,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    ToolResult,
    Usage,
)
from app.chat.prompts import COACH as PROMPT
from app.chat.prompts import NOTES_HEADING
from app.chat.sentences import FAILED, STOPPED, STOPPED_HERE, FailedKind, StoppedKind
from app.chat.tools import TOOLS
from app.db.models import Activity, Athlete
from app.main import create_app
from tests.accounts import second_athlete
from tests.api.coach_made_up import (
    CONNECTED,
    CONVERSATIONS,
    KEEP_ALIVE,
    NOW,
    Gate,
    a_conversation,
    an_athlete,
    blocks_as_read,
    blocks_of,
    events_of,
    join_turns,
    messages_url,
    next_event,
    provide,
    turn_end,
    turns_of,
    without_keep_alives,
)
from tests.api.made_up_plans import Made, edited, ftp_step, store_plan
from tests.api.test_examples import EXAMPLES
from tests.chat.standin import MODEL, NAME, Fails, Script, end
from tests.chat.standin import USAGE as STANDIN_USAGE
from tests.conftest import TEST_PASSWORD, make_settings
from tests.methodology.documents import document, write

pytestmark = pytest.mark.db

COACH = "/api/v1/coach"


@dataclass
class World:
    client: TestClient
    app: FastAPI
    engine: Engine


@pytest.fixture
def make_world(migrated_database: str, engine: Engine) -> Iterator[Callable[..., World]]:
    """Make the application on the test database, logged in, its clock at `NOW`, with the
    shipped methodologies or those of `methodologies_dir`."""
    opened: list[tuple[TestClient, FastAPI]] = []

    def make(
        *, logged_in: bool = True, methodologies_dir: Path | None = None, **settings: object
    ) -> World:
        installed = {} if methodologies_dir is None else {"methodologies_dir": methodologies_dir}
        app = create_app(make_settings(database_url=migrated_database, **settings), **installed)
        app.state.clock = lambda: NOW
        client = TestClient(app)
        client.__enter__()
        opened.append((client, app))
        if logged_in:
            assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        return World(client, app, engine)

    yield make
    for client, app in opened:
        join_turns(app)
        client.__exit__(None, None, None)


@pytest.fixture
def world(make_world: Callable[..., World]) -> World:
    """A connected coach, with the stand-in as its provider and nothing scripted."""
    made = make_world(**CONNECTED)
    provide(made.app, [])
    return made


def not_configured() -> ChatProvider:
    raise ProviderNotConfigured()


USAGE = Usage(input_tokens=120, output_tokens=30, cache_read_tokens=90, cache_write_tokens=5)


def a_finished_turn(
    engine: Engine,
    conversation_id: uuid.UUID,
    client_id: str,
    text: str,
    *,
    reply: str = "A made-up reply.",
    at: timedelta = timedelta(0),
) -> None:
    """Store a turn the coach finished after reading the plan once: the athlete's text,
    a call, its result, and the reply with one unsupported number."""
    now = NOW + at
    with Session(engine) as session, session.begin():
        user = store.append_message(
            session,
            conversation_id,
            Message(role="user", parts=(Text(text),)),
            now=now,
            client_id=client_id,
        )
        store.name_conversation(session, conversation_id, text)
        store.append_message(
            session,
            conversation_id,
            Message(
                role="assistant",
                parts=(
                    Text("Let me look."),
                    ToolCall("call-1", "get_plan", {}),
                    ToolCall("call-2", "a_tool_that_is_gone", {}),
                ),
                stop_reason="tool_use",
                model=MODEL,
            ),
            now=now,
            usage=USAGE,
        )
        store.append_message(
            session,
            conversation_id,
            Message(
                role="tool",
                parts=(
                    ToolResult("call-1", '{"plan": null}', is_error=False),
                    ToolResult("call-2", '{"error": "No such tool"}', is_error=True),
                ),
            ),
            now=now,
        )
        store.append_message(
            session,
            conversation_id,
            Message(role="assistant", parts=(Text(reply),), stop_reason="end", model=MODEL),
            now=now,
            usage=USAGE,
            unsupported_numbers=["250"],
        )
        store.end_turn(session, user.id, "end", now=now)


# --- the login and the cache ----------------------------------------------------------------------


def test_every_route_needs_a_login_and_no_answer_is_to_be_stored(
    make_world: Callable[..., World],
) -> None:
    world = make_world(logged_in=False, **CONNECTED)
    some = uuid.uuid7()
    sent = {"text": "Hello", "client_id": str(uuid.uuid4())}

    answers = [
        world.client.get(COACH),
        world.client.get(CONVERSATIONS),
        world.client.post(CONVERSATIONS),
        world.client.get(f"{CONVERSATIONS}/{some}"),
        world.client.delete(f"{CONVERSATIONS}/{some}"),
        world.client.post(messages_url(some), json=sent),
    ]

    assert [one.status_code for one in answers] == [401] * 6
    assert all(one.headers["cache-control"] == "no-store" for one in answers)


# --- GET /coach -----------------------------------------------------------------------------------


def test_the_coach_is_not_connected_without_a_provider_or_a_key(
    make_world: Callable[..., World],
) -> None:
    for settings in ({}, {"coach_provider": "anthropic"}, {"anthropic_api_key": "made-up"}):
        world = make_world(**settings)

        answer = world.client.get(COACH)

        assert answer.status_code == 200
        assert answer.headers["cache-control"] == "no-store"
        assert answer.json() == {
            "connected": False,
            "provider": None,
            "model": None,
            "turns_per_day": 50,
            "turns_today": 0,
            "sent_to_provider": sent_to_provider(),
        }


def test_the_coach_is_connected_with_a_provider_and_a_key(
    make_world: Callable[..., World],
) -> None:
    # The real provider is built, which asks nothing of the network.
    world = make_world(coach_provider="anthropic", anthropic_api_key="made-up")

    answer = world.client.get(COACH).json()

    assert (answer["connected"], answer["provider"], answer["model"]) == (
        True,
        "anthropic",
        "claude-fable-5-2",
    )


def test_the_coach_counts_the_turns_the_athlete_started_today(world: World) -> None:
    athlete = an_athlete(world.engine)
    first = a_conversation(world.engine, athlete)
    second = a_conversation(world.engine, athlete)
    # Two today, in two conversations, the second one deleted since; one yesterday
    # on the athlete's calendar (NOW is 15:00 in São Paulo, so 16 hours back is 23:00
    # the day before).
    a_finished_turn(world.engine, first, "one", "First")
    a_finished_turn(world.engine, first, "two", "Second", at=timedelta(hours=-16))
    a_finished_turn(world.engine, second, "three", "Third")
    assert world.client.delete(f"{CONVERSATIONS}/{second}").status_code == 204

    answer = world.client.get(COACH).json()

    assert answer["connected"] is True
    assert (answer["provider"], answer["model"]) == (NAME, MODEL)
    assert (answer["turns_per_day"], answer["turns_today"]) == (50, 2)


def test_the_day_s_ceiling_is_the_setting(make_world: Callable[..., World]) -> None:
    world = make_world(coach_turns_per_day=7, **CONNECTED)
    provide(world.app, [])

    assert world.client.get(COACH).json()["turns_per_day"] == 7


def test_what_is_sent_names_every_tool_once() -> None:
    # A tool added to the registry has to have its sentence, so this list is looked at.
    assert set(SENT_BY_TOOL) == set(TOOLS), (
        "Each tool of the coach says in SENT_BY_TOOL what it sends to the provider"
    )
    assert sent_to_provider() == [
        *SENT_ALWAYS,
        *(SENT_BY_TOOL[name] for name in TOOLS),
        *NEVER_SENT,
    ]
    assert len(set(sent_to_provider())) == len(sent_to_provider())


def test_what_a_planned_session_sends_names_its_heart_rate_ceiling_and_the_runs_lthr() -> None:
    # `get_planned_session` gives each step's heart rate ceiling (`hr_ceiling_bpm`,
    # `hr_ceiling_beats_below_lthr`) and the run's LTHR the plan read (`made_with.
    # run_lthr_bpm`): the athlete decided they are sent (the Norwegian step of stage 3).
    sent = SENT_BY_TOOL["get_planned_session"]
    assert "heart rate ceiling" in sent
    assert "the run's LTHR" in sent


def test_get_coach_lists_that_the_athletes_state_sends_the_marker_goal(world: World) -> None:
    # `get_athlete_state` gives the marker goal in force (`marker_goal`): the athlete
    # decided it is given to the coach (step 16 of stage 3, pick 8), and since part 2
    # whether the plan reads it. Since step 17 of stage 3 (the athlete's pick 6) every
    # goal in force is given (`events`, `marker_goals`), and `event` is the A event
    # the plan aims at.
    sent = SENT_BY_TOOL["get_athlete_state"]
    assert "every marker goal in force" in sent
    assert "every event in force" in sent
    assert "which A event the plan aims at" in sent
    assert "your next event" not in sent
    assert "whether the plan reads it" in sent
    assert "no plan reads it yet" not in sent
    assert sent in world.client.get(COACH).json()["sent_to_provider"]


def test_get_coach_lists_that_the_plan_sends_a_phases_focus_and_a_weeks_test(
    world: World,
) -> None:
    # Since step 16 of stage 3, part 2, `get_plan` names a phase's focus and its
    # generated week's focus and test.
    sent = SENT_BY_TOOL["get_plan"]
    assert "focus on a phase and on that week" in sent
    assert "test week with the test planned or left out" in sent
    assert sent in world.client.get(COACH).json()["sent_to_provider"]


def test_what_is_sent_names_the_double_threshold_days_of_the_tools_that_give_them() -> None:
    # A session's place in a double threshold day (`double`) from `get_week`,
    # `get_planned_session` and `propose_brief`, the double days a week left out
    # (`doubles_left_out`) from `get_plan` and `propose_brief`, and the file's block
    # (`double_days`) from `get_methodology` (double-threshold days, stage 3).
    for name in ("get_week", "get_planned_session", "propose_brief"):
        assert "place in a double threshold day" in SENT_BY_TOOL[name], name
    for name in ("get_plan", "propose_brief"):
        assert "double threshold days you wished" in SENT_BY_TOOL[name], name
    assert "double threshold days" in SENT_BY_TOOL["get_methodology"]
    # No tool gives the double days the athlete named in the preferences.
    for name in ("get_athlete_state", "get_activity", "get_load_history", "get_brief_options"):
        assert "double" not in SENT_BY_TOOL[name], name


def test_what_is_sent_names_the_report_the_match_and_readiness_without_values() -> None:
    # Step 10 of stage 4: the weekly report is read by a tool of its own; the week, a
    # planned session and an activity give the match; the week gives readiness, its
    # verdict and which signals are flagged, never their values (the athlete's pick 1a).
    assert "weekly adaptation report" in SENT_BY_TOOL["get_adaptation_report"]
    assert "each with its rule's sentence" in SENT_BY_TOOL["get_adaptation_report"]
    assert "each planned session's class" in SENT_BY_TOOL["get_week"]
    assert "your readiness" in SENT_BY_TOOL["get_week"]
    assert "never their values" in SENT_BY_TOOL["get_week"]
    assert "what was done against it" in SENT_BY_TOOL["get_planned_session"]
    assert "the planned session it carried out" in SENT_BY_TOOL["get_activity"]
    never = " ".join(NEVER_SENT)
    assert "the values of your sleep, HRV and resting heart rate" in never
    assert "only the readiness verdict worked out from them" in never
    assert "Not read at all yet: sleep" not in never


def test_what_is_sent_names_what_the_athlete_said_of_a_workout_and_not_what_was_taken() -> None:
    # Pull request 4 of the check-in: `get_activity` alone gives the effort, the feel and the
    # reasons (`check_in`).
    said = "what you said of the workout in its check-in"
    assert [name for name, sent in SENT_BY_TOOL.items() if said in sent] == ["get_activity"]
    assert "the effort, how it felt and the reasons you ticked" in SENT_BY_TOOL["get_activity"]
    never = " ".join(NEVER_SENT)
    assert "what you logged as taken during a workout" in never
    assert "when you answered its check-in" in never


def test_the_frontends_example_lists_what_is_sent_as_the_server_does() -> None:
    # The example Settings and the mock read (frontend/src/test/examples/coach.json).
    example = json.loads((EXAMPLES / "coach.json").read_text())

    assert example["sent_to_provider"] == sent_to_provider()


def test_what_is_never_sent_names_what_the_tools_never_return() -> None:
    # What `tests.chat.tools.world.assert_nothing_never_returned` holds of every tool.
    never = " ".join(NEVER_SENT)
    for named in (
        "streams",
        "positions",
        "your name",
        "Intervals.icu's ids",
        "sleep",
        "HRV",
        "resting heart rate",
        "heart-rate weighting",
    ):
        assert named in never


# --- GET /coach/conversations ---------------------------------------------------------------------


def test_the_conversations_are_listed_newest_first_with_their_athlete_messages(
    world: World,
) -> None:
    athlete = an_athlete(world.engine)
    older = a_conversation(world.engine, athlete, started_at=NOW - timedelta(days=2))
    newer = a_conversation(world.engine, athlete, started_at=NOW - timedelta(days=1))
    empty = a_conversation(world.engine, athlete)
    deleted = a_conversation(world.engine, athlete)
    a_finished_turn(world.engine, older, "a", "How was my week?")
    a_finished_turn(world.engine, older, "b", "And the one before?")
    a_finished_turn(world.engine, newer, "c", "Why a long ride on Sunday?")
    a_finished_turn(world.engine, deleted, "d", "Forget this")
    assert world.client.delete(f"{CONVERSATIONS}/{deleted}").status_code == 204

    answer = world.client.get(CONVERSATIONS)

    assert answer.status_code == 200
    assert answer.json() == {
        "conversations": [
            {
                "id": str(newer),
                "title": "Why a long ride on Sunday?",
                "started_at": "2027-02-02T18:00:00Z",
                "athlete_messages": 1,
            },
            {
                "id": str(older),
                "title": "How was my week?",
                "started_at": "2027-02-01T18:00:00Z",
                "athlete_messages": 2,
            },
        ]
    }
    assert str(empty) not in answer.text


def test_no_conversation_is_listed_before_the_first_sync(world: World) -> None:
    assert world.client.get(CONVERSATIONS).json() == {"conversations": []}


def test_another_athlete_s_conversations_are_not_listed(world: World) -> None:
    athlete = an_athlete(world.engine)
    other = second_athlete(world.engine, athlete)
    theirs = a_conversation(world.engine, other)
    a_finished_turn(world.engine, theirs, "a", "Not yours")
    mine = a_conversation(world.engine, athlete)
    a_finished_turn(world.engine, mine, "b", "Mine")

    listed = world.client.get(CONVERSATIONS).json()["conversations"]

    assert [one["id"] for one in listed] == [str(mine)]


# --- POST /coach/conversations --------------------------------------------------------------------


def test_a_conversation_starts_empty_pinned_to_the_provider_and_model(world: World) -> None:
    an_athlete(world.engine)

    answer = world.client.post(CONVERSATIONS)

    assert answer.status_code == 200
    started = answer.json()
    assert started == {
        "id": started["id"],
        "title": "",
        "started_at": "2027-02-03T18:00:00Z",
        "provider": NAME,
        "model": MODEL,
        "tokens": {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
        },
        "messages": [],
    }
    assert world.client.get(f"{CONVERSATIONS}/{started['id']}").json() == started
    # Not listed until it holds a message.
    assert world.client.get(CONVERSATIONS).json() == {"conversations": []}


def test_a_conversation_is_not_started_when_the_coach_is_not_connected(world: World) -> None:
    an_athlete(world.engine)
    world.app.state.coach_provider = not_configured

    answer = world.client.post(CONVERSATIONS)

    assert (answer.status_code, answer.json()) == (409, {"detail": NOT_CONNECTED})
    assert NOT_CONNECTED == "The coach is not connected: no model provider is set"


def test_a_conversation_is_not_started_before_the_first_sync(world: World) -> None:
    answer = world.client.post(CONVERSATIONS)

    assert (answer.status_code, answer.json()) == (409, {"detail": NO_ATHLETE})


# --- GET /coach/conversations/{id} ----------------------------------------------------------------


def test_a_conversation_shows_its_messages_as_the_screen_shows_them(world: World) -> None:
    athlete = an_athlete(world.engine)
    conversation = a_conversation(world.engine, athlete)
    a_finished_turn(world.engine, conversation, "first-turn", "What is my plan?")
    with Session(world.engine) as session, session.begin():
        # A turn left unfinished: the athlete's message alone.
        store.append_message(
            session,
            conversation,
            Message(role="user", parts=(Text("And then?"),)),
            now=NOW,
            client_id="second-turn",
        )

    answer = world.client.get(f"{CONVERSATIONS}/{conversation}")

    assert answer.status_code == 200
    shown = answer.json()
    ids = [one["id"] for one in shown["messages"]]
    assert shown == {
        "id": str(conversation),
        "title": "What is my plan?",
        "started_at": "2027-02-03T18:00:00Z",
        "provider": NAME,
        "model": MODEL,
        # Two calls of USAGE.
        "tokens": {
            "input_tokens": 240,
            "output_tokens": 60,
            "cache_read_tokens": 180,
            "cache_write_tokens": 10,
        },
        "messages": [
            {
                "id": ids[0],
                "role": "athlete",
                "text": "What is my plan?",
                "about": [],
                "tools": [],
                "unsupported_numbers": [],
                "client_id": "first-turn",
                "ended": {"end": "end", "sentence": None},
                "drafts": [],
                "sessions_drafts": [],
                "changes_drafts": [],
            },
            {
                "id": ids[1],
                "role": "coach",
                "text": "Let me look.",
                "about": [],
                # A tool the registry does not know has no label.
                "tools": ["Reading your plan"],
                "unsupported_numbers": [],
                "client_id": None,
                "ended": None,
                "drafts": [],
                "sessions_drafts": [],
                "changes_drafts": [],
            },
            {
                "id": ids[2],
                "role": "coach",
                "text": "A made-up reply.",
                "about": [],
                "tools": [],
                "unsupported_numbers": ["250"],
                "client_id": None,
                "ended": None,
                "drafts": [],
                "sessions_drafts": [],
                "changes_drafts": [],
            },
            {
                "id": ids[3],
                "role": "athlete",
                "text": "And then?",
                "about": [],
                "tools": [],
                "unsupported_numbers": [],
                "client_id": "second-turn",
                "ended": None,
                "drafts": [],
                "sessions_drafts": [],
                "changes_drafts": [],
            },
        ],
    }
    # Never the provider's own form or a tool's result.
    assert "native" not in answer.text
    assert '{"plan": null}' not in answer.text


@pytest.mark.parametrize(
    ("end", "sentence"),
    [
        ("rounds", STOPPED["rounds"]),
        ("time", STOPPED["time"]),
        ("max_tokens", STOPPED["max_tokens"]),
        ("stopped", STOPPED["stopped"]),
        ("closed", STOPPED["closed"]),
        ("refused", FAILED["refused"]),
    ],
)
def test_a_turn_that_did_not_end_well_shows_its_sentence(
    world: World, end: store.TurnEnd, sentence: str
) -> None:
    athlete = an_athlete(world.engine)
    conversation = a_conversation(world.engine, athlete)
    with Session(world.engine) as session, session.begin():
        user = store.append_message(
            session,
            conversation,
            Message(role="user", parts=(Text("Hello"),)),
            now=NOW,
            client_id="a-turn",
        )
        store.end_turn(session, user.id, end, now=NOW)

    (shown,) = world.client.get(f"{CONVERSATIONS}/{conversation}").json()["messages"]

    assert shown["ended"] == {"end": end, "sentence": sentence}


def test_a_conversation_that_is_not_there_is_not_found(world: World) -> None:
    athlete = an_athlete(world.engine)
    other = second_athlete(world.engine, athlete)
    deleted = a_conversation(world.engine, athlete)
    theirs = a_conversation(world.engine, other)
    assert world.client.delete(f"{CONVERSATIONS}/{deleted}").status_code == 204

    for conversation in (deleted, theirs, uuid.uuid7()):
        answer = world.client.get(f"{CONVERSATIONS}/{conversation}")

        assert (answer.status_code, answer.json()) == (404, {"detail": NO_SUCH_CONVERSATION})


def test_no_conversation_is_found_before_the_first_sync(world: World) -> None:
    answer = world.client.get(f"{CONVERSATIONS}/{uuid.uuid7()}")

    assert (answer.status_code, answer.json()) == (404, {"detail": NO_SUCH_CONVERSATION})


# --- DELETE /coach/conversations/{id} -------------------------------------------------------------


def test_a_deleted_conversation_is_not_found_and_not_listed(world: World) -> None:
    athlete = an_athlete(world.engine)
    conversation = a_conversation(world.engine, athlete)
    a_finished_turn(world.engine, conversation, "a", "Hello")

    deleted = world.client.delete(f"{CONVERSATIONS}/{conversation}")

    assert (deleted.status_code, deleted.content) == (204, b"")
    assert deleted.headers["cache-control"] == "no-store"
    assert world.client.get(f"{CONVERSATIONS}/{conversation}").status_code == 404
    assert world.client.get(CONVERSATIONS).json() == {"conversations": []}
    # A second time, it is not found.
    again = world.client.delete(f"{CONVERSATIONS}/{conversation}")
    assert (again.status_code, again.json()) == (404, {"detail": NO_SUCH_CONVERSATION})
    # Its rows are kept.
    with Session(world.engine) as session:
        assert store.user_message_of(session, conversation, "a") is not None


def test_another_athlete_s_conversation_is_not_deleted(world: World) -> None:
    other = second_athlete(world.engine, an_athlete(world.engine))
    theirs = a_conversation(world.engine, other)

    answer = world.client.delete(f"{CONVERSATIONS}/{theirs}")

    assert (answer.status_code, answer.json()) == (404, {"detail": NO_SUCH_CONVERSATION})
    with Session(world.engine) as session:
        assert store.find_conversation(session, other, theirs).id == theirs


def test_a_conversation_is_not_deleted_while_a_turn_runs_in_it(world: World) -> None:
    athlete = an_athlete(world.engine)
    conversation = a_conversation(world.engine, athlete)
    turns = turns_of(world.app)
    assert turns.take(conversation)

    answer = world.client.delete(f"{CONVERSATIONS}/{conversation}")

    assert (answer.status_code, answer.json()) == (409, {"detail": TURN_RUNNING})
    turns.release(conversation)
    assert world.client.delete(f"{CONVERSATIONS}/{conversation}").status_code == 204
    # The delete freed what it took.
    assert not turns.taken(conversation)


# --- the stream: POST /coach/conversations/{id}/messages ------------------------------------------

# What the stand-in's made-up counts give, summed over one call and over two.
ONE_CALL = {
    "input_tokens": STANDIN_USAGE.input_tokens,
    "output_tokens": STANDIN_USAGE.output_tokens,
    "cache_read_tokens": STANDIN_USAGE.cache_read_tokens,
    "cache_write_tokens": STANDIN_USAGE.cache_write_tokens,
}
TWO_CALLS = {key: 2 * value for key, value in ONE_CALL.items()}


@dataclass
class Talk:
    """A conversation of the made-up athlete, ready for a turn."""

    world: World
    athlete: uuid.UUID
    conversation: uuid.UUID

    def send(
        self, text: str = "How is my week going?", client_id: uuid.UUID | None = None
    ) -> tuple[uuid.UUID, list[tuple[str, Any]]]:
        """Send a message and read the whole stream: its client_id and its events."""
        client_id = client_id or uuid.uuid4()
        answer = self.world.client.post(
            messages_url(self.conversation), json={"text": text, "client_id": str(client_id)}
        )
        assert answer.status_code == 200, answer.text
        return client_id, events_of(blocks_of(answer.text))

    def refused(self, body: dict[str, Any]) -> tuple[int, Any]:
        answer = self.world.client.post(messages_url(self.conversation), json=body)
        assert answer.headers["content-type"] == "application/json"
        return answer.status_code, answer.json()

    def shown(self) -> Any:
        return self.world.client.get(f"{CONVERSATIONS}/{self.conversation}").json()

    def free(self) -> bool:
        return not turns_of(self.world.app).taken(self.conversation)


@pytest.fixture
def talk(world: World) -> Talk:
    athlete = an_athlete(world.engine)
    return Talk(world, athlete, a_conversation(world.engine, athlete))


def a_body(text: str = "Hello") -> dict[str, Any]:
    return {"text": text, "client_id": str(uuid.uuid4())}


def test_a_plain_answer_is_streamed_piece_by_piece_and_stored(talk: Talk) -> None:
    standin = provide(
        talk.world.app, [[TextPiece("Ride at "), Alive(), TextPiece("250 W today."), end()]]
    )

    answer = talk.world.client.post(messages_url(talk.conversation), json=a_body("Hello coach"))

    assert answer.status_code == 200
    assert answer.headers["content-type"] == "text/event-stream; charset=utf-8"
    assert answer.headers["cache-control"] == "no-store"
    assert answer.headers["x-accel-buffering"] == "no"
    events = events_of(blocks_of(answer.text))
    shown = talk.shown()
    coach = shown["messages"][1]
    # 250 is not among what the application gave: the prompt's numbers, the day the
    # conversation started and what the athlete wrote.
    assert events == [
        ("text", {"text": "Ride at "}),
        ("text", {"text": "250 W today."}),
        (
            "done",
            {"message_id": coach["id"], "unsupported_numbers": ["250"], "tokens": ONE_CALL},
        ),
    ]
    assert len(standin.calls) == 1
    # The instructions and the tools are those of every turn: with no methodology chosen,
    # the prompt alone.
    assert standin.calls[0].instructions == PROMPT
    assert standin.calls[0].tools == TOOLS.specs
    assert shown["title"] == "Hello coach"
    assert shown["tokens"] == ONE_CALL
    assert [(one["role"], one["text"]) for one in shown["messages"]] == [
        ("athlete", "Hello coach"),
        ("coach", "Ride at 250 W today."),
    ]
    assert coach["unsupported_numbers"] == ["250"]
    assert shown["messages"][0]["ended"] == {"end": "end", "sentence": None}
    assert talk.free()


def test_a_turn_with_tools_says_what_the_coach_reads_and_shows_the_same_afterwards(
    talk: Talk,
) -> None:
    standin = provide(
        talk.world.app,
        [
            [
                TextPiece("Let me look at your plan."),
                ToolCallReady(ToolCall("call-1", "get_plan", {})),
                end("tool_use"),
            ],
            [TextPiece("There is no plan yet."), end()],
        ],
    )

    client_id, events = talk.send("What is planned?")

    shown = talk.shown()
    athlete, looked, replied = shown["messages"]
    assert events == [
        ("text", {"text": "Let me look at your plan."}),
        ("tool", {"label": "Reading your plan"}),
        ("text", {"text": "There is no plan yet."}),
        ("done", {"message_id": replied["id"], "unsupported_numbers": [], "tokens": TWO_CALLS}),
    ]
    # What GET shows agrees with what was streamed.
    assert "".join(data["text"] for name, data in events if name == "text") == (
        looked["text"] + replied["text"]
    )
    assert [data["label"] for name, data in events if name == "tool"] == (
        looked["tools"] + replied["tools"]
    )
    assert athlete["client_id"] == str(client_id)
    assert athlete["ended"] == {"end": "end", "sentence": None}
    assert shown["tokens"] == TWO_CALLS
    # The second call was shown the tool's result, from the real tool.
    (result,) = standin.calls[1].messages[-1].tool_results
    assert result.is_error is False
    assert talk.free()


def test_the_bound_on_tool_rounds_stops_the_turn(make_world: Callable[..., World]) -> None:
    world = make_world(coach_tool_rounds=1, **CONNECTED)
    athlete = an_athlete(world.engine)
    talk = Talk(world, athlete, a_conversation(world.engine, athlete))
    asks: list[Event] = [ToolCallReady(ToolCall("call-1", "get_plan", {})), end("tool_use")]
    provide(world.app, [asks])

    client_id, events = talk.send()

    assert events == [
        ("tool", {"label": "Reading your plan"}),
        ("stopped", {"reason": "rounds", "detail": STOPPED_HERE}),
    ]
    assert turn_end(world.engine, talk.conversation, client_id) == "rounds"
    assert talk.free()


def test_the_bound_on_time_stops_the_turn_and_closes_the_answer(talk: Talk) -> None:
    standin = provide(talk.world.app, [[TextPiece("Never read"), end()]])
    # The turn starts at 0, and every later look at the clock is past its 90 seconds.
    readings = iter([0.0])
    talk.world.app.state.coach_monotonic = lambda: next(readings, 1000.0)

    client_id, events = talk.send()

    assert events == [("stopped", {"reason": "time", "detail": STOPPED_HERE})]
    assert standin.answers[0].closed_early
    assert turn_end(talk.world.engine, talk.conversation, client_id) == "time"
    assert talk.free()


def test_a_reply_cut_at_its_length_limit_stops_the_turn(talk: Talk) -> None:
    provide(talk.world.app, [[TextPiece("A long answer"), end("max_tokens")]])

    client_id, events = talk.send()

    assert events == [
        ("text", {"text": "A long answer"}),
        ("stopped", {"reason": "max_tokens", "detail": STOPPED["max_tokens"]}),
    ]
    assert turn_end(talk.world.engine, talk.conversation, client_id) == "max_tokens"
    assert talk.shown()["messages"][1]["text"] == "A long answer"
    assert talk.free()


@pytest.mark.parametrize(
    ("script", "kind", "wait", "end_stored"),
    [
        (ProviderNotConfigured(), "not_configured", None, None),
        (ProviderAuthError(), "key_refused", None, None),
        (ProviderRateLimited(30), "rate_limited", 30, None),
        (ProviderRateLimited(), "rate_limited", None, None),
        (ProviderOverloaded(), "overloaded", None, None),
        (Fails((TextPiece("Half an"),), ProviderError()), "provider_error", None, None),
        ([end("refused")], "refused", None, "refused"),
    ],
)
def test_a_failed_turn_ends_with_its_error_and_its_sentence(
    talk: Talk, script: Script, kind: FailedKind, wait: int | None, end_stored: str | None
) -> None:
    provide(talk.world.app, [script])

    client_id, events = talk.send()

    assert without_text(events) == [
        ("error", {"kind": kind, "detail": FAILED[kind], "retry_after_seconds": wait})
    ]
    # A provider's failure leaves the turn unfinished, for "Try again".
    assert turn_end(talk.world.engine, talk.conversation, client_id) == end_stored
    assert talk.free()


def without_text(events: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    return [one for one in events if one[0] != "text"]


def test_the_day_s_ceiling_ends_a_new_turn_with_its_error(
    make_world: Callable[..., World],
) -> None:
    world = make_world(coach_turns_per_day=1, **CONNECTED)
    athlete = an_athlete(world.engine)
    talk = Talk(world, athlete, a_conversation(world.engine, athlete))
    standin = provide(world.app, [[TextPiece("Yes."), end()]])
    talk.send()

    _, events = talk.send()

    assert events == [
        ("error", {"kind": "ceiling", "detail": FAILED["ceiling"], "retry_after_seconds": None})
    ]
    assert len(standin.calls) == 1
    assert [one["role"] for one in talk.shown()["messages"]] == ["athlete", "coach"]
    assert talk.free()


def test_a_turn_that_ends_in_an_exception_of_ours_is_interrupted_and_frees_the_conversation(
    talk: Talk, caplog: pytest.LogCaptureFixture
) -> None:
    provide(
        talk.world.app,
        [Fails((TextPiece("So far"),), RuntimeError("a made-up private detail 4321"))],
    )

    with caplog.at_level(logging.WARNING, logger="app.chat"):
        client_id, events = talk.send()

    assert events == [
        ("text", {"text": "So far"}),
        ("error", {"kind": "interrupted", "detail": INTERRUPTED, "retry_after_seconds": None}),
    ]
    # Logged by its type only.
    assert "RuntimeError" in caplog.text
    assert "4321" not in caplog.text
    # Left as stored: unfinished, so the same client_id continues it.
    assert turn_end(talk.world.engine, talk.conversation, client_id) is None
    assert talk.free()


def test_every_kind_of_failure_of_the_loop_has_its_error() -> None:
    assert set(get_args(FailedKind)) | {"interrupted"} == set(get_args(ErrorKind))
    assert set(get_args(StoppedKind)) == set(
        get_args(StoppedEvent.model_fields["reason"].annotation)
    )


def test_the_same_client_id_after_a_finished_turn_is_replayed_without_asking(
    talk: Talk,
) -> None:
    standin = provide(talk.world.app, [[TextPiece("Ride "), TextPiece("easy."), end()]])
    client_id, first = talk.send("Hello")

    _, again = talk.send("Hello, sent twice", client_id)

    # The stored reply comes as one piece; the end is the same.
    assert again == [("text", {"text": "Ride easy."}), first[-1]]
    assert len(standin.calls) == 1
    assert [one["text"] for one in talk.shown()["messages"]] == ["Hello", "Ride easy."]
    assert talk.free()


def test_the_same_client_id_after_an_unfinished_turn_continues_it(talk: Talk) -> None:
    standin = provide(talk.world.app, [ProviderError(), [TextPiece("Here I am."), end()]])
    client_id, first = talk.send("Hello")
    assert first[-1][0] == "error"
    (athlete,) = talk.shown()["messages"]
    assert athlete["ended"] is None

    _, again = talk.send("Hello", client_id)

    shown = talk.shown()
    assert again == [
        ("text", {"text": "Here I am."}),
        (
            "done",
            {
                "message_id": shown["messages"][1]["id"],
                "unsupported_numbers": [],
                "tokens": ONE_CALL,
            },
        ),
    ]
    assert len(standin.calls) == 2
    assert shown["messages"][0]["ended"] == {"end": "end", "sentence": None}


def test_a_new_message_closes_an_unfinished_turn_which_then_replays_as_closed(
    talk: Talk,
) -> None:
    provide(talk.world.app, [ProviderError(), [TextPiece("Yes."), end()]])
    left, _ = talk.send("First")
    talk.send("Second")

    _, replayed = talk.send("First", left)

    assert replayed == [("stopped", {"reason": "closed", "detail": STOPPED["closed"]})]
    first = talk.shown()["messages"][0]
    assert first["ended"] == {"end": "closed", "sentence": STOPPED["closed"]}


def test_a_second_message_while_a_turn_runs_is_refused(talk: Talk) -> None:
    gate = Gate()
    provide(
        talk.world.app,
        [[TextPiece("Thinking"), TextPiece(" done."), end()]],
        gates={(1, 1): gate},
    )

    with talk.world.client.stream("POST", messages_url(talk.conversation), json=a_body()) as answer:
        blocks = blocks_as_read(answer.iter_lines())
        assert next_event(blocks) == ("text", {"text": "Thinking"})
        # The answer waits at its gate: the event came on its own, not at the end.
        assert gate.reached.is_set()
        assert not gate.opened.is_set()

        refused = talk.refused(a_body("Another"))
        deleted = talk.world.client.delete(f"{CONVERSATIONS}/{talk.conversation}")

        gate.open()
        rest = events_of(list(blocks))

    assert refused == (409, {"detail": TURN_RUNNING})
    assert (deleted.status_code, deleted.json()) == (409, {"detail": TURN_RUNNING})
    assert [name for name, _ in rest] == ["text", "done"]
    assert talk.free()


def test_keep_alives_are_sent_while_the_coach_says_nothing(talk: Talk) -> None:
    talk.world.app.state.coach_keep_alive_seconds = 0.02
    gate = Gate()
    provide(talk.world.app, [[TextPiece("Hm"), TextPiece("."), end()]], gates={(1, 1): gate})

    with talk.world.client.stream("POST", messages_url(talk.conversation), json=a_body()) as answer:
        blocks = blocks_as_read(answer.iter_lines())
        # Comments may come before the first text too, while the turn starts.
        assert next_event(blocks) == ("text", {"text": "Hm"})
        # The answer waits at the gate: nothing but comments can come meanwhile.
        assert events_of([next(blocks), next(blocks)]) == [KEEP_ALIVE, KEEP_ALIVE]
        gate.open()
        rest = without_keep_alives(events_of(list(blocks)))

    assert [name for name, _ in rest] == ["text", "done"]
    assert talk.free()


def test_a_message_is_refused_before_any_stream_when_it_cannot_be_answered(
    talk: Talk,
) -> None:
    other = second_athlete(talk.world.engine, talk.athlete)
    theirs = a_conversation(talk.world.engine, other)
    pinned_elsewhere = a_conversation(talk.world.engine, talk.athlete, model="another-model")
    deleted = a_conversation(talk.world.engine, talk.athlete)
    assert talk.world.client.delete(f"{CONVERSATIONS}/{deleted}").status_code == 204
    standin = provide(talk.world.app, [])

    def refused(conversation: uuid.UUID) -> tuple[int, Any]:
        return Talk(talk.world, talk.athlete, conversation).refused(a_body())

    assert refused(uuid.uuid7()) == (404, {"detail": NO_SUCH_CONVERSATION})
    assert refused(theirs) == (404, {"detail": NO_SUCH_CONVERSATION})
    assert refused(deleted) == (404, {"detail": NO_SUCH_CONVERSATION})
    assert refused(pinned_elsewhere) == (409, {"detail": OTHER_MODEL})
    assert OTHER_MODEL == "This conversation was started with another model. Start a new one."

    talk.world.app.state.coach_provider = not_configured
    assert talk.refused(a_body()) == (409, {"detail": NOT_CONNECTED})

    assert standin.calls == []
    assert talk.shown()["messages"] == []


def test_a_message_is_refused_on_another_provider_too(talk: Talk) -> None:
    other = a_conversation(talk.world.engine, talk.athlete, provider="anthropic")
    provide(talk.world.app, [])

    answer = Talk(talk.world, talk.athlete, other).refused(a_body())

    assert answer == (409, {"detail": OTHER_MODEL})


@pytest.mark.parametrize(
    "body",
    [
        {"text": "", "client_id": str(uuid.uuid4())},
        {"text": " \n\t ", "client_id": str(uuid.uuid4())},
        {"text": "a" * 4001, "client_id": str(uuid.uuid4())},
        {"text": "Hello", "client_id": "not-a-uuid"},
        {"text": "Hello"},
        {"client_id": str(uuid.uuid4())},
        {"text": 12, "client_id": str(uuid.uuid4())},
    ],
)
def test_a_message_that_is_not_one_is_refused(talk: Talk, body: dict[str, Any]) -> None:
    standin = provide(talk.world.app, [])

    status_code, _ = talk.refused(body)

    assert status_code == 422
    assert standin.calls == []
    assert talk.free()


def test_a_message_is_trimmed_and_may_be_4000_characters_long(talk: Talk) -> None:
    standin = provide(talk.world.app, [[TextPiece("Read."), end()]])
    text = "a" * 4000

    talk.send(f"  {text}\n")

    assert talk.shown()["messages"][0]["text"] == text
    assert standin.calls[0].messages[-1].text.endswith(f"\n\n{text}")


# --- the coach notes of the methodology chosen ----------------------------------------------------

RECORD = "<!-- Reviewed and accepted by the athlete on 2026-12-08. -->"
FIRST_NOTES = "## Made up\n\nMost of the week is easy, as Seiler wrote. [seiler-2010]"
SECOND_NOTES = "## Also made up\n\n- The hard days are few, as the file sets them. [file]"


def methodologies_with_notes(directory: Path) -> Path:
    """Three made-up methodologies: `first` with notes citing a source by Seiler in 2010,
    `second` with notes of its own, and `plain` with none."""
    first = document()
    first.update(id="first", name="First made-up method")
    first["sources"][0].update(author="Seiler S", year=2010)
    write(directory, first, "first.yaml")
    (directory / "first.coach.md").write_text(f"{RECORD}\n\n{FIRST_NOTES}\n")
    second = document()
    second.update(id="second", name="Second made-up method")
    write(directory, second, "second.yaml")
    (directory / "second.coach.md").write_text(f"{RECORD}\n\n{SECOND_NOTES}\n")
    plain = document()
    plain.update(id="plain", name="Plain made-up method")
    write(directory, plain, "plain.yaml")
    return directory


def with_notes(notes: str) -> str:
    """The instructions with notes, worked out from their definition: the prompt without
    its last line break, a blank line, the heading, a blank line, the notes, one line break."""
    return f"{PROMPT.rstrip()}\n\n{NOTES_HEADING}\n\n{notes}\n"


def choose(engine: Engine, athlete_id: uuid.UUID, methodology_id: str) -> None:
    with Session(engine) as session, session.begin():
        athlete = session.get(Athlete, athlete_id)
        assert athlete is not None
        rules.choose(session, athlete, methodology_id)


@pytest.fixture
def noted(make_world: Callable[..., World], tmp_path: Path) -> Talk:
    """A conversation of an athlete who has chosen nothing yet, with the made-up
    methodologies installed."""
    world = make_world(methodologies_dir=methodologies_with_notes(tmp_path), **CONNECTED)
    provide(world.app, [])
    athlete = an_athlete(world.engine)
    return Talk(world, athlete, a_conversation(world.engine, athlete))


@pytest.mark.parametrize(("chosen", "notes"), [("first", FIRST_NOTES), ("second", SECOND_NOTES)])
def test_the_provider_is_sent_the_notes_of_the_methodology_chosen(
    noted: Talk, chosen: str, notes: str
) -> None:
    standin = provide(noted.world.app, [[TextPiece("Easy."), end()]])
    choose(noted.world.engine, noted.athlete, chosen)

    noted.send()

    assert [call.instructions for call in standin.calls] == [with_notes(notes)]


@pytest.mark.parametrize("chosen", [None, "plain", "no_longer_installed"])
def test_with_no_notes_to_send_the_provider_is_sent_the_prompt_alone(
    noted: Talk, chosen: str | None
) -> None:
    standin = provide(noted.world.app, [[TextPiece("Easy."), end()]])
    if chosen is not None:
        choose(noted.world.engine, noted.athlete, chosen)

    noted.send()

    assert standin.calls[0].instructions.encode() == PROMPT.encode()


def test_two_turns_on_one_methodology_are_sent_the_same_bytes(noted: Talk) -> None:
    standin = provide(
        noted.world.app, [[TextPiece("Easy."), end()], [TextPiece("Still easy."), end()]]
    )
    choose(noted.world.engine, noted.athlete, "first")

    noted.send("How is my week going?")
    noted.send("And the next one?")

    first, second = (call.instructions.encode() for call in standin.calls)
    assert first == second == with_notes(FIRST_NOTES).encode()


def test_a_turn_continued_after_another_methodology_was_chosen_is_sent_its_notes(
    noted: Talk,
) -> None:
    standin = provide(noted.world.app, [ProviderError(), [TextPiece("Here I am."), end()]])
    choose(noted.world.engine, noted.athlete, "first")
    client_id, first = noted.send("Hello")
    assert first[-1][0] == "error"
    choose(noted.world.engine, noted.athlete, "second")

    _, again = noted.send("Hello", client_id)

    assert again[-1][0] == "done"
    assert [call.instructions for call in standin.calls] == [
        with_notes(FIRST_NOTES),
        with_notes(SECOND_NOTES),
    ]


@pytest.mark.parametrize(("chosen", "warned"), [("first", []), ("plain", ["2010"])])
def test_a_year_the_notes_cite_raises_no_number_warning(
    noted: Talk, chosen: str, warned: list[str]
) -> None:
    # The notes of `first` cite [seiler-2010], so the year is among what the coach was
    # shown; `plain` has no notes, and the reply reads no tool.
    provide(noted.world.app, [[TextPiece("Seiler (2010) found it."), end()]])
    choose(noted.world.engine, noted.athlete, chosen)

    _, events = noted.send("Who says so?")

    assert events[-1][0] == "done"
    assert events[-1][1]["unsupported_numbers"] == warned


# --- attach a workout ---------------------------------------------------------------------------

# The week of NOW (Wednesday 3 February 2027) and its Friday.
MONDAY = date(2027, 2, 1)
FRIDAY = date(2027, 2, 5)
LAST_SUNDAY = date(2027, 1, 31)


def planned_sessions(engine: Engine, athlete_id: uuid.UUID, *titles: str) -> list[uuid.UUID]:
    """Planned sessions on FRIDAY, one a title, of one plan of the week of MONDAY."""
    step = ftp_step("work", 3600, (0.6, 0.7), (150, 175))
    return store_plan(
        engine,
        athlete_id,
        MONDAY,
        [Made(FRIDAY, time(7 + at), title, 40.0, step) for at, title in enumerate(titles)],
        made_at=NOW - timedelta(days=3),
    )


def a_planned_session(
    engine: Engine, athlete_id: uuid.UUID, title: str = "Made-up easy ride"
) -> uuid.UUID:
    """A planned session on FRIDAY, of a plan of its own of the week of MONDAY."""
    (session_id,) = planned_sessions(engine, athlete_id, title)
    return session_id


def an_activity(
    engine: Engine, athlete_id: uuid.UUID, name: str | None = None, **values: Any
) -> uuid.UUID:
    """A ride the athlete did on LAST_SUNDAY, with no name unless given one."""
    with Session(engine) as session, session.begin():
        activity = Activity(
            athlete_id=athlete_id,
            intervals_id=f"i{uuid.uuid4().hex[:8]}",
            start_time=datetime(2027, 1, 31, 12, 0, tzinfo=UTC),
            local_date=LAST_SUNDAY,
            sport="bike",
            type="Ride",
            name=name,
            raw={},
            **values,
        )
        session.add(activity)
        session.flush()
        return activity.id


def pointing(*about: tuple[str, uuid.UUID], text: str = "Is this too hard?") -> dict[str, Any]:
    return {
        "text": text,
        "client_id": str(uuid.uuid4()),
        "about": [{"kind": kind, "id": str(id_)} for kind, id_ in about],
    }


def test_a_message_keeps_the_workouts_it_points_at_and_the_coach_is_shown_their_lines(
    talk: Talk,
) -> None:
    standin = provide(talk.world.app, [[TextPiece("Easy enough."), end()]])
    planned = a_planned_session(talk.world.engine, talk.athlete)
    done = an_activity(talk.world.engine, talk.athlete)
    named = an_activity(talk.world.engine, talk.athlete, name="Sunday long ride")
    body = pointing(("activity", done), ("planned_session", planned), ("activity", named))

    answer = talk.world.client.post(messages_url(talk.conversation), json=body)

    assert answer.status_code == 200
    athlete, coach = talk.shown()["messages"]
    # In the order sent; an activity with no name is called as its page calls it.
    assert athlete["about"] == [
        {"kind": "activity", "id": str(done), "day": "2027-01-31", "title": UNTITLED},
        {
            "kind": "planned_session",
            "id": str(planned),
            "day": "2027-02-05",
            "title": "Made-up easy ride",
        },
        {"kind": "activity", "id": str(named), "day": "2027-01-31", "title": "Sunday long ride"},
    ]
    assert coach["about"] == []
    # The athlete's text is the text they typed; the lines are the provider's alone.
    assert athlete["text"] == "Is this too hard?"
    (shown,) = standin.calls[0].messages
    assert shown.text == (
        "This conversation started on Wednesday 2027-02-03, on the athlete's calendar.\n\n"
        f'The athlete points at the activity "Untitled" of Sunday 2027-01-31 (id {done}).\n'
        'The athlete points at the planned session "Made-up easy ride" of Friday 2027-02-05'
        f" (id {planned}).\n"
        f'The athlete points at the activity "Sunday long ride" of Sunday 2027-01-31'
        f" (id {named}).\n\n"
        "Is this too hard?"
    )


def test_a_message_that_points_at_nothing_shows_none_and_may_leave_about_out(
    talk: Talk,
) -> None:
    provide(talk.world.app, [[TextPiece("Fine."), end()], [TextPiece("Yes."), end()]])

    talk.send("Hello")
    answer = talk.world.client.post(messages_url(talk.conversation), json=pointing())

    assert answer.status_code == 200
    assert [one["about"] for one in talk.shown()["messages"]] == [[], [], [], []]


def test_a_workout_that_is_not_there_refuses_the_message_and_stores_nothing(
    make_world: Callable[..., World],
) -> None:
    world = make_world(coach_turns_per_day=1, **CONNECTED)
    athlete = an_athlete(world.engine)
    talk = Talk(world, athlete, a_conversation(world.engine, athlete))
    other = second_athlete(world.engine, athlete)
    standin = provide(world.app, [[TextPiece("Yes."), end()]])
    planned, deleted = planned_sessions(world.engine, athlete, "Made-up easy ride", "Deleted")
    edited(world.engine, deleted, status="deleted", origin="manual")
    gone = an_activity(world.engine, athlete, deleted_at=NOW)
    theirs = an_activity(world.engine, other, name="Their ride")
    their_session = a_planned_session(world.engine, other, "Their ride")

    refusals = [
        pointing(("planned_session", uuid.uuid7())),
        pointing(("activity", uuid.uuid7())),
        pointing(("planned_session", deleted)),
        pointing(("activity", gone)),
        pointing(("activity", theirs)),
        pointing(("planned_session", their_session)),
        # A planned session's id is not an activity's.
        pointing(("activity", planned)),
        # One gone among those that are there.
        pointing(("planned_session", planned), ("activity", gone)),
    ]
    for body in refusals:
        assert talk.refused(body) == (404, {"detail": WORKOUT_GONE}), body

    assert WORKOUT_GONE == "A workout attached to this message is no longer there"
    assert standin.calls == []
    assert talk.shown()["messages"] == []
    assert talk.free()
    # No turn was counted: the one turn of the day is still there, and the session that
    # is there may be pointed at.
    assert world.client.get(COACH).json()["turns_today"] == 0
    answer = world.client.post(
        messages_url(talk.conversation), json=pointing(("planned_session", planned))
    )
    assert events_of(blocks_of(answer.text))[-1][0] == "done"


@pytest.mark.parametrize(
    "about",
    [
        [{"kind": "activity", "id": str(uuid.uuid7())} for _ in range(4)],
        [{"kind": "activity", "id": "019a5f80-2e31-7c20-8d32-4f5a6b7c8d02"}] * 2,
        [{"kind": "event", "id": str(uuid.uuid7())}],
        [{"kind": "activity", "id": "not-a-uuid"}],
        [{"kind": "activity"}],
        {"kind": "activity", "id": str(uuid.uuid7())},
    ],
)
def test_a_message_that_points_at_too_many_or_one_twice_is_refused(talk: Talk, about: Any) -> None:
    standin = provide(talk.world.app, [])

    status_code, _ = talk.refused({"text": "Hello", "client_id": str(uuid.uuid4()), "about": about})

    assert status_code == 422
    assert standin.calls == []
    assert talk.shown()["messages"] == []
    assert talk.free()


def test_three_workouts_are_taken_in_their_order(talk: Talk) -> None:
    provide(talk.world.app, [[TextPiece("Yes."), end()]])
    planned = a_planned_session(talk.world.engine, talk.athlete)
    first = an_activity(talk.world.engine, talk.athlete, name="One")
    second = an_activity(talk.world.engine, talk.athlete, name="Two")
    body = pointing(("planned_session", planned), ("activity", first), ("activity", second))

    assert talk.world.client.post(messages_url(talk.conversation), json=body).status_code == 200
    assert [one["id"] for one in talk.shown()["messages"][0]["about"]] == [
        str(planned),
        str(first),
        str(second),
    ]


def test_a_message_sent_again_keeps_the_workouts_stored_whatever_it_carries(
    talk: Talk,
) -> None:
    standin = provide(talk.world.app, [[TextPiece("Easy enough."), end()]])
    planned = a_planned_session(talk.world.engine, talk.athlete)
    body = pointing(("planned_session", planned))
    first = talk.world.client.post(messages_url(talk.conversation), json=body)
    assert first.status_code == 200
    stored = talk.shown()["messages"][0]["about"]
    # The session is renamed, then deleted: what the message pointed at stays as it was.
    edited(talk.world.engine, planned, title="Renamed ride")
    edited(talk.world.engine, planned, status="deleted", origin="manual")

    for again in (
        {**body, "about": []},
        {**body, "about": [{"kind": "activity", "id": str(uuid.uuid7())}]},
        body,
    ):
        answer = talk.world.client.post(messages_url(talk.conversation), json=again)
        assert answer.status_code == 200
        assert events_of(blocks_of(answer.text))[-1] == events_of(blocks_of(first.text))[-1]

    assert len(standin.calls) == 1
    (athlete, _) = talk.shown()["messages"]
    assert athlete["about"] == stored
    assert stored[0]["title"] == "Made-up easy ride"
