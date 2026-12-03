import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from hypothesis import settings as hypothesis_settings
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.main import create_app
from app.settings import Settings

# The one Hypothesis profile, loaded for every run. Derandomized, so that the
# same examples are drawn on every run and CI cannot fail by chance; no
# database of examples, so nothing is kept between runs; no deadline, since a
# shared machine may be slow. The number of examples keeps the property tests
# to well under a minute.
hypothesis_settings.register_profile(
    "coach", derandomize=True, database=None, deadline=None, max_examples=100
)
hypothesis_settings.load_profile("coach")

TEST_SESSION_SECRET = "test-session-secret-0123456789-abcdefghijklmnop"

TEST_PASSWORD = "correct horse battery staple"
# Hashed with the cheapest Argon2id parameters so the suite stays fast.
TEST_PASSWORD_HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(TEST_PASSWORD)

# Nothing listens on port 1, so a test that touches the database by accident
# fails at once instead of passing against whatever happens to be running.
UNREACHABLE_DATABASE_URL = "postgresql+psycopg://coach:coach@127.0.0.1:1/unreachable"


class _IsolatedSettings(Settings):
    """Settings that take values only from the arguments they are given.

    Plain `Settings` also reads environment variables and the developer's .env,
    whichever way it is built. Tests must not: that file holds real secrets.
    """

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def make_settings(**overrides: object) -> Settings:
    """Build settings from explicit values only: no environment, no .env file."""
    values: dict[str, object] = {
        "database_url": UNREACHABLE_DATABASE_URL,
        "session_secret": TEST_SESSION_SECRET,
        "password_hash": TEST_PASSWORD_HASH,
        "session_cookie_secure": False,
    }
    values.update(overrides)
    return _IsolatedSettings.model_validate(values)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


# --- a real PostgreSQL, for tests marked `db` -------------------------------------------
#
# The server comes from `docker compose up -d db` locally and from a service
# container in CI. Set TEST_DATABASE_URL to use another one.

BACKEND_DIR = Path(__file__).resolve().parents[1]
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
