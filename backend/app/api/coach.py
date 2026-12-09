"""The coach's routes: whether it is connected, the conversations, and a turn streamed
(spec 15, 16; step C1 of the coach).

The reads write nothing. A turn is answered as server-sent events by
`app.api.coach_stream`, which runs the loop in a thread of its own: this route
holds no database session while the stream is open, and the loop opens its own
short ones. The refusals before a stream are ordinary JSON errors with fixed
sentences.

The provider comes from `app.state.coach_provider`, and the clock, the
monotonic clock and the keep-alive interval from `app.state` too, so a test can
replace each. The tools are the same objects for every turn, and the
instructions are the same bytes for every turn on one methodology: the prompt,
and the coach notes of the methodology chosen in Settings when the turn starts.
The provider caches them, and binds its thinking to them.
"""

import threading
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from starlette.datastructures import State

from app.api.athlete import NO_ATHLETE
from app.api.coach_stream import CoachTurns, Interrupted, Outcome, TurnResponse, TurnStream
from app.api.methodologies import read_methodologies
from app.athlete.inputs import the_athlete
from app.auth.session import require_session
from app.chat import store
from app.chat.contract import ChatProvider, ProviderNotConfigured, Usage
from app.chat.loop import Bounds, Done, Failed, Reading, Stopped, TextOut, TurnEvent, run_turn
from app.chat.prompts import instructions
from app.chat.providers import configured_provider
from app.chat.sentences import FAILED, STOPPED, StoppedKind
from app.chat.tools import TOOLS
from app.db.models import Conversation, ConversationMessage
from app.db.session import get_session
from app.methodology.loader import LoadedMethodology
from app.settings import Settings

router = APIRouter(prefix="/api/v1", tags=["coach"], dependencies=[Depends(require_session)])

# --- the route's own fixed sentences ------------------------------------------------------------

NOT_CONNECTED = FAILED["not_configured"]
NO_SUCH_CONVERSATION = "There is no such conversation"
TURN_RUNNING = "The coach is still answering in this conversation"
OTHER_MODEL = "This conversation was started with another model. Start a new one."
INTERRUPTED = "The coach's answer was interrupted by an error on the server"

# The longest message the athlete may send, after trimming.
TEXT_LENGTH = 4000

# --- what leaves the application -----------------------------------------------------------------

# Sent with every turn.
SENT_ALWAYS = (
    "Your messages to the coach, its earlier replies in the same conversation, "
    "and the day the conversation started.",
    "The coach's instructions, with the coach notes of the methodology you chose, "
    "which are public text of the application and hold nothing about you.",
)

# Sent when the coach reads it, one sentence per tool, keyed by the tool's name:
# a tool added to the registry fails a test until it has its sentence here.
SENT_BY_TOOL: dict[str, str] = {
    "get_athlete_state": (
        "When the coach reads where you stand: today's date, the sports you practice, "
        "your thresholds in force with their first day and source, your fitness, fatigue, "
        "form and ramp, the methodology you chose, and your next event with its name, day, "
        "distance and duration."
    ),
    "get_week": (
        "When it reads a week: the planned sessions with their titles, times, lengths and "
        "loads, the activities done with their names, lengths, distances and loads, the "
        "week's sums, and whether a generated week was changed by hand and the rules it "
        "breaks."
    ),
    "get_planned_session": (
        "When it reads a planned session: its title, day, steps and targets, the heart rate "
        "ceiling of a step that has one, its template and level, why it was planned, and the "
        "thresholds it was made with, the run's LTHR among them when the plan read it."
    ),
    "get_plan": (
        "When it reads your plan: its phases, each week's kind and target load, your "
        "event's name and day, what the plan was made from, the brief its generated week "
        "was made with, who filled it and the reason given, and whether the week Generate "
        "makes now is planned and changed by hand."
    ),
    "get_activity": (
        "When it reads an activity: its name, device, lengths, distance, average heart "
        "rate and power, its loads and the thresholds behind them, and its copies."
    ),
    "get_load_history": (
        "When it reads your training load: the daily load, fitness, fatigue, form and "
        "ramp of a period of at most 180 days."
    ),
    "get_methodology": (
        "When it reads the methodology: the chosen methodology's file, with its phases, "
        "distribution, templates, rules and sources."
    ),
    "get_brief_options": (
        "When it reads what a week's brief may set: the week Generate makes now with its "
        "phase, kind, planned days and sports, the load the methodology fills and the most a "
        "brief may ask, and the splits, bricks, sports by day, key sessions and long sessions "
        "a brief may choose from, with what the methodology fills in each."
    ),
    "propose_brief": (
        "When it drafts a week's brief: the parts it chose with its reason, and the week the "
        "engine builds from them, with each session's day, time, title, length and load, and "
        "whether generating it would replace a week planned or changed by hand. Nothing is "
        "stored until you generate the week."
    ),
}

