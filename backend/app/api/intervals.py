"""Asking Intervals.icu from a route: every way that can fail, as an HTTP error.

The details are fixed sentences. Intervals errors hold no response data
either, but nothing from the far side should reach a browser unasked.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import HTTPException, Request, status

from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsClient,
    IntervalsError,
    IntervalsNotConfigured,
    IntervalsRateLimited,
)

# For a route's `responses`: what it answers when it cannot ask Intervals.icu.
CANNOT_ASK: dict[int | str, dict[str, Any]] = {
    409: {"description": "No API key is set"},
    502: {"description": "Intervals.icu refused the key or could not be reached"},
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


@contextmanager
def intervals_client(request: Request) -> Iterator[IntervalsClient]:
    """The Intervals.icu client, open for the length of the block."""
    try:
        client = request.app.state.intervals_client_factory()
    except IntervalsNotConfigured:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Intervals.icu is not connected: INTERVALS_API_KEY is not set",
        ) from None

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
