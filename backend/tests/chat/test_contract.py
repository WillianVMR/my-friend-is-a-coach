"""The neutral contract between the coach and a provider (spec 15). Every value is made up."""

import re
from datetime import date
from typing import Any, Literal

import pytest
from pydantic import BaseModel

from app.chat.contract import (
    Alive,
    AnswerEnd,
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
    closed_schema,
)

MODEL = "made-up-model"
CALL = ToolCall(id="call_1", name="get_week", arguments={"day": "2027-02-03"})
RESULT = ToolResult(call_id="call_1", content='{"load": 42}', is_error=False)
USAGE = Usage(input_tokens=10, output_tokens=5, cache_read_tokens=3, cache_write_tokens=2)


def assistant(*parts: Text | ToolCall, **values: Any) -> Message:
    values.setdefault("stop_reason", "end")
    values.setdefault("model", MODEL)
    return Message(role="assistant", parts=parts, **values)


# --- parts ---------------------------------------------------------------------------------


def test_the_parts_hold_what_they_are_given() -> None:
    assert Text("Hello").text == "Hello"
    assert (CALL.id, CALL.name, CALL.arguments) == ("call_1", "get_week", {"day": "2027-02-03"})
    assert (RESULT.call_id, RESULT.content, RESULT.is_error) == ("call_1", '{"load": 42}', False)


@pytest.mark.parametrize(
    ("make", "match"),
    [
        (lambda: Text(""), "a text part is text that is not empty"),
        (lambda: ToolCall(id="", name="get_week", arguments={}), "a tool call's id"),
        (lambda: ToolCall(id="call_1", name="", arguments={}), "a tool's name"),
        (
            lambda: ToolCall(id="call_1", name="get_week", arguments=[]),  # type: ignore[arg-type]
            "a tool call's arguments are a JSON object",
        ),
        (
            lambda: ToolCall(id="call_1", name="get_week", arguments={"x": float("nan")}),
            "a tool call's arguments holds finite numbers",
        ),
        (
            lambda: ToolCall(id="call_1", name="get_week", arguments={"x": object()}),  # type: ignore[dict-item]
            "a tool call's arguments is a JSON value",
        ),
        (
            lambda: ToolCall(id="call_1", name="get_week", arguments={"x": {1: 2}}),  # type: ignore[dict-item]
            "a tool call's arguments has text keys",
        ),
        (lambda: ToolResult(call_id="", content="{}", is_error=False), "a tool result's call id"),
        (
            lambda: ToolResult(call_id="call_1", content="not json", is_error=False),
            "a tool result is JSON text",
        ),
        (
            lambda: ToolResult(call_id="call_1", content="{}", is_error=1),  # type: ignore[arg-type]
            "a tool result is an error or not",
        ),
    ],
)
def test_a_malformed_part_is_refused(make: Any, match: str) -> None:
    with pytest.raises(ValueError, match=re.escape(match)):
        make()


# --- messages ------------------------------------------------------------------------------


def test_a_user_message_holds_text() -> None:
    message = Message(role="user", parts=(Text("How was my week?"),))

    assert message.text == "How was my week?"
    assert (message.stop_reason, message.native, message.model) == (None, None, None)


def test_a_tool_message_holds_results() -> None:
    other = ToolResult(call_id="call_2", content='"refused"', is_error=True)

    assert Message(role="tool", parts=(RESULT, other)).tool_results == (RESULT, other)


def test_an_assistant_message_holds_text_and_tool_calls() -> None:
    message = assistant(
        Text("Let me look."), CALL, stop_reason="tool_use", native={"blocks": [1, 2]}
    )

    assert message.text == "Let me look."
    assert message.tool_calls == (CALL,)
    assert (message.stop_reason, message.native, message.model) == (
        "tool_use",
        {"blocks": [1, 2]},
        MODEL,
    )


@pytest.mark.parametrize("stop_reason", ["end", "max_tokens", "refused", "stopped"])
def test_an_assistant_message_may_end_with_text_alone(stop_reason: str) -> None:
    assert assistant(Text("Done."), stop_reason=stop_reason).stop_reason == stop_reason


def test_an_assistant_message_cut_at_the_ceiling_keeps_its_complete_calls() -> None:
    assert assistant(CALL, stop_reason="max_tokens").tool_calls == (CALL,)


def test_an_assistant_message_may_hold_nothing() -> None:
    # A stop before any text, or a ceiling reached while the model thought.
    assert assistant(stop_reason="stopped").parts == ()


ONLY_ASSISTANT = "only an assistant message has a stop reason, a native form or a model"


