"""Start a reconciliation with Intervals.icu and see how the last one went (spec 16)."""

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.session import require_session
from app.db.models import Athlete, SyncState
from app.db.session import get_session
from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsError,
    IntervalsNotConfigured,
    IntervalsRateLimited,
)
from app.ingestion.sync import SyncAlreadyRunning, run_sync
from app.settings import Settings

router = APIRouter(prefix="/api/v1/sync", tags=["sync"], dependencies=[Depends(require_session)])


class SyncCounts(BaseModel):
    activities_created: int
    activities_updated: int
    activities_unchanged: int
    activities_deleted: int
    stubs_skipped: int
    wellness_created: int
    wellness_updated: int
    wellness_unchanged: int


class SyncStatus(BaseModel):
    # Whether an Intervals.icu API key is set at all.
    configured: bool
    last_succeeded_at: datetime | None
    last_failed_at: datetime | None
    last_error: str | None
    last_result: SyncCounts | None


@router.post(
    "/run",
    responses={
        409: {"description": "No API key is set, or a sync is already running"},
        502: {"description": "Intervals.icu refused the key or could not be reached"},
        503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
    },
)
def run(request: Request) -> SyncCounts:
    """Reconcile the last 14 days now. Safe to repeat: the same data writes nothing."""
    try:
        client = request.app.state.intervals_client_factory()
    except IntervalsNotConfigured:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Intervals.icu is not connected: INTERVALS_API_KEY is not set",
        ) from None

    # The details below are fixed sentences. Intervals errors hold no response
    # data either, but nothing from the far side should reach a browser unasked.
    try:
        with client:
            result = run_sync(request.app.state.engine, client, now=request.app.state.clock())
    except SyncAlreadyRunning:
        raise HTTPException(status.HTTP_409_CONFLICT, "A sync is already running") from None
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
    return SyncCounts(**asdict(result))


@router.get("/status")
def get_status(request: Request, session: Session = Depends(get_session)) -> SyncStatus:  # noqa: B008
    settings: Settings = request.app.state.settings
    # Version 1 has one athlete (decision D5); it exists after the first sync.
    athlete = session.scalars(select(Athlete)).first()
    state = session.get(SyncState, athlete.id) if athlete is not None else None
    return SyncStatus(
        configured=settings.intervals_api_key is not None,
        last_succeeded_at=state.last_succeeded_at if state else None,
        last_failed_at=state.last_failed_at if state else None,
        last_error=state.last_error if state else None,
        last_result=SyncCounts(**state.last_result) if state and state.last_result else None,
    )
