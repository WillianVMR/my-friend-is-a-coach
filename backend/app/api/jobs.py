"""Work that a schedule starts, not a person (spec 5.5).

A job works inside the request and answers when it is done: the host may
restart the service or put it to sleep at any moment, so nothing is queued and
nothing runs in the background. The work of one call is bounded, and what is
left waits for the next call.

A job answers with a status and no body, whether it worked or not. Its caller
is a workflow in a public repository, whose log is public, and even a count of
new activities would say when the athlete trained. What a job found, and why
one failed, is on the Settings screen, behind the login.

A job has no session, so it walks the accounts declared now (spec 5.6): the sync and
the publish those with a key to use, the adaptation those with an athlete. One after
the other, since Intervals.icu limits the calls of an address, and the one that synced
longest ago first. What one account's part ends in does not stop the next.

The Garmin job walks no accounts: the Garmin key is the owner's, so it works for the owner's
account alone (spec 7.8). What Garmin answers never changes what the job answers.
"""

import logging
import traceback
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from time import monotonic
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.adaptation import adapt_once
from app.api.intervals import Work
from app.api.publish import publish_once, refuse_with_writes_off
from app.api.sync import AlreadyRunning, sync_once
from app.auth.accounts import AccountsInTable, athlete_id_of_account
from app.auth.credentials import accounts_with_a_key, can_hold_a_key
from app.auth.job import require_job_secret
from app.db.models import Account, SyncState
from app.ingestion.garmin import Token
from app.ingestion.garmin_fetch import fetch_once
from app.ingestion.garmin_token import drop, keep, kept
from app.ingestion.garmin_tries import try_once
from app.settings import Settings

logger = logging.getLogger("app.jobs")

# A job starts no further account once this much of its request has gone. Its caller
# waits 180 seconds (JOB_SECONDS in .github/scripts/call-job.sh), and what one
# account takes is bounded by its own batches. Whoever is left out then synced longer
# ago than those that were done, and comes before them at the next call.
WALK_SECONDS = 120.0

router = APIRouter(
    prefix="/api/internal/jobs", tags=["jobs"], dependencies=[Depends(require_job_secret)]
)


def _with_a_key(request: Request) -> list[Work]:
    """The declared accounts that have a key to use, in the order of the walk.

    With none, the owner's alone and without a key: its work is then refused, or finds
    nothing to do, as it does for the owner behind the login.
    """
    declared, settings = request.app.state.accounts, request.app.state.settings
    with Session(request.app.state.engine) as session:
        _bring_in(request, session)
        found = [
            Work(one.account_id, one.athlete_id, one.key, one.language)
            for one in accounts_with_a_key(session, settings)
            if one.name in declared
        ]
        if not found:
            owner = session.scalars(select(Account).where(Account.owner)).one()
            athlete_id = athlete_id_of_account(session, owner)
            found = [Work(owner.id, athlete_id, None, owner.language)]
        return _longest_ago_first(session, found)


def _with_an_athlete(request: Request) -> list[Work]:
    """The declared accounts that have an athlete, in the order of the walk. No key is read."""
    declared = request.app.state.accounts
    with Session(request.app.state.engine) as session:
        _bring_in(request, session)
        rows = session.scalars(
            select(Account).where(Account.name.in_(declared)).order_by(Account.id)
        )
        works = [
            Work(row.id, athlete_id_of_account(session, row), None, row.language)
            for row in rows.all()
        ]
        return _longest_ago_first(session, [one for one in works if one.athlete_id is not None])


def _bring_in(request: Request, session: Session) -> None:
    accounts: AccountsInTable = request.app.state.accounts_in_table
    accounts.ensure(session)


_NEVER = datetime.min.replace(tzinfo=UTC)


def _longest_ago_first(session: Session, works: list[Work]) -> list[Work]:
    """By the last sync that succeeded, never before any; the older account first between two."""
    states = session.execute(select(SyncState.athlete_id, SyncState.last_succeeded_at))
    synced = {row.athlete_id: row.last_succeeded_at for row in states}

    def last_synced(one: Work) -> datetime:
        at = None if one.athlete_id is None else synced.get(one.athlete_id)
        return at or _NEVER

    return sorted(works, key=last_synced)


def _walk(started: float, works: Sequence[Work], do: Callable[[Work], object]) -> Response:
    """Do one part for each account in turn, and answer with a status and no body: 204, or
    the status and the headers of the first part that failed."""
    first_failure: Response | None = None
    for number, one in enumerate(works):
        if number > 0 and monotonic() - started >= WALK_SECONDS:
            break
        failed = _failure_of(do, one)
        first_failure = first_failure or failed
    return first_failure or Response(status_code=status.HTTP_204_NO_CONTENT)


