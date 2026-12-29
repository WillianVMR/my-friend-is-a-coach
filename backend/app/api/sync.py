"""Bring data in from Intervals.icu, and see how that went (spec 7.2 and 16).

- `POST /sync/run`: the days since the last sync, then the streams of what is
  new, then the laps of new pool swims, then our own numbers for what has
  streams, then each activity's load, then the daily series of load and fitness.
- `POST /sync/backfill`: the history, summaries only, then each activity's
  load and the daily series.
- `POST /sync/streams`: one bounded batch of streams, then of pool swims' laps in
  what is left of its time, then one of numbers, then the loads and the daily
  series.
  Repeated until nothing is pending, it finishes a backfill on a host that may
  cut a long request short.
"""

import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.intervals import Work, intervals_client, work_of_the_session
from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.compute import ModelAlreadyRunning, compute_missing, count_to_compute
from app.athlete.daily import count_days, rebuild_daily_load
from app.athlete.thresholds import today_of
from app.auth.accounts import session_account_row, session_athlete
from app.auth.credentials import key_in_use
from app.auth.session import require_session
from app.db.models import Account, Athlete, SyncState
from app.db.session import get_session
from app.ingestion import laps
from app.ingestion.dedup import count_duplicates
from app.ingestion.garmin import Outcome
from app.ingestion.garmin_fetch import Ended, last_fetch
from app.ingestion.garmin_tries import last_tries
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.laps import LapsAlreadyRunning, fetch_missing_laps
from app.ingestion.streams import (
    BATCH_SECONDS,
    StreamsAlreadyRunning,
    count_pending,
    count_refused,
    fetch_missing_streams,
)
from app.ingestion.sync import (
    BACKFILL_MONTHS,
    AnotherAthletesKey,
    SyncAlreadyRunning,
    TooManyDeletions,
    run_backfill,
    run_sync,
)
from app.settings import Settings
from app.words.door import Sentence

router = APIRouter(prefix="/api/v1/sync", tags=["sync"], dependencies=[Depends(require_session)])

MAX_BACKFILL_MONTHS = 600

# The fixed sentences of work that is being done already.
SYNC_RUNNING = "A sync is already running"
STREAMS_RUNNING = "Streams are already being fetched"
LAPS_RUNNING = "Laps are already being fetched"

# How long before the Garmin key's last day its end is warned of: a default no source backs.
KEY_WARNING_DAYS = 14

