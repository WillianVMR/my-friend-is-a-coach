"""A job walks the accounts (spec 5.5, 5.6, step D2 of stage 5): which, in what order, for how
long, and what it answers. Every key, secret and athlete here is made up."""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import jobs
from app.db.locks import wait_for_lock
from app.db.models import (
    Account,
    Activity,
    AdaptationReport,
    Athlete,
    GarminConnection,
    GarminFetch,
    GarminTry,
    SyncState,
)
from app.main import create_app
from tests.accounts import TwoAccounts
from tests.adaptation.test_report_store import NOW as JUDGED_AT
from tests.api.made_up_plans import store_plan
from tests.api.test_adaptation_accounts import judged
from tests.api.test_jobs import JOB_SECRET, WITH_THE_SECRET
from tests.api.test_publish import MADE_AT, THIS_MONDAY, easy
from tests.api.test_publish import NOW as PUBLISHED_AT
from tests.api.two_keys import (
    CREDENTIALS_KEY,
    KEY,
    OWNERS_ID,
    OWNERS_KEY,
    SECONDS_ID,
    SECONDS_KEY,
    TwoAtIntervals,
    type_a_key,
)
from tests.api.unbound import unbind
from tests.conftest import make_settings
from tests.ingestion.fake_calendar import FakeCalendar, Fault
from tests.ingestion.fake_garmin import FakeGarmin
from tests.ingestion.test_garmin_fetch import rides

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 20, 18, 0, tzinfo=UTC)

Make = Callable[..., TwoAccounts]


@pytest.fixture
def there() -> TwoAtIntervals:
    return TwoAtIntervals()


@pytest.fixture
def make(make_two: Make, there: TwoAtIntervals) -> Make:
    """Both accounts, each with its athlete, its key typed and a job's secret set."""

    def made(**settings: object) -> TwoAccounts:
        two = make_two(job_secret=JOB_SECRET, credentials_key=CREDENTIALS_KEY, **settings)
        two.app.state.clock = lambda: NOW
        there.behind(two.app)
        with Session(two.engine) as session, session.begin():
            session.get_one(Athlete, two.owner_id).intervals_athlete_id = OWNERS_ID
            session.get_one(Athlete, two.second_id).intervals_athlete_id = SECONDS_ID
        type_a_key(two, OWNERS_KEY, second=False)
        type_a_key(two, SECONDS_KEY)
        there.asked.clear()
        return two

    return made


@pytest.fixture
def two(make: Make) -> TwoAccounts:
    return make()


def call(two: TwoAccounts, job: str = "sync") -> httpx2.Response:
    """Call the job as the workflow does, with the secret and no session."""
    with TestClient(two.app) as caller:
        answer = caller.post(f"/api/internal/jobs/{job}", headers=WITH_THE_SECRET)
    # A status and nothing else: the caller's log is public (spec 5.5).
    assert answer.content == b""
    return answer


def synced(two: TwoAccounts, athlete_id: uuid.UUID, at: datetime | None) -> None:
    with Session(two.engine) as session, session.begin():
        state = session.get(SyncState, athlete_id)
        if state is None:
            state = SyncState(athlete_id=athlete_id)
            session.add(state)
        state.last_succeeded_at = at


def last_synced(two: TwoAccounts) -> dict[uuid.UUID, datetime | None]:
    with Session(two.engine) as session:
        return {row.athlete_id: row.last_succeeded_at for row in session.scalars(select(SyncState))}


# --- which accounts, and in what order --------------------------------------------------------


@pytest.mark.parametrize(
    ("owners_days_ago", "seconds_days_ago", "order"),
    [
        (2, 1, [OWNERS_KEY, SECONDS_KEY]),
        (1, 2, [SECONDS_KEY, OWNERS_KEY]),
        # Never synced comes before any that has.
        (3, None, [SECONDS_KEY, OWNERS_KEY]),
        (None, 3, [OWNERS_KEY, SECONDS_KEY]),
    ],
)
def test_the_one_that_synced_longest_ago_is_first(
    two: TwoAccounts,
    there: TwoAtIntervals,
    owners_days_ago: int | None,
    seconds_days_ago: int | None,
    order: list[str],
) -> None:
    for athlete_id, days in ((two.owner_id, owners_days_ago), (two.second_id, seconds_days_ago)):
        if days is not None:
            synced(two, athlete_id, NOW - timedelta(days=days))

    assert call(two).status_code == 204

    assert there.keys_asked == order
    # Each account's work was with its own key alone: one after the other, never mixed.
    assert [key for key, _ in there.asked] == [key for key in order for _ in range(3)]
    assert last_synced(two) == {two.owner_id: NOW, two.second_id: NOW}


