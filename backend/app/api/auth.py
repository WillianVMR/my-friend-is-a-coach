"""Login routes (spec 5.6 and 16).

A login without a name opens the owner's account; with one, that account's. A
wrong name and a wrong password answer alike and take as long: one password is
verified either way.
"""

import logging
from collections.abc import Mapping
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, SecretStr

from app.auth.client import client_address
from app.auth.passwords import verify_password
from app.auth.rate_limit import LoginRateLimiter
from app.auth.session import close_session, open_session, session_account
from app.settings import Settings

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# Refused logins are worth a line in the host's log. Passwords never are.
logger = logging.getLogger("app.auth")

# Bounds the work an unauthenticated caller can ask of the password hasher.
MAX_PASSWORD_LENGTH = 1024

_LOGGED_HEADER_LENGTH = 200


# Longer than any account's name: a longer one is simply not an account.
MAX_NAME_LENGTH = 64

# The fixed sentences of a login refused.
WRONG_LOGIN = "Wrong password"
TOO_MANY_ATTEMPTS = "Too many login attempts"
PASSWORD_LENGTH = f"Password must be 1 to {MAX_PASSWORD_LENGTH} characters long"
NAME_LENGTH = f"Name must be 1 to {MAX_NAME_LENGTH} characters long"


class LoginRequest(BaseModel):
    password: SecretStr
    # The account's name; none means the owner's.
    name: str | None = None


class SessionStatus(BaseModel):
    authenticated: Literal[True] = True
    # The name of the session's account.
    name: str


@router.post(
    "/login",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"description": "Wrong name or password"},
        429: {"description": "Too many attempts; see the Retry-After header"},
    },
)
def login(body: LoginRequest, request: Request) -> None:
    settings: Settings = request.app.state.settings
    limiter: LoginRateLimiter = request.app.state.login_rate_limiter

    # Checked here rather than on the model so that the 422 does not echo the
    # submitted password back, which FastAPI's validation errors would.
    password = body.password.get_secret_value()
    if not 1 <= len(password) <= MAX_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=PASSWORD_LENGTH,
        )
    if body.name is not None and not 1 <= len(body.name) <= MAX_NAME_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=NAME_LENGTH,
        )

    client = client_address(request, settings.trusted_proxy_hops)
    wait_seconds = limiter.attempt(client)
    if wait_seconds is not None:
        logger.warning(
            "Login refused: too many attempts (client=%s forwarded_for=%s retry_after=%ss)",
            client,
            _forwarded_for(request),
            wait_seconds,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=TOO_MANY_ATTEMPTS,
            headers={"Retry-After": str(wait_seconds)},
        )

    declared: Mapping[str, SecretStr] = request.app.state.accounts
    name = settings.owner_name if body.name is None else body.name
    known = declared.get(name)
    # An unknown name is checked against the owner's hash, so it costs one
    # verification like any other attempt, and then refused whatever it gave.
    encoded = (known or settings.password_hash).get_secret_value()
    if not verify_password(password, encoded) or known is None:
        # The name is not logged: a mistyped one may be a password.
        logger.warning(
            "Login failed: wrong password (client=%s forwarded_for=%s)",
            client,
            _forwarded_for(request),
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=WRONG_LOGIN)

    limiter.reset(client)
    open_session(request, name)


def _forwarded_for(request: Request) -> str:
    """The raw X-Forwarded-For chain, made safe to put on one log line.

    Logged next to the resolved client so that TRUSTED_PROXY_HOPS can be checked
    against what the host's proxies really send.
    """
    raw = ", ".join(request.headers.getlist("x-forwarded-for"))
    return repr(raw[:_LOGGED_HEADER_LENGTH])


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request) -> None:
    close_session(request)


@router.get("/me")
def me(name: str = Depends(session_account)) -> SessionStatus:
    return SessionStatus(name=name)
