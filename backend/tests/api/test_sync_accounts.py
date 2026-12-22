"""The sync is the owner's account's, and its status each account's own (spec 5.6, step D1 of
stage 5). Everything here is made up."""

from collections.abc import Callable

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete, SyncState
from app.main import create_app
from tests.accounts import SECOND_ACCOUNT, TwoAccounts, logged_in
from tests.api.test_sync import (
    BACKFILL,
    NOW,
    OLD_RIDE,
    RUN,
    STATUS,
    STREAMS,
    serve_a_backfill,
    serve_a_sync,
)
from tests.api.unbound import NO_KEY, connect, unbind
from tests.conftest import make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY

pytestmark = pytest.mark.db

NOTHING_YET = {
    # Its sync is refused as without a key, and the status says the same.
    "configured": False,
    "last_succeeded_at": None,
    "last_failed_at": None,
    "last_error": None,
    "last_result": None,
    "last_backfill": None,
    "streams_pending": 0,
    "streams_failed": 0,
    "laps_pending": 0,
    "laps_failed": 0,
    "model_pending": 0,
    "daily_load_days": 0,
    "duplicates": 0,
    "strava_stubs": None,
    "refused": None,
}


@pytest.fixture
def two(make_two: Callable[..., TwoAccounts]) -> TwoAccounts:
    """Both accounts, a key set, and the owner's athlete the one the key answers with."""
    made = make_two(intervals_api_key=API_KEY)
    made.app.state.clock = lambda: NOW
    with Session(made.engine) as session, session.begin():
        session.get_one(Athlete, made.owner_id).intervals_athlete_id = payloads.ATHLETE["id"]
    return made


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
@pytest.mark.parametrize("route", [RUN, BACKFILL, STREAMS])
def test_a_second_account_is_refused_as_without_a_key_and_nothing_is_asked_or_written(
    two: TwoAccounts, route: str, bound: bool
) -> None:
    server = connect(two)
    if not bound:
        unbind(two)

    refused = two.second.post(route)

    assert (refused.status_code, refused.json()) == (409, NO_KEY)
    assert server.requests == []
    with Session(two.engine) as session:
        assert session.scalar(select(func.count()).select_from(Activity)) == 0
        assert session.scalar(select(func.count()).select_from(SyncState)) == 0


def test_the_owner_syncs_among_two_and_the_seconds_status_says_nothing_of_it(
    two: TwoAccounts,
) -> None:
    server = connect(two)
    serve_a_sync(server)
    assert two.owner.post(RUN).status_code == 200
    assert two.owner.post(STREAMS).status_code == 200
    serve_a_backfill(server, [OLD_RIDE, payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    assert two.owner.post(BACKFILL).status_code == 200

    mine = two.owner.get(STATUS).json()
    assert mine["configured"] is True
    assert mine["last_result"]["activities_created"] == 2
    assert (mine["streams_pending"], mine["daily_load_days"] > 0) == (1, True)
    with Session(two.engine) as session:
        assert set(session.scalars(select(Activity.athlete_id))) == {two.owner_id}

    assert two.second.get(STATUS).json() == NOTHING_YET
    unbind(two)
    assert two.second.get(STATUS).json() == NOTHING_YET


def test_before_the_first_sync_the_second_account_does_not_make_the_athlete(
    two: TwoAccounts,
) -> None:
    # Neither account has an athlete: the first sync is still the owner's to make.
    with Session(two.engine) as session, session.begin():
        for athlete in session.scalars(select(Athlete)):
            session.delete(athlete)
    server = connect(two)
    refused = two.second.post(RUN)
    assert (refused.status_code, refused.json()) == (409, NO_KEY)
    assert server.requests == []

    serve_a_sync(server)
    assert two.owner.post(RUN).status_code == 200
    assert two.owner.get("/api/v1/athlete").json()["timezone"] is not None
    assert two.second.get("/api/v1/athlete").json()["timezone"] is None


def test_without_a_key_every_account_gets_the_same_refusal(migrated_database: str) -> None:
    app = create_app(make_settings(database_url=migrated_database, accounts=SECOND_ACCOUNT))
    for second in (False, True):
        client = logged_in(app, second=second)
        refused = client.post(RUN)
        assert (refused.status_code, refused.json()) == (409, NO_KEY)
        assert client.get(STATUS).json()["configured"] is False
    app.state.engine.dispose()
