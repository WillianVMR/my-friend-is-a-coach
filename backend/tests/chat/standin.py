"""A stand-in for a model provider, scripted answer by answer, for the coach's tests.

Each call of `answer` takes the next scripted answer:

- a list of events, yielded one by one as the call's stream is read (`Alive`
  included, between any two);
- an exception, raised by the call itself, before any stream;
- a `Fails`, whose events are yielded and whose error is raised after them.

The stand-in records every call it got (`calls`), copied when it was made, and,
for each answer, whether its stream was read to the end or was closed first
(`answers`). Asking for an answer that was not scripted fails the test. Nothing
here reaches a network; every event is made up by the test.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

import pytest

from app.chat.contract import JSON, AnswerEnd, Event, Message, ProviderStop, ToolSpec, Usage

NAME = "standin"
MODEL = "standin-model"

# Made-up counts of a call.
USAGE = Usage(input_tokens=100, output_tokens=20, cache_read_tokens=80, cache_write_tokens=0)


def end(
    stop_reason: ProviderStop = "end",
    *,
    usage: Usage = USAGE,
    native: JSON = None,
    model: str = MODEL,
) -> AnswerEnd:
    """The end of an answer, with made-up counts unless given."""
    return AnswerEnd(stop_reason=stop_reason, usage=usage, native=native, model=model)


@dataclass(frozen=True)
class Fails:
    """An answer that yields `events` and then raises `error`."""

    events: tuple[Event, ...]
    error: Exception


type Script = Sequence[Event] | Exception | Fails


@dataclass(frozen=True)
class Call:
    """What one call of the stand-in was given."""

    instructions: str
    tools: tuple[ToolSpec, ...]
    messages: tuple[Message, ...]
    max_output_tokens: int


@dataclass
class Answered:
    """How the stream of one answer was used: read to its end (past its last event, or
    to its error), or closed before its last event was read or its error raised."""

    ended: bool = False
    closed_early: bool = False


@dataclass
class StandIn:
    """A `ChatProvider` that answers from its script."""

    script: Sequence[Script]
    calls: list[Call] = field(default_factory=list)
    answers: list[Answered] = field(default_factory=list)

    @property
    def name(self) -> str:
        return NAME

    def answer(
        self,
        instructions: str,
        tools: Sequence[ToolSpec],
        messages: Sequence[Message],
        max_output_tokens: int,
    ) -> Stream:
        asked = len(self.calls) + 1
        if asked > len(self.script):
            pytest.fail(
                f"The stand-in provider was asked for answer {asked}, "
                f"but only {len(self.script)} were scripted."
            )
        self.calls.append(Call(instructions, tuple(tools), tuple(messages), max_output_tokens))
        scripted = self.script[asked - 1]
        if isinstance(scripted, Exception):
            self.answers.append(Answered(ended=True))
            raise scripted
        answered = Answered()
        self.answers.append(answered)
        if isinstance(scripted, Fails):
            return Stream(scripted.events, scripted.error, answered)
        return Stream(tuple(scripted), None, answered)


class Stream:
    """The events of one scripted answer, which records into `answered` how it was used."""

    def __init__(
        self, events: tuple[Event, ...], error: Exception | None, answered: Answered
    ) -> None:
        self._events = iter(events)
        self._left = len(events)
        self._error = error
        self._answered = answered
        self._closed = False

    def __iter__(self) -> Iterator[Event]:
        return self

    def __next__(self) -> Event:
        if self._closed or self._answered.ended:
            raise StopIteration
        if self._left:
            self._left -= 1
            return next(self._events)
        self._answered.ended = True
        if self._error is not None:
            raise self._error
        raise StopIteration

    def close(self) -> None:
        """Stop the answer. Closed with an event still to read, or its error still to be
        raised, it was closed early; closed once its last event was read, it ended."""
        if not self._closed and not self._answered.ended:
            if self._left or self._error is not None:
                self._answered.closed_early = True
            else:
                self._answered.ended = True
        self._closed = True
