"""A database that accepts the connection and then says nothing.

No PostgreSQL needed: the "database" here is a socket that never answers.
"""

import socket
import time
from collections.abc import Iterator

import pytest
from sqlalchemy.exc import OperationalError

from app.db.session import create_db_engine
from tests.conftest import make_settings


@pytest.fixture
def silent_server() -> Iterator[int]:
    """Listen on a local port, accept connections and never reply."""
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        yield server.getsockname()[1]


def test_connecting_gives_up_after_the_timeout_instead_of_hanging(silent_server: int) -> None:
    # Without a timeout the production container would hang at start-up, and
    # request threads would hang one by one, whenever the database stalls.
    settings = make_settings(
        database_url=f"postgresql://coach:coach@127.0.0.1:{silent_server}/coach",
        database_connect_timeout_seconds=2,
    )
    engine = create_db_engine(settings)

    started = time.monotonic()
    with pytest.raises(OperationalError, match="timeout"):
        engine.connect()

    assert time.monotonic() - started < 6
    engine.dispose()
