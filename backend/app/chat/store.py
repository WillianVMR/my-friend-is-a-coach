"""The coach's conversations, written and read (spec 15; step C1 of the coach).

The only code that writes `conversation` and `conversation_message`. Plain
functions over a session, each meant to be called by the loop inside a short
transaction of its own (`with session.begin():`), so no connection is held
while a provider is asked. None of them commits: they flush, and the caller's
transaction commits or rolls back.

What they answer are plain values (`ConversationInfo`, `StoredMessage`,
`TurnState`), which stay usable once the session is closed.

A turn is a user message and every message after it up to the next user
message. Its end is stored on the user message that started it (`end_turn`),
null while it is unfinished. A message's number (`seq`) is taken once in a
conversation: two writers that read the same last number cannot both store,
and the second gets `SeqTaken`.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal, get_args

from psycopg.errors import UniqueViolation
from sqlalchemy import Date, cast, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.athlete.thresholds import today_of
from app.chat.contract import Message, ToolCall, Usage
from app.chat.stored import parts_from_json, parts_to_json
from app.db.models import CONVERSATION_TITLE_LENGTH, Athlete, Conversation, ConversationMessage

# A title is the first words of the athlete's first message, at most this many
# characters, the mark of a cut included.
TITLE_LENGTH = CONVERSATION_TITLE_LENGTH

# What ends a title that was cut.
CUT = "…"

# How a turn ended: the provider ended with text (`end`), the bound on tool
# rounds or on time was reached (`rounds`, `time`), the provider reached its
# ceiling on output tokens (`max_tokens`), the model refused (`refused`), the
# athlete stopped it or closed the connection (`stopped`), or a new message
# arrived while it was unfinished (`closed`).
TurnEnd = Literal["end", "rounds", "time", "max_tokens", "refused", "stopped", "closed"]

# What a message to the coach may point at (attach a workout).
AboutKind = Literal["planned_session", "activity"]

_SEQ_KEY = "uq_conversation_message_conversation_id_seq"
_CLIENT_ID_KEY = "uq_conversation_message_conversation_id_client_id"


class ConversationNotFound(Exception):
    """No such conversation for this athlete: it is another athlete's, deleted, or never was."""


class SeqTaken(Exception):
    """Another writer stored a message with the same number first. The transaction can
    only be rolled back."""


class ClientIdTaken(Exception):
    """A user message with this client id is already stored in the conversation. The
    transaction can only be rolled back."""


class TurnAlreadyEnded(Exception):
    """The turn already has its end, which is never changed."""


@dataclass(frozen=True)
class About:
    """A workout a user message points at, as it was when the message was sent (attach a
    workout): a planned session or an activity, its id, its day on the athlete's calendar
    and its title, or the name its page shows. Stored, never read again from the
    workout: a session renamed or deleted later leaves it as it was."""

    kind: AboutKind
    id: uuid.UUID
    day: date
    title: str


@dataclass(frozen=True)
class ConversationInfo:
    """A conversation as listed: its id, when it started, the provider and model it is
    pinned to, and its title, empty until its first message names it."""

    id: uuid.UUID
    started_at: datetime
    provider: str
    model: str
    title: str


@dataclass(frozen=True)
class StoredMessage:
    """A stored message: its id and number, the message, and what is stored beside it.

    `usage` is set on an assistant message the provider ended, `unsupported_numbers`
    on an assistant message whose numbers were checked; `client_id`, `turn_end` and
    `turn_ended_at` belong to a user message, `turn_end` None while its turn is
    unfinished. `created_at` is the application's clock when it was stored. `about`, the
    workouts a user message points at in the order sent, is empty on every other.
    """

    id: uuid.UUID
    seq: int
    message: Message
    usage: Usage | None
    unsupported_numbers: tuple[str, ...] | None
    client_id: str | None
    turn_end: TurnEnd | None
    turn_ended_at: datetime | None
    created_at: datetime
    about: tuple[About, ...] = ()


@dataclass(frozen=True)
class StoredConversation:
    """A conversation and its messages in order."""

    info: ConversationInfo
    messages: tuple[StoredMessage, ...]


@dataclass(frozen=True)
class TurnState:
    """Where a turn stands, as the loop acts on it.

    `messages` are the turn's so far, its user message first. `open_calls` are the
    tool calls of its last assistant message that have no stored result, in the
    order they were asked; `rounds` the tool rounds used so far, which is the
    number of its assistant messages that asked for tools.
    """

    messages: tuple[StoredMessage, ...]
    open_calls: tuple[ToolCall, ...]
    rounds: int

    @property
    def user(self) -> StoredMessage:
        """The user message that started the turn."""
        return self.messages[0]

    @property
    def end(self) -> TurnEnd | None:
        """How the turn ended, or None while it is unfinished."""
        return self.user.turn_end

    @property
    def finished(self) -> bool:
        return self.end is not None


