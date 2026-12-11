"""The coach's routes: whether it is connected, the conversations, and a turn streamed
(spec 15, 16; step C1 of the coach).

The reads write nothing. A conversation shows the coach's drafts of a week's brief with
their standing, worked out when read (step C3 of the coach), and a week is generated
from a draft by its own route, which asks no model and calls Generate's own function
(`app.api.plan.generate_week`). A turn is answered as server-sent events by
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
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from starlette.datastructures import State

from app.api.athlete import NO_ATHLETE
from app.api.coach_stream import CoachTurns, Interrupted, Outcome, TurnResponse, TurnStream
from app.api.methodologies import read_methodologies
from app.api.plan import Plan, generate_week
from app.athlete.inputs import the_athlete
from app.athlete.thresholds import today_of
from app.auth.session import require_session
from app.chat import store
from app.chat.contract import ChatProvider, ProviderNotConfigured, Usage
from app.chat.drafts import FoundDraft, drafts_of
from app.chat.loop import Bounds, Done, Failed, Reading, Stopped, TextOut, TurnEvent, run_turn
from app.chat.prompts import instructions
from app.chat.providers import configured_provider
from app.chat.sentences import FAILED, STOPPED, StoppedKind
from app.chat.tools import TOOLS
from app.chat.tools.propose_brief import DraftBrief, DraftSportSum, DraftWeek
from app.chat.tools.propose_sessions import SessionsDraftSession, SessionsRemoved
from app.chat.tools.week import WeekWarning
from app.db.models import Athlete, Conversation, ConversationMessage
from app.db.models import Plan as PlanRow
from app.db.session import get_session
from app.methodology.loader import LoadedMethodology
from app.planner import store as plans
from app.planner.brief import WeekBrief
from app.planner.reads import next_week
from app.planner.stored import brief_planned
from app.settings import Settings

router = APIRouter(prefix="/api/v1", tags=["coach"], dependencies=[Depends(require_session)])

# --- the route's own fixed sentences ------------------------------------------------------------

NOT_CONNECTED = FAILED["not_configured"]
NO_SUCH_CONVERSATION = "There is no such conversation"
TURN_RUNNING = "The coach is still answering in this conversation"
OTHER_MODEL = "This conversation was started with another model. Start a new one."
INTERRUPTED = "The coach's answer was interrupted by an error on the server"
# A week generated from a draft (step C3 of the coach).
NO_SUCH_DRAFT = "There is no such draft"
NEWER_DRAFT = "A newer draft replaced this one"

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
        "form and ramp, the methodology you chose, every event in force with its name, day, "
        "discipline, priority, a B event's lighter days, a triathlon's format and legs, "
        "distance and duration, and which A event the plan aims at, and every marker goal "
        "in force with its threshold and sport, its test week, focus block and target, "
        "whether you reached it, whether you practice its sport and whether the plan reads it."
    ),
    "get_week": (
        "When it reads a week: the planned sessions with their titles, times, lengths and "
        "loads, the activities done with their names, lengths, distances and loads, the "
        "week's sums, whether a generated week was changed by hand and the rules it "
        "breaks, and each planned session's place in a double threshold day."
    ),
    "get_planned_session": (
        "When it reads a planned session: its title, day, steps and targets, the heart rate "
        "ceiling of a step that has one, its template and level, its place in a double "
        "threshold day, why it was planned, and the thresholds it was made with, the run's "
        "LTHR among them when the plan read it."
    ),
    "get_plan": (
        "When it reads your plan: its phases, each week's kind and target load, your "
        "event's name and day, the other events it read and those of its generated week "
        "with their days, priorities and lighter days, what the plan was made from, your "
        "own split if it was made with one, whether your event changed since, the brief its "
        "generated week was made with, who filled it and the reason given, the double "
        "threshold days you wished of that week that it does not hold, the sport of a marker "
        "goal's focus on a phase and on that week, whether it is the goal's test week with "
        "the test planned or left out, and whether the week Generate makes now is planned "
        "and changed by hand."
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
        "When it reads the methodology: the chosen methodology's file, with what it is "
        "meant for, its phases, distribution, templates with the distance each is for and "
        "whether it is its sport's long session, double threshold days, rules and sources."
    ),
    "get_brief_options": (
        "When it reads what a week's brief may set: the week Generate makes now with its "
        "phase, kind, planned days and sports, the load the methodology fills, the most it "
        "would ask and what becomes of a load above it, the shares the week aims at with no "
        "brief and whether they are your own split or the default, each planned day's hours "
        "you can train and the sports each allows, and the splits, bricks, sports by day, key "
        "sessions and long sessions a brief may choose from, with what the "
        "week holds in each with no brief."
    ),
    "propose_brief": (
        "When it drafts a week's brief: the parts it chose with its reason, and the week the "
        "engine builds from them, with each session's day, time, title, length and load, "
        "each session's place in a double threshold day and the double threshold days you "
        "wished that it does not hold, the rules the week breaks, and whether generating it "
        "would replace a week planned or changed by hand. Nothing is stored until you "
        "generate the week."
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


# Where a draft stands, worked out when read: `generated`, the newest plan of its week
# holds a brief equal to the draft's, whoever filled it; else `replaced`, a newer
# draft stands in its conversation; else `offered`, Generate makes its week now;
# else `past`.
DraftStanding = Literal["generated", "offered", "replaced", "past"]


class ShownDraft(BaseModel):
    """A draft of a week's brief by the coach, as its conversation shows it."""

    # The id of the stored row that holds the tool's result.
    id: uuid.UUID
    # The week drafted, Monday to Sunday.
    week_start: date
    week_end: date
    # The brief and the week as the tool's result holds them: the athlete is shown what
    # the coach was shown. The coach's reason is the brief's `why`.
    brief: DraftBrief
    week: DraftWeek
    standing: DraftStanding
    # Whether the week is planned now, and whether the planned week was changed by
    # hand, as GET /plan's next says them; both false unless the draft is offered.
    planned: bool
    edited: bool


