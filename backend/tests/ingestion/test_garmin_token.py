"""A day's Garmin token, kept sealed for the account (spec 6 and 7.8).

Every token, secret and account here is made up, and nothing reaches Garmin.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.db.models import Account
from app.ingestion.garmin import Token
from app.ingestion.garmin_token import drop, keep, kept

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
SECRET = SecretStr("a-credentials-key-made-up-for-the-tests-0123456789")
OTHER_SECRET = SecretStr("another-credentials-key-made-up-for-the-tests-012")
VALUE = "made.up.token"
TOKEN = Token(SecretStr(VALUE), NOW + timedelta(hours=24))


def an_account(engine: Engine, name: str) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        account = Account(name=name, password_hash="made-up", owner=name == "owner")
        session.add(account)
        session.flush()
        return account.id


@pytest.fixture
def account_id(engine: Engine) -> uuid.UUID:
    return an_account(engine, "owner")


def store(
    engine: Engine,
    account_id: uuid.UUID,
    token: Token = TOKEN,
    *,
    secret: SecretStr | None = SECRET,
    now: datetime = NOW,
) -> None:
    with Session(engine) as session, session.begin():
        keep(session, secret, account_id, token, now=now)


def found(
    engine: Engine,
    account_id: uuid.UUID,
    *,
    secret: SecretStr | None = SECRET,
    now: datetime = NOW,
) -> Token | None:
    with Session(engine) as session:
        return kept(session, secret, account_id, now=now)


def rows(engine: Engine) -> list[tuple[uuid.UUID, bytes, datetime, datetime]]:
    with engine.connect() as connection:
        stored = connection.execute(
            text("select account_id, token_sealed, expires_at, set_at from garmin_connection")
        )
        return [(row[0], row[1], row[2], row[3]) for row in stored]


def test_a_token_is_kept_with_its_end_and_never_in_the_open(
    engine: Engine, account_id: uuid.UUID
) -> None:
    store(engine, account_id)

    assert found(engine, account_id) == TOKEN
    ((owner, sealed, expires_at, set_at),) = rows(engine)
    assert (owner, expires_at, set_at) == (account_id, TOKEN.expires_at, NOW)
    assert VALUE.encode() not in sealed


def test_a_token_is_used_only_with_more_than_an_hour_left(
    engine: Engine, account_id: uuid.UUID
) -> None:
    store(engine, account_id)

    def with_left(left: timedelta) -> Token | None:
        return found(engine, account_id, now=TOKEN.expires_at - left)

    assert with_left(timedelta(minutes=61)) == TOKEN
    assert with_left(timedelta(minutes=60)) is None
    assert with_left(timedelta(minutes=-1)) is None


def test_a_token_that_is_not_there_or_does_not_open_is_none(
    engine: Engine, account_id: uuid.UUID
) -> None:
    assert found(engine, account_id) is None

    store(engine, account_id)

    assert found(engine, account_id, secret=None) is None
    assert found(engine, account_id, secret=OTHER_SECRET) is None


def test_a_token_kept_again_takes_the_place_of_the_one_before(
    engine: Engine, account_id: uuid.UUID
) -> None:
    later = NOW + timedelta(hours=23)
    newer = Token(SecretStr("another.made-up.token"), later + timedelta(hours=24))
    store(engine, account_id)

    store(engine, account_id, newer, now=later)

    assert found(engine, account_id, now=later) == newer
    ((_, _, expires_at, set_at),) = rows(engine)
    assert (expires_at, set_at) == (newer.expires_at, later)


def test_nothing_is_kept_without_the_servers_secret(engine: Engine, account_id: uuid.UUID) -> None:
    store(engine, account_id, secret=None)

    assert rows(engine) == []


def test_each_account_has_its_own_token(engine: Engine, account_id: uuid.UUID) -> None:
    second = an_account(engine, "second")
    store(engine, account_id)
    assert found(engine, second) is None
    other = Token(SecretStr("the.second.token"), NOW + timedelta(hours=20))
    store(engine, second, other)

    with Session(engine) as session, session.begin():
        drop(session, account_id)

    assert found(engine, account_id) is None
    assert found(engine, second) == other


def test_dropping_a_token_that_is_not_there_is_quiet(engine: Engine, account_id: uuid.UUID) -> None:
    with Session(engine) as session, session.begin():
        drop(session, account_id)

    assert rows(engine) == []