# --- conversations ------------------------------------------------------------------------


def title_of(text: str) -> str:
    """The title of a conversation: the first words of `text`, its spaces and line breaks
    each made one space, cut on a word boundary to at most `TITLE_LENGTH` characters,
    `CUT` included when it was cut. A first word longer than that is itself cut. A
    ValueError for a text with no word."""
    words = text.split()
    if not words:
        raise ValueError("a title is made of at least one word")
    whole = " ".join(words)
    if len(whole) <= TITLE_LENGTH:
        return whole
    room = TITLE_LENGTH - len(CUT)
    kept = words[0][:room]
    for word in words[1:]:
        if len(kept) + 1 + len(word) > room:
            break
        kept = f"{kept} {word}"
    return kept + CUT


def _info(row: Conversation) -> ConversationInfo:
    return ConversationInfo(
        id=row.id,
        started_at=row.started_at,
        provider=row.provider,
        model=row.model,
        title=row.title,
    )


def start_conversation(
    session: Session,
    athlete_id: uuid.UUID,
    *,
    provider: str,
    model: str,
    now: datetime,
) -> ConversationInfo:
    """Store a new conversation of the athlete, pinned to `provider` and `model` and
    started at `now`. It holds no message yet, and its title is empty until
    `name_conversation` gives it one."""
    row = Conversation(
        athlete_id=athlete_id,
        started_at=now,
        provider=provider,
        model=model,
        title="",
    )
    session.add(row)
    session.flush()
    return _info(row)


def name_conversation(session: Session, conversation_id: uuid.UUID, text: str) -> bool:
    """Title the conversation `title_of(text)` when, and only when, its title is still
    empty, and say whether it did. A title once given is never changed, and a text
    with no word leaves the title empty."""
    if not text.split():
        return False
    named = session.scalar(
        update(Conversation)
        .where(Conversation.id == conversation_id, Conversation.title == "")
        .values(title=title_of(text))
        .returning(Conversation.id)
    )
    return named is not None


def conversations_of(session: Session, athlete_id: uuid.UUID) -> tuple[ConversationInfo, ...]:
    """The athlete's conversations, newest first, deleted ones left out. Of two that
    started at one instant, the one with the greater id comes first."""
    rows = session.scalars(
        select(Conversation)
        .where(Conversation.athlete_id == athlete_id, Conversation.deleted_at.is_(None))
        .order_by(Conversation.started_at.desc(), Conversation.id.desc())
    )
    return tuple(_info(row) for row in rows)


def _owned(session: Session, athlete_id: uuid.UUID, conversation_id: uuid.UUID) -> Conversation:
    row = session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.athlete_id == athlete_id,
            Conversation.deleted_at.is_(None),
        )
    )
    if row is None:
        raise ConversationNotFound
    return row


def find_conversation(
    session: Session, athlete_id: uuid.UUID, conversation_id: uuid.UUID
) -> ConversationInfo:
    """The athlete's conversation; `ConversationNotFound` when it is deleted, another
    athlete's or none."""
    return _info(_owned(session, athlete_id, conversation_id))


def read_conversation(
    session: Session, athlete_id: uuid.UUID, conversation_id: uuid.UUID
) -> StoredConversation:
    """The athlete's conversation with its messages in order; `ConversationNotFound` when
    it is deleted, another athlete's or none."""
    row = _owned(session, athlete_id, conversation_id)
    messages = session.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == row.id)
        .order_by(ConversationMessage.seq)
    )
    return StoredConversation(info=_info(row), messages=tuple(_stored(one) for one in messages))


def delete_conversation(
    session: Session, athlete_id: uuid.UUID, conversation_id: uuid.UUID, *, now: datetime
) -> None:
    """Delete the athlete's conversation: from `now` it is not found. Its rows are kept.
    `ConversationNotFound` when it is already deleted, another athlete's or none."""
    _owned(session, athlete_id, conversation_id).deleted_at = now
    session.flush()


# --- messages -----------------------------------------------------------------------------


def _numbers(value: object) -> tuple[str, ...] | None:
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(one, str) for one in value):
        raise ValueError("unsupported numbers are stored as a list of text")
    return tuple(value)