@pytest.mark.parametrize(
    ("make", "match"),
    [
        # A user message: text only, at least one piece, nothing of an assistant's.
        (lambda: Message(role="user", parts=()), "a user message holds at least one part"),
        (lambda: Message(role="user", parts=(CALL,)), "a user message holds Text parts only"),
        (lambda: Message(role="user", parts=(RESULT,)), "a user message holds Text parts only"),
        (lambda: Message(role="user", parts=(Text("Hi"),), stop_reason="end"), ONLY_ASSISTANT),
        (lambda: Message(role="user", parts=(Text("Hi"),), model=MODEL), ONLY_ASSISTANT),
        (lambda: Message(role="user", parts=(Text("Hi"),), native={}), ONLY_ASSISTANT),
        (
            lambda: Message(role="user", parts=[Text("Hi")]),  # type: ignore[arg-type]
            "a message's parts are a tuple",
        ),
        # A tool message: results only, at least one, each call once.
        (lambda: Message(role="tool", parts=()), "a tool message holds at least one part"),
        (
            lambda: Message(role="tool", parts=(Text("Hi"),)),
            "a tool message holds ToolResult parts only",
        ),
        (lambda: Message(role="tool", parts=(RESULT, RESULT)), "answers each call once"),
        (lambda: Message(role="tool", parts=(RESULT,), stop_reason="end"), ONLY_ASSISTANT),
        # An assistant message: text and calls, a stop reason and a model.
        (
            lambda: assistant(RESULT),  # type: ignore[arg-type]
            "an assistant message holds Text and ToolCall parts only",
        ),
        (lambda: assistant(Text("Hi"), stop_reason=None), "an assistant message has a stop"),
        (lambda: assistant(Text("Hi"), stop_reason="done"), "an assistant message has a stop"),
        (lambda: assistant(Text("Hi"), model=None), "the model of an assistant message"),
        (lambda: assistant(Text("Hi"), model=""), "the model of an assistant message"),
        (lambda: assistant(CALL, CALL, stop_reason="tool_use"), "names each tool call once"),
        (lambda: assistant(Text("Hi"), stop_reason="tool_use"), "asks for tools holds a tool"),
        (lambda: assistant(CALL, stop_reason="end"), "ended with end calls no tool"),
        (lambda: assistant(CALL, stop_reason="refused"), "ended with refused calls no tool"),
        (lambda: assistant(CALL, stop_reason="stopped"), "ended with stopped calls no tool"),
        (
            lambda: assistant(Text("Hi"), stop_reason="stopped", native={"blocks": []}),
            "a stopped message has no native form",
        ),
        (
            lambda: assistant(Text("Hi"), native={"x": float("inf")}),
            "an assistant message's native form holds finite numbers",
        ),
        (
            lambda: Message(role="system", parts=(Text("Hi"),)),  # type: ignore[arg-type]
            "a message's role is user, assistant or tool",
        ),
    ],
)
def test_a_message_against_its_role_is_refused(make: Any, match: str) -> None:
    with pytest.raises(ValueError, match=re.escape(match)):
        make()


# --- usage ---------------------------------------------------------------------------------


def test_usage_holds_four_counts() -> None:
    assert (
        USAGE.input_tokens,
        USAGE.output_tokens,
        USAGE.cache_read_tokens,
        USAGE.cache_write_tokens,
    ) == (10, 5, 3, 2)


@pytest.mark.parametrize("bad", [-1, 1.5, True, None])
def test_usage_counts_whole_numbers_from_zero(bad: Any) -> None:
    with pytest.raises(ValueError, match="input tokens is a whole number from zero"):
        Usage(input_tokens=bad, output_tokens=0, cache_read_tokens=0, cache_write_tokens=0)


# --- events --------------------------------------------------------------------------------


def test_the_events_hold_what_they_are_given() -> None:
    end = AnswerEnd(stop_reason="tool_use", usage=USAGE, native=[{"type": "text"}], model=MODEL)

    assert TextPiece("Hel").text == "Hel"
    assert ToolCallReady(CALL).call == CALL
    # Alive carries nothing: any two are the same.
    assert Alive() == Alive()
    assert vars(Alive()) == {}
    assert (end.stop_reason, end.usage, end.native, end.model) == (
        "tool_use",
        USAGE,
        [{"type": "text"}],
        MODEL,
    )


@pytest.mark.parametrize(
    ("make", "match"),
    [
        (lambda: TextPiece(""), "a piece of text is text that is not empty"),
        (lambda: ToolCallReady("call_1"), "a tool call is ready with its call"),  # type: ignore[arg-type]
        # `stopped` is ours, never a provider's.
        (
            lambda: AnswerEnd(stop_reason="stopped", usage=USAGE, native=None, model=MODEL),  # type: ignore[arg-type]
            "a provider's answer ends with end, tool_use, max_tokens or refused",
        ),
        (
            lambda: AnswerEnd(stop_reason="end", usage=None, native=None, model=MODEL),  # type: ignore[arg-type]
            "a provider's answer ends with its usage",
        ),
        (
            lambda: AnswerEnd(stop_reason="end", usage=USAGE, native=None, model=""),
            "the model that answered",
        ),
    ],
)
def test_a_malformed_event_is_refused(make: Any, match: str) -> None:
    with pytest.raises(ValueError, match=re.escape(match)):
        make()


