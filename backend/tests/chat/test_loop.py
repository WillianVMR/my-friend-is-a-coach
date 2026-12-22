"""The coach's turn (spec 15), driven by the stand-in provider and made-up tools on the
real test database. Every conversation, tool and number is made up."""

import json
import logging
import uuid
from collections.abc import Callable, Generator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from types import MappingProxyType
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.adaptation.report import report_to_json
from app.api.adaptation import NO_REPORT
from app.chat import store
from app.chat.contract import (
    JSON,
    Alive,
    Event,
    Message,
    ProviderAuthError,
    ProviderError,
    ProviderFailure,
    ProviderNotConfigured,
    ProviderOverloaded,
    ProviderRateLimited,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    ToolResult,
    ToolSpec,
    Usage,
)
from app.chat.loop import (
    Bounds,
    Done,
    Failed,
    Reading,
    Stopped,
    TextOut,
    TurnEvent,
    run_turn,
)
from app.chat.sentences import BAD_ARGUMENTS, NOT_RUN, ONE_BRIEF, TOOL_FAILED, UNKNOWN_TOOL
from app.chat.shown import started_line
from app.chat.store import StoredMessage
from app.chat.tool import Registry, Tool, ToolContext, ToolRefusal
from app.chat.tools import TOOLS
from app.db.models import AdaptationReport, Athlete
from app.methodology.loader import LoadedMethodology
from tests.adaptation.test_report import report as made_up_report
from tests.chat.standin import MODEL, USAGE, Fails, Script, StandIn, Stream, end
from tests.strategies import shipped_threshold_tests

pytestmark = pytest.mark.db

# 3 February 2027, 18:00 in UTC, is 15:00 the same day in São Paulo (UTC-3).
NOW = datetime(2027, 2, 3, 18, 0, tzinfo=UTC)
INSTRUCTIONS = "You are a made-up coach. Answer in 2 short paragraphs."
BOUNDS = Bounds(tool_rounds=8, seconds=90, max_output_tokens=16_000, turns_per_day=50)
METHODOLOGIES: MappingProxyType[str, LoadedMethodology] = MappingProxyType({})


# --- made-up tools --------------------------------------------------------------------------


class DayArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date


class IdArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str


class NoArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Week(BaseModel):
    day: date
    load: int


@dataclass
class Tools:
    """The made-up tools of a test, which record what they were given."""

    ran: list[tuple[str, str]] = field(default_factory=list)
    contexts: list[ToolContext] = field(default_factory=list)
    # Run inside the week tool, after it records its call: lets a test pass time.
    during_week: Callable[[], None] = lambda: None

    def week(self, context: ToolContext, arguments: DayArguments) -> Week:
        self.ran.append(("get_week", arguments.day.isoformat()))
        self.contexts.append(context)
        self.during_week()
        return Week(day=arguments.day, load=342)

    def session(self, context: ToolContext, arguments: IdArguments) -> Week:
        self.ran.append(("get_session", arguments.id))
        raise ToolRefusal("No such session")

    def plan(self, context: ToolContext, arguments: NoArguments) -> Week:
        self.ran.append(("get_plan", ""))
        raise RuntimeError("a made-up private detail 4321")

    def draft(self, context: ToolContext, arguments: DayArguments) -> Week:
        self.ran.append(("draft", arguments.day.isoformat()))
        return Week(day=arguments.day, load=300)

    def other_draft(self, context: ToolContext, arguments: DayArguments) -> Week:
        self.ran.append(("other_draft", arguments.day.isoformat()))
        return Week(day=arguments.day, load=200)

    def registry(self) -> Registry:
        return Registry(
            [
                Tool(
                    "get_week", "The week of a day.", DayArguments, "Reading your week", self.week
                ),
                Tool("get_session", "A session.", IdArguments, "Reading a session", self.session),
                Tool("get_plan", "The plan.", NoArguments, "Reading your plan", self.plan),
                Tool(
                    "draft",
                    "A draft, at most once an answer.",
                    DayArguments,
                    "Drafting",
                    self.draft,
                    once_an_answer=True,
                ),
                Tool(
                    "other_draft",
                    "Another kind of draft, at most once an answer with the first.",
                    DayArguments,
                    "Drafting otherwise",
                    self.other_draft,
                    once_an_answer=True,
                ),
            ]
        )


def week_result(day: str = "2027-02-03") -> str:
    return Week(day=date.fromisoformat(day), load=342).model_dump_json()


def error_result(sentence: str) -> str:
    return json.dumps({"error": sentence})


# --- what the loop is given -------------------------------------------------------------------


class Sessions:
    """Short sessions on the test database, counted: how many are open now."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.open = 0
        self.opened = 0

    @contextmanager
    def __call__(self) -> Iterator[Session]:
        session = Session(self.engine)
        self.open += 1
        self.opened += 1
        try:
            yield session
        finally:
            session.close()
            self.open -= 1


class Ticker:
    """A monotonic clock a test moves by hand."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class GuardedStream:
    """A stand-in's answer that fails the test when asked for an event while a session the
    loop opened is open, and calls `before` with each event read."""

    def __init__(self, inner: Stream, sessions: Sessions, before: Callable[[Event], None]) -> None:
        self.inner = inner
        self.sessions = sessions
        self.before = before

    def __iter__(self) -> GuardedStream:
        return self

    def __next__(self) -> Event:
        assert self.sessions.open == 0, "a session is open while the provider is asked"
        event = next(self.inner)
        self.before(event)
        return event

    def close(self) -> None:
        self.inner.close()


