"""Two accounts for a test: the owner's and a second, each with an athlete of its own.

Every route behind the login works for the athlete of its session and for no other
(spec 5.6, step D1 of stage 5). A test of a route says so in a few lines, with the
fixture `two`:

    pytestmark = pytest.mark.db

    def test_each_account_has_its_own_goals(two: TwoAccounts) -> None:
        made = two.owner.post(GOALS, json=A_RACE).json()

        assert two.second.get(GOALS).json()["in_force"] == []
        assert two.second.delete(f"{GOALS}/{made['id']}").status_code == 404
        assert two.owner.get(GOALS).json() == made

`two` is the application on the test's database with both accounts declared:

- `two.owner` and `two.second`: a client logged in as each;
- `two.owner_id` and `two.second_id`: the ids of their athletes, both in Sao Paulo;
- `two.engine`: the test's database, to store what no route makes;
- `two.app`: the application, to set its clock or its Intervals.icu client on
  `two.app.state`, as any test does.

For settings of its own (a job's secret, writes allowed, an API key) a test asks for
`make_two` and calls it once: `two = make_two(job_secret=...)`.

A test file that already has an athlete and a client of its own needs neither: once
its athlete is stored, `second_athlete(engine, athlete_id)` binds the owner's account
to that athlete and answers the id of a second one, bound to the second account. Its
application then takes `accounts=SECOND_ACCOUNT` among its settings, and
`logged_in(app, second=True)` answers the second account's client. With both athletes
stored, `owner_athlete` still finds the owner's.

`whose(engine)` is the id of the only athlete there is, or None: what the tests with
one athlete hand to what works for an athlete.

The locks are an athlete's own (`app.db.locks`). To stand for work that is running,
hold one on a connection of the test's:

    with engine.connect() as other:
        wait_for_lock(other, "intervals-sync", athlete_id)

Everything here is made up.
"""

import uuid
from dataclasses import dataclass

from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.auth.accounts import bring_in
from app.db.models import Account, Athlete
from tests.conftest import TEST_PASSWORD, TEST_PASSWORD_HASH

OWNER = "owner"
SECOND = "second"
SECOND_PASSWORD = "a made-up password of the second account"
_SECOND_HASH = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(SECOND_PASSWORD)

# The setting `accounts` that declares the second account beside the owner's.
SECOND_ACCOUNT = f"{SECOND}:{_SECOND_HASH}"

_LOGIN = "/api/v1/auth/login"


@dataclass(frozen=True)
class TwoAccounts:
    """The application with two accounts, each with its athlete and a client logged in."""

    app: FastAPI
    engine: Engine
    owner: TestClient
    second: TestClient
    owner_id: uuid.UUID
    second_id: uuid.UUID


def an_athlete(engine: Engine, name: str) -> uuid.UUID:
    """The id of a new athlete, bound to no account and with no Intervals.icu id."""
    with Session(engine) as session, session.begin():
        athlete = Athlete(name=name, timezone="America/Sao_Paulo")
        session.add(athlete)
        session.flush()
        return athlete.id


def second_athlete(engine: Engine, owner_id: uuid.UUID) -> uuid.UUID:
    """Bind the owner's account to `owner_id`; the id of a second athlete, bound to the second."""
    second_id = an_athlete(engine, "Second Test Athlete")
    declared = {OWNER: SecretStr(TEST_PASSWORD_HASH), SECOND: SecretStr(_SECOND_HASH)}
    with Session(engine) as session, session.begin():
        bring_in(session, declared, OWNER)
        rows = {row.name: row for row in session.scalars(select(Account))}
        rows[OWNER].athlete_id = owner_id
        rows[SECOND].athlete_id = second_id
    return second_id


def logged_in(app: FastAPI, *, second: bool = False) -> TestClient:
    """A client of `app` logged in as the owner, or as the second account."""
    client = TestClient(app)
    login = {"name": SECOND, "password": SECOND_PASSWORD} if second else {"password": TEST_PASSWORD}
    assert client.post(_LOGIN, json=login).is_success
    return client


def two_accounts(app: FastAPI, engine: Engine) -> TwoAccounts:
    """Both accounts of an application made with `accounts=SECOND_ACCOUNT`, on an empty database."""
    owner_id = an_athlete(engine, "Test Athlete")
    return TwoAccounts(
        app=app,
        engine=engine,
        owner=logged_in(app),
        second=logged_in(app, second=True),
        owner_id=owner_id,
        second_id=second_athlete(engine, owner_id),
    )


def whose(database: Engine | Session) -> uuid.UUID | None:
    """The id of the only athlete there is, or None before there is one."""
    if isinstance(database, Session):
        return database.scalars(select(Athlete.id)).one_or_none()
    with Session(database) as session:
        return session.scalars(select(Athlete.id)).one_or_none()
