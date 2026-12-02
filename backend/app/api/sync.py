"""Bring data in from Intervals.icu, and see how that went (spec 7.2 and 16).

- `POST /sync/run`: the days since the last sync, then the streams of what is
  new, then our own numbers for what has streams, then each activity's load,
  then the daily series of load and fitness.
- `POST /sync/backfill`: the history, summaries only.
- `POST /sync/streams`: one bounded batch of streams, then one of numbers, then
  the loads and the daily series.
  Repeated until nothing is pending, it finishes a backfill on a host that may
  cut a long request short.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.intervals import intervals_client
from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.compute import ModelAlreadyRunning, compute_missing, count_to_compute
from app.athlete.daily import count_days, rebuild_daily_load
from app.auth.session import require_session
from app.db.models import Athlete, SyncState
from app.db.session import get_session
from app.ingestion.dedup import count_duplicates
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.streams import (
    StreamsAlreadyRunning,
    count_pending,
    count_refused,
    fetch_missing_streams,
)
from app.ingestion.sync import (
    BACKFILL_MONTHS,
    SyncAlreadyRunning,
    TooManyDeletions,
    run_backfill,
    run_sync,
)
from app.settings import Settings

router = APIRouter(prefix="/api/v1/sync", tags=["sync"], dependencies=[Depends(require_session)])

MAX_BACKFILL_MONTHS = 600

_CANNOT_RUN: dict[int | str, dict[str, Any]] = {
    409: {
        "description": "No API key is set, the same work is already running, or much of "
        "what is stored is missing from Intervals.icu"
    },
    502: {"description": "Intervals.icu refused the key or could not be reached"},
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


class SyncCounts(BaseModel):
    activities_created: int
    activities_updated: int
    activities_unchanged: int
    activities_deleted: int
    stubs_skipped: int
    wellness_created: int
    wellness_updated: int
    wellness_unchanged: int


class StreamCounts(BaseModel):
    # Activities whose streams were read in this batch, and those refused.
    fetched: int
    failed: int
    # Activities still waiting for their streams.
    pending: int


class ModelCounts(BaseModel):
    """Our own numbers for an activity: normalized power, load and curve (spec 8)."""

    # Activities looked at in this batch, and those still waiting.
    computed: int
    pending: int


class StreamsBatch(StreamCounts):
    # Null when another batch was computing at the same moment.
    model: ModelCounts | None


class SyncRun(SyncCounts):
    # Null when the streams could not be fetched this time. The sync itself
    # went through, and the streams stay pending for the next run.
    streams: StreamCounts | None
    model: ModelCounts | None
    # Activities set aside because another copy of the same workout counts
    # (spec 7.3). The number there is now, not what this run changed.
    duplicates: int


class Backfill(SyncCounts):
    streams_pending: int
    duplicates: int


class LastSync(SyncCounts):
    # The first day of the period it asked about: 14 days before the sync
    # before it, so more than 14 days back after a silence (spec 7.2). Null for
    # a sync that ran before this was remembered.
    oldest: date | None


class LastBackfill(SyncCounts):
    at: datetime
    # The first day of the period it asked about.
    oldest: date


class StravaStubs(BaseModel):
    """Activities that reached Intervals.icu through Strava and cannot be read (spec 7.4)."""

    last_sync: int
    last_backfill: int


class SyncStatus(BaseModel):
    # Whether an Intervals.icu API key is set at all.
    configured: bool
    last_succeeded_at: datetime | None
    last_failed_at: datetime | None
    last_error: str | None
    last_result: LastSync | None
    last_backfill: LastBackfill | None
    streams_pending: int
    # Activities whose streams Intervals.icu refused.
    streams_failed: int
    # Activities with streams whose numbers of ours are still to be computed.
    model_pending: int
    # Days covered by the stored series of load, fitness, fatigue and form.
    daily_load_days: int
    # Activities set aside because another copy of the same workout counts.
    duplicates: int
    # Null unless the last sync or the last backfill saw such activities.
    strava_stubs: StravaStubs | None


@router.post("/run", responses=_CANNOT_RUN)
def run(request: Request) -> SyncRun:
    """Reconcile the days since the last sync now. Safe to repeat: the same data writes nothing.

    That is the last 14 days when syncs follow each other, and more after a
    silence: from 14 days before the last sync that succeeded. `GET /sync/status`
    says which day it was. A sync over more than its usual 14 days answers 409,
    having changed nothing, when much of what is stored for them is missing
    from Intervals.icu.
    """
    return sync_once(request)


def sync_once(request: Request) -> SyncRun:
    """One sync and what follows at once: a batch of streams, of numbers, the loads, the series.

    What Sync now's first call does and what the scheduled job does (spec 5.5),
    so that the two cannot drift apart. Every way it can fail is an HTTP error.
    """
    engine, now = request.app.state.engine, request.app.state.clock()
    # Nobody confirms a sync. What lifts the refusal is a history import that
    # was told to accept those deletions.
    with _intervals(request, if_much_is_gone=_IMPORT_THE_HISTORY) as client:
        result = run_sync(engine, client, now=now)
        try:
            streams = fetch_missing_streams(engine, client, now=now)
        except IntervalsError, StreamsAlreadyRunning:
            # The sync is done and recorded. Streams are fetched one activity at
            # a time, so whatever is missing is simply still pending.
            streams = None
    model = _compute(engine, now)
    with Session(engine) as session:
        return SyncRun(
            **asdict(result),
            streams=StreamCounts(**asdict(streams)) if streams is not None else None,
            model=model,
            duplicates=count_duplicates(session),
        )


@router.post("/backfill", responses=_CANNOT_RUN)
def backfill(
    request: Request,
    months: Annotated[int, Query(ge=1, le=MAX_BACKFILL_MONTHS)] = BACKFILL_MONTHS,
    confirm_deletions: Annotated[int, Query(ge=0)] = 0,
) -> Backfill:
    """Bring in the history: activities and wellness of the last `months` months.

    Summaries only, in one go. The streams follow through `POST /sync/streams`.
    Safe to repeat, and repeating it picks up history that arrived late. It
    marks as deleted only what it was told to accept: when more stored
    activities are missing from Intervals.icu than `confirm_deletions`, it
    answers 409, having changed nothing, with a sentence that says how many.
    """
    engine = request.app.state.engine
    with _intervals(request) as client:
        result = run_backfill(
            engine,
            client,
            now=request.app.state.clock(),
            months=months,
            accept_deletions=confirm_deletions,
        )
    with Session(engine) as session:
        return Backfill(
            **asdict(result),
            streams_pending=count_pending(session),
            duplicates=count_duplicates(session),
        )


@router.post("/streams", responses=_CANNOT_RUN)
def streams(request: Request) -> StreamsBatch:
    """Fetch the streams of activities that have none yet, then compute, one batch each.

    Newest first, and each part stops after some seconds. Repeat it until
    `pending` and `model.pending` are both 0. Each activity is stored on its
    own, so a batch that fails or is cut off keeps what it had already done.
    """
    engine, now = request.app.state.engine, request.app.state.clock()
    with _intervals(request) as client:
        result = fetch_missing_streams(engine, client, now=now)
    return StreamsBatch(**asdict(result), model=_compute(engine, now))


@router.get("/status")
def get_status(request: Request, session: Session = Depends(get_session)) -> SyncStatus:  # noqa: B008
    settings: Settings = request.app.state.settings
    # Version 1 has one athlete (decision D5); it exists after the first sync.
    athlete = session.scalars(select(Athlete)).first()
    state = session.get(SyncState, athlete.id) if athlete is not None else None
    last_result = state.last_result if state else None
    last_backfill = state.last_backfill if state else None
    stubs = StravaStubs(
        last_sync=(last_result or {}).get("stubs_skipped", 0),
        last_backfill=(last_backfill or {}).get("stubs_skipped", 0),
    )
    return SyncStatus(
        configured=settings.intervals_api_key is not None,
        last_succeeded_at=state.last_succeeded_at if state else None,
        last_failed_at=state.last_failed_at if state else None,
        last_error=state.last_error if state else None,
        last_result=LastSync(**{"oldest": None, **last_result}) if last_result else None,
        last_backfill=LastBackfill(**last_backfill) if last_backfill else None,
        streams_pending=count_pending(session),
        streams_failed=count_refused(session),
        model_pending=count_to_compute(session),
        daily_load_days=count_days(session),
        duplicates=count_duplicates(session),
        strava_stubs=stubs if stubs.last_sync or stubs.last_backfill else None,
    )


def _compute(engine: Engine, now: datetime) -> ModelCounts | None:
    """One bounded batch of our own numbers, then the loads and the daily series that follow.

    None needs anything from Intervals.icu. The loads and the series are each
    rebuilt whole and written only where they differ (spec 8.5 and 8.9), so
    they are brought up to date here whatever the batch did, in that order:
    the series is made of the loads.
    """
    try:
        model = ModelCounts(**asdict(compute_missing(engine)))
    except ModelAlreadyRunning:
        model = None
    rebuild_activity_loads(engine)
    rebuild_daily_load(engine, now=now)
    return model


# What to do about a refused sync, after the sentence that says what was found.
# Nobody confirms a sync. A refused import says what was found and nothing
# more: the screen that sent it knows how to ask again. Neither ends with a
# full stop: the frontend repeats them and adds its own.
_IMPORT_THE_HISTORY = "If they really are gone, import the history and confirm the deletions"


class AlreadyRunning(HTTPException):
    """The same work is being done at this moment. A person is told so; a job lets it be."""

    def __init__(self, sentence: str) -> None:
        super().__init__(status.HTTP_409_CONFLICT, sentence)


@contextmanager
def _intervals(
    request: Request, *, if_much_is_gone: str | None = None
) -> Iterator[IntervalsClient]:
    """The Intervals.icu client, with every way the work of a sync can fail as an HTTP error."""
    try:
        with intervals_client(request) as client:
            yield client
    except SyncAlreadyRunning:
        raise AlreadyRunning("A sync is already running") from None
    except StreamsAlreadyRunning:
        raise AlreadyRunning("Streams are already being fetched") from None
    except TooManyDeletions as refusal:
        detail = (
            refusal.sentence.removesuffix(".")
            if if_much_is_gone is None
            else f"{refusal.sentence} {if_much_is_gone}"
        )
        raise HTTPException(status.HTTP_409_CONFLICT, detail) from None