@dataclass
class Guarded:
    """The stand-in provider, asked only while no session the loop opened is open."""

    inner: StandIn
    sessions: Sessions
    before: Callable[[Event], None] = lambda event: None

    @property
    def name(self) -> str:
        return self.inner.name

    def answer(
        self,
        instructions: str,
        tools: Sequence[ToolSpec],
        messages: Sequence[Message],
        max_output_tokens: int,
    ) -> GuardedStream:
        assert self.sessions.open == 0, "a session is open while the provider is asked"
        stream = self.inner.answer(instructions, tools, messages, max_output_tokens)
        return GuardedStream(stream, self.sessions, self.before)


@dataclass
class World:
    """An athlete with one conversation, and everything a turn is given."""

    engine: Engine
    athlete_id: uuid.UUID
    conversation_id: uuid.UUID
    sessions: Sessions
    tools: Tools
    ticker: Ticker

    def turn(
        self,
        provider: StandIn,
        client_id: str = "turn-1",
        text: str = "How was my week?",
        bounds: Bounds = BOUNDS,
        before: Callable[[Event], None] = lambda event: None,
        should_stop: Callable[[], bool] | None = None,
        about: tuple[store.About, ...] = (),
        registry: Registry | None = None,
    ) -> Generator[TurnEvent]:
        stop: dict[str, Any] = {} if should_stop is None else {"should_stop": should_stop}
        return run_turn(
            sessions=self.sessions,
            provider=Guarded(provider, self.sessions, before),
            registry=self.tools.registry() if registry is None else registry,
            instructions=INSTRUCTIONS,
            methodologies=METHODOLOGIES,
            threshold_tests=shipped_threshold_tests(),
            athlete_id=self.athlete_id,
            conversation_id=self.conversation_id,
            client_id=client_id,
            text=text,
            bounds=bounds,
            clock=lambda: NOW,
            monotonic=self.ticker,
            about=about,
            **stop,
        )

    def run(self, provider: StandIn, **values: Any) -> list[TurnEvent]:
        events = list(self.turn(provider, **values))
        assert self.sessions.open == 0
        return events

    def stored(self) -> tuple[StoredMessage, ...]:
        with Session(self.engine) as session:
            return store.read_conversation(session, self.athlete_id, self.conversation_id).messages

    def title(self) -> str:
        with Session(self.engine) as session:
            return store.find_conversation(session, self.athlete_id, self.conversation_id).title

    def user_of(self, client_id: str) -> StoredMessage:
        return next(one for one in self.stored() if one.client_id == client_id)


@pytest.fixture
def world(engine: Engine) -> World:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", timezone="America/Sao_Paulo")
        session.add(athlete)
        session.flush()
        conversation = store.start_conversation(
            session, athlete.id, provider="standin", model=MODEL, now=NOW
        )
    return World(engine, athlete.id, conversation.id, Sessions(engine), Tools(), Ticker())


# --- scripts --------------------------------------------------------------------------------


def native(name: str) -> JSON:
    return [{"type": "made-up", "id": name}]


def week_call(id_: str, day: str = "2027-02-03") -> ToolCall:
    return ToolCall(id=id_, name="get_week", arguments={"day": day})


def asks(text: str, *calls: ToolCall, name: str = "asks") -> list[Event]:
    return [
        TextPiece(text),
        *(ToolCallReady(call) for call in calls),
        end("tool_use", native=native(name)),
    ]


def says(*pieces: str, name: str = "says") -> list[Event]:
    return [*(TextPiece(piece) for piece in pieces), end(native=native(name))]


def summed(times: int) -> Usage:
    return Usage(
        input_tokens=USAGE.input_tokens * times,
        output_tokens=USAGE.output_tokens * times,
        cache_read_tokens=USAGE.cache_read_tokens * times,
        cache_write_tokens=USAGE.cache_write_tokens * times,
    )


def roles(messages: Sequence[StoredMessage]) -> list[str]:
    return [one.message.role for one in messages]


def results(messages: Sequence[StoredMessage]) -> list[ToolResult]:
    return [result for one in messages for result in one.message.tool_results]


# --- rule 1: no connection is held while the provider is asked -----------------------------------


def test_no_session_is_open_while_the_provider_is_asked_or_an_event_is_read(world: World) -> None:
    provider = StandIn(
        [
            asks("Let me look.", week_call("c1"), week_call("c2", "2027-01-27")),
            asks("And one more.", week_call("c3", "2027-01-20")),
            says("Your load was ", "342."),
        ]
    )
    open_at_each_event: list[int] = []
    turn = world.turn(provider)

    for _ in turn:
        open_at_each_event.append(world.sessions.open)

    # The guard of the provider checked every answer and event; none failed.
    assert len(provider.calls) == 3
    assert open_at_each_event == [0] * len(open_at_each_event)
    assert world.sessions.open == 0
    assert world.sessions.opened > 0


def test_the_guard_fails_when_a_session_is_open(world: World) -> None:
    provider = Guarded(StandIn([says("Hello.")]), world.sessions)

    with world.sessions(), pytest.raises(AssertionError, match="a session is open"):
        provider.answer(INSTRUCTIONS, (), (), 10)


# --- rule 2: a new client id ------------------------------------------------------------------


def test_a_new_turn_stores_the_athletes_message_and_answers(world: World) -> None:
    events = world.run(StandIn([says("A good ", "week.")]), text="How was my week?")

    stored = world.stored()
    assert roles(stored) == ["user", "assistant"]
    user = stored[0]
    assert (user.client_id, user.message.text, user.turn_end, user.created_at) == (
        "turn-1",
        "How was my week?",
        "end",
        NOW,
    )
    assert events == [
        TextOut("A good "),
        TextOut("week."),
        Done(stored[1].id, (), USAGE),
    ]


