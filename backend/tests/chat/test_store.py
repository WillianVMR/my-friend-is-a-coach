"""The coach's conversations, written and read (spec 15). Every conversation is made up."""

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.chat.contract import JSON, Message, Text, ToolCall, ToolResult, Usage
from app.chat.store import (
    CUT,
    TITLE_LENGTH,
    About,
    ClientIdTaken,
    ConversationInfo,
    ConversationNotFound,
    SeqTaken,
    StoredMessage,
    TurnAlreadyEnded,
    about_from_json,
    about_to_json,
    append_message,
    conversations_of,
    delete_conversation,
    end_turn,
    find_conversation,
    last_turn,
    name_conversation,
    read_conversation,
    start_conversation,
    title_of,
    turn_of,
    turns_started_on,
    user_message_of,
)
from app.db.models import Athlete, Conversation, ConversationMessage

pytestmark = pytest.mark.db

# 3 February 2027, 18:00 in UTC, is 15:00 the same day in São Paulo (UTC-3).
NOW = datetime(2027, 2, 3, 18, 0, tzinfo=UTC)
MODEL = "standin-model"
USAGE = Usage(input_tokens=120, output_tokens=30, cache_read_tokens=100, cache_write_tokens=20)
# Two made-up workouts a message may point at.
SESSION = About(
    kind="planned_session",
    id=uuid.UUID("019a6b2f-1d20-7b10-9c21-3e4f5a6b7c01"),
    day=date(2027, 2, 5),
    title="Easy run",
)
ACTIVITY = About(
    kind="activity",
    id=uuid.UUID("019a5f80-2e31-7c20-8d32-4f5a6b7c8d02"),
    day=date(2027, 1, 31),
    title='Sunday "long" ride',
)


def user(text: str = "How was my week?") -> Message:
    return Message(role="user", parts=(Text(text),))


def call(id_: str, name: str = "get_week") -> ToolCall:
    return ToolCall(id=id_, name=name, arguments={"day": "2027-02-03"})


def asks(*calls: ToolCall) -> Message:
    return Message(role="assistant", parts=calls, stop_reason="tool_use", model=MODEL)


def results(*ids: str) -> Message:
    return Message(
        role="tool",
        parts=tuple(ToolResult(call_id=one, content='{"load": 42}', is_error=False) for one in ids),
    )


def says(text: str) -> Message:
    return Message(role="assistant", parts=(Text(text),), stop_reason="end", model=MODEL)


# --- titles --------------------------------------------------------------------------------


def test_a_short_message_is_its_own_title() -> None:
    assert title_of("  How was\nmy   week? ") == "How was my week?"


def test_a_long_message_is_cut_on_a_word_boundary() -> None:
    # Words of nine letters: six of them and the five spaces between take 59
    # characters, the room left beside the mark of a cut; a seventh would take 69.
    word = "abcdefghi"
    text = " ".join([word] * 8)

    title = title_of(text)

    assert title == " ".join([word] * 6) + CUT
    assert len(title) == 60 == TITLE_LENGTH


def test_a_message_of_exactly_sixty_characters_is_not_cut() -> None:
    text = "a" * 30 + " " + "b" * 29

    assert title_of(text) == text


def test_a_first_word_longer_than_a_title_is_cut_itself() -> None:
    assert title_of("x" * 70 + " more") == "x" * 59 + CUT


def test_a_message_with_no_word_has_no_title() -> None:
    with pytest.raises(ValueError, match="a title is made of at least one word"):
        title_of(" \n ")


# --- conversations -------------------------------------------------------------------------


def an_athlete(engine: Engine, timezone: str = "America/Sao_Paulo") -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", timezone=timezone)
        session.add(athlete)
    return athlete


def a_conversation(engine: Engine, athlete: Athlete, now: datetime = NOW) -> ConversationInfo:
    with Session(engine) as session, session.begin():
        return start_conversation(session, athlete.id, provider="standin", model=MODEL, now=now)


