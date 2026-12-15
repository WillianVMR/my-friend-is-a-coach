"""The tables of the coach's conversations (spec 6 and 15). Every value is made up."""

from datetime import UTC, datetime
from typing import Any

import pytest
from psycopg.errors import CheckViolation, UniqueViolation
from sqlalchemy import CheckConstraint, Engine, delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Athlete, Conversation, ConversationMessage

pytestmark = pytest.mark.db

STARTED_AT = datetime(2027, 2, 3, 18, 0, tzinfo=UTC)
TEXT_PARTS = [{"type": "text", "text": "How was my week?"}]
TABLES = ("conversation", "conversation_message")
USAGE = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
ABOUT = {
    "kind": "planned_session",
    "id": "019a6b2f-1d20-7b10-9c21-3e4f5a6b7c01",
    "day": "2027-02-05",
    "title": "Easy run",
}


def a_conversation(session: Session, **values: Any) -> Conversation:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    values.setdefault("started_at", STARTED_AT)
    values.setdefault("provider", "standin")
    values.setdefault("model", "standin-model")
    values.setdefault("title", "How was my week?")
    conversation = Conversation(athlete_id=athlete.id, **values)
    session.add(conversation)
    session.flush()
    return conversation


def a_user_message(conversation: Conversation, **values: Any) -> ConversationMessage:
    values.setdefault("seq", 1)
    values.setdefault("role", "user")
    values.setdefault("parts", TEXT_PARTS)
    values.setdefault("client_id", "made-up-client-id-1")
    return ConversationMessage(conversation_id=conversation.id, **values)


def an_assistant_message(conversation: Conversation, **values: Any) -> ConversationMessage:
    values.setdefault("seq", 2)
    values.setdefault("role", "assistant")
    values.setdefault("parts", [{"type": "text", "text": "A good week."}])
    values.setdefault("stop_reason", "end")
    values.setdefault("model", "standin-model")
    for column in USAGE:
        values.setdefault(column, 0)
    return ConversationMessage(conversation_id=conversation.id, **values)


def a_tool_message(conversation: Conversation, **values: Any) -> ConversationMessage:
    values.setdefault("seq", 3)
    values.setdefault("role", "tool")
    values.setdefault(
        "parts", [{"type": "tool_result", "call_id": "c1", "content": "{}", "is_error": False}]
    )
    return ConversationMessage(conversation_id=conversation.id, **values)


def refused(session: Session) -> IntegrityError:
    with pytest.raises(IntegrityError) as caught:
        session.commit()
    return caught.value


def assert_check(error: IntegrityError, constraint: str) -> None:
    assert isinstance(error.orig, CheckViolation)
    assert error.orig.diag.constraint_name == constraint


def test_the_migrated_tables_hold_the_checks_the_models_name(engine: Engine) -> None:
    # The comparison of models and migrations does not look at checks.
    inspector = inspect(engine)
    for name in TABLES:
        in_the_models = {
            str(one.name)
            for one in Base.metadata.tables[name].constraints
            if isinstance(one, CheckConstraint)
        }
        in_the_database = {one["name"] for one in inspector.get_check_constraints(name)}
        assert in_the_database == in_the_models, name


def test_a_conversation_and_one_of_each_message_are_stored(engine: Engine) -> None:
    ended = datetime(2027, 2, 3, 18, 1, tzinfo=UTC)
    with Session(engine) as session, session.begin():
        conversation = a_conversation(session)
        session.add_all(
            [
                a_user_message(conversation, turn_end="end", turn_ended_at=ended),
                an_assistant_message(
                    conversation,
                    native=[{"type": "text"}],
                    input_tokens=120,
                    output_tokens=30,
                    cache_read_tokens=100,
                    cache_write_tokens=20,
                    unsupported_numbers=["42"],
                ),
                a_tool_message(conversation),
                an_assistant_message(
                    conversation, seq=4, stop_reason="stopped", **dict.fromkeys(USAGE)
                ),
            ]
        )

    with Session(engine) as session:
        rows = session.scalars(select(ConversationMessage).order_by(ConversationMessage.seq))
        assert [
            (
                one.seq,
                one.role,
                one.stop_reason,
                one.native,
                one.input_tokens,
                one.unsupported_numbers,
                one.client_id,
                one.turn_end,
                one.turn_ended_at,
            )
            for one in rows
        ] == [
            (1, "user", None, None, None, None, "made-up-client-id-1", "end", ended),
            (2, "assistant", "end", [{"type": "text"}], 120, ["42"], None, None, None),
            (3, "tool", None, None, None, None, None, None, None),
            (4, "assistant", "stopped", None, None, None, None, None, None),
        ]


def test_a_user_message_keeps_the_workouts_it_points_at_and_none_is_null(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        conversation = a_conversation(session)
        session.add_all(
            [
                a_user_message(conversation, about=[ABOUT]),
                a_user_message(conversation, seq=2, client_id="made-up-client-id-2", about=None),
            ]
        )

    with engine.connect() as connection:
        assert connection.execute(
            text("select about, about is null from conversation_message order by seq")
        ).all() == [([ABOUT], False), (None, True)]


def test_no_native_form_is_stored_as_null_not_as_json_null(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(an_assistant_message(a_conversation(session), native=None))

    with engine.connect() as connection:
        assert connection.execute(
            text("select native is null, unsupported_numbers is null from conversation_message")
        ).one() == (True, True)


def test_removing_the_athlete_removes_their_conversations_whole(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        conversation = a_conversation(session)
        session.add_all([a_user_message(conversation), an_assistant_message(conversation)])

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        for model in (Conversation, ConversationMessage):
            assert session.scalar(select(func.count()).select_from(model)) == 0


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"provider": ""}, "ck_conversation_provider"),
        ({"model": ""}, "ck_conversation_model"),
        ({"title": "x" * 61}, "ck_conversation_title"),
    ],
)
def test_what_is_not_a_conversation_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        with pytest.raises(IntegrityError) as caught:
            a_conversation(session, **values)
        assert_check(caught.value, constraint)