_CANNOT_RUN: dict[int | str, dict[str, Any]] = {
    409: {
        "description": "No API key is set, it is another athlete's, or the same work is "
        "already running"
    },
    502: {"description": "Intervals.icu refused the key or could not be reached"},
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


class SyncCounts(BaseModel):
    activities_created: int
    activities_updated: int
    activities_unchanged: int
    activities_deleted: int
    # Records without usable data, and those among them from Garmin Connect (spec 7.4).
    stubs_skipped: int
    garmin_stubs: int
    wellness_created: int
    wellness_updated: int
    wellness_unchanged: int


class StreamCounts(BaseModel):
    # Activities whose streams were read in this batch, and those refused.
    fetched: int
    failed: int
    # Activities still waiting for their streams.
    pending: int


class LapCounts(BaseModel):
    """A batch of pool swims' laps (spec 7.2), counted as the streams are."""

    # Pool swims whose laps were read in this batch, and those refused.
    fetched: int
    failed: int
    # Pool swims still waiting for their laps.
    pending: int


class ModelCounts(BaseModel):
    """Our own numbers for an activity: normalized power, load and curve (spec 8)."""

    # Activities looked at in this batch, and those still waiting.
    computed: int
    pending: int


class StreamsBatch(StreamCounts):
    # Null when another batch was fetching laps at the same moment.
    laps: LapCounts | None
    # Null when another batch was computing at the same moment.
    model: ModelCounts | None


class SyncRun(SyncCounts):
    # Null when the streams could not be fetched this time. The sync itself
    # went through, and the streams stay pending for the next run.
    streams: StreamCounts | None
    # Null when the laps could not be fetched this time; they stay pending.
    laps: LapCounts | None
    model: ModelCounts | None
    # Activities set aside because another copy of the same workout counts
    # (spec 7.3). The number there is now, not what this run changed.
    duplicates: int


class Backfill(SyncCounts):
    streams_pending: int
    duplicates: int


class Deletions(BaseModel):
    """What a run refused over deletions found. Nothing was changed."""

    # Stored activities missing from Intervals.icu, of those stored for the days asked about.
    gone: int
    stored: int
    # The first and the last day it asked about, on the athlete's calendar.
    oldest: date
    newest: date
    # The days of the first and the last activity gone.
    first_gone: date
    last_gone: date


class DeletionsRefused(BaseModel):
    """The 409 of a run that would mark more activities deleted than it may."""

    # The sentence the frontend repeats, with no full stop.
    detail: Sentence
    # What the refusal is about, so that a screen does not go by the sentence.
    code: Literal["deletions"]
    deletions: Deletions


class LastSync(SyncCounts):
    # The first day of the period it asked about: 14 days before the sync
    # before it, so more than 14 days back after a silence (spec 7.2). Null for
    # a sync that ran before this was remembered.
    oldest: date | None


class LastBackfill(SyncCounts):
    at: datetime
    # The first day of the period it asked about.
    oldest: date


class EmptyRecords(BaseModel):
    """Activities whose records came back without usable data (spec 7.4)."""

    last_sync: int
    last_backfill: int


class GarminTryShown(BaseModel):
    """One try at Garmin's door (spec 7.5)."""

    at: datetime
    # A code, which the screen puts in words. Null when the server stopped before the answer.
    outcome: Outcome | None
    # Null when nothing was answered.
    status_code: int | None


class GarminFetchShown(BaseModel):
    """The newest fetch from Garmin (spec 7.8): codes and counts, which the screen words."""

    # When it began.
    at: datetime
    # Null for a run that did not end: the server stopped, or it is still under way.
    ended: Ended | None
    # True exactly when the run ended and its list was read: `listed` is above 0, or it ended
    # `done`, `busy` or `out_of_time`, which come only after the list. The row of a run with no
    # end is half-written, `waiting` coming last. When false, the counts say nothing.
    counts_known: bool
    # The workouts Garmin lists, and those of them stored here already, stored from Garmin,
    # whose file cannot be read, and still to fetch.
    listed: int
    here_already: int
    from_garmin: int
    unread: int
    waiting: int
    # What this run alone brought: workouts, and days given a value.
    added: int
    days_filled: int


class GarminDoor(BaseModel):
    """Whether Garmin lets this server in (spec 7.5), and what its last fetch found (7.8)."""

    # Of `counted`, those that were given a token.
    granted: int
    # Of `tries`, those that say something about the server: a wrong key and a try with
    # no outcome do not.
    counted: int
    # The last 14, newest first.
    tries: list[GarminTryShown]
    # Null before the first one.
    fetch: GarminFetchShown | None
    # The last day of the Garmin key. Null when the service was not told it.
    key_ends: date | None
    # From 14 days before that day, and from the day after it, on the athlete's today.
    key_warning: Literal["soon", "ended"] | None


class SyncStatus(BaseModel):
    # Whether this account has an Intervals.icu API key to use (spec 5.6): the `connected`
    # of `GET /intervals/connection`.
    configured: bool
    last_succeeded_at: datetime | None
    last_failed_at: datetime | None
    # Stored in English. The two sentences of ours it may hold are worded as it leaves; the
    # technical text of a call that failed is in no catalog, so it leaves as it is stored.
    last_error: Sentence | None
    last_result: LastSync | None
    last_backfill: LastBackfill | None
    streams_pending: int
    # Activities whose streams Intervals.icu refused.
    streams_failed: int
    # Pool swims still waiting for their laps, and those whose laps Intervals.icu refused.
    laps_pending: int
    laps_failed: int
    # Activities with streams whose numbers of ours are still to be computed.
    model_pending: int
    # Days covered by the stored series of load, fitness, fatigue and form.
    daily_load_days: int
    # Activities set aside because another copy of the same workout counts.
    duplicates: int
    # Empty records but Garmin's: activities that came through Strava, as far as is
    # known. Null unless the last sync or the last backfill saw any.
    strava_stubs: EmptyRecords | None
    # The same for those that came from Garmin Connect.
    garmin_stubs: EmptyRecords | None
    # What the last attempt found, when it was a sync refused over deletions.
    # Null otherwise; `last_error` holds its sentence either way.
    refused: Deletions | None
    # The tries at Garmin's door and the last fetch. Null for every account but the owner's,
    # whose key it is, and while no key is set.
    garmin: GarminDoor | None


# The two routes that reconcile. Their refusal over deletions carries a code and
# its counts; their other refusals, the sentence alone.
_MAY_REFUSE_DELETIONS: dict[int | str, dict[str, Any]] = {
    **_CANNOT_RUN,
    409: {
        "model": DeletionsRefused,
        "description": "Much of what is stored is missing from Intervals.icu, with the code "
        "`deletions` and the counts. The other refusals, no API key set, the key of "
        "another athlete or the same work already running, carry `detail` alone",
    },
}


@router.post("/run", responses=_MAY_REFUSE_DELETIONS)
def run(request: Request) -> SyncRun:
    """Reconcile the days since the last sync now. Safe to repeat: the same data writes nothing.

    That is the last 14 days when syncs follow each other, and more after a
    silence: from 14 days before the last sync that succeeded. `GET /sync/status`
    says which day it was. A sync over more than its usual 14 days answers 409,
    having changed nothing, when much of what is stored for them is missing
    from Intervals.icu.
    """
    return sync_once(request, work_of_the_session(request))


def sync_once(request: Request, work: Work) -> SyncRun:
    """One sync of one account and what follows: a batch of streams, of laps, of numbers, the
    loads, the series.

    What Sync now's first call does and what the scheduled job does (spec 5.5),
    so that the two cannot drift apart. Every way it can fail is an HTTP error.
    The first sync of an account makes its athlete and binds it to that account.
    """
    engine, now = request.app.state.engine, request.app.state.clock()
    # Nobody confirms a sync. What lifts the refusal is a history import that
    # was told to accept those deletions.
    with _intervals(request, work, if_much_is_gone=_IMPORT_THE_HISTORY) as client:
        done = run_sync(engine, client, work.athlete_id, now=now, account_id=work.account_id)
        athlete_id = done.athlete_id
        started = time.monotonic()
        try:
            streams = fetch_missing_streams(engine, client, athlete_id, now=now)
        except IntervalsError, StreamsAlreadyRunning:
            # The sync is done and recorded. Streams are fetched one activity at
            # a time, so whatever is missing is simply still pending.
            streams = None
        try:
            lap_counts = _laps(engine, client, athlete_id, now, started)
        except IntervalsError, LapsAlreadyRunning:
            # The same for the laps, one pool swim at a time.
            lap_counts = None
    model = numbers_and_series(engine, athlete_id, now)
    with Session(engine) as session:
        return SyncRun(
            **asdict(done.result),
            streams=StreamCounts(**asdict(streams)) if streams is not None else None,
            laps=lap_counts,
            model=model,
            duplicates=count_duplicates(session, athlete_id),
        )


@router.post("/backfill", responses=_MAY_REFUSE_DELETIONS)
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
    answers 409, having changed nothing, with the code `deletions` and the
    counts. Before it answers, each activity's load and the daily series are
    brought up to date with what it stored.
    """
    work = work_of_the_session(request)
    engine, now = request.app.state.engine, request.app.state.clock()
    with _intervals(request, work) as client:
        done = run_backfill(
            engine,
            client,
            work.athlete_id,
            now=now,
            account_id=work.account_id,
            months=months,
            accept_deletions=confirm_deletions,
        )
    # What it brought in, and what it marked deleted or set aside as a copy,
    # count in fitness at once, not at the next batch of streams. The series
    # is made of the loads, so the loads come first, and neither is skipped
    # for a rebuild that is running: both wait for it, as a confirmed FTP
    # does. No numbers are computed here: that is `POST /sync/streams`'s.
    athlete_id = done.athlete_id
    rebuild_activity_loads(engine, athlete_id)
    rebuild_daily_load(engine, athlete_id, now=now, wait=True)
    with Session(engine) as session:
        return Backfill(
            **asdict(done.result),
            streams_pending=count_pending(session, athlete_id),
            duplicates=count_duplicates(session, athlete_id),
        )


@router.post("/streams", responses=_CANNOT_RUN)
def streams(request: Request) -> StreamsBatch:
    """Fetch the streams of activities that have none yet, then pool swims' laps, then compute.

    One batch each, newest first. The streams stop after some seconds, the laps
    after what the streams left of them, so the two share one bound. Repeat it
    until `pending`, `laps.pending` and `model.pending` are all 0. Each activity
    is stored on its own, so a batch that fails or is cut off keeps what it had
    already done. `laps` is null when another batch was fetching laps.
    """
    work = work_of_the_session(request)
    engine, now = request.app.state.engine, request.app.state.clock()
    athlete_id = work.athlete_id
    with _intervals(request, work) as client:
        started = time.monotonic()
        result = fetch_missing_streams(engine, client, athlete_id, now=now)
        try:
            lap_counts = _laps(engine, client, athlete_id, now, started)
        except LapsAlreadyRunning:
            lap_counts = None
    return StreamsBatch(
        **asdict(result), laps=lap_counts, model=numbers_and_series(engine, athlete_id, now)
    )


@router.get("/status")
def get_status(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    account: Account = Depends(session_account_row),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> SyncStatus:
    settings: Settings = request.app.state.settings
    athlete_id = athlete.id if athlete is not None else None
    state = session.get(SyncState, athlete_id) if athlete_id is not None else None
    last_result = _with_garmins_count(state.last_result if state else None)
    last_backfill = _with_garmins_count(state.last_backfill if state else None)
    last_refusal = state.last_refusal if state else None
    return SyncStatus(
        configured=key_in_use(settings, account).key is not None,
        last_succeeded_at=state.last_succeeded_at if state else None,
        last_failed_at=state.last_failed_at if state else None,
        last_error=state.last_error if state else None,
        last_result=LastSync(**{"oldest": None, **last_result}) if last_result else None,
        last_backfill=LastBackfill(**last_backfill) if last_backfill else None,
        streams_pending=count_pending(session, athlete_id),
        streams_failed=count_refused(session, athlete_id),
        laps_pending=laps.count_pending(session, athlete_id),
        laps_failed=laps.count_refused(session, athlete_id),
        model_pending=count_to_compute(session, athlete_id),
        daily_load_days=count_days(session, athlete_id),
        duplicates=count_duplicates(session, athlete_id),
        strava_stubs=_empty_records(
            last_result, last_backfill, lambda run: run["stubs_skipped"] - run["garmin_stubs"]
        ),
        garmin_stubs=_empty_records(last_result, last_backfill, lambda run: run["garmin_stubs"]),
        refused=Deletions(**last_refusal) if last_refusal else None,
        garmin=_garmin_door(
            session, account, settings.garmin_key_ends, _today(athlete, request.app.state.clock())
        )
        if account.owner and settings.garmin_api_key is not None
        else None,
    )


def _today(athlete: Athlete | None, now: datetime) -> date:
    """The athlete's today; before there is an athlete, the server's in UTC."""
    return now.astimezone(UTC).date() if athlete is None else today_of(athlete, now)


def _garmin_door(
    session: Session, account: Account, key_ends: date | None, today: date
) -> GarminDoor:
    tries = [
        # The table's check holds the outcomes.
        GarminTryShown(
            at=one.tried_at, outcome=cast(Outcome | None, one.outcome), status_code=one.status_code
        )
        for one in last_tries(session, account.id)
    ]
    counted = [one for one in tries if one.outcome not in (None, "wrong_key")]
    return GarminDoor(
        granted=sum(one.outcome == "granted" for one in counted),
        counted=len(counted),
        tries=tries,
        fetch=_garmin_fetch(session, account),
        key_ends=key_ends,
        key_warning=_key_warning(key_ends, today),
    )


def _garmin_fetch(session: Session, account: Account) -> GarminFetchShown | None:
    last = last_fetch(session, account.id)
    if last is None:
        return None
    # The table's check holds the codes.
    ended = cast(Ended | None, last.ended)
    return GarminFetchShown(
        at=last.began_at,
        ended=ended,
        counts_known=ended is not None
        and (last.listed > 0 or ended in ("done", "busy", "out_of_time")),
        listed=last.listed,
        here_already=last.here_already,
        from_garmin=last.from_garmin,
        unread=last.unread,
        waiting=last.waiting,
        added=last.added,
        days_filled=last.days_filled,
    )


def _key_warning(key_ends: date | None, today: date) -> Literal["soon", "ended"] | None:
    if key_ends is None or today < key_ends - timedelta(days=KEY_WARNING_DAYS):
        return None
    return "ended" if today > key_ends else "soon"


def _with_garmins_count(result: dict[str, Any] | None) -> dict[str, Any] | None:
    """A remembered result; one from before Garmin's empty records were counted has none."""
    return {"garmin_stubs": 0, **result} if result else None


def _empty_records(
    last_result: dict[str, Any] | None,
    last_backfill: dict[str, Any] | None,
    count: Callable[[dict[str, Any]], int],
) -> EmptyRecords | None:
    """How many the last sync and the last backfill saw; None when neither saw any."""
    records = EmptyRecords(
        last_sync=count(last_result) if last_result else 0,
        last_backfill=count(last_backfill) if last_backfill else 0,
    )
    return records if records.last_sync or records.last_backfill else None


def _laps(
    engine: Engine,
    client: IntervalsClient,
    athlete_id: uuid.UUID | None,
    now: datetime,
    started: float,
) -> LapCounts:
    """A batch of pool swims' laps in what the streams left of their time, which may be none."""
    left = BATCH_SECONDS - (time.monotonic() - started)
    done = fetch_missing_laps(engine, client, athlete_id, now=now, max_seconds=left)
    return LapCounts(**asdict(done))


def numbers_and_series(
    engine: Engine, athlete_id: uuid.UUID | None, now: datetime
) -> ModelCounts | None:
    """One bounded batch of our own numbers, then the loads and the daily series that follow.

    What follows a sync, a batch of streams and an uploaded file
    (`app.api.activity_files`). Null when another batch is running.
    None needs anything from Intervals.icu. The loads and the series are each
    rebuilt whole and written only where they differ (spec 8.5 and 8.9), so
    they are brought up to date here whatever the batch did, in that order:
    the series is made of the loads.
    """
    try:
        model = ModelCounts(**asdict(compute_missing(engine, athlete_id)))
    except ModelAlreadyRunning:
        model = None
    rebuild_activity_loads(engine, athlete_id)
    rebuild_daily_load(engine, athlete_id, now=now)
    return model


# What to do about a refused sync, after the sentence that says what was found.
# Nobody confirms a sync. A refused import says what was found and nothing
# more: the screen that sent it knows how to ask again. Neither ends with a
# full stop: the frontend repeats them and adds its own.
_IMPORT_THE_HISTORY = "If they really are gone, import the history and confirm the deletions"


class RefusedOverDeletions(HTTPException):
    """A 409 that carries what the run refused over deletions found.

    `deletions_refused` writes its body. A job, which catches HTTPException,
    still answers with the status alone.
    """

    def __init__(self, sentence: str, refusal: TooManyDeletions) -> None:
        super().__init__(status.HTTP_409_CONFLICT, sentence)
        self.deletions = Deletions(
            gone=refusal.gone,
            stored=refusal.stored,
            oldest=refusal.oldest,
            newest=refusal.newest,
            first_gone=refusal.first_gone,
            last_gone=refusal.last_gone,
        )


def deletions_refused(_request: Request, refusal: Exception) -> JSONResponse:
    """The body of a RefusedOverDeletions: the sentence, the code and the counts."""
    if not isinstance(refusal, RefusedOverDeletions):
        # Registered for RefusedOverDeletions alone, so never reached.
        raise refusal
    body = DeletionsRefused(detail=refusal.detail, code="deletions", deletions=refusal.deletions)
    return JSONResponse(body.model_dump(mode="json"), status_code=refusal.status_code)


class AlreadyRunning(HTTPException):
    """The same work is being done at this moment. A person is told so; a job lets it be."""

    def __init__(self, sentence: str) -> None:
        super().__init__(status.HTTP_409_CONFLICT, sentence)


@contextmanager
def _intervals(
    request: Request, work: Work, *, if_much_is_gone: str | None = None
) -> Iterator[IntervalsClient]:
    """The account's client, with every way the work of a sync can fail as an HTTP error."""
    try:
        with intervals_client(request, work.key) as client:
            yield client
    except SyncAlreadyRunning:
        raise AlreadyRunning(SYNC_RUNNING) from None
    except AnotherAthletesKey as refusal:
        raise HTTPException(status.HTTP_409_CONFLICT, refusal.sentence) from None
    except StreamsAlreadyRunning:
        raise AlreadyRunning(STREAMS_RUNNING) from None
    except LapsAlreadyRunning:
        raise AlreadyRunning(LAPS_RUNNING) from None
    except TooManyDeletions as refusal:
        detail = (
            refusal.sentence.removesuffix(".")
            if if_much_is_gone is None
            else f"{refusal.sentence} {if_much_is_gone}"
        )
        raise RefusedOverDeletions(detail, refusal) from None
