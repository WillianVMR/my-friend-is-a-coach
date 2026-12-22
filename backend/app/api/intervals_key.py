"""The account's connection to Intervals.icu: its API key saved and removed (spec 5.6).

- `GET /intervals/connection`: whether the account has a key to use, and whose.
- `PUT /intervals/key`: keep a key typed for the account, once Intervals.icu took it.
- `DELETE /intervals/key`: forget the key typed for it. Its data stays.

The three work for the session's account and not for its athlete: a key is there
before the first sync makes an athlete.

The typed key is a SecretStr from the body to the seal. No answer holds it, no log
line and no error, and neither does the 422 of a body that is not one: FastAPI's own
would show the body back.
"""

from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.intervals import intervals_client
from app.auth.accounts import athlete_id_of_account, session_account_row
from app.auth.credentials import KeySource, can_store_keys, key_in_use, remove_key, store_key
from app.auth.session import require_session
from app.db.models import Account, Athlete
from app.db.session import get_session
from app.ingestion.intervals import IntervalsAuthError
from app.settings import Settings

# Far longer than any key of Intervals.icu's. It bounds what is encrypted and stored.
MAX_KEY_LENGTH = 256

# The fixed sentences of a key that is not stored.
BAD_LENGTH = "The API key is empty or too long."
CANNOT_STORE = "This server cannot store keys: CREDENTIALS_KEY is not set."
NOT_ACCEPTED = "Intervals.icu did not accept this API key. Nothing was stored."
ANOTHER_ATHLETES = (
    "This API key belongs to another Intervals.icu athlete than this account's. Nothing was stored."
)


def _bad_length() -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, BAD_LENGTH)


class _ShowsNoBody(APIRoute):
    """A route whose 422 never shows what was sent: a key under the wrong name, or of the
    wrong kind, would come back in FastAPI's."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def without_the_body(request: Request) -> Response:
            try:
                return await handle(request)
            except RequestValidationError:
                raise _bad_length() from None

        return without_the_body


router = APIRouter(
    prefix="/api/v1/intervals",
    tags=["intervals"],
    dependencies=[Depends(require_session)],
    route_class=_ShowsNoBody,
)


class IntervalsConnection(BaseModel):
    """Whether the account can reach Intervals.icu, and with which key. Never the key."""

    # Whether the account has a key the server can use; exactly when `source` is not null.
    connected: bool
    # `typed` for one saved for this account, `server` for the owner's account with the
    # key of the server's environment, null for none.
    source: KeySource | None
    # When the typed key was saved; null unless `source` is `typed`.
    set_at: datetime | None
    # Whether the server is able to store keys at all (CREDENTIALS_KEY).
    can_store: bool


class TypedKey(BaseModel):
    api_key: SecretStr


def _connection(settings: Settings, account: Account) -> IntervalsConnection:
    in_use = key_in_use(settings, account)
    return IntervalsConnection(
        connected=in_use.key is not None,
        source=in_use.source,
        set_at=None if in_use.set_at is None else in_use.set_at.astimezone(UTC),
        can_store=can_store_keys(settings),
    )


@router.get("/connection")
def get_connection(
    request: Request,
    account: Account = Depends(session_account_row),  # noqa: B008
) -> IntervalsConnection:
    """The account's connection as the database and the settings say. Asks nothing of
    Intervals.icu, so a key it no longer accepts still reads as connected."""
    return _connection(request.app.state.settings, account)


_NOT_STORED: dict[int | str, dict[str, Any]] = {
    409: {
        "description": "The server cannot store keys, Intervals.icu did not accept the key, "
        "or it is another athlete's; the sentence says which. Nothing was stored"
    },
    422: {"description": BAD_LENGTH},
    502: {"description": "Intervals.icu could not be reached. Nothing was stored"},
    503: {"description": "Intervals.icu rate limit; see the Retry-After header"},
}


@router.put("/key", responses=_NOT_STORED)
def put_key(typed: TypedKey, request: Request) -> IntervalsConnection:
    """Keep the account's own key, in place of any before it. Safe to send twice.

    Asks Intervals.icu for the profile once, with the key typed: one it refuses is not
    stored, nor is one of another athlete than the account's.
    """
    settings: Settings = request.app.state.settings
    # Checked here and not on the model, as the login checks a password.
    key = SecretStr(typed.api_key.get_secret_value().strip())
    if not 1 <= len(key.get_secret_value()) <= MAX_KEY_LENGTH:
        raise _bad_length()
    if not can_store_keys(settings):
        raise HTTPException(status.HTTP_409_CONFLICT, CANNOT_STORE)

    # No database connection is held while Intervals.icu is asked.
    with intervals_client(request, key) as client:
        try:
            whose = client.get_athlete().id
        except IntervalsAuthError:
            raise HTTPException(status.HTTP_409_CONFLICT, NOT_ACCEPTED) from None

    with Session(request.app.state.engine) as session:
        account = session_account_row(request, session)
        if not _may_be_the_accounts(session, account, whose):
            raise HTTPException(status.HTTP_409_CONFLICT, ANOTHER_ATHLETES)
        store_key(session, settings, account, key, now=request.app.state.clock())
        session.commit()
        return _connection(settings, account)


def _may_be_the_accounts(session: Session, account: Account, intervals_id: str) -> bool:
    """Whether the athlete `intervals_id` of Intervals.icu can be the account's, as its next
    sync would judge: its own athlete's, or nobody's stored while its athlete has no id."""
    athlete_id = athlete_id_of_account(session, account)
    held_by = session.scalar(select(Athlete.id).where(Athlete.intervals_athlete_id == intervals_id))
    if held_by is not None:
        return held_by == athlete_id
    if athlete_id is None:
        return True
    return session.get_one(Athlete, athlete_id).intervals_athlete_id is None


@router.delete("/key")
def delete_key(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    account: Account = Depends(session_account_row),  # noqa: B008
) -> IntervalsConnection:
    """Forget the account's own key, if it has one. Nothing else is deleted."""
    remove_key(session, account)
    session.commit()
    return _connection(request.app.state.settings, account)
