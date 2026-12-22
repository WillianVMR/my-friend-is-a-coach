"""Work that a schedule starts, not a person (spec 5.5).

A job works inside the request and answers when it is done: the host may
restart the service or put it to sleep at any moment, so nothing is queued and
nothing runs in the background. The work of one call is bounded, and what is
left waits for the next call.

A job answers with a status and no body, whether it worked or not. Its caller
is a workflow in a public repository, whose log is public, and even a count of
new activities would say when the athlete trained. What a job found, and why
one failed, is on the Settings screen, behind the login.

A job has no session. It works for the owner's athlete, whose Intervals.icu key the
environment's is (`app.auth.accounts.owner_athlete`).
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.adaptation import adapt_once
from app.api.publish import publish_once
from app.api.sync import AlreadyRunning, sync_once
from app.auth.accounts import owner_athlete_id
from app.auth.job import require_job_secret

router = APIRouter(
    prefix="/api/internal/jobs", tags=["jobs"], dependencies=[Depends(require_job_secret)]
)


def _owners(request: Request) -> uuid.UUID | None:
    """The id of the owner's athlete, in a short session closed before the work. None
    before the first sync."""
    with Session(request.app.state.engine) as session:
        return owner_athlete_id(session)


_ANSWERS: dict[int | str, dict[str, Any]] = {
    204: {"description": "The sync ran, or one was already running"},
    401: {"description": "The job secret is missing or wrong"},
    403: {"description": "No job secret is set on the service"},
    409: {
        "description": "The service cannot sync as things stand: no API key is set, it "
        "is another athlete's, or much of what is stored is missing "
        "from Intervals.icu. The Settings screen says which"
    },
    502: {"description": "Intervals.icu refused the key or could not be reached"},
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


@router.post(
    "/sync",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=_ANSWERS,
)
def sync(request: Request) -> Response:
    """Sync, as the first call of Sync now does (spec 7.2). Safe to repeat."""
    try:
        sync_once(request, _owners(request))
    except AlreadyRunning:
        # Someone pressed Sync now at this moment. The work is being done.
        pass
    except HTTPException as failure:
        # The status says enough to act on. The sentence stays behind the login:
        # one of them holds counts of activities.
        return Response(status_code=failure.status_code, headers=failure.headers)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# The publish job's answers, a ruling of step 14 of stage 2: the statuses
# Planning's Publish would get, with no body.
_PUBLISH_ANSWERS: dict[int | str, dict[str, Any]] = {
    204: {
        "description": "The publish ran, whatever it sent, nothing included; or one was "
        "already running"
    },
    401: {"description": "The job secret is missing or wrong"},
    403: {"description": "No job secret is set on the service"},
    409: {
        "description": "The service cannot publish as things stand: publishing is turned off "
        "there, or no API key is set. Planning and Settings say which"
    },
    502: {
        "description": "Intervals.icu refused the key, could not be reached, or answered "
        "without an event that was sent"
    },
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


@router.post(
    "/publish",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=_PUBLISH_ANSWERS,
)
def publish(request: Request) -> Response:
    """Publish, as Planning's Publish does (spec 14.2). Safe to repeat.

    What was sent and has not changed is not sent again, so a late or a
    repeated run sends nothing more.
    """
    try:
        publish_once(request, _owners(request))
    except AlreadyRunning:
        # Someone pressed Publish at this moment. The work is being done.
        pass
    except HTTPException as failure:
        # The status says enough to act on; the sentence stays behind the login.
        # The headers go with it, so that a rate limit keeps its Retry-After.
        return Response(status_code=failure.status_code, headers=failure.headers)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# The weekly adaptation job's answers (ruling 7 of step 6 of stage 4): it asks nothing
# of Intervals.icu, so it never answers 409, 502 or 503.
_ADAPT_ANSWERS: dict[int | str, dict[str, Any]] = {
    204: {
        "description": "The run ended: it stored a report, found the same one stored, or had "
        "nothing to write"
    },
    401: {"description": "The job secret is missing or wrong"},
    403: {"description": "No job secret is set on the service"},
}


@router.post(
    "/adapt",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=_ADAPT_ANSWERS,
)
def adapt(request: Request) -> Response:
    """Write the weekly adaptation report, as `POST /adaptation/run` does (spec 13.3). Safe
    to repeat.

    It works out the week it judges from the athlete's today, so a late run or a run by
    hand judges the same week, and a report the same as the week's newest is not stored
    again. It generates no week and changes none.
    """
    adapt_once(request, _owners(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