@pytest.mark.parametrize("title", ["", "x" * 60])
def test_an_empty_title_and_one_of_sixty_characters_are_stored(engine: Engine, title: str) -> None:
    with Session(engine) as session, session.begin():
        a_conversation(session, title=title)


@pytest.mark.parametrize(
    ("make", "values", "constraint"),
    [
        (a_user_message, {"seq": 0}, "ck_conversation_message_seq"),
        (a_user_message, {"role": "system"}, "ck_conversation_message_role"),
        (a_user_message, {"parts": {"type": "text"}}, "ck_conversation_message_parts"),
        # A user message: an id from its sender, nothing of an assistant's.
        (a_user_message, {"client_id": None}, "ck_conversation_message_user"),
        (a_user_message, {"client_id": ""}, "ck_conversation_message_client_id"),
        (a_user_message, {"client_id": "x" * 65}, "ck_conversation_message_client_id"),
        (a_user_message, {"client_id": "with space"}, "ck_conversation_message_client_id"),
        (a_user_message, {"client_id": "semi;colon"}, "ck_conversation_message_client_id"),
        (a_user_message, {"stop_reason": "end"}, "ck_conversation_message_assistant"),
        (a_user_message, {"model": "standin-model"}, "ck_conversation_message_assistant"),
        (a_user_message, {"native": {}}, "ck_conversation_message_assistant_only"),
        (a_user_message, {"unsupported_numbers": []}, "ck_conversation_message_assistant_only"),
        (a_user_message, {"input_tokens": 0}, "ck_conversation_message_usage"),
        (a_user_message, {"turn_end": "finished"}, "ck_conversation_message_turn_end"),
        (a_user_message, {"turn_end": "end"}, "ck_conversation_message_turn_ended_at"),
        (
            a_user_message,
            {"turn_ended_at": STARTED_AT},
            "ck_conversation_message_turn_ended_at",
        ),
        # An assistant message: a stop reason, a model and, unless stopped, its usage.
        (an_assistant_message, {"stop_reason": None}, "ck_conversation_message_assistant"),
        (an_assistant_message, {"stop_reason": "done"}, "ck_conversation_message_stop_reason"),
        (an_assistant_message, {"model": None}, "ck_conversation_message_assistant"),
        (an_assistant_message, {"client_id": "id-1"}, "ck_conversation_message_user"),
        (
            an_assistant_message,
            {"turn_end": "end", "turn_ended_at": STARTED_AT},
            "ck_conversation_message_user_only",
        ),
        (an_assistant_message, dict.fromkeys(USAGE), "ck_conversation_message_usage"),
        (an_assistant_message, {"cache_write_tokens": None}, "ck_conversation_message_usage"),
        (an_assistant_message, {"output_tokens": -1}, "ck_conversation_message_tokens"),
        (
            an_assistant_message,
            {"stop_reason": "stopped"},
            "ck_conversation_message_usage",
        ),
        (
            an_assistant_message,
            {"stop_reason": "stopped", "native": [], **dict.fromkeys(USAGE)},
            "ck_conversation_message_stopped_native",
        ),
        (
            an_assistant_message,
            {"unsupported_numbers": {"42": True}},
            "ck_conversation_message_unsupported_numbers",
        ),
        # A tool message: nothing of the others'.
        (a_tool_message, {"model": "standin-model"}, "ck_conversation_message_assistant"),
        (a_tool_message, {"client_id": "id-1"}, "ck_conversation_message_user"),
        (a_tool_message, {"native": []}, "ck_conversation_message_assistant_only"),
        # The workouts a message points at: a user message's alone, and a list.
        (a_user_message, {"about": {"kind": "activity"}}, "ck_conversation_message_about"),
        (an_assistant_message, {"about": [ABOUT]}, "ck_conversation_message_about_user_only"),
        (a_tool_message, {"about": [ABOUT]}, "ck_conversation_message_about_user_only"),
    ],
)
def test_what_is_not_a_message_is_refused(
    engine: Engine, make: Any, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(make(a_conversation(session), **values))

        assert_check(refused(session), constraint)


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"seq": 1}, "uq_conversation_message_conversation_id_seq"),
        ({"seq": 2}, "uq_conversation_message_conversation_id_client_id"),
    ],
)
def test_a_number_and_a_client_id_are_taken_once_in_a_conversation(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        conversation = a_conversation(session)
        session.add(a_user_message(conversation))
        session.flush()
        session.add(a_user_message(conversation, **values))

        error = refused(session)
        assert isinstance(error.orig, UniqueViolation)
        assert error.orig.diag.constraint_name == constraint


def test_two_conversations_may_use_the_same_numbers_and_client_ids(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_user_message(a_conversation(session)))
        session.add(a_user_message(a_conversation(session)))
