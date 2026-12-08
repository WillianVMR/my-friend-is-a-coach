"""Made-up event streams in the shapes of `anthropic.types.beta`, and an adapter on a stand-in.

Nothing here reaches a network or holds a real key: every client is connected to
`httpx2.MockTransport`, which answers with the bodies built here. Every text,
id, signature and count is made up.
"""

import json
from collections.abc import Callable, Iterator
from typing import Any

import anthropic
import httpx2

from app.chat.providers.anthropic import AnthropicProvider

MODEL = "claude-opus-5-5"
FALLBACK_MODEL = "claude-made-up-fallback"

Handler = Callable[[httpx2.Request], httpx2.Response]


def event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def ping() -> str:
    return event("ping", {"type": "ping"})


def message_start(
    *,
    model: str = MODEL,
    input_tokens: int = 120,
    cache_read: int = 100,
    cache_write: int = 20,
    transformations: list[dict[str, Any]] | None = None,
) -> str:
    message: dict[str, Any] = {
        "id": "msg_made_up",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": 1,
            "cache_creation_input_tokens": cache_write,
            "cache_read_input_tokens": cache_read,
        },
    }
    if transformations is not None:
        message["input_transformations"] = transformations
    return event("message_start", {"type": "message_start", "message": message})


def block_start(index: int, block: dict[str, Any]) -> str:
    return event(
        "content_block_start",
        {"type": "content_block_start", "index": index, "content_block": block},
    )


def delta(index: int, value: dict[str, Any]) -> str:
    return event(
        "content_block_delta", {"type": "content_block_delta", "index": index, "delta": value}
    )


def block_stop(index: int) -> str:
    return event("content_block_stop", {"type": "content_block_stop", "index": index})


def text_block(index: int, *pieces: str) -> list[str]:
    return [
        block_start(index, {"type": "text", "text": ""}),
        *(delta(index, {"type": "text_delta", "text": piece}) for piece in pieces),
        block_stop(index),
    ]


def thinking_block(index: int, signature: str) -> list[str]:
    return [
        block_start(index, {"type": "thinking", "thinking": "", "signature": ""}),
        delta(index, {"type": "signature_delta", "signature": signature}),
        block_stop(index),
    ]


def tool_use_block(
    index: int, id_: str, name: str, *pieces: str, stopped: bool = True
) -> list[str]:
    events = [
        block_start(index, {"type": "tool_use", "id": id_, "name": name, "input": {}}),
        *(delta(index, {"type": "input_json_delta", "partial_json": piece}) for piece in pieces),
    ]
    if stopped:
        events.append(block_stop(index))
    return events


def fallback_block(
    index: int, *, from_model: str = MODEL, to_model: str = FALLBACK_MODEL
) -> list[str]:
    return [
        block_start(
            index,
            {
                "type": "fallback",
                "from": {"model": from_model},
                "to": {"model": to_model},
                "trigger": {"type": "refusal", "category": None},
            },
        ),
        block_stop(index),
    ]


def message_delta(stop_reason: str, *, output_tokens: int = 42) -> str:
    return event(
        "message_delta",
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": output_tokens},
        },
    )


def message_stop() -> str:
    return event("message_stop", {"type": "message_stop"})


def error_event(kind: str) -> str:
    return event(
        "error",
        {"type": "error", "error": {"type": kind, "message": "A made-up secret message."}},
    )


def body(*parts: str | list[str]) -> list[str]:
    """The events of a stream, flattened, one string each."""
    events: list[str] = []
    for part in parts:
        events.extend([part] if isinstance(part, str) else part)
    return events


class Chunks(httpx2.SyncByteStream):
    """A response body sent one event at a time, which records how much was read and
    whether it was closed."""

    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.read = 0
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        for one in self.events:
            self.read += 1
            yield one.encode()

    def close(self) -> None:
        self.closed = True


class StandInServer:
    """Answers each request with the next scripted response and records the requests."""

    def __init__(self, *responses: httpx2.Response | Exception) -> None:
        self.responses = list(responses)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    @property
    def body(self) -> dict[str, Any]:
        (request,) = self.requests
        return json.loads(request.content)  # type: ignore[no-any-return]


def streamed(events: list[str]) -> httpx2.Response:
    return httpx2.Response(
        200, headers={"content-type": "text/event-stream"}, stream=Chunks(events)
    )


def client_on(handler: Handler) -> anthropic.Anthropic:
    return anthropic.Anthropic(
        api_key="made-up",
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
        max_retries=0,
    )


def provider_on(handler: Handler, *, fallbacks: bool = True) -> AnthropicProvider:
    return AnthropicProvider(client_on(handler), model=MODEL, effort="medium", fallbacks=fallbacks)
