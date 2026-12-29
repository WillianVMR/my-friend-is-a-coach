"""The worker thread of the coach's turn (`app.api.coach_stream`), without a database."""

import asyncio
import contextvars
import threading
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from app.api.coach import encode_in_the_requests_language
from app.api.coach_stream import CoachTurns, Interrupted, Outcome, RunTurn, TurnStream
from app.chat.loop import Reading, Stopped, TextOut, TurnEvent
from app.words.catalog import Catalogs, Entry
from app.words.wording import current_language, own_catalogs, speaking, using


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


# --- the events in the language of the request (step 11 of the languages) -----------------------


def streamed(run: RunTurn, catalogs: Catalogs) -> list[str]:
    """What a request that speaks Portuguese with these catalogs reads of a turn."""

    async def a_request() -> list[bytes]:
        with using(catalogs), speaking("pt"):
            stream = TurnStream(
                turns=CoachTurns(),
                conversation_id=uuid.uuid7(),
                run=run,
                encode=encode_in_the_requests_language(),
                keep_alive_seconds=5,
            )
            stream.start()
            return [item async for item in stream.body()]

    return [item.decode() for item in asyncio.run(a_request())]


@pytest.mark.parametrize("thread", [threading.Thread, Inheriting])
def test_a_label_and_a_turns_end_are_in_the_requests_language_and_the_turn_in_english(
    monkeypatch: pytest.MonkeyPatch, thread: type[threading.Thread]
) -> None:
    """Whether a thread takes the context of the one that makes it or not."""
    spoken: list[str] = []

    def run(_stop: Callable[[], bool]) -> Iterator[TurnEvent]:
        # What the turn does after an event was written is in English again.
        for event in (
            Reading(label="Reading your week"),
            # The coach's words, even where they are an entry's.
            TextOut(text="Reading your week"),
            Stopped(reason="stopped"),
        ):
            spoken.append(current_language())
            yield event
        spoken.append(current_language())

    monkeypatch.setattr("app.api.coach_stream.threading.Thread", thread)

    assert streamed(run, own_catalogs()) == [
        'event: tool\ndata: {"label":"Lendo sua semana"}\n\n',
        'event: text\ndata: {"text":"Reading your week"}\n\n',
        'event: stopped\ndata: {"reason":"stopped","detail":"Você interrompeu o treinador."}\n\n',
    ]
    assert spoken == ["en"] * 4


def test_the_events_are_worded_with_the_catalogs_of_the_request() -> None:
    made_up = Catalogs([Entry(en="Looking", pt="Olhando", es="Mirando")])

    def run(_stop: Callable[[], bool]) -> Iterator[TurnEvent]:
        yield Reading(label="Looking")
        yield Stopped(reason="stopped")

    said, _ = streamed(run, made_up)

    assert said == 'event: tool\ndata: {"label":"Olhando"}\n\n'


def test_the_error_of_a_turn_that_fails_is_in_the_requests_language() -> None:
    def run(_stop: Callable[[], bool]) -> Iterator[TurnEvent]:
        yield from ()
        raise RuntimeError("made up")

    (said,) = streamed(run, own_catalogs())

    with speaking("pt"):
        assert said == encode_in_the_requests_language()(Interrupted()).decode()
    assert "A resposta do treinador foi interrompida por um erro no servidor" in said
