"""The accounts: declared in the environment, brought into the `account` table (spec 5.6).

A login is checked against the declared accounts held in memory and touches no
database, as before there were several. The table is what ties an account to its
athlete. `bring_in` makes it agree with what is declared, writing only what
differs: a declared account is made or has its hash updated, the owner's row
follows OWNER_NAME, and a row no longer declared is kept as it is (it opens
nothing, since a login never reads the table) with its athlete's data.

The owner's account is bound to the athlete when there is exactly one: here, and
by the sync that makes the athlete (`bind_the_owner`).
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


def bind_the_owner(session: Session, athlete: Athlete) -> None:
    """Bind the owner's account to `athlete` when it is the only athlete and the owner has none.

    Called by the sync when it makes the athlete. Before the accounts were brought
    in there is no owner's row, and `bring_in` binds it later.
    """
    owner = session.scalars(select(Account).where(Account.owner)).one_or_none()
    if owner is None or owner.athlete_id is not None:
        return
    _bind_the_only_athlete(session, owner)


def _bind_the_only_athlete(session: Session, owner: Account) -> None:
    athlete_id = _the_only_athlete_unbound(session)
    if athlete_id is not None:
        owner.athlete_id = athlete_id
        session.flush()


def owner_athlete(session: Session) -> Athlete | None:
    """The athlete that work with no session is for: the owner's (spec 5.6).

    A job, a command and a check have no session to say whose they are. There is
    one Intervals.icu key, the environment's, and it is the owner's, so they work
    for the athlete of the owner's account: the one bound to it, or, while none is
    bound, the only athlete there is, as `session_athlete` reads it. None before
    there is one. Writes nothing.

    Step D2 of stage 5, where each athlete has a key of their own, replaces this
    by a walk over the athletes.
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


def session_athlete(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> Athlete | None:
    """FastAPI dependency: the athlete of the session's account, or None before there is one.

    Refuses as `require_session` does. The owner's account with no athlete bound
    reads the only athlete there is, unless another account holds it; any other
    account with none bound has none. Every route behind the login works for this
    athlete and no other, through this dependency or `app.api.intervals.athlete_id_of`
    (`tests/api/test_whose_athlete.py` holds them to it).
    """
    name = session_account(request)
    accounts: AccountsInTable = request.app.state.accounts_in_table
    accounts.ensure(session)
    account = session.scalars(select(Account).where(Account.name == name)).one_or_none()
    if account is None:
        return None
    if account.athlete_id is not None:
        return session.get(Athlete, account.athlete_id)
    if account.owner:
        return owner_athlete(session)
    return None
