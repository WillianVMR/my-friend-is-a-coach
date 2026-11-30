import inspect

from fastapi.testclient import TestClient

from app.api.health import health


def test_health_answers_ok_without_a_session(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_answers_while_the_database_is_unreachable(client: TestClient) -> None:
    # The `client` fixture points at a database URL where nothing listens.
    # Spec 16: /health must not touch the database, so the frontend can tell
    # "waking up" from "broken". A database ping here would turn this into a 500.
    assert client.get("/health").status_code == 200


def test_health_does_not_need_a_worker_thread() -> None:
    # Database calls run in worker threads. If the database hangs they can all
    # be busy; a coroutine route still answers, a plain function would queue.
    assert inspect.iscoroutinefunction(health)