def _failure_of(do: Callable[[Work], object], one: Work) -> Response | None:
    """Do one account's part. None when it went well, else its status with no body.

    A part already running is being done, by someone at the screen, and is no failure.
    The sentence of a failure stays behind the login: one of them holds counts of
    activities. Its headers go with the status, so that a rate limit keeps its Retry-After.
    """
    try:
        do(one)
    except AlreadyRunning:
        return None
    except HTTPException as failure:
        return Response(status_code=failure.status_code, headers=failure.headers)
    except Exception as error:
        # Never its message, which may hold what the athlete trained.
        logger.error("A job failed for one account: %s", _where_it_broke(error))
        return Response(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
    return None


def _where_it_broke(error: Exception) -> str:
    """Its class, and the files, lines and functions it went through: no value, no message."""
    frames = "".join(traceback.format_tb(error.__traceback__))
    return f"{type(error).__name__}\n{frames}"


_ANSWERS: dict[int | str, dict[str, Any]] = {
    204: {"description": "The sync ran for every account it reached, or was already running"},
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
    """Sync each account that has a key, as the first call of Sync now does (spec 7.2). Safe to
    repeat."""
    started = monotonic()
    settings: Settings = request.app.state.settings
    if not can_hold_a_key(settings):
        # Nobody has a key, and nothing is read to say so.
        return Response(status_code=status.HTTP_409_CONFLICT)
    return _walk(started, _with_a_key(request), lambda one: sync_once(request, one))


# The publish job's answers, a ruling of step 14 of stage 2: the statuses
# Planning's Publish would get, with no body.
_PUBLISH_ANSWERS: dict[int | str, dict[str, Any]] = {
    204: {
        "description": "The publish ran for every account it reached, whatever it sent, "
        "nothing included; or one was already running"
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
    """Publish for each account that has a key, as Planning's Publish does (spec 14.2).
    Safe to repeat.

    What was sent and has not changed is not sent again, so a late or a
    repeated run sends nothing more.
    """
    started = monotonic()
    try:
        refuse_with_writes_off(request)
    except HTTPException as refusal:
        return Response(status_code=refusal.status_code)
    return _walk(started, _with_a_key(request), lambda one: publish_once(request, lambda _: one))


# The weekly adaptation job's answers (ruling 7 of step 6 of stage 4): it asks nothing
# of Intervals.icu, so it never answers 409, 502 or 503.
_ADAPT_ANSWERS: dict[int | str, dict[str, Any]] = {
    204: {
        "description": "Each athlete's run ended: it stored a report, found the same one stored, "
        "or had nothing to write"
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
    """Write each athlete's weekly adaptation report, as `POST /adaptation/run` does
    (spec 13.3). Safe to repeat.

    It works out the week it judges from the athlete's today, so a late run or a run by
    hand judges the same week, and a report the same as the week's newest is not stored
    again. It generates no week and changes none.
    """
    started = monotonic()
    works = _with_an_athlete(request)
    return _walk(started, works, lambda one: adapt_once(request, one.athlete_id))


_GARMIN_ANSWERS: dict[int | str, dict[str, Any]] = {
    204: {
        "description": "The job ended, whatever Garmin answered: it read what it may, or had "
        "no key, no token or no athlete to read with"
    },
    401: {"description": "The job secret is missing or wrong"},
    403: {"description": "No job secret is set on the service"},
}


@router.post(
    "/garmin",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    responses=_GARMIN_ANSWERS,
)
def garmin(request: Request) -> Response:
    """Fetch the owner's workouts and daily values from Garmin (spec 7.8), with the token kept or
    the day's one request for another (spec 7.5). Safe to repeat."""
    started = monotonic()
    try:
        _fetch_from_garmin(request, started)
    except Exception as error:
        # Never its message, which may hold the key, the token or what the athlete trained.
        logger.error("The Garmin job failed: %s", _where_it_broke(error))
        return Response(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _fetch_from_garmin(request: Request, started: float) -> None:
    """The Garmin job's work. No session is open while Garmin is asked."""
    engine, now = request.app.state.engine, request.app.state.clock()
    with Session(engine) as session:
        _bring_in(request, session)
        owner = session.scalars(select(Account).where(Account.owner)).one()
        account_id, athlete_id = owner.id, athlete_id_of_account(session, owner)

    def throw_the_token_away() -> None:
        # Without it nothing asks Garmin before the next day's request.
        with Session(engine) as session, session.begin():
            drop(session, account_id)

    token = _garmin_token(request, account_id, now)
    if token is None or athlete_id is None:
        return
    with request.app.state.open_garmin(token.value) as reads:
        fetch_once(
            engine,
            account_id,
            athlete_id,
            reads,
            now=now,
            elapsed=lambda: monotonic() - started,
            refused=throw_the_token_away,
        )


def _garmin_token(request: Request, account_id: uuid.UUID, now: datetime) -> Token | None:
    """The kept token, else the one the day's request brings, which is then kept. None without
    either. With no Garmin key on the service, a kept one is thrown away."""
    settings: Settings = request.app.state.settings
    engine = request.app.state.engine
    with Session(engine) as session, session.begin():
        if settings.garmin_api_key is None:
            drop(session, account_id)
            return None
        token = kept(session, settings.credentials_key, account_id, now=now)
    if token is not None:
        return token
    token = try_once(
        engine, account_id, settings.garmin_api_key, now=now, ask=request.app.state.ask_garmin
    )
    if token is not None:
        with Session(engine) as session, session.begin():
            keep(session, settings.credentials_key, account_id, token, now=now)
    return token
