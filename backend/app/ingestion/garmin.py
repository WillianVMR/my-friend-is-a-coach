"""Garmin's door: whether it gives this server an access token (spec 7.5).

Garmin's Personal API gives a token to whoever sends a personal key, but not to every
server: some hosts are refused, whatever the key. Whether ours is can only be found out by
asking from it, so this asks once and answers what came of it. The token is thrown away
here: no data of Garmin's is read, and neither the key, the token nor the body of a reply
leaves this module, in an answer, an error or a log.

The address and the headers are those of Garmin's own client. What a 401, an empty 500 and
a 429 mean is reported by users, not by Garmin (**Verify**). `app.ingestion.garmin_tries`
decides when it is asked.
"""

import re
from dataclasses import dataclass
from typing import Literal

import httpx2
from pydantic import SecretStr

from app.ingestion.intervals import USER_AGENT

_ADDRESS = (
    "https://personal.connectapi.garmin.com"
    "/personalapitoken-service/personal-api/personal-api-key/token"
)

type Outcome = Literal["granted", "wrong_key", "refused", "rate_limited", "unreachable", "other"]

# Visible ASCII, the only characters a key can have in a header as it was given.
_A_KEY = re.compile(r"[!-~]+")
# A token is a JWT: three parts of base64url. Anything else with a 200 is no token.
_A_TOKEN = re.compile(rb"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class Answer:
    """What came of one request."""

    outcome: Outcome
    # None when nothing was answered.
    status_code: int | None


def ask_for_a_token(key: SecretStr, *, transport: httpx2.BaseTransport | None = None) -> Answer:
    """Ask for a token once, and throw it away. Never asks again, whatever comes back."""
    # Checked before a request is built: the library's own error for a character it cannot
    # send holds the key.
    if _A_KEY.fullmatch(key.get_secret_value()) is None:
        return Answer("wrong_key", None)
    with httpx2.Client(
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Authorization": f"ApiKey {key.get_secret_value()}",
        },
        timeout=httpx2.Timeout(10.0, read=15.0),
        follow_redirects=False,
        transport=transport,
    ) as http:
        try:
            response = http.post(_ADDRESS)
        except httpx2.RequestError:
            return Answer("unreachable", None)
    return Answer(_outcome(response), response.status_code)


def _outcome(response: httpx2.Response) -> Outcome:
    status = response.status_code
    if status == 200 and _A_TOKEN.fullmatch(response.content.strip()):
        return "granted"
    if status == 401:
        return "wrong_key"
    if status == 429:
        return "rate_limited"
    if status == 500 and not response.content:
        return "refused"
    if 500 <= status <= 599:
        return "unreachable"
    return "other"
