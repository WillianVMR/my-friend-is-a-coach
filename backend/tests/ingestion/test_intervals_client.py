import base64
import gzip
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from typing import Any

import httpx2
import pytest

from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsClient,
    IntervalsError,
    IntervalsNotConfigured,
    IntervalsRateLimited,
    IntervalsRequestError,
    IntervalsUnavailable,
    IntervalsUnexpectedResponse,
    IntervalsWritesOff,
    RateLimitStatus,
)
from tests.conftest import make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY, FakeIntervals

NOV_1 = date(2026, 11, 1)
NOV_21 = date(2026, 11, 21)


# --- what is sent ---------------------------------------------------------------------


def test_requests_use_basic_auth_with_the_literal_user_api_key(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)

    client.get_athlete()

    expected = base64.b64encode(f"API_KEY:{API_KEY}".encode()).decode()
    assert server.last_request.headers["authorization"] == f"Basic {expected}"


def test_requests_name_a_neutral_client(client: IntervalsClient, server: FakeIntervals) -> None:
    # Intervals.icu sits behind Cloudflare, which may challenge default library
    # user agents. The name says nothing about the athlete or the project.
    server.reply(payloads.ATHLETE)

    client.get_athlete()

    assert server.last_request.headers["user-agent"] == "training-engine/0.1"
    assert server.last_request.headers["accept"] == "application/json"


def test_athlete_0_means_the_owner_of_the_key(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)

    client.get_athlete()

    assert str(server.last_request.url) == "https://intervals.icu/api/v1/athlete/0"