def append(
    engine: Engine, conversation: ConversationInfo, *messages: Message
) -> list[StoredMessage]:
    """Each message stored in a transaction of its own, a minute apart from NOW; a user
    message gets the client id `client-<seq>`, an assistant message ended by the
    provider the made-up usage."""
    stored = []
    for message in messages:
        with Session(engine) as session, session.begin():
            last = read_conversation_of(session, conversation)
            seq = len(last) + 1
            stored.append(
                append_message(
                    session,
                    conversation.id,
                    message,
                    now=NOW + timedelta(minutes=seq),
                    client_id=f"client-{seq}" if message.role == "user" else None,
                    usage=USAGE
                    if message.role == "assistant" and message.stop_reason != "stopped"
                    else None,
                )
            )
    return stored


def read_conversation_of(session: Session, conversation: ConversationInfo) -> list[int]:
    return list(
        session.scalars(
            select(ConversationMessage.seq).where(
                ConversationMessage.conversation_id == conversation.id
            )
        )
    )


def test_a_conversation_starts_pinned_untitled_and_empty(engine: Engine) -> None:
    athlete = an_athlete(engine)

    started = a_conversation(engine, athlete)

    assert (started.started_at, started.provider, started.model, started.title) == (
        NOW,
        "standin",
        MODEL,
        "",
    )
    with Session(engine) as session:
        assert read_conversation(session, athlete.id, started.id).messages == ()
        row = session.get_one(Conversation, started.id)
        assert (row.athlete_id, row.deleted_at, row.title) == (athlete.id, None, "")


def name(engine: Engine, conversation: ConversationInfo, text: str) -> bool:
    with Session(engine) as session, session.begin():
        return name_conversation(session, conversation.id, text)


def title(engine: Engine, conversation: ConversationInfo) -> str:
    with Session(engine) as session:
        return session.get_one(Conversation, conversation.id).title


def test_a_conversation_is_named_by_its_first_text(engine: Engine) -> None:
    athlete = an_athlete(engine)
    conversation = a_conversation(engine, athlete)
    other = a_conversation(engine, athlete)

    assert name(engine, conversation, "  Why is\nThursday   so hard? ") is True

    assert title(engine, conversation) == "Why is Thursday so hard?"
    with Session(engine) as session:
        assert find_conversation(session, athlete.id, conversation.id).title == (
            "Why is Thursday so hard?"
        )
    # Only that conversation is named.
    assert title(engine, other) == ""


