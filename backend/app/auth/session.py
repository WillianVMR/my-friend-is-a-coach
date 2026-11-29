"""The login session, kept in a signed cookie (spec 5.6).

Starlette's SessionMiddleware signs the cookie with SESSION_SECRET. Changing
that secret ends every session.
"""

from fastapi import HTTPException, Request, status

_FLAG = "authenticated"


def open_session(request: Request) -> None:
    request.session.clear()
    request.session[_FLAG] = True


def close_session(request: Request) -> None:
    request.session.clear()


def require_session(request: Request) -> None:
    """FastAPI dependency for every route behind the login."""
    if request.session.get(_FLAG) is not True:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not logged in")
