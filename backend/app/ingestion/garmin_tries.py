"""When Garmin's door is tried, and what came of each try (spec 7.5).

At most one request in 23 hours: Garmin limits how often a key may ask, and the token it
gives lasts a day. So a try is written down before it is made. One that the host
cut short stays without an outcome, and still counts as having asked.
"""

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import SecretStr
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.db.locks import try_lock
from app.db.models import GarminTry
from app.ingestion.garmin import Answer, Token

# An hour short of a day, so that a daily run a little early is not left for the next one.
BETWEEN_TRIES = timedelta(hours=23)
TRIES_SHOWN = 14


def try_once(
    engine: Engine,
    account_id: uuid.UUID,
    key: SecretStr,
    *,
    now: datetime,
    ask: Callable[[SecretStr], tuple[Answer, Token | None]],
) -> Token | None:
    """Ask Garmin and keep what came of it, unless the last try is too recent or one is starting.

    Answers the token, which is not kept here: None when none was asked for, none was granted,
    or its end cannot be read. Nothing of the database is held while Garmin is asked. What
    `ask` raises leaves here, and the try stays without an outcome.
    """
    try_id = _begin(engine, account_id, now)
    if try_id is None:
        return None
    answer, token = ask(key)
    with Session(engine) as session, session.begin():
        session.execute(
            update(GarminTry)
            .where(GarminTry.id == try_id)
            .values(outcome=answer.outcome, status_code=answer.status_code)
        )
    return token


def _begin(engine: Engine, account_id: uuid.UUID, now: datetime) -> uuid.UUID | None:
    """Write down a try about to be made; its id, or None when none may be made now.

    The lock keeps two jobs from both finding that it is time.
    """
    with Session(engine) as session, session.begin():
        if not try_lock(session, "garmin-try", account_id):
            return None
        last = session.scalar(
            select(GarminTry.tried_at)
            .where(GarminTry.account_id == account_id)
            .order_by(GarminTry.tried_at.desc())
            .limit(1)
        )
        if last is not None and now - last < BETWEEN_TRIES:
            return None
        row = GarminTry(account_id=account_id, tried_at=now)
        session.add(row)
        session.flush()
        return row.id


def last_tries(session: Session, account_id: uuid.UUID) -> list[GarminTry]:
    """The account's last tries, newest first, at most `TRIES_SHOWN`."""
    return list(
        session.scalars(
            select(GarminTry)
            .where(GarminTry.account_id == account_id)
            .order_by(GarminTry.tried_at.desc())
            .limit(TRIES_SHOWN)
        )
    )
