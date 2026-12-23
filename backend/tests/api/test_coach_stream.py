"""The worker thread of the coach's turn (`app.api.coach_stream`), without a database."""

import asyncio
import contextvars
import threading
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from app.api.coach_stream import CoachTurns, Outcome, TurnStream
from app.chat.loop import TurnEvent
from app.words.wording import current_language, speaking


class Inheriting(threading.Thread):
    """A thread that takes the context of the one that makes it, as Python can be started
    to make them all (`thread_inherit_context`)."""

    def __init__(self, **given: Any) -> None:
        super().__init__(**given, context=contextvars.copy_context())


def test_a_turn_speaks_english_even_in_a_thread_that_takes_the_requests_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spoken: list[str] = []

    def run(_stop: Callable[[], bool]) -> Iterator[TurnEvent]:
        spoken.append(current_language())
        yield from ()

    def encode(_event: Outcome) -> bytes:
        return b"the end"

    async def a_request() -> list[bytes]:
        stream = TurnStream(
            turns=CoachTurns(),
            conversation_id=uuid.uuid7(),
            run=run,
            encode=encode,
            keep_alive_seconds=5,
        )
        with speaking("pt"):
            stream.start()
            read = [item async for item in stream.body()]
            # The request itself goes on in its own language.
            spoken.append(current_language())
        return read

    monkeypatch.setattr("app.api.coach_stream.threading.Thread", Inheriting)

    assert asyncio.run(a_request()) == [b"the end"]
    assert spoken == ["en", "pt"]
