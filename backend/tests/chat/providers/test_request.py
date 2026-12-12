"""The request the Claude adapter builds from the neutral conversation. Everything is made up."""

import json
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from app.chat.contract import JSON, Message, Text, ToolCall, ToolResult, ToolSpec
from app.chat.providers.anthropic import (
    BINDING_BETA,
    FALLBACK_BETA,
    Request,
    message_of,
    messages_of,
    request_of,
)
from app.chat.shown import shown
from app.chat.tools import TOOLS
from tests.chat.providers.conversations import (
    STARTED_ON,
    Built,
    TurnShape,
    as_it_stood,
    build,
    thinking,
)

MODEL = "claude-opus-5-5"
INSTRUCTIONS = "You are a made-up coach."
TOOL = ToolSpec(
    name="made_up_tool",
    description="A made-up tool.",
    schema={
        "type": "object",
        "properties": {"day": {"type": "string", "format": "date"}},
        "required": ["day"],
        "additionalProperties": False,
    },
)
QUESTION = Message(role="user", parts=(Text("How was my week?"),))


def build_request(
    messages: tuple[Message, ...] = (QUESTION,),
    *,
    tools: tuple[ToolSpec, ...] = (TOOL,),
    fallbacks: bool = True,
) -> Request:
    return request_of(
        INSTRUCTIONS,
        tools,
        messages,
        model=MODEL,
        effort="medium",
        max_output_tokens=16000,
        fallbacks=fallbacks,
    )


def assistant(*parts: Text | ToolCall, native: JSON = None, stop: Any = "end") -> Message:
    return Message(role="assistant", parts=parts, stop_reason=stop, native=native, model=MODEL)


def without_cache_marks(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: without_cache_marks(v) for k, v in value.items() if k != "cache_control"}
    if isinstance(value, list):
        return [without_cache_marks(item) for item in value]
    return value


def cache_marks(value: Any) -> int:
    if isinstance(value, dict):
        return ("cache_control" in value) + sum(cache_marks(v) for v in value.values())
    if isinstance(value, list):
        return sum(cache_marks(item) for item in value)
    return 0


# --- one message at a time ------------------------------------------------------------------


def test_a_user_message_is_its_text_blocks() -> None:
    message = Message(role="user", parts=(Text("One."), Text("Two.")))

    assert message_of(message) == {
        "role": "user",
        "content": [{"type": "text", "text": "One."}, {"type": "text", "text": "Two."}],
    }


def test_a_tool_message_is_one_user_message_of_its_results_in_order() -> None:
    message = Message(
        role="tool",
        parts=(
            ToolResult(call_id="toolu_b", content='{"load": 42}', is_error=False),
            ToolResult(call_id="toolu_a", content='{"error": "No such tool"}', is_error=True),
        ),
    )

    assert message_of(message) == {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": "toolu_b",
                "content": '{"load": 42}',
                "is_error": False,
            },
            {
                "type": "tool_result",
                "tool_use_id": "toolu_a",
                "content": '{"error": "No such tool"}',
                "is_error": True,
            },
        ],
    }


def test_an_assistant_message_is_sent_back_as_its_native_blocks_unchanged() -> None:
    native: JSON = [
        thinking("one"),
        {"type": "text", "text": "Let me look.", "citations": None},
        {
            "type": "tool_use",
            "id": "toolu_a",
            "name": "get_week",
            "input": {"day": "2027-02-03"},
            "caller": {"type": "direct"},
        },
    ]
    message = assistant(
        Text("Let me look."),
        ToolCall(id="toolu_a", name="get_week", arguments={"day": "2027-02-03"}),
        native=native,
        stop="tool_use",
    )

    sent = message_of(message)

    assert sent["role"] == "assistant"
    assert json.dumps(sent["content"]) == json.dumps(native)


def test_sending_back_does_not_change_the_stored_native() -> None:
    native: JSON = [thinking("one"), {"type": "text", "text": "Fine."}]
    before = json.dumps(native)
    message = assistant(Text("Fine."), native=native)

    request = build_request((QUESTION, message, QUESTION))

    assert json.dumps(native) == before
    assert cache_marks(native) == 0
    assert request.messages[1]["content"] == native


