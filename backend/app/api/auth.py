"""Login routes (spec 5.6 and 16). One account, no username."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, SecretStr

from app.auth.passwords import verify_password
from app.auth.rate_limit import LoginRateLimiter
from app.auth.session import close_session, open_session, require_session
from app.settings import Settings

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# Bounds the work an unauthenticated caller can ask of the password hasher.
MAX_PASSWORD_LENGTH = 1024


class LoginRequest(BaseModel):
    password: SecretStr


class SessionStatus(BaseModel):
    authenticated: Literal[True] = True


@router.post(
    "/login",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"description": "Wrong password"},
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
            detail=f"Password must be 1 to {MAX_PASSWORD_LENGTH} characters long",
        )

    client = request.client.host if request.client else "unknown"
    wait_seconds = limiter.attempt(client)
    if wait_seconds is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts",
            headers={"Retry-After": str(wait_seconds)},
        )

    if not verify_password(password, settings.password_hash.get_secret_value()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Wrong password")

    limiter.reset(client)
    open_session(request)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request) -> None:
    close_session(request)


@router.get("/me", dependencies=[Depends(require_session)])
def me() -> SessionStatus:
    return SessionStatus()