def test_a_long_first_text_names_a_conversation_cut_as_title_of_cuts_it(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    word = "abcdefghi"

    name(engine, conversation, " ".join([word] * 8))

    assert title(engine, conversation) == " ".join([word] * 6) + CUT


def test_a_title_once_given_is_never_changed(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    name(engine, conversation, "How was my week?")

    assert name(engine, conversation, "Why is Thursday so hard?") is False

    assert title(engine, conversation) == "How was my week?"


def test_a_text_with_no_word_leaves_the_title_empty(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))

    assert name(engine, conversation, " \n ") is False

    assert title(engine, conversation) == ""
    assert name(engine, conversation, "How was my week?") is True
    assert title(engine, conversation) == "How was my week?"


def test_the_athletes_conversations_are_listed_newest_first(engine: Engine) -> None:
    athlete = an_athlete(engine)
    first = a_conversation(engine, athlete, NOW)
    third = a_conversation(engine, athlete, NOW + timedelta(days=2))
    second = a_conversation(engine, athlete, NOW + timedelta(days=1))
    # Another athlete's is not listed.
    a_conversation(engine, an_athlete(engine), NOW + timedelta(days=3))

    with Session(engine) as session:
        assert conversations_of(session, athlete.id) == (third, second, first)


def test_of_two_started_at_one_instant_the_greater_id_comes_first(engine: Engine) -> None:
    athlete = an_athlete(engine)
    one = a_conversation(engine, athlete)
    other = a_conversation(engine, athlete)

    with Session(engine) as session:
        listed = conversations_of(session, athlete.id)

    assert listed == tuple(sorted((one, other), key=lambda info: info.id, reverse=True))


def test_a_deleted_conversation_is_not_listed_and_not_found(engine: Engine) -> None:
    athlete = an_athlete(engine)
    kept = a_conversation(engine, athlete)
    deleted = a_conversation(engine, athlete)
    append(engine, deleted, user(), says("A good week."))

    with Session(engine) as session, session.begin():
        delete_conversation(session, athlete.id, deleted.id, now=NOW + timedelta(hours=1))

    with Session(engine) as session:
        assert conversations_of(session, athlete.id) == (kept,)
        with pytest.raises(ConversationNotFound):
            read_conversation(session, athlete.id, deleted.id)
        with pytest.raises(ConversationNotFound):
            find_conversation(session, athlete.id, deleted.id)
        with pytest.raises(ConversationNotFound):
            delete_conversation(session, athlete.id, deleted.id, now=NOW)
        # Its rows are kept.
        assert session.get_one(Conversation, deleted.id).deleted_at == NOW + timedelta(hours=1)
        assert len(read_conversation_of(session, deleted)) == 2


def test_another_athletes_conversation_is_not_found(engine: Engine) -> None:
    owner = an_athlete(engine)
    other = an_athlete(engine)
    conversation = a_conversation(engine, owner)

    with Session(engine) as session:
        with pytest.raises(ConversationNotFound):
            read_conversation(session, other.id, conversation.id)
        with pytest.raises(ConversationNotFound):
            find_conversation(session, other.id, conversation.id)
        with pytest.raises(ConversationNotFound):
            delete_conversation(session, other.id, conversation.id, now=NOW)
        with pytest.raises(ConversationNotFound):
            read_conversation(session, owner.id, uuid.uuid7())
        assert find_conversation(session, owner.id, conversation.id) == conversation


# --- messages ------------------------------------------------------------------------------


def test_messages_are_numbered_from_one_and_read_back_in_order(engine: Engine) -> None:
    athlete = an_athlete(engine)
    conversation = a_conversation(engine, athlete)
    native: JSON = [{"type": "tool_use", "id": "c1"}]
    asking = Message(
        role="assistant",
        parts=(Text("Let me look."), call("c1")),
        stop_reason="tool_use",
        native=native,
        model=MODEL,
    )

    stored = append(engine, conversation, user(), asking, results("c1"), says("A good week."))

    with Session(engine) as session:
        read = read_conversation(session, athlete.id, conversation.id)
    assert read.info == conversation
    assert read.messages == tuple(stored)
    assert [(one.seq, one.message) for one in read.messages] == [
        (1, user()),
        (2, asking),
        (3, results("c1")),
        (4, says("A good week.")),
    ]
    first, second, third, _ = read.messages
    assert (first.client_id, first.usage, first.turn_end, first.created_at) == (
        "client-1",
        None,
        None,
        NOW + timedelta(minutes=1),
    )
    assert (second.client_id, second.usage, second.message.native) == (None, USAGE, native)
    assert (third.usage, third.unsupported_numbers) == (None, None)


def test_an_assistant_message_keeps_its_unsupported_numbers(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    with Session(engine) as session, session.begin():
        stored = append_message(
            session,
            conversation.id,
            says("Your load was 999."),
            now=NOW,
            usage=USAGE,
            unsupported_numbers=["999"],
        )

    assert stored.unsupported_numbers == ("999",)


def test_a_stopped_message_is_stored_with_no_usage_and_no_native_form(engine: Engine) -> None:
    athlete = an_athlete(engine)
    conversation = a_conversation(engine, athlete)
    stopped = Message(
        role="assistant", parts=(Text("Your week"),), stop_reason="stopped", model=MODEL
    )

    append(engine, conversation, user(), stopped)

    with Session(engine) as session:
        last = read_conversation(session, athlete.id, conversation.id).messages[-1]
    assert (last.message, last.usage) == (stopped, None)


@pytest.mark.parametrize(
    ("message", "values", "match"),
    [
        (user(), {}, "a user message, and only one, carries its client id"),
        (says("Hi."), {"client_id": "c-1", "usage": USAGE}, "carries its client id"),
        (results("c1"), {"client_id": "c-1"}, "carries its client id"),
        (says("Hi."), {}, "an assistant message the provider ended, and only one, has its usage"),
        (user(), {"client_id": "c-1", "usage": USAGE}, "has its usage"),
        (
            Message(role="assistant", parts=(), stop_reason="stopped", model=MODEL),
            {"usage": USAGE},
            "has its usage",
        ),
        (
            user(),
            {"client_id": "c-1", "unsupported_numbers": []},
            "only an assistant message has unsupported numbers",
        ),
        (says("Hi."), {"usage": USAGE, "about": (SESSION,)}, "only a user message points at"),
        (results("c1"), {"about": (SESSION,)}, "only a user message points at workouts"),
    ],
)
def test_what_does_not_belong_to_a_role_is_refused(
    engine: Engine, message: Message, values: dict[str, object], match: str
) -> None:
    conversation = a_conversation(engine, an_athlete(engine))

    with Session(engine) as session, pytest.raises(ValueError, match=match):
        append_message(session, conversation.id, message, now=NOW, **values)  # type: ignore[arg-type]


def test_a_user_message_keeps_the_workouts_it_points_at_in_their_order(engine: Engine) -> None:
    athlete = an_athlete(engine)
    conversation = a_conversation(engine, athlete)

    with Session(engine) as session, session.begin():
        stored = append_message(
            session,
            conversation.id,
            user(),
            now=NOW,
            client_id="c-1",
            about=(ACTIVITY, SESSION),
        )

    assert stored.about == (ACTIVITY, SESSION)
    with Session(engine) as session:
        assert user_message_of(session, conversation.id, "c-1") == stored
        (read,) = read_conversation(session, athlete.id, conversation.id).messages
        assert read.about == (ACTIVITY, SESSION)
        row = session.scalars(select(ConversationMessage)).one()
        assert row.about == [
            {
                "kind": "activity",
                "id": "019a5f80-2e31-7c20-8d32-4f5a6b7c8d02",
                "day": "2027-01-31",
                "title": 'Sunday "long" ride',
            },
            {
                "kind": "planned_session",
                "id": "019a6b2f-1d20-7b10-9c21-3e4f5a6b7c01",
                "day": "2027-02-05",
                "title": "Easy run",
            },
        ]


def test_a_message_that_points_at_nothing_stores_null(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    (stored, _) = append(engine, conversation, user(), says("Hi."))

    assert stored.about == ()
    with Session(engine) as session:
        assert session.scalars(select(ConversationMessage.about)).all() == [None, None]


def test_the_workouts_a_message_points_at_read_back_as_written() -> None:
    assert about_from_json(about_to_json((SESSION, ACTIVITY))) == (SESSION, ACTIVITY)
    assert about_from_json(None) == ()


@pytest.mark.parametrize(
    "value",
    [
        {"kind": "activity"},
        [{"kind": "activity", "id": str(uuid.uuid7()), "day": "2027-02-05"}],
        [{"kind": "event", "id": str(uuid.uuid7()), "day": "2027-02-05", "title": "A race"}],
        [{"kind": "activity", "id": str(uuid.uuid7()), "day": "2027-02-05", "title": 12}],
    ],
)
def test_what_is_not_a_stored_workout_is_refused_when_read(value: object) -> None:
    with pytest.raises(ValueError, match=r"a workout a message points at|stored as a list"):
        about_from_json(value)


def test_a_second_writer_that_read_the_same_last_number_gets_seq_taken(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    append(engine, conversation, user())

    # The second writer's snapshot is taken before the first one stores: it reads
    # the same last number, 1, and both store a message numbered 2.
    late = Session(engine.execution_options(isolation_level="REPEATABLE READ"))
    with late:
        late.execute(select(1))
        append(engine, conversation, says("A good week."))
        with pytest.raises(SeqTaken):
            append_message(late, conversation.id, says("Another reply."), now=NOW, usage=USAGE)
        late.rollback()

    with Session(engine) as session:
        assert read_conversation_of(session, conversation) == [1, 2]


def test_a_client_id_already_stored_gets_client_id_taken(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    append(engine, conversation, user(), says("A good week."))

    with Session(engine) as session, pytest.raises(ClientIdTaken):
        append_message(session, conversation.id, user("Again"), now=NOW, client_id="client-1")


def test_the_user_message_of_a_client_id_is_found_in_its_conversation_only(
    engine: Engine,
) -> None:
    athlete = an_athlete(engine)
    conversation = a_conversation(engine, athlete)
    other = a_conversation(engine, athlete)
    first, _, third = append(engine, conversation, user(), says("A good week."), user("And?"))

    with Session(engine) as session:
        assert user_message_of(session, conversation.id, "client-1") == first
        assert user_message_of(session, conversation.id, "client-3") == third
        assert user_message_of(session, conversation.id, "client-2") is None
        assert user_message_of(session, other.id, "client-1") is None


# --- turns ---------------------------------------------------------------------------------


def test_a_conversation_with_no_message_has_no_last_turn(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))

    with Session(engine) as session:
        assert last_turn(session, conversation.id) is None


def test_a_turn_holds_its_messages_up_to_the_next_user_message(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    stored = append(
        engine,
        conversation,
        user(),
        asks(call("c1")),
        results("c1"),
        says("A good week."),
        user("And today?"),
        says("A rest day."),
    )

    with Session(engine) as session:
        first = turn_of(session, stored[0])
        last = last_turn(session, conversation.id)

    assert first.messages == tuple(stored[:4])
    assert (first.user, first.open_calls, first.rounds) == (stored[0], (), 1)
    assert last is not None
    assert last.messages == tuple(stored[4:])
    assert (last.user, last.open_calls, last.rounds) == (stored[4], (), 0)


def test_the_calls_without_a_stored_result_are_open(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    c1, c2, c3, c4 = call("c1"), call("c2", "get_plan"), call("c3"), call("c4")
    # Two rounds: the first answered, the second asked three calls and one answered.
    append(engine, conversation, user(), asks(c1), results("c1"), asks(c2, c3, c4), results("c3"))

    with Session(engine) as session:
        state = last_turn(session, conversation.id)

    assert state is not None
    assert (state.open_calls, state.rounds, state.finished, state.end) == ((c2, c4), 2, False, None)


def test_a_turn_with_its_user_message_alone_has_nothing_open(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    append(engine, conversation, user())

    with Session(engine) as session:
        state = last_turn(session, conversation.id)

    assert state is not None
    assert (len(state.messages), state.open_calls, state.rounds) == (1, (), 0)


def test_a_turn_is_unfinished_until_its_end_is_stored(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    first, _ = append(engine, conversation, user(), says("A good week."))
    ended_at = NOW + timedelta(minutes=5)

    with Session(engine) as session, session.begin():
        end_turn(session, first.id, "end", now=ended_at)

    with Session(engine) as session:
        state = last_turn(session, conversation.id)
        assert state is not None
        assert (state.finished, state.end, state.user.turn_ended_at) == (True, "end", ended_at)


def test_a_turn_already_ended_keeps_its_first_end(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    (first,) = append(engine, conversation, user())
    with Session(engine) as session, session.begin():
        end_turn(session, first.id, "stopped", now=NOW)

    with Session(engine) as session, session.begin(), pytest.raises(TurnAlreadyEnded):
        end_turn(session, first.id, "closed", now=NOW + timedelta(hours=1))

    with Session(engine) as session:
        state = last_turn(session, conversation.id)
        assert state is not None
        assert (state.end, state.user.turn_ended_at) == ("stopped", NOW)


@pytest.mark.parametrize(
    "end", ["end", "rounds", "time", "max_tokens", "refused", "stopped", "closed"]
)
def test_every_end_of_a_turn_is_stored(engine: Engine, end: str) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    (first,) = append(engine, conversation, user())

    with Session(engine) as session, session.begin():
        end_turn(session, first.id, end, now=NOW)  # type: ignore[arg-type]

    with Session(engine) as session:
        state = last_turn(session, conversation.id)
        assert state is not None
        assert state.end == end


def test_only_a_stored_user_message_takes_an_end(engine: Engine) -> None:
    conversation = a_conversation(engine, an_athlete(engine))
    first, reply = append(engine, conversation, user(), says("A good week."))

    with Session(engine) as session:
        with pytest.raises(ValueError, match="a turn's end is stored on a stored user message"):
            end_turn(session, reply.id, "end", now=NOW)
        with pytest.raises(ValueError, match="a turn's end is stored on a stored user message"):
            end_turn(session, uuid.uuid7(), "end", now=NOW)
        with pytest.raises(ValueError, match="a turn ends in one of the ways TurnEnd names"):
            end_turn(session, first.id, "finished", now=NOW)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="a turn is started by a user message"):
            turn_of(session, reply)


# --- the day's turns -----------------------------------------------------------------------


def a_user_message_at(engine: Engine, conversation: ConversationInfo, at: datetime) -> None:
    with Session(engine) as session, session.begin():
        append_message(
            session, conversation.id, user(), now=at, client_id=f"c-{at.timestamp():.0f}"
        )


def test_the_turns_of_the_athletes_own_day_are_counted(engine: Engine) -> None:
    athlete = an_athlete(engine)
    conversation = a_conversation(engine, athlete)
    deleted = a_conversation(engine, athlete)
    # NOW is 3 February at 15:00 in São Paulo, whose day runs from 03:00 UTC on
    # the 3rd to 03:00 UTC on the 4th.
    for at in (
        datetime(2027, 2, 3, 2, 59, tzinfo=UTC),  # the 2nd, 23:59 there: not today
        datetime(2027, 2, 3, 3, 0, tzinfo=UTC),  # the 3rd, 00:00 there
        datetime(2027, 2, 3, 17, 0, tzinfo=UTC),  # the 3rd, 14:00 there
        datetime(2027, 2, 4, 2, 59, tzinfo=UTC),  # the 3rd, 23:59 there
        datetime(2027, 2, 4, 3, 0, tzinfo=UTC),  # the 4th, 00:00 there: not today
    ):
        a_user_message_at(engine, conversation, at)
    # A turn of a conversation deleted since was still asked; replies are no turns.
    a_user_message_at(engine, deleted, datetime(2027, 2, 3, 12, 0, tzinfo=UTC))
    with Session(engine) as session, session.begin():
        append_message(session, conversation.id, says("Hi."), now=NOW, usage=USAGE)
        delete_conversation(session, athlete.id, deleted.id, now=NOW)
    # Another athlete's turns are theirs.
    a_user_message_at(engine, a_conversation(engine, an_athlete(engine)), NOW)

    with Session(engine) as session:
        assert turns_started_on(session, athlete, NOW) == 4
        # On the 4th in São Paulo, one so far.
        assert turns_started_on(session, athlete, datetime(2027, 2, 4, 12, 0, tzinfo=UTC)) == 1


def test_the_day_is_the_athletes_own_in_their_timezone(engine: Engine) -> None:
    athlete = an_athlete(engine, timezone="Asia/Tokyo")
    conversation = a_conversation(engine, athlete)
    # 15:30 UTC on the 3rd is 00:30 on the 4th in Tokyo (UTC+9).
    a_user_message_at(engine, conversation, datetime(2027, 2, 3, 15, 30, tzinfo=UTC))

    with Session(engine) as session:
        assert turns_started_on(session, athlete, datetime(2027, 2, 3, 14, 0, tzinfo=UTC)) == 0
        assert turns_started_on(session, athlete, datetime(2027, 2, 3, 16, 0, tzinfo=UTC)) == 1
