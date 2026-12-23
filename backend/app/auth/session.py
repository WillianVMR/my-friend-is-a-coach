"""The login session, kept in a signed cookie (spec 5.6).

Starlette's SessionMiddleware signs the cookie with SESSION_SECRET. Changing
that secret ends every session.

The session holds the name of its account and nothing else. It is checked
against the accounts declared in the environment, held in memory, so checking it
touches no database. A session that names no account, as those opened before
there were accounts did, or one no longer declared, is refused.
"""

from collections.abc import Mapping

from fastapi import HTTPException, Request, status
from pydantic import SecretStr

_ACCOUNT = "account"

# The fixed sentence of a request with no session.
NOT_LOGGED_IN = "Not logged in"


def open_session(request: Request, account: str) -> None:
    request.session.clear()
    request.session[_ACCOUNT] = account


def close_session(request: Request) -> None:
    request.session.clear()


def session_account(request: Request) -> str:
    """The name of the session's account; 401 without a session or once it is not declared."""
    declared: Mapping[str, SecretStr] = request.app.state.accounts
    name = request.session.get(_ACCOUNT)
    if not isinstance(name, str) or name not in declared:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=NOT_LOGGED_IN)
    return name


def require_session(request: Request) -> None:
    """FastAPI dependency for every route behind the login."""
    session_account(request)
