from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

TEST_SESSION_SECRET = "test-session-secret-0123456789-abcdefghijklmnop"

# Shaped like an Argon2id hash; no test in this file's scope verifies against it.
PLACEHOLDER_PASSWORD_HASH = "$argon2id$v=19$m=8,t=1,p=1$c2FsdHNhbHRzYWx0$aGFzaGhhc2hoYXNoaGFzaA"

# Nothing listens on port 1, so a test that touches the database by accident
# fails at once instead of passing against whatever happens to be running.
UNREACHABLE_DATABASE_URL = "postgresql+psycopg://coach:coach@127.0.0.1:1/unreachable"


def make_settings(**overrides: object) -> Settings:
    """Build settings from explicit values only: no environment, no .env file."""
    values: dict[str, object] = {
        "database_url": UNREACHABLE_DATABASE_URL,
        "session_secret": TEST_SESSION_SECRET,
        "password_hash": PLACEHOLDER_PASSWORD_HASH,
        "session_cookie_secure": False,
    }
    values.update(overrides)
    return Settings.model_validate(values)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client
