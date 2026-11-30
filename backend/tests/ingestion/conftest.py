from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from app.ingestion.intervals import IntervalsClient

API_KEY = "test-intervals-key-not-real"


class FakeIntervals:
    """Stands in for the Intervals.icu server: records requests, replays replies."""

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.sleeps: list[float] = []
        self._replies: list[httpx2.Response | Exception] = []

    def reply(
        self,
        payload: Any = None,
        *,
        status: int = 200,
        headers: dict[str, str] | None = None,
        text: str | None = None,
    ) -> None:
        if text is not None:
            self._replies.append(httpx2.Response(status, text=text, headers=headers))
        else:
            self._replies.append(httpx2.Response(status, json=payload, headers=headers))

    def fail_with(self, error: Exception) -> None:
        self._replies.append(error)

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if not self._replies:
            raise AssertionError(f"Unexpected request: {request.method} {request.url}")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)

    @property
    def last_request(self) -> httpx2.Request:
        return self.requests[-1]


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def make_client(server: FakeIntervals) -> Callable[..., IntervalsClient]:
    def make(**options: Any) -> IntervalsClient:
        return IntervalsClient(
            API_KEY,
            transport=httpx2.MockTransport(server.handle),
            sleep=server.sleep,
            **options,
        )

    return make


@pytest.fixture
def client(make_client: Callable[..., IntervalsClient]) -> IntervalsClient:
    return make_client()