def test_an_assistant_message_without_native_is_its_text_as_a_block() -> None:
    message = assistant(Text("I stopped here"), stop="stopped")

    assert message_of(message) == {
        "role": "assistant",
        "content": [{"type": "text", "text": "I stopped here"}],
    }


def test_an_assistant_message_without_native_sends_its_calls_as_tool_use_blocks() -> None:
    call = ToolCall(id="toolu_a", name="get_week", arguments={"day": "2027-02-03"})
    message = assistant(Text("Cut."), call, stop="max_tokens")

    assert message_of(message)["content"] == [
        {"type": "text", "text": "Cut."},
        {"type": "tool_use", "id": "toolu_a", "name": "get_week", "input": {"day": "2027-02-03"}},
    ]


def test_two_user_role_messages_in_a_row_are_sent_as_two() -> None:
    results = Message(
        role="tool", parts=(ToolResult(call_id="toolu_a", content="{}", is_error=False),)
    )
    then = Message(role="user", parts=(Text("And Thursday?"),))

    sent = messages_of([QUESTION, then, results, then])

    assert [one["role"] for one in sent] == ["user", "user", "user", "user"]
    assert len(sent) == 4


# --- the request ----------------------------------------------------------------------------


def test_the_system_is_the_instructions_marked_for_the_cache() -> None:
    assert build_request().system == [
        {"type": "text", "text": INSTRUCTIONS, "cache_control": {"type": "ephemeral"}}
    ]


def test_every_real_tool_goes_out_not_strict_with_its_schema_unchanged() -> None:
    specs = TOOLS.specs

    tools = build_request(tools=specs).tools

    assert [tool["name"] for tool in tools] == [spec.name for spec in specs]
    for tool, spec in zip(tools, specs, strict=True):
        assert tool == {
            "name": spec.name,
            "description": spec.description,
            "input_schema": spec.schema,
        }
        assert "strict" not in tool
        assert json.dumps(tool["input_schema"]) == json.dumps(spec.schema)
        assert "eager_input_streaming" not in tool
        assert "cache_control" not in tool


def test_the_last_block_of_the_last_message_carries_the_one_other_cache_mark() -> None:
    call = ToolCall(id="toolu_a", name="get_week", arguments={"day": "2027-02-03"})
    results = Message(
        role="tool",
        parts=(
            ToolResult(call_id="toolu_a", content='{"load": 42}', is_error=False),
            ToolResult(call_id="toolu_b", content='{"load": 43}', is_error=False),
        ),
    )
    messages = (
        QUESTION,
        assistant(call, native=[thinking("one"), {"type": "tool_use"}], stop="tool_use"),
        results,
    )

    request = build_request(messages)

    last = request.messages[-1]["content"]
    assert isinstance(last, list)
    assert last[-1]["cache_control"] == {"type": "ephemeral"}
    assert cache_marks(request.messages) == 1
    assert cache_marks(request.system) == 1
    assert cache_marks(request.tools) == 0


def test_thinking_is_adaptive_with_the_binding_control_and_no_budget() -> None:
    thinking_config = build_request().thinking

    assert thinking_config == {
        "type": "adaptive",
        "block_binding": {"prefix_mismatch_behavior": "drop_block"},
    }


def test_the_betas_with_the_fallback_on_and_off() -> None:
    on = build_request(fallbacks=True)
    off = build_request(fallbacks=False)

    assert on.betas == [BINDING_BETA, FALLBACK_BETA]
    assert on.fallbacks is True
    assert off.betas == [BINDING_BETA]
    assert off.fallbacks is False
    assert BINDING_BETA == "thinking-binding-controls-2026-08-01"
    assert FALLBACK_BETA == "server-side-fallback-2026-07-01"


