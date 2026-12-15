"""What a provider is shown of a conversation (spec 15). Every message is made up."""

import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest

from app.chat.contract import JSON, Message, StopReason, Text, ToolCall, ToolResult, Usage
from app.chat.numbers import unsupported_numbers
from app.chat.shown import about_line, shown, started_line
from app.chat.store import About, StoredMessage, TurnEnd

MODEL = "standin-model"
NATIVE: JSON = [{"type": "thinking", "thinking": "made up", "signature": "abc"}]
USAGE = Usage(input_tokens=10, output_tokens=5, cache_read_tokens=0, cache_write_tokens=0)
STARTED_ON = date(2027, 2, 3)  # a Wednesday
LINE = "This conversation started on Wednesday 2027-02-03, on the athlete's calendar."


class Conversation:
    """Stored messages numbered in the order they are added."""

    def __init__(self) -> None:
        self.messages: list[StoredMessage] = []

    def add(self, message: Message, **values: Any) -> Message:
        values.setdefault("usage", USAGE if message.role == "assistant" else None)
        values.setdefault("unsupported_numbers", None)
        values.setdefault("client_id", f"c{len(self.messages)}" if message.role == "user" else None)
        values.setdefault("turn_end", None)
        values.setdefault("turn_ended_at", None)
        self.messages.append(
            StoredMessage(
                id=uuid.uuid7(),
                seq=len(self.messages) + 1,
                message=message,
                created_at=datetime(2027, 2, 3, 18, 0, tzinfo=UTC),
                **values,
            )
        )
        return message

    def user(
        self, text: str, end: TurnEnd | None = "end", about: tuple[About, ...] = ()
    ) -> Message:
        return self.add(Message(role="user", parts=(Text(text),)), turn_end=end, about=about)

    def says(self, text: str | None, stop: StopReason = "end", native: JSON = NATIVE) -> Message:
        parts = () if text is None else (Text(text),)
        return self.add(
            Message(role="assistant", parts=parts, stop_reason=stop, native=native, model=MODEL)
        )

    def asks(self, *ids: str) -> Message:
        calls = tuple(
            ToolCall(id=one, name="get_week", arguments={"day": "2027-02-03"}) for one in ids
        )
        return self.add(
            Message(
                role="assistant", parts=calls, stop_reason="tool_use", native=NATIVE, model=MODEL
            )
        )

    def result(self, id_: str, content: str = '{"load": 42}') -> Message:
        return self.add(
            Message(role="tool", parts=(ToolResult(call_id=id_, content=content, is_error=False),))
        )


def opened(text: str) -> Message:
    return Message(role="user", parts=(Text(f"{LINE}\n\n{text}"),))


def test_the_line_says_the_day_the_conversation_started() -> None:
    assert started_line(STARTED_ON) == LINE


def test_the_messages_are_shown_in_order_the_first_user_message_opened_by_the_line() -> None:
    conversation = Conversation()
    conversation.user("How was my week?")
    asks = conversation.asks("call_1")
    result = conversation.result("call_1")
    says = conversation.says("A good week.")
    second = conversation.user("And Thursday?")
    again = conversation.says("Thursday was hard.")

    assert shown(conversation.messages, STARTED_ON) == (
        opened("How was my week?"),
        asks,
        result,
        says,
        second,
        again,
    )


def test_the_line_goes_in_the_first_text_of_the_first_user_message_only() -> None:
    conversation = Conversation()
    conversation.add(Message(role="user", parts=(Text("One."), Text("Two."))), turn_end="end")
    conversation.says("Yes.")

    first = shown(conversation.messages, STARTED_ON)[0]

    assert first.parts == (Text(f"{LINE}\n\nOne."), Text("Two."))


def test_the_bytes_shown_do_not_change_with_the_day_they_are_sent() -> None:
    # Only the day the conversation started enters what is shown, so an old
    # conversation is shown the same on any later day.
    conversation = Conversation()
    conversation.user("How was my week?")
    conversation.says("A good week.")

    assert shown(conversation.messages, STARTED_ON) == shown(conversation.messages, STARTED_ON)
    assert shown(conversation.messages, date(2027, 3, 1))[0] == Message(
        role="user",
        parts=(Text(f"{started_line(date(2027, 3, 1))}\n\nHow was my week?"),),
    )


def test_every_message_of_a_refused_turn_is_left_out() -> None:
    conversation = Conversation()
    conversation.user("How was my week?")
    says = conversation.says("A good week.")
    conversation.user("Something the model refuses.", end="refused")
    conversation.asks("call_1")
    conversation.result("call_1")
    conversation.says("I cannot help with that.", stop="refused", native=None)
    third = conversation.user("And Thursday?", end=None)

    assert shown(conversation.messages, STARTED_ON) == (opened("How was my week?"), says, third)


def test_a_first_turn_refused_leaves_the_line_to_the_next_user_message() -> None:
    conversation = Conversation()
    conversation.user("Something the model refuses.", end="refused")
    conversation.says(None, stop="refused", native=None)
    conversation.user("How was my week?")
    says = conversation.says("A good week.")

    assert shown(conversation.messages, STARTED_ON) == (opened("How was my week?"), says)


