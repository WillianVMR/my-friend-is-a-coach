"""What the plan side's tests of two accounts share, beside `tests.accounts` (step D1)."""

import uuid
from datetime import datetime
from typing import Any

import httpx2
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Account, Athlete
from tests.accounts import SECOND, TwoAccounts


def at(two: TwoAccounts, now: datetime) -> None:
    """Set the application's clock."""
    two.app.state.clock = lambda: now


def the_athlete_of(two: TwoAccounts, athlete_id: uuid.UUID) -> Athlete:
    """The athlete's row, for a helper that takes one."""
    with Session(two.engine, expire_on_commit=False) as session:
        return session.get_one(Athlete, athlete_id)


def with_no_athlete(two: TwoAccounts) -> TestClient:
    """The second account's client, its account bound to no athlete: before its first sync.
    The owner's athlete, and one no account holds, are still there."""
    with Session(two.engine) as session, session.begin():
        session.execute(update(Account).where(Account.name == SECOND).values(athlete_id=None))
    return two.second


def everything(engine: Engine) -> dict[str, list[str]]:
    """Every row of every table, to say that nothing was written."""
    with engine.connect() as connection:
        return {
            table.name: sorted(repr(tuple(row)) for row in connection.execute(select(table)))
            for table in Base.metadata.sorted_tables
        }


def ok(response: httpx2.Response) -> Any:
    assert response.status_code == 200, response.text
    return response.json()


def refused(response: httpx2.Response, status: int, sentence: str) -> None:
    assert response.status_code == status, response.text
    assert response.json() == {"detail": sentence}