NEVER_SENT = (
    "Never sent: activity streams, GPS positions, your name, Intervals.icu's ids, "
    "your password or your Intervals.icu API key.",
    "Not read at all yet: sleep, HRV and resting heart rate, nor your heart-rate weighting.",
)


def sent_to_provider() -> list[str]:
    """What leaves the application when the athlete talks to the coach, in words."""
    return [*SENT_ALWAYS, *(SENT_BY_TOOL[name] for name in TOOLS), *NEVER_SENT]


# --- the provider ---------------------------------------------------------------------------------


def provider_once(settings: Settings) -> Callable[[], ChatProvider]:
    """The provider the settings name, built the first time it is asked for and kept, so
    turns share one client. `ProviderNotConfigured` while none is set."""
    built: list[ChatProvider] = []
    guard = threading.Lock()

    def provider() -> ChatProvider:
        with guard:
            if not built:
                built.append(configured_provider(settings))
            return built[0]

    return provider


def _provider(state: State) -> ChatProvider | None:
    try:
        provider: ChatProvider = state.coach_provider()
    except ProviderNotConfigured:
        return None
    return provider


# --- the answers ----------------------------------------------------------------------------------


class Tokens(BaseModel):
    """Tokens of the provider, summed."""

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int


class CoachStatus(BaseModel):
    """Whether the coach is connected, and what talking to it sends (GET /coach)."""

    connected: bool
    # Null when not connected.
    provider: str | None
    model: str | None
    # The athlete's ceiling of turns for a day, and the turns started today.
    turns_per_day: int
    turns_today: int
    sent_to_provider: list[str]


class ConversationListed(BaseModel):
    id: uuid.UUID
    title: str
    started_at: datetime
    # The athlete's messages in it, at least one.
    athlete_messages: int


class Conversations(BaseModel):
    """The athlete's conversations that hold a message, newest first."""

    conversations: list[ConversationListed]


class TurnEnded(BaseModel):
    """How a turn ended, with its fixed sentence; null for one the coach finished."""

    end: store.TurnEnd
    sentence: str | None


class ShownMessage(BaseModel):
    """A message as the screen shows it."""

    id: uuid.UUID
    role: Literal["athlete", "coach"]
    text: str
    # The labels of the tools a coach message read, in order; empty for the athlete's.
    tools: list[str]
    # The numbers of a coach's reply nothing the application gave supports.
    unsupported_numbers: list[str]
    # An athlete message's own id and how its turn ended, null while it is unfinished.
    # Both null for the coach's.
    client_id: str | None
    ended: TurnEnded | None


class ConversationDetail(BaseModel):
    """A conversation and its messages (GET and POST /coach/conversations...)."""

    id: uuid.UUID
    title: str
    started_at: datetime
    provider: str
    model: str
    # Every call of the provider in it, summed.
    tokens: Tokens
    messages: list[ShownMessage]


class Said(BaseModel):
    """A message of the athlete."""

    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TEXT_LENGTH)
    ]
    # Made by the client; sent again, the same turn is replayed or continued.
    client_id: uuid.UUID


# --- the events of a stream -----------------------------------------------------------------------

