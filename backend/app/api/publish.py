"""Publishing the plan to Intervals.icu, and what a publish would do now (spec 14.2, 16).

- `GET /publish/status`: what a publish would do now, from our database alone.
  It never asks Intervals.icu and writes nothing.
- `POST /publish/run`: the publish itself (`app.publishing.publish`). Safe to
  send twice: one publish runs at a time, and the hashes stored mean a second
  one sends nothing.

The routes were decided by the athlete on 2026-12-04 (step 13 of stage 2); a
point marked "a ruling" is step 13's, not the athlete's.
"""

from dataclasses import asdict
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.intervals import intervals_client
from app.api.sync import AlreadyRunning
from app.athlete.inputs import the_athlete
from app.auth.session import require_session
from app.db.session import get_session
from app.publishing.publish import PublishAlreadyRunning, last_published_at, publish, what_now
from app.settings import Settings

router = APIRouter(
    prefix="/api/v1/publish", tags=["publish"], dependencies=[Depends(require_session)]
)

# The fixed sentence of a publish where writes to Intervals.icu are off
# (ALLOW_INTERVALS_WRITES). Like the sync's refusals, with no full stop.
WRITES_OFF = "Publishing is turned off on this service"

# The fixed sentence of a publish while another one runs.
ALREADY_RUNNING = "A publish is already running"

# The fixed sentence of a status with sessions that cannot be sent: their steps
# are against both FTP and LTHR, which the workout text refuses (spec 14.3,
# R46). A ruling of step 13.
CANNOT_SEND = "Some sessions have targets of two kinds and cannot be sent."

_CANNOT_RUN: dict[int | str, dict[str, Any]] = {
    409: {
        "description": "Publishing is turned off on this service, no API key is set, or a "
        "publish is already running; the sentence says which"
    },
    502: {
        "description": "Intervals.icu refused the key, could not be reached, or answered "
        "without an event that was sent"
    },
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


class PublishRun(BaseModel):
    """What a publish did, in sessions."""

    # Sent for the first time, and sent again because what they say changed.
    created: int
    updated: int
    # Of weeks generated again: their events were deleted.
    removed: int
    # Sent before, and the same now: nothing was sent for them.
    unchanged: int
    # In the window with no workout text, their steps against both FTP and LTHR:
    # nothing is sent for them.
    cannot: int


class PublishStatus(BaseModel):
    """What a publish would do now. Worked out from the database alone."""

    # Whether this service may write to Intervals.icu at all (ALLOW_INTERVALS_WRITES).
    writes_allowed: bool
    # The athlete's today and the window a publish sends, from today to
    # today + 13, both included. Null before the first sync made an athlete.
    today: date | None
    first_day: date | None
    last_day: date | None
    # Sessions a publish would send for the first time, send again, whose
    # events it would delete, leave as they are, and could not send.
    to_create: int
    to_update: int
    to_remove: int
    unchanged: int
    cannot: int
    # Whether a publish would send or delete anything.
    pending: bool
    # The fixed sentence when `cannot` is not 0; else null.
    cannot_sentence: str | None
    # The latest time a session of the athlete's was sent, or null.
    last_published_at: datetime | None


@router.get("/status")
def get_status(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> PublishStatus:
    """What a publish would do now. Asks nothing of Intervals.icu and writes nothing."""
    settings: Settings = request.app.state.settings
    writes_allowed = settings.allow_intervals_writes
    athlete = the_athlete(session)
    if athlete is None:
        return PublishStatus(
            writes_allowed=writes_allowed,
            today=None,
            first_day=None,
            last_day=None,
            to_create=0,
            to_update=0,
            to_remove=0,
            unchanged=0,
            cannot=0,
            pending=False,
            cannot_sentence=None,
            last_published_at=None,
        )
    now = what_now(session, athlete, request.app.state.clock())
    work = now.publish
    return PublishStatus(
        writes_allowed=writes_allowed,
        today=now.today,
        first_day=now.today,
        last_day=now.last_day,
        to_create=len(work.create),
        to_update=len(work.update),
        to_remove=len(work.remove),
        unchanged=len(work.unchanged),
        cannot=len(work.cannot),
        pending=bool(work.create or work.update or work.remove),
        cannot_sentence=CANNOT_SEND if work.cannot else None,
        last_published_at=last_published_at(session, athlete.id),
    )


@router.post("/run", responses=_CANNOT_RUN)
def run(request: Request) -> PublishRun:
    """Publish now: the sessions of the next 14 days to the Intervals.icu calendar.

    Deletes first the events of weeks generated again since they were sent,
    then sends what is new or changed. Safe to repeat: what was sent and has
    not changed is not sent again.
    """
    return publish_once(request)


def publish_once(request: Request) -> PublishRun:
    """One publish, with every way it can fail as an HTTP error.

    What `POST /publish/run` does, and what the scheduled publish job does
    (`app.api.jobs`, step 14), so that the two cannot drift apart. Where writes
    are off it refuses before anything else: no client is built and nothing is
    read.
    """
    settings: Settings = request.app.state.settings
    if not settings.allow_intervals_writes:
        raise HTTPException(status.HTTP_409_CONFLICT, WRITES_OFF)
    try:
        done = publish(
            request.app.state.engine,
            lambda: intervals_client(request),
            now=request.app.state.clock(),
        )
    except PublishAlreadyRunning:
        raise AlreadyRunning(ALREADY_RUNNING) from None
    return PublishRun(**asdict(done))
