"""The second of two accounts with no athlete of its own, or before Intervals.icu's stand-in.

For the tests of the athlete's side of the routes with two accounts (step D1 of stage 5).
Everything here is made up.
"""

import httpx2
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.models import Account
from app.ingestion.intervals import IntervalsClient
from tests.accounts import SECOND, TwoAccounts
from tests.ingestion.fake import FakeIntervals

# What a route that asks Intervals.icu answers when no key is set.
NO_KEY = {"detail": "Intervals.icu is not connected: no API key is set for this account."}
NO_ATHLETE = {"detail": "There is no athlete yet. Sync with Intervals.icu first"}


def unbind(two: TwoAccounts) -> None:
    """Leave the second account with no athlete, as a new account is. Both athletes stay."""
    with Session(two.engine) as session, session.begin():
        session.execute(update(Account).where(Account.name == SECOND).values(athlete_id=None))


def connect(two: TwoAccounts) -> FakeIntervals:
    """A stand-in for Intervals.icu behind the application's client."""
    server = FakeIntervals()
    two.app.state.intervals_client_factory = lambda key: IntervalsClient(
        key.get_secret_value(), transport=httpx2.MockTransport(server.handle), sleep=server.sleep
    )
    return server
