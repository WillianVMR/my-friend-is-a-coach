"""The coach's routes: whether it is connected, the conversations, and a turn streamed
(spec 15, 16; step C1 of the coach).

The reads write nothing. A conversation shows the coach's drafts of a week's brief, of
a week's sessions and of a change through the editor's commands with their standing,
worked out when read (steps C3 and C4 of the coach, step 9 of stage 4); a week is
generated from a draft of a brief by its own route, which asks no model and calls
Generate's own function (`app.api.plan.generate_week`), and a draft of sessions or of a
change is used by another, through the editor's one path of a change
(`app.editing.store.use_written`, `app.editing.store.use_commands`). A turn is
answered as server-sent events by `app.api.coach_stream`, which runs the loop in a
thread of its own: this route holds no database session while the stream is open,
and the loop opens its own short ones. The refusals before a stream are ordinary
JSON errors with fixed sentences.

The provider comes from `app.state.coach_provider`, and the clock, the
monotonic clock and the keep-alive interval from `app.state` too, so a test can
replace each. The tools are the same objects for every turn, and the
instructions are the same bytes for every turn on one methodology: the prompt,
and the coach notes of the methodology chosen in Settings when the turn starts.
The provider caches them, and binds its thinking to them.
"""

import dataclasses
import threading
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from starlette.datastructures import State

from app.adaptation.weekly import HOLDING_EFFORTS
from app.api.activities import read_activity
from app.api.athlete import NO_ATHLETE
from app.api.coach_stream import CoachTurns, Interrupted, Outcome, TurnResponse, TurnStream
from app.api.commands import PreviewSide, SessionCommandSent
from app.api.intervals import athlete_id_of
from app.api.methodologies import read_methodologies
from app.api.plan import NoSuchSession, Plan, generate_week, read_plan, read_planned_session
from app.athlete.inputs import Refused
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.chat import store
from app.chat.contract import ChatProvider, ProviderNotConfigured, Usage
from app.chat.drafts import (
    FoundChangesDraft,
    FoundDraft,
    FoundSessionsDraft,
    changes_drafts_of,
    drafts_of,
    sessions_drafts_of,
)
from app.chat.loop import Bounds, Done, Failed, Reading, Stopped, TextOut, TurnEvent, run_turn
from app.chat.prompts import instructions
from app.chat.providers import configured_provider
from app.chat.sentences import FAILED, STOPPED, StoppedKind
from app.chat.tools import TOOLS
from app.chat.tools.common import DoubleDayLeftOut
from app.chat.tools.propose_brief import (
    DraftBrief,
    DraftKey,
    DraftLeftOut,
    DraftSession,
    DraftSportSum,
    DraftWeek,
)
from app.chat.tools.propose_sessions import UNMADE, SessionsDraftSession, SessionsRemoved
from app.chat.tools.week import WeekWarning
from app.db.models import Athlete, Conversation, ConversationMessage, PlanChange
from app.db.models import Plan as PlanRow
from app.db.session import get_session
from app.editing import store as editing
from app.editing.commands import Command, sentence_of
from app.editing.preview import reading_of
from app.editing.stored import command_to_json
from app.methodology.benchmark_rides import LoadedBenchmarks
from app.methodology.loader import LoadedMethodology
from app.methodology.threshold_tests import LoadedThresholdTests
from app.planner import store as plans
from app.planner.brief import WeekBrief
from app.planner.reads import next_week
from app.planner.stored import brief_planned
from app.settings import Settings
from app.words.door import Sentence
from app.words.languages import DEFAULT
from app.words.wording import catalogs_in_use, current_language, speaking, using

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
# A message that points at a workout its page would not find (attach a workout).
WORKOUT_GONE = "A workout attached to this message is no longer there"

# The longest message the athlete may send, after trimming.
TEXT_LENGTH = 4000
# The most workouts one message may point at (attach a workout).
ABOUT_MOST = 3

