"""Asking Intervals.icu from a route: every way that can fail, as an HTTP error.

The details are fixed sentences. Intervals errors hold no response data
either, but nothing from the far side should reach a browser unasked.

The client is made with the key of the account the work is for (spec 5.6): the
session's in a route (`work_of_the_session`), the one walked in a job. An account
with no key to use is refused, and never works with another's.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request, status
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.auth.accounts import athlete_id_of_account, session_account_row, session_athlete
from app.auth.credentials import key_in_use
from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsClient,
    IntervalsError,
    IntervalsRateLimited,
)

# The fixed sentence for an account with no key to use.
NOT_CONNECTED = "Intervals.icu is not connected: no API key is set for this account."

# The fixed sentences of a call that failed. Each starts with "Intervals.icu", in every
# language: the frontend repeats a 502 or a 503 only when its sentence starts so.
KEY_REFUSED = "Intervals.icu did not accept the API key"
RATE_LIMITED = "Intervals.icu rate limit reached"
UNREACHABLE = "Intervals.icu could not be reached"

# For a route's `responses`: what it answers when it cannot ask Intervals.icu.
CANNOT_ASK: dict[int | str, dict[str, Any]] = {
    409: {"description": "No API key is set for this account"},
    502: {"description": "Intervals.icu refused the key or could not be reached"},
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


def athlete_id_of(request: Request) -> uuid.UUID | None:
    """The id of the athlete of the request's session, read in a short session of its own that
    is closed before the work; None before there is one.

    For a route that opens its own database sessions, or holds none while it works.
    Never called inside a transaction: `session_athlete` may commit the accounts.
    """
    with Session(request.app.state.engine) as session:
        athlete = session_athlete(request, session)
        return athlete.id if athlete is not None else None


@dataclass(frozen=True)
class Work:
    """Whose the work is: an account, its athlete, the Intervals.icu key it uses and its
    language.

    `athlete_id` is None before the account's first sync, and `key` is None when the
    account has none to use. `language` is the one stored for the account, None when it
    never chose one: never the request's, which a job has none of.
    """

    account_id: uuid.UUID
    athlete_id: uuid.UUID | None
    key: SecretStr | None
    language: str | None


def work_of_the_session(request: Request) -> Work:
    """The session's account, for a route that asks Intervals.icu; read as `athlete_id_of`
    reads, and like it never called inside a transaction."""
    with Session(request.app.state.engine) as session:
        account = session_account_row(request, session)
        return Work(
            account_id=account.id,
            athlete_id=athlete_id_of_account(session, account),
            key=key_in_use(request.app.state.settings, account).key,
            language=account.language,
        )


@contextmanager
def intervals_client(request: Request, key: SecretStr | None) -> Iterator[IntervalsClient]:
    """The Intervals.icu client that uses `key`, open for the length of the block. None, an
    account with no key to use, is refused before any client is made."""
    if key is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_CONNECTED)
    try:
        with request.app.state.intervals_client_factory(key) as client:
            yield client
    except IntervalsAuthError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, KEY_REFUSED) from None
    except IntervalsRateLimited as error:
        wait = error.retry_after_seconds
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            RATE_LIMITED,
            headers={"Retry-After": str(wait)} if wait is not None else None,
        ) from None
    except IntervalsError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, UNREACHABLE) from None
