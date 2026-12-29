"""The Intervals.icu key of each account: stored, removed and found (spec 5.6).

A key typed for an account is kept on its row, encrypted with CREDENTIALS_KEY
(`app.auth.seal`). The key in the server's environment, INTERVALS_API_KEY, is the
owner's: the owner's account uses it when it has no key of its own that opens, no
other account ever does, and it is never copied to the table.

A stored key that does not open, because CREDENTIALS_KEY changed or is gone, reads
as no stored key. Nothing here asks Intervals.icu whether a key works.

The rows are made by `app.auth.accounts` on the first need. What walks the accounts
has them brought in first (`AccountsInTable.ensure`), or the owner's may be missing.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.accounts import athlete_id_of_account
from app.auth.seal import seal, unseal
from app.db.models import Account
from app.settings import Settings

# Where a key came from: typed for the account, or set in the server's environment.
type KeySource = Literal["typed", "server"]


class CannotStoreKeys(RuntimeError):
    """The server has no CREDENTIALS_KEY, so it stores no key."""


@dataclass(frozen=True)
class KeyInUse:
    """The key an account uses, where it came from, and when a typed one was saved.

    `key` and `source` are None together: the account has no key to use. `set_at` is
    None unless `source` is "typed".
    """

    key: SecretStr | None = None
    source: KeySource | None = None
    set_at: datetime | None = None


@dataclass(frozen=True)
class AccountWithKey:
    """An account that has a key to use, and its athlete: None before its first sync.

    `language` is the one stored for the account, None when it never chose one.
    """

    account_id: uuid.UUID
    name: str
    owner: bool
    athlete_id: uuid.UUID | None
    key: SecretStr
    language: str | None


def can_store_keys(settings: Settings) -> bool:
    """Whether the server can store a key: CREDENTIALS_KEY is set."""
    return settings.credentials_key is not None


def can_hold_a_key(settings: Settings) -> bool:
    """Whether any account could have a key to use, as the settings alone say: without
    either secret none can, and the table need not be read to know it."""
    return settings.intervals_api_key is not None or can_store_keys(settings)


def store_key(
    session: Session, settings: Settings, account: Account, key: SecretStr, *, now: datetime
) -> None:
    """Keep `key`, encrypted, as the account's, in place of any before it; the caller commits.

    Raises CannotStoreKeys, writing nothing, when CREDENTIALS_KEY is not set.
    """
    if settings.credentials_key is None:
        raise CannotStoreKeys("CREDENTIALS_KEY is not set")
    account.intervals_key_sealed = seal(settings.credentials_key, account.id, key)
    account.intervals_key_set_at = now
    session.flush()


def remove_key(session: Session, account: Account) -> None:
    """Forget the account's typed key, if it has one; the caller commits."""
    account.intervals_key_sealed = None
    account.intervals_key_set_at = None
    session.flush()


def key_in_use(settings: Settings, account: Account) -> KeyInUse:
    """The key the account uses: its typed one, else the environment's for the owner's."""
    if settings.credentials_key is not None and account.intervals_key_sealed is not None:
        typed = unseal(settings.credentials_key, account.id, account.intervals_key_sealed)
        if typed is not None:
            return KeyInUse(typed, "typed", account.intervals_key_set_at)
    if account.owner and settings.intervals_api_key is not None:
        return KeyInUse(settings.intervals_api_key, "server")
    return KeyInUse()


def accounts_with_a_key(session: Session, settings: Settings) -> list[AccountWithKey]:
    """Every account in the table that has a key to use, the oldest account first.

    Its athlete is the one `athlete_id_of_account` answers, so an owner not bound yet
    still has the only athlete there is.
    """
    found = []
    for account in session.scalars(select(Account).order_by(Account.id)):
        in_use = key_in_use(settings, account)
        if in_use.key is None:
            continue
        athlete_id = athlete_id_of_account(session, account)
        found.append(
            AccountWithKey(
                account_id=account.id,
                name=account.name,
                owner=account.owner,
                athlete_id=athlete_id,
                key=in_use.key,
                language=account.language,
            )
        )
    return found