# What an activity with no name is called, as its page calls it (`UNTITLED` in
# `frontend/src/pages/ActivityPage.tsx`): a workout a message points at always has a title.
UNTITLED = "Untitled"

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
        "breaks, each planned session's place in a double threshold day, who made it as it "
        "stands and whether the coach wrote it, each planned session's class and the activity "
        "that carried it out, each activity's session or that nothing planned it, and in the "
        "week that holds today your readiness: its verdict, the day judged, its sentence and "
        "which of sleep, HRV and resting heart rate are flagged, never their values."
    ),
    "get_planned_session": (
        "When it reads a planned session: its title, day, steps and targets, the heart rate "
        "ceiling of a step that has one, its template and level, its place in a double "
        "threshold day, why it was planned, whether the coach wrote it and the purpose it "
        "gave, the thresholds it was made with, the run's LTHR among them when the plan "
        "read it, and what was done against it: the activity that carried it out with its "
        "name, length and load, its time and load against the session's and its class, and "
        "for a key session how much of its work was in, below and above its target range "
        "and whether your heart rate went over its ceiling, or that it was missed."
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
        "rate and power, its loads and the thresholds behind them, its copies, what you said "
        "of the workout in its check-in (the effort, how it felt and the reasons you ticked), "
        "and the planned session it carried out with its title, length, load and class, or "
        "that nothing planned it."
    ),
    "get_adaptation_report": (
        "When it reads a weekly adaptation report: the week judged, its load against its "
        "target, each planned session with its title, length, load and class and the "
        "activity that carried it out, the activities nothing planned, the changes for the "
        "next week each with its rule's sentence, the FTP, threshold pace and CSS proposals "
        "that stand, and the level of each key template, with whether each session of its run "
        f"counted and why, a session you rated {HOLDING_EFFORTS} for effort among them, and never "
        "the effort, how it felt or the reasons themselves."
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
    "get_race_day": (
        "When it reads an event's race day: the event's name, day, priority, discipline and "
        "format, each leg's range in beats per minute, power or pace worked out from your "
        "thresholds in force today, a run's heart rate ceiling, a swim's and a run's times, "
        "the thresholds not set, and the warm-ups."
    ),
    "propose_brief": (
        "When it drafts a week's brief: the parts it chose with its reason, and the week the "
        "engine builds from them, with each session's day, time, title, length and load, "
        "each session's place in a double threshold day and the double threshold days you "
        "wished that it does not hold, the rules the week breaks, and whether generating it "
        "would replace a week planned or changed by hand. Nothing is stored until you "
        "generate the week."
    ),
    "propose_sessions": (
        "When it writes sessions of a week: the sessions it wrote with their titles, purposes "
        "and steps, and its reason, and the week as they would leave it, with each session's "
        "day, time, title, length, load, steps and targets in watts, beats per minute or pace "
        "worked out from your thresholds, the sessions it removes, the week's sums and the "
        "rules it breaks. Nothing is stored until you use the draft."
    ),
    "propose_changes": (
        "When it drafts a change of a week through the editor: the commands it chose with its "
        "reason, and the week before and after them, with each session's day, time, title, "
        "length and load, the week's sums, fitness, fatigue and form, and the rules it breaks. "
        "Nothing is stored until you apply the change."
    ),
}

NEVER_SENT = (
    "Never sent: activity streams, GPS positions, your name, Intervals.icu's ids, "
    "your password or your Intervals.icu API key.",
    "Never sent: the values of your sleep, HRV and resting heart rate; only the readiness "
    "verdict worked out from them, and which of them are flagged, is sent.",
    "Never sent: what you logged as taken during a workout and how your gut felt, and when "
    "you answered its check-in.",
    "Not read at all yet: your heart-rate weighting.",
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
    sent_to_provider: list[Sentence]


class ConversationListed(BaseModel):
    id: uuid.UUID
    # The athlete's own words, never worded; so is the title of `ConversationDetail`.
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
    sentence: Sentence | None


# --- the drafts as the card reads them --------------------------------------------------------
#
# A tool's result is stored, compared and read again by the model in English
# (`app.chat.drafts`), so the models of `app.chat.tools` hold plain text and are left alone.
# These are the same fields, in the same order, with a title, a template's name and a fixed
# sentence worded as the answer is written. The coach's own words, a reason (`why`) and a
# purpose, never are.


class ShownKey(DraftKey):
    name: Sentence


class ShownBrief(DraftBrief):
    keys: list[ShownKey] | None  # type: ignore[assignment]


class ShownLeftOut(DraftLeftOut):
    sentence: Sentence


class ShownDoubleLeftOut(DoubleDayLeftOut):
    sentence: Sentence


class ShownWarning(WeekWarning):
    sentence: Sentence


class ShownBriefSession(DraftSession):
    title: Sentence
    reason: Sentence


class ShownBriefWeek(DraftWeek):
    limited_by: Sentence
    left_out: list[ShownLeftOut]  # type: ignore[assignment]
    # Left out of the answer when there is none, as in the tool's result.
    doubles_left_out: list[ShownDoubleLeftOut] = Field(  # type: ignore[assignment]
        default_factory=list, exclude_if=lambda value: not value
    )
    sessions: list[ShownBriefSession]  # type: ignore[assignment]
    warnings: list[ShownWarning] = Field(  # type: ignore[assignment]
        default_factory=list, exclude_if=lambda value: not value
    )


class ShownDraftSession(SessionsDraftSession):
    # A template's name, or the title the coach wrote, which has no words unless it is one.
    title: Sentence
    reason: Sentence


class ShownRemoved(SessionsRemoved):
    title: Sentence


def _as_shown[Shown: BaseModel](shown: type[Shown], given: BaseModel) -> Shown:
    """A part of a draft in the route's own model of it, each value as it is."""
    return shown.model_validate(given, from_attributes=True)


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
    # the coach was shown, in the language asked for. The coach's reason is the brief's
    # `why`.
    brief: ShownBrief
    week: ShownBriefWeek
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
# kinds (`DraftStanding` too) are worked out from one ordering of the two kinds, the
# order of the rows that hold their results in the conversation (`_standing_of`). Used
# is told by the week's newest change (`_used`), past by what the draft read of the week
# (`_still_as_read`).
SessionsDraftStanding = Literal["offered", "used", "replaced", "past"]


class ShownSessionsDraft(BaseModel):
    """A draft of a week's sessions by the coach, as its conversation shows it (step C4 of
    the coach). The removed sessions, the sessions, the warnings and the numbers are the
    tool's result as stored: the athlete is shown what the coach was shown, in the language
    asked for."""

    # The id of the stored row that holds the tool's result.
    id: uuid.UUID
    # The week drafted, Monday to Sunday.
    week_start: date
    week_end: date
    standing: SessionsDraftStanding
    # Whether a day of the week is already before today and the week is not over
    # (`week_start < today <= week_end`): the days that passed stay as they are. Worked
    # out when read, never stored (the coach may change the week under way, 2026-12-15).
    under_way: bool
    # The coach's reason, trimmed.
    why: str
    removed: list[ShownRemoved]
    sessions: list[ShownDraftSession]
    warnings: list[ShownWarning]
    target_load: float
    load: float
    planned_seconds: int
    by_sport: list[DraftSportSum]


class ShownChangesDraft(BaseModel):
    """A draft of a change through the editor's commands by the coach, as its conversation
    shows it (step 9 of stage 4). The commands are the stored arguments', and `before` and
    `after` the tool's result as stored: exactly what POST /commands/preview answered for
    those commands on that week when the draft was made."""

    # The id of the stored row that holds the tool's result.
    id: uuid.UUID
    # The week changed, Monday to Sunday.
    week_start: date
    week_end: date
    # As a draft of sessions stands (`SessionsDraftStanding`).
    standing: SessionsDraftStanding
    # `week_start < today <= week_end`, worked out when read.
    under_way: bool
    # The coach's reason, trimmed.
    why: str
    # 1 to 8, in the order applied, in the shapes POST /commands/preview takes.
    commands: list[SessionCommandSent]
    before: PreviewSide
    after: PreviewSide


class ShownAbout(BaseModel):
    """A workout a message pointed at, as it was when the message was sent (attach a
    workout)."""

    kind: store.AboutKind
    id: uuid.UUID
    # The workout's day on the athlete's calendar.
    day: date
    # Its title, or its name then; never empty: an activity with no name is `UNTITLED`.
    # Worded here alone: the one stored is said to the model at each turn, in English.
    title: Sentence


class ShownMessage(BaseModel):
    """A message as the screen shows it."""

    id: uuid.UUID
    role: Literal["athlete", "coach"]
    text: str
    # What the server stored when an athlete's message was sent: the workouts it pointed
    # at, in the order sent. Empty on every coach message and on a message that points
    # at nothing.
    about: list[ShownAbout]
    # The labels of the tools a coach message read, in order; empty for the athlete's.
    tools: list[Sentence]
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
    # empty on every other message (step C4 of the coach).
    sessions_drafts: list[ShownSessionsDraft]
    # The drafts of a change through the editor's commands, placed and ordered as `drafts`
    # are; empty on every other message (step 9 of stage 4).
    changes_drafts: list[ShownChangesDraft]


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


class SaidAbout(BaseModel):
    """A workout a message of the athlete points at (attach a workout)."""

    kind: store.AboutKind
    id: uuid.UUID


class Said(BaseModel):
    """A message of the athlete."""

    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TEXT_LENGTH)
    ]
    # Made by the client; sent again, the same turn is replayed or continued.
    client_id: uuid.UUID
    # The workouts it points at: none to `ABOUT_MOST`, none twice; none when left out.
    # Sent again with the same `client_id`, the stored ones stand.
    about: Annotated[list[SaidAbout], Field(max_length=ABOUT_MOST)] = []

    @field_validator("about")
    @classmethod
    def _none_twice(cls, about: list[SaidAbout]) -> list[SaidAbout]:
        if len({(one.kind, one.id) for one in about}) != len(about):
            raise ValueError("a message points at a workout once")
        return about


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
    """`text`: a piece of the reply, as the model wrote it."""

    text: str


