"""A stand-in for the Intervals.icu server, shared by every test that needs one."""

from typing import Any

import httpx2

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
        content: bytes | None = None,
        stream: httpx2.SyncByteStream | None = None,
    ) -> None:
        if stream is not None:
            self._replies.append(httpx2.Response(status, stream=stream, headers=headers))
        elif content is not None:
            self._replies.append(httpx2.Response(status, content=content, headers=headers))
        elif text is not None:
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
