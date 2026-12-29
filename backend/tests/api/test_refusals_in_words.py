"""Refusals of the real application, with its own catalogs, in the language asked for.

Everything here is made up.
"""

from collections.abc import Callable, Iterator

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.api.athlete import NO_ATHLETE
from app.api.auth import MAX_NAME_LENGTH, MAX_PASSWORD_LENGTH
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion.fake import API_KEY, FakeIntervals

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
PROFILE = "/api/v1/athlete"
AT_INTERVALS = "/api/v1/athlete/thresholds/intervals"
SYNC_JOB = "/api/internal/jobs/sync"

JOB_SECRET = "a-job-secret-made-up-for-the-tests-0123456789"

# What a request says of its language, and the language it is answered in.
ASKED = [(None, "en"), ("en", "en"), ("pt-BR,pt;q=0.9", "pt"), ("es", "es")]


def asking(header: str | None) -> dict[str, str]:
    return {} if header is None else {"Accept-Language": header}


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def make_client(
    migrated_database: str, server: FakeIntervals
) -> Iterator[Callable[..., TestClient]]:
    """The application on an empty database, before a stand-in for Intervals.icu."""
    clients: list[TestClient] = []

    def make(**settings: object) -> TestClient:
        app = create_app(make_settings(database_url=migrated_database, **settings))
        app.state.intervals_client_factory = lambda key: IntervalsClient(
            key.get_secret_value(),
            transport=httpx2.MockTransport(server.handle),
            sleep=server.sleep,
        )
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def api(make_client: Callable[..., TestClient]) -> TestClient:
    """The owner logged in, with a key and no athlete yet."""
    client = make_client(intervals_api_key=API_KEY)
    assert client.post(LOGIN, json={"password": TEST_PASSWORD}).is_success
    return client


# --- the login ---------------------------------------------------------------------------------


@pytest.mark.parametrize(("header", "language"), ASKED)
def test_no_session_is_said_in_the_language_asked_for(
    client: TestClient, header: str | None, language: str
) -> None:
    response = client.get(ME, headers=asking(header))

    said = {"en": "Not logged in", "pt": "Entre na sua conta", "es": "Inicia sesión"}
    assert response.status_code == 401
    assert response.json() == {"detail": said[language]}


def test_a_wrong_password_is_said_in_spanish(client: TestClient) -> None:
    response = client.post(LOGIN, json={"password": "not the password"}, headers=asking("es"))

    assert response.status_code == 401
    assert response.json() == {"detail": "Contraseña incorrecta"}


@pytest.mark.parametrize(
    ("body", "said"),
    [
        (
            {"password": "x" * (MAX_PASSWORD_LENGTH + 1)},
            {
                "en": "Password must be 1 to 1024 characters long",
                "pt": "A senha deve ter de 1 a 1024 caracteres",
                "es": "La contraseña debe tener de 1 a 1024 caracteres",
            },
        ),
        (
            {"password": TEST_PASSWORD, "name": "x" * (MAX_NAME_LENGTH + 1)},
            {
                "en": "Name must be 1 to 64 characters long",
                "pt": "O nome deve ter de 1 a 64 caracteres",
                "es": "El nombre debe tener de 1 a 64 caracteres",
            },
        ),
    ],
    ids=["password", "name"],
)
@pytest.mark.parametrize("language", ["en", "pt", "es"])
def test_a_length_is_said_with_its_number(
    client: TestClient, body: dict[str, str], said: dict[str, str], language: str
) -> None:
    response = client.post(LOGIN, json=body, headers=asking(language))

    assert response.status_code == 422
    assert response.json() == {"detail": said[language]}


# --- behind the login --------------------------------------------------------------------------


@pytest.mark.db
@pytest.mark.parametrize(("header", "language"), ASKED)
def test_no_athlete_is_said_in_the_language_asked_for(
    api: TestClient, header: str | None, language: str
) -> None:
    response = api.put(
        PROFILE,
        json={
            "sports": ["run"],
            "hr_weighting": None,
            "hot_from_c": None,
            "altitude_from_m": None,
        },
        headers=asking(header),
    )

    said = {
        "en": NO_ATHLETE,
        "pt": "Ainda não há atleta. Sincronize primeiro com o Intervals.icu",
        "es": "Aún no hay atleta. Sincroniza primero con Intervals.icu",
    }
    assert response.status_code == 409
    assert response.json() == {"detail": said[language]}


@pytest.mark.db
def test_the_rate_limit_keeps_its_wait_and_its_start(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "370"})

    response = api.get(AT_INTERVALS, headers=asking("pt"))

    assert response.status_code == 503
    assert response.headers["retry-after"] == "370"
    assert response.json() == {"detail": "Intervals.icu: limite de solicitações atingido"}


# --- a job --------------------------------------------------------------------------------------


@pytest.mark.db
def test_a_job_that_is_refused_says_nothing_in_any_language(
    make_client: Callable[..., TestClient],
) -> None:
    """No key is set: a refusal the catalogs know, which a route would word."""
    unconnected = make_client(job_secret=JOB_SECRET)

    response = unconnected.post(
        SYNC_JOB, headers={"Authorization": f"Bearer {JOB_SECRET}", **asking("pt")}
    )

    assert response.status_code == 409
    assert response.content == b""
