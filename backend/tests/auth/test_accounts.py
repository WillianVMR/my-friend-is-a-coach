"""The accounts brought into the table, and the session's athlete (step D1 of stage 5, spec 5.6).

Every name, password and athlete here is made up.
"""

from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest
from argon2 import PasswordHasher
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.auth import accounts as accounts_module
from app.auth.accounts import AccountsConflict, bring_in, session_athlete
from app.db.models import Account, Athlete
from app.ingestion.intervals import IntervalsClient
from app.ingestion.sync import reconcile
from app.main import create_app
from tests.conftest import TEST_PASSWORD, TEST_PASSWORD_HASH, make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals

pytestmark = pytest.mark.db

_CHEAP = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
ALICE_PASSWORD = "alice rides up the hill"
ALICE_HASH = _CHEAP.hash(ALICE_PASSWORD)
BRUNO_PASSWORD = "bruno swims in the lake"
BRUNO_HASH = _CHEAP.hash(BRUNO_PASSWORD)

OWNER = {"owner": SecretStr(TEST_PASSWORD_HASH)}
WITH_ALICE = {**OWNER, "alice": SecretStr(ALICE_HASH)}


def brought_in(engine: Engine, declared: dict[str, SecretStr], owner_name: str = "owner") -> None:
    with Session(engine) as session, session.begin():
        bring_in(session, declared, owner_name)


def stored(engine: Engine) -> dict[str, Account]:
    with Session(engine, expire_on_commit=False) as session:
        return {row.name: row for row in session.scalars(select(Account))}


def an_athlete(engine: Engine, number: int = 1) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name=f"Test Athlete {number}", intervals_athlete_id=f"i900{number}")
        session.add(athlete)
    return athlete


