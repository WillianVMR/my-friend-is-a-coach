"""The day's Garmin access token of an account, kept sealed (spec 6 and 7.8).

A token lasts a day and Garmin limits how often a key may ask for one, so the one it gave is
kept for the fetches of that day. Only this module reads or writes `garmin_connection`. The
token is encrypted with CREDENTIALS_KEY (`app.auth.seal`): without that setting nothing is
stored, and one that does not open reads as none.
"""

import uuid
from datetime import datetime, timedelta

from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth.seal import seal, unseal
from app.db.models import GarminConnection
from app.ingestion.garmin import Token

# A token with less left could end in the middle of a fetch. The hour is a default no source
# backs.
LEFT_AT_LEAST = timedelta(hours=1)


def keep(
    session: Session,
    secret: SecretStr | None,
    account_id: uuid.UUID,
    token: Token,
    *,
    now: datetime,
) -> None:
    """Seal the token and store it with its end, over the one before; the caller commits.

    Nothing is stored without a secret.
    """
    if secret is None:
        return
    values = {
        "token_sealed": seal(secret, account_id, token.value, purpose="garmin_token"),
        "expires_at": token.expires_at,
        "set_at": now,
    }
    session.execute(
        insert(GarminConnection)
        .values(account_id=account_id, **values)
        .on_conflict_do_update(index_elements=[GarminConnection.account_id], set_=values)
    )


def kept(
    session: Session, secret: SecretStr | None, account_id: uuid.UUID, *, now: datetime
) -> Token | None:
    """The stored token while it has more than an hour left; None otherwise, and for one that
    does not open."""
    if secret is None:
        return None
    row = session.execute(
        select(GarminConnection.token_sealed, GarminConnection.expires_at).where(
            GarminConnection.account_id == account_id
        )
    ).one_or_none()
    if row is None or row.expires_at - now <= LEFT_AT_LEAST:
        return None
    value = unseal(secret, account_id, row.token_sealed, purpose="garmin_token")
    return None if value is None else Token(value, row.expires_at)


def drop(session: Session, account_id: uuid.UUID) -> None:
    """Forget the account's token, if it has one; the caller commits."""
    session.execute(delete(GarminConnection).where(GarminConnection.account_id == account_id))
