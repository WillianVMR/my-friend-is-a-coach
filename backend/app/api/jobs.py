"""Work that a schedule starts, not a person (spec 5.5).

A job works inside the request and answers when it is done: the host may
restart the service or put it to sleep at any moment, so nothing is queued and
nothing runs in the background. The work of one call is bounded, and what is
left waits for the next call.

A job answers with a status and no body, whether it worked or not. Its caller
is a workflow in a public repository, whose log is public, and even a count of
new activities would say when the athlete trained. What a job found, and why
one failed, is on the Settings screen, behind the login.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.sync import AlreadyRunning, sync_once
from app.auth.job import require_job_secret

router = APIRouter(
    prefix="/api/internal/jobs", tags=["jobs"], dependencies=[Depends(require_job_secret)]
)

_ANSWERS: dict[int | str, dict[str, Any]] = {
    204: {"description": "The sync ran, or one was already running"},
    401: {"description": "The job secret is missing or wrong"},
    403: {"description": "No job secret is set on the service"},
    409: {
        "description": "The service cannot sync as things stand: no API key is set, or much "
        "of what is stored is missing from Intervals.icu. The Settings screen says which"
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
        sync_once(request)
    except AlreadyRunning:
        # Someone pressed Sync now at this moment. The work is being done.
        pass
    except HTTPException as failure:
        # The status says enough to act on. The sentence stays behind the login:
        # one of them holds counts of activities.
        return Response(status_code=failure.status_code, headers=failure.headers)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
