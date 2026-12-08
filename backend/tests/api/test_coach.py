"""The coach's JSON routes (spec 15, 16; step C1 of the coach), on the test database with
the stand-in provider on `app.state`. Every athlete, conversation and reply is made up."""

import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.coach import (
    NEVER_SENT,
    NO_SUCH_CONVERSATION,
    NOT_CONNECTED,
    SENT_ALWAYS,
    SENT_BY_TOOL,
    TURN_RUNNING,
    sent_to_provider,
)
from app.chat import store
from app.chat.contract import (
    ChatProvider,
    Message,
    ProviderNotConfigured,
    Text,
    ToolCall,
    ToolResult,
    Usage,
)
from app.chat.sentences import FAILED, STOPPED
from app.chat.tools import TOOLS
from app.main import create_app
from tests.api.coach_made_up import (
    CONNECTED,
    CONVERSATIONS,
    NOW,
    a_conversation,
    an_athlete,
    join_turns,
    provide,
    turns_of,
)
from tests.chat.standin import MODEL, NAME
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

COACH = "/api/v1/coach"


@dataclass
class World:
    client: TestClient
    app: FastAPI
    engine: Engine


@pytest.fixture
def make_world(migrated_database: str, engine: Engine) -> Iterator[Callable[..., World]]:
    """Make the application on the test database, logged in, its clock at `NOW`."""
    opened: list[tuple[TestClient, FastAPI]] = []

    def make(*, logged_in: bool = True, **settings: object) -> World:
        app = create_app(make_settings(database_url=migrated_database, **settings))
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

    answers = [
        world.client.get(COACH),
        world.client.get(CONVERSATIONS),
        world.client.post(CONVERSATIONS),
        world.client.get(f"{CONVERSATIONS}/{some}"),
        world.client.delete(f"{CONVERSATIONS}/{some}"),
    ]

    assert [one.status_code for one in answers] == [401] * 5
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
        "claude-opus-5-5",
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
    other = an_athlete(world.engine, "Another Athlete")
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
                "tools": [],
                "unsupported_numbers": [],
                "client_id": "first-turn",
                "ended": {"end": "end", "sentence": None},
            },
            {
                "id": ids[1],
                "role": "coach",
                "text": "Let me look.",
                # A tool the registry does not know has no label.
                "tools": ["Reading your plan"],
                "unsupported_numbers": [],
                "client_id": None,
                "ended": None,
            },
            {
                "id": ids[2],
                "role": "coach",
                "text": "A made-up reply.",
                "tools": [],
                "unsupported_numbers": ["250"],
                "client_id": None,
                "ended": None,
            },
            {
                "id": ids[3],
                "role": "athlete",
                "text": "And then?",
                "tools": [],
                "unsupported_numbers": [],
                "client_id": "second-turn",
                "ended": None,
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
    other = an_athlete(world.engine, "Another Athlete")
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
    an_athlete(world.engine)
    other = an_athlete(world.engine, "Another Athlete")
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
