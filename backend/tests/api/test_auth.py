import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.auth.rate_limit import LoginRateLimiter
from app.main import create_app
from tests.auth.test_rate_limit import FakeClock
from tests.conftest import TEST_PASSWORD, make_settings

LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"


def login(client: TestClient, password: str = TEST_PASSWORD) -> int:
    status: int = client.post(LOGIN, json={"password": password}).status_code
    return status


@pytest.fixture
def clock(client: TestClient) -> FakeClock:
    """Put the app's login limiter on a clock the test controls."""
    clock = FakeClock()
    client.app.state.login_rate_limiter = LoginRateLimiter(  # type: ignore[attr-defined]
        max_attempts=5, window_seconds=900, clock=clock
    )
    return clock


@pytest.fixture
def secure_client() -> Iterator[TestClient]:
    app = create_app(make_settings(session_cookie_secure=True))
    with TestClient(app, base_url="https://testserver") as client:
        yield client


# --- session ------------------------------------------------------------------


def test_me_without_a_session_is_401(client: TestClient) -> None:
    assert client.get(ME).status_code == 401


def test_login_with_the_right_password_opens_a_session(client: TestClient) -> None:
    response = client.post(LOGIN, json={"password": TEST_PASSWORD})

    assert response.status_code == 204
    me = client.get(ME)
    assert me.status_code == 200
    assert me.json() == {"authenticated": True, "name": "owner"}


def test_login_with_the_wrong_password_is_401_and_opens_no_session(client: TestClient) -> None:
    response = client.post(LOGIN, json={"password": "not the password"})

    assert response.status_code == 401
    assert "set-cookie" not in response.headers
    assert client.get(ME).status_code == 401


def test_logout_ends_the_session(client: TestClient) -> None:
    login(client)

    assert client.post(LOGOUT).status_code == 204

    assert client.get(ME).status_code == 401


def test_logout_without_a_session_is_harmless(client: TestClient) -> None:
    assert client.post(LOGOUT).status_code == 204


def test_tampered_session_cookie_is_ignored(client: TestClient) -> None:
    login(client)
    signed = client.cookies["session"]
    client.cookies.clear()
    client.cookies.set("session", "x" + signed[1:])

    assert client.get(ME).status_code == 401


def test_cookie_signed_with_another_key_is_ignored(client: TestClient) -> None:
    login(client)
    cookie = client.cookies["session"]

    other_app = create_app(make_settings(session_secret="another-secret-" + "z" * 32))
    with TestClient(other_app) as other_client:
        other_client.cookies.set("session", cookie)

        assert other_client.get(ME).status_code == 401


# --- cookie attributes (spec 5.6) -----------------------------------------------


def test_session_cookie_is_http_only_same_site_lax_and_lasts_30_days(
    client: TestClient,
) -> None:
    response = client.post(LOGIN, json={"password": TEST_PASSWORD})

    attributes = [part.strip().lower() for part in response.headers["set-cookie"].split(";")]
    assert attributes[0].startswith("session=")
    assert "httponly" in attributes
    assert "samesite=lax" in attributes
    assert "path=/" in attributes
    assert f"max-age={30 * 24 * 60 * 60}" in attributes


def test_session_cookie_is_secure_by_default(secure_client: TestClient) -> None:
    response = secure_client.post(LOGIN, json={"password": TEST_PASSWORD})

    assert "secure" in [p.strip().lower() for p in response.headers["set-cookie"].split(";")]


def test_session_cookie_is_not_secure_when_switched_off_for_local_http(
    client: TestClient,
) -> None:
    response = client.post(LOGIN, json={"password": TEST_PASSWORD})

    assert "secure" not in [p.strip().lower() for p in response.headers["set-cookie"].split(";")]


# --- request validation -----------------------------------------------------------


@pytest.mark.parametrize("body", [{}, {"password": ""}, {"password": "x" * 1025}])
def test_malformed_login_body_is_422(client: TestClient, body: dict[str, str]) -> None:
    assert client.post(LOGIN, json=body).status_code == 422


def test_rejected_password_is_not_echoed_back(client: TestClient) -> None:
    response = client.post(LOGIN, json={"password": "x" * 1025})

    assert "xxxxx" not in response.text


# --- rate limit (spec 5.6) ----------------------------------------------------------


