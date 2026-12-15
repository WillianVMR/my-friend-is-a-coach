"""The request the Claude adapter sends, as the stand-in server receives it. Made up."""

import json
import time
import uuid
from datetime import UTC, date, datetime
from typing import Any

import httpx2
import pytest

from app.chat.contract import Message, Text, ToolCall, ToolResult
from app.chat.shown import shown
from app.chat.store import About, StoredMessage
from app.chat.tools import TOOLS
from tests.chat.providers.conversations import thinking
from tests.chat.providers.sse import (
    MODEL,
    StandInServer,
    body,
    message_delta,
    message_start,
    message_stop,
    provider_on,
    streamed,
    text_block,
)

INSTRUCTIONS = "You are a made-up coach."
QUESTION = Message(role="user", parts=(Text("How was my week?"),))
CALL = ToolCall(id="toolu_a", name="get_week", arguments={"day": "2027-02-03"})
NATIVE: Any = [
    thinking("one"),
    {"type": "tool_use", "id": "toolu_a", "name": "get_week", "input": {"day": "2027-02-03"}},
]
CONVERSATION = (
    QUESTION,
    Message(role="assistant", parts=(CALL,), stop_reason="tool_use", native=NATIVE, model=MODEL),
    Message(
        role="tool", parts=(ToolResult(call_id="toolu_a", content='{"load": 42}', is_error=False),)
    ),
)


def a_reply() -> httpx2.Response:
    return streamed(
        body(message_start(), text_block(0, "Fine."), message_delta("end_turn"), message_stop())
    )


def send(messages: tuple[Message, ...] = CONVERSATION, *, fallbacks: bool = True) -> httpx2.Request:
    server = StandInServer(a_reply())
    provider = provider_on(server, fallbacks=fallbacks)
    list(provider.answer(INSTRUCTIONS, TOOLS.specs, messages, 12000))
    (request,) = server.requests
    return request


def betas_of(request: httpx2.Request) -> list[str]:
    return [one.strip() for one in request.headers.get("anthropic-beta", "").split(",") if one]


def test_the_request_goes_to_the_beta_messages_route_streamed() -> None:
    request = send()

    assert request.method == "POST"
    assert request.url.path == "/v1/messages"
    assert json.loads(request.content)["stream"] is True


def test_the_request_carries_the_model_effort_and_output_ceiling() -> None:
    sent = json.loads(send().content)

    assert sent["model"] == "claude-opus-5-5"
    assert sent["output_config"] == {"effort": "medium"}
    assert sent["max_tokens"] == 12000


def test_the_request_carries_every_tool_not_strict_with_its_schema_unchanged() -> None:
    sent = json.loads(send().content)

    assert sent["tools"] == [
        {
            "name": spec.name,
            "description": spec.description,
            "input_schema": spec.schema,
        }
        for spec in TOOLS.specs
    ]
    assert all("strict" not in tool for tool in sent["tools"])


def test_the_request_carries_the_two_cache_marks() -> None:
    sent = json.loads(send().content)

    assert sent["system"] == [
        {"type": "text", "text": INSTRUCTIONS, "cache_control": {"type": "ephemeral"}}
    ]
    last = sent["messages"][-1]["content"][-1]
    assert last["cache_control"] == {"type": "ephemeral"}
    marked = [
        block
        for message in sent["messages"]
        for block in message["content"]
        if "cache_control" in block
    ]
    assert marked == [last]


def test_the_request_sends_native_back_unchanged() -> None:
    sent = json.loads(send().content)

    assert sent["messages"][1] == {"role": "assistant", "content": NATIVE}


def test_the_request_carries_the_binding_control_and_its_beta() -> None:
    request = send()
    sent = json.loads(request.content)

    assert sent["thinking"] == {
        "type": "adaptive",
        "block_binding": {"prefix_mismatch_behavior": "drop_block"},
    }
    assert "thinking-binding-controls-2026-08-01" in betas_of(request)


def test_the_fallback_on_sends_fallbacks_and_its_beta() -> None:
    request = send(fallbacks=True)

    assert json.loads(request.content)["fallbacks"] == "default"
    assert betas_of(request) == [
        "thinking-binding-controls-2026-08-01",
        "server-side-fallback-2026-07-01",
    ]


def test_the_fallback_off_sends_neither_fallbacks_nor_its_beta() -> None:
    request = send(fallbacks=False)

    assert "fallbacks" not in json.loads(request.content)
    assert betas_of(request) == ["thinking-binding-controls-2026-08-01"]


def test_the_request_sends_no_sampling_parameter_and_no_tool_choice() -> None:
    sent = json.loads(send().content)

    for absent in ("temperature", "top_p", "top_k", "tool_choice", "stop_sequences"):
        assert absent not in sent
    assert "budget_tokens" not in json.dumps(sent["thinking"])


def test_the_request_ends_with_no_assistant_prefill() -> None:
    sent = json.loads(send().content)

    assert sent["messages"][-1]["role"] == "user"


def test_the_same_conversation_is_the_same_bytes_at_two_clock_times(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(time, "time", lambda: 1_800_000_000.0)
    first = send()
    monkeypatch.setattr(time, "time", lambda: 1_900_000_000.0)
    later = send()

    assert first.content == later.content


def test_system_and_tools_are_the_same_bytes_as_the_conversation_grows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(time, "time", lambda: 1_800_000_000.0)
    first = json.loads(send((QUESTION,)).content)
    monkeypatch.setattr(time, "time", lambda: 1_900_000_000.0)
    later = json.loads(send(CONVERSATION).content)

    assert json.dumps(first["system"]).encode() == json.dumps(later["system"]).encode()
    assert json.dumps(first["tools"]).encode() == json.dumps(later["tools"]).encode()


def test_a_message_that_points_at_workouts_is_still_one_text_message() -> None:
    """Attach a workout changes nothing of the request but the text of a user message: the
    lines that say the workouts are in its one text block."""
    pointed = StoredMessage(
        id=uuid.uuid7(),
        seq=1,
        message=QUESTION,
        usage=None,
        unsupported_numbers=None,
        client_id="c-1",
        turn_end=None,
        turn_ended_at=None,
        created_at=datetime(2027, 2, 3, 18, 0, tzinfo=UTC),
        about=(
            About(
                kind="planned_session",
                id=uuid.UUID("019a6b2f-1d20-7b10-9c21-3e4f5a6b7c01"),
                day=date(2027, 2, 5),
                title="Easy run",
            ),
            About(
                kind="activity",
                id=uuid.UUID("019a5f80-2e31-7c20-8d32-4f5a6b7c8d02"),
                day=date(2027, 1, 31),
                title="Sunday long ride",
            ),
        ),
    )
    (message,) = shown([pointed], date(2027, 2, 3))

    sent = json.loads(send((message,)).content)

    assert sent["messages"] == [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": message.text, "cache_control": {"type": "ephemeral"}}
            ],
        }
    ]
    assert message.text.endswith("(id 019a5f80-2e31-7c20-8d32-4f5a6b7c8d02).\n\nHow was my week?")
    assert sent["tools"] == json.loads(send((QUESTION,)).content)["tools"]
