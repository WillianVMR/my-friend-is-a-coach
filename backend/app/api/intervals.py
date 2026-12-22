"""Asking Intervals.icu from a route: every way that can fail, as an HTTP error.

The details are fixed sentences. Intervals errors hold no response data
either, but nothing from the far side should reach a browser unasked.

The key is the environment's, and it is the owner's (spec 5.6): a route asks
only for the owner's account (`only_the_owner`).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.accounts import session_athlete
from app.auth.session import session_account
from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsClient,
    IntervalsError,
    IntervalsNotConfigured,
    IntervalsRateLimited,
)
from app.settings import Settings

# For a route's `responses`: what it answers when it cannot ask Intervals.icu.
CANNOT_ASK: dict[int | str, dict[str, Any]] = {
    409: {"description": "No API key is set"},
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


def _not_connected() -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        "Intervals.icu is not connected: INTERVALS_API_KEY is not set",
    )


def only_the_owner(request: Request) -> None:
    """Refuse an account that is not the owner's as when no key is set: the key there is
    opens the owner's data at Intervals.icu, and no other athlete's.

    By the account and not by its athlete, so that a second account does not pass
    while neither has one. Reads no table. Not for a job, which has no session.
    """
    settings: Settings = request.app.state.settings
    if session_account(request) != settings.owner_name:
        raise _not_connected()


@contextmanager
def intervals_client(request: Request) -> Iterator[IntervalsClient]:
    """The Intervals.icu client, open for the length of the block."""
    try:
        client = request.app.state.intervals_client_factory()
    except IntervalsNotConfigured:
        raise _not_connected() from None

    try:
        with client:
            yield client
    except IntervalsAuthError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Intervals.icu did not accept the API key"
        ) from None
    except IntervalsRateLimited as error:
        wait = error.retry_after_seconds
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Intervals.icu rate limit reached",
            headers={"Retry-After": str(wait)} if wait is not None else None,
        ) from None
    except IntervalsError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Intervals.icu could not be reached"
        ) from None
