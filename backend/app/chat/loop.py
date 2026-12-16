"""The coach's turn: one athlete message, answered (spec 15; step C1 of the coach).

`run_turn` is a generator of our own events (`TurnEvent`), which the route of a
later piece turns into a stream. Everything it needs is passed in; nothing is
read from a global.

How a turn goes:

- A turn is named by the `client_id` of the athlete's message. Sent again, a
  finished turn is replayed from what is stored, asking nothing of the
  provider; an unfinished one is continued from what is stored. The text sent
  with a stored `client_id`, and the workouts it points at, are ignored: the
  stored ones stand.
- A new `client_id` is refused when the athlete's ceiling of turns for the day
  is reached, storing nothing. Else an unfinished last turn is closed first
  (each tool call with no result gets an error result, and the turn ends
  `closed`), then the athlete's message is stored, and the first one of a
  conversation names it.
- The provider is shown the conversation as `app.chat.shown` gives it, with the
  tools and the stable instructions. Its text is passed on as it comes. When
  its answer ends, the assistant message is stored whole in one short
  transaction. Its tool calls are run one after another, each result stored as
  a tool message of its own as soon as it exists, so a cut loses none and a
  continuation runs only the missing ones. Then the provider is asked again.
- It ends when the provider ends (`end`: the number check runs and its outcome
  is stored on that last message; `max_tokens`; `refused`), or at a bound: the
  tool rounds of the turn as stored, or the time of this request. When the time
  is up, or the consumer closes the generator (a closed connection), the
  provider's answer is closed, the text received so far is stored as a
  `stopped` message, every tool call left without a result gets an error
  result, so the history a provider is sent stays whole, and the turn ends.
- `should_stop`, asked at every event of the provider and between two tool
  calls, stops the turn the same way as a close, and the request ends with the
  athlete's stop.
- A provider's failure ends the request and leaves the turn unfinished: its
  text is not stored, and the same `client_id` continues it.

No database connection is held while the provider is asked or while an event
is yielded: every read and write is a short session of its own, opened and
closed between the two. Only a provider's failure, the consumer's close and the
bounds are handled here; any other exception goes up, leaving the turn as
stored, which the same `client_id` continues.
"""