# Why a turn failed: the loop's kinds (`app.chat.sentences.FailedKind`), and the
# route's own for a turn that ended in an exception of ours.
ErrorKind = Literal[
    "not_configured",
    "key_refused",
    "rate_limited",
    "overloaded",
    "provider_error",
    "refused",
    "ceiling",
    "interrupted",
]


class TextEvent(BaseModel):
    """`text`: a piece of the reply."""

    text: str


class ToolEvent(BaseModel):
    """`tool`: the coach is reading something."""

    label: str


class DoneEvent(BaseModel):
    """`done`: the coach finished."""

    message_id: uuid.UUID
    unsupported_numbers: list[str]
    tokens: Tokens


class StoppedEvent(BaseModel):
    """`stopped`: the turn stopped before the coach finished."""

    reason: StoppedKind
    detail: str


class ErrorEvent(BaseModel):
    """`error`: the turn failed."""

    kind: ErrorKind
    detail: str
    retry_after_seconds: int | None


def _tokens(usage: Usage) -> Tokens:
    return Tokens(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_write_tokens=usage.cache_write_tokens,
    )


def _event(name: str, payload: BaseModel) -> bytes:
    # Pydantic writes JSON on one line: a line break in a value is escaped.
    return f"event: {name}\ndata: {payload.model_dump_json()}\n\n".encode()


def encode(outcome: Outcome) -> bytes:
    """An event of the turn as a server-sent event."""
    match outcome:
        case TextOut(text=text):
            return _event("text", TextEvent(text=text))
        case Reading(label=label):
            return _event("tool", ToolEvent(label=label))
        case Done(message_id=message_id, unsupported_numbers=found, usage=usage):
            return _event(
                "done",
                DoneEvent(
                    message_id=message_id, unsupported_numbers=list(found), tokens=_tokens(usage)
                ),
            )
        case Stopped(reason=reason):
            return _event("stopped", StoppedEvent(reason=reason, detail=outcome.sentence))
        case Failed(kind=kind, retry_after_seconds=wait):
            return _event(
                "error",
                ErrorEvent(kind=kind, detail=outcome.sentence, retry_after_seconds=wait),
            )
        case Interrupted():
            return _event(
                "error",
                ErrorEvent(kind="interrupted", detail=INTERRUPTED, retry_after_seconds=None),
            )


# --- reading a conversation -----------------------------------------------------------------------


def _summed(messages: Sequence[store.StoredMessage]) -> Tokens:
    usages = [one.usage for one in messages if one.usage is not None]
    return Tokens(
        input_tokens=sum(one.input_tokens for one in usages),
        output_tokens=sum(one.output_tokens for one in usages),
        cache_read_tokens=sum(one.cache_read_tokens for one in usages),
        cache_write_tokens=sum(one.cache_write_tokens for one in usages),
    )


def _ended(end: store.TurnEnd | None) -> TurnEnded | None:
    if end is None:
        return None
    if end == "end":
        return TurnEnded(end=end, sentence=None)
    if end == "refused":
        return TurnEnded(end=end, sentence=FAILED["refused"])
    return TurnEnded(end=end, sentence=STOPPED[end])


def _shown(messages: Sequence[store.StoredMessage]) -> list[ShownMessage]:
    """The athlete's messages and the coach's, in order. Tool results are left out, and so
    is a coach message with neither text nor a tool it read."""
    shown: list[ShownMessage] = []
    for one in messages:
        message = one.message
        if message.role == "user":
            shown.append(
                ShownMessage(
                    id=one.id,
                    role="athlete",
                    text=message.text,
                    tools=[],
                    unsupported_numbers=[],
                    client_id=one.client_id,
                    ended=_ended(one.turn_end),
                )
            )
        elif message.role == "assistant":
            # Only the tools the registry knows: the stream says "reading" for those alone.
            labels = [TOOLS[call.name].label for call in message.tool_calls if call.name in TOOLS]
            if not message.text and not labels:
                continue
            shown.append(
                ShownMessage(
                    id=one.id,
                    role="coach",
                    text=message.text,
                    tools=labels,
                    unsupported_numbers=list(one.unsupported_numbers or ()),
                    client_id=None,
                    ended=None,
                )
            )
    return shown


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_CONVERSATION)