class ToolEvent(BaseModel):
    """`tool`: the coach is reading something."""

    label: Sentence


class DoneEvent(BaseModel):
    """`done`: the coach finished."""

    message_id: uuid.UUID
    unsupported_numbers: list[str]
    tokens: Tokens


class StoppedEvent(BaseModel):
    """`stopped`: the turn stopped before the coach finished."""

    reason: StoppedKind
    detail: Sentence


class ErrorEvent(BaseModel):
    """`error`: the turn failed."""

    kind: ErrorKind
    detail: Sentence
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
    """An event of the turn as a server-sent event, in the language being spoken."""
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


def encode_in_the_requests_language() -> Callable[[Outcome], bytes]:
    """`encode` in the language spoken now, wherever it is called.

    The thread of a turn runs in English, for the coach and for what is stored
    (`TurnStream`), and may not take the request's context. So the language and the catalogs
    are read here, in the request, and spoken around the writing of each event alone.
    """
    language, catalogs = current_language(), catalogs_in_use()

    def encoded(outcome: Outcome) -> bytes:
        with using(catalogs), speaking(language):
            return encode(outcome)

    return encoded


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
    messages: Sequence[store.StoredMessage],
    drafts: Mapping[uuid.UUID, list[ShownDraft]],
    sessions_drafts: Mapping[uuid.UUID, list[ShownSessionsDraft]],
    changes_drafts: Mapping[uuid.UUID, list[ShownChangesDraft]],
) -> list[ShownMessage]:
    """The athlete's messages and the coach's, in order. Tool results are left out, and so
    is a coach message with neither text nor a tool it read. `drafts`, `sessions_drafts`
    and `changes_drafts` are a turn's drafts of a brief, of sessions and of a change by the
    id of the athlete's message that started it, put on the turn's last coach message
    (design 10, ruling 4)."""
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
                    about=[
                        ShownAbout(kind=about.kind, id=about.id, day=about.day, title=about.title)
                        for about in one.about
                    ],
                    tools=[],
                    unsupported_numbers=[],
                    client_id=one.client_id,
                    ended=_ended(one.turn_end),
                    drafts=[],
                    sessions_drafts=[],
                    changes_drafts=[],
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
                    about=[],
                    tools=labels,
                    unsupported_numbers=list(one.unsupported_numbers or ()),
                    client_id=None,
                    ended=None,
                    drafts=[],
                    sessions_drafts=[],
                    changes_drafts=[],
                )
            )
            if turn is not None:
                last_reply[turn] = len(shown) - 1
    placed: tuple[tuple[str, Mapping[uuid.UUID, Sequence[BaseModel]]], ...] = (
        ("drafts", drafts),
        ("sessions_drafts", sessions_drafts),
        ("changes_drafts", changes_drafts),
    )
    for name, by_turn in placed:
        for turn_id, its in by_turn.items():
            # A draft's call is a coach message with a label, so its turn has one.
            place = last_reply[turn_id]
            shown[place] = shown[place].model_copy(update={name: its})
    return shown