# Where a draft of sessions stands, worked out when read: `used`, its sessions were used
# for its week; else `replaced`, a newer draft stands in its conversation; else
# `offered`, its week can take it now; else `past` (step C4 of the coach). Only the
# newest draft of the conversation, of either kind, can be offered: a newer brief draft
# replaces an older draft of sessions and the other way round, so the standings of both
# kinds (`DraftStanding` too) are worked out from one ordering of the two kinds; the
# piece that fills `sessions_drafts` decides that ordering.
SessionsDraftStanding = Literal["offered", "used", "replaced", "past"]


class ShownSessionsDraft(BaseModel):
    """A draft of a week's sessions by the coach, as its conversation shows it (step C4 of
    the coach). The removed sessions, the sessions, the warnings and the numbers are the
    tool's result as stored: the athlete is shown what the coach was shown."""

    # The id of the stored row that holds the tool's result.
    id: uuid.UUID
    # The week drafted, Monday to Sunday.
    week_start: date
    week_end: date
    standing: SessionsDraftStanding
    # The coach's reason, trimmed.
    why: str
    removed: list[SessionsRemoved]
    sessions: list[SessionsDraftSession]
    warnings: list[WeekWarning]
    target_load: float
    load: float
    planned_seconds: int
    by_sport: list[DraftSportSum]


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
    # The drafts of the coach's turn, on the last coach message of the turn, in the order
    # they were made; empty on every other message.
    drafts: list[ShownDraft]
    # The drafts of sessions of the coach's turn, placed and ordered as `drafts` are;
    # empty on every other message (step C4 of the coach). None is shown yet.
    sessions_drafts: list[ShownSessionsDraft]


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


class DraftGenerated(BaseModel):
    """What POST /coach/conversations/{id}/drafts/{draft_id}/generate takes: nothing of the
    brief, which is read from the stored draft."""

    # A field it does not have is refused, not ignored.
    model_config = ConfigDict(extra="forbid")

    # Replace the week when it is already planned and has not begun.
    replace: bool = False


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


def _shown(
    messages: Sequence[store.StoredMessage], drafts: Mapping[uuid.UUID, list[ShownDraft]]
) -> list[ShownMessage]:
    """The athlete's messages and the coach's, in order. Tool results are left out, and so
    is a coach message with neither text nor a tool it read. `drafts` are a turn's drafts
    by the id of the athlete's message that started it, put on the turn's last coach
    message (design 10, ruling 4)."""
    shown: list[ShownMessage] = []
    # The place in `shown` of each turn's last coach message.
    last_reply: dict[uuid.UUID, int] = {}
    turn: uuid.UUID | None = None
    for one in messages:
        message = one.message
        if message.role == "user":
            turn = one.id
            shown.append(
                ShownMessage(
                    id=one.id,
                    role="athlete",
                    text=message.text,
                    tools=[],
                    unsupported_numbers=[],
                    client_id=one.client_id,
                    ended=_ended(one.turn_end),
                    drafts=[],
                    sessions_drafts=[],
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
                    drafts=[],
                    sessions_drafts=[],
                )
            )
            if turn is not None:
                last_reply[turn] = len(shown) - 1
    for turn_id, its in drafts.items():
        # A draft's call is a coach message with a label, so its turn has one.
        place = last_reply[turn_id]
        shown[place] = shown[place].model_copy(update={"drafts": its})
    return shown


