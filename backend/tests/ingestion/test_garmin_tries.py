"""When Garmin's door is tried, and what is written down of it (spec 7.5).

Nothing here reaches Garmin: what stands for the request is a function of the test's.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from app.db.locks import try_lock, wait_for_lock
from app.db.models import Account, GarminTry
from app.ingestion.garmin import Answer, Token
from app.ingestion.garmin_tries import TRIES_SHOWN, last_tries, try_once

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
KEY = SecretStr("made-up-garmin-key")
GRANTED = Answer("granted", 200)
TOKEN = Token(SecretStr("made-up-token"), NOW + timedelta(days=1))

type Kept = tuple[datetime, str | None, int | None]


class Garmin:
    """Stands for the request: answers one thing, and counts how often it was asked."""

    def __init__(self, answer: Answer | Exception = GRANTED, *, token: Token | None = None) -> None:
        self.answer = answer
        self.token = token
        self.keys: list[SecretStr] = []

    def __call__(self, key: SecretStr) -> tuple[Answer, Token | None]:
        self.keys.append(key)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer, self.token


def an_account(engine: Engine, name: str = "owner") -> uuid.UUID:
    with Session(engine) as session, session.begin():
        account = Account(name=name, password_hash="made-up", owner=name == "owner")
        session.add(account)
        session.flush()
        return account.id


@pytest.fixture
def account_id(engine: Engine) -> uuid.UUID:
    return an_account(engine)


def kept(engine: Engine) -> list[Kept]:
    """Every row there is, oldest first."""
    with Session(engine) as session:
        rows = session.scalars(select(GarminTry).order_by(GarminTry.tried_at))
        return [(row.tried_at, row.outcome, row.status_code) for row in rows]


def test_a_first_try_is_kept_with_what_came_of_it(engine: Engine, account_id: uuid.UUID) -> None:
    garmin = Garmin()

    try_once(engine, account_id, KEY, now=NOW, ask=garmin)

    assert garmin.keys == [KEY]
    assert kept(engine) == [(NOW, "granted", 200)]


@pytest.mark.parametrize("token", [TOKEN, None])
def test_the_token_is_handed_back_or_none_when_its_end_cannot_be_read(
    engine: Engine, account_id: uuid.UUID, token: Token | None
) -> None:
    assert try_once(engine, account_id, KEY, now=NOW, ask=Garmin(token=token)) == token
    assert kept(engine) == [(NOW, "granted", 200)]

    # Nothing is handed back while the next one waits.
    soon = NOW + timedelta(hours=1)
    assert try_once(engine, account_id, KEY, now=soon, ask=Garmin(token=TOKEN)) is None


def test_a_try_that_nothing_answered_has_no_status(engine: Engine, account_id: uuid.UUID) -> None:
    try_once(engine, account_id, KEY, now=NOW, ask=Garmin(Answer("unreachable", None)))

    assert kept(engine) == [(NOW, "unreachable", None)]


def test_the_next_one_waits_23_hours(engine: Engine, account_id: uuid.UUID) -> None:
    try_once(engine, account_id, KEY, now=NOW, ask=Garmin())
    garmin = Garmin(Answer("refused", 500))

    too_soon = NOW + timedelta(hours=22, minutes=59)
    try_once(engine, account_id, KEY, now=too_soon, ask=garmin)
    assert garmin.keys == []
    assert kept(engine) == [(NOW, "granted", 200)]

    later = NOW + timedelta(hours=23)
    try_once(engine, account_id, KEY, now=later, ask=garmin)
    assert len(garmin.keys) == 1
    assert kept(engine) == [(NOW, "granted", 200), (later, "refused", 500)]


def test_two_at_the_same_moment_ask_once(engine: Engine, account_id: uuid.UUID) -> None:
    garmin = Garmin()
    with engine.connect() as other:
        wait_for_lock(other, "garmin-try", account_id)

        try_once(engine, account_id, KEY, now=NOW, ask=garmin)

    assert garmin.keys == []
    assert kept(engine) == []


def test_a_try_cut_before_its_answer_counts_as_one(engine: Engine, account_id: uuid.UUID) -> None:
    with pytest.raises(RuntimeError, match="made up"):
        try_once(engine, account_id, KEY, now=NOW, ask=Garmin(RuntimeError("made up")))
    assert kept(engine) == [(NOW, None, None)]

    garmin = Garmin()
    try_once(engine, account_id, KEY, now=NOW + timedelta(hours=1), ask=garmin)
    assert garmin.keys == []
    assert kept(engine) == [(NOW, None, None)]


def test_nothing_is_held_open_while_garmin_is_asked(engine: Engine, account_id: uuid.UUID) -> None:
    seen: list[list[Kept]] = []

    def ask(_: SecretStr) -> tuple[Answer, Token | None]:
        assert isinstance(engine.pool, QueuePool)
        assert engine.pool.checkedout() == 0
        with engine.connect() as other:
            assert try_lock(other, "garmin-try", account_id)
        seen.append(kept(engine))
        return GRANTED, None

    try_once(engine, account_id, KEY, now=NOW, ask=ask)

    # Written down before it was made.
    assert seen == [[(NOW, None, None)]]
    assert kept(engine) == [(NOW, "granted", 200)]


def test_the_last_tries_are_14_newest_first_of_that_account_alone(
    engine: Engine, account_id: uuid.UUID
) -> None:
    second_id = an_account(engine, "second")
    days = [NOW + timedelta(days=n) for n in range(16)]
    for day in days:
        try_once(engine, account_id, KEY, now=day, ask=Garmin())
    # Another account's try is no reason to wait, and is not among these.
    try_once(engine, second_id, KEY, now=days[-1], ask=Garmin(Answer("refused", 500)))

    with Session(engine) as session:
        tries = last_tries(session, account_id)
        assert [one.tried_at for one in tries] == days[:1:-1]
        assert {one.outcome for one in tries} == {"granted"}
        assert [one.outcome for one in last_tries(session, second_id)] == ["refused"]
    assert len(tries) == TRIES_SHOWN == 14
