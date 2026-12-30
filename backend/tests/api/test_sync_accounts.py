"""The sync is the session's account's, with that account's key, and so is its status (spec 5.6,
steps D1 and D2 of stage 5). Everything here is made up."""

from collections.abc import Callable
from datetime import timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.locks import wait_for_lock
from app.db.models import Account, Activity, Athlete, GarminFetch, GarminTry, SyncState
from app.ingestion.sync import SyncAlreadyRunning, run_backfill, run_sync
from app.main import create_app
from tests.accounts import OWNER, SECOND, SECOND_ACCOUNT, TwoAccounts, logged_in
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
from tests.api.two_keys import (
    CREDENTIALS_KEY,
    OWNERS_ID,
    OWNERS_KEY,
    SECONDS_ID,
    SECONDS_KEY,
    TwoAtIntervals,
    type_a_key,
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
    "garmin_stubs": None,
    "refused": None,
    "garmin": None,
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


def test_the_second_account_sees_nothing_of_garmin(
    make_two: Callable[..., TwoAccounts],
) -> None:
    # The key in the server's environment is the owner's.
    ends = NOW.date() + timedelta(days=3)
    made = make_two(garmin_api_key="made-up-garmin-key", garmin_key_ends=ends)
    made.app.state.clock = lambda: NOW
    with Session(made.engine) as session, session.begin():
        for account in session.scalars(select(Account)):
            session.add(
                GarminTry(account_id=account.id, tried_at=NOW, outcome="granted", status_code=200)
            )
            # The second's is the newer.
            session.add(
                GarminFetch(
                    account_id=account.id,
                    began_at=NOW - timedelta(hours=3 if account.owner else 0),
                    ended_at=NOW,
                    ended="done" if account.owner else "busy",
                    listed=6 if account.owner else 9,
                )
            )

    owners = made.owner.get(STATUS).json()["garmin"]
    assert (owners["granted"], len(owners["tries"])) == (1, 1)
    assert (owners["fetch"]["ended"], owners["fetch"]["listed"]) == ("done", 6)
    assert (owners["key_ends"], owners["key_warning"]) == (ends.isoformat(), "soon")
    assert made.second.get(STATUS).json() == NOTHING_YET


def test_before_the_first_sync_the_second_account_does_not_make_the_athlete(
    two: TwoAccounts,
) -> None:
    # Neither account has an athlete, and only the owner's has a key.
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


# --- each with its own key (step D2 of stage 5) -------------------------------------------


@pytest.fixture
def there() -> TwoAtIntervals:
    return TwoAtIntervals()


@pytest.fixture
def new(make_two: Callable[..., TwoAccounts], there: TwoAtIntervals) -> TwoAccounts:
    """Both accounts before their first syncs, the second's key typed and the owner's the
    server's. No athlete is stored."""
    made = make_two(intervals_api_key=OWNERS_KEY, credentials_key=CREDENTIALS_KEY)
    made.app.state.clock = lambda: NOW
    there.behind(made.app)
    with Session(made.engine) as session, session.begin():
        for athlete in session.scalars(select(Athlete)):
            session.delete(athlete)
    type_a_key(made, SECONDS_KEY)
    there.asked.clear()
    return made


def bound(two: TwoAccounts) -> dict[str, str | None]:
    """The Intervals.icu id of the athlete each account is bound to."""
    with Session(two.engine) as session:
        rows = session.execute(
            select(Account.name, Athlete.intervals_athlete_id).outerjoin(
                Athlete, Athlete.id == Account.athlete_id
            )
        )
        return {row.name: row.intervals_athlete_id for row in rows}


@pytest.mark.parametrize("route", [RUN, BACKFILL])
@pytest.mark.parametrize("second_first", [True, False], ids=["the second first", "the owner first"])
def test_each_accounts_first_sync_makes_its_own_athlete(
    new: TwoAccounts, there: TwoAtIntervals, second_first: bool, route: str
) -> None:
    first, then = (new.second, new.owner) if second_first else (new.owner, new.second)
    assert first.post(route).status_code == 200
    # The other account has none yet, and is given nobody else's.
    alone = {OWNER: None, SECOND: SECONDS_ID} if second_first else {OWNER: OWNERS_ID, SECOND: None}
    assert bound(new) == alone
    assert then.get("/api/v1/athlete").json()["timezone"] is None

    assert then.post(route).status_code == 200

    assert bound(new) == {OWNER: OWNERS_ID, SECOND: SECONDS_ID}
    order = [SECONDS_KEY, OWNERS_KEY] if second_first else [OWNERS_KEY, SECONDS_KEY]
    assert there.keys_asked == order
    # And again, each its own.
    assert first.post(route).status_code == 200
    assert then.post(route).status_code == 200
    with Session(new.engine) as session:
        assert session.scalar(select(func.count()).select_from(Athlete)) == 2


def test_the_first_syncs_of_two_accounts_are_not_in_each_others_way(new: TwoAccounts) -> None:
    with Session(new.engine) as session:
        owners = session.scalars(select(Account.id).where(Account.owner)).one()
    with new.engine.connect() as other:
        # The owner's first sync is running.
        wait_for_lock(other, "intervals-sync", owners)

        refused = new.owner.post(RUN)
        assert (refused.status_code, refused.json()) == (
            409,
            {"detail": "A sync is already running"},
        )
        assert new.second.post(RUN).status_code == 200
    assert bound(new) == {OWNER: None, SECOND: SECONDS_ID}


def test_a_first_sync_asked_for_before_another_one_ended_makes_no_second_athlete(
    new: TwoAccounts, there: TwoAtIntervals
) -> None:
    assert new.second.post(RUN).status_code == 200
    with Session(new.engine) as session:
        account_id = session.scalars(select(Account.id).where(Account.name == SECOND)).one()
    client = new.app.state.intervals_client_factory(SecretStr(SECONDS_KEY))

    # It read that the account had no athlete, and got the lock once the other let go.
    with client, pytest.raises(SyncAlreadyRunning):
        run_sync(new.engine, client, None, now=NOW, account_id=account_id)
    assert bound(new) == {OWNER: None, SECOND: SECONDS_ID}


def test_a_key_that_answers_with_an_athlete_another_account_holds_changes_nothing(
    new: TwoAccounts, there: TwoAtIntervals
) -> None:
    assert new.owner.post(RUN).status_code == 200
    there.athletes[SECONDS_KEY] = OWNERS_ID

    refused = new.second.post(RUN)

    assert refused.status_code == 409
    assert refused.json() == {"detail": "The Intervals.icu API key belongs to another athlete"}
    assert bound(new) == {OWNER: OWNERS_ID, SECOND: None}


def test_a_command_with_the_accounts_in_makes_the_owners_athlete(
    new: TwoAccounts, there: TwoAtIntervals
) -> None:
    # A command names no account. The second has synced, and its athlete is not the owner's.
    assert new.second.post(RUN).status_code == 200
    with new.app.state.intervals_client_factory(SecretStr(OWNERS_KEY)) as client:
        run_backfill(new.engine, client, None, now=NOW)

    assert bound(new) == {OWNER: OWNERS_ID, SECOND: SECONDS_ID}