@dataclass
class _Weeks:
    """What the standings of a conversation's drafts read of the plan, each once: the
    newest plan of each week drafted, the newest change of each of those plans, and the
    week Generate makes now. Nothing is read until asked."""

    session: Session
    athlete: Athlete
    installed: Mapping[str, LoadedMethodology]
    tests: LoadedThresholdTests
    now: datetime
    plans: dict[date, PlanRow | None] = field(default_factory=dict)
    changes: dict[uuid.UUID, PlanChange | None] = field(default_factory=dict)
    week_now: list[date] = field(default_factory=list)

    def newest_plan(self, monday: date) -> PlanRow | None:
        if monday not in self.plans:
            self.plans[monday] = plans.newest_plan_of_week(self.session, self.athlete.id, monday)
        return self.plans[monday]

    def newest_change(self, plan: PlanRow) -> PlanChange | None:
        if plan.id not in self.changes:
            self.changes[plan.id] = editing.newest_change(self.session, plan)
        return self.changes[plan.id]

    def generate_makes(self) -> date:
        """The Monday of the week Generate makes now."""
        if not self.week_now:
            today = today_of(self.athlete, self.now)
            self.week_now.append(
                next_week(today, plans.planned_mondays(self.session, self.athlete.id)).first_day
            )
        return self.week_now[0]


@dataclass(frozen=True)
class _Standings:
    """The drafts of a conversation with their standing, each kind by the id of the
    athlete's message that started their turn."""

    briefs: dict[uuid.UUID, list[ShownDraft]]
    sessions: dict[uuid.UUID, list[ShownSessionsDraft]]
    changes: dict[uuid.UUID, list[ShownChangesDraft]]


def _standing_of(
    weeks: _Weeks,
    found: Sequence[FoundDraft],
    found_sessions: Sequence[FoundSessionsDraft],
    found_changes: Sequence[FoundChangesDraft],
    order: Mapping[uuid.UUID, int],
) -> _Standings:
    """The drafts of a brief, of sessions and of a change with their standing. `order` is
    the place of each stored row in the conversation: the three kinds are one ordering,
    and only the newest draft of any kind can be offered (steps C4 of the coach and 9 of
    stage 4). Reads nothing of the plan when there is no draft, and each week's newest
    plan once whatever the number of its drafts."""
    if not found and not found_sessions and not found_changes:
        return _Standings({}, {}, {})
    newest = _newest(order, found, found_sessions, found_changes)
    return _Standings(
        briefs=_briefs_standing(weeks, found, newest),
        sessions=_sessions_standing(weeks, found_sessions, newest),
        changes=_changes_standing(weeks, found_changes, newest),
    )


def _newest(
    order: Mapping[uuid.UUID, int],
    *kinds: Sequence[FoundDraft | FoundSessionsDraft | FoundChangesDraft],
) -> uuid.UUID:
    """The id of the newest draft of the conversation, of any kind, by the place of the row
    that holds its result; the one ordering the standings and the routes that use a draft
    read."""
    return max((one.id for kind in kinds for one in kind), key=order.__getitem__)


def _briefs_standing(
    weeks: _Weeks, found: Sequence[FoundDraft], newest: uuid.UUID
) -> dict[uuid.UUID, list[ShownDraft]]:
    """The drafts of a brief with their standing (`DraftStanding`): replaced by a newer
    draft of either kind."""
    newest_brief: dict[date, WeekBrief | None] = {}
    for one in found:
        monday = one.result.week_start
        if monday not in newest_brief:
            plan = weeks.newest_plan(monday)
            newest_brief[monday] = None if plan is None else brief_planned(plan.parameters)
    by_turn: dict[uuid.UUID, list[ShownDraft]] = {}
    for one in found:
        monday = one.result.week_start
        planned = edited = False
        standing: DraftStanding
        if newest_brief[monday] == one.brief:
            standing = "generated"
        elif one.id != newest:
            standing = "replaced"
        elif monday == weeks.generate_makes():
            standing = "offered"
            plan = weeks.newest_plan(monday)
            planned = plan is not None
            edited = plan is not None and plans.generated_week(weeks.session, plan).edited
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
                brief=_as_shown(ShownBrief, one.result.brief),
                week=_as_shown(ShownBriefWeek, week),
                standing=standing,
                planned=planned,
                edited=edited,
            )
        )
    return by_turn


def _used(weeks: _Weeks, monday: date, commands: Sequence[Command]) -> bool:
    """Whether a draft was used for its week, the week from `monday`: the newest change of
    the newest plan of its week was drafted by the coach and holds the draft's own
    commands, as the route stores them (`use_written`, `use_commands`). A later change by
    hand, or a week generated again, leaves it not used."""
    plan = weeks.newest_plan(monday)
    if plan is None:
        return False
    change = weeks.newest_change(plan)
    return (
        change is not None
        and change.drafted_by == editing.COACH
        and change.commands == [command_to_json(one) for one in commands]
    )


