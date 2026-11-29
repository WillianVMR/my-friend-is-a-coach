"""Fixtures for tests that need a real PostgreSQL.

The server comes from `docker compose up -d db` locally and from a service
container in CI. Set TEST_DATABASE_URL to use another one.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from tests.conftest import make_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://coach:coach@localhost:5433/coach_test"


def alembic_config(database_url: str) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Drop and recreate the test database once per run; return its URL."""
    raw = os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
    url = make_url(make_settings(database_url=raw).database_url.get_secret_value())
    name = url.database or ""
    if not name.endswith("_test") or not name.replace("_", "").isalnum():
        raise RuntimeError(
            "TEST_DATABASE_URL must name a database ending in _test: "
            "the test run drops and recreates it."
        )

    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()

    return url.render_as_string(hide_password=False)


@pytest.fixture
def migrated_database(test_database_url: str) -> Iterator[str]:
    """An empty schema migrated to head, wiped again after the test."""
    _reset_schema(test_database_url)
    command.upgrade(alembic_config(test_database_url), "head")
    yield test_database_url
    _reset_schema(test_database_url)


@pytest.fixture
def engine(migrated_database: str) -> Iterator[Engine]:
    engine = create_engine(migrated_database)
    yield engine
    engine.dispose()


def _reset_schema(database_url: str) -> None:
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()