def test_system_and_tools_are_the_same_bytes_for_any_conversation() -> None:
    first = build_request((QUESTION,), tools=TOOLS.specs)
    later = build_request(
        (QUESTION, assistant(Text("Fine.")), Message(role="user", parts=(Text("More?"),))),
        tools=TOOLS.specs,
    )

    assert json.dumps(first.system) == json.dumps(later.system)
    assert json.dumps(first.tools) == json.dumps(later.tools)


# --- append-only ----------------------------------------------------------------------------


def wire(built: Built, count_and_turn: Any) -> list[Any]:
    messages = shown(as_it_stood(built, count_and_turn), STARTED_ON)
    request = build_request(messages, tools=TOOLS.specs)
    return without_cache_marks(request.messages)  # type: ignore[no-any-return]


def assert_prefix(first: list[Any], second: list[Any]) -> None:
    assert len(first) <= len(second)
    for one, other in zip(first, second, strict=False):
        assert one["role"] == other["role"]
        assert len(one["content"]) == len(other["content"])
        for block, same in zip(one["content"], other["content"], strict=True):
            assert json.dumps(block).encode() == json.dumps(same).encode()


SHAPES = st.builds(
    TurnShape,
    ending=st.sampled_from(
        ["end", "max_tokens", "refused", "stopped", "time", "rounds", "closed", "failed"]
    ),
    rounds=st.integers(min_value=0, max_value=2),
    calls=st.integers(min_value=1, max_value=3),
    text=st.booleans(),
    fallback=st.booleans(),
)


@given(st.lists(SHAPES, min_size=1, max_size=5))
def test_a_later_request_starts_with_every_message_of_an_earlier_one(
    shapes: list[TurnShape],
) -> None:
    # The API binds each thinking block to everything before it. So whatever the
    # loop stored between two requests, the first request's messages come first
    # in the second's, block for block and byte for byte, apart from the cache
    # marks. Only a request made during a turn that ended refused is left out:
    # the loop sends a refused turn no more, and nothing created after it saw it.
    built = build(shapes)
    points = built.points
    for index, earlier in enumerate(points):
        if earlier.turn in built.refused:
            continue
        before = wire(built, earlier)
        for later in points[index + 1 :]:
            assert_prefix(before, wire(built, later))


def test_the_shapes_of_the_property_are_built_as_the_loop_stores_them() -> None:
    # One conversation of every ending, so the property's shapes are known to hold
    # tool rounds, a stopped message, a turn closed with error results, a turn
    # ended at the round bound followed by a new message, and two athlete
    # messages in a row.
    built = build(
        [
            TurnShape("end", rounds=1, calls=2, text=True, fallback=True),
            TurnShape("rounds", rounds=2, calls=1, text=False, fallback=False),
            TurnShape("stopped", rounds=0, calls=1, text=True, fallback=False),
            TurnShape("closed", rounds=0, calls=2, text=False, fallback=False),
            TurnShape("failed", rounds=0, calls=1, text=False, fallback=False),
            TurnShape("end", rounds=0, calls=1, text=True, fallback=False),
        ]
    )
    sent = wire(built, built.points[-1])
    roles = [one["role"] for one in sent]
    kinds = [[block["type"] for block in one["content"]] for one in sent]

    assert roles == [
        "user",  # turn 0
        "assistant",
        "user",
        "assistant",
        "user",  # turn 1, ended at the round bound
        "assistant",
        "user",
        "assistant",
        "user",
        "user",  # turn 2, followed by a new message
        "assistant",  # the stopped text
        "user",  # turn 3
        "assistant",
        "user",  # one result, and the error result the next message added
        "user",  # turn 4, failed
        "user",  # turn 5
    ]
    # The fallback's answer, sent back without the thinking before its switch.
    assert kinds[1] == ["fallback", "thinking", "text", "tool_use", "tool_use"]
    assert kinds[2] == ["tool_result", "tool_result"]
    assert kinds[10] == ["text"]
    assert kinds[13] == ["tool_result", "tool_result"]
    assert sent[13]["content"][1]["is_error"] is True
