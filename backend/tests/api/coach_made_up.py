"""What the tests of the coach's routes share: a made-up world on the test database, the
stand-in provider on `app.state`, a way to make it wait, and a reader of event streams.

Every athlete, conversation and reply here is made up. Nothing reaches a model's
API: the provider on `app.state` is the stand-in of `tests.chat.standin`.
"""

import json
import threading
import time
import uuid
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.coach_stream import CoachTurns
from app.chat import store
from app.chat.contract import Event, Message, ToolSpec
from app.db.models import Athlete
from tests.chat.standin import MODEL, NAME, Script, StandIn, Stream

# Wednesday 3 February 2027, 18:00 in UTC: 15:00 in São Paulo.
NOW = datetime(2027, 2, 3, 18, 0, tzinfo=UTC)
SAO_PAULO = "America/Sao_Paulo"

# The settings of a coach that is connected. The key is made up and never used:
# the provider is replaced by the stand-in, whose model is this one.
CONNECTED: dict[str, object] = {
    "coach_provider": "anthropic",
    "anthropic_api_key": "a-made-up-key-that-is-never-sent",
    "coach_model": MODEL,
}

CONVERSATIONS = "/api/v1/coach/conversations"

# How long a test waits for something the server does by itself.
WAIT_SECONDS = 5.0


def messages_url(conversation_id: uuid.UUID) -> str:
    return f"{CONVERSATIONS}/{conversation_id}/messages"


# --- a stand-in that waits where the test says --------------------------------------------------


@dataclass
class Gate:
    """A point an answer waits at until the test opens it."""

    reached: threading.Event = field(default_factory=threading.Event)
    opened: threading.Event = field(default_factory=threading.Event)

    def pass_through(self) -> None:
        self.reached.set()
        if not self.opened.wait(WAIT_SECONDS * 2):
            raise TimeoutError("the test never opened the gate")

    def open(self) -> None:
        self.opened.set()


class Paced:
    """A `ChatProvider` over a stand-in, whose answers may wait at gates and may go slowly.

    `gates` maps (the answer's number from 1, the events read before it) to the
    gate that event waits at. From event `paced_from` of every answer on, each
    event comes `pace_seconds` after the one before, as a provider that keeps
    thinking would send them.
    """

    def __init__(
        self,
        standin: StandIn,
        *,
        gates: dict[tuple[int, int], Gate] | None = None,
        paced_from: int | None = None,
        pace_seconds: float = 0.0,
    ) -> None:
        self.standin = standin
        self.gates = gates or {}
        self.paced_from = paced_from
        self.pace_seconds = pace_seconds

    @property
    def name(self) -> str:
        return self.standin.name

    def answer(
        self,
        instructions: str,
        tools: Sequence[ToolSpec],
        messages: Sequence[Message],
        max_output_tokens: int,
    ) -> PacedStream:
        inner = self.standin.answer(instructions, tools, messages, max_output_tokens)
        return PacedStream(self, len(self.standin.calls), inner)


class PacedStream:
    def __init__(self, paced: Paced, number: int, inner: Stream) -> None:
        self._paced = paced
        self._number = number
        self._inner = inner
        self._read = 0

    def __iter__(self) -> Iterator[Event]:
        return self

    def __next__(self) -> Event:
        gate = self._paced.gates.get((self._number, self._read))
        if gate is not None:
            gate.pass_through()
        if self._paced.paced_from is not None and self._read >= self._paced.paced_from:
            time.sleep(self._paced.pace_seconds)
        self._read += 1
        return next(self._inner)

    def close(self) -> None:
        self._inner.close()


def provide(app: FastAPI, script: Sequence[Script], **pacing: Any) -> StandIn:
    """Put a stand-in answering `script` on the application, and give it back."""
    standin = StandIn(script)
    provider = Paced(standin, **pacing) if pacing else standin
    app.state.coach_provider = lambda: provider
    return standin


# --- made-up rows ---------------------------------------------------------------------------------


def an_athlete(engine: Engine, name: str = "Test Athlete") -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name=name, timezone=SAO_PAULO)
        session.add(athlete)
        session.flush()
        return athlete.id


def a_conversation(
    engine: Engine,
    athlete_id: uuid.UUID,
    *,
    provider: str = NAME,
    model: str = MODEL,
    started_at: datetime = NOW,
) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return store.start_conversation(
            session, athlete_id, provider=provider, model=model, now=started_at
        ).id


def turn_end(engine: Engine, conversation_id: uuid.UUID, client_id: uuid.UUID) -> str | None:
    with Session(engine) as session:
        stored = store.user_message_of(session, conversation_id, str(client_id))
        assert stored is not None
        return stored.turn_end


def stored_messages(engine: Engine, athlete_id: uuid.UUID, conversation_id: uuid.UUID) -> Any:
    with Session(engine) as session:
        return store.read_conversation(session, athlete_id, conversation_id).messages


# --- event streams --------------------------------------------------------------------------------

KEEP_ALIVE = ("keep-alive", None)


def events_of(blocks: Iterable[str]) -> list[tuple[str, Any]]:
    """The events of a stream's blocks, each block the lines between two blank lines: a
    name and its data read as JSON, or `KEEP_ALIVE` for a comment."""
    events: list[tuple[str, Any]] = []
    for block in blocks:
        if block.startswith(":"):
            assert block == ": keep-alive", block
            events.append(KEEP_ALIVE)
            continue
        name, data = block.split("\n")
        assert name.startswith("event: "), block
        assert data.startswith("data: "), block
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def blocks_of(text: str) -> list[str]:
    """The blocks of a whole stream."""
    assert text.endswith("\n\n") or text == "", text
    return [block for block in text.split("\n\n") if block]


def blocks_as_read(lines: Iterator[str]) -> Iterator[str]:
    """The blocks of a stream read line by line, each as soon as its blank line came."""
    block: list[str] = []
    for line in lines:
        if line:
            block.append(line)
            continue
        if block:
            yield "\n".join(block)
            block = []


def next_event(blocks: Iterator[str]) -> tuple[str, Any]:
    """The next event read that is not a keep-alive."""
    for block in blocks:
        (event,) = events_of([block])
        if event != KEEP_ALIVE:
            return event
    raise AssertionError("the stream ended before another event")


def without_keep_alives(events: list[tuple[str, Any]]) -> list[tuple[str, Any]]:
    return [one for one in events if one != KEEP_ALIVE]


def turns_of(app: FastAPI) -> CoachTurns:
    turns: CoachTurns = app.state.coach_turns
    return turns


def join_turns(app: FastAPI) -> None:
    """Wait for every turn's thread to end, and fail if one does not."""
    for thread in turns_of(app).threads():
        thread.join(WAIT_SECONDS)
        assert not thread.is_alive(), "a turn's thread is still running"


def until(condition: Any, what: str) -> None:
    """Wait for `condition()` to hold, at most `WAIT_SECONDS`, looking every 10 ms."""
    deadline = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < deadline, f"not within {WAIT_SECONDS} s: {what}"
        time.sleep(0.01)