def test_list_activities_asks_for_the_local_date_range(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([])

    client.list_activities(oldest=NOV_1, newest=NOV_21)

    request = server.last_request
    assert request.method == "GET"
    assert request.url.path == "/api/v1/athlete/0/activities"
    assert dict(request.url.params) == {"oldest": "2026-11-01", "newest": "2026-11-21"}


def test_list_wellness_asks_for_the_local_date_range(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([])

    client.list_wellness(oldest=NOV_1, newest=NOV_21)

    request = server.last_request
    assert request.url.path == "/api/v1/athlete/0/wellness"
    assert dict(request.url.params) == {"oldest": "2026-11-01", "newest": "2026-11-21"}


def test_get_activity_streams_names_the_streams_it_wants(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.STREAMS)

    client.get_activity_streams("i100001", types=["watts", "heartrate"])

    request = server.last_request
    assert request.url.path == "/api/v1/activity/i100001/streams"
    assert dict(request.url.params) == {"types": "watts,heartrate"}


def test_get_activity_positions_asks_for_the_time_and_the_positions(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    assert not client.writes_allowed
    server.reply(payloads.POSITIONS_TWO_LISTS)

    client.get_activity_positions("i100002")

    (request,) = server.requests
    assert request.method == "GET"
    assert request.url.path == "/api/v1/activity/i100002/streams"
    assert dict(request.url.params) == {"types": "time,latlng"}


def test_get_activity_streams_without_types_asks_for_whatever_exists(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.STREAMS)

    client.get_activity_streams("i100001")

    assert dict(server.last_request.url.params) == {}


def test_list_activity_power_curves_asks_for_rides_in_a_range_at_given_durations(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ACTIVITY_POWER_CURVES)

    curves = client.list_activity_power_curves(
        "i0001", oldest=NOV_1, newest=NOV_21, secs=[5, 60, 3600]
    )

    request = server.last_request
    # Seen with a real key: this call answers 403 for athlete 0, unlike the
    # others, so it names the athlete.
    assert request.url.path == "/api/v1/athlete/i0001/activity-power-curves"
    assert dict(request.url.params) == {
        "oldest": "2026-11-01",
        "newest": "2026-11-21",
        "type": "Ride",
        "secs": "5,60,3600",
    }
    assert curves.secs == [5, 60, 300, 1200, 3600]
    first, second = curves.curves
    assert (first.id, first.watts) == ("i100001", [603, 395, 300, 251, None])
    assert (second.id, second.watts) == ("i100002", [])


def test_list_sport_settings_path(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply(payloads.SPORT_SETTINGS)

    client.list_sport_settings()

    assert server.last_request.url.path == "/api/v1/athlete/0/sport-settings"


# --- what comes back ------------------------------------------------------------------


def test_athlete(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply(payloads.ATHLETE)

    athlete = client.get_athlete()

    assert (athlete.id, athlete.name, athlete.timezone) == (
        "i0001",
        "Test Athlete",
        "America/Sao_Paulo",
    )


def test_trainer_ride(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply([payloads.TRAINER_RIDE])

    (ride,) = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert ride.id == "i100001"
    assert ride.type == "VirtualRide"
    assert ride.name == "Morning trainer ride"
    assert ride.start_date_local == datetime(2026, 11, 21, 7, 5, 12)
    assert ride.start_date == datetime(2026, 11, 21, 10, 5, 12, tzinfo=UTC)
    assert ride.moving_time == 3600
    assert ride.elapsed_time == 3725
    assert ride.distance == 31250.5
    assert ride.average_watts == 182
    assert ride.weighted_average_watts == 195
    assert ride.average_heartrate == 141
    assert ride.training_load == 62
    assert ride.trainer is True
    assert ride.device_watts is True
    assert ride.source == "ZWIFT"
    assert ride.device_name == "Zwift"
    assert ride.external_id == "zwift-123456"
    assert ride.is_stub is False


def test_activity_keeps_the_payload_it_was_built_from(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # Stored with the activity (spec 6), so later steps can read more fields
    # without fetching everything again.
    server.reply([payloads.TRAINER_RIDE])

    (ride,) = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert ride.raw == payloads.TRAINER_RIDE
    assert "a_field_added_by_the_api_later" not in repr(ride)


def test_ride_without_power_has_no_watts(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply([payloads.OUTDOOR_RIDE])

    (ride,) = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert ride.average_watts is None
    assert ride.weighted_average_watts is None
    assert ride.average_heartrate == 133
    assert ride.trainer is False


def test_strava_import_comes_back_as_a_stub(client: IntervalsClient, server: FakeIntervals) -> None:
    # Spec 7.4: activities that reached Intervals.icu through Strava carry no data.
    server.reply([payloads.STRAVA_STUB, payloads.TRAINER_RIDE])

    stub, ride = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert stub.is_stub is True
    assert stub.id == "9000000001"
    assert stub.source == "STRAVA"
    assert stub.type is None
    assert stub.moving_time is None
    assert ride.is_stub is False


@pytest.mark.parametrize(
    ("record", "empty"),
    [
        (payloads.GARMIN_STUB, True),
        ({**payloads.GARMIN_STUB, "moving_time": 1800}, False),
        ({**payloads.GARMIN_STUB, "elapsed_time": 1800}, False),
        ({**payloads.TRAINER_RIDE, "type": None}, True),
        ({**payloads.TRAINER_RIDE, "start_date_local": None}, True),
    ],
    ids=["no duration", "moving time", "elapsed time", "no type", "no local start"],
)
def test_what_makes_a_record_a_stub(
    client: IntervalsClient, server: FakeIntervals, record: dict[str, Any], empty: bool
) -> None:
    # Spec 7.4, whatever else the record carries.
    server.reply([record])

    [item] = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert item.is_stub is empty


def test_wellness_day(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply([payloads.WELLNESS_DAY, payloads.WELLNESS_EMPTY_DAY])

    full, empty = client.list_wellness(oldest=NOV_1, newest=NOV_21)

    assert full.day == date(2026, 11, 21)
    assert full.resting_hr == 47
    assert full.hrv == 68.5
    assert full.sleep_seconds == 27000
    assert full.sleep_score == 81.0
    # Intervals.icu's own fitness and fatigue, for the stage 1 data check (spec 8.8).
    assert (full.fitness, full.fatigue, full.ramp_rate) == (55.2, 61.7, 1.4)

    assert empty.day == date(2026, 11, 22)
    assert empty.resting_hr is None
    assert empty.hrv is None
    assert empty.sleep_seconds is None


def test_streams_keep_gaps_as_none(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply(payloads.STREAMS)

    watts, heartrate = client.get_activity_streams("i100001", types=["watts", "heartrate"])

    assert watts.type == "watts"
    assert watts.data == [0, 120, 180, None, 200]
    assert heartrate.type == "heartrate"
    assert heartrate.data == [100, 101, 103, 104, 106]


def test_stream_that_is_not_a_plain_number_series_is_listed_without_data(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # Asking for every stream also returns ones this application has no use for,
    # such as positions. They must not make the whole reply unreadable.
    server.reply(
        [
            {"type": "latlng", "data": [[-23.5, -46.6], [-23.5, -46.7]], "valueTypeIsArray": True},
            {"type": "heartrate", "data": [100, 101]},
        ]
    )

    position, heartrate = client.get_activity_streams("i100001")

    assert (position.type, position.data) == ("latlng", None)
    assert heartrate.data == [100, 101]


def test_positions_as_two_lists(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply(payloads.POSITIONS_TWO_LISTS)

    answer = client.get_activity_positions("i100002")

    assert (answer.shape, answer.has_latlng, answer.time_samples) == ("two lists", True, 5)
    assert answer.times == (0, 1, 2, 3, 4)
    assert answer.positions == (
        (0.0001, 0.0011),
        None,
        (0.0003, 0.0013),
        None,
        (0.0005, 0.0015),
    )


def test_positions_as_pairs(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply(payloads.POSITIONS_PAIRS)

    answer = client.get_activity_positions("i100002")

    assert (answer.shape, answer.has_latlng, answer.time_samples) == ("pairs", True, 4)
    assert answer.times == (0, 1, 2, 3)
    assert answer.positions == ((0.0021, 0.0031), None, None, None)


@pytest.mark.parametrize(
    ("sent", "count", "times"),
    [
        ([0, 1.5, None, "2", True], 5, (0, 1.5, None, None, None)),
        ([], 0, ()),
        (None, None, ()),
        ({"0": 1}, None, ()),
    ],
)
def test_the_times_beside_the_positions(
    client: IntervalsClient,
    server: FakeIntervals,
    sent: Any,
    count: int | None,
    times: tuple[float | None, ...],
) -> None:
    server.reply([{"type": "time", "data": sent}])

    answer = client.get_activity_positions("i100002")

    assert (answer.time_samples, answer.times) == (count, times)


def test_neither_the_times_nor_the_positions_are_in_the_repr(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.POSITIONS_TWO_LISTS)

    said = repr(client.get_activity_positions("i100002"))

    assert "times" not in said
    assert "0.00" not in said


def test_an_error_about_positions_carries_no_body(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.POSITIONS_PAIRS, status=422)

    with pytest.raises(IntervalsRequestError) as error:
        client.get_activity_positions("i100002")

    assert "0.00" not in describe(error.value)


def test_sport_settings(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply(payloads.SPORT_SETTINGS)

    ride, run, swim = client.list_sport_settings()

    assert ride.types == ["Ride", "VirtualRide"]
    assert (ride.ftp, ride.indoor_ftp, ride.lthr, ride.max_hr) == (250, 245, 165, 188)
    assert ride.threshold_pace is None
    assert run.types == ["Run"]
    assert run.ftp is None
    assert (run.lthr, run.threshold_pace, run.pace_units) == (172, 4.1, "MINS_KM")
    assert swim.types == ["Swim"]
    assert (swim.lthr, swim.threshold_pace, swim.pace_units) == (None, 1.18, "SECS_100M")


def test_sport_settings_keep_the_names_of_the_fields_that_came_with_a_value(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # So the check can say which fields a group holds that the schema does not read.
    server.reply(payloads.SPORT_SETTINGS)

    ride, run, swim = client.list_sport_settings()

    assert ride.fields_with_a_value == (
        "ftp",
        "hr_zones",
        "id",
        "indoor_ftp",
        "lthr",
        "max_hr",
        "power_zones",
        "types",
    )
    assert run.fields_with_a_value == (
        "id",
        "lthr",
        "max_hr",
        "pace_units",
        "pace_zones",
        "threshold_pace",
        "types",
    )
    assert swim.fields_with_a_value == (
        "id",
        "pace_units",
        "threshold_pace",
        "types",
        "warmup_time",
    )


def test_the_value_of_a_field_the_schema_does_not_read_is_not_kept(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.SPORT_SETTINGS)

    _, run, _ = client.list_sport_settings()

    assert "pace_zones" in run.fields_with_a_value
    assert not hasattr(run, "pace_zones")
    assert run.model_extra is None
    assert "pace_zones" not in run.model_dump()


# --- rate limits (spec 7.1) -------------------------------------------------------------


def test_rate_limit_is_read_from_the_headers(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    assert client.rate_limit is None
    server.reply(
        [],
        headers={"X-RateLimit-Limit": "2500,5000", "X-RateLimit-Remaining": "2493,4871"},
    )

    client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert client.rate_limit == RateLimitStatus(
        window_limit=2500, window_remaining=2493, daily_limit=5000, daily_remaining=4871
    )


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"X-RateLimit-Limit": "2500,5000"},
        {"X-RateLimit-Limit": "soon", "X-RateLimit-Remaining": "plenty"},
        {"X-RateLimit-Limit": "2500", "X-RateLimit-Remaining": "2493"},
    ],
)
def test_missing_or_odd_rate_limit_headers_are_not_an_error(
    client: IntervalsClient, server: FakeIntervals, headers: dict[str, str]
) -> None:
    server.reply([], headers=headers)

    assert client.list_activities(oldest=NOV_1, newest=NOV_21) == []
    assert client.rate_limit is None


def test_429_with_a_short_wait_is_retried_once_after_waiting(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "7"})
    server.reply([payloads.TRAINER_RIDE])

    activities = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert [a.id for a in activities] == ["i100001"]
    assert server.sleeps == [7]
    assert len(server.requests) == 2


def test_429_with_a_long_wait_is_handed_to_the_caller(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # A job should stop and come back later rather than sleep for minutes.
    server.reply(status=429, headers={"Retry-After": "370"})

    with pytest.raises(IntervalsRateLimited) as error:
        client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert error.value.retry_after_seconds == 370
    assert server.sleeps == []
    assert len(server.requests) == 1


def test_429_again_after_waiting_is_not_retried_a_second_time(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "5"})
    server.reply(status=429, headers={"Retry-After": "5"})

    with pytest.raises(IntervalsRateLimited) as error:
        client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert error.value.retry_after_seconds == 5
    assert server.sleeps == [5]
    assert len(server.requests) == 2


@pytest.mark.parametrize("retry_after", [None, "", "soon", "-3"])
def test_429_without_a_usable_retry_after_is_never_retried_blindly(
    client: IntervalsClient, server: FakeIntervals, retry_after: str | None
) -> None:
    server.reply(status=429, headers={} if retry_after is None else {"Retry-After": retry_after})

    with pytest.raises(IntervalsRateLimited) as error:
        client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert error.value.retry_after_seconds is None
    assert server.sleeps == []
    assert len(server.requests) == 1


def test_the_longest_wait_worth_sleeping_through_is_configurable(
    make_client: Callable[..., IntervalsClient], server: FakeIntervals
) -> None:
    client = make_client(max_wait_seconds=600)
    server.reply(status=429, headers={"Retry-After": "370"})
    server.reply([])

    assert client.list_activities(oldest=NOV_1, newest=NOV_21) == []
    assert server.sleeps == [370]


# --- failures ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", [401, 403])
def test_rejected_key_is_an_auth_error(
    client: IntervalsClient, server: FakeIntervals, status: int
) -> None:
    server.reply({"error": "nope"}, status=status)

    with pytest.raises(IntervalsAuthError) as error:
        client.get_athlete()

    assert error.value.status_code == status
    assert str(error.value) == f"/athlete/0: HTTP {status}, the API key was not accepted"


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_server_error_is_unavailable_and_not_retried(
    client: IntervalsClient, server: FakeIntervals, status: int
) -> None:
    server.reply(status=status, text="upstream trouble")

    with pytest.raises(IntervalsUnavailable):
        client.get_athlete()

    assert len(server.requests) == 1


@pytest.mark.parametrize(
    "failure",
    [httpx2.ConnectError("no route"), httpx2.ReadTimeout("too slow"), httpx2.ConnectTimeout("x")],
)
def test_network_failure_is_unavailable(
    client: IntervalsClient, server: FakeIntervals, failure: Exception
) -> None:
    server.fail_with(failure)

    with pytest.raises(IntervalsUnavailable):
        client.get_athlete()


@pytest.mark.parametrize(
    "failure", [httpx2.DecodingError("resting HR 47"), httpx2.TooManyRedirects("resting HR 47")]
)
def test_a_request_that_fails_otherwise_is_unavailable_too(
    client: IntervalsClient, server: FakeIntervals, failure: Exception
) -> None:
    # Not transport errors, but failures of a request all the same: every failure
    # of the client is an IntervalsError.
    server.fail_with(failure)

    with pytest.raises(IntervalsUnavailable) as error:
        client.list_wellness(oldest=NOV_1, newest=NOV_21)

    assert str(error.value) == f"/athlete/0/wellness: {type(failure).__name__}"
    assert error.value.__cause__ is None
    assert error.value.__context__ is None
    assert len(server.requests) == 1


def test_other_client_errors_carry_their_status(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({"error": "no such activity"}, status=404)

    with pytest.raises(IntervalsRequestError) as error:
        client.get_activity_streams("i404")

    assert error.value.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"not": "a list"},
        [{"name": "an activity without an id"}],
        [{"id": "i1", "moving_time": "an hour or so"}],
        ["not an object"],
    ],
)
def test_reply_of_the_wrong_shape_is_reported_as_such(
    client: IntervalsClient, server: FakeIntervals, payload: object
) -> None:
    server.reply(payload)

    with pytest.raises(IntervalsUnexpectedResponse):
        client.list_activities(oldest=NOV_1, newest=NOV_21)


def test_reply_that_is_not_json_is_reported_as_such(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(text="<html>Just a moment...</html>")

    with pytest.raises(IntervalsUnexpectedResponse):
        client.get_athlete()


def test_every_failure_is_an_intervals_error() -> None:
    for error in (
        IntervalsAuthError,
        IntervalsRateLimited,
        IntervalsRequestError,
        IntervalsUnavailable,
        IntervalsUnexpectedResponse,
        IntervalsNotConfigured,
        IntervalsWritesOff,
    ):
        assert issubclass(error, IntervalsError)


# --- nothing private leaks into errors or logs (spec 5.6) -----------------------------------


def describe(error: BaseException) -> str:
    """Everything a log line or traceback would show for this error."""
    chain = [error]
    while (cause := chain[-1].__cause__ or chain[-1].__context__) is not None:
        chain.append(cause)
    return " | ".join(f"{e!r} {e}" for e in chain)


def test_server_error_does_not_carry_the_response_body(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(status=500, text="resting HR 47 for Test Athlete")

    with pytest.raises(IntervalsUnavailable) as error:
        client.list_wellness(oldest=NOV_1, newest=NOV_21)

    assert "47" not in describe(error.value)
    assert "Test Athlete" not in describe(error.value)


def test_wrong_shape_error_names_the_field_but_not_the_values(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([{**payloads.TRAINER_RIDE, "moving_time": "an hour or so"}])

    with pytest.raises(IntervalsUnexpectedResponse) as error:
        client.list_activities(oldest=NOV_1, newest=NOV_21)

    text = describe(error.value)
    assert "moving_time" in text
    assert "an hour or so" not in text
    assert "Morning trainer ride" not in text


def test_api_key_is_never_in_an_error_or_the_client_repr(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({"error": "nope"}, status=401)

    with pytest.raises(IntervalsAuthError) as error:
        client.get_athlete()

    assert API_KEY not in describe(error.value)
    assert API_KEY not in repr(client)


# --- an original file -------------------------------------

# Not a FIT, and not text either: the client says nothing of what a file holds.
FILE = bytes(range(256)) * 40
ENOUGH = 1_000_000


class Pieces(httpx2.SyncByteStream):
    """A reply that comes in pieces, and remembers how much was taken and that it was closed."""

    def __init__(self, *pieces: bytes, then: Exception | None = None) -> None:
        self._pieces = pieces
        self._then = then
        self.taken = 0
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        for piece in self._pieces:
            self.taken += 1
            yield piece
        if self._then is not None:
            raise self._then

    def close(self) -> None:
        self.closed = True


def test_an_original_file_comes_back_as_it_was_sent(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    pieces = Pieces(FILE[:1000], FILE[1000:])
    server.reply(
        stream=pieces,
        headers={"X-RateLimit-Limit": "2500,5000", "X-RateLimit-Remaining": "2493,4871"},
    )

    assert client.get_activity_file("i100001", max_bytes=ENOUGH) == FILE

    request = server.last_request
    assert request.method == "GET"
    assert str(request.url) == "https://intervals.icu/api/v1/activity/i100001/file"
    # The client's own header asks for JSON, which a file is not.
    assert request.headers.get_list("accept") == ["*/*"]
    assert pieces.closed
    assert client.rate_limit == RateLimitStatus(2500, 2493, 5000, 4871)


def test_a_file_may_be_as_long_as_the_limit_and_no_longer(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(stream=Pieces(FILE[:6000], FILE[6000:]))

    assert client.get_activity_file("i100001", max_bytes=len(FILE)) == FILE

    pieces = Pieces(FILE, FILE, FILE)
    server.reply(stream=pieces)
    with pytest.raises(IntervalsUnexpectedResponse) as error:
        client.get_activity_file("i100001", max_bytes=len(FILE) + 1)

    # Stopped at the second piece, the third never asked for.
    assert (pieces.taken, pieces.closed) == (2, True)
    assert str(error.value) == (f"/activity/i100001/file: the file is over {len(FILE) + 1} bytes")
    assert error.value.__context__ is None


def test_the_limit_of_a_file_is_on_what_it_becomes(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # Packed for the way here: the bytes counted are the ones after unpacking.
    packed = gzip.compress(b"0" * 100_000)
    assert len(packed) < 1000
    for limit, fits in ((100_000, True), (99_999, False)):
        pieces = Pieces(packed)
        server.reply(stream=pieces, headers={"Content-Encoding": "gzip"})
        if fits:
            assert client.get_activity_file("i1", max_bytes=limit) == b"0" * 100_000
        else:
            with pytest.raises(IntervalsUnexpectedResponse):
                client.get_activity_file("i1", max_bytes=limit)
        assert pieces.closed


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, IntervalsAuthError),
        (403, IntervalsAuthError),
        (404, IntervalsRequestError),
        (422, IntervalsRequestError),
        (500, IntervalsUnavailable),
        (503, IntervalsUnavailable),
        # Only a 200 is a file.
        (204, IntervalsUnexpectedResponse),
        (206, IntervalsUnexpectedResponse),
        (302, IntervalsUnexpectedResponse),
    ],
)
def test_a_reply_that_is_not_a_file_is_closed_and_says_nothing_of_itself(
    client: IntervalsClient, server: FakeIntervals, status: int, error: type[IntervalsError]
) -> None:
    pieces = Pieces(b"resting HR 47 for Test Athlete")
    server.reply(stream=pieces, status=status, headers={"Location": "https://example.test/47"})

    with pytest.raises(error) as raised:
        client.get_activity_file("i100001", max_bytes=ENOUGH)

    assert str(raised.value).startswith(f"/activity/i100001/file: HTTP {status}")
    assert "47" not in describe(raised.value)
    assert "Athlete" not in describe(raised.value)
    # Not even read.
    assert (pieces.taken, pieces.closed) == (0, True)
    assert len(server.requests) == 1


def test_a_file_waits_for_a_429_as_the_other_reads_do(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    refused = Pieces(b"slow down")
    server.reply(stream=refused, status=429, headers={"Retry-After": "7"})
    server.reply(stream=Pieces(FILE))

    assert client.get_activity_file("i100001", max_bytes=ENOUGH) == FILE

    assert refused.closed
    assert server.sleeps == [7]
    assert [request.headers["accept"] for request in server.requests] == ["*/*", "*/*"]


@pytest.mark.parametrize(("waits", "sleeps"), [(["370"], []), (["5", "5"], [5])])
def test_a_file_over_the_rate_limit_is_handed_to_the_caller(
    client: IntervalsClient, server: FakeIntervals, waits: list[str], sleeps: list[float]
) -> None:
    replies = [Pieces(b"slow down") for _ in waits]
    for pieces, wait in zip(replies, waits, strict=True):
        server.reply(stream=pieces, status=429, headers={"Retry-After": wait})

    with pytest.raises(IntervalsRateLimited) as error:
        client.get_activity_file("i100001", max_bytes=ENOUGH)

    assert error.value.retry_after_seconds == int(waits[-1])
    assert server.sleeps == sleeps
    assert all(pieces.closed for pieces in replies)


@pytest.mark.parametrize(
    "failure", [httpx2.ReadError("resting HR 47"), httpx2.ReadTimeout("resting HR 47")]
)
def test_a_file_cut_on_its_way_is_unavailable(
    client: IntervalsClient, server: FakeIntervals, failure: Exception
) -> None:
    pieces = Pieces(FILE, then=failure)
    server.reply(stream=pieces)

    with pytest.raises(IntervalsUnavailable) as error:
        client.get_activity_file("i100001", max_bytes=ENOUGH)

    assert describe(error.value).count(type(failure).__name__) == 2
    assert "47" not in describe(error.value)
    assert error.value.__context__ is None
    assert pieces.closed


def test_a_file_that_cannot_be_unpacked_is_unavailable(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    pieces = Pieces(b"resting HR 47")
    server.reply(stream=pieces, headers={"Content-Encoding": "gzip"})

    with pytest.raises(IntervalsUnavailable) as error:
        client.get_activity_file("i100001", max_bytes=ENOUGH)

    assert str(error.value) == "/activity/i100001/file: DecodingError"
    assert error.value.__context__ is None
    assert pieces.closed


# --- construction ---------------------------------------------------------------------------


def test_client_is_built_from_settings() -> None:
    settings = make_settings(intervals_api_key="key-from-settings")

    with IntervalsClient.from_settings(settings) as client:
        assert isinstance(client, IntervalsClient)


def test_without_a_key_in_settings_the_client_says_what_is_missing() -> None:
    with pytest.raises(IntervalsNotConfigured, match="INTERVALS_API_KEY"):
        IntervalsClient.from_settings(make_settings())


# --- writes are off unless the client was built to allow them (spec 14.2) -------------------


def test_a_client_refuses_writes_unless_built_to_allow_them(
    make_client: Callable[..., IntervalsClient],
) -> None:
    assert make_client().writes_allowed is False
    assert make_client(allow_writes=True).writes_allowed is True


def test_a_client_from_settings_writes_only_when_the_setting_allows_it() -> None:
    # Built only to read the property: nothing is sent.
    with IntervalsClient.from_settings(make_settings(intervals_api_key="key")) as client:
        assert client.writes_allowed is False

    allowed = make_settings(intervals_api_key="key", allow_intervals_writes=True)
    with IntervalsClient.from_settings(allowed) as client:
        assert client.writes_allowed is True


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH"])
def test_any_request_that_is_not_a_read_is_refused_before_it_is_sent(
    client: IntervalsClient, server: FakeIntervals, method: str
) -> None:
    # The private HTTP object is reached on purpose: the wall sits on it, so a
    # request that skips the client's own methods, or a write method added later
    # that forgets to check, is refused all the same.
    with pytest.raises(IntervalsWritesOff) as error:
        client._http.request(method, "/athlete/0/events", params={"oldest": "2026-11-01"})

    assert str(error.value) == (
        f"{method} /athlete/0/events: writes to Intervals.icu are off (ALLOW_INTERVALS_WRITES)"
    )
    assert server.requests == []


def test_reads_still_work_while_writes_are_off(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)

    assert client.get_athlete().id == "i0001"
    assert len(server.requests) == 1


def test_a_client_allowed_to_write_sends_a_write(
    make_client: Callable[..., IntervalsClient], server: FakeIntervals
) -> None:
    client = make_client(allow_writes=True)
    server.reply({})

    response = client._http.request("PUT", "/athlete/0/events/1", json={"name": "x"})

    assert response.status_code == 200
    assert server.last_request.method == "PUT"
