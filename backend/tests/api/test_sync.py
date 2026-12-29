import math
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.athlete.heart import WEIGHTINGS
from app.db.locks import wait_for_lock
from app.db.models import Account, GarminFetch, GarminTry
from app.ingestion.intervals import IntervalsClient
from app.main import create_app
from tests.accounts import an_athlete, whose
from tests.conftest import TEST_PASSWORD, make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals

pytestmark = pytest.mark.db

RUN = "/api/v1/sync/run"
BACKFILL = "/api/v1/sync/backfill"
STREAMS = "/api/v1/sync/streams"
STATUS = "/api/v1/sync/status"
NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)

NOTHING = {
    "activities_created": 0,
    "activities_updated": 0,
    "activities_unchanged": 0,
    "activities_deleted": 0,
    "stubs_skipped": 0,
    "garmin_stubs": 0,
    "wellness_created": 0,
    "wellness_updated": 0,
    "wellness_unchanged": 0,
}


@pytest.fixture
def server() -> FakeIntervals:
    return FakeIntervals()


@pytest.fixture
def make_app_client(
    migrated_database: str, server: FakeIntervals
) -> Iterator[Callable[..., TestClient]]:
    """The application on a real database, talking to a fake Intervals.icu."""
    clients: list[TestClient] = []

    def make(*, logged_in: bool = True, **settings: object) -> TestClient:
        settings.setdefault("intervals_api_key", API_KEY)
        app = create_app(make_settings(database_url=migrated_database, **settings))
        if settings["intervals_api_key"] is not None:
            app.state.intervals_client_factory = lambda key: IntervalsClient(
                key.get_secret_value(),
                transport=httpx2.MockTransport(server.handle),
                sleep=server.sleep,
            )
        app.state.clock = lambda: NOW
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        if logged_in:
            assert client.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def api(make_app_client: Callable[..., TestClient]) -> TestClient:
    return make_app_client()


NO_STREAMS = {"fetched": 0, "failed": 0, "pending": 0}
NO_MODEL = {"computed": 0, "pending": 0}
# No pool swim among the made-up activities here: the laps have nothing to do.
NO_LAPS = {"fetched": 0, "failed": 0, "pending": 0}

# A ride from March, far outside the 14 days a sync asks about.
OLD_RIDE = {
    **payloads.TRAINER_RIDE,
    "id": "i200000",
    "start_date_local": "2026-03-01T07:00:00",
    "start_date": "2026-03-01T10:00:00Z",
}


def serve_a_sync(server: FakeIntervals, *, streams: bool = True) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    server.reply([payloads.WELLNESS_DAY])
    if streams:
        # A run goes on to fetch the streams of both rides, the newer one first.
        server.reply(payloads.OUTDOOR_RIDE_STREAMS)
        server.reply(payloads.TRAINER_RIDE_STREAMS)


def serve_a_backfill(server: FakeIntervals, activities: list[dict[str, Any]]) -> None:
    server.reply(payloads.ATHLETE)
    server.reply(activities)
    server.reply([payloads.WELLNESS_DAY])


def march_rides(count: int) -> list[dict[str, Any]]:
    return [
        {**OLD_RIDE, "id": f"i2{n:05d}", "start_date_local": f"2026-03-{n + 1:02d}T07:00:00"}
        for n in range(count)
    ]


# --- behind the login -------------------------------------------------------------------


def test_sync_routes_need_a_session(
    make_app_client: Callable[..., TestClient], server: FakeIntervals
) -> None:
    anonymous = make_app_client(logged_in=False)

    assert anonymous.post(RUN).status_code == 401
    assert anonymous.post(BACKFILL).status_code == 401
    assert anonymous.post(STREAMS).status_code == 401
    assert anonymous.get(STATUS).status_code == 401
    assert server.requests == []


# --- running a sync ---------------------------------------------------------------------


def test_run_reconciles_and_reports_what_it_did(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)

    response = api.post(RUN)

    assert response.status_code == 200
    assert response.json() == {
        **NOTHING,
        "activities_created": 2,
        "wellness_created": 1,
        # New activities do not wait for a second call to get their streams.
        "streams": {"fetched": 2, "failed": 0, "pending": 0},
        "laps": NO_LAPS,
        "model": {"computed": 2, "pending": 0},
        "duplicates": 0,
    }


def test_running_again_changes_nothing(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)
    api.post(RUN)
    server.requests.clear()

    serve_a_sync(server, streams=False)
    response = api.post(RUN)

    assert response.json() == {
        **NOTHING,
        "activities_unchanged": 2,
        "wellness_unchanged": 1,
        "streams": NO_STREAMS,
        "laps": NO_LAPS,
        "model": NO_MODEL,
        "duplicates": 0,
    }
    assert len(server.requests) == 3  # the profile and the two lists; no streams


