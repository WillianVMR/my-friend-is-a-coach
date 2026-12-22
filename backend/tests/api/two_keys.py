"""Intervals.icu's stand-in for two accounts, each with a key and an athlete of its own there.

`behind(app)` puts it behind the application's client. It answers each request by the key the
request carries, as Intervals.icu does, so a client made with the other account's key gets the
other athlete's data and is seen in `asked`. Every key and athlete here is made up.
"""

import base64
from typing import Any

import httpx2
from fastapi import FastAPI

from app.ingestion.intervals import IntervalsClient
from tests.accounts import TwoAccounts
from tests.ingestion import payloads

OWNERS_KEY = "made-up-key-of-the-owner"
SECONDS_KEY = "made-up-key-of-the-second"
CREDENTIALS_KEY = "a-credentials-key-made-up-for-the-tests-0123456789"

OWNERS_ID = "i0001"
SECONDS_ID = "i0002"

KEY = "/api/v1/intervals/key"


def key_of(request: httpx2.Request) -> str:
    """The key a request carries."""
    encoded = request.headers["authorization"].removeprefix("Basic ")
    name, _, key = base64.b64decode(encoded).decode().partition(":")
    assert name == "API_KEY"
    return key


class TwoAtIntervals:
    """What each key opens: a profile, and no activity and no wellness."""

    def __init__(self) -> None:
        self.athletes = {OWNERS_KEY: OWNERS_ID, SECONDS_KEY: SECONDS_ID}
        # What a key gets instead, whatever it asks for.
        self.instead: dict[str, httpx2.Response | Exception] = {}
        # The key and the path of each request, in order.
        self.asked: list[tuple[str, str]] = []

    @property
    def keys_asked(self) -> list[str]:
        """The keys in the order each first asked."""
        return list(dict.fromkeys(key for key, _ in self.asked))

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        key = key_of(request)
        self.asked.append((key, request.url.path))
        instead = self.instead.get(key)
        if isinstance(instead, Exception):
            raise instead
        if instead is not None:
            return httpx2.Response(
                instead.status_code, headers=instead.headers, content=instead.content
            )
        if key not in self.athletes:
            return httpx2.Response(401, json={"error": "made up: no such key"})
        profile = {**payloads.ATHLETE, "id": self.athletes[key], "name": f"Test {key[-6:]}"}
        answer: Any = profile if request.url.path.endswith("/athlete/0") else []
        return httpx2.Response(200, json=answer)

    def behind(self, app: FastAPI) -> None:
        app.state.intervals_client_factory = lambda key: IntervalsClient(
            key.get_secret_value(),
            transport=httpx2.MockTransport(self.handle),
            sleep=lambda _seconds: None,
        )


def type_a_key(two: TwoAccounts, key: str, *, second: bool = True) -> None:
    """Save `key` on Settings, as the second account or as the owner."""
    saved = (two.second if second else two.owner).put(KEY, json={"api_key": key})
    assert (saved.status_code, saved.json()["source"]) == (200, "typed")
