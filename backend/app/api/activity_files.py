"""A recording's own file, uploaded by the athlete (spec 7.7 and 16).

The body is the file itself: a FIT, or a gzip or a ZIP that holds one. It is read in memory
and thrown away. Neither the file nor a name of it is written to a disk, a table, a log or an
error. What it recorded becomes one activity a sport, whose copies, numbers, load and series
are worked out before the answer, as after a sync.
"""

import threading
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.intervals import athlete_id_of
from app.api.sync import SYNC_RUNNING, numbers_and_series
from app.athlete.compute import count_to_compute
from app.auth.session import require_session
from app.db.models import Activity, Athlete
from app.ingestion.dedup import mark_duplicates
from app.ingestion.fit import NotAnActivityFile, Reason, Recording, read_fit, unpacked
from app.ingestion.origin import FILE
from app.ingestion.recordings import store_recording
from app.ingestion.sync import hold_the_sync_lock

router = APIRouter(
    prefix="/api/v1/activities", tags=["activities"], dependencies=[Depends(require_session)]
)

# The most that is taken, as sent and once unpacked: 10 MB. Reading a FIT takes about 27
# times its size in memory, and Render's free server has 512 MB in all, so 10 MB is near the
# most it can read. A day's ride recorded every second is a few MB.
LARGEST_FILE_BYTES = 10 * 1024 * 1024

# How far ahead of now a recording may start: a watch's clock may be a time zone off.
_AHEAD = timedelta(hours=24)

# One file is read at a time, whoever's it is, for the same memory. Held while a file is read
# and never while the database is asked. A lock of the process is enough because production
# starts one process, which the coach's turns rest on too (`app.api.coach_stream`).
_READING = threading.Lock()

# The refusals. No full stop: the frontend repeats them and adds its own.
REFUSED: dict[Reason, str] = {
    "too_large": "This file is too large",
    "not_one_file": "This holds no FIT file, or more than one. Choose one FIT file",
    "not_fit": "This is not a FIT file",
    "damaged": "This file is damaged and could not be read",
    "not_an_activity": "This FIT file is not a recorded activity",
    "no_recording": "This file holds no recording",
}
IN_THE_FUTURE = "This recording starts in the future. Check the clock of the device"
SYNC_FIRST = "Sync with Intervals.icu once before you add a file"


class StoredFromFile(BaseModel):
    """One activity of the file, as it is stored now."""

    id: uuid.UUID
    # The day on the athlete's calendar, which is where the Calendar shows it.
    day: date
    # The name the activity types have at Intervals.icu, such as Ride.
    type: str
    # False: this very file was already here, and nothing was written for this one.
    created: bool
    # False: another recording of the workout counts.
    counts: bool


class FileStored(BaseModel):
    """What a file became, one activity a sport, in the order they started."""

    activities: list[StoredFromFile]
    # Activities of the athlete's still without our numbers, when their batch was full or
    # another one was running. The next sync works them out.
    numbers_pending: int


@dataclass(frozen=True)
class _Whose:
    athlete_id: uuid.UUID
    timezone: str


@router.post(
    "/files",
    responses={
        409: {"description": "There is no athlete yet, or a sync is running"},
        422: {"description": "The file is too large, or holds no recording that can be read"},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
async def add_file(request: Request) -> FileStored:
    """Store what one FIT file recorded: the body is the file, or a gzip or a ZIP of it.

    Safe to repeat: a file is known by its contents, so the same one again, packed or not,
    writes nothing and answers the activities it already became. The whole file is stored or
    none of it. Before the answer the copies are marked, and one batch of our numbers, the
    loads and the daily series are brought up to date. Nothing is asked of Intervals.icu.
    """
    # The event loop only takes the body in. Everything else blocks, and runs in a thread.
    said = request.headers.get("content-length", "")
    if said.isdecimal() and int(said) > LARGEST_FILE_BYTES:
        raise _refusal("too_large")
    whose = await run_in_threadpool(_whose, request)
    body = bytearray()
    async for piece in request.stream():
        body += piece
        if len(body) > LARGEST_FILE_BYTES:
            raise _refusal("too_large")
    data = bytes(body)
    del body
    now = request.app.state.clock()
    contents, recordings = await run_in_threadpool(_read, data, whose.timezone)
    if any(recording.start > now + _AHEAD for recording in recordings):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, IN_THE_FUTURE)
    return await run_in_threadpool(
        _store, request.app.state.engine, whose.athlete_id, contents, recordings, now
    )


def _whose(request: Request) -> _Whose:
    """The session's athlete and their time zone. Refused before there is one."""
    athlete_id = athlete_id_of(request)
    if athlete_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, SYNC_FIRST)
    with Session(request.app.state.engine) as session:
        return _Whose(
            athlete_id,
            session.scalars(select(Athlete.timezone).where(Athlete.id == athlete_id)).one(),
        )


def _read(data: bytes, timezone: str) -> tuple[str, tuple[Recording, ...]]:
    """What the file is known by, and what it recorded."""
    with _READING:
        try:
            fit = unpacked(data, max_unpacked=LARGEST_FILE_BYTES)
            return sha256(fit).hexdigest(), read_fit(fit, timezone)
        except NotAnActivityFile as refused:
            reason = refused.reason
    raise _refusal(reason)


def _store(
    engine: Engine,
    athlete_id: uuid.UUID,
    contents: str,
    recordings: tuple[Recording, ...],
    now: datetime,
) -> FileStored:
    with Session(engine) as session, session.begin():
        # A reconciliation that finishes at the same moment would mark the copies from what
        # it read before this file.
        if not hold_the_sync_lock(session, athlete_id):
            raise HTTPException(status.HTTP_409_CONFLICT, SYNC_RUNNING)
        athlete = session.get_one(Athlete, athlete_id)
        stored = [
            store_recording(
                session, athlete, recording, origin=FILE, origin_id=f"{contents}:{place}", now=now
            )
            for place, recording in enumerate(recordings, start=1)
        ]
        ids = [(activity.id, created) for activity, created in stored]
        something_new = any(created for _, created in ids)
        if something_new:
            session.flush()
            mark_duplicates(session, athlete_id)
    if something_new:
        numbers_and_series(engine, athlete_id, now)
    with Session(engine) as session:
        rows = {
            row.id: row
            for row in session.execute(
                select(Activity.id, Activity.local_date, Activity.type, Activity.counts).where(
                    Activity.athlete_id == athlete_id, Activity.id.in_([one for one, _ in ids])
                )
            )
        }
        return FileStored(
            activities=[
                StoredFromFile(
                    id=one,
                    day=rows[one].local_date,
                    type=rows[one].type,
                    created=created,
                    counts=rows[one].counts,
                )
                for one, created in ids
                # One removed in this very moment is not here any more.
                if one in rows
            ],
            numbers_pending=count_to_compute(session, athlete_id),
        )


def _refusal(reason: Reason) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, REFUSED[reason])
