"""The stream of a turn against a real server (spec 15; step C1 of the coach).

The application runs in uvicorn on a free port of this machine, as
`tests/scripts/test_call_job.py` runs it, on the test database, with the
stand-in provider on `app.state`; the client is `httpx2` over a real socket.
So the whole middleware stack and the server's own way of telling a closed
connection are what is tested here. Every athlete and reply is made up, and
nothing reaches a model's API.

How a closed connection reaches the turn in this stack: uvicorn speaks ASGI
2.3 for HTTP, so Starlette's streaming response listens for `http.disconnect`
beside the body and cancels the body when it comes; `TurnResponse` then sets
the turn's stop, which the loop asks for at the provider's next event.
"""

import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx2
import pytest
import uvicorn
from fastapi import FastAPI
from sqlalchemy import Engine

from app.chat.contract import Alive, Event, TextPiece
from app.main import create_app
from tests.api.coach_made_up import (
    CONNECTED,
    KEEP_ALIVE,
    NOW,
    Gate,
    a_conversation,
    an_athlete,
    blocks_as_read,
    events_of,
    join_turns,
    messages_url,
    next_event,
    provide,
    stored_messages,
    turn_end,
    turns_of,
    until,
)
from tests.chat.standin import end
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

DOCKERFILE = Path(__file__).resolve().parents[3] / "Dockerfile"


@dataclass
class Served:
    app: FastAPI
    address: str


@pytest.fixture
def serve(migrated_database: str) -> Iterator[Callable[[], Served]]:
    """Start the application, connected to the stand-in, on this machine."""
    running: list[tuple[uvicorn.Server, threading.Thread, FastAPI]] = []

    def start() -> Served:
        app = create_app(make_settings(database_url=migrated_database, **CONNECTED))
        app.state.clock = lambda: NOW
        config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not server.started:
            assert time.monotonic() < deadline, "the application did not start"
            time.sleep(0.01)
        running.append((server, thread, app))
        port = server.servers[0].sockets[0].getsockname()[1]
        return Served(app, f"http://127.0.0.1:{port}")

    yield start
    for server, thread, app in running:
        join_turns(app)
        server.should_exit = True
        thread.join()


@pytest.fixture
def client() -> Iterator[httpx2.Client]:
    with httpx2.Client(timeout=10) as made:
        yield made


def logged_in(client: httpx2.Client, served: Served) -> None:
    answer = client.post(f"{served.address}/api/v1/auth/login", json={"password": TEST_PASSWORD})
    assert answer.is_success


# A text, then (at a gate the test opens) a provider that keeps thinking for far longer
# than any test waits: 2,000 events 20 ms apart, 40 s. Only a stop ends it sooner.
THINKING: list[Event] = [TextPiece("So far, "), *[Alive()] * 2000, end()]


def test_a_closed_connection_stops_the_turn_and_keeps_its_text(
    serve: Callable[[], Served], client: httpx2.Client, engine: Engine
) -> None:
    served = serve()
    athlete = an_athlete(engine)
    conversation = a_conversation(engine, athlete)
    gate = Gate()
    standin = provide(served.app, [THINKING], gates={(1, 1): gate}, paced_from=1, pace_seconds=0.02)
    logged_in(client, served)
    client_id = uuid.uuid4()
    turns = turns_of(served.app)

    with client.stream(
        "POST",
        f"{served.address}{messages_url(conversation)}",
        json={"text": "How is my week?", "client_id": str(client_id)},
    ) as answer:
        assert answer.status_code == 200
        assert answer.headers["content-type"] == "text/event-stream; charset=utf-8"
        assert answer.headers["cache-control"] == "no-store"
        assert answer.headers["x-accel-buffering"] == "no"
        blocks = blocks_as_read(answer.iter_lines())
        assert next_event(blocks) == ("text", {"text": "So far, "})
        # The first event came through every middleware while the provider still
        # waits to send the second: nothing holds the body back.
        assert gate.reached.is_set()
        assert not gate.opened.is_set()
        assert turns.taken(conversation)
    # The connection is closed with the stream unread, as a closed tab or Stop does.
    client.close()
    closed_at = time.monotonic()
    gate.open()

    until(lambda: standin.answers[0].closed_early, "the provider's answer is closed")
    until(lambda: not turns.taken(conversation), "the conversation is free")
    join_turns(served.app)
    took = time.monotonic() - closed_at

    assert turn_end(engine, conversation, client_id) == "stopped"
    user, stopped = stored_messages(engine, athlete, conversation)
    assert user.client_id == str(client_id)
    assert (stopped.message.stop_reason, stopped.message.text) == ("stopped", "So far, ")
    # Far fewer of the provider's events were read than it had: it was stopped.
    assert len(standin.calls) == 1
    assert took < 5


def test_events_come_one_by_one_with_keep_alives_between_through_a_real_server(
    serve: Callable[[], Served], client: httpx2.Client, engine: Engine
) -> None:
    served = serve()
    served.app.state.coach_keep_alive_seconds = 0.05
    athlete = an_athlete(engine)
    conversation = a_conversation(engine, athlete)
    gate = Gate()
    provide(
        served.app,
        [[TextPiece("Easy "), TextPiece("week."), end()]],
        gates={(1, 1): gate},
    )
    logged_in(client, served)

    with client.stream(
        "POST",
        f"{served.address}{messages_url(conversation)}",
        json={"text": "How is my week?", "client_id": str(uuid.uuid4())},
    ) as answer:
        blocks = blocks_as_read(answer.iter_lines())
        assert next_event(blocks) == ("text", {"text": "Easy "})
        # While the provider waits, only comments come, and they come on their own.
        assert events_of([next(blocks)]) == [KEEP_ALIVE]
        assert not gate.opened.is_set()
        gate.open()
        rest = [one for one in events_of(list(blocks)) if one != KEEP_ALIVE]

    assert [name for name, _ in rest] == ["text", "done"]
    assert rest[0] == ("text", {"text": "week."})
    assert not turns_of(served.app).taken(conversation)


def test_production_runs_one_process() -> None:
    """The lock of a running turn lives in the process (`CoachTurns`): it holds only while
    production serves from one process. Several workers would let two turns run in one
    conversation at once. Change this only with a lock that every process sees."""
    lines = DOCKERFILE.read_text().splitlines()
    start = next(
        i for i, line in enumerate(lines) if line.startswith("FROM ") and " AS production" in line
    )
    (command,) = [line for line in lines[start:] if line.startswith("CMD ")]

    assert "uvicorn app.main:create_app" in command
    assert not re.search(r"--workers\b", command), (
        "The production image starts uvicorn with several workers, but a running turn of "
        "the coach is locked in its process only (app/api/coach_stream.py)."
    )