def _still_as_read(weeks: _Weeks, monday: date, draft_read: str) -> bool:
    """Whether a draft's week, the week from `monday`, is as the draft read it
    (`draft_read`), as far as a read can tell without making a week: for a week not
    planned when drafted, that it is still not planned and is the week Generate makes now
    (the route then makes it and compares what it made); for a planned week, that its
    sessions read as they did (`reading_of`), the editor reading the week as an edit
    reads it."""
    plan = weeks.newest_plan(monday)
    if draft_read.startswith(UNMADE):
        return plan is None and monday == weeks.generate_makes()
    if plan is None:
        return False
    try:
        read = editing.read_week(
            weeks.session,
            weeks.athlete,
            weeks.installed,
            weeks.tests,
            weeks.now,
            monday,
        )
    except Refused:
        return False
    return reading_of(read.held) == draft_read


def _draft_standing(
    weeks: _Weeks,
    draft_id: uuid.UUID,
    monday: date,
    sunday: date,
    commands: Sequence[Command],
    draft_read: str,
    newest: uuid.UUID,
) -> SessionsDraftStanding:
    """Where a draft of sessions or of a change stands: `used`, else `replaced` by a newer
    draft of any kind, else `past` when its week is over or is no longer as the draft read
    it, else `offered`."""
    if _used(weeks, monday, commands):
        return "used"
    if draft_id != newest:
        return "replaced"
    if sunday < today_of(weeks.athlete, weeks.now) or not _still_as_read(weeks, monday, draft_read):
        return "past"
    return "offered"


def _sessions_standing(
    weeks: _Weeks, found: Sequence[FoundSessionsDraft], newest: uuid.UUID
) -> dict[uuid.UUID, list[ShownSessionsDraft]]:
    """The drafts of sessions with their standing (`SessionsDraftStanding`): `used`, else
    `replaced` by a newer draft of either kind, else `past` when its week is over or is no
    longer as the draft read it, else `offered`."""
    by_turn: dict[uuid.UUID, list[ShownSessionsDraft]] = {}
    today = today_of(weeks.athlete, weeks.now)
    for one in found:
        draft = one.draft
        by_turn.setdefault(one.turn, []).append(
            ShownSessionsDraft(
                id=one.id,
                week_start=one.result.week_start,
                week_end=one.result.week_end,
                standing=_draft_standing(
                    weeks,
                    one.id,
                    one.result.week_start,
                    one.result.week_end,
                    (one.command,),
                    draft.read,
                    newest,
                ),
                under_way=one.result.week_start < today <= one.result.week_end,
                why=one.result.why,
                removed=[_as_shown(ShownRemoved, each) for each in draft.removed],
                sessions=[_as_shown(ShownDraftSession, each) for each in draft.sessions],
                warnings=[_as_shown(ShownWarning, each) for each in draft.warnings],
                target_load=draft.target_load,
                load=draft.load,
                planned_seconds=draft.planned_seconds,
                by_sport=draft.by_sport,
            )
        )
    return by_turn


def _changes_standing(
    weeks: _Weeks, found: Sequence[FoundChangesDraft], newest: uuid.UUID
) -> dict[uuid.UUID, list[ShownChangesDraft]]:
    """The drafts of a change with their standing, as the drafts of sessions stand
    (`_draft_standing`)."""
    by_turn: dict[uuid.UUID, list[ShownChangesDraft]] = {}
    today = today_of(weeks.athlete, weeks.now)
    for one in found:
        result = one.result
        by_turn.setdefault(one.turn, []).append(
            ShownChangesDraft(
                id=one.id,
                week_start=result.week_start,
                week_end=result.week_end,
                standing=_draft_standing(
                    weeks,
                    one.id,
                    result.week_start,
                    result.week_end,
                    one.commands,
                    one.draft.read,
                    newest,
                ),
                under_way=result.week_start < today <= result.week_end,
                why=result.why,
                commands=list(one.arguments.commands),
                before=one.draft.before,
                after=one.draft.after,
            )
        )
    return by_turn


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_CONVERSATION)


def _read(
    request: Request, session: Session, conversation_id: uuid.UUID
) -> tuple[Athlete, store.StoredConversation]:
    """The session's athlete and a conversation of theirs; another athlete's is not found.
    Not inside a transaction (`session_athlete`)."""
    athlete = session_athlete(request, session)
    if athlete is None:
        raise _not_found()
    try:
        return athlete, store.read_conversation(session, athlete.id, conversation_id)
    except store.ConversationNotFound:
        raise _not_found() from None


def _found[Draft](
    reader: Callable[[Sequence[store.StoredMessage]], tuple[Draft, ...]],
    messages: Sequence[store.StoredMessage],
) -> tuple[Draft, ...]:
    """The drafts a reader of `app.chat.drafts` finds, read in English whatever language the
    request asks for. Call the three readers through here alone.

    A tool's result is stored in English, and a reader takes one for a draft only when it
    is exactly what its model writes. A `Sentence` in it would be written in the request's
    language, and the draft lost. What is found is worded when the answer is written.
    """
    with speaking(DEFAULT):
        return reader(messages)


