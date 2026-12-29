"""The scheduled job that fetches from Garmin (spec 5.5, 7.8), against the stand-in for it.

Every key, token, secret, workout and file here is made up. The seconds are the stand-in's.
"""

import logging
import re
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, NoReturn, get_args

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from app.api import jobs
from app.athlete.heart import WEIGHTINGS
from app.db.models import Account, Activity, Athlete, GarminConnection, GarminTry, Threshold
from app.ingestion import garmin_fetch
from app.ingestion.garmin import Answer, GarminReads, Outcome, Token, request_token
from app.ingestion.garmin_fetch import Ended
from app.ingestion.garmin_token import keep
from app.main import create_app
from tests.accounts import an_athlete
from tests.api.test_jobs import JOB_SECRET, WITH_THE_SECRET
from tests.api.two_keys import CREDENTIALS_KEY
from tests.chat.tools.world import every_row
from tests.conftest import GarminGuard, make_settings
from tests.ingestion import garmin_payloads as payloads
from tests.ingestion.fake_garmin import FakeGarmin
from tests.ingestion.test_garmin_fetch import DAILY, nights, rides, runs, taken

pytestmark = pytest.mark.db

JOB = "/api/internal/jobs/garmin"
NOW = datetime(2026, 5, 12, 15, 25, tzinfo=UTC)
DAY, THREE_HOURS = timedelta(days=1), timedelta(hours=3)
GARMIN_KEY = "made-up-garmin-key"
ANOTHER_CREDENTIALS_KEY = "another-credentials-key-made-up-for-the-tests-012"

type Try = tuple[datetime, str | None, int | None]


class Garmin(FakeGarmin):
    """The stand-in, noting what the job holds and has written of its try when it is called."""

    def __init__(self, engine: Engine) -> None:
        super().__init__(now=NOW)
        # The one whose connections it watches: that of the application it stands behind.
        self.engine = engine
        self.held: list[int] = []
        self.tries_when_asked: list[list[Try]] = []
        # Whether the end of the token it gives can be read, and how long giving it takes.
        self.readable = True
        self.token_seconds = 0.0

    def ask(self, key: SecretStr) -> tuple[Answer, Token | None]:
        assert key.get_secret_value() == GARMIN_KEY
        self._note()
        self.tries_when_asked.append(tries(self.engine))
        self.wait(self.token_seconds)
        return super().ask(key)

    def open(self, token: SecretStr) -> GarminReads:
        self._note()
        return super().open(token)

    def _note(self) -> None:
        assert isinstance(self.engine.pool, QueuePool)
        self.held.append(self.engine.pool.checkedout())

    def _a_token(self) -> str:
        return super()._a_token() if self.readable else payloads.jwt({})


class Service:
    """The application as deployed with some settings, the stand-in behind it when one is given."""

    def __init__(self, database_url: str, garmin: Garmin | None = None, **settings: object) -> None:
        values: dict[str, object] = {
            "job_secret": JOB_SECRET,
            "garmin_api_key": GARMIN_KEY,
            "credentials_key": CREDENTIALS_KEY,
        }
        self.app = create_app(make_settings(database_url=database_url, **(values | settings)))
        self.engine: Engine = self.app.state.engine
        self.garmin = garmin
        if garmin is not None:
            garmin.engine = self.engine
            self.app.state.ask_garmin = garmin.ask
            self.app.state.open_garmin = garmin.open

    def call(self, at: datetime = NOW) -> int:
        """Call the job at a moment, as the workflow does; its status, since it has no body."""
        self.app.state.clock = lambda: at
        if self.garmin is not None:
            self.garmin.now = at
        with TestClient(self.app) as caller:
            answer = caller.post(JOB, headers=WITH_THE_SECRET)
        assert answer.content == b""
        return answer.status_code


type Make = Callable[..., Service]


