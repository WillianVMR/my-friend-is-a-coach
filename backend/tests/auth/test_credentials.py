"""The Intervals.icu key of each account, in the table (step D2 of stage 5, spec 5.6).

Every key, secret and athlete here is made up.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.auth.credentials import (
    CannotStoreKeys,
    KeyInUse,
    accounts_with_a_key,
    can_store_keys,
    key_in_use,
    remove_key,
    store_key,
)
from app.db.models import Account
from app.settings import Settings
from tests.accounts import OWNER, SECOND, an_athlete, second_athlete
from tests.conftest import make_settings

pytestmark = pytest.mark.db

SERVER_KEY = "made-up-key-of-the-server"
OWNER_KEY = "made-up-key-of-the-owner"
SECOND_KEY = "made-up-key-of-the-second"
SECRET = "a-credentials-key-made-up-for-the-tests-0123456789"
OTHER_SECRET = "another-credentials-key-made-up-for-the-tests-012"

NOW = datetime(2026, 12, 22, 18, 4, 11, tzinfo=UTC)
LATER = datetime(2026, 12, 23, 7, 30, tzinfo=UTC)

STORES = make_settings(credentials_key=SECRET, intervals_api_key=SERVER_KEY)
STORES_ALONE = make_settings(credentials_key=SECRET)
ANOTHER_SECRET = make_settings(credentials_key=OTHER_SECRET, intervals_api_key=SERVER_KEY)
NO_SECRET = make_settings(intervals_api_key=SERVER_KEY)

NONE = KeyInUse()
SERVER = KeyInUse(SecretStr(SERVER_KEY), "server")


@dataclass(frozen=True)
class Athletes:
    owner_id: uuid.UUID
    second_id: uuid.UUID


@pytest.fixture
def athletes(engine: Engine) -> Athletes:
    """The two accounts in the table, each bound to its athlete."""
    owner_id = an_athlete(engine, "Test Athlete")
    return Athletes(owner_id, second_athlete(engine, owner_id))


def account(session: Session, name: str) -> Account:
    return session.scalars(select(Account).where(Account.name == name)).one()


def store(
    engine: Engine, name: str, key: str, *, settings: Settings = STORES, now: datetime = NOW
) -> None:
    with Session(engine) as session, session.begin():
        store_key(session, settings, account(session, name), SecretStr(key), now=now)


def remove(engine: Engine, name: str) -> None:
    with Session(engine) as session, session.begin():
        remove_key(session, account(session, name))


def used(engine: Engine, name: str, settings: Settings = STORES) -> KeyInUse:
    with Session(engine) as session:
        return key_in_use(settings, account(session, name))


def walked(engine: Engine, settings: Settings) -> list[tuple[str, bool, uuid.UUID | None, str]]:
    with Session(engine) as session:
        return [
            (row.name, row.owner, row.athlete_id, row.key.get_secret_value())
            for row in accounts_with_a_key(session, settings)
        ]


def stored_bytes(engine: Engine) -> dict[str, bytes | None]:
    with engine.connect() as connection:
        rows = connection.execute(text("select name, intervals_key_sealed from account")).all()
    return {row.name: row.intervals_key_sealed for row in rows}


def test_the_server_can_store_keys_when_it_has_its_secret() -> None:
    assert can_store_keys(STORES) is True
    assert can_store_keys(NO_SECRET) is False


# --- storing and removing ------------------------------------------------------------------


@pytest.mark.usefixtures("athletes")
def test_each_account_uses_the_key_stored_for_it(engine: Engine) -> None:
    store(engine, OWNER, OWNER_KEY)
    store(engine, SECOND, SECOND_KEY, now=LATER)

    assert used(engine, OWNER) == KeyInUse(SecretStr(OWNER_KEY), "typed", NOW)
    assert used(engine, SECOND) == KeyInUse(SecretStr(SECOND_KEY), "typed", LATER)


@pytest.mark.usefixtures("athletes")
def test_a_key_stored_again_takes_the_place_of_the_one_before(engine: Engine) -> None:
    store(engine, SECOND, "made-up-key-typed-wrong")
    store(engine, SECOND, SECOND_KEY, now=LATER)

    assert used(engine, SECOND) == KeyInUse(SecretStr(SECOND_KEY), "typed", LATER)


@pytest.mark.usefixtures("athletes")
def test_the_table_does_not_hold_the_key_itself(engine: Engine) -> None:
    store(engine, SECOND, SECOND_KEY)

    held = stored_bytes(engine)
    sealed = held[SECOND]

    assert held[OWNER] is None
    assert sealed is not None
    assert SECOND_KEY.encode() not in sealed
    with engine.connect() as connection:
        rows = connection.execute(text("select account::text from account")).scalars().all()
    assert SECOND_KEY not in "".join(rows)


@pytest.mark.usefixtures("athletes")
def test_storing_without_the_servers_secret_is_refused_and_writes_nothing(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        row = account(session, SECOND)
        with pytest.raises(CannotStoreKeys) as refused:
            store_key(session, NO_SECRET, row, SecretStr(SECOND_KEY), now=NOW)

    assert SECOND_KEY not in repr(refused.value)
    assert stored_bytes(engine) == {OWNER: None, SECOND: None}


@pytest.mark.usefixtures("athletes")
def test_a_key_is_not_kept_unless_the_caller_commits(engine: Engine) -> None:
    with Session(engine) as session:
        store_key(session, STORES, account(session, SECOND), SecretStr(SECOND_KEY), now=NOW)
        session.rollback()

    assert stored_bytes(engine) == {OWNER: None, SECOND: None}


@pytest.mark.usefixtures("athletes")
def test_removing_a_key_leaves_the_other_accounts(engine: Engine) -> None:
    store(engine, OWNER, OWNER_KEY)
    store(engine, SECOND, SECOND_KEY)

    remove(engine, SECOND)
    remove(engine, SECOND)  # nothing left to remove

    assert used(engine, SECOND) == NONE
    assert used(engine, OWNER) == KeyInUse(SecretStr(OWNER_KEY), "typed", NOW)
    remove(engine, OWNER)
    assert used(engine, OWNER) == SERVER


# --- the key in use ------------------------------------------------------------------------


@pytest.mark.usefixtures("athletes")
def test_only_the_owner_falls_back_to_the_servers_key(engine: Engine) -> None:
    assert used(engine, OWNER) == SERVER
    assert used(engine, OWNER, NO_SECRET) == SERVER
    assert used(engine, SECOND) == NONE
    assert used(engine, OWNER, STORES_ALONE) == NONE


@pytest.mark.usefixtures("athletes")
@pytest.mark.parametrize("settings", [ANOTHER_SECRET, NO_SECRET], ids=["changed", "gone"])
def test_a_key_that_no_longer_opens_reads_as_none_stored(
    engine: Engine, settings: Settings
) -> None:
    store(engine, OWNER, OWNER_KEY)
    store(engine, SECOND, SECOND_KEY)

    assert used(engine, OWNER, settings) == SERVER
    assert used(engine, SECOND, settings) == NONE


@pytest.mark.usefixtures("athletes")
def test_a_sealed_key_copied_to_another_account_does_not_open(engine: Engine) -> None:
    store(engine, OWNER, OWNER_KEY)
    with engine.begin() as connection:
        connection.execute(
            text(
                "update account set intervals_key_sealed = o.intervals_key_sealed, "
                "intervals_key_set_at = o.intervals_key_set_at "
                "from account o where o.owner and account.name = :name"
            ),
            {"name": SECOND},
        )

    assert stored_bytes(engine)[SECOND] == stored_bytes(engine)[OWNER] is not None
    assert used(engine, SECOND) == NONE


@pytest.mark.usefixtures("athletes")
def test_what_is_answered_does_not_show_the_key(engine: Engine) -> None:
    store(engine, SECOND, SECOND_KEY)

    assert SECOND_KEY not in repr(used(engine, SECOND))
    with Session(engine) as session:
        walk = accounts_with_a_key(session, STORES)
    assert len(walk) == 2
    assert SECOND_KEY not in repr(walk)
    assert SERVER_KEY not in repr(walk)


# --- the accounts that have a key ----------------------------------------------------------


def test_the_accounts_with_a_key_come_with_their_athletes(
    engine: Engine, athletes: Athletes
) -> None:
    store(engine, SECOND, SECOND_KEY)

    assert walked(engine, STORES) == [
        (OWNER, True, athletes.owner_id, SERVER_KEY),
        (SECOND, False, athletes.second_id, SECOND_KEY),
    ]


def test_an_account_without_a_key_to_use_is_not_among_them(
    engine: Engine, athletes: Athletes
) -> None:
    assert walked(engine, STORES_ALONE) == []

    store(engine, SECOND, SECOND_KEY)

    assert walked(engine, STORES_ALONE) == [(SECOND, False, athletes.second_id, SECOND_KEY)]
    # The second account's key no longer opens; the owner has the server's.
    assert walked(engine, ANOTHER_SECRET) == [(OWNER, True, athletes.owner_id, SERVER_KEY)]


def test_an_account_with_a_key_and_no_athlete_yet_is_among_them(
    engine: Engine, athletes: Athletes
) -> None:
    store(engine, SECOND, SECOND_KEY)
    with Session(engine) as session, session.begin():
        account(session, SECOND).athlete_id = None

    assert walked(engine, STORES) == [
        (OWNER, True, athletes.owner_id, SERVER_KEY),
        (SECOND, False, None, SECOND_KEY),
    ]


def test_an_owner_not_bound_yet_has_the_only_athlete(engine: Engine) -> None:
    athlete_id = an_athlete(engine, "Test Athlete")
    with Session(engine) as session, session.begin():
        session.add(Account(name=OWNER, password_hash="made-up", owner=True))

    assert walked(engine, STORES) == [(OWNER, True, athlete_id, SERVER_KEY)]


@pytest.mark.usefixtures("athletes")
def test_the_accounts_with_a_key_come_with_the_language_each_stored(engine: Engine) -> None:
    store(engine, SECOND, SECOND_KEY)
    with Session(engine) as session, session.begin():
        account(session, SECOND).language = "pt"

    with Session(engine) as session:
        walk = accounts_with_a_key(session, STORES)

    assert [(row.name, row.language) for row in walk] == [(OWNER, None), (SECOND, "pt")]
