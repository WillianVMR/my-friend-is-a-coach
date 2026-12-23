"""One request for a token at Garmin's door, and what came of it (spec 7.5).

Nothing here reaches Garmin. The key and the token are made up.
"""

import logging
from collections.abc import Callable

import httpx2
import pytest
from pydantic import SecretStr

from app.ingestion.garmin import Answer, Outcome, ask_for_a_token
from app.ingestion.intervals import USER_AGENT

KEY = "made-up-garmin-key"
TOKEN = "bWFkZQ.dXA-dG9r_ZW4.c2ln"
ADDRESS = (
    "https://personal.connectapi.garmin.com"
    "/personalapitoken-service/personal-api/personal-api-key/token"
)

type Reply = httpx2.Response | httpx2.RequestError


class Garmin:
    """Answers every request with one reply, and keeps the requests."""

    def __init__(self, reply: Reply) -> None:
        self.reply = reply
        self.requests: list[httpx2.Request] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if isinstance(self.reply, httpx2.RequestError):
            raise self.reply
        return self.reply

    def ask(self, key: str = KEY) -> Answer:
        return ask_for_a_token(SecretStr(key), transport=httpx2.MockTransport(self.handle))


def says(status: int, text: str = "", **headers: str) -> Callable[[], Reply]:
    return lambda: httpx2.Response(status, text=text, headers=headers)


# What came back, the outcome and the status kept with it.
CASES: dict[str, tuple[Callable[[], Reply], Outcome, int | None]] = {
    "a token": (says(200, TOKEN), "granted", 200),
    "a token and a line break": (says(200, f" {TOKEN}\n"), "granted", 200),
    "a wrong key": (says(401), "wrong_key", 401),
    "a wrong key, with a body": (says(401, f"no {KEY}"), "wrong_key", 401),
    "a refused server": (says(500), "refused", 500),
    "a rate limit": (says(429, "slow down"), "rate_limited", 429),
    "a 500 with a body": (says(500, "it broke"), "unreachable", 500),
    "a 500 with a blank": (says(500, " "), "unreachable", 500),
    "another 5xx": (says(503), "unreachable", 503),
    "a timeout": (lambda: httpx2.ReadTimeout("made up"), "unreachable", None),
    "no connection": (lambda: httpx2.ConnectError("made up"), "unreachable", None),
    "an empty 200": (says(200), "other", 200),
    "a blank 200": (says(200, " \n"), "other", 200),
    "a page": (says(200, "<html><body>a.b.c</body></html>"), "other", 200),
    "a token in quotes": (says(200, f'"{TOKEN}"'), "other", 200),
    "two parts": (says(200, "YQ.Yg"), "other", 200),
    "four parts": (says(200, "YQ.Yg.Yw.ZA"), "other", 200),
    "an empty part": (says(200, "YQ..Yw"), "other", 200),
    "a letter with an accent": (says(200, "YQ.Yé.Yw"), "other", 200),
    "a token with a 201": (says(201, TOKEN), "other", 201),
    "a 403": (says(403), "other", 403),
    "a 404": (says(404), "other", 404),
    "a redirect": (says(302, location="https://elsewhere.test/"), "other", 302),
}


def test_the_request_is_garmins_own() -> None:
    garmin = Garmin(httpx2.Response(200, text=TOKEN))

    garmin.ask()

    (request,) = garmin.requests
    assert request.method == "POST"
    assert str(request.url) == ADDRESS
    assert request.headers["accept"] == "*/*"
    assert request.headers["authorization"] == f"ApiKey {KEY}"
    # Our own name, not that of Garmin's client.
    assert request.headers["user-agent"] == USER_AGENT
    assert request.read() == b""
    assert "content-type" not in request.headers


def test_it_waits_10_seconds_to_connect_and_15_to_read() -> None:
    garmin = Garmin(httpx2.Response(200, text=TOKEN))

    garmin.ask()

    timeout = garmin.requests[0].extensions["timeout"]
    assert (timeout["connect"], timeout["read"]) == (10.0, 15.0)


@pytest.mark.parametrize("case", CASES)
def test_each_answer_has_its_outcome(case: str) -> None:
    reply, outcome, status = CASES[case]

    assert Garmin(reply()).ask() == Answer(outcome, status)


@pytest.mark.parametrize("case", ["a refused server", "a rate limit", "a timeout", "a redirect"])
def test_it_asks_once(case: str) -> None:
    garmin = Garmin(CASES[case][0]())

    garmin.ask()

    assert len(garmin.requests) == 1


@pytest.mark.parametrize(
    "key",
    ["", "made-up-“key”", "made-up\nkey", "made-up\r\nX-Other: 1", "made up key", "made-up\x7f"],
)
def test_a_key_that_cannot_be_sent_is_not_sent(key: str, caplog: pytest.LogCaptureFixture) -> None:
    garmin = Garmin(httpx2.Response(200, text=TOKEN))

    with caplog.at_level(logging.DEBUG):
        answer = garmin.ask(key)

    assert answer == Answer("wrong_key", None)
    assert garmin.requests == []
    assert "made" not in caplog.text


@pytest.mark.parametrize("case", CASES)
def test_nothing_secret_is_logged_or_answered(case: str, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        answer = Garmin(CASES[case][0]()).ask()

    for told in (caplog.text, repr(answer)):
        assert KEY not in told
        assert TOKEN not in told