@pytest.fixture
def garmin(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[Garmin]:
    garmin = Garmin(engine)
    monkeypatch.setattr(jobs, "monotonic", garmin.clock)
    yield garmin
    assert garmin.violations == [], f"Garmin saw violations: {garmin.violations}"
    # Nothing of the database is held when a token is asked for, nor when the reads begin.
    assert set(garmin.held) <= {0}


@pytest.fixture
def make(migrated_database: str, garmin: Garmin) -> Iterator[Make]:
    services: list[Service] = []

    def made(**settings: object) -> Service:
        services.append(Service(migrated_database, garmin, **settings))
        return services[-1]

    yield made
    for one in services:
        one.engine.dispose()


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    return an_athlete(engine, "Test Athlete")


@pytest.fixture
def service(make: Make, athlete_id: uuid.UUID) -> Service:
    """With both keys, and the owner's athlete stored."""
    return make()


def tries(engine: Engine) -> list[Try]:
    with Session(engine) as session:
        rows = session.scalars(select(GarminTry).order_by(GarminTry.tried_at))
        return [(row.tried_at, row.outcome, row.status_code) for row in rows]


def keeps_a_token(engine: Engine) -> bool:
    with Session(engine) as session:
        return session.scalars(select(GarminConnection)).one_or_none() is not None


def give_a_token(service: Service, value: str) -> None:
    """Keep one for the owner, as an earlier run would have."""
    with Session(service.engine) as session:
        service.app.state.accounts_in_table.ensure(session)
        owner = session.scalars(select(Account.id).where(Account.owner)).one()
        token = Token(SecretStr(value), NOW + timedelta(hours=20))
        keep(session, SecretStr(CREDENTIALS_KEY), owner, token, now=NOW)
        session.commit()


def all_but_the_tries(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    return {name: rows for name, rows in every_row(engine).items() if name != "garmin_try"}


# --- who may call, and what it reaches ------------------------------------------------------------


def test_a_call_without_the_secret_is_refused_and_asks_nothing(
    service: Service, garmin: Garmin
) -> None:
    with TestClient(service.app) as caller:
        assert caller.post(JOB).status_code == 401

    assert garmin.requests == []


def test_the_application_asks_garmin_itself(the_ways_to_garmin_as_shipped: None) -> None:
    app = create_app(make_settings())

    assert app.state.ask_garmin is request_token
    assert app.state.open_garmin is GarminReads


def test_a_job_that_reaches_garmin_answers_500_and_fails_its_test(
    migrated_database: str, garmin_guard: GarminGuard
) -> None:
    # With no stand-in behind it the call is refused, a fault of ours to the job. A test that
    # expected no more than an answer fails all the same, by the guard.
    assert Service(migrated_database).call() == 500

    # What the guard does at the end of every test.
    with pytest.raises(AssertionError, match="a test reached Garmin by request_token") as failed:
        garmin_guard.check()
    assert GARMIN_KEY not in str(failed.value)
    garmin_guard.reached.clear()


# --- the token ------------------------------------------------------------------------------------


def test_a_token_is_asked_for_and_kept_and_read_with(service: Service, garmin: Garmin) -> None:
    rides(garmin, 2, 1, newest=NOW - DAY)
    nights(garmin, date(2026, 5, 12))

    assert service.call() == 204

    # The second page of the list is the empty one that ends it.
    assert garmin.requests == ["token", "list", "list", *DAILY, "file 2", "file 1"]
    # Written down before it was made.
    assert garmin.tries_when_asked == [[(NOW, None, None)]]
    assert tries(service.engine) == [(NOW, "granted", 200)]
    assert taken(service.engine) == {2, 1}
    assert [row.ended for row in runs(service.engine)] == ["done"]
    assert keeps_a_token(service.engine)

    # Three hours later the same token reads again, and none is asked for.
    garmin.requests.clear()
    assert service.call(NOW + THREE_HOURS) == 204
    assert garmin.requests[0] == "list"
    assert "token" not in garmin.requests
    first, second = garmin.opened_with
    assert second == first


def test_a_workout_that_came_from_garmin_has_its_load_when_the_job_answers(
    service: Service, garmin: Garmin, athlete_id: uuid.UUID
) -> None:
    with Session(service.engine) as session, session.begin():
        session.get_one(Athlete, athlete_id).hr_weighting = WEIGHTINGS[0]
        for kind, value in (("lthr", 140), ("max_hr", 190)):
            session.add(
                Threshold(
                    athlete_id=athlete_id,
                    sport="bike",
                    kind=kind,
                    value=value,
                    valid_from=date(2026, 1, 1),
                    source="manual",
                    confirmed_at=NOW,
                )
            )
    # Ten minutes at 140 bpm, and Garmin's resting heart rate of its day.
    rides(garmin, 1, newest=NOW - DAY)
    nights(garmin, date(2026, 5, 11))

    assert service.call() == 204

    with Session(service.engine) as session:
        ride = session.scalars(select(Activity)).one()
        assert (ride.load_hr_source, ride.load_rest_hr) == ("ours", 44)
        # An hour at the threshold is 100, whatever the weighting.
        assert ride.load == pytest.approx(100 * 600 / 3600, rel=0.01)


def test_a_kept_token_is_used_and_no_token_is_asked_for(service: Service, garmin: Garmin) -> None:
    give_a_token(service, "made-up-kept-token")

    assert service.call() == 204

    assert garmin.opened_with == [SecretStr("made-up-kept-token")]
    assert garmin.requests[0] == "list"
    assert "token" not in garmin.requests
    assert tries(service.engine) == []


def test_without_a_credentials_key_the_token_is_used_once_and_not_stored(
    make: Make, athlete_id: uuid.UUID, garmin: Garmin
) -> None:
    service = make(credentials_key=None)
    rides(garmin, 1, newest=NOW - DAY)

    assert service.call() == 204

    assert len(garmin.opened_with) == 1
    assert taken(service.engine) == {1}
    assert not keeps_a_token(service.engine)

    garmin.requests.clear()
    assert service.call(NOW + THREE_HOURS) == 204
    assert garmin.requests == []
    assert len(garmin.opened_with) == 1


@pytest.mark.parametrize("credentials_key", [None, ANOTHER_CREDENTIALS_KEY])
def test_a_credentials_key_changed_or_taken_away_asks_nothing_before_the_23_hours_are_over(
    service: Service, make: Make, garmin: Garmin, credentials_key: str | None
) -> None:
    assert service.call() == 204
    garmin.requests.clear()
    restarted = make(credentials_key=credentials_key)

    for wait in (THREE_HOURS, timedelta(hours=22, minutes=59)):
        assert restarted.call(NOW + wait) == 204
        assert garmin.requests == []

    assert restarted.call(NOW + timedelta(hours=23)) == 204
    assert garmin.requests[:2] == ["token", "list"]


def test_a_garmin_key_taken_out_of_the_service_throws_the_kept_token_away(
    service: Service, make: Make, garmin: Garmin
) -> None:
    assert service.call() == 204
    assert keeps_a_token(service.engine)
    garmin.requests.clear()

    assert make(garmin_api_key=None).call(NOW + THREE_HOURS) == 204

    assert not keeps_a_token(service.engine)
    assert garmin.requests == []
    assert tries(service.engine) == [(NOW, "granted", 200)]


def test_without_a_garmin_key_nothing_is_asked(
    make: Make, athlete_id: uuid.UUID, garmin: Garmin
) -> None:
    service = make(garmin_api_key=None)

    assert service.call() == 204

    assert garmin.requests == []
    assert tries(service.engine) == []


def test_a_token_granted_whose_end_cannot_be_read_is_a_try_and_no_fetch(
    service: Service, garmin: Garmin
) -> None:
    garmin.readable = False

    assert service.call() == 204

    assert tries(service.engine) == [(NOW, "granted", 200)]
    assert garmin.requests == ["token"]
    assert runs(service.engine) == []
    assert not keeps_a_token(service.engine)

    assert service.call(NOW + timedelta(hours=22, minutes=59)) == 204
    assert garmin.requests == ["token"]
    assert service.call(NOW + timedelta(hours=23)) == 204
    assert garmin.requests == ["token", "token"]


def test_before_there_is_an_athlete_the_token_is_kept_and_nothing_is_read(
    make: Make, garmin: Garmin
) -> None:
    service = make()

    assert service.call() == 204

    assert garmin.requests == ["token"]
    assert garmin.opened_with == []
    assert keeps_a_token(service.engine)


# --- what Garmin answers --------------------------------------------------------------------------


@pytest.mark.parametrize("outcome", get_args(Outcome.__value__))
def test_whatever_comes_of_the_try_the_job_answers_204_and_asks_once_a_day(
    service: Service, garmin: Garmin, outcome: Outcome
) -> None:
    keys: list[str] = []

    def ask(key: SecretStr) -> tuple[Answer, Token | None]:
        keys.append(key.get_secret_value())
        return Answer(outcome, 418), None

    service.app.state.ask_garmin = ask

    assert service.call() == 204
    assert service.call(NOW + THREE_HOURS) == 204

    assert keys == [GARMIN_KEY]
    assert tries(service.engine) == [(NOW, outcome, 418)]
    assert garmin.requests == []


@pytest.mark.parametrize("ended", [*get_args(Ended.__value__), None])
def test_whatever_garmin_answers_the_job_answers_204(
    service: Service, monkeypatch: pytest.MonkeyPatch, ended: Ended | None
) -> None:
    def fetched(*_: object, refused: Callable[[], None], **__: object) -> Ended | None:
        # As the run does, at the answer itself.
        if ended in ("rate_limited", "unauthorized"):
            refused()
            assert not keeps_a_token(service.engine)
        return ended

    monkeypatch.setattr(jobs, "fetch_once", fetched)

    assert service.call() == 204

    # Only after these two is the kept token thrown away.
    assert keeps_a_token(service.engine) is (ended not in ("rate_limited", "unauthorized"))


def test_garmin_refusing_the_token_five_days_loses_nothing_and_the_sixth_brings_every_workout(
    service: Service, garmin: Garmin
) -> None:
    sixth = NOW + 5 * DAY
    rides(garmin, 5, 4, 3, 2, 1, newest=sixth - DAY)
    garmin.fail("token", 500, times=5)
    assert service.call() == 204
    before = all_but_the_tries(service.engine)

    for day in range(1, 5):
        assert service.call(NOW + day * DAY) == 204

    assert garmin.requests == ["token"] * 5
    assert all_but_the_tries(service.engine) == before

    assert service.call(sixth) == 204
    assert taken(service.engine) == {5, 4, 3}
    assert service.call(sixth + THREE_HOURS) == 204
    assert taken(service.engine) == {5, 4, 3, 2, 1}
    assert garmin.requests.count("token") == 6
    assert [outcome for _, outcome, _ in tries(service.engine)] == ["refused"] * 5 + ["granted"]


def test_too_many_requests_in_the_middle_of_a_run_asks_nothing_until_the_next_day(
    service: Service, garmin: Garmin
) -> None:
    rides(garmin, 3, 2, 1, newest=NOW - DAY)
    garmin.fail("file", 429, garmin_id=2, times=1)

    assert service.call() == 204

    assert garmin.requests[-2:] == ["file 3", "file 2"]
    assert [row.ended for row in runs(service.engine)] == ["rate_limited"]
    assert not keeps_a_token(service.engine)

    garmin.requests.clear()
    for hours in range(3, 23, 3):
        assert service.call(NOW + timedelta(hours=hours)) == 204
    assert garmin.requests == []
    # What was stored before it stays.
    assert taken(service.engine) == {3}

    assert service.call(NOW + DAY) == 204
    assert garmin.requests[0] == "token"
    assert taken(service.engine) == {3, 2, 1}


def test_a_token_refused_is_thrown_away_and_nothing_is_asked_three_hours_later(
    service: Service, garmin: Garmin
) -> None:
    garmin.fail("list", 401)

    assert service.call() == 204

    assert [row.ended for row in runs(service.engine)] == ["unauthorized"]
    assert not keeps_a_token(service.engine)
    garmin.requests.clear()
    assert service.call(NOW + THREE_HOURS) == 204
    assert garmin.requests == []


def test_a_limit_throws_the_token_away_though_our_numbers_then_break(
    service: Service, garmin: Garmin, monkeypatch: pytest.MonkeyPatch
) -> None:
    rides(garmin, 2, 1, newest=NOW - DAY)
    garmin.fail("file", 429, garmin_id=1)

    def broken(*_: object, **__: object) -> NoReturn:
        raise ValueError("made up")

    monkeypatch.setattr(garmin_fetch, "after_taking", broken)

    assert service.call() == 500

    assert taken(service.engine) == {2}
    assert not keeps_a_token(service.engine)
    garmin.requests.clear()
    assert service.call(NOW + THREE_HOURS) == 204
    assert garmin.requests == []


# --- its time -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("seconds", "ended", "stored"), [(60, "done", {1}), (75, "out_of_time", set())]
)
def test_the_seconds_are_counted_from_the_start_of_the_request(
    service: Service, garmin: Garmin, seconds: int, ended: Ended, stored: set[int]
) -> None:
    # The clock is not at 0 when the request comes. What the token takes counts, and no file
    # is begun after 75 seconds.
    garmin.wait(1_000)
    garmin.token_seconds = seconds
    rides(garmin, 1, newest=NOW - DAY)

    assert service.call() == 204

    assert [row.ended for row in runs(service.engine)] == [ended]
    assert taken(service.engine) == stored


# --- a fault of ours ------------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["ask", "open", "fetch"])
def test_a_fault_of_ours_answers_500_and_logs_its_class_and_where_it_broke(
    service: Service,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    where: str,
) -> None:
    # Built out here, since a frame in the log shows its line of code.
    fault = ValueError(f"resting HR 47, asked with {GARMIN_KEY}")

    def broken(*_: object, **__: object) -> NoReturn:
        raise fault

    if where == "ask":
        service.app.state.ask_garmin = broken
    elif where == "open":
        service.app.state.open_garmin = broken
    else:
        monkeypatch.setattr(jobs, "fetch_once", broken)

    with caplog.at_level(logging.DEBUG):
        assert service.call() == 500

    (logged,) = [one for one in caplog.records if one.name == "app.jobs"]
    first, *frames = logged.getMessage().splitlines()
    assert first == "The Garmin job failed: ValueError"
    # The file, the line and the function, down to the one that raised.
    assert re.search(r'test_jobs_garmin\.py", line \d+, in broken$', frames[-2])
    assert logged.exc_info is None
    assert GARMIN_KEY not in caplog.text
    assert "resting HR" not in caplog.text
    # A try cut short has no outcome. A token granted before the fault is kept for the next run.
    came_of_it = (None, None) if where == "ask" else ("granted", 200)
    assert tries(service.engine) == [(NOW, *came_of_it)]
    assert keeps_a_token(service.engine) is (where != "ask")
