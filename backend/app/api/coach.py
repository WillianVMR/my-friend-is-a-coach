"""The coach's routes: whether it is connected, the conversations, and a turn streamed
(spec 15, 16; step C1 of the coach).

The reads write nothing. A turn is answered as server-sent events by
`app.api.coach_stream`, which runs the loop in a thread of its own: this route
holds no database session while the stream is open, and the loop opens its own
short ones. The refusals before a stream are ordinary JSON errors with fixed
sentences.

The provider comes from `app.state.coach_provider`, and the clock, the
monotonic clock and the keep-alive interval from `app.state` too, so a test can
replace each. The instructions and the tools are the same objects for every
turn: the provider caches them, and binds its thinking to them.
"""

import threading
import uuid
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.datastructures import State

from app.api.athlete import NO_ATHLETE
from app.api.coach_stream import CoachTurns
from app.athlete.inputs import the_athlete
from app.auth.session import require_session
from app.chat import store
from app.chat.contract import ChatProvider, ProviderNotConfigured
from app.chat.providers import configured_provider
from app.chat.sentences import FAILED, STOPPED
from app.chat.tools import TOOLS
from app.db.models import Conversation, ConversationMessage
from app.db.session import get_session
from app.settings import Settings

router = APIRouter(prefix="/api/v1", tags=["coach"], dependencies=[Depends(require_session)])

# --- the route's own fixed sentences ------------------------------------------------------------

NOT_CONNECTED = FAILED["not_configured"]
NO_SUCH_CONVERSATION = "There is no such conversation"
TURN_RUNNING = "The coach is still answering in this conversation"

# --- what leaves the application -----------------------------------------------------------------

# Sent with every turn.
SENT_ALWAYS = (
    "Your messages to the coach, its earlier replies in the same conversation, "
    "and the day the conversation started.",
    "The coach's instructions, which are the same for everyone and hold nothing about you.",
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
        "loads, the activities done with their names, lengths, distances and loads, and the "
        "week's sums."
    ),
    "get_planned_session": (
        "When it reads a planned session: its title, day, steps and targets, its template "
        "and level, why it was planned, and the thresholds it was made with."
    ),
    "get_plan": (
        "When it reads your plan: its phases, each week's kind and target load, your "
        "event's name and day, and what the plan was made from."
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
}

NEVER_SENT = (
    "Never sent: activity streams, GPS positions, your name, Intervals.icu's ids, "
    "your password or any API key.",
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
