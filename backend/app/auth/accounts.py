"""The accounts: declared in the environment, brought into the `account` table (spec 5.6).

A login is checked against the declared accounts held in memory and touches no
database, as before there were several. The table is what ties an account to its
athlete. `bring_in` makes it agree with what is declared, writing only what
differs: a declared account is made or has its hash updated, the owner's row
follows OWNER_NAME, and a row no longer declared is kept as it is (it opens
nothing, since a login never reads the table) with its athlete's data.

An account is bound to its athlete by its own first sync, which makes the athlete
(`bind_to`). The owner's is also bound here, to an athlete from before there were
accounts, when that is the only one.
"""

import logging
import threading
import uuid
from collections.abc import Mapping

from fastapi import Depends, Request
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.session import session_account
from app.db.models import Account, Athlete
from app.db.session import get_session

logger = logging.getLogger("app.auth")


class AccountsConflict(RuntimeError):
    """What is declared cannot be brought in without handing one account's athlete to another."""


def bring_in(session: Session, declared: Mapping[str, SecretStr], owner_name: str) -> None:
    """Make the table agree with the declared accounts; the caller commits.

    `declared` holds every account by name, the owner's among them under
    `owner_name`.
    """
    rows = {row.name: row for row in session.scalars(select(Account))}
    owner = next((row for row in rows.values() if row.owner), None)
    if owner is None:
        if owner_name in rows:
            raise AccountsConflict(
                f"an account named {owner_name!r} is stored and is not the owner's; "
                "choose another OWNER_NAME"
            )
        owner = Account(name=owner_name, password_hash="", owner=True)
        session.add(owner)
        rows[owner_name] = owner
    elif owner.name != owner_name:
        if owner_name in rows:
            raise AccountsConflict(
                f"the owner cannot be renamed {owner_name!r}: another account has that name"
            )
        del rows[owner.name]
        owner.name = owner_name
        rows[owner_name] = owner

    for name, password_hash in declared.items():
        encoded = password_hash.get_secret_value()
        row = rows.get(name)
        if row is None:
            session.add(Account(name=name, password_hash=encoded, owner=False))
        elif row.password_hash != encoded:
            row.password_hash = encoded
    session.flush()

    if owner.athlete_id is None:
        _bind_the_only_athlete(session, owner)


def owner_account_id(session: Session) -> uuid.UUID | None:
    """The id of the owner's account, or None before the accounts were brought in."""
    return session.scalar(select(Account.id).where(Account.owner))


def bind_to(session: Session, account_id: uuid.UUID, athlete: Athlete) -> None:
    """Bind `athlete`, which the account's first sync has just made, to that account.

    To no other account, and whatever other athletes there are; the caller commits.
    """
    session.get_one(Account, account_id).athlete_id = athlete.id
    session.flush()


def _bind_the_only_athlete(session: Session, owner: Account) -> None:
    athlete_id = _the_only_athlete_unbound(session)
    if athlete_id is not None:
        owner.athlete_id = athlete_id
        session.flush()


def owner_athlete(session: Session) -> Athlete | None:
    """The athlete of the owner's account (spec 5.6): the one bound to it, or, while none
    is bound, the only athlete there is. None before there is one. Writes nothing.

    A command has no session to say whose it is, and its Intervals.icu key is the
    environment's, the owner's, so it works for this athlete. A job walks the
    accounts instead (`app.api.jobs`).
    """
    athlete_id = owner_athlete_id(session)
    return None if athlete_id is None else session.get(Athlete, athlete_id)


def owner_athlete_id(session: Session) -> uuid.UUID | None:
    """The id of `owner_athlete`, reading no other column of the athlete.

    The measuring commands run on a local copy that may stand at a migration from
    before the accounts (0040): it holds no owner, and the only athlete is theirs.
    """
    if session.scalar(select(func.to_regclass(Account.__tablename__))) is None:
        return _the_only_athlete(session)
    bound = session.scalar(select(Account.athlete_id).where(Account.owner))
    return bound if bound is not None else _the_only_athlete_unbound(session)


def _the_only_athlete(session: Session) -> uuid.UUID | None:
    """The athlete's id when there is exactly one, else None."""
    found = session.scalars(select(Athlete.id).limit(2)).all()
    return found[0] if len(found) == 1 else None


def _the_only_athlete_unbound(session: Session) -> uuid.UUID | None:
    """The athlete's id when there is exactly one and no account holds it, else None."""
    athlete_id = _the_only_athlete(session)
    if athlete_id is None:
        return None
    taken = session.scalar(select(Account.id).where(Account.athlete_id == athlete_id))
    return athlete_id if taken is None else None


class AccountsInTable:
    """Brings the declared accounts in once per process, on the first need.

    The start opens no database connection (spec 5.4), so this is not done in
    `create_app`: the first request that needs an account's row does it, inside
    its own transaction, and one that fails (a database asleep, a conflict) is
    tried again by the next.
    """

    def __init__(self, declared: Mapping[str, SecretStr], owner_name: str) -> None:
        self.declared = dict(declared)
        self.owner_name = owner_name
        self._done = False
        self._lock = threading.Lock()

    def ensure(self, session: Session) -> None:
        if self._done:
            return
        with self._lock:
            if self._done:
                return
            try:
                bring_in(session, self.declared, self.owner_name)
                session.commit()
            except AccountsConflict as conflict:
                session.rollback()
                logger.error("Accounts not brought in: %s", conflict)
                raise
            except Exception:
                session.rollback()
                raise
            self._done = True


def athlete_id_of_account(session: Session, account: Account) -> uuid.UUID | None:
    """The id of the account's athlete, or None before there is one.

    The owner's account with no athlete bound has the only athlete there is, unless
    another account holds it (`owner_athlete_id`).
    """
    return owner_athlete_id(session) if account.owner else account.athlete_id


def session_account_row(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> Account:
    """FastAPI dependency: the row of the session's account. Refuses as `require_session` does.

    May commit: the accounts are brought in first, on the first need.
    """
    name = session_account(request)
    accounts: AccountsInTable = request.app.state.accounts_in_table
    accounts.ensure(session)
    return session.scalars(select(Account).where(Account.name == name)).one()


def session_athlete(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> Athlete | None:
    """FastAPI dependency: the athlete of the session's account, or None before there is one.

    Refuses as `require_session` does. The owner's account with no athlete bound
    reads the only athlete there is, unless another account holds it; any other
    account with none bound has none. Every route behind the login works for this
    athlete and no other, through this dependency, `app.api.intervals.athlete_id_of` or
    `app.api.intervals.work_of_the_session` (`tests/api/test_whose_athlete.py` holds them
    to it).
    """
    athlete_id = athlete_id_of_account(session, session_account_row(request, session))
    return None if athlete_id is None else session.get(Athlete, athlete_id)
