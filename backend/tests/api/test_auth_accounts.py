"""Several accounts (step D1 of stage 5, spec 5.6). Every name and password is made up.

The login and the session work from the accounts declared in the settings and touch
no database: these tests run on the unreachable one.
"""

import base64
import json
from collections.abc import Iterator

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from itsdangerous import TimestampSigner  # Starlette's signer of the session cookie

from app.api import auth as auth_routes
from app.main import create_app
from tests.conftest import TEST_PASSWORD, TEST_SESSION_SECRET, make_settings

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"

_CHEAP = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
ALICE_PASSWORD = "alice rides up the hill"
BRUNO_PASSWORD = "bruno swims in the lake"
ALICE_HASH = _CHEAP.hash(ALICE_PASSWORD)
BRUNO_HASH = _CHEAP.hash(BRUNO_PASSWORD)
TWO_ACCOUNTS = f"alice:{ALICE_HASH}; bruno:{BRUNO_HASH}"


def client_for(**overrides: object) -> TestClient:
    return TestClient(create_app(make_settings(**overrides)))


@pytest.fixture
def client() -> Iterator[TestClient]:
    with client_for(accounts=TWO_ACCOUNTS) as client:
        yield client


def test_a_login_without_a_name_opens_the_owners_account(client: TestClient) -> None:
    assert client.post(LOGIN, json={"password": TEST_PASSWORD}).status_code == 204

    assert client.get(ME).json() == {"authenticated": True, "name": "owner"}


def test_the_owner_may_give_its_name_too(client: TestClient) -> None:
    assert client.post(LOGIN, json={"name": "owner", "password": TEST_PASSWORD}).status_code == 204

    assert client.get(ME).json()["name"] == "owner"


def test_owner_name_names_the_owners_account() -> None:
    with client_for(owner_name="willian") as client:
        assert client.post(LOGIN, json={"password": TEST_PASSWORD}).status_code == 204
        assert client.get(ME).json()["name"] == "willian"


def test_two_accounts_log_in_and_each_session_names_its_own(client: TestClient) -> None:
    with client_for(accounts=TWO_ACCOUNTS) as other:
        assert client.post(LOGIN, json={"name": "alice", "password": ALICE_PASSWORD}).is_success
        assert other.post(LOGIN, json={"name": "bruno", "password": BRUNO_PASSWORD}).is_success

        assert client.get(ME).json()["name"] == "alice"
        assert other.get(ME).json()["name"] == "bruno"


def test_one_accounts_password_does_not_open_another(client: TestClient) -> None:
    response = client.post(LOGIN, json={"name": "alice", "password": BRUNO_PASSWORD})

    assert response.status_code == 401
    assert client.get(ME).status_code == 401


def test_the_owners_password_does_not_open_another_account(client: TestClient) -> None:
    assert client.post(LOGIN, json={"name": "alice", "password": TEST_PASSWORD}).status_code == 401


def test_a_wrong_name_and_a_wrong_password_answer_alike(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified: list[str] = []
    real = auth_routes.verify_password

    def counted(password: str, encoded: str) -> bool:
        verified.append(encoded)
        return real(password, encoded)

    monkeypatch.setattr(auth_routes, "verify_password", counted)

    wrong_name = client.post(LOGIN, json={"name": "nobody", "password": ALICE_PASSWORD})
    wrong_password = client.post(LOGIN, json={"name": "alice", "password": "not the password"})

    assert wrong_name.status_code == wrong_password.status_code == 401
    assert wrong_name.json() == wrong_password.json()
    assert "set-cookie" not in wrong_name.headers
    # One verification each, so they take alike as long.
    assert len(verified) == 2


def test_a_wrong_name_is_refused_even_with_the_owners_password(client: TestClient) -> None:
    # An unknown name is checked against the owner's hash and refused whatever it gave.
    assert client.post(LOGIN, json={"name": "nobody", "password": TEST_PASSWORD}).status_code == 401
    assert client.get(ME).status_code == 401


def test_a_wrong_name_uses_up_an_attempt_like_a_wrong_password(client: TestClient) -> None:
    for _ in range(5):
        assert client.post(LOGIN, json={"name": "nobody", "password": "x"}).status_code == 401

    # The limit is by address, whichever account is asked.
    assert client.post(LOGIN, json={"name": "alice", "password": ALICE_PASSWORD}).status_code == 429


@pytest.mark.parametrize("name", ["", "x" * 65])
def test_a_name_out_of_bounds_is_422(client: TestClient, name: str) -> None:
    assert client.post(LOGIN, json={"name": name, "password": "x"}).status_code == 422


def test_an_account_removed_from_the_settings_is_logged_out() -> None:
    with client_for(accounts=TWO_ACCOUNTS) as before:
        assert before.post(LOGIN, json={"name": "alice", "password": ALICE_PASSWORD}).is_success
        cookie = before.cookies["session"]

    with client_for(accounts=f"bruno:{BRUNO_HASH}") as after:
        after.cookies.set("session", cookie)
        assert after.get(ME).status_code == 401
        assert after.post(
            LOGIN, json={"name": "alice", "password": ALICE_PASSWORD}
        ).status_code == (401)


def test_a_renamed_owner_is_logged_out() -> None:
    with client_for() as before:
        assert before.post(LOGIN, json={"password": TEST_PASSWORD}).is_success
        cookie = before.cookies["session"]

    with client_for(owner_name="willian") as after:
        after.cookies.set("session", cookie)
        assert after.get(ME).status_code == 401


def test_a_session_from_before_accounts_is_refused() -> None:
    # A cookie signed with the same secret that names no account, as the session
    # of the one password did.
    with client_for() as client:
        client.cookies.set("session", signed({"authenticated": True}))
        assert client.get(ME).status_code == 401
        # The same cookie made by hand, naming the owner's account, is let in.
        client.cookies.set("session", signed({"account": "owner"}))
        assert client.get(ME).status_code == 200


def signed(content: dict[str, object]) -> str:
    """A session cookie as Starlette's SessionMiddleware writes one."""
    data = base64.b64encode(json.dumps(content).encode())
    return TimestampSigner(TEST_SESSION_SECRET).sign(data).decode()