def test_over_the_days_ceiling_a_new_turn_fails_and_stores_nothing(world: World) -> None:
    # A first turn that failed is left unfinished; the ceiling refuses the next
    # one before it is closed.
    world.run(StandIn([ProviderOverloaded()]))
    before = world.stored()
    provider = StandIn([])

    events = world.run(
        provider,
        client_id="turn-2",
        bounds=Bounds(tool_rounds=8, seconds=90, max_output_tokens=16_000, turns_per_day=1),
    )

    assert events == [Failed("ceiling")]
    assert events[0].sentence == "The coach's limit of turns for today is reached"  # type: ignore[union-attr]
    assert world.stored() == before
    assert world.user_of("turn-1").turn_end is None
    assert provider.calls == []


def test_a_stored_turn_is_replayed_even_over_the_ceiling(world: World) -> None:
    first = world.run(StandIn([says("A good week.")]))

    again = world.run(
        StandIn([]),
        bounds=Bounds(tool_rounds=8, seconds=90, max_output_tokens=16_000, turns_per_day=1),
    )

    assert again == first


def test_a_new_turn_closes_an_unfinished_last_turn_first(world: World) -> None:
    # Stored as a cut request leaves it: two calls asked, one answered.
    with Session(world.engine) as session, session.begin():
        store.append_message(
            session,
            world.conversation_id,
            Message(role="user", parts=(Text("How was my week?"),)),
            now=NOW,
            client_id="turn-1",
        )
        store.append_message(
            session,
            world.conversation_id,
            Message(
                role="assistant",
                parts=(week_call("c1"), week_call("c2")),
                stop_reason="tool_use",
                native=native("asks"),
                model=MODEL,
            ),
            now=NOW,
            usage=USAGE,
        )
        store.append_message(
            session,
            world.conversation_id,
            Message(role="tool", parts=(ToolResult("c1", week_result(), False),)),
            now=NOW,
        )
    provider = StandIn([says("Thursday was hard.")])

    events = world.run(provider, client_id="turn-2", text="And Thursday?")

    stored = world.stored()
    assert roles(stored) == ["user", "assistant", "tool", "tool", "user", "assistant"]
    assert stored[3].message.tool_results == (ToolResult("c2", error_result(NOT_RUN), True),)
    assert world.user_of("turn-1").turn_end == "closed"
    assert world.user_of("turn-2").turn_end == "end"
    # The closed turn's calls were not run, and the provider was shown a whole history.
    assert world.tools.ran == []
    assert provider.calls[0].messages[2] == Message(
        role="tool",
        parts=(
            ToolResult("c1", week_result(), False),
            ToolResult("c2", error_result(NOT_RUN), True),
        ),
    )
    assert events[-1] == Done(stored[-1].id, (), USAGE)


# --- rule 2a: the title -----------------------------------------------------------------------


def test_the_first_message_names_the_conversation_and_the_next_does_not(world: World) -> None:
    assert world.title() == ""

    world.run(StandIn([says("A good week.")]), text="How was my week?")
    assert world.title() == "How was my week?"

    world.run(StandIn([says("It was hard.")]), client_id="turn-2", text="And Thursday?")
    assert world.title() == "How was my week?"


def test_a_turn_refused_by_the_ceiling_does_not_name_the_conversation(world: World) -> None:
    world.run(
        StandIn([]),
        bounds=Bounds(tool_rounds=8, seconds=90, max_output_tokens=16_000, turns_per_day=0),
    )

    assert world.title() == ""


# --- rule 3: a client id already stored ---------------------------------------------------------


def test_a_finished_turn_is_replayed_without_asking_the_provider(world: World) -> None:
    first = world.run(
        StandIn(
            [
                asks("Let me look at 777.", week_call("c1")),
                says("Your load was 342 and 999."),
            ]
        )
    )
    before = world.stored()
    provider = StandIn([])

    again = world.run(provider, text="Some other text, ignored.")

    assert again == [
        TextOut("Let me look at 777."),
        TextOut("Your load was 342 and 999."),
        Done(before[-1].id, ("777", "999"), summed(2)),
    ]
    assert first[-1] == again[-1]
    assert provider.calls == []
    assert world.stored() == before


@pytest.mark.parametrize(
    ("script", "last"),
    [
        ([TextPiece("A good"), end("max_tokens")], Stopped("max_tokens")),
        ([TextPiece("I cannot"), end("refused")], Failed("refused")),
    ],
)
def test_a_turn_that_ended_otherwise_is_replayed_with_the_event_it_ended_with(
    world: World, script: list[Event], last: TurnEvent
) -> None:
    first = world.run(StandIn([script]))

    again = world.run(StandIn([]))

    assert first == again == [TextOut(script[0].text), last]  # type: ignore[union-attr]


def test_a_turn_ended_by_the_time_is_replayed_as_stopped(world: World) -> None:
    def late(event: Event) -> None:
        world.ticker.now = 91.0

    first = world.run(StandIn([says("A good ", "week.")]), before=late)

    again = world.run(StandIn([]))

    assert first == again == [TextOut("A good "), Stopped("time")]