def _standing_of(
    session: Session, athlete: Athlete, now: datetime, found: Sequence[FoundDraft]
) -> dict[uuid.UUID, list[ShownDraft]]:
    """The drafts with their standing, by the id of the athlete's message that started
    their turn. Reads nothing of the plan when there is no draft, and each week's newest
    plan once whatever the number of its drafts."""
    if not found:
        return {}
    newest_brief: dict[date, WeekBrief | None] = {}
    holding: dict[date, PlanRow | None] = {}
    for one in found:
        monday = one.result.week_start
        if monday not in holding:
            plan = plans.newest_plan_of_week(session, athlete.id, monday)
            holding[monday] = plan
            newest_brief[monday] = None if plan is None else brief_planned(plan.parameters)
    newest = found[-1]
    week_now: date | None = None
    if newest_brief[newest.result.week_start] != newest.brief:
        today = today_of(athlete, now)
        week_now = next_week(today, plans.planned_mondays(session, athlete.id)).first_day
    by_turn: dict[uuid.UUID, list[ShownDraft]] = {}
    for one in found:
        monday = one.result.week_start
        planned = edited = False
        standing: DraftStanding
        if newest_brief[monday] == one.brief:
            standing = "generated"
        elif one is not newest:
            standing = "replaced"
        elif monday == week_now:
            standing = "offered"
            plan = holding[monday]
            planned = plan is not None
            edited = plan is not None and plans.generated_week(session, plan).edited
        else:
            standing = "past"
        week = one.result.week
        if week is None:
            # A draft holds a week (`drafts_of`).
            raise RuntimeError("a draft holds the week built")
        by_turn.setdefault(one.turn, []).append(
            ShownDraft(
                id=one.id,
                week_start=one.result.week_start,
                week_end=one.result.week_end,
                brief=one.result.brief,
                week=week,
                standing=standing,
                planned=planned,
                edited=edited,
            )
        )
    return by_turn


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_CONVERSATION)


def _read(session: Session, conversation_id: uuid.UUID) -> tuple[Athlete, store.StoredConversation]:
    athlete = the_athlete(session)
    if athlete is None:
        raise _not_found()
    try:
        return athlete, store.read_conversation(session, athlete.id, conversation_id)
    except store.ConversationNotFound:
        raise _not_found() from None


def _detail(
    session: Session, athlete: Athlete, now: datetime, conversation: store.StoredConversation
) -> ConversationDetail:
    """The conversation as the screen shows it, its drafts' standing as the tables stand at
    `now`."""
    info = conversation.info
    return ConversationDetail(
        id=info.id,
        title=info.title,
        started_at=info.started_at,
        provider=info.provider,
        model=info.model,
        tokens=_summed(conversation.messages),
        messages=_shown(
            conversation.messages,
            _standing_of(session, athlete, now, drafts_of(conversation.messages)),
        ),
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
        conversation = store.read_conversation(session, athlete.id, info.id)
        return _detail(session, athlete, state.clock(), conversation)


@router.get("/coach/conversations/{conversation_id}", responses=_NOT_FOUND)
def get_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> ConversationDetail:
    """A conversation's messages as the screen shows them, each draft with its standing as
    the tables stand now. Writes nothing."""
    athlete, conversation = _read(session, conversation_id)
    return _detail(session, athlete, request.app.state.clock(), conversation)


_DRAFT_REFUSALS: dict[int | str, dict[str, Any]] = {
    404: {"description": "There is no such conversation, or no such draft in it"},
    409: {
        "description": (
            f"{NEWER_DRAFT}; or Generate's own refusals, as POST /plan/generate answers them:"
            " there is no athlete yet, the week is not the one Generate makes now, something"
            " is missing, the week cannot be planned, it is planned and has begun, it holds"
            " a locked session, or it is already planned and replace was not asked"
        )
    },
    422: {
        "description": (
            "The check of the brief refuses it now, with Generate's sentence; or the body"
            " is not one this route takes"
        )
    },
}


@router.post(
    "/coach/conversations/{conversation_id}/drafts/{draft_id}/generate",
    responses=_DRAFT_REFUSALS,
)
def generate_from_draft(
    conversation_id: uuid.UUID, draft_id: uuid.UUID, said: DraftGenerated, request: Request
) -> Plan:
    """Generate the week of a draft from the brief and the reason stored with it, filled by
    the coach, and answer what POST /plan/generate answers (step C3 of the coach).

    Nothing of the brief comes from the request. The draft must be the newest of its
    conversation. Then Generate judges everything anew through its own function
    (`generate_week`), with its own statuses and sentences, and stores nothing when it
    refuses; the same brief already planned answers the plan stored and writes
    nothing, so this is safe to send twice. It asks no model, so it works while the
    coach is not connected, and takes no turn's lock.
    """
    state = request.app.state
    with Session(state.engine) as session:
        _, conversation = _read(session, conversation_id)
    found = drafts_of(conversation.messages)
    place = next((at for at, one in enumerate(found) if one.id == draft_id), None)
    if place is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_DRAFT)
    if place != len(found) - 1:
        raise HTTPException(status.HTTP_409_CONFLICT, NEWER_DRAFT)
    draft = found[place]
    return generate_week(
        state.engine,
        state.methodologies,
        state.threshold_tests,
        state.clock(),
        week_start=draft.result.week_start,
        replace=said.replace,
        brief=draft.brief,
        why=draft.why,
        by="coach",
    )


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
            threshold_tests=state.threshold_tests,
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
