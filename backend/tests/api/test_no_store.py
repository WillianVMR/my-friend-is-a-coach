"""Answers of the API are never kept by a browser or a proxy.

They hold health data (spec 5.6), and a kept `/health` would say "awake"
about a service that has gone to sleep (spec 5.4).
"""

from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD


def test_an_api_answer_is_not_to_be_stored(client: TestClient) -> None:
    assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


def test_a_refusal_is_not_to_be_stored_either(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"


def test_the_health_answer_is_not_to_be_stored(client: TestClient) -> None:
    assert client.get("/health").headers["cache-control"] == "no-store"