import json
import logging
import uuid
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.athlete.thresholds import today_of
from app.chat import store
from app.chat.contract import (
    Alive,
    AnswerEnd,
    ChatProvider,
    EventStream,
    Message,
    Part,
    ProviderAuthError,
    ProviderFailure,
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
from app.chat.numbers import reply_of, unsupported_numbers
from app.chat.sentences import (
    BAD_ARGUMENTS,
    FAILED,
    NOT_RUN,
    ONE_BRIEF,
    STOPPED,
    TOOL_FAILED,
    UNKNOWN_TOOL,
    FailedKind,
    StoppedKind,
)
from app.chat.shown import shown
from app.chat.tool import Registry, Tool, ToolContext, ToolRefusal
from app.db.models import Athlete
from app.methodology.loader import LoadedMethodology
from app.methodology.threshold_tests import LoadedThresholdTests

logger = logging.getLogger("app.chat")

# A short database session, opened and closed by a `with` block.
type Sessions = Callable[[], AbstractContextManager[Session]]


# --- the events of a turn -------------------------------------------------------------------


@dataclass(frozen=True)
class TextOut:
    """A piece of the coach's reply."""

    text: str


@dataclass(frozen=True)
class Reading:
    """The coach is running a tool, named by its label."""

    label: str


@dataclass(frozen=True)
class Done:
    """The coach finished: its last message's id, the numbers of the turn's reply nothing
    supports, and the tokens of every provider call of the turn, summed."""

    message_id: uuid.UUID
    unsupported_numbers: tuple[str, ...]
    usage: Usage


@dataclass(frozen=True)
class Stopped:
    """The turn stopped before the coach finished, and why, with its fixed sentence."""

    reason: StoppedKind

    @property
    def sentence(self) -> str:
        return STOPPED[self.reason]


@dataclass(frozen=True)
class Failed:
    """The turn failed, and why, with its fixed sentence and, for a rate limit, the wait
    in whole seconds when the provider said it."""

    kind: FailedKind
    retry_after_seconds: int | None = None

    @property
    def sentence(self) -> str:
        return FAILED[self.kind]


type TurnEvent = TextOut | Reading | Done | Stopped | Failed


@dataclass(frozen=True)
class Bounds:
    """The bounds of a turn: tool rounds over the turn as stored, seconds of this request,
    output tokens of one provider call, and turns the athlete may start in a day."""

    tool_rounds: int
    seconds: float
    max_output_tokens: int
    turns_per_day: int


def _failed(error: ProviderFailure) -> Failed:
    if isinstance(error, ProviderNotConfigured):
        return Failed("not_configured")
    if isinstance(error, ProviderAuthError):
        return Failed("key_refused")
    if isinstance(error, ProviderRateLimited):
        return Failed("rate_limited", error.retry_after_seconds)
    if isinstance(error, ProviderOverloaded):
        return Failed("overloaded")
    return Failed("provider_error")


def _error(sentence: str, call: ToolCall) -> ToolResult:
    return ToolResult(call_id=call.id, content=json.dumps({"error": sentence}), is_error=True)


def _summed(messages: tuple[store.StoredMessage, ...]) -> Usage:
    usages = [one.usage for one in messages if one.usage is not None]
    return Usage(
        input_tokens=sum(one.input_tokens for one in usages),
        output_tokens=sum(one.output_tokens for one in usages),
        cache_read_tokens=sum(one.cache_read_tokens for one in usages),
        cache_write_tokens=sum(one.cache_write_tokens for one in usages),
    )


def _texts(state: store.TurnState) -> list[str]:
    return [
        one.message.text
        for one in state.messages
        if one.message.role == "assistant" and one.message.text
    ]


def _never() -> bool:
    return False


def run_turn(
    *,
    sessions: Sessions,
    provider: ChatProvider,
    registry: Registry,
    instructions: str,
    methodologies: Mapping[str, LoadedMethodology],
    threshold_tests: LoadedThresholdTests,
    athlete_id: uuid.UUID,
    conversation_id: uuid.UUID,
    client_id: str,
    text: str,
    bounds: Bounds,
    clock: Callable[[], datetime],
    monotonic: Callable[[], float],
    should_stop: Callable[[], bool] = _never,
    about: Sequence[store.About] = (),
) -> Generator[TurnEvent]:
    """Answer the athlete's `text`, sent with `client_id` in their conversation, as events.

    `sessions` opens a short database session; `clock` gives the time stored
    with each message and given to the tools; `monotonic` measures the time
    bound. `should_stop` is asked at every event of the provider and between
    two tool calls: true, the turn stops there as for a close of the generator
    (the route runs the turn in a worker thread, which cannot close a generator
    waiting on the provider), and the last event is the athlete's stop.
    `store.ConversationNotFound` goes up, before any event, when the
    conversation is not the athlete's or is deleted. `about`, the workouts the
    message points at as the route found them, is stored with a new message and,
    like its text, ignored for a stored `client_id`.
    """
    return _Turn(
        sessions=sessions,
        provider=provider,
        registry=registry,
        instructions=instructions,
        methodologies=methodologies,
        threshold_tests=threshold_tests,
        athlete_id=athlete_id,
        conversation_id=conversation_id,
        client_id=client_id,
        text=text,
        bounds=bounds,
        clock=clock,
        monotonic=monotonic,
        should_stop=should_stop,
        about=about,
    ).run()


class _Turn:
    """One request's work on a turn, and what a stop needs to know of it."""

    def __init__(
        self,
        *,
        sessions: Sessions,
        provider: ChatProvider,
        registry: Registry,
        instructions: str,
        methodologies: Mapping[str, LoadedMethodology],
        threshold_tests: LoadedThresholdTests,
        athlete_id: uuid.UUID,
        conversation_id: uuid.UUID,
        client_id: str,
        text: str,
        bounds: Bounds,
        clock: Callable[[], datetime],
        monotonic: Callable[[], float],
        should_stop: Callable[[], bool],
        about: Sequence[store.About],
    ) -> None:
        self.sessions = sessions
        self.provider = provider
        self.registry = registry
        self.instructions = instructions
        self.methodologies = methodologies
        self.threshold_tests = threshold_tests
        self.athlete_id = athlete_id
        self.conversation_id = conversation_id
        self.client_id = client_id
        self.text = text
        self.bounds = bounds
        self.clock = clock
        self.monotonic = monotonic
        self.should_stop = should_stop
        self.about = about
        self.started = 0.0
        # The pinned model, for a stopped message, whose answer never said its model.
        self.model = ""
        self.user: store.StoredMessage | None = None
        # The number of the last message this request knows of in the turn: a stop
        # writes only while the turn is as this request left it.
        self.last_seq = 0
        # The answer being read, and the text received from it so far.
        self.stream: EventStream | None = None
        self.received: list[str] = []
        # Set once the turn has its last event: a close after that changes nothing.
        self.over = False

    # --- the turn as a whole ---

    def run(self) -> Generator[TurnEvent]:
        self.started = self.monotonic()
        state = self._prepare()
        if state is None:
            self.over = True
            yield Failed("ceiling")
            return
        self.user = state.user
        self.last_seq = state.messages[-1].seq
        if state.finished:
            self.over = True
            yield from self._replay(state)
            return
        try:
            yield from self._go_on(state)
        except GeneratorExit:
            if not self.over:
                self._halt("stopped")
            raise
        finally:
            self._close_stream()

    def _prepare(self) -> store.TurnState | None:
        """The turn of the `client_id`, its user message stored when it is new; None when
        the day's ceiling refuses a new one."""
        with self.sessions() as session, session.begin():
            info = store.find_conversation(session, self.athlete_id, self.conversation_id)
            self.model = info.model
            stored = store.user_message_of(session, info.id, self.client_id)
            if stored is not None:
                return store.turn_of(session, stored)
            athlete = session.get_one(Athlete, self.athlete_id)
            now = self.clock()
            if store.turns_started_on(session, athlete, now) >= self.bounds.turns_per_day:
                return None
            last = store.last_turn(session, info.id)
            if last is not None and not last.finished:
                self._answer_unanswered(session, last.open_calls, now)
                store.end_turn(session, last.user.id, "closed", now=now)
            user = store.append_message(
                session,
                info.id,
                Message(role="user", parts=(Text(self.text),)),
                now=now,
                client_id=self.client_id,
                about=self.about,
            )
            if last is None:
                store.name_conversation(session, info.id, self.text)
            return store.turn_of(session, user)

    def _replay(self, state: store.TurnState) -> Iterator[TurnEvent]:
        for text in _texts(state):
            yield TextOut(text)
        end = state.end
        if end == "end":
            last = next(one for one in reversed(state.messages) if one.message.role == "assistant")
            yield Done(last.id, last.unsupported_numbers or (), _summed(state.messages))
        elif end == "refused":
            yield Failed("refused")
        elif end is not None:
            yield Stopped(end)

    def _go_on(self, state: store.TurnState) -> Iterator[TurnEvent]:
        texts = _texts(state)
        for text in texts:
            yield TextOut(text)
        calls = state.open_calls
        rounds = state.rounds
        asked = [one for one in state.messages if one.message.role == "assistant"]
        asked_tools = bool(asked) and asked[-1].message.stop_reason == "tool_use"
        # Every call of the answer the open calls belong to, those already run too.
        answer = asked[-1].message.tool_calls if asked else ()
        while True:
            if calls:
                halted = yield from self._run_tools(calls, answer)
                if halted is not None:
                    yield halted
                    return
            if asked_tools and rounds >= self.bounds.tool_rounds:
                self._end("rounds")
                yield Stopped("rounds")
                return
            outcome = yield from self._ask(texts)
            if isinstance(outcome, Message):
                calls = answer = outcome.tool_calls
                rounds += 1
                asked_tools = True
                if outcome.text:
                    texts.append(outcome.text)
                continue
            yield outcome
            return

    # --- asking the provider ---

    def _shown(self) -> tuple[Message, ...]:
        with self.sessions() as session, session.begin():
            conversation = store.read_conversation(session, self.athlete_id, self.conversation_id)
            athlete = session.get_one(Athlete, self.athlete_id)
            started_on = today_of(athlete, conversation.info.started_at)
            return shown(conversation.messages, started_on)

    def _ask(self, texts: list[str]) -> Generator[TurnEvent, None, TurnEvent | Message]:
        """Ask the provider once. The outcome is the assistant message stored when it asks
        for tools, else the turn's last event."""
        messages = self._shown()
        try:
            self.stream = self.provider.answer(
                self.instructions, self.registry.specs, messages, self.bounds.max_output_tokens
            )
        except ProviderFailure as error:
            self.over = True
            return _failed(error)
        parts: list[Part] = []
        end: AnswerEnd | None = None
        self.received = []
        while end is None:
            halt = self._halt_reason()
            if halt is not None:
                self._halt(halt)
                return Stopped(halt)
            try:
                event = next(self.stream)
            except StopIteration:
                break
            except ProviderFailure as error:
                self._drop_answer()
                return _failed(error)
            match event:
                case TextPiece(text=piece):
                    self.received.append(piece)
                    if parts and isinstance(parts[-1], Text):
                        parts[-1] = Text(parts[-1].text + piece)
                    else:
                        parts.append(Text(piece))
                    yield TextOut(piece)
                case ToolCallReady(call=call):
                    parts.append(call)
                case Alive():
                    pass
                case AnswerEnd():
                    end = event
        self._close_stream()
        self.received = []
        if end is None:
            # An answer that never said how it ended.
            self.over = True
            return Failed("provider_error")
        return self._store_answer(end, tuple(parts), texts, messages)

    def _store_answer(
        self,
        end: AnswerEnd,
        parts: tuple[Part, ...],
        texts: list[str],
        messages: tuple[Message, ...],
    ) -> TurnEvent | Message:
        text_only = tuple(part for part in parts if isinstance(part, Text))
        try:
            if end.stop_reason in ("end", "tool_use"):
                message = Message(
                    role="assistant",
                    parts=parts,
                    stop_reason=end.stop_reason,
                    native=end.native,
                    model=end.model,
                )
            else:
                message = Message(
                    role="assistant", parts=text_only, stop_reason=end.stop_reason, model=end.model
                )
        except ValueError:
            # An answer that breaks the contract: an end with calls, or tool_use with none.
            self.over = True
            return Failed("provider_error")
        if end.stop_reason == "tool_use":
            self._append(message, usage=end.usage)
            return message
        if end.stop_reason == "end":
            reply = reply_of([*texts, message.text])
            found = unsupported_numbers(reply, instructions=self.instructions, shown=messages)
            stored, usage = self._append_and_end(message, end.usage, "end", found)
            self.over = True
            return Done(stored.id, found, usage)
        self.over = True
        if end.stop_reason == "max_tokens":
            self._append_and_end(message, end.usage, "max_tokens", None)
            return Stopped("max_tokens")
        self._append_and_end(message, end.usage, "refused", None)
        return Failed("refused")

    def _drop_answer(self) -> None:
        """A failed answer: closed, its text not stored, the turn left unfinished."""
        self._close_stream()
        self.received = []
        self.over = True

    def _close_stream(self) -> None:
        if self.stream is not None:
            stream, self.stream = self.stream, None
            stream.close()

    # --- tools ---

    def _run_tools(
        self, calls: tuple[ToolCall, ...], answer: tuple[ToolCall, ...]
    ) -> Generator[TurnEvent, None, Stopped | None]:
        """Run each call in order and store its result. `answer` holds every call of the
        answer that asked for them, those run before a cut too: of a tool that runs once an
        answer, only its first call there runs, and a later one is answered `ONE_BRIEF`
        without running or being read out. The tools that run once an answer are counted
        together (the three that draft; step 9 of stage 4): of all of them, only the first
        call of the answer runs. The outcome is the event of a halt between two calls, else
        None."""
        first = next(
            (
                one.id
                for one in answer
                if (drafting := self.registry.get(one.name)) is not None and drafting.once_an_answer
            ),
            None,
        )
        for call in calls:
            halt = self._halt_reason()
            if halt is not None:
                self._halt(halt)
                return Stopped(halt)
            tool = self.registry.get(call.name)
            if tool is not None and tool.once_an_answer and first != call.id:
                result = _error(ONE_BRIEF, call)
            else:
                if tool is not None:
                    yield Reading(tool.label)
                result = self._call(tool, call)
            self._append(Message(role="tool", parts=(result,)))
        return None

    def _call(self, tool: Tool[Any] | None, call: ToolCall) -> ToolResult:
        if tool is None:
            return _error(UNKNOWN_TOOL, call)
        try:
            arguments = tool.arguments.model_validate_json(json.dumps(call.arguments), strict=True)
        except ValidationError:
            return _error(BAD_ARGUMENTS, call)
        try:
            # A tool stores nothing: its session is closed, never committed.
            with self.sessions() as session:
                context = ToolContext(
                    session=session,
                    athlete_id=self.athlete_id,
                    now=self.clock(),
                    methodologies=self.methodologies,
                    threshold_tests=self.threshold_tests,
                )
                content = tool.run(context, arguments).model_dump_json()
        except ToolRefusal as refusal:
            return _error(refusal.sentence, call)
        except Exception as error:
            # By its type only: its message could hold the athlete's data.
            logger.warning("The coach's tool %s failed: %s", tool.name, type(error).__name__)
            return _error(TOOL_FAILED, call)
        return ToolResult(call_id=call.id, content=content, is_error=False)

    def _answer_unanswered(
        self, session: Session, calls: tuple[ToolCall, ...], now: datetime
    ) -> None:
        for call in calls:
            message = Message(role="tool", parts=(_error(NOT_RUN, call),))
            self.last_seq = store.append_message(
                session, self.conversation_id, message, now=now
            ).seq

    # --- storing ---

    def _user(self) -> store.StoredMessage:
        if self.user is None:
            raise RuntimeError("the turn's user message is read before the turn goes on")
        return self.user

    def _append(self, message: Message, *, usage: Usage | None = None) -> None:
        with self.sessions() as session, session.begin():
            stored = store.append_message(
                session, self.conversation_id, message, now=self.clock(), usage=usage
            )
        self.last_seq = stored.seq

    def _append_and_end(
        self,
        message: Message,
        usage: Usage,
        end: store.TurnEnd,
        found: tuple[str, ...] | None,
    ) -> tuple[store.StoredMessage, Usage]:
        user = self._user()
        with self.sessions() as session, session.begin():
            now = self.clock()
            stored = store.append_message(
                session,
                self.conversation_id,
                message,
                now=now,
                usage=usage,
                unsupported_numbers=found,
            )
            store.end_turn(session, user.id, end, now=now)
            summed = _summed(store.turn_of(session, user).messages)
        self.last_seq = stored.seq
        return stored, summed

    def _end(self, end: store.TurnEnd) -> None:
        user = self._user()
        with self.sessions() as session, session.begin():
            store.end_turn(session, user.id, end, now=self.clock())
        self.over = True

    # --- halting ---

    def _halt_reason(self) -> StoppedKind | None:
        if self.should_stop():
            return "stopped"
        if self.monotonic() - self.started >= self.bounds.seconds:
            return "time"
        return None

    def _halt(self, end: store.TurnEnd) -> None:
        """End the turn here: close the answer being read, store its text so far as a
        stopped message, give every call left without a result an error result, and
        store the end, all only while the turn is still as this request left it."""
        user = self._user()
        self._close_stream()
        text = "".join(self.received)
        self.received = []
        self.over = True
        with self.sessions() as session, session.begin():
            state = store.turn_of(session, user)
            if state.finished or state.messages[-1].seq != self.last_seq:
                return
            now = self.clock()
            if text:
                stopped = Message(
                    role="assistant", parts=(Text(text),), stop_reason="stopped", model=self.model
                )
                store.append_message(session, self.conversation_id, stopped, now=now)
            self._answer_unanswered(session, state.open_calls, now)
            store.end_turn(session, user.id, end, now=now)