def test_an_unfinished_turn_is_continued_from_what_is_stored(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The request is cut while the second result is stored.
    cut_after(monkeypatch, 3)
    with pytest.raises(Cut):
        world.run(StandIn([asks("Let me look.", week_call("c1"), week_call("c2", "2027-01-27"))]))
    monkeypatch.undo()
    world.tools.ran.clear()
    provider = StandIn([says("Your load was 342.")])

    events = world.run(provider, text="Some other text, ignored.")

    assert events == [
        TextOut("Let me look."),
        Reading("Reading your week"),
        TextOut("Your load was 342."),
        Done(world.stored()[-1].id, (), summed(2)),
    ]
    # Only the call with no stored result ran again.
    assert world.tools.ran == [("get_week", "2027-01-27")]
    assert [result.call_id for result in results(world.stored())] == ["c1", "c2"]
    assert world.stored()[0].message.text == "How was my week?"
    assert len(provider.calls) == 1


# --- rule 4: asking the provider -----------------------------------------------------------------


def test_the_provider_is_asked_with_the_conversation_tools_instructions_and_ceiling(
    world: World,
) -> None:
    world.run(StandIn([says("A good week.")]))
    provider = StandIn([asks("Let me look.", week_call("c1")), says("It was hard.")])

    world.run(provider, client_id="turn-2", text="And Thursday?")

    first = Message(
        role="user", parts=(Text(f"{started_line(date(2027, 2, 3))}\n\nHow was my week?"),)
    )
    answer = Message(
        role="assistant",
        parts=(Text("A good week."),),
        stop_reason="end",
        native=native("says"),
        model=MODEL,
    )
    question = Message(role="user", parts=(Text("And Thursday?"),))
    asked = Message(
        role="assistant",
        parts=(Text("Let me look."), week_call("c1")),
        stop_reason="tool_use",
        native=native("asks"),
        model=MODEL,
    )
    result = Message(role="tool", parts=(ToolResult("c1", week_result(), False),))
    assert [call.messages for call in provider.calls] == [
        (first, answer, question),
        (first, answer, question, asked, result),
    ]
    for call in provider.calls:
        assert call.instructions == INSTRUCTIONS
        assert call.tools == world.tools.registry().specs
        assert call.max_output_tokens == 16_000


def test_an_answer_is_stored_whole(world: World) -> None:
    usage = Usage(
        input_tokens=1000, output_tokens=200, cache_read_tokens=900, cache_write_tokens=50
    )
    script: list[Event] = [
        TextPiece("Let "),
        Alive(),
        TextPiece("me look."),
        ToolCallReady(week_call("c1")),
        end("tool_use", usage=usage, native=native("asks"), model="standin-model-2"),
    ]

    world.run(StandIn([script, says("Done.")]))

    asked = world.stored()[1]
    assert asked.message == Message(
        role="assistant",
        parts=(Text("Let me look."), week_call("c1")),
        stop_reason="tool_use",
        native=native("asks"),
        model="standin-model-2",
    )
    assert (asked.usage, asked.unsupported_numbers, asked.created_at) == (usage, None, NOW)


def test_text_is_passed_on_as_it_comes_and_alive_passes_nothing(world: World) -> None:
    events = world.run(
        StandIn([[Alive(), TextPiece("A "), Alive(), TextPiece("good week."), end()]])
    )

    assert events[:2] == [TextOut("A "), TextOut("good week.")]
    assert isinstance(events[2], Done)
    assert len(events) == 3


# --- rule 5: tool calls ---------------------------------------------------------------------


def test_each_call_is_read_out_run_and_stored_in_order(world: World) -> None:
    events = world.run(
        StandIn(
            [
                asks("Let me look.", week_call("c1"), week_call("c2", "2027-01-27")),
                says("Your load was 342."),
            ]
        )
    )

    assert events[:4] == [
        TextOut("Let me look."),
        Reading("Reading your week"),
        Reading("Reading your week"),
        TextOut("Your load was 342."),
    ]
    stored = world.stored()
    assert roles(stored) == ["user", "assistant", "tool", "tool", "assistant"]
    assert results(stored) == [
        ToolResult("c1", week_result(), False),
        ToolResult("c2", week_result("2027-01-27"), False),
    ]
    assert world.tools.ran == [("get_week", "2027-02-03"), ("get_week", "2027-01-27")]


def test_a_tool_is_given_its_own_session_the_athlete_now_and_the_methodologies(
    world: World,
) -> None:
    world.run(StandIn([asks("Let me look.", week_call("c1")), says("Done.")]))

    (context,) = world.tools.contexts
    assert isinstance(context.session, Session)
    assert (context.athlete_id, context.now) == (world.athlete_id, NOW)
    assert context.methodologies is METHODOLOGIES


@pytest.mark.parametrize(
    "arguments",
    [
        {"day": "not a day"},
        {"day": "2027-02-03", "extra": 1},
        {},
        {"day": 20270203},
    ],
)
def test_arguments_that_fail_the_model_are_an_error_result_and_the_tool_does_not_run(
    world: World, arguments: dict[str, JSON]
) -> None:
    call = ToolCall(id="c1", name="get_week", arguments=arguments)

    world.run(StandIn([asks("Let me look.", call), says("I could not read it.")]))

    assert results(world.stored()) == [ToolResult("c1", error_result(BAD_ARGUMENTS), True)]
    assert world.tools.ran == []


def test_an_unknown_tool_is_an_error_result_and_reads_nothing_out(world: World) -> None:
    call = ToolCall(id="c1", name="get_weather", arguments={})

    events = world.run(StandIn([asks("Let me look.", call), says("I cannot.")]))

    assert results(world.stored()) == [ToolResult("c1", error_result(UNKNOWN_TOOL), True)]
    assert not any(isinstance(event, Reading) for event in events)


def test_a_tools_refusal_is_an_error_result_with_its_sentence(world: World) -> None:
    call = ToolCall(id="c1", name="get_session", arguments={"id": "made-up"})

    world.run(StandIn([asks("Let me look.", call), says("No such session.")]))

    assert results(world.stored()) == [ToolResult("c1", error_result("No such session"), True)]


def draft_call(id_: str, day: str = "2027-02-08") -> ToolCall:
    return ToolCall(id=id_, name="draft", arguments={"day": day})


def draft_result(day: str = "2027-02-08") -> str:
    return Week(day=date.fromisoformat(day), load=300).model_dump_json()


def test_a_tool_run_once_an_answer_runs_its_first_call_and_answers_the_next_without_running(
    world: World,
) -> None:
    events = world.run(
        StandIn(
            [
                asks(
                    "Two drafts.",
                    draft_call("c1"),
                    week_call("c2"),
                    draft_call("c3", "2027-02-15"),
                ),
                asks("One more.", draft_call("c4", "2027-02-22")),
                says("Done."),
            ]
        )
    )

    assert [event for event in events if isinstance(event, Reading)] == [
        Reading("Drafting"),
        Reading("Reading your week"),
        # The draft that does not run (c3) is not read out; the next answer's (c4) is.
        Reading("Drafting"),
    ]
    assert results(world.stored()) == [
        ToolResult("c1", draft_result(), False),
        ToolResult("c2", week_result(), False),
        ToolResult("c3", error_result(ONE_BRIEF), True),
        # A call in the next answer runs.
        ToolResult("c4", draft_result("2027-02-22"), False),
    ]
    assert world.tools.ran == [
        ("draft", "2027-02-08"),
        ("get_week", "2027-02-03"),
        ("draft", "2027-02-22"),
    ]


def test_a_tool_run_once_an_answer_is_judged_on_the_whole_answer_when_a_turn_goes_on(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The request is cut while the second draft's result is stored, after the first ran.
    cut_after(monkeypatch, 3)
    with pytest.raises(Cut):
        world.run(StandIn([asks("Two drafts.", draft_call("c1"), draft_call("c2", "2027-02-15"))]))
    monkeypatch.undo()
    world.tools.ran.clear()

    world.run(StandIn([says("Done.")]))

    # The second call of the same answer is still the second, and does not run.
    assert results(world.stored()) == [
        ToolResult("c1", draft_result(), False),
        ToolResult("c2", error_result(ONE_BRIEF), True),
    ]
    assert world.tools.ran == []


def test_the_tools_run_once_an_answer_are_counted_together(world: World) -> None:
    # Step 9 of stage 4: a brief, sessions and a change are one draft a round between them.
    world.run(
        StandIn(
            [
                asks(
                    "Two kinds of draft.",
                    ToolCall(id="c1", name="other_draft", arguments={"day": "2027-02-08"}),
                    draft_call("c2"),
                ),
                says("Done."),
            ]
        )
    )

    assert results(world.stored()) == [
        ToolResult("c1", Week(day=date(2027, 2, 8), load=200).model_dump_json(), False),
        ToolResult("c2", error_result(ONE_BRIEF), True),
    ]
    assert world.tools.ran == [("other_draft", "2027-02-08")]


def test_a_tool_is_run_any_number_of_times_an_answer_unless_marked() -> None:
    assert Tools().registry()["get_week"].once_an_answer is False


def test_any_other_failure_of_a_tool_is_one_fixed_error_logged_by_its_type_only(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    call = ToolCall(id="c1", name="get_plan", arguments={})

    with caplog.at_level(logging.WARNING, logger="app.chat"):
        events = world.run(StandIn([asks("Let me look.", call), says("I could not.")]))

    assert results(world.stored()) == [ToolResult("c1", error_result(TOOL_FAILED), True)]
    assert Reading("Reading your plan") in events
    assert "RuntimeError" in caplog.text
    assert "4321" not in caplog.text
    assert "private" not in caplog.text


# --- rule 6: ends -------------------------------------------------------------------------------


def test_an_end_runs_the_number_check_over_the_turns_text_and_stores_it(world: World) -> None:
    events = world.run(
        StandIn(
            [
                asks("Let me look at 777.", week_call("c1")),
                says("Your load was 342, not 999. Two paragraphs."),
            ]
        )
    )

    last = world.stored()[-1]
    # 342 was the tool's, 2 is not there as a digit; 777 and 999 nothing gave.
    assert last.unsupported_numbers == ("777", "999")
    assert events[-1] == Done(last.id, ("777", "999"), summed(2))
    assert world.user_of("turn-1").turn_end == "end"


def test_numbers_of_the_instructions_and_of_the_athlete_are_supported(world: World) -> None:
    events = world.run(
        StandIn([says("In 2 short paragraphs: your 25 km on 2027-02-03.")]),
        text="I rode 25 km.",
    )

    assert events[-1] == Done(world.stored()[-1].id, (), USAGE)


def test_max_tokens_stores_the_text_only_and_stops(world: World) -> None:
    events = world.run(
        StandIn(
            [
                [
                    TextPiece("Your week "),
                    ToolCallReady(week_call("c1")),
                    end("max_tokens", native=native("cut")),
                ]
            ]
        )
    )

    last = world.stored()[-1]
    assert last.message == Message(
        role="assistant", parts=(Text("Your week "),), stop_reason="max_tokens", model=MODEL
    )
    assert last.usage == USAGE
    assert world.user_of("turn-1").turn_end == "max_tokens"
    assert events == [TextOut("Your week "), Stopped("max_tokens")]
    assert world.tools.ran == []


def test_a_refusal_stores_the_text_and_fails(world: World) -> None:
    events = world.run(StandIn([[TextPiece("I cannot"), end("refused", native=native("no"))]]))

    last = world.stored()[-1]
    assert last.message == Message(
        role="assistant", parts=(Text("I cannot"),), stop_reason="refused", model=MODEL
    )
    assert world.user_of("turn-1").turn_end == "refused"
    assert events == [TextOut("I cannot"), Failed("refused")]
    assert events[-1].sentence == "The model declined to answer this"  # type: ignore[union-attr]


# --- rule 7: bounds ---------------------------------------------------------------------------


def test_after_the_allowed_rounds_the_provider_is_not_asked_again(world: World) -> None:
    provider = StandIn(
        [
            asks("One.", week_call("c1")),
            asks("Two.", week_call("c2", "2027-01-27")),
            says("Never asked."),
        ]
    )

    events = world.run(
        provider,
        bounds=Bounds(tool_rounds=2, seconds=90, max_output_tokens=16_000, turns_per_day=50),
    )

    assert len(provider.calls) == 2
    assert events[-1] == Stopped("rounds")
    assert events[-1].sentence == "The coach stopped here. Ask it to go on."
    # The last round's tools ran and their results are stored.
    assert [result.call_id for result in results(world.stored())] == ["c1", "c2"]
    assert world.user_of("turn-1").turn_end == "rounds"


def test_the_rounds_count_over_the_turn_as_stored(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    one_round = Bounds(tool_rounds=1, seconds=90, max_output_tokens=16_000, turns_per_day=50)
    cut_after(monkeypatch, 2)
    with pytest.raises(Cut):
        world.run(StandIn([asks("One.", week_call("c1"))]), bounds=one_round)
    monkeypatch.undo()
    provider = StandIn([])

    events = world.run(provider, bounds=one_round)

    assert events == [TextOut("One."), Reading("Reading your week"), Stopped("rounds")]
    assert provider.calls == []


def test_when_the_time_is_up_during_an_answer_its_text_so_far_is_kept(world: World) -> None:
    provider = StandIn([says("A good ", "week, ", "with 342.")])

    def late(event: Event) -> None:
        if event == TextPiece("week, "):
            world.ticker.now = 90.0

    events = world.run(provider, before=late)

    assert events == [TextOut("A good "), TextOut("week, "), Stopped("time")]
    last = world.stored()[-1]
    assert last.message == Message(
        role="assistant", parts=(Text("A good week, "),), stop_reason="stopped", model=MODEL
    )
    assert last.usage is None
    assert world.user_of("turn-1").turn_end == "time"
    assert provider.answers[0].closed_early


def test_when_the_time_is_up_between_tool_calls_the_rest_get_an_error_result(
    world: World,
) -> None:
    world.tools.during_week = lambda: setattr(world.ticker, "now", 100.0)
    provider = StandIn([asks("Let me look.", week_call("c1"), week_call("c2", "2027-01-27"))])

    events = world.run(provider)

    assert events == [TextOut("Let me look."), Reading("Reading your week"), Stopped("time")]
    assert results(world.stored()) == [
        ToolResult("c1", week_result(), False),
        ToolResult("c2", error_result(NOT_RUN), True),
    ]
    assert world.tools.ran == [("get_week", "2027-02-03")]
    assert world.user_of("turn-1").turn_end == "time"


def test_the_time_is_looked_at_when_the_provider_is_alive(world: World) -> None:
    provider = StandIn([[TextPiece("A "), Alive(), TextPiece("good week."), end()]])

    def late(event: Event) -> None:
        if isinstance(event, Alive):
            world.ticker.now = 90.0

    events = world.run(provider, before=late)

    assert events == [TextOut("A "), Stopped("time")]
    assert world.stored()[-1].message.text == "A "
    assert provider.answers[0].closed_early


# --- rule 8a: told to stop -----------------------------------------------------------------------


class Stop:
    """A should_stop a test sets."""

    def __init__(self) -> None:
        self.now = False
        self.asked = 0

    def __call__(self) -> bool:
        self.asked += 1
        return self.now


def test_told_to_stop_during_an_answer_the_turn_keeps_its_text_and_stops(world: World) -> None:
    stop = Stop()
    provider = StandIn([says("A good ", "week.")])

    def told(event: Event) -> None:
        stop.now = True

    events = world.run(provider, before=told, should_stop=stop)

    assert events == [TextOut("A good "), Stopped("stopped")]
    assert events[-1].sentence == "You stopped the coach."  # type: ignore[union-attr]
    assert world.stored()[-1].message == Message(
        role="assistant", parts=(Text("A good "),), stop_reason="stopped", model=MODEL
    )
    assert world.user_of("turn-1").turn_end == "stopped"
    assert provider.answers[0].closed_early


def test_told_to_stop_while_the_provider_is_alive_the_turn_stops_there(world: World) -> None:
    stop = Stop()
    provider = StandIn([[Alive(), Alive(), TextPiece("A good week."), end()]])

    def told(event: Event) -> None:
        stop.now = True

    events = world.run(provider, before=told, should_stop=stop)

    assert events == [Stopped("stopped")]
    # Nothing was received, so no message but the athlete's is stored.
    assert roles(world.stored()) == ["user"]
    assert world.user_of("turn-1").turn_end == "stopped"
    assert provider.answers[0].closed_early


def test_told_to_stop_between_tool_calls_the_rest_get_an_error_result(world: World) -> None:
    stop = Stop()
    world.tools.during_week = lambda: setattr(stop, "now", True)
    provider = StandIn([asks("Let me look.", week_call("c1"), week_call("c2", "2027-01-27"))])

    events = world.run(provider, should_stop=stop)

    assert events == [TextOut("Let me look."), Reading("Reading your week"), Stopped("stopped")]
    assert results(world.stored()) == [
        ToolResult("c1", week_result(), False),
        ToolResult("c2", error_result(NOT_RUN), True),
    ]
    assert world.user_of("turn-1").turn_end == "stopped"


def test_should_stop_is_asked_at_every_provider_event_and_before_every_call(
    world: World,
) -> None:
    stop = Stop()

    world.run(
        StandIn(
            [asks("One.", week_call("c1"), week_call("c2")), [Alive(), TextPiece("Done."), end()]]
        ),
        should_stop=stop,
    )

    # Before each of the four events of the first answer, before each of the two
    # calls, and before each of the three events of the second answer.
    assert stop.asked == 4 + 2 + 3


# --- rule 8: the consumer's close ---------------------------------------------------------------


def test_a_close_after_some_text_keeps_it_as_a_stopped_message(world: World) -> None:
    provider = StandIn([says("A good ", "week.")])
    turn = world.turn(provider)

    assert next(turn) == TextOut("A good ")
    turn.close()

    last = world.stored()[-1]
    assert last.message == Message(
        role="assistant", parts=(Text("A good "),), stop_reason="stopped", model=MODEL
    )
    assert world.user_of("turn-1").turn_end == "stopped"
    assert provider.answers[0].closed_early
    assert world.sessions.open == 0


def test_a_close_while_a_tool_is_read_out_keeps_the_stored_results(world: World) -> None:
    provider = StandIn(
        [
            asks("One.", week_call("c1")),
            asks("Two.", week_call("c2", "2027-01-27"), week_call("c3", "2027-01-20")),
        ]
    )
    turn = world.turn(provider)
    readings = 0
    for event in turn:
        readings += isinstance(event, Reading)
        if readings == 2:
            break
    turn.close()

    assert results(world.stored()) == [
        ToolResult("c1", week_result(), False),
        ToolResult("c2", error_result(NOT_RUN), True),
        ToolResult("c3", error_result(NOT_RUN), True),
    ]
    assert world.tools.ran == [("get_week", "2027-02-03")]
    assert world.user_of("turn-1").turn_end == "stopped"


def test_a_close_in_an_answer_that_asks_for_tools_keeps_its_text_only(world: World) -> None:
    turn = world.turn(StandIn([asks("One.", week_call("c1"))]))

    assert next(turn) == TextOut("One.")
    turn.close()

    assert roles(world.stored()) == ["user", "assistant"]
    assert world.stored()[-1].message == Message(
        role="assistant", parts=(Text("One."),), stop_reason="stopped", model=MODEL
    )
    assert world.tools.ran == []


def test_a_close_while_stored_text_is_replayed_stores_no_text(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    cut_after(monkeypatch, 2)
    with pytest.raises(Cut):
        world.run(StandIn([asks("One.", week_call("c1"))]))
    monkeypatch.undo()
    turn = world.turn(StandIn([]))

    assert next(turn) == TextOut("One.")
    turn.close()

    # Nothing was received from a provider in this request: only the call left
    # without a result gets its error result.
    assert roles(world.stored()) == ["user", "assistant", "tool"]
    assert results(world.stored()) == [ToolResult("c1", error_result(NOT_RUN), True)]
    assert world.user_of("turn-1").turn_end == "stopped"


def test_a_close_after_the_last_event_changes_nothing(world: World) -> None:
    turn = world.turn(StandIn([says("A good week.")]))
    events = list(turn)
    before = world.stored()

    turn.close()

    assert isinstance(events[-1], Done)
    assert world.stored() == before
    assert world.user_of("turn-1").turn_end == "end"


# --- rule 9: the provider's failures --------------------------------------------------------------


FAILURES: list[tuple[ProviderFailure, Failed, str]] = [
    (
        ProviderNotConfigured(),
        Failed("not_configured"),
        "The coach is not connected: no model provider is set",
    ),
    (ProviderAuthError(), Failed("key_refused"), "The model provider did not accept the API key"),
    (
        ProviderRateLimited(30),
        Failed("rate_limited", 30),
        "The model provider's rate limit was reached",
    ),
    (ProviderRateLimited(), Failed("rate_limited"), "The model provider's rate limit was reached"),
    (ProviderOverloaded(), Failed("overloaded"), "The model provider is overloaded"),
    (ProviderError(), Failed("provider_error"), "The model provider could not be reached"),
]


@pytest.mark.parametrize(("error", "failed", "sentence"), FAILURES)
@pytest.mark.parametrize("after_some", [False, True])
def test_a_providers_failure_fails_the_request_and_leaves_the_turn_to_go_on(
    world: World, error: ProviderFailure, failed: Failed, sentence: str, after_some: bool
) -> None:
    script: Script = Fails((TextPiece("A good "),), error) if after_some else error

    events = world.run(StandIn([script]))

    assert events == ([TextOut("A good ")] if after_some else []) + [failed]
    assert failed.sentence == sentence
    assert roles(world.stored()) == ["user"]
    assert world.user_of("turn-1").turn_end is None

    again = world.run(StandIn([says("A good week.")]))

    assert again == [TextOut("A good week."), Done(world.stored()[-1].id, (), USAGE)]
    assert roles(world.stored()) == ["user", "assistant"]


def test_a_failure_in_a_later_round_keeps_the_rounds_before(world: World) -> None:
    provider = StandIn(
        [asks("One.", week_call("c1")), Fails((TextPiece("Your "),), ProviderError())]
    )

    events = world.run(provider)

    assert events[-1] == Failed("provider_error")
    assert roles(world.stored()) == ["user", "assistant", "tool"]
    assert world.user_of("turn-1").turn_end is None


@pytest.mark.parametrize(
    "script",
    [
        [TextPiece("No end.")],
        [TextPiece("Calls "), end("tool_use")],
        [ToolCallReady(week_call("c1")), end("end")],
    ],
)
def test_an_answer_that_breaks_the_contract_is_a_providers_failure(
    world: World, script: list[Event]
) -> None:
    events = world.run(StandIn([script]))

    assert events[-1] == Failed("provider_error")
    assert roles(world.stored()) == ["user"]
    assert world.user_of("turn-1").turn_end is None


# --- rule 10: a cut anywhere --------------------------------------------------------------------


class Cut(Exception):
    """The process died here."""


def cut_after(monkeypatch: pytest.MonkeyPatch, stored: int) -> None:
    """Make the store raise `Cut` when asked for message number `stored + 1` of this run."""
    append = store.append_message
    count = 0

    def cutting(*args: Any, **kwargs: Any) -> StoredMessage:
        nonlocal count
        count += 1
        if count > stored:
            raise Cut
        return append(*args, **kwargs)

    monkeypatch.setattr(store, "append_message", cutting)


def two_rounds() -> list[list[Event]]:
    return [
        asks("Let me look.", week_call("c1"), week_call("c2", "2027-01-27"), name="one"),
        asks("And the week before.", week_call("c3", "2027-01-20"), name="two"),
        says("Your load was 342.", name="three"),
    ]


# After k stored messages of the two-round turn (the user's, the first answer, its
# two results, the second answer, its result, the last answer), the answers still
# to be asked for.
STILL_TO_ASK = {1: 3, 2: 2, 3: 2, 4: 2, 5: 1, 6: 1}


def assert_completed(world: World, events: list[TurnEvent]) -> None:
    stored = world.stored()
    assert roles(stored) == ["user", "assistant", "tool", "tool", "assistant", "tool", "assistant"]
    assert [one.message.text for one in stored if one.message.role == "assistant"] == [
        "Let me look.",
        "And the week before.",
        "Your load was 342.",
    ]
    assert [result.call_id for result in results(stored)] == ["c1", "c2", "c3"]
    assert all(not result.is_error for result in results(stored))
    assert world.user_of("turn-1").turn_end == "end"
    assert events[-1] == Done(stored[-1].id, (), summed(3))
    assert [event for event in events if isinstance(event, TextOut)][-1] == TextOut(
        "Your load was 342."
    )


@pytest.mark.parametrize("k", sorted(STILL_TO_ASK))
def test_a_request_abandoned_after_any_stored_message_is_completed_by_the_next(
    world: World, k: int
) -> None:
    abandoned = world.turn(StandIn(two_rounds()))
    for _ in abandoned:
        if len(world.stored()) == k:
            break
    assert len(world.stored()) == k
    # The abandoned request is kept as it is, as if its process had died.
    rest = two_rounds()[3 - STILL_TO_ASK[k] :]

    events = world.run(StandIn(rest), text="Ignored.")

    assert_completed(world, events)
    completed = world.stored()
    # Closed once the turn is over, the abandoned request changes nothing.
    abandoned.close()
    assert world.stored() == completed


@pytest.mark.parametrize("k", sorted(STILL_TO_ASK))
def test_a_request_cut_while_storing_after_any_message_is_completed_by_the_next(
    world: World, monkeypatch: pytest.MonkeyPatch, k: int
) -> None:
    cut_after(monkeypatch, k)
    with pytest.raises(Cut):
        world.run(StandIn(two_rounds()))
    monkeypatch.undo()
    assert len(world.stored()) == k
    assert world.sessions.open == 0
    rest = two_rounds()[3 - STILL_TO_ASK[k] :]

    events = world.run(StandIn(rest), text="Ignored.")

    assert_completed(world, events)


# --- made-up conversations over what the coach reads since step 10 of stage 4 ------------------


def a_stored_report(world: World) -> None:
    """The made-up report of `tests.adaptation.test_report`, stored for the world's athlete:
    the week of 11 January 2027, 360 done of a target of 300 (a ratio of 1.2, above), the
    short intervals at level 1 advancing to 2 after 2 of 2 sessions counted."""
    with Session(world.engine) as session, session.begin():
        session.add(
            AdaptationReport(
                athlete_id=world.athlete_id,
                week_start=date(2027, 1, 11),
                made_at=datetime(2027, 1, 18, 0, 27, tzinfo=UTC),
                methodology_id="polarized",
                methodology_hash="b" * 64,
                content=report_to_json(made_up_report()),
            )
        )


def report_call(id_: str) -> ToolCall:
    return ToolCall(id=id_, name="get_adaptation_report", arguments={"week": None})


def test_a_summary_of_the_report_with_its_numbers_and_a_ratio_as_a_percent_is_not_flagged(
    world: World,
) -> None:
    a_stored_report(world)
    reply = (
        "Last week you did 360 of a target of 300, 120% of it. The rule says: The week before"
        " was above 115% of its target, so a build week right after it aims at the load already"
        " done, with no raise for that one week. Your short intervals counted 2 of 2 and"
        " move from level 1 to the next. Wednesday's ride was partial, at 67% of its planned time."
    )

    events = world.run(
        StandIn([asks("Reading the report.", report_call("c1")), says(reply)]),
        text="How did last week go?",
        registry=TOOLS,
    )

    (result,) = results(world.stored())
    assert not result.is_error
    assert json.loads(result.content)["load"]["ratio"] == 1.2
    assert events[-1] == Done(world.stored()[-1].id, (), summed(2))


def test_a_summary_of_the_report_with_an_invented_number_is_flagged(world: World) -> None:
    a_stored_report(world)
    # Numbers with a decimal: the report's ids are random, and a run of digits in an id
    # supports the same whole number, so an invented whole number could be supported.
    reply = (
        "Last week you did 360 of 300, 120% of it, so next week aims at 380.5, about 125.5%"
        " of your target."
    )

    events = world.run(
        StandIn([asks("Reading the report.", report_call("c1")), says(reply)]),
        text="How did last week go?",
        registry=TOOLS,
    )

    assert world.stored()[-1].unsupported_numbers == ("380.5", "125.5")
    assert events[-1] == Done(world.stored()[-1].id, ("380.5", "125.5"), summed(2))


def test_with_no_report_the_coach_is_told_so_in_the_tools_sentence(world: World) -> None:
    world.run(
        StandIn([asks("Reading the report.", report_call("c1")), says("There is no report yet.")]),
        text="How did last week go?",
        registry=TOOLS,
    )

    (result,) = results(world.stored())
    assert result.is_error
    assert json.loads(result.content) == {"error": NO_REPORT}


def test_readiness_read_from_the_week_holds_no_number_to_support_a_value(world: World) -> None:
    # With no wellness day stored the week that holds today says no_recent_data; a value of
    # resting heart rate the coach wrote is flagged, since no result holds one.
    events = world.run(
        StandIn(
            [
                asks("Reading the week.", week_call("c1")),
                says("No wellness data for today or yesterday, so your resting heart rate of 48"),
            ]
        ),
        text="Am I ready to train?",
        registry=TOOLS,
    )

    (result,) = results(world.stored())
    readiness = json.loads(result.content)["readiness"]
    assert (readiness["state"], readiness["label"]) == (
        "no_recent_data",
        "Decision support, not a medical judgment.",
    )
    assert events[-1] == Done(world.stored()[-1].id, ("48",), summed(2))
