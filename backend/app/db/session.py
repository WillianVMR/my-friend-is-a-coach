"""Engine and per-request database sessions."""

from collections.abc import Generator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.settings import Settings


def create_db_engine(settings: Settings) -> Engine:
    """Build the engine. No connection is opened until the first query.

    `pool_pre_ping` replaces connections the server dropped while idle, which
    is routine on a database that scales to zero (spec 5.4).
    """
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        connect_args={"connect_timeout": settings.database_connect_timeout_seconds},
    )


def get_session(request: Request) -> Generator[Session]:
    """FastAPI dependency: one session per request, closed afterwards."""
    engine: Engine = request.app.state.engine
    with Session(engine) as session:
        yield session