def test_an_account_with_no_athlete_yet_gets_its_own_from_the_job(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    synced(two, two.owner_id, NOW - timedelta(days=9))
    unbind(two)
    with Session(two.engine) as session, session.begin():
        session.delete(session.get_one(Athlete, two.second_id))

    assert call(two).status_code == 204

    assert there.keys_asked == [SECONDS_KEY, OWNERS_KEY]
    with Session(two.engine) as session:
        rows = {row.owner: row.athlete_id for row in session.scalars(select(Account))}
        made = session.scalars(
            select(Athlete.id).where(Athlete.intervals_athlete_id == SECONDS_ID)
        ).one()
    assert rows == {True: two.owner_id, False: made}


def test_an_account_without_a_key_is_not_walked(two: TwoAccounts, there: TwoAtIntervals) -> None:
    assert two.second.delete(KEY).is_success

    assert call(two).status_code == 204
    assert there.keys_asked == [OWNERS_KEY]


@pytest.mark.parametrize("job", ["sync", "adapt"])
def test_an_account_no_longer_declared_keeps_its_row_and_is_not_walked(
    two: TwoAccounts, there: TwoAtIntervals, migrated_database: str, job: str
) -> None:
    for athlete_id in (two.owner_id, two.second_id):
        judged(two, athlete_id)
    alone = create_app(
        make_settings(
            database_url=migrated_database,
            job_secret=JOB_SECRET,
            credentials_key=CREDENTIALS_KEY,
        )
    )
    alone.state.clock = two.app.state.clock
    there.behind(alone)

    with TestClient(alone) as caller:
        answer = caller.post(f"/api/internal/jobs/{job}", headers=WITH_THE_SECRET)

    assert answer.status_code == 204
    assert SECONDS_KEY not in there.keys_asked
    with Session(two.engine) as session:
        reports = set(session.scalars(select(AdaptationReport.athlete_id)))
        kept = session.scalars(select(Account).where(~Account.owner)).one()
        assert kept.intervals_key_sealed is not None
    assert two.second_id not in {*last_synced(two), *reports}


def test_with_no_key_at_all_the_sync_is_refused_as_ever(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    # The server could hold keys, and holds none.
    assert two.owner.delete(KEY).is_success
    assert two.second.delete(KEY).is_success

    assert call(two).status_code == 409
    assert there.asked == []


# --- for how long -----------------------------------------------------------------------------


@pytest.mark.parametrize(("gone", "walked"), [(119.9, 2), (120.0, 1)])
def test_no_further_account_is_started_once_120_seconds_have_gone(
    two: TwoAccounts,
    there: TwoAtIntervals,
    monkeypatch: pytest.MonkeyPatch,
    gone: float,
    walked: int,
) -> None:
    # The request starts at 1,000 seconds; the clock is read again between the two.
    monkeypatch.setattr(jobs, "monotonic", iter([1_000.0, 1_000.0 + gone]).__next__)

    # What was left out is no failure: it comes first at the next call.
    assert call(two).status_code == 204
    assert there.keys_asked == [OWNERS_KEY, SECONDS_KEY][:walked]


# --- what it answers --------------------------------------------------------------------------


def test_a_failure_in_the_first_does_not_stop_the_second_and_is_the_answer(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    there.instead[OWNERS_KEY] = httpx2.Response(429, headers={"Retry-After": "370"})

    answer = call(two)

    assert (answer.status_code, answer.headers["retry-after"]) == (503, "370")
    assert last_synced(two) == {two.owner_id: None, two.second_id: NOW}


def test_of_two_failures_the_first_is_the_answer(two: TwoAccounts, there: TwoAtIntervals) -> None:
    there.instead[OWNERS_KEY] = httpx2.Response(401, text="made up")
    there.instead[SECONDS_KEY] = httpx2.Response(429, headers={"Retry-After": "370"})

    answer = call(two)

    assert answer.status_code == 502
    assert "retry-after" not in answer.headers
    assert there.keys_asked == [OWNERS_KEY, SECONDS_KEY]


def test_a_failure_nobody_foresaw_does_not_stop_the_second_nor_say_what_it_held(
    two: TwoAccounts, there: TwoAtIntervals, caplog: pytest.LogCaptureFixture
) -> None:
    there.instead[OWNERS_KEY] = ValueError(f"resting HR 47, asked with {OWNERS_KEY}")

    with caplog.at_level(logging.DEBUG):
        assert call(two).status_code == 500

    assert last_synced(two)[two.second_id] == NOW
    assert "A job failed for one account: ValueError" in caplog.text
    assert "resting HR" not in caplog.text
    assert "made-up-key" not in caplog.text


def test_one_already_running_is_no_failure_and_the_next_is_done(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    with two.engine.connect() as other:
        wait_for_lock(other, "intervals-sync", two.owner_id)
        assert call(two).status_code == 204

    assert there.keys_asked == [SECONDS_KEY]


# --- the fetch from Garmin ----------------------------------------------------------------------


def test_the_garmin_job_works_for_the_owner_alone_and_no_other_job_asks_garmin(
    make: Make,
) -> None:
    two = make(garmin_api_key="made-up-garmin-key")
    garmin = FakeGarmin(now=NOW)
    rides(garmin, 1, newest=NOW - timedelta(days=1))
    two.app.state.ask_garmin = garmin.ask
    two.app.state.open_garmin = garmin.open

    assert call(two).status_code == 204
    for job in ("publish", "adapt"):
        call(two, job)
    assert garmin.requests == []

    assert call(two, "garmin").status_code == 204

    assert garmin.requests.count("token") == 1
    assert garmin.violations == []
    with Session(two.engine) as session:
        owners = session.scalars(select(Account.id).where(Account.owner)).one()
        for whose in (GarminTry.account_id, GarminConnection.account_id, GarminFetch.account_id):
            assert session.scalars(select(whose)).all() == [owners]
        assert session.scalars(select(Activity.athlete_id)).all() == [two.owner_id]


# --- the publish and the adaptation -------------------------------------------------------------


@pytest.mark.parametrize("fails", [False, True])
def test_the_publish_job_sends_each_accounts_sessions_with_its_own_key(
    make: Make, fails: bool
) -> None:
    two = make(allow_intervals_writes=True)
    calendars = {OWNERS_KEY: FakeCalendar(), SECONDS_KEY: FakeCalendar()}
    two.app.state.clock = lambda: PUBLISHED_AT
    two.app.state.intervals_client_factory = lambda key: calendars[key.get_secret_value()].connect(
        allow_writes=True
    )
    for athlete_id, title in ((two.owner_id, "The owner's"), (two.second_id, "The second's")):
        ride = easy(date(2027, 1, 14), time(18, 0), 45, f"{title} made-up ride")
        store_plan(two.engine, athlete_id, THIS_MONDAY, [ride], made_at=MADE_AT)
    if fails:
        calendars[OWNERS_KEY].fault_every("upsert_events", Fault.answer(500))

    assert call(two, "publish").status_code == (502 if fails else 204)

    sent = {key: len(calendar.events) for key, calendar in calendars.items()}
    assert sent == {OWNERS_KEY: 0 if fails else 1, SECONDS_KEY: 1}


def test_the_publish_job_with_writes_off_is_refused_and_asks_nothing(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    assert call(two, "publish").status_code == 409
    assert there.asked == []


def test_the_adaptation_job_writes_a_report_for_each_athlete_whether_or_not_it_has_a_key(
    two: TwoAccounts, there: TwoAtIntervals
) -> None:
    assert two.second.delete(KEY).is_success
    for athlete_id in (two.owner_id, two.second_id):
        judged(two, athlete_id)
    two.app.state.clock = lambda: JUDGED_AT

    assert call(two, "adapt").status_code == 204

    with Session(two.engine) as session:
        reports = session.scalars(select(AdaptationReport.athlete_id)).all()
    assert sorted(reports) == sorted([two.owner_id, two.second_id])
    assert there.asked == []