# --- errors --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kind", [ProviderNotConfigured, ProviderAuthError, ProviderOverloaded, ProviderError]
)
def test_an_error_carries_its_name_and_nothing_else(kind: type[ProviderFailure]) -> None:
    error = kind()

    assert isinstance(error, ProviderFailure)
    assert error.args == (kind.__name__,)


def test_a_rate_limit_carries_the_wait_when_given() -> None:
    assert ProviderRateLimited(30).retry_after_seconds == 30
    assert ProviderRateLimited().retry_after_seconds is None
    assert ProviderRateLimited(30).args == ("ProviderRateLimited",)
    with pytest.raises(ValueError, match="the wait is a whole number from zero"):
        ProviderRateLimited(-1)


# --- tool specs and their schemas ------------------------------------------------------------


class Window(BaseModel):
    first_day: date
    last_day: date | None = None


class Arguments(BaseModel):
    sport: Literal["bike", "run"]
    days: int = 7
    window: Window
    note: str | None = None
    windows: list[Window]


def test_a_closed_schema_requires_every_field_and_allows_no_other() -> None:
    # Pydantic's schema of the model, with every object closed: `additionalProperties`
    # false, every property required, and no default. The optional fields stay nullable.
    assert closed_schema(Arguments) == {
        "$defs": {
            "Window": {
                "properties": {
                    "first_day": {"format": "date", "title": "First Day", "type": "string"},
                    "last_day": {
                        "anyOf": [{"format": "date", "type": "string"}, {"type": "null"}],
                        "title": "Last Day",
                    },
                },
                "required": ["first_day", "last_day"],
                "additionalProperties": False,
                "title": "Window",
                "type": "object",
            }
        },
        "properties": {
            "sport": {"enum": ["bike", "run"], "title": "Sport", "type": "string"},
            "days": {"title": "Days", "type": "integer"},
            "window": {"$ref": "#/$defs/Window"},
            "note": {"anyOf": [{"type": "string"}, {"type": "null"}], "title": "Note"},
            "windows": {"items": {"$ref": "#/$defs/Window"}, "title": "Windows", "type": "array"},
        },
        "required": ["sport", "days", "window", "note", "windows"],
        "additionalProperties": False,
        "title": "Arguments",
        "type": "object",
    }


def test_a_closed_schema_closes_an_object_written_inline() -> None:
    class Inline(BaseModel):
        model_config = {"json_schema_extra": {"properties": {"x": {"type": "object"}}}}

    assert closed_schema(Inline)["properties"]["x"] == {
        "type": "object",
        "properties": {},
        "additionalProperties": False,
        "required": [],
    }


def test_a_closed_schema_of_no_arguments_is_an_empty_closed_object() -> None:
    class Nothing(BaseModel):
        pass

    assert closed_schema(Nothing) == {
        "properties": {},
        "required": [],
        "additionalProperties": False,
        "title": "Nothing",
        "type": "object",
    }


def test_a_mapping_of_free_keys_cannot_be_closed() -> None:
    class Free(BaseModel):
        loads: dict[str, int]

    with pytest.raises(ValueError, match="a tool's arguments hold no mapping of free keys"):
        closed_schema(Free)


def test_closing_leaves_the_models_own_schema_alone() -> None:
    closed_schema(Arguments)

    assert "additionalProperties" not in Arguments.model_json_schema()


def test_a_tool_spec_holds_a_closed_schema() -> None:
    spec = ToolSpec(name="get_week", description="The week of a day.", schema=closed_schema(Window))

    assert spec.schema["required"] == ["first_day", "last_day"]


NAME = "a tool's name is 1 to 64 letters, digits, underscores or hyphens"
AN_OBJECT = "a tool's arguments are described as an object"


@pytest.mark.parametrize(
    ("name", "description", "schema", "match"),
    [
        ("", "Reads.", {"type": "object"}, NAME),
        ("get week", "Reads.", {"type": "object"}, NAME),
        ("x" * 65, "Reads.", {"type": "object"}, NAME),
        ("get_week", "", {"type": "object"}, "a tool's description"),
        ("get_week", "Reads.", {"type": "string"}, AN_OBJECT),
        ("get_week", "Reads.", [], AN_OBJECT),
    ],
)
def test_a_malformed_tool_spec_is_refused(
    name: str, description: str, schema: Any, match: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(match)):
        ToolSpec(name=name, description=description, schema=schema)