def bind(engine: Engine, name: str, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        session.scalars(select(Account).where(Account.name == name)).one().athlete_id = athlete.id


# --- bringing the declared accounts in -----------------------------------------------------


def test_the_declared_accounts_are_made(engine: Engine) -> None:
    brought_in(engine, WITH_ALICE)

    rows = stored(engine)
    assert sorted(rows) == ["alice", "owner"]
    assert rows["owner"].owner is True
    assert rows["alice"].owner is False
    assert rows["owner"].password_hash == TEST_PASSWORD_HASH
    assert rows["alice"].password_hash == ALICE_HASH
    assert rows["alice"].athlete_id is None


def test_bringing_the_same_accounts_in_again_writes_nothing(engine: Engine) -> None:
    brought_in(engine, WITH_ALICE)
    before = {name: row.updated_at for name, row in stored(engine).items()}

    brought_in(engine, WITH_ALICE)

    assert {name: row.updated_at for name, row in stored(engine).items()} == before


def test_a_changed_hash_is_updated(engine: Engine) -> None:
    brought_in(engine, WITH_ALICE)

    brought_in(engine, {**OWNER, "alice": SecretStr(BRUNO_HASH)})

    assert stored(engine)["alice"].password_hash == BRUNO_HASH


def test_an_account_no_longer_declared_is_kept_with_its_athlete(engine: Engine) -> None:
    brought_in(engine, WITH_ALICE)
    athlete = an_athlete(engine)
    bind(engine, "alice", athlete)

    brought_in(engine, OWNER)

    assert stored(engine)["alice"].athlete_id == athlete.id
    with Session(engine) as session:
        assert session.get(Athlete, athlete.id) is not None


def test_a_renamed_owner_keeps_its_row_and_its_athlete(engine: Engine) -> None:
    an_athlete(engine)
    brought_in(engine, OWNER)
    before = stored(engine)["owner"]

    brought_in(engine, {"willian": SecretStr(TEST_PASSWORD_HASH)}, "willian")

    rows = stored(engine)
    assert list(rows) == ["willian"]
    assert rows["willian"].id == before.id
    assert rows["willian"].athlete_id == before.athlete_id is not None


@pytest.mark.parametrize("first", ["no owner yet", "an owner"])
def test_the_owners_name_held_by_another_account_is_a_conflict(engine: Engine, first: str) -> None:
    if first == "an owner":
        brought_in(engine, WITH_ALICE)
    else:
        with Session(engine) as session, session.begin():
            session.add(Account(name="alice", password_hash=ALICE_HASH))

    with pytest.raises(AccountsConflict), Session(engine) as session:
        bring_in(session, {"alice": SecretStr(TEST_PASSWORD_HASH)}, "alice")

    assert stored(engine)["alice"].owner is False


def test_the_owner_is_bound_to_the_only_athlete(engine: Engine) -> None:
    athlete = an_athlete(engine)

    brought_in(engine, WITH_ALICE)

    rows = stored(engine)
    assert rows["owner"].athlete_id == athlete.id
    assert rows["alice"].athlete_id is None


@pytest.mark.parametrize("athletes", [0, 2])
def test_the_owner_is_not_bound_unless_there_is_exactly_one_athlete(
    engine: Engine, athletes: int
) -> None:
    for number in range(athletes):
        an_athlete(engine, number)

    brought_in(engine, OWNER)

    assert stored(engine)["owner"].athlete_id is None


def test_the_owner_is_not_bound_to_an_athlete_another_account_holds(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(Account(name="alice", password_hash=ALICE_HASH))
    athlete = an_athlete(engine)
    bind(engine, "alice", athlete)

    brought_in(engine, WITH_ALICE)

    assert stored(engine)["owner"].athlete_id is None


def test_the_sync_that_makes_the_athlete_binds_the_owner(engine: Engine) -> None:
    brought_in(engine, WITH_ALICE)
    server = FakeIntervals()
    replies: list[Any] = [payloads.ATHLETE, [], []]  # the profile, no activity, no wellness
    for reply in replies:
        server.reply(reply)
    client = IntervalsClient(
        API_KEY, transport=httpx2.MockTransport(server.handle), sleep=server.sleep
    )

    with Session(engine) as session, session.begin():
        reconcile(session, client, None, now=datetime(2026, 11, 22, 15, 0, tzinfo=UTC))

    with Session(engine) as session:
        athlete = session.scalars(select(Athlete)).one()
    rows = stored(engine)
    assert rows["owner"].athlete_id == athlete.id
    assert rows["alice"].athlete_id is None


# --- the session's athlete -----------------------------------------------------------------


def _app(database_url: str, **settings: Any) -> FastAPI:
    app = create_app(make_settings(database_url=database_url, **settings))

    @app.get("/test/athlete")
    def whose(athlete: Athlete | None = Depends(session_athlete)) -> dict[str, str | None]:  # noqa: B008
        return {"athlete": None if athlete is None else athlete.name}

    return app


@pytest.fixture
def app(migrated_database: str) -> FastAPI:
    return _app(migrated_database, accounts=f"alice:{ALICE_HASH};bruno:{BRUNO_HASH}")


def athlete_of(app: FastAPI, login: dict[str, str]) -> str | None:
    with TestClient(app) as client:
        assert client.post("/api/v1/auth/login", json=login).is_success
        response = client.get("/test/athlete")
        assert response.status_code == 200
        answer: str | None = response.json()["athlete"]
        return answer


OWNER_LOGIN = {"password": TEST_PASSWORD}
ALICE_LOGIN = {"name": "alice", "password": ALICE_PASSWORD}
BRUNO_LOGIN = {"name": "bruno", "password": BRUNO_PASSWORD}


def test_without_a_session_the_athlete_is_refused(app: FastAPI) -> None:
    with TestClient(app) as client:
        assert client.get("/test/athlete").status_code == 401


def test_before_any_athlete_the_session_has_none(app: FastAPI, engine: Engine) -> None:
    assert athlete_of(app, OWNER_LOGIN) is None
    assert athlete_of(app, ALICE_LOGIN) is None
    # The first need brought the accounts in.
    assert sorted(stored(engine)) == ["alice", "bruno", "owner"]


def test_the_owner_reads_the_only_athlete_and_the_others_none(app: FastAPI, engine: Engine) -> None:
    an_athlete(engine)

    assert athlete_of(app, OWNER_LOGIN) == "Test Athlete 1"
    assert athlete_of(app, ALICE_LOGIN) is None
    assert stored(engine)["owner"].athlete_id is not None


def test_the_owner_unbound_reads_an_athlete_made_after_the_accounts_came_in(
    app: FastAPI, engine: Engine
) -> None:
    assert athlete_of(app, OWNER_LOGIN) is None
    an_athlete(engine)

    # Made outside a sync, so nothing bound it: read as the only athlete there is.
    assert stored(engine)["owner"].athlete_id is None
    assert athlete_of(app, OWNER_LOGIN) == "Test Athlete 1"


def test_each_account_reads_its_own_athlete(app: FastAPI, engine: Engine) -> None:
    athlete_of(app, OWNER_LOGIN)
    first, second = an_athlete(engine, 1), an_athlete(engine, 2)
    bind(engine, "owner", first)
    bind(engine, "alice", second)

    assert athlete_of(app, OWNER_LOGIN) == "Test Athlete 1"
    assert athlete_of(app, ALICE_LOGIN) == "Test Athlete 2"
    assert athlete_of(app, BRUNO_LOGIN) is None


def test_the_owner_does_not_read_an_athlete_another_account_holds(
    app: FastAPI, engine: Engine
) -> None:
    athlete_of(app, OWNER_LOGIN)
    bind(engine, "alice", an_athlete(engine))

    assert athlete_of(app, OWNER_LOGIN) is None
    assert athlete_of(app, ALICE_LOGIN) == "Test Athlete 1"


def test_a_failed_bringing_in_is_tried_again_by_the_next_request(
    app: FastAPI, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = accounts_module.bring_in
    calls: list[str] = []

    def fails_once(session: Session, declared: Any, owner_name: str) -> None:
        calls.append(owner_name)
        if len(calls) == 1:
            raise AccountsConflict("made up for the test")
        real(session, declared, owner_name)

    monkeypatch.setattr(accounts_module, "bring_in", fails_once)

    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.post("/api/v1/auth/login", json=OWNER_LOGIN).is_success
        assert client.get("/test/athlete").status_code == 500
        assert stored(engine) == {}
        assert client.get("/test/athlete").status_code == 200
        assert client.get("/test/athlete").status_code == 200

    assert len(calls) == 2
    assert sorted(stored(engine)) == ["alice", "bruno", "owner"]


def test_the_login_works_while_the_database_is_unreachable() -> None:
    # The start and the login touch no database (spec 5.4); only the athlete needs it.
    app = _app("postgresql+psycopg://coach:coach@127.0.0.1:1/unreachable")

    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.post("/api/v1/auth/login", json=OWNER_LOGIN).status_code == 204
        assert client.get("/api/v1/auth/me").status_code == 200
        assert client.get("/test/athlete").status_code == 500