def _detail(
    session: Session,
    athlete: Athlete,
    state: State,
    conversation: store.StoredConversation,
) -> ConversationDetail:
    """The conversation as the screen shows it, its drafts' standing as the tables stand at
    the clock's now, read with the installed files of `state`."""
    info = conversation.info
    messages = conversation.messages
    standings = _standing_of(
        _Weeks(session, athlete, state.methodologies, state.threshold_tests, state.clock()),
        _found(drafts_of, messages),
        _found(sessions_drafts_of, messages),
        _found(changes_drafts_of, messages),
        {one.id: at for at, one in enumerate(messages)},
    )
    return ConversationDetail(
        id=info.id,
        title=info.title,
        started_at=info.started_at,
        provider=info.provider,
        model=info.model,
        tokens=_summed(messages),
        messages=_shown(messages, standings.briefs, standings.sessions, standings.changes),
    )


# --- the JSON routes ------------------------------------------------------------------------------

_NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": NO_SUCH_CONVERSATION}}


@router.get("/coach")
def get_coach(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> CoachStatus:
    """Whether the coach is connected, the day's turns, and what talking to it sends."""
    settings: Settings = request.app.state.settings
    provider = _provider(request.app.state)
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
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Conversations:
    """The athlete's conversations with at least one message of theirs, newest first."""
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
    athlete_id = athlete_id_of(request)
    with Session(state.engine) as session:
        with session.begin():
            athlete = session.get(Athlete, athlete_id) if athlete_id is not None else None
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
        return _detail(session, athlete, state, conversation)


@router.get("/coach/conversations/{conversation_id}", responses=_NOT_FOUND)
def get_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> ConversationDetail:
    """A conversation's messages as the screen shows them, each draft with its standing as
    the tables stand now. Writes nothing."""
    athlete, conversation = _read(request, session, conversation_id)
    return _detail(session, athlete, request.app.state, conversation)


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
    conversation, of either kind (step C4 of the coach). Then Generate judges everything
    anew through its own function
    (`generate_week`), with its own statuses and sentences, and stores nothing when it
    refuses; the same brief already planned answers the plan stored and writes
    nothing, so this is safe to send twice. It asks no model, so it works while the
    coach is not connected, and takes no turn's lock.
    """
    state = request.app.state
    with Session(state.engine) as session:
        athlete, conversation = _read(request, session, conversation_id)
    messages = conversation.messages
    found = _found(drafts_of, messages)
    place = next((at for at, one in enumerate(found) if one.id == draft_id), None)
    if place is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_DRAFT)
    # A newer draft of any kind replaces it (steps C4 of the coach and 9 of stage 4).
    _the_newest(messages, draft_id)
    draft = found[place]
    return generate_week(
        state.engine,
        athlete.id,
        state.methodologies,
        state.threshold_tests,
        state.clock(),
        week_start=draft.result.week_start,
        replace=said.replace,
        brief=draft.brief,
        why=draft.why,
        by="coach",
        # The installed benchmark rides, as POST /plan/generate hands them (step B4, part
        # 2): the draft was made on the file that ships, which is the one installed.
        benchmarks=state.benchmarks,
    )


def _the_newest(messages: Sequence[store.StoredMessage], draft_id: uuid.UUID) -> None:
    """Refuse a draft of the conversation's `messages` with `NEWER_DRAFT` when a newer draft
    of any of the three kinds stands, by the one ordering the standings read (`_newest`)."""
    order = {one.id: at for at, one in enumerate(messages)}
    newest = _newest(
        order,
        _found(drafts_of, messages),
        _found(sessions_drafts_of, messages),
        _found(changes_drafts_of, messages),
    )
    if newest != draft_id:
        raise HTTPException(status.HTTP_409_CONFLICT, NEWER_DRAFT)


_USE_REFUSALS: dict[int | str, dict[str, Any]] = {
    404: {"description": "There is no such conversation, or no such draft in it"},
    409: {
        "description": (
            f"{NEWER_DRAFT}; there is no athlete yet; {editing.WEEK_CHANGED.removesuffix('.')};"
            " the week's methodology file is no longer installed as it was; or, for a week"
            " not planned yet, Generate's own refusals as POST /plan/generate answers them:"
            " the week is not the one Generate makes now, something is missing, the week"
            " cannot be planned"
        )
    },
    422: {"description": "The editor refuses the draft now, with the draft's own sentence"},
}


@router.post(
    "/coach/conversations/{conversation_id}/sessions-drafts/{draft_id}/use",
    responses=_USE_REFUSALS,
)
def use_sessions_draft(conversation_id: uuid.UUID, draft_id: uuid.UUID, request: Request) -> Plan:
    """Write a draft of sessions into its week, as the athlete accepted it, and answer what
    POST /plan/generate answers (step C4 of the coach, contract section 5).

    Nothing of the draft comes from the request: its sessions are read from the stored
    arguments. The draft must be the newest of its conversation, of either kind. In one
    transaction: a week not planned when the draft was made is generated first, as the
    methodology fills it with no brief, by Generate's own function and with its
    refusals, and it must hold the very sessions the draft was made on (what the draft
    read of the week Generate would make), else `WEEK_CHANGED`; then the editor writes
    the draft through the one path of a change (`use_written`), which refuses a week no
    longer as the draft read it. A refusal writes nothing. The same draft used twice
    stores one change and answers the same. It asks no model, so it works while the
    coach is not connected.
    """
    state = request.app.state
    with Session(state.engine) as session:
        theirs, conversation = _read(request, session, conversation_id)
    messages = conversation.messages
    found = _found(sessions_drafts_of, messages)
    draft = next((one for one in found if one.id == draft_id), None)
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_DRAFT)
    _the_newest(messages, draft_id)
    installed: Mapping[str, LoadedMethodology] = state.methodologies
    tests: LoadedThresholdTests = state.threshold_tests
    now: datetime = state.clock()
    week_start = draft.result.week_start
    command = draft.command
    athlete_id = theirs.id
    with Session(state.engine) as session:
        with session.begin():
            athlete = session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                read = draft.draft.read
                if read.startswith(UNMADE) and (
                    plans.newest_plan_of_week(session, athlete.id, week_start) is None
                ):
                    read = _made_as_read(
                        session, athlete, installed, tests, now, week_start, read, state.benchmarks
                    )
                editing.use_written(
                    session,
                    athlete,
                    installed,
                    tests,
                    now,
                    week_start,
                    remove=command.remove,
                    add=command.add,
                    remove_all=command.remove_all,
                    read=read,
                    # The coach's reason, stored with the change (step 8 of stage 4).
                    why=draft.result.why,
                )
            except Refused as refused:
                # A refusal's sentence goes without its last full stop: the frontend adds it.
                raise HTTPException(
                    status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")
                ) from None
            except editing.CommandsRefused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, sentence_of(refused.refusal)
                ) from None
        return read_plan(session, athlete, installed, tests, now, benchmarks=state.benchmarks)


def _made_as_read(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    week_start: date,
    read: str,
    benchmarks: LoadedBenchmarks,
) -> str:
    """Generate the week of a draft made before it was planned, as the methodology fills it
    with no brief, inside the caller's transaction; what `use_written` must then find of
    it (`reading_of` of its sessions as stored).

    The draft was made on the week Generate would make then, held with no ids
    (`app.chat.tools.propose_sessions._unmade`), and is written into the week stored
    now only when that is the same week: its sessions, their ids set aside, read as the
    draft read them. Otherwise Generate no longer makes the week the draft showed, as a
    brief's draft goes past, and it is refused with `WEEK_CHANGED`. Generate's own
    refusals (`store.generate`) are raised as they are. `benchmarks` are the installed
    benchmark rides, as POST /plan/generate hands them (step B4, part 2).
    """
    plans.generate(
        session,
        athlete,
        installed,
        tests,
        now,
        week_start=week_start,
        replace=False,
        benchmarks=benchmarks,
    )
    held = editing.read_week(session, athlete, installed, tests, now, week_start).held
    if UNMADE + reading_of([dataclasses.replace(one, id=None) for one in held]) != read:
        raise Refused(editing.WEEK_CHANGED)
    return reading_of(held)


_CHANGES_REFUSALS: dict[int | str, dict[str, Any]] = {
    404: {"description": "There is no such conversation, or no such draft in it"},
    409: {
        "description": (
            f"{NEWER_DRAFT}; there is no athlete yet; {editing.WEEK_CHANGED.removesuffix('.')};"
            " the week has not been generated; its methodology file is no longer installed as"
            f" it was; or {editing.TRAINED.removesuffix('.')}: a session a command names was"
            " trained since"
        )
    },
    422: {"description": "The editor refuses a command now, with the editor's own sentence"},
}


@router.post(
    "/coach/conversations/{conversation_id}/changes-drafts/{draft_id}/use",
    responses=_CHANGES_REFUSALS,
)
def use_changes_draft(conversation_id: uuid.UUID, draft_id: uuid.UUID, request: Request) -> Plan:
    """Apply a draft of a change through the editor's commands to its week, as the athlete
    accepted it, and answer what POST /plan/generate answers (step 9 of stage 4).

    Nothing of the draft comes from the request: its commands are read from the stored
    arguments. The draft must be the newest of its conversation, of any kind. In one
    transaction the editor applies them through the one path of a change (`use_commands`),
    which refuses a week no longer as the draft read it and a command that names a session
    already trained. A refusal writes nothing. The same draft used twice stores one change
    and answers the same. It asks no model, so it works while the coach is not connected.
    """
    state = request.app.state
    with Session(state.engine) as session:
        theirs, conversation = _read(request, session, conversation_id)
    messages = conversation.messages
    found = _found(changes_drafts_of, messages)
    draft = next((one for one in found if one.id == draft_id), None)
    if draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_DRAFT)
    _the_newest(messages, draft_id)
    installed: Mapping[str, LoadedMethodology] = state.methodologies
    tests: LoadedThresholdTests = state.threshold_tests
    now: datetime = state.clock()
    athlete_id = theirs.id
    with Session(state.engine) as session:
        with session.begin():
            athlete = session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                editing.use_commands(
                    session,
                    athlete,
                    installed,
                    tests,
                    now,
                    draft.result.week_start,
                    draft.commands,
                    read=draft.draft.read,
                    # The coach's reason, stored with the change (step 8 of stage 4).
                    why=draft.result.why,
                )
            except Refused as refused:
                # A refusal's sentence goes without its last full stop: the frontend adds it.
                raise HTTPException(
                    status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")
                ) from None
            except editing.CommandsRefused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, sentence_of(refused.refusal)
                ) from None
        return read_plan(session, athlete, installed, tests, now, benchmarks=state.benchmarks)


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
    # Whose it is comes first: another athlete's is not found, its turn running or not,
    # and is never taken.
    with Session(state.engine) as session:
        athlete = session_athlete(request, session)
        if athlete is None:
            raise _not_found()
        athlete_id = athlete.id
        try:
            store.find_conversation(session, athlete_id, conversation_id)
        except store.ConversationNotFound:
            raise _not_found() from None
    turns: CoachTurns = state.coach_turns
    if not turns.take(conversation_id):
        raise HTTPException(status.HTTP_409_CONFLICT, TURN_RUNNING)
    try:
        with Session(state.engine) as session, session.begin():
            try:
                store.delete_conversation(session, athlete_id, conversation_id, now=state.clock())
            except store.ConversationNotFound:
                raise _not_found() from None
    finally:
        turns.release(conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- the stream -----------------------------------------------------------------------------------


def turn_instructions(
    session: Session, athlete: Athlete, installed: Mapping[str, LoadedMethodology]
) -> str:
    """The stable instructions of a turn: the prompt, and the coach notes of the methodology
    the athlete chose in Settings now, read as the tools read it. The prompt alone when none
    is chosen, the one chosen is not installed, or it has no notes."""
    chosen = read_methodologies(session, athlete, installed).chosen
    notes = None if chosen is None else installed[chosen].notes
    return instructions(notes=None if notes is None else notes.text)


def _find(
    request: Request, conversation_id: uuid.UUID
) -> tuple[uuid.UUID, store.ConversationInfo, str]:
    """The athlete's id, the conversation and the turn's instructions, in a short session
    closed before the stream."""
    state = request.app.state
    with Session(state.engine) as session:
        athlete = session_athlete(request, session)
        if athlete is None:
            raise _not_found()
        try:
            info = store.find_conversation(session, athlete.id, conversation_id)
        except store.ConversationNotFound:
            raise _not_found() from None
        return athlete.id, info, turn_instructions(session, athlete, state.methodologies)


def _workout(session: Session, athlete: Athlete, said: SaidAbout) -> store.About | None:
    """A workout a message points at, as its page reads it for the athlete: a planned
    session as `GET /plan/sessions/{id}` finds it (not one deleted or of a plan that
    was replaced), an activity as `GET /activities/{id}` finds it (not one gone from
    Intervals.icu) and of this athlete. None when its page would not find it."""
    if said.kind == "planned_session":
        try:
            session_detail = read_planned_session(session, athlete, said.id)
        except NoSuchSession:
            return None
        return store.About(
            kind=said.kind, id=said.id, day=session_detail.day, title=session_detail.title
        )
    activity = read_activity(session, athlete, said.id)
    if activity is None:
        return None
    name = activity.name
    # A name of spaces alone shows as nothing on its page: the title is never empty.
    title = name if name is not None and name.strip() else UNTITLED
    return store.About(kind=said.kind, id=said.id, day=activity.day, title=title)


def _resolve(
    engine: Engine, athlete_id: uuid.UUID, conversation_id: uuid.UUID, said: Said
) -> tuple[store.About, ...]:
    """The athlete's workouts a new message points at, read in a short session closed before the
    stream; none for a `client_id` already stored, whose stored ones stand. A 404 with
    `WORKOUT_GONE` when any is not found, before anything is stored."""
    if not said.about:
        return ()
    with Session(engine) as session:
        athlete = session.get(Athlete, athlete_id)
        if athlete is None:
            raise _not_found()
        if store.user_message_of(session, conversation_id, str(said.client_id)) is not None:
            return ()
        found = [_workout(session, athlete, one) for one in said.about]
    resolved = tuple(one for one in found if one is not None)
    if len(resolved) != len(found):
        raise HTTPException(status.HTTP_404_NOT_FOUND, WORKOUT_GONE)
    return resolved


_STREAMED = (
    "The turn as server-sent events: text, tool, and last exactly one of done, "
    "stopped and error, with keep-alive comments between"
)


@router.post(
    "/coach/conversations/{conversation_id}/messages",
    responses={
        200: {"description": _STREAMED, "content": {"text/event-stream": {}}},
        404: {
            "description": (
                f"{NO_SUCH_CONVERSATION}; or {WORKOUT_GONE}: a workout the message points at"
                " is not found as its page reads it"
            )
        },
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
    finished turn without asking the model, and continues an unfinished one; the text and
    the workouts it points at are the stored ones.

    The workouts a new message points at are read as their pages read them before the
    stream: one not found refuses the message with `WORKOUT_GONE`, and nothing is stored,
    no turn starts and none of the day's turns is counted (attach a workout)."""
    state = request.app.state
    settings: Settings = state.settings
    provider = _provider(state)
    # Read at each turn, a continuation's too: a turn continued after the athlete chose
    # another methodology is sent the notes of the one chosen now.
    athlete_id, info, stable = await run_in_threadpool(_find, request, conversation_id)
    if provider is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CONNECTED)
    if (info.provider, info.model) != (provider.name, settings.coach_model):
        raise HTTPException(status.HTTP_409_CONFLICT, OTHER_MODEL)
    about = await run_in_threadpool(_resolve, state.engine, athlete_id, conversation_id, said)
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
            about=about,
        )

    try:
        stream = TurnStream(
            turns=turns,
            conversation_id=conversation_id,
            run=run,
            encode=encode_in_the_requests_language(),
            keep_alive_seconds=state.coach_keep_alive_seconds,
        )
    except BaseException:
        turns.release(conversation_id)
        raise
    # From here the worker thread frees the conversation.
    stream.start()
    return TurnResponse(stream)
