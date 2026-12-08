"""The library's errors, mapped to the contract's, before and in the middle of a stream. Made up."""

import logging

import httpx2
import pytest

from app.chat.contract import (
    Message,
    ProviderAuthError,
    ProviderError,
    ProviderFailure,
    ProviderOverloaded,
    ProviderRateLimited,
    Text,
    TextPiece,
)
from tests.chat.providers.sse import (
    StandInServer,
    block_start,
    body,
    delta,
    error_event,
    message_start,
    provider_on,
    streamed,
)

QUESTION = Message(role="user", parts=(Text("How was my week?"),))
SECRET = "A made-up secret message."
ERROR_BODY = {"type": "error", "error": {"type": "made_up_error", "message": SECRET}}


def failure_of(response: httpx2.Response | Exception) -> tuple[list[object], ProviderFailure]:
    server = StandInServer(response)
    answer = provider_on(server).answer("A made-up coach.", (), (QUESTION,), 16000)
    seen: list[object] = []

    def read() -> None:
        for one in answer:
            seen.append(one)

    with pytest.raises(ProviderFailure) as raised:
        read()
    return seen, raised.value


def status(code: int, headers: dict[str, str] | None = None) -> httpx2.Response:
    return httpx2.Response(code, headers=headers or {}, json=ERROR_BODY)


def assert_carries_nothing_of_the_provider(failure: ProviderFailure) -> None:
    assert SECRET not in str(failure)
    assert SECRET not in repr(failure)
    assert str(failure) == type(failure).__name__
    # Not chained to the library's error, whose text holds the provider's message.
    assert failure.__cause__ is None
    assert failure.__context__ is None


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        (401, ProviderAuthError),
        (403, ProviderAuthError),
        (429, ProviderRateLimited),
        (529, ProviderOverloaded),
        (500, ProviderError),
        (503, ProviderError),
        (400, ProviderError),
        (404, ProviderError),
    ],
)
def test_a_status_before_the_stream_maps_to_its_kind(code: int, kind: type) -> None:
    _, failure = failure_of(status(code))

    assert type(failure) is kind
    assert_carries_nothing_of_the_provider(failure)


@pytest.mark.parametrize(
    ("header", "wait"),
    [
        ({"retry-after": "7"}, 7),
        ({"retry-after": "0"}, 0),
        ({"retry-after": "1.5"}, None),
        ({"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}, None),
        ({"retry-after": "-3"}, None),
        ({}, None),
    ],
)
def test_a_rate_limit_carries_the_wait_only_in_whole_seconds(
    header: dict[str, str], wait: int | None
) -> None:
    _, failure = failure_of(status(429, header))

    assert isinstance(failure, ProviderRateLimited)
    assert failure.retry_after_seconds == wait


def test_a_connection_failure_is_a_provider_error() -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    _, failure = failure_of(httpx2.ConnectError("made up", request=request))

    assert type(failure) is ProviderError
    assert_carries_nothing_of_the_provider(failure)


def test_a_timeout_is_a_provider_error() -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    _, failure = failure_of(httpx2.ReadTimeout("made up", request=request))

    assert type(failure) is ProviderError


def started(*after: str) -> httpx2.Response:
    return streamed(
        body(
            message_start(),
            block_start(0, {"type": "text", "text": ""}),
            delta(0, {"type": "text_delta", "text": "Easy "}),
            *after,
        )
    )


@pytest.mark.parametrize(
    ("kind", "mapped"),
    [
        ("overloaded_error", ProviderOverloaded),
        ("rate_limit_error", ProviderRateLimited),
        ("authentication_error", ProviderAuthError),
        ("permission_error", ProviderAuthError),
        ("api_error", ProviderError),
        ("made_up_error", ProviderError),
    ],
)
def test_an_error_in_the_middle_of_a_stream_maps_the_same_way(kind: str, mapped: type) -> None:
    seen, failure = failure_of(started(error_event(kind)))

    assert TextPiece("Easy ") in seen
    assert type(failure) is mapped
    assert_carries_nothing_of_the_provider(failure)
    if isinstance(failure, ProviderRateLimited):
        assert failure.retry_after_seconds is None


class Broken(httpx2.SyncByteStream):
    """A body cut by the network after its first events."""

    def __init__(self, events: list[str], error: Exception) -> None:
        self.events = events
        self.error = error

    def __iter__(self):  # type: ignore[no-untyped-def]
        for one in self.events:
            yield one.encode()
        raise self.error


def test_a_connection_cut_in_the_middle_of_a_stream_is_a_provider_error() -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    events = body(
        message_start(),
        block_start(0, {"type": "text", "text": ""}),
        delta(0, {"type": "text_delta", "text": "Easy "}),
    )
    response = httpx2.Response(
        200,
        headers={"content-type": "text/event-stream"},
        stream=Broken(events, httpx2.ReadError("made up", request=request)),
    )

    seen, failure = failure_of(response)

    assert TextPiece("Easy ") in seen
    assert type(failure) is ProviderError


def test_a_tool_call_whose_arguments_are_not_json_is_a_provider_error() -> None:
    # The library raises a ValueError that quotes the arguments: they never leave here.
    response = streamed(
        body(
            message_start(),
            block_start(0, {"type": "tool_use", "id": "toolu_a", "name": "get_week", "input": {}}),
            delta(0, {"type": "input_json_delta", "partial_json": '{"day": ]' + SECRET}),
        )
    )

    _, failure = failure_of(response)

    assert type(failure) is ProviderError
    assert_carries_nothing_of_the_provider(failure)


def test_only_the_class_and_the_status_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="app.chat"):
        failure_of(status(429, {"retry-after": "7", "request-id": "req_made_up"}))

    records = [one for one in caplog.records if one.name == "app.chat"]
    assert len(records) == 1
    message = records[0].getMessage()
    assert "RateLimitError" in message
    assert "429" in message
    assert SECRET not in message
    assert "req_made_up" not in message
    assert records[0].exc_info is None
