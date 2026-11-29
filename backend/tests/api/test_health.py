from fastapi.testclient import TestClient


def test_health_answers_ok_without_a_session(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_answers_while_the_database_is_unreachable(client: TestClient) -> None:
    # The `client` fixture points at a database URL where nothing listens.
    # Spec 16: /health must not touch the database, so the frontend can tell
    # "waking up" from "broken". A database ping here would turn this into a 500.
    assert client.get("/health").status_code == 200
