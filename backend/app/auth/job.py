"""Who may call a job (spec 5.5).

A scheduled job is not a person and has no session. It sends the job secret
instead, as a bearer token. That secret can start a job and read nothing: no
route behind the login accepts it.
"""

import hmac
import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.client import client_address
from app.settings import Settings

# Refused calls go to the same log as refused logins. What was sent never does.
logger = logging.getLogger("app.auth")

# Also what gives the job routes an Authorize field on the page at /api/docs.
_bearer = HTTPBearer(auto_error=False, description="The job secret, `JOB_SECRET` on the service.")


def require_job_secret(
    request: Request,
    sent: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """FastAPI dependency for every job route."""
    settings: Settings = request.app.state.settings
    client = client_address(request, settings.trusted_proxy_hops)

    if settings.job_secret is None:
        # 403, not 401: nothing the caller could send would be right. The two
        # differ so that a status alone says which side is not set up.
        logger.warning("Job call refused: JOB_SECRET is not set (client=%s)", client)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Jobs are not set up: JOB_SECRET is not set")

    # Compared as bytes, in constant time: a header may hold anything.
    expected = settings.job_secret.get_secret_value().encode()
    if sent is None or not hmac.compare_digest(sent.credentials.encode(), expected):
        logger.warning("Job call refused: the secret is missing or wrong (client=%s)", client)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "The job secret is missing or wrong",
            headers={"WWW-Authenticate": "Bearer"},
        )
