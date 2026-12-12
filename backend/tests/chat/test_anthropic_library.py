"""The anthropic library, as installed, behaves as the coach's adapter assumes.

Nothing here reaches a network or holds a real key. Every client is connected to a
stand-in through `httpx2.MockTransport`, which answers with made-up bodies. This file
proves the library before any adapter is built on it: that it streams over httpx2,
that it sends what we pass as we pass it, and that it raises the typed errors the
adapter will map.
"""

import json
from collections.abc import Callable
from typing import Any

import anthropic
import httpx2
import pytest
from anthropic.types import TextBlockParam, ToolParam

MODEL = "claude-opus-5-5"

Handler = Callable[[httpx2.Request], httpx2.Response]


def event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


# One short text reply, in the event shapes of anthropic.types.
REPLY = "".join(
    [
        event(
            "message_start",
            {
                "type": "message_start",
                "message": {
                    "id": "msg_made_up",
                    "type": "message",
                    "role": "assistant",
                    "model": MODEL,
                    "content": [],
                    "stop_reason": None,
                    "stop_sequence": None,
                    "usage": {
                        "input_tokens": 12,
                        "output_tokens": 1,
                        "cache_creation_input_tokens": 0,
                        "cache_read_input_tokens": 10,
                    },
                },
            },
        ),
        event(
            "content_block_start",
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
        ),
        event(
            "content_block_delta",
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": "Easy "},
            },
        ),
        event(
            "content_block_delta",
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": "ride."},
            },
        ),
        event("content_block_stop", {"type": "content_block_stop", "index": 0}),
        event(
            "message_delta",
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 3},
            },
        ),
        event("message_stop", {"type": "message_stop"}),
    ]
)

SYSTEM: list[TextBlockParam] = [
    {"type": "text", "text": "You are a made-up coach."},
    {"type": "text", "text": "A made-up week.", "cache_control": {"type": "ephemeral"}},
]

TOOL: ToolParam = {
    "name": "made_up_tool",
    "description": "A made-up tool.",
    "input_schema": {
        "type": "object",
        "properties": {"day": {"type": "string"}},
        "required": ["day"],
        "additionalProperties": False,
    },
}


def client_on(handler: Handler) -> anthropic.Anthropic:
    return anthropic.Anthropic(
        api_key="made-up",
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
        max_retries=0,
    )


def stream_once(client: anthropic.Anthropic) -> tuple[str, anthropic.types.Message]:
    with client.messages.stream(
        model=MODEL,
        max_tokens=256,
        system=SYSTEM,
        tools=[TOOL],
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": "How was the week?"}],
    ) as stream:
        text = "".join(stream.text_stream)
        return text, stream.get_final_message()


def test_a_stream_yields_text_and_a_final_message() -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(
            200, headers={"content-type": "text/event-stream"}, content=REPLY.encode()
        )

    text, final = stream_once(client_on(handler))

    assert text == "Easy ride."
    assert final.stop_reason == "end_turn"
    assert final.usage.input_tokens == 12
    assert final.usage.cache_read_input_tokens == 10
    # message_delta's usage replaces the output count of message_start.
    assert final.usage.output_tokens == 3
    assert len(sent) == 1


def test_the_request_carries_what_we_passed() -> None:
    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(
            200, headers={"content-type": "text/event-stream"}, content=REPLY.encode()
        )

    stream_once(client_on(handler))

    (request,) = sent
    assert request.url.path == "/v1/messages"
    body = json.loads(request.content)
    assert body["model"] == MODEL
    assert body["stream"] is True
    assert body["output_config"] == {"effort": "medium"}
    # No tool is sent strict (spec 15.5): the provider refuses the grammar of all of them.
    assert "strict" not in body["tools"][0]
    assert body["system"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in body["system"][0]
    for absent in ("temperature", "top_p", "top_k"):
        assert absent not in body


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, anthropic.AuthenticationError),
        (429, anthropic.RateLimitError),
        (529, anthropic.OverloadedError),
    ],
)
def test_a_status_raises_its_typed_error(
    status: int, error: type[anthropic.APIStatusError]
) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            status,
            json={"type": "error", "error": {"type": "made_up_error", "message": "Made up."}},
        )

    with pytest.raises(error) as raised:
        stream_once(client_on(handler))

    assert raised.value.status_code == status
    assert isinstance(raised.value, anthropic.APIError)


def test_a_transport_failure_raises_a_connection_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("made up", request=request)

    with pytest.raises(anthropic.APIConnectionError) as raised:
        stream_once(client_on(handler))

    assert not isinstance(raised.value, anthropic.APITimeoutError)
    assert isinstance(raised.value, anthropic.APIError)


def test_a_timeout_raises_a_timeout_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("made up", request=request)

    with pytest.raises(anthropic.APITimeoutError) as raised:
        stream_once(client_on(handler))

    # A timeout is a kind of connection error in the library.
    assert isinstance(raised.value, anthropic.APIConnectionError)
