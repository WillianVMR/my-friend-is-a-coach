from collections.abc import Iterator

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource

from app.main import create_app
from app.settings import Settings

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