def about_to_json(about: Sequence[About]) -> list[dict[str, Any]]:
    """The workouts a message points at as the column holds them."""
    return [
        {"kind": one.kind, "id": str(one.id), "day": one.day.isoformat(), "title": one.title}
        for one in about
    ]


def about_from_json(value: object) -> tuple[About, ...]:
    """The workouts a message points at, read back from the column; none for null. A
    ValueError for a value `about_to_json` would not write."""
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ValueError("the workouts a message points at are stored as a list")
    read: list[About] = []
    for one in value:
        if not isinstance(one, dict) or set(one) != {"kind", "id", "day", "title"}:
            raise ValueError("a workout a message points at is stored as its four fields")
        kind, title = one["kind"], one["title"]
        if kind not in get_args(AboutKind) or not isinstance(title, str):
            raise ValueError("a workout a message points at is stored as its kind and title")
        read.append(
            About(
                kind=kind,
                id=uuid.UUID(one["id"]),
                day=date.fromisoformat(one["day"]),
                title=title,
            )
        )
    return tuple(read)


def _stored(row: ConversationMessage) -> StoredMessage:
    usage = (
        None
        if row.input_tokens is None
        else Usage(
            input_tokens=row.input_tokens,
            output_tokens=row.output_tokens,  # type: ignore[arg-type]
            cache_read_tokens=row.cache_read_tokens,  # type: ignore[arg-type]
            cache_write_tokens=row.cache_write_tokens,  # type: ignore[arg-type]
        )
    )
    if row.turn_end is not None and row.turn_end not in get_args(TurnEnd):
        raise ValueError("a turn's end is stored as its name")
    return StoredMessage(
        id=row.id,
        seq=row.seq,
        message=Message(
            role=row.role,  # type: ignore[arg-type]
            parts=parts_from_json(row.parts),
            stop_reason=row.stop_reason,  # type: ignore[arg-type]
            native=row.native,
            model=row.model,
        ),
        usage=usage,
        unsupported_numbers=_numbers(row.unsupported_numbers),
        client_id=row.client_id,
        turn_end=row.turn_end,  # type: ignore[arg-type]
        turn_ended_at=row.turn_ended_at,
        created_at=row.created_at,
        about=about_from_json(row.about),
    )


def _next_seq(session: Session, conversation_id: uuid.UUID) -> int:
    last = session.scalar(
        select(func.max(ConversationMessage.seq)).where(
            ConversationMessage.conversation_id == conversation_id
        )
    )
    return 1 if last is None else last + 1


def append_message(
    session: Session,
    conversation_id: uuid.UUID,
    message: Message,
    *,
    now: datetime,
    client_id: str | None = None,
    usage: Usage | None = None,
    unsupported_numbers: Sequence[str] | None = None,
    about: Sequence[About] = (),
) -> StoredMessage:
    """Store `message` as the conversation's next, stored at `now`.

    A user message takes the `client_id` its sender gave it, and no other message
    does. An assistant message the provider ended takes its `usage`, and a stopped
    one has none. `unsupported_numbers`, the numbers of its text no tool gave, go
    only on an assistant message. `about`, the workouts it points at, only on a user
    message; none is stored as null. A ValueError for what does not belong to the
    message's role.

    It does not ask whether the conversation is deleted or whose it is: the loop
    finds it first (`find_conversation`).

    `SeqTaken` when another writer stored the same number first, and
    `ClientIdTaken` when the conversation already holds a user message with this
    client id; after either, the transaction can only be rolled back.
    """
    role = message.role
    if (role == "user") != (client_id is not None):
        raise ValueError("a user message, and only one, carries its client id")
    has_usage = role == "assistant" and message.stop_reason != "stopped"
    if has_usage != (usage is not None):
        raise ValueError("an assistant message the provider ended, and only one, has its usage")
    if role != "assistant" and unsupported_numbers is not None:
        raise ValueError("only an assistant message has unsupported numbers")
    if role != "user" and about:
        raise ValueError("only a user message points at workouts")
    row = ConversationMessage(
        conversation_id=conversation_id,
        seq=_next_seq(session, conversation_id),
        role=role,
        parts=parts_to_json(message.parts),
        stop_reason=message.stop_reason,
        native=message.native,
        model=message.model,
        input_tokens=None if usage is None else usage.input_tokens,
        output_tokens=None if usage is None else usage.output_tokens,
        cache_read_tokens=None if usage is None else usage.cache_read_tokens,
        cache_write_tokens=None if usage is None else usage.cache_write_tokens,
        unsupported_numbers=None if unsupported_numbers is None else list(unsupported_numbers),
        client_id=client_id,
        about=about_to_json(about) if about else None,
        created_at=now,
    )
    session.add(row)
    try:
        session.flush()
    except IntegrityError as error:
        if isinstance(error.orig, UniqueViolation):
            if error.orig.diag.constraint_name == _SEQ_KEY:
                raise SeqTaken from error
            if error.orig.diag.constraint_name == _CLIENT_ID_KEY:
                raise ClientIdTaken from error
        raise
    return _stored(row)