def _read(session: Session, conversation_id: uuid.UUID) -> store.StoredConversation:
    athlete = the_athlete(session)
    if athlete is None:
        raise _not_found()
    try:
        return store.read_conversation(session, athlete.id, conversation_id)
    except store.ConversationNotFound:
        raise _not_found() from None


def _detail(conversation: store.StoredConversation) -> ConversationDetail:
    info = conversation.info
    return ConversationDetail(
        id=info.id,
        title=info.title,
        started_at=info.started_at,
        provider=info.provider,
        model=info.model,
        tokens=_summed(conversation.messages),
        messages=_shown(conversation.messages),
    )


# --- the JSON routes ------------------------------------------------------------------------------

_NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": NO_SUCH_CONVERSATION}}


@router.get("/coach")
def get_coach(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> CoachStatus:
    """Whether the coach is connected, the day's turns, and what talking to it sends."""
    settings: Settings = request.app.state.settings
    provider = _provider(request.app.state)
    athlete = the_athlete(session)
    today = (
        0
        if athlete is None
        else store.turns_started_on(session, athlete, request.app.state.clock())
    )
    return CoachStatus(
        connected=provider is not None,
        provider=None if provider is None else provider.name,
        model=None if provider is None else settings.coach_model,
        turns_per_day=settings.coach_turns_per_day,
        turns_today=today,
        sent_to_provider=sent_to_provider(),
    )


@router.get("/coach/conversations")
def get_conversations(
    session: Session = Depends(get_session),  # noqa: B008
) -> Conversations:
    """The athlete's conversations with at least one message of theirs, newest first."""
    athlete = the_athlete(session)
    if athlete is None:
        return Conversations(conversations=[])
    rows = session.execute(
        select(ConversationMessage.conversation_id, func.count())
        .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
        .where(Conversation.athlete_id == athlete.id, ConversationMessage.role == "user")
        .group_by(ConversationMessage.conversation_id)
    )
    counts: dict[uuid.UUID, int] = dict(rows.all())
    return Conversations(
        conversations=[
            ConversationListed(
                id=one.id,
                title=one.title,
                started_at=one.started_at,
                athlete_messages=counts[one.id],
            )
            for one in store.conversations_of(session, athlete.id)
            if counts.get(one.id, 0) > 0
        ]
    )


@router.post(
    "/coach/conversations",
    responses={409: {"description": "The coach is not connected, or there is no athlete yet"}},
)
def start_conversation(request: Request) -> ConversationDetail:
    """Start a conversation, pinned to the provider and model configured now."""
    state = request.app.state
    provider = _provider(state)
    if provider is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CONNECTED)
    settings: Settings = state.settings
    with Session(state.engine) as session:
        with session.begin():
            athlete = the_athlete(session)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            info = store.start_conversation(
                session,
                athlete.id,
                provider=provider.name,
                model=settings.coach_model,
                now=state.clock(),
            )
        return _detail(store.read_conversation(session, athlete.id, info.id))


@router.get("/coach/conversations/{conversation_id}", responses=_NOT_FOUND)
def get_conversation(
    conversation_id: uuid.UUID,
    session: Session = Depends(get_session),  # noqa: B008
) -> ConversationDetail:
    """A conversation's messages as the screen shows them."""
    return _detail(_read(session, conversation_id))