def test_the_native_form_is_kept_only_after_end_or_tool_use() -> None:
    conversation = Conversation()
    conversation.user("How was my week?", end="max_tokens")
    conversation.says("A good", stop="max_tokens")
    conversation.user("Go on.", end="stopped")
    conversation.says("Your week", stop="stopped", native=None)
    conversation.user("Go on.")
    asks = conversation.asks("call_1")
    result = conversation.result("call_1")
    says = conversation.says("A good week.")

    sent = shown(conversation.messages, STARTED_ON)

    assert [one.native for one in sent if one.role == "assistant"] == [None, None, NATIVE, NATIVE]
    assert sent[1] == Message(
        role="assistant", parts=(Text("A good"),), stop_reason="max_tokens", model=MODEL
    )
    assert sent[-3:] == (asks, result, says)


def test_an_assistant_message_with_no_part_is_left_out() -> None:
    conversation = Conversation()
    conversation.user("How was my week?", end="max_tokens")
    conversation.says(None, stop="max_tokens")
    second = conversation.user("Go on.")
    says = conversation.says("A good week.")

    assert shown(conversation.messages, STARTED_ON) == (opened("How was my week?"), second, says)


def test_the_results_of_one_round_are_shown_as_one_tool_message() -> None:
    conversation = Conversation()
    conversation.user("Compare my weeks.")
    asks = conversation.asks("call_1", "call_2")
    conversation.result("call_1", '{"load": 300}')
    conversation.result("call_2", '{"load": 350}')
    says = conversation.says("The second week was heavier.")

    assert shown(conversation.messages, STARTED_ON) == (
        opened("Compare my weeks."),
        asks,
        Message(
            role="tool",
            parts=(
                ToolResult(call_id="call_1", content='{"load": 300}', is_error=False),
                ToolResult(call_id="call_2", content='{"load": 350}', is_error=False),
            ),
        ),
        says,
    )


def test_a_conversation_with_no_message_shows_nothing() -> None:
    assert shown([], STARTED_ON) == ()


# --- the workouts a message points at -------------------------------------------------------

SESSION = About(
    kind="planned_session",
    id=uuid.UUID("019a6b2f-1d20-7b10-9c21-3e4f5a6b7c01"),
    day=date(2027, 2, 5),  # a Friday
    title="Easy run",
)
ACTIVITY = About(
    kind="activity",
    id=uuid.UUID("019a5f80-2e31-7c20-8d32-4f5a6b7c8d02"),
    day=date(2027, 1, 31),  # a Sunday
    title="Sunday long ride",
)
SESSION_LINE = (
    'The athlete points at the planned session "Easy run" of Friday 2027-02-05 '
    "(id 019a6b2f-1d20-7b10-9c21-3e4f5a6b7c01)."
)
ACTIVITY_LINE = (
    'The athlete points at the activity "Sunday long ride" of Sunday 2027-01-31 '
    "(id 019a5f80-2e31-7c20-8d32-4f5a6b7c8d02)."
)


def test_a_line_says_a_workout_by_its_kind_title_day_and_id() -> None:
    assert about_line(SESSION) == SESSION_LINE
    assert about_line(ACTIVITY) == ACTIVITY_LINE


def test_the_lines_open_a_message_in_their_order_after_the_line_of_the_first() -> None:
    conversation = Conversation()
    conversation.user("Why is this so long?", about=(ACTIVITY, SESSION))
    says = conversation.says("It is the long ride.")
    conversation.user("And this one?", about=(SESSION,))
    third = conversation.user("Thanks.", end=None)

    assert shown(conversation.messages, STARTED_ON) == (
        Message(
            role="user",
            parts=(Text(f"{LINE}\n\n{ACTIVITY_LINE}\n{SESSION_LINE}\n\nWhy is this so long?"),),
        ),
        says,
        Message(role="user", parts=(Text(f"{SESSION_LINE}\n\nAnd this one?"),)),
        third,
    )


@pytest.mark.parametrize(
    ("title", "quoted"),
    [
        ('The "hard" one', "The 'hard' one"),
        ('Ends here"', "Ends here'"),
        ("Two\nlines", "Two lines"),
        ("Two\r\nlines", "Two  lines"),
        ("A\u2028B\u2029C\x85D\vE\fF\x1cG\x1dH\x1eI", "A B C D E F G H I"),
        ("Tab\tand 'single' stay", "Tab\tand 'single' stay"),
    ],
)
def test_a_title_ends_neither_its_line_nor_its_quotes(title: str, quoted: str) -> None:
    line = about_line(About(kind="activity", id=ACTIVITY.id, day=ACTIVITY.day, title=title))

    assert line == (
        f'The athlete points at the activity "{quoted}" of Sunday 2027-01-31 '
        "(id 019a5f80-2e31-7c20-8d32-4f5a6b7c8d02)."
    )
    assert line.splitlines() == [line]
    assert line.count('"') == 2


def test_the_lines_are_the_same_bytes_whenever_they_are_shown() -> None:
    conversation = Conversation()
    conversation.user("Why is this so long?", about=(SESSION,))

    assert shown(conversation.messages, STARTED_ON) == shown(conversation.messages, STARTED_ON)


def test_a_day_in_a_line_supports_that_number_in_a_reply() -> None:
    """The number check reads the user messages as the provider was shown them: the day a
    message points at supports the coach's "5"; a message that points at nothing does
    not."""
    reply = "That run on the 5th is easy."
    pointed = Conversation()
    pointed.user("Is this hard?", about=(SESSION,))
    plain = Conversation()
    plain.user("Is this hard?")

    assert unsupported_numbers(reply, instructions="", shown=shown(plain.messages, STARTED_ON)) == (
        "5",
    )
    assert (
        unsupported_numbers(reply, instructions="", shown=shown(pointed.messages, STARTED_ON)) == ()
    )