def user_message_of(
    session: Session, conversation_id: uuid.UUID, client_id: str
) -> StoredMessage | None:
    """The user message of the conversation that carries `client_id`, or None."""
    row = session.scalar(
        select(ConversationMessage).where(
            ConversationMessage.conversation_id == conversation_id,
            ConversationMessage.client_id == client_id,
        )
    )
    return None if row is None else _stored(row)


# --- turns --------------------------------------------------------------------------------


def _state(messages: tuple[StoredMessage, ...]) -> TurnState:
    asked = [one for one in messages if one.message.role == "assistant"]
    open_calls: tuple[ToolCall, ...] = ()
    if asked:
        last = asked[-1]
        answered = {
            result.call_id
            for one in messages
            if one.seq > last.seq
            for result in one.message.tool_results
        }
        open_calls = tuple(call for call in last.message.tool_calls if call.id not in answered)
    rounds = sum(1 for one in asked if one.message.stop_reason == "tool_use")
    return TurnState(messages=messages, open_calls=open_calls, rounds=rounds)


def turn_of(session: Session, user_message: StoredMessage) -> TurnState:
    """The state of the turn `user_message` started, as stored now. A ValueError for a
    message that is not a user message."""
    if user_message.message.role != "user":
        raise ValueError("a turn is started by a user message")
    row = session.get_one(ConversationMessage, user_message.id)
    later = session.scalars(
        select(ConversationMessage)
        .where(
            ConversationMessage.conversation_id == row.conversation_id,
            ConversationMessage.seq >= row.seq,
        )
        .order_by(ConversationMessage.seq)
    )
    messages: list[StoredMessage] = []
    for one in later:
        if one.role == "user" and one.id != row.id:
            break
        messages.append(_stored(one))
    return _state(tuple(messages))


def last_turn(session: Session, conversation_id: uuid.UUID) -> TurnState | None:
    """The state of the conversation's last turn, or None before its first message."""
    row = session.scalar(
        select(ConversationMessage)
        .where(
            ConversationMessage.conversation_id == conversation_id,
            ConversationMessage.role == "user",
        )
        .order_by(ConversationMessage.seq.desc())
        .limit(1)
    )
    return None if row is None else turn_of(session, _stored(row))


def end_turn(session: Session, user_message_id: uuid.UUID, end: TurnEnd, *, now: datetime) -> None:
    """Store how the turn of a user message ended, and when (`now`).

    `TurnAlreadyEnded` when it already has an end: the first end stands. A
    ValueError for an end that is not a `TurnEnd`, or a message that is not a
    stored user message.
    """
    if end not in get_args(TurnEnd):
        raise ValueError("a turn ends in one of the ways TurnEnd names")
    ended = session.scalar(
        update(ConversationMessage)
        .where(
            ConversationMessage.id == user_message_id,
            ConversationMessage.role == "user",
            ConversationMessage.turn_end.is_(None),
        )
        .values(turn_end=end, turn_ended_at=now)
        .returning(ConversationMessage.id)
    )
    if ended is not None:
        return
    row = session.get(ConversationMessage, user_message_id)
    if row is None or row.role != "user":
        raise ValueError("a turn's end is stored on a stored user message")
    raise TurnAlreadyEnded


def turns_started_on(session: Session, athlete: Athlete, now: datetime) -> int:
    """How many turns the athlete started on their own today, as `today_of` gives it at
    `now`: their user messages stored that day on their calendar, in every
    conversation, deleted ones included, since a deleted conversation was still
    asked."""
    today = today_of(athlete, now)
    stored_on = cast(func.timezone(athlete.timezone, ConversationMessage.created_at), Date)
    count = session.scalar(
        select(func.count())
        .select_from(ConversationMessage)
        .join(Conversation, Conversation.id == ConversationMessage.conversation_id)
        .where(
            Conversation.athlete_id == athlete.id,
            ConversationMessage.role == "user",
            stored_on == today,
        )
    )
    return count or 0