def test_a_sync_succeeds_even_when_the_streams_cannot_be_fetched(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_sync(server, streams=False)
    server.reply(status=503, text="down")

    response = api.post(RUN)

    assert response.status_code == 200
    assert response.json() == {
        **NOTHING,
        "activities_created": 2,
        "wellness_created": 1,
        "streams": None,
        "laps": NO_LAPS,
        "model": NO_MODEL,
        "duplicates": 0,
    }
    status = api.get(STATUS).json()
    assert status["last_error"] is None
    assert status["streams_pending"] == 2


# --- history backfill -------------------------------------------------------------------


def test_backfill_brings_in_the_history_and_says_how_many_streams_wait(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_backfill(server, [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE, OLD_RIDE])

    response = api.post(BACKFILL)

    assert response.status_code == 200
    assert response.json() == {
        **NOTHING,
        "activities_created": 3,
        "wellness_created": 1,
        "streams_pending": 3,
        "duplicates": 0,
    }
    # 24 months back from 22 November 2026; and it fetched no streams itself.
    assert [request.url.path.split("/")[-1] for request in server.requests] == [
        "0",
        "activities",
        "wellness",
    ]
    assert server.requests[1].url.params["oldest"] == "2024-11-22"


def test_backfill_again_changes_nothing(api: TestClient, server: FakeIntervals) -> None:
    serve_a_backfill(server, [payloads.TRAINER_RIDE, OLD_RIDE])
    api.post(BACKFILL)

    serve_a_backfill(server, [payloads.TRAINER_RIDE, OLD_RIDE])
    response = api.post(BACKFILL)

    assert response.json() == {
        **NOTHING,
        "activities_unchanged": 2,
        "wellness_unchanged": 1,
        "streams_pending": 2,
        "duplicates": 0,
    }


def test_backfill_takes_the_number_of_months(api: TestClient, server: FakeIntervals) -> None:
    serve_a_backfill(server, [])

    response = api.post(BACKFILL, params={"months": 6})

    assert response.status_code == 200
    assert server.requests[1].url.params["oldest"] == "2026-05-22"


@pytest.mark.parametrize("months", [0, -3, 601, "all"])
def test_backfill_refuses_a_number_of_months_that_makes_no_sense(
    api: TestClient, server: FakeIntervals, months: object
) -> None:
    response = api.post(BACKFILL, params={"months": str(months)})

    assert response.status_code == 422
    assert server.requests == []


def test_backfill_that_would_delete_much_of_the_history_is_refused(
    api: TestClient, server: FakeIntervals
) -> None:
    history = march_rides(12)
    serve_a_backfill(server, history)
    api.post(BACKFILL)

    serve_a_backfill(server, history[:1])
    response = api.post(BACKFILL)

    assert response.status_code == 409
    assert response.json() == {
        # The sentence alone, and no full stop: the frontend repeats it and ends it.
        "detail": (
            "11 of the 12 activities stored for this period are missing from Intervals.icu. "
            "Nothing was changed"
        ),
        "code": "deletions",
        # The rides of 1 to 12 March, of which the reply kept the 1st: 11 gone,
        # from the 2nd to the 12th. The import asked about 24 months back from
        # today, 22 November 2026.
        "deletions": {
            "gone": 11,
            "stored": 12,
            "oldest": "2024-11-22",
            "newest": "2026-11-22",
            "first_gone": "2026-03-02",
            "last_gone": "2026-03-12",
        },
    }
    assert response.headers["cache-control"] == "no-store"


def test_backfill_told_to_accept_fewer_than_are_gone_is_refused_again(
    api: TestClient, server: FakeIntervals
) -> None:
    history = march_rides(12)
    serve_a_backfill(server, history)
    api.post(BACKFILL)

    serve_a_backfill(server, history[:1])
    response = api.post(BACKFILL, params={"confirm_deletions": 10})

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "11 of the 12 activities stored for this period are missing from Intervals.icu. "
        "Nothing was changed"
    )


@pytest.mark.parametrize("accepted", ["true", "-1"])
def test_backfill_refuses_a_number_of_deletions_that_makes_no_sense(
    api: TestClient, server: FakeIntervals, accepted: str
) -> None:
    response = api.post(BACKFILL, params={"confirm_deletions": accepted})

    assert response.status_code == 422
    assert server.requests == []


def test_backfill_marks_them_once_told_to_accept_as_many_as_are_gone(
    api: TestClient, server: FakeIntervals
) -> None:
    history = march_rides(12)
    serve_a_backfill(server, history)
    api.post(BACKFILL)

    serve_a_backfill(server, history[:1])
    response = api.post(BACKFILL, params={"confirm_deletions": 11})

    assert response.status_code == 200
    assert response.json() == {
        **NOTHING,
        "activities_deleted": 11,
        "activities_unchanged": 1,
        "wellness_unchanged": 1,
        "streams_pending": 1,
        "duplicates": 0,
    }


# --- a sync after a silence (spec 7.2) ----------------------------------------------------

# Noon on 1 November in São Paulo, three weeks before NOW.
EARLIER = datetime(2026, 11, 1, 15, 0, tzinfo=UTC)


def pretend_the_last_sync_was_at(database_url: str, moment: datetime) -> None:
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            text("update sync_state set last_succeeded_at = :moment"), {"moment": moment}
        )
    engine.dispose()


def november_rides(count: int) -> list[dict[str, Any]]:
    """Rides from 9 November on: inside the 14 days before NOW."""
    return [
        {
            **payloads.TRAINER_RIDE,
            "id": f"i5{n:05d}",
            "start_date_local": f"2026-11-{n + 9:02d}T07:00:00",
            "start_date": f"2026-11-{n + 9:02d}T10:00:00Z",
        }
        for n in range(count)
    ]


