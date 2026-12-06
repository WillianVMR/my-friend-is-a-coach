import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.db.session import get_session
from app.main import create_app
from tests.conftest import make_settings

pytestmark = pytest.mark.db


def test_request_session_runs_queries_on_the_configured_database(
    test_database_url: str,
) -> None:
    app = create_app(make_settings(database_url=test_database_url))

    with TestClient(app):
        sessions = get_session(Request({"type": "http", "app": app}))
        session = next(sessions)

        assert session.execute(text("select current_database()")).scalar_one() == (
            make_url(test_database_url).database
        )

        sessions.close()
