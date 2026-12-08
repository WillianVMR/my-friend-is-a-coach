"""What a provider is shown of a conversation (spec 15). Every message is made up."""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from app.chat.contract import JSON, Message, StopReason, Text, ToolCall, ToolResult, Usage
from app.chat.shown import shown, started_line
from app.chat.store import StoredMessage, TurnEnd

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

    def user(self, text: str, end: TurnEnd | None = "end") -> Message:
        return self.add(Message(role="user", parts=(Text(text),)), turn_end=end)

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