def test_sixth_attempt_in_15_minutes_is_429_with_retry_after(
    client: TestClient, clock: FakeClock
) -> None:
    for _ in range(5):
        assert login(client, "wrong") == 401
        clock.advance(60)

    response = client.post(LOGIN, json={"password": "wrong"})

    assert response.status_code == 429
    # First attempt was 300 s ago and leaves the 900 s window in 600 s.
    assert response.headers["retry-after"] == "600"


def test_right_password_is_refused_too_while_rate_limited(
    client: TestClient, clock: FakeClock
) -> None:
    for _ in range(5):
        login(client, "wrong")

    assert login(client) == 429
    assert client.get(ME).status_code == 401


def test_login_works_again_once_the_window_has_passed(client: TestClient, clock: FakeClock) -> None:
    for _ in range(5):
        login(client, "wrong")
    assert login(client) == 429

    clock.advance(900)

    assert login(client) == 204


def test_successful_login_clears_the_attempt_count(client: TestClient, clock: FakeClock) -> None:
    for _ in range(4):
        login(client, "wrong")
    assert login(client) == 204

    statuses = [login(client, "wrong") for _ in range(5)]

    assert statuses == [401] * 5


def test_malformed_bodies_do_not_use_up_attempts(client: TestClient, clock: FakeClock) -> None:
    for _ in range(10):
        client.post(LOGIN, json={})

    assert login(client) == 204


# --- behind a reverse proxy (spec 5.6) ------------------------------------------------


@pytest.fixture
def proxied_client() -> Iterator[TestClient]:
    """The app as deployed: one trusted proxy in front, which appends the caller."""
    with TestClient(create_app(make_settings(trusted_proxy_hops=1))) as client:
        yield client


def login_via_proxy(client: TestClient, forwarded_for: str, password: str = "wrong") -> int:
    status: int = client.post(
        LOGIN, json={"password": password}, headers={"X-Forwarded-For": forwarded_for}
    ).status_code
    return status


def test_behind_a_proxy_each_caller_has_its_own_attempts(proxied_client: TestClient) -> None:
    for _ in range(5):
        assert login_via_proxy(proxied_client, "203.0.113.7") == 401
    assert login_via_proxy(proxied_client, "203.0.113.7") == 429

    # Someone else locking themselves out must not lock the athlete out.
    assert login_via_proxy(proxied_client, "198.51.100.4", TEST_PASSWORD) == 204


def test_behind_a_proxy_a_made_up_forwarded_address_does_not_dodge_the_limit(
    proxied_client: TestClient,
) -> None:
    # The caller sends its own X-Forwarded-For; the proxy appends the real address.
    for attempt in range(5):
        assert login_via_proxy(proxied_client, f"10.9.8.{attempt}, 203.0.113.7") == 401

    assert login_via_proxy(proxied_client, "10.9.8.99, 203.0.113.7") == 429


def test_without_a_trusted_proxy_the_forwarded_header_is_ignored(client: TestClient) -> None:
    for attempt in range(5):
        assert login_via_proxy(client, f"10.9.8.{attempt}") == 401

    assert login_via_proxy(client, "10.9.8.99") == 429


# --- security log ---------------------------------------------------------------------


def test_failed_login_is_logged_with_the_caller_but_never_the_password(
    proxied_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="app.auth"):
        login_via_proxy(proxied_client, "6.6.6.6, 203.0.113.7", "s3cret-guess")

    (record,) = caplog.records
    message = record.getMessage()
    assert "wrong password" in message
    assert "client=203.0.113.7" in message
    # The raw header is there too: it is how the proxy chain length is checked.
    assert "6.6.6.6, 203.0.113.7" in message
    assert "s3cret-guess" not in message


def test_rate_limited_attempt_is_logged(
    proxied_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    for _ in range(5):
        login_via_proxy(proxied_client, "203.0.113.7")
    caplog.clear()

    with caplog.at_level(logging.WARNING, logger="app.auth"):
        login_via_proxy(proxied_client, "203.0.113.7")

    (record,) = caplog.records
    assert "too many attempts" in record.getMessage()
    assert "client=203.0.113.7" in record.getMessage()


def test_forwarded_header_cannot_forge_log_lines(
    proxied_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="app.auth"):
        login_via_proxy(proxied_client, "x" * 500 + ", 203.0.113.7")

    message = caplog.records[0].getMessage()
    assert "\n" not in message
    assert len(message) < 400


def test_successful_login_is_not_logged_as_a_warning(
    proxied_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="app.auth"):
        assert login_via_proxy(proxied_client, "203.0.113.7", TEST_PASSWORD) == 204

    assert caplog.records == []