@router.delete(
    "/coach/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **_NOT_FOUND,
        409: {"description": TURN_RUNNING},
    },
)
def delete_conversation(conversation_id: uuid.UUID, request: Request) -> Response:
    """Delete a conversation: from now on it is not found. Refused while a turn runs in it."""
    state = request.app.state
    turns: CoachTurns = state.coach_turns
    if not turns.take(conversation_id):
        raise HTTPException(status.HTTP_409_CONFLICT, TURN_RUNNING)
    try:
        with Session(state.engine) as session, session.begin():
            athlete = the_athlete(session)
            if athlete is None:
                raise _not_found()
            try:
                store.delete_conversation(session, athlete.id, conversation_id, now=state.clock())
            except store.ConversationNotFound:
                raise _not_found() from None
    finally:
        turns.release(conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- the stream -----------------------------------------------------------------------------------


def turn_instructions(session: Session, installed: Mapping[str, LoadedMethodology]) -> str:
    """The stable instructions of a turn: the prompt, and the coach notes of the methodology
    chosen in Settings now, read as the tools read it. The prompt alone when none is chosen,
    the one chosen is not installed, or it has no notes."""
    chosen = read_methodologies(session, the_athlete(session), installed).chosen
    notes = None if chosen is None else installed[chosen].notes
    return instructions(notes=None if notes is None else notes.text)


def _find(
    engine: Engine, installed: Mapping[str, LoadedMethodology], conversation_id: uuid.UUID
) -> tuple[uuid.UUID, store.ConversationInfo, str]:
    """The athlete's id, the conversation and the turn's instructions, in a short session
    closed before the stream."""
    with Session(engine) as session:
        athlete = the_athlete(session)
        if athlete is None:
            raise _not_found()
        try:
            info = store.find_conversation(session, athlete.id, conversation_id)
        except store.ConversationNotFound:
            raise _not_found() from None
        return athlete.id, info, turn_instructions(session, installed)


_STREAMED = (
    "The turn as server-sent events: text, tool, and last exactly one of done, "
    "stopped and error, with keep-alive comments between"
)


@router.post(
    "/coach/conversations/{conversation_id}/messages",
    responses={
        200: {"description": _STREAMED, "content": {"text/event-stream": {}}},
        **_NOT_FOUND,
        409: {
            "description": (
                "The coach is not connected, a turn is already running in the conversation, "
                "or the conversation was started with another model"
            )
        },
    },
)
async def send_message(conversation_id: uuid.UUID, said: Said, request: Request) -> Response:
    """Answer the athlete's message as a stream. The same `client_id` sent again replays a
    finished turn without asking the model, and continues an unfinished one."""
    state = request.app.state
    settings: Settings = state.settings
    provider = _provider(state)
    # Read at each turn, a continuation's too: a turn continued after the athlete chose
    # another methodology is sent the notes of the one chosen now.
    athlete_id, info, stable = await run_in_threadpool(
        _find, state.engine, state.methodologies, conversation_id
    )
    if provider is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CONNECTED)
    if (info.provider, info.model) != (provider.name, settings.coach_model):
        raise HTTPException(status.HTTP_409_CONFLICT, OTHER_MODEL)
    turns: CoachTurns = state.coach_turns
    if not turns.take(conversation_id):
        raise HTTPException(status.HTTP_409_CONFLICT, TURN_RUNNING)

    engine: Engine = state.engine
    clock: Callable[[], datetime] = state.clock
    monotonic: Callable[[], float] = state.coach_monotonic
    bounds = Bounds(
        tool_rounds=settings.coach_tool_rounds,
        seconds=settings.coach_turn_seconds,
        max_output_tokens=settings.coach_max_output_tokens,
        turns_per_day=settings.coach_turns_per_day,
    )

    def run(should_stop: Callable[[], bool]) -> Iterator[TurnEvent]:
        return run_turn(
            sessions=lambda: Session(engine),
            provider=provider,
            registry=TOOLS,
            instructions=stable,
            methodologies=state.methodologies,
            athlete_id=athlete_id,
            conversation_id=conversation_id,
            client_id=str(said.client_id),
            text=said.text,
            bounds=bounds,
            clock=clock,
            monotonic=monotonic,
            should_stop=should_stop,
        )

    try:
        stream = TurnStream(
            turns=turns,
            conversation_id=conversation_id,
            run=run,
            encode=encode,
            keep_alive_seconds=state.coach_keep_alive_seconds,
        )
    except BaseException:
        turns.release(conversation_id)
        raise
    # From here the worker thread frees the conversation.
    stream.start()
    return TurnResponse(stream)