def test_status_says_from_which_day_a_late_sync_asked(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync(server)
    api.post(RUN)
    pretend_the_last_sync_was_at(migrated_database, EARLIER)

    serve_a_sync(server, streams=False)
    response = api.post(RUN)

    assert response.status_code == 200
    # 14 days before 1 November, not before today.
    assert server.requests[-2].url.params["oldest"] == "2026-10-18"
    assert api.get(STATUS).json()["last_result"]["oldest"] == "2026-10-18"


def test_a_late_sync_that_would_delete_much_of_what_is_stored_is_refused(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    rides = november_rides(12)
    serve_a_backfill(server, rides)
    api.post(BACKFILL)
    pretend_the_last_sync_was_at(migrated_database, EARLIER)

    # A sync asks the same three questions as a backfill.
    serve_a_backfill(server, rides[:1])
    response = api.post(RUN)

    assert response.status_code == 409
    assert response.json() == {
        # No parameter to repeat it with: nobody confirms a sync. And no full
        # stop, like every sentence the frontend repeats.
        "detail": (
            "11 of the 12 activities stored for this period are missing from Intervals.icu. "
            "Nothing was changed. If they really are gone, import the history and confirm "
            "the deletions"
        ),
        "code": "deletions",
        "deletions": REFUSED_SYNC,
    }
    assert response.headers["cache-control"] == "no-store"


# The rides of 9 to 20 November, of which the reply kept the 9th: 11 gone, from
# the 10th to the 20th. The sync asked from 14 days before 1 November to today.
REFUSED_SYNC = {
    "gone": 11,
    "stored": 12,
    "oldest": "2026-10-18",
    "newest": "2026-11-22",
    "first_gone": "2026-11-10",
    "last_gone": "2026-11-20",
}


def refuse_a_late_sync(api: TestClient, server: FakeIntervals, database_url: str) -> None:
    """Twelve rides imported, then a sync three weeks after the last whose reply lost eleven."""
    rides = november_rides(12)
    serve_a_backfill(server, rides)
    api.post(BACKFILL)
    pretend_the_last_sync_was_at(database_url, EARLIER)
    serve_a_backfill(server, rides[:1])
    assert api.post(RUN).status_code == 409


def test_status_says_why_a_late_sync_was_refused(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    rides = november_rides(12)
    serve_a_backfill(server, rides)
    api.post(BACKFILL)
    pretend_the_last_sync_was_at(migrated_database, EARLIER)
    serve_a_backfill(server, rides[:1])
    api.post(RUN)

    status = api.get(STATUS).json()

    assert datetime.fromisoformat(status["last_succeeded_at"]) == EARLIER
    assert datetime.fromisoformat(status["last_failed_at"]) == NOW
    assert status["last_error"] == (
        "11 of the 12 activities stored for this period are missing from Intervals.icu. "
        "Nothing was changed."
    )
    # What it found, as data a screen can act on: the counts of its 409.
    assert status["refused"] == REFUSED_SYNC


def test_a_refused_sync_is_no_longer_said_once_the_reply_is_whole_again(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    refuse_a_late_sync(api, server, migrated_database)

    serve_a_backfill(server, november_rides(12))
    # The run goes on to the streams that wait. They are not this test's business.
    server.reply(status=503, text="down")
    assert api.post(RUN).status_code == 200

    status = api.get(STATUS).json()
    assert (status["last_error"], status["refused"]) == (None, None)


def test_a_refused_sync_is_no_longer_said_once_an_import_accepted_the_deletions(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    refuse_a_late_sync(api, server, migrated_database)

    serve_a_backfill(server, november_rides(12)[:1])
    assert api.post(BACKFILL, params={"confirm_deletions": 11}).status_code == 200
    status = api.get(STATUS).json()
    assert (status["last_error"], status["refused"]) == (None, None)

    serve_a_backfill(server, november_rides(12)[:1])
    server.reply(status=503, text="down")
    assert api.post(RUN).status_code == 200
    status = api.get(STATUS).json()
    assert (status["last_error"], status["refused"]) == (None, None)


def test_a_failure_of_another_kind_after_a_refused_sync_is_no_refusal(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    refuse_a_late_sync(api, server, migrated_database)

    server.reply(status=503, text="down")
    assert api.post(RUN).status_code == 502

    status = api.get(STATUS).json()
    assert status["last_error"] == "/athlete/0: HTTP 503"
    assert status["refused"] is None


def test_a_refused_import_leaves_what_the_status_says_about_a_refused_sync(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    refuse_a_late_sync(api, server, migrated_database)
    before = api.get(STATUS).json()

    serve_a_backfill(server, november_rides(12)[:1])
    response = api.post(BACKFILL)

    assert response.status_code == 409
    assert response.json()["code"] == "deletions"
    status = api.get(STATUS).json()
    assert status["last_error"] == before["last_error"]
    assert status["last_failed_at"] == before["last_failed_at"]
    assert status["refused"] == REFUSED_SYNC


def test_the_usual_sync_still_marks_whatever_is_gone(
    api: TestClient, server: FakeIntervals
) -> None:
    rides = november_rides(12)
    serve_a_backfill(server, rides)
    api.post(BACKFILL)
    serve_a_backfill(server, rides)
    # A run goes on to the streams that wait. They are not this test's business.
    server.reply(status=503, text="down")
    api.post(RUN)

    # The same day, so the usual 14 days: no tripwire.
    serve_a_backfill(server, rides[:1])
    server.reply(status=503, text="down")
    response = api.post(RUN)

    assert response.status_code == 200
    assert response.json()["activities_deleted"] == 11


# --- copies of one workout (spec 7.3) -----------------------------------------------------


def test_run_says_how_many_copies_are_set_aside(api: TestClient, server: FakeIntervals) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.TRAINER_RIDE, payloads.WATCH_COPY_OF_TRAINER_RIDE])
    server.reply([])
    # Streams are fetched for both: which copy counts can change later.
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    response = api.post(RUN)

    assert response.json() == {
        **NOTHING,
        "activities_created": 2,
        "streams": {"fetched": 2, "failed": 0, "pending": 0},
        "laps": NO_LAPS,
        "model": {"computed": 2, "pending": 0},
        "duplicates": 1,
    }
    assert api.get(STATUS).json()["duplicates"] == 1


def test_backfill_says_how_many_copies_are_set_aside(
    api: TestClient, server: FakeIntervals
) -> None:
    old_copy = {**payloads.WATCH_COPY_OF_TRAINER_RIDE, "id": "i200001"}
    for key in ("start_date_local", "start_date"):
        old_copy[key] = OLD_RIDE[key][:17] + "40" + OLD_RIDE[key][19:]
    serve_a_backfill(server, [OLD_RIDE, old_copy])

    response = api.post(BACKFILL)

    assert response.json()["duplicates"] == 1
    assert response.json()["activities_created"] == 2


# --- streams ------------------------------------------------------------------------------


def test_streams_fetches_what_is_waiting_and_says_what_is_left(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_backfill(server, [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    api.post(BACKFILL)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    response = api.post(STREAMS)

    assert response.status_code == 200
    assert response.json() == {
        "fetched": 2,
        "failed": 0,
        "pending": 0,
        "laps": NO_LAPS,
        "model": {"computed": 2, "pending": 0},
    }
    assert api.get(STATUS).json()["streams_pending"] == 0


def test_streams_goes_on_to_compute_the_numbers_of_what_it_fetched(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_backfill(server, [payloads.TRAINER_RIDE])
    api.post(BACKFILL)
    # A minute at 200 W, for a ride with an hour of moving time and an FTP of 250.
    server.reply(
        [{"type": "time", "data": list(range(60))}, {"type": "watts", "data": [200.0] * 60}]
    )

    response = api.post(STREAMS)

    assert response.json()["model"] == {"computed": 1, "pending": 0}
    assert api.get(STATUS).json()["model_pending"] == 0
    # The series of fitness and fatigue follows: the 21st and today.
    assert api.get(STATUS).json()["daily_load_days"] == 2
    engine = create_engine(migrated_database)
    with engine.connect() as connection:
        watts, load = connection.execute(text("select normalized_watts, load from activity")).one()
    engine.dispose()
    assert (watts, load) == (pytest.approx(200.0), pytest.approx(64.0))


def test_streams_with_nothing_waiting_asks_for_nothing(
    api: TestClient, server: FakeIntervals
) -> None:
    response = api.post(STREAMS)

    assert response.json() == {**NO_STREAMS, "laps": NO_LAPS, "model": NO_MODEL}
    assert server.requests == []


def test_streams_keeps_what_it_fetched_before_intervals_went_down(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_backfill(server, [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    api.post(BACKFILL)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(status=503, text="heart rate 133 for Test Athlete")

    response = api.post(STREAMS)

    assert response.status_code == 502
    assert response.json()["detail"] == "Intervals.icu could not be reached"
    assert api.get(STATUS).json()["streams_pending"] == 1


def test_streams_rate_limit_is_a_503_that_says_when_to_come_back(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_backfill(server, [payloads.TRAINER_RIDE])
    api.post(BACKFILL)
    server.reply(status=429, headers={"Retry-After": "370"})

    response = api.post(STREAMS)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "370"


def test_second_streams_batch_while_one_runs_is_refused(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_backfill(server, [payloads.TRAINER_RIDE])
    api.post(BACKFILL)
    server.requests.clear()
    engine = create_engine(migrated_database)
    with engine.connect() as other:
        wait_for_lock(other, "intervals-streams", whose(engine))

        response = api.post(STREAMS)

    engine.dispose()
    assert response.status_code == 409
    assert response.json()["detail"] == "Streams are already being fetched"
    assert server.requests == []


# --- loads ------------------------------------------------------------------------------

# A minute at 200 W. With the ride's hour of moving time and Intervals.icu's FTP
# of 250, its load is 1 x (200 / 250)^2 x 100 = 64.
A_MINUTE_AT_200_W = [
    {"type": "time", "data": list(range(60))},
    {"type": "watts", "data": [200.0] * 60},
]


def serve_a_sync_with_power(
    server: FakeIntervals, trainer_ride: dict[str, Any] = payloads.TRAINER_RIDE
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.OUTDOOR_RIDE, trainer_ride])
    server.reply([payloads.WELLNESS_DAY])


def ride(database_url: str) -> dict[str, Any]:
    """The trainer ride's load, the FTP it was worked out with and whose, and what else matters."""
    engine = create_engine(database_url)
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "select load, load_ftp, load_ftp_source, model_version, updated_at "
                "from activity where intervals_id = :id"
            ),
            {"id": payloads.TRAINER_RIDE["id"]},
        ).one()
    engine.dispose()
    return row._asdict()


def bike_load_on_the_21st(database_url: str) -> float:
    engine = create_engine(database_url)
    with engine.connect() as connection:
        load = connection.execute(
            text("select load from daily_load where sport = 'bike' and local_date = '2026-11-21'")
        ).scalar_one()
    engine.dispose()
    return float(load)


def confirm_an_ftp(database_url: str, value: int, valid_from: str) -> None:
    """An FTP the athlete confirmed, as `thresholds.confirm` stores one: made up."""
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into threshold (id, athlete_id, sport, kind, value, source, valid_from, "
                "confirmed_at) select gen_random_uuid(), id, 'bike', 'ftp', :value, 'manual', "
                ":valid_from, :now from athlete"
            ),
            {"value": value, "valid_from": valid_from, "now": NOW},
        )
    engine.dispose()


def test_after_a_sync_a_ride_has_its_load_and_the_daily_series_holds_it(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync_with_power(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(A_MINUTE_AT_200_W)

    api.post(RUN)

    stored = ride(migrated_database)
    assert stored["load"] == pytest.approx(64.0)
    assert (stored["load_ftp"], stored["load_ftp_source"]) == (250, "intervals")
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(64.0)


def test_a_second_identical_sync_writes_no_load(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync_with_power(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(A_MINUTE_AT_200_W)
    api.post(RUN)
    before = ride(migrated_database)

    serve_a_sync_with_power(server)
    api.post(RUN)

    assert ride(migrated_database) == before


def test_a_sync_brings_in_an_ftp_the_athlete_confirmed(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync_with_power(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(A_MINUTE_AT_200_W)
    api.post(RUN)
    confirm_an_ftp(migrated_database, 200, "2026-11-21")

    # Nothing new at Intervals.icu, and no numbers to compute.
    serve_a_sync_with_power(server)
    response = api.post(RUN)

    assert response.json()["model"] == NO_MODEL
    stored = ride(migrated_database)
    # 1 h x (200 / 200)^2 x 100 = 100.
    assert stored["load"] == pytest.approx(100.0)
    assert (stored["load_ftp"], stored["load_ftp_source"]) == (200, "ours")
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(100.0)


def test_an_ftp_that_holds_from_a_later_day_leaves_the_ride_with_intervals_icus(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync_with_power(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(A_MINUTE_AT_200_W)
    api.post(RUN)
    confirm_an_ftp(migrated_database, 200, "2026-11-22")

    serve_a_sync_with_power(server)
    api.post(RUN)

    stored = ride(migrated_database)
    assert stored["load"] == pytest.approx(64.0)
    assert (stored["load_ftp"], stored["load_ftp_source"]) == (250, "intervals")


def test_an_ftp_changed_at_intervals_icu_moves_the_load_without_computing_the_ride_again(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync_with_power(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(A_MINUTE_AT_200_W)
    api.post(RUN)
    version = ride(migrated_database)["model_version"]

    # The threshold of that day was corrected in Intervals.icu.
    serve_a_sync_with_power(server, {**payloads.TRAINER_RIDE, "icu_ftp": 200})
    response = api.post(RUN)

    assert response.json()["activities_updated"] == 1
    assert response.json()["model"] == NO_MODEL
    stored = ride(migrated_database)
    assert stored["model_version"] == version
    # None of the athlete's FTPs holds: 1 h x (200 / 200)^2 x 100 = 100.
    assert stored["load"] == pytest.approx(100.0)
    assert (stored["load_ftp"], stored["load_ftp_source"]) == (200, "intervals")
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(100.0)


def test_an_ftp_changed_at_intervals_icu_moves_no_load_where_the_athletes_holds(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync_with_power(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(A_MINUTE_AT_200_W)
    api.post(RUN)
    confirm_an_ftp(migrated_database, 240, "2026-11-21")
    serve_a_sync_with_power(server)
    api.post(RUN)
    before = ride(migrated_database)

    serve_a_sync_with_power(server, {**payloads.TRAINER_RIDE, "icu_ftp": 200})
    response = api.post(RUN)

    assert response.json()["model"] == NO_MODEL
    stored = ride(migrated_database)
    assert stored["model_version"] == before["model_version"]
    # The athlete's 240 holds that day: 1 h x (200 / 240)^2 x 100 = 625 / 9.
    assert stored["load"] == before["load"]
    assert stored["load"] == pytest.approx(625 / 9)
    assert (stored["load_ftp"], stored["load_ftp_source"]) == (240, "ours")
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(625 / 9)


def test_the_streams_batch_brings_the_loads_before_the_daily_series(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_backfill(server, [payloads.TRAINER_RIDE])
    api.post(BACKFILL)
    server.reply(A_MINUTE_AT_200_W)

    api.post(STREAMS)

    assert ride(migrated_database)["load"] == pytest.approx(64.0)
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(64.0)


def test_the_loads_are_rebuilt_while_another_batch_computes(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync_with_power(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(A_MINUTE_AT_200_W)
    api.post(RUN)
    confirm_an_ftp(migrated_database, 200, "2026-11-21")
    engine = create_engine(migrated_database)
    with engine.connect() as other:
        wait_for_lock(other, "athlete-model", whose(engine))

        serve_a_sync_with_power(server)
        response = api.post(RUN)

    engine.dispose()
    assert response.json()["model"] is None
    # 1 h x (200 / 200)^2 x 100 = 100.
    assert ride(migrated_database)["load"] == pytest.approx(100.0)
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(100.0)


# --- a day's resting heart rate reaches the heart-rate loads -------------------------------

# An outdoor ride on 21 November, with Intervals.icu's LTHR of 150 and maximum
# of 190 recorded on it.
A_RIDE_BY_HEART_RATE = {
    **payloads.OUTDOOR_RIDE,
    "id": "i300001",
    "start_date_local": "2026-11-21T08:30:00",
    "start_date": "2026-11-21T11:30:00Z",
    "icu_training_load": 70,
    "lthr": 150,
    "athlete_max_hr": 190,
}

# An hour at 160 beats a minute, moving: a sample every 10 seconds.
AN_HOUR_AT_160 = [
    {"type": "time", "data": list(range(0, 3601, 10))},
    {"type": "heartrate", "data": [160] * 361},
    {"type": "distance", "data": [25.0 * n for n in range(361)]},
]


def serve_a_day_resting_at(server: FakeIntervals, resting: int) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([A_RIDE_BY_HEART_RATE])
    server.reply([{**payloads.WELLNESS_DAY, "restingHR": resting}])


def heart_rate_load(database_url: str) -> tuple[Any, ...]:
    engine = create_engine(database_url)
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "select load, load_lthr, load_max_hr, load_rest_hr, load_hr_source "
                "from activity where intervals_id = :id"
            ),
            {"id": A_RIDE_BY_HEART_RATE["id"]},
        ).one()
    engine.dispose()
    return tuple(row)


def test_a_sync_that_changes_a_days_resting_heart_rate_moves_that_days_heart_rate_load(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_day_resting_at(server, 50)
    server.reply(AN_HOUR_AT_160)
    api.post(RUN)
    # No weighting yet: Intervals.icu's load.
    assert heart_rate_load(migrated_database) == (None, None, None, None, None)
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(70.0)
    k = WEIGHTINGS[0]
    engine = create_engine(migrated_database)
    with engine.begin() as connection:
        connection.execute(text("update athlete set hr_weighting = :k"), {"k": k})
    engine.dispose()

    serve_a_day_resting_at(server, 50)
    api.post(RUN)

    # On Intervals.icu's heart rates, stored and not counted: x = 110 / 140
    # and xL = 100 / 140, so 100 x 1.1 x e^(k x 10 / 140).
    assert heart_rate_load(migrated_database) == (
        pytest.approx(110 * math.exp(k * 10 / 140)),
        150,
        190,
        50,
        "intervals",
    )
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(70.0)

    # The watch corrected the morning's resting heart rate.
    serve_a_day_resting_at(server, 60)
    response = api.post(RUN)

    assert response.json()["wellness_updated"] == 1
    assert response.json()["model"] == NO_MODEL
    # x = 100 / 130 and xL = 90 / 130: 100 x 10 / 9 x e^(k x 10 / 130).
    assert heart_rate_load(migrated_database) == (
        pytest.approx(1000 / 9 * math.exp(k * 10 / 130)),
        150,
        190,
        60,
        "intervals",
    )


def test_a_days_resting_heart_rate_reaches_the_series_on_the_athletes_heart_rates(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_day_resting_at(server, 50)
    server.reply(AN_HOUR_AT_160)
    api.post(RUN)
    k = WEIGHTINGS[1]
    engine = create_engine(migrated_database)
    with engine.begin() as connection:
        connection.execute(text("update athlete set hr_weighting = :k"), {"k": k})
        for kind, value in (("lthr", 150), ("max_hr", 190)):
            connection.execute(
                text(
                    "insert into threshold (id, athlete_id, sport, kind, value, source, "
                    "valid_from, confirmed_at) select gen_random_uuid(), id, 'bike', :kind, "
                    ":value, 'manual', '2026-11-01', :now from athlete"
                ),
                {"kind": kind, "value": value, "now": NOW},
            )
    engine.dispose()
    serve_a_day_resting_at(server, 50)
    api.post(RUN)
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(110 * math.exp(k * 10 / 140))

    serve_a_day_resting_at(server, 60)
    api.post(RUN)

    assert heart_rate_load(migrated_database)[3:] == (60, "ours")
    assert bike_load_on_the_21st(migrated_database) == pytest.approx(
        1000 / 9 * math.exp(k * 10 / 130)
    )


# --- an import brings fitness up to date ---------------------------------------------------


def bike_load_on(database_url: str, day: str) -> float | None:
    """The bike series' load on a day; None when the series holds no such day."""
    engine = create_engine(database_url)
    with engine.connect() as connection:
        load = connection.execute(
            text("select load from daily_load where sport = 'bike' and local_date = :day"),
            {"day": day},
        ).scalar_one_or_none()
    engine.dispose()
    return None if load is None else float(load)


def test_an_import_alone_brings_the_daily_series_up_to_date(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_backfill(server, [payloads.TRAINER_RIDE, OLD_RIDE])

    assert api.post(BACKFILL).status_code == 200

    # No call to /sync/streams, so no load of ours: each ride brings the load
    # Intervals.icu sent, `icu_training_load` 62 in TRAINER_RIDE, which
    # OLD_RIDE copies. The trainer ride is on 21 November, the old one on 1 March.
    assert bike_load_on(migrated_database, "2026-11-21") == pytest.approx(62.0)
    assert bike_load_on(migrated_database, "2026-03-01") == pytest.approx(62.0)
    # From 1 March to 22 November 2026, both included: 31 + 30 + 31 + 30 + 31
    # + 31 + 30 + 31 + 22 = 267 days.
    assert api.get(STATUS).json()["daily_load_days"] == 267
    assert [request.url.path.split("/")[-1] for request in server.requests] == [
        "0",
        "activities",
        "wellness",
    ]


def test_an_import_that_accepted_a_deletion_takes_its_load_out_of_the_series(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    # Two rides, on 1 and 2 March, each with Intervals.icu's load of 62.
    # (`march_rides` will not do: its rides share one start instant, so they
    # are copies of one workout and only one counts.)
    history = [
        OLD_RIDE,
        {
            **OLD_RIDE,
            "id": "i200001",
            "start_date_local": "2026-03-02T07:00:00",
            "start_date": "2026-03-02T10:00:00Z",
        },
    ]
    serve_a_backfill(server, history)
    api.post(BACKFILL)
    assert bike_load_on(migrated_database, "2026-03-02") == pytest.approx(62.0)

    serve_a_backfill(server, history[:1])
    response = api.post(BACKFILL, params={"confirm_deletions": 1})

    assert response.json()["activities_deleted"] == 1
    # The ride of 2 March is gone: the series still starts on 1 March, and the
    # 2nd is a day with no load.
    assert bike_load_on(migrated_database, "2026-03-01") == pytest.approx(62.0)
    assert bike_load_on(migrated_database, "2026-03-02") == 0.0


def test_an_import_brings_in_an_ftp_the_athlete_confirmed(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync_with_power(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(A_MINUTE_AT_200_W)
    api.post(RUN)
    confirm_an_ftp(migrated_database, 200, "2026-11-21")

    serve_a_backfill(server, [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    assert api.post(BACKFILL).status_code == 200

    # The loads first, then the series made of them: 1 h x (200 / 200)^2 x 100 = 100.
    stored = ride(migrated_database)
    assert stored["load"] == pytest.approx(100.0)
    assert (stored["load_ftp"], stored["load_ftp_source"]) == (200, "ours")
    assert bike_load_on(migrated_database, "2026-11-21") == pytest.approx(100.0)


def test_a_refused_import_leaves_the_series_as_it_was(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_backfill(server, march_rides(2))
    api.post(BACKFILL)
    # A series out of step with the activities, which any rebuild would put right.
    engine = create_engine(migrated_database)
    with engine.begin() as connection:
        connection.execute(text("delete from daily_load"))
    engine.dispose()

    # Both rides gone, and the import was told to accept none.
    serve_a_backfill(server, [])
    assert api.post(BACKFILL).status_code == 409

    assert api.get(STATUS).json()["daily_load_days"] == 0


# --- status -----------------------------------------------------------------------------


def test_status_before_any_sync(api: TestClient) -> None:
    assert api.get(STATUS).json() == {
        "configured": True,
        "last_succeeded_at": None,
        "last_failed_at": None,
        "last_error": None,
        "last_result": None,
        "last_backfill": None,
        "streams_pending": 0,
        "duplicates": 0,
        "model_pending": 0,
        "daily_load_days": 0,
        "streams_failed": 0,
        "laps_pending": 0,
        "laps_failed": 0,
        "strava_stubs": None,
        "garmin_stubs": None,
        "refused": None,
        "garmin": None,
    }


def test_status_after_a_sync(api: TestClient, server: FakeIntervals) -> None:
    serve_a_sync(server)
    api.post(RUN)

    status = api.get(STATUS).json()

    assert status["configured"] is True
    assert datetime.fromisoformat(status["last_succeeded_at"]) == NOW
    assert status["last_error"] is None
    assert status["refused"] is None
    assert status["last_result"] == {
        **NOTHING,
        "activities_created": 2,
        "wellness_created": 1,
        # The first day it asked about: 14 days before the 22nd.
        "oldest": "2026-11-08",
    }
    # The two rides are on the 21st and the 22nd, and today is the 22nd.
    assert status["daily_load_days"] == 2


def test_status_of_a_sync_remembered_before_its_first_day_was(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_sync(server)
    api.post(RUN)
    engine = create_engine(migrated_database)
    with engine.begin() as connection:
        connection.execute(text("update sync_state set last_result = last_result - 'oldest'"))
    engine.dispose()

    status = api.get(STATUS).json()

    assert status["last_result"] == {
        **NOTHING,
        "activities_created": 2,
        "wellness_created": 1,
        "oldest": None,
    }


def test_status_after_a_failed_sync_keeps_the_last_success(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_sync(server)
    api.post(RUN)

    server.reply(status=503, text="down")
    api.post(RUN)

    status = api.get(STATUS).json()
    assert datetime.fromisoformat(status["last_succeeded_at"]) == NOW
    assert datetime.fromisoformat(status["last_failed_at"]) == NOW
    assert status["last_error"] == "/athlete/0: HTTP 503"


def test_status_after_a_backfill(api: TestClient, server: FakeIntervals) -> None:
    serve_a_backfill(server, [payloads.TRAINER_RIDE, OLD_RIDE])
    api.post(BACKFILL)

    status = api.get(STATUS).json()

    assert status["last_backfill"] == {
        **NOTHING,
        "activities_created": 2,
        "wellness_created": 1,
        "at": "2026-11-22T15:00:00Z",
        "oldest": "2024-11-22",
    }
    assert status["streams_pending"] == 2
    # A backfill is not the 14-day sync, and does not pass for one.
    assert status["last_succeeded_at"] is None
    assert status["last_result"] is None


def test_status_counts_the_activities_whose_streams_were_refused(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_backfill(server, [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    api.post(BACKFILL)
    server.reply(status=404, text="gone")
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    response = api.post(STREAMS)

    assert response.json() == {
        "fetched": 1,
        "failed": 1,
        "pending": 0,
        "laps": NO_LAPS,
        "model": {"computed": 1, "pending": 0},
    }
    status = api.get(STATUS).json()
    assert (status["streams_pending"], status["streams_failed"]) == (0, 1)


# --- the warnings about empty records (spec 7.4) ---------------------------------------------


def test_status_says_when_a_sync_saw_activities_that_came_through_strava(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.STRAVA_STUB])
    server.reply([])
    api.post(RUN)

    assert api.get(STATUS).json()["strava_stubs"] == {"last_sync": 1, "last_backfill": 0}


def test_status_says_when_a_backfill_saw_activities_that_came_through_strava(
    api: TestClient, server: FakeIntervals
) -> None:
    older_stub = {**payloads.STRAVA_STUB, "id": "9000000002"}
    serve_a_backfill(server, [payloads.STRAVA_STUB, older_stub])
    api.post(BACKFILL)

    assert api.get(STATUS).json()["strava_stubs"] == {"last_sync": 0, "last_backfill": 2}


def test_status_has_no_strava_warning_when_none_was_seen(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_sync(server)
    api.post(RUN)
    serve_a_backfill(server, [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    api.post(BACKFILL)

    status = api.get(STATUS).json()
    assert (status["strava_stubs"], status["garmin_stubs"]) == (None, None)


def test_status_says_when_a_sync_saw_empty_garmin_activities_and_does_not_blame_strava(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.GARMIN_STUB])
    server.reply([])
    api.post(RUN)

    status = api.get(STATUS).json()
    assert status["garmin_stubs"] == {"last_sync": 1, "last_backfill": 0}
    assert status["strava_stubs"] is None


def test_status_tells_the_empty_records_of_garmin_from_those_of_strava(
    api: TestClient, server: FakeIntervals
) -> None:
    older_stub = {**payloads.STRAVA_STUB, "id": "9000000002"}
    serve_a_backfill(server, [payloads.GARMIN_STUB, payloads.STRAVA_STUB, older_stub])
    assert api.post(BACKFILL).json()["garmin_stubs"] == 1

    status = api.get(STATUS).json()
    assert status["garmin_stubs"] == {"last_sync": 0, "last_backfill": 1}
    assert status["strava_stubs"] == {"last_sync": 0, "last_backfill": 2}


def test_status_of_runs_remembered_before_garmins_empty_records_were_counted(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.STRAVA_STUB])
    server.reply([])
    api.post(RUN)
    serve_a_backfill(server, [payloads.STRAVA_STUB])
    api.post(BACKFILL)
    engine = create_engine(migrated_database)
    with engine.begin() as connection:
        connection.execute(
            text(
                "update sync_state set last_result = last_result - 'garmin_stubs', "
                "last_backfill = last_backfill - 'garmin_stubs'"
            )
        )
    engine.dispose()

    status = api.get(STATUS).json()

    assert status["last_result"]["garmin_stubs"] == 0
    assert status["last_backfill"]["garmin_stubs"] == 0
    assert status["garmin_stubs"] is None
    assert status["strava_stubs"] == {"last_sync": 1, "last_backfill": 1}


# --- when it cannot run -----------------------------------------------------------------


def test_without_an_api_key_the_sync_says_so(
    make_app_client: Callable[..., TestClient], server: FakeIntervals
) -> None:
    api = make_app_client(intervals_api_key=None)

    for route in (RUN, BACKFILL, STREAMS):
        response = api.post(route)

        assert response.status_code == 409
        # The sentence and nothing else: only a refusal over deletions has a code.
        assert response.json() == {
            "detail": "Intervals.icu is not connected: no API key is set for this account."
        }
    assert api.get(STATUS).json()["configured"] is False
    assert server.requests == []


def test_key_refused_by_intervals_is_a_502_that_says_so(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply({"error": "nope"}, status=401)

    response = api.post(RUN)

    assert response.status_code == 502
    assert response.json()["detail"] == "Intervals.icu did not accept the API key"


def test_intervals_being_down_is_a_502(api: TestClient, server: FakeIntervals) -> None:
    server.reply(status=503, text="down")

    response = api.post(RUN)

    assert response.status_code == 502
    assert response.json()["detail"] == "Intervals.icu could not be reached"


def test_rate_limit_is_a_503_that_says_when_to_come_back(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "370"})

    response = api.post(RUN)

    assert response.status_code == 503
    assert response.headers["retry-after"] == "370"


def test_second_sync_while_one_runs_is_refused(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    engine = create_engine(migrated_database)
    athlete_id = an_athlete(engine, "Test Athlete")
    with engine.connect() as other:
        wait_for_lock(other, "intervals-sync", athlete_id)

        response = api.post(RUN)

    engine.dispose()
    assert response.status_code == 409
    assert response.json() == {"detail": "A sync is already running"}
    assert server.requests == []


def test_backfill_while_a_sync_runs_is_refused(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    engine = create_engine(migrated_database)
    athlete_id = an_athlete(engine, "Test Athlete")
    with engine.connect() as other:
        wait_for_lock(other, "intervals-sync", athlete_id)

        response = api.post(BACKFILL)

    engine.dispose()
    assert response.status_code == 409
    assert response.json() == {"detail": "A sync is already running"}
    assert server.requests == []


def test_error_replies_do_not_carry_what_intervals_sent(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(status=500, text="resting HR 47 for Test Athlete")

    response = api.post(RUN)

    assert "Test Athlete" not in response.text
    assert "47" not in response.text


# --- how it describes itself -------------------------------------------------------------


def test_the_api_names_the_refusal_over_deletions_and_its_counts(api: TestClient) -> None:
    described = api.get("/api/openapi.json").json()

    for route in (RUN, BACKFILL):
        refused = described["paths"][route]["post"]["responses"]["409"]
        assert refused["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/DeletionsRefused"
        }
        assert "`detail` alone" in refused["description"]
    # Fetching streams never refuses over deletions.
    streams = described["paths"][STREAMS]["post"]["responses"]["409"]
    assert "DeletionsRefused" not in str(streams)
    schemas = described["components"]["schemas"]
    assert set(schemas["DeletionsRefused"]["properties"]) == {"detail", "code", "deletions"}
    assert set(schemas["Deletions"]["properties"]) == {
        "gone",
        "stored",
        "oldest",
        "newest",
        "first_gone",
        "last_gone",
    }


# --- a pool swim's laps (step A3 of stage 5) ----------------------------------------------------

SWIMS = [payloads.SWIM_LAPS_AS_SETS, payloads.SWIM_REFUSED, payloads.OPEN_WATER_SWIM]


def serve_the_swims_streams(server: FakeIntervals) -> None:
    # The open-water swim is the newest, then the sets, then the refused one: none has streams.
    for _ in SWIMS:
        server.reply([])


def test_streams_goes_on_to_the_laps_of_pool_swims_and_status_counts_them(
    api: TestClient, server: FakeIntervals
) -> None:
    serve_a_backfill(server, SWIMS)
    api.post(BACKFILL)
    before = api.get(STATUS).json()
    server.requests.clear()
    serve_the_swims_streams(server)
    server.reply(payloads.INTERVALS_AS_SETS)
    server.reply({"error": "Invented pool swim refused"}, status=404)

    response = api.post(STREAMS)

    assert (before["laps_pending"], before["laps_failed"]) == (2, 0)
    assert response.status_code == 200
    assert response.json()["laps"] == {"fetched": 1, "failed": 1, "pending": 0}
    # The streams first, then the laps of the two pool swims, the newer first.
    assert [request.url.path.rsplit("/", 1)[-1] for request in server.requests] == [
        "streams",
        "streams",
        "streams",
        "intervals",
        "intervals",
    ]
    assert server.requests[3].url.path == "/api/v1/activity/i700002/intervals"
    status = api.get(STATUS).json()
    assert (status["laps_pending"], status["laps_failed"]) == (0, 1)


def test_a_sync_fetches_the_laps_of_the_pool_swims_it_brought_in(
    api: TestClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply(SWIMS)
    server.reply([payloads.WELLNESS_DAY])
    serve_the_swims_streams(server)
    server.reply(payloads.INTERVALS_AS_SETS)
    server.reply(payloads.INTERVALS_NONE)

    response = api.post(RUN)

    assert response.status_code == 200
    assert response.json()["laps"] == {"fetched": 2, "failed": 0, "pending": 0}


def test_the_laps_have_only_what_the_streams_left_of_the_batchs_time(
    api: TestClient, server: FakeIntervals, monkeypatch: pytest.MonkeyPatch
) -> None:
    serve_a_backfill(server, SWIMS)
    api.post(BACKFILL)
    serve_the_swims_streams(server)
    # No time at all: the streams still do their one activity each, the laps none.
    monkeypatch.setattr("app.api.sync.BATCH_SECONDS", 0.0)

    response = api.post(STREAMS)

    assert response.json()["laps"] == {"fetched": 0, "failed": 0, "pending": 2}
    assert "intervals" not in {request.url.path.rsplit("/", 1)[-1] for request in server.requests}


def test_a_batch_says_nothing_of_the_laps_while_another_fetches_them(
    api: TestClient, server: FakeIntervals, migrated_database: str
) -> None:
    serve_a_backfill(server, SWIMS)
    api.post(BACKFILL)
    serve_the_swims_streams(server)
    engine = create_engine(migrated_database)
    with engine.connect() as other:
        wait_for_lock(other, "intervals-laps", whose(engine))

        streams = api.post(STREAMS)
        serve_a_backfill(server, SWIMS)
        run = api.post(RUN)

    engine.dispose()
    assert (streams.status_code, streams.json()["laps"]) == (200, None)
    assert (run.status_code, run.json()["laps"]) == (200, None)


# --- the tries at Garmin's door -----------------------------------------------------------


def add_tries(database_url: str, came_of: list[tuple[str | None, int | None]]) -> None:
    """One try of the owner's a day, the newest first and at NOW."""
    engine = create_engine(database_url)
    with Session(engine) as session, session.begin():
        owner = session.scalars(select(Account.id).where(Account.owner)).one()
        session.add_all(
            GarminTry(
                account_id=owner,
                tried_at=NOW - timedelta(days=days),
                outcome=outcome,
                status_code=status_code,
            )
            for days, (outcome, status_code) in enumerate(came_of)
        )
    engine.dispose()


def test_with_a_garmin_key_and_no_try_yet_the_status_says_none(
    make_app_client: Callable[..., TestClient],
) -> None:
    api = make_app_client(garmin_api_key="made-up-garmin-key")

    answer = api.get(STATUS)

    assert answer.json()["garmin"] == {
        "granted": 0,
        "counted": 0,
        "tries": [],
        "fetch": None,
        "key_ends": None,
        "key_warning": None,
    }
    assert "made-up-garmin-key" not in answer.text


def test_the_status_counts_only_the_tries_that_say_something_about_the_server(
    make_app_client: Callable[..., TestClient], migrated_database: str
) -> None:
    api = make_app_client(garmin_api_key="made-up-garmin-key")
    api.get(STATUS)
    came_of: list[tuple[str | None, int | None]] = [
        (None, None),
        ("granted", 200),
        ("wrong_key", 401),
        ("refused", 500),
        ("rate_limited", 429),
        ("unreachable", None),
        ("other", 404),
    ]
    add_tries(migrated_database, came_of)

    garmin = api.get(STATUS).json()["garmin"]

    # A wrong key and a try with no answer say nothing of whether the server is let in.
    assert (garmin["granted"], garmin["counted"]) == (1, 5)
    assert [(one["outcome"], one["status_code"]) for one in garmin["tries"]] == came_of
    assert [datetime.fromisoformat(one["at"]) for one in garmin["tries"]] == [
        NOW - timedelta(days=days) for days in range(7)
    ]


def test_the_status_shows_and_counts_the_last_14_tries(
    make_app_client: Callable[..., TestClient], migrated_database: str
) -> None:
    api = make_app_client(garmin_api_key="made-up-garmin-key")
    api.get(STATUS)
    add_tries(migrated_database, [("refused", 500), *[("granted", 200)] * 15])

    garmin = api.get(STATUS).json()["garmin"]

    assert (garmin["granted"], garmin["counted"], len(garmin["tries"])) == (13, 14, 14)


def test_once_the_garmin_key_is_gone_the_status_says_nothing_of_the_tries(
    api: TestClient, migrated_database: str
) -> None:
    api.get(STATUS)
    add_tries(migrated_database, [("granted", 200)])

    assert api.get(STATUS).json()["garmin"] is None


# --- what Garmin lists, and when its key ends ----------------------------------------------

NO_COUNTS = {
    "listed": 0,
    "here_already": 0,
    "from_garmin": 0,
    "unread": 0,
    "waiting": 0,
    "added": 0,
    "days_filled": 0,
}


def add_fetch(
    database_url: str, ended: str | None, began_at: datetime = NOW, **counts: int
) -> None:
    """One run of the owner's fetch from Garmin, a minute long when it ended."""
    engine = create_engine(database_url)
    with Session(engine) as session, session.begin():
        session.add(
            GarminFetch(
                account_id=session.scalars(select(Account.id).where(Account.owner)).one(),
                began_at=began_at,
                ended_at=None if ended is None else began_at + timedelta(minutes=1),
                ended=ended,
                **counts,
            )
        )
    engine.dispose()


def test_the_status_shows_the_newest_fetch_from_garmin(
    make_app_client: Callable[..., TestClient], migrated_database: str
) -> None:
    api = make_app_client(garmin_api_key="made-up-garmin-key")
    api.get(STATUS)
    counts = {
        # Seven values, the first not the sum of the four parts a screen might add up.
        "listed": 23,
        "here_already": 11,
        "from_garmin": 5,
        "unread": 2,
        "waiting": 3,
        "added": 4,
        "days_filled": 7,
    }
    add_fetch(migrated_database, "done", NOW, **counts)
    add_fetch(migrated_database, "other", NOW - timedelta(hours=3), listed=4)

    fetch = api.get(STATUS).json()["garmin"]["fetch"]

    assert datetime.fromisoformat(fetch.pop("at")) == NOW
    assert fetch == {"ended": "done", "counts_known": True, **counts}


@pytest.mark.parametrize(
    ("ended", "known"),
    [
        ("done", True),
        ("busy", True),
        ("out_of_time", True),
        ("rate_limited", False),
        ("unauthorized", False),
        ("unreachable", False),
        ("other", False),
        (None, False),
    ],
)
def test_counts_of_a_fetch_that_may_not_have_read_the_list_are_not_known(
    make_app_client: Callable[..., TestClient],
    migrated_database: str,
    ended: str | None,
    known: bool,
) -> None:
    api = make_app_client(garmin_api_key="made-up-garmin-key")
    api.get(STATUS)
    add_fetch(migrated_database, ended)

    fetch = api.get(STATUS).json()["garmin"]["fetch"]

    del fetch["at"]
    assert fetch == {"ended": ended, "counts_known": known, **NO_COUNTS}


@pytest.mark.parametrize("ended", ["rate_limited", "unauthorized", "unreachable", "other"])
def test_counts_of_a_fetch_that_read_the_list_are_known_however_it_ended(
    make_app_client: Callable[..., TestClient], migrated_database: str, ended: str
) -> None:
    api = make_app_client(garmin_api_key="made-up-garmin-key")
    api.get(STATUS)
    add_fetch(migrated_database, ended, listed=1, here_already=1)

    fetch = api.get(STATUS).json()["garmin"]["fetch"]

    assert (fetch["ended"], fetch["counts_known"], fetch["listed"]) == (ended, True, 1)


def test_counts_of_a_fetch_that_has_not_ended_are_not_known(
    make_app_client: Callable[..., TestClient], migrated_database: str
) -> None:
    # As a run leaves its row between the list and its end: `waiting` is not written yet.
    api = make_app_client(garmin_api_key="made-up-garmin-key")
    api.get(STATUS)
    add_fetch(migrated_database, None, listed=9, here_already=7)

    fetch = api.get(STATUS).json()["garmin"]["fetch"]

    assert (fetch["ended"], fetch["counts_known"], fetch["listed"]) == (None, False, 9)


@pytest.mark.parametrize(
    ("days", "warning"), [(15, None), (14, "soon"), (0, "soon"), (-1, "ended")]
)
def test_the_status_warns_from_14_days_before_the_garmin_key_ends(
    make_app_client: Callable[..., TestClient], days: int, warning: str | None
) -> None:
    # No athlete yet: today is the server's, in UTC.
    ends = NOW.date() + timedelta(days=days)
    api = make_app_client(garmin_api_key="made-up-garmin-key", garmin_key_ends=ends)

    answer = api.get(STATUS)

    garmin = answer.json()["garmin"]
    assert (garmin["key_ends"], garmin["key_warning"]) == (ends.isoformat(), warning)
    assert "made-up-garmin-key" not in answer.text


def test_the_garmin_key_ends_on_the_athletes_calendar(
    make_app_client: Callable[..., TestClient], server: FakeIntervals
) -> None:
    api = make_app_client(garmin_api_key="made-up-garmin-key", garmin_key_ends=date(2026, 11, 22))
    serve_a_sync(server)
    assert api.post(RUN).is_success
    # Past midnight in UTC, and still the evening of the 22nd where the athlete is.
    api.app.state.clock = lambda: datetime(2026, 11, 23, 2, 0, tzinfo=UTC)  # type: ignore[attr-defined]

    assert api.get(STATUS).json()["garmin"]["key_warning"] == "soon"


def test_without_a_garmin_key_the_status_says_nothing_of_the_fetch_nor_of_its_end(
    make_app_client: Callable[..., TestClient], migrated_database: str
) -> None:
    api = make_app_client(garmin_key_ends=NOW.date())
    api.get(STATUS)
    add_fetch(migrated_database, "done", listed=1, here_already=1)

    assert api.get(STATUS).json()["garmin"] is None
