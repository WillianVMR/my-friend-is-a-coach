"""The application and the made-up rows the coach's tools are read on (`world`)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.main import create_app
from app.methodology.loader import Installed
from tests.chat.tools.world import NOW, Rows, the_rows
from tests.conftest import TEST_PASSWORD, make_settings
from tests.planner import reference


@pytest.fixture
def installed() -> Installed:
    return Installed([reference.polarized()])


@pytest.fixture
def api(migrated_database: str, installed: Installed) -> Iterator[TestClient]:
    """The application on the same database, logged in, at `NOW`, with the Polarized file."""
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: NOW
    app.state.methodologies = installed
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        yield client


@pytest.fixture
def rows(engine: Engine) -> Rows:
    return the_rows(engine)
