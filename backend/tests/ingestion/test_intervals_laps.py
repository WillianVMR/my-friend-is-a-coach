"""The read of an activity's intervals, and the fields of a swim's laps on its record.

Stage 5, step A3. Everything here is made up (`payloads.py`).
"""

from datetime import date
from typing import Any

import pytest

from app.ingestion.intervals import (
    IntervalsClient,
    IntervalsRequestError,
    IntervalsUnavailable,
    IntervalsUnexpectedResponse,
)
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals
from tests.ingestion.test_intervals_client import describe

NOV_1 = date(2026, 11, 1)
NOV_21 = date(2026, 11, 21)


def test_the_intervals_of_one_activity_are_a_read_of_its_path(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.INTERVALS_AS_LENGTHS)

    client.get_activity_intervals("i700001")

    request = server.last_request
    assert request.method == "GET"
    assert str(request.url) == "https://intervals.icu/api/v1/activity/i700001/intervals"
    assert request.content == b""


def test_the_intervals_are_read_with_the_fields_they_came_with(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.INTERVALS_AS_SETS)

    answer = client.get_activity_intervals("i700002")

    assert answer.id == "i700002"
    assert answer.analyzed == "2026-11-19T07:44:00Z"
    assert answer.keys_of_the_answer == ("analyzed", "icu_groups", "icu_intervals", "id")
    assert len(answer.icu_groups) == 1
    first, rest = answer.icu_intervals[0], answer.icu_intervals[1]
    assert (first.type, first.label, first.distance, first.moving_time) == (
        "WORK",
        "Invented set label",
        400.0,
        377.3,
    )
    # 377.3 + 7, as the made-up payload has it.
    assert first.elapsed_time == pytest.approx(384.3)
    assert first.average_speed == pytest.approx(400.0 / 377.3)
    assert (first.start_index, first.end_index) == (13, 390)
    assert first.fields_with_a_value == (
        "average_speed",
        "distance",
        "elapsed_time",
        "end_index",
        "label",
        "moving_time",
        "start_index",
        "type",
    )
    # A rest with no distance and no moving time: no speed, no label.
    assert (rest.type, rest.distance, rest.moving_time, rest.average_speed) == (
        "RECOVERY",
        0.0,
        0,
        None,
    )
    assert "label" not in rest.fields_with_a_value


def test_a_field_not_read_is_named_but_its_value_not_kept(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.INTERVALS_AS_LENGTHS)

    first = client.get_activity_intervals("i700001").icu_intervals[0]

    assert "average_heartrate" in first.fields_with_a_value
    assert "131" not in repr(first)


def test_intervals_and_groups_given_as_null_are_none(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({"id": "i700009", "icu_intervals": None, "icu_groups": None})

    answer = client.get_activity_intervals("i700009")

    assert (answer.icu_intervals, answer.icu_groups) == ([], [])
    assert answer.keys_of_the_answer == ("icu_groups", "icu_intervals", "id")


def test_an_answer_with_nothing_but_unknown_keys_reads_as_empty(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({"something_new": 1})

    answer = client.get_activity_intervals("i700009")

    assert answer.icu_intervals == []
    assert answer.id is None
    assert answer.keys_of_the_answer == ("something_new",)


@pytest.mark.parametrize(
    ("field", "sent", "read"),
    [
        ("distance", "25 m", None),
        ("distance", True, None),
        ("moving_time", 24, 24),
        ("moving_time", "slow", None),
        ("start_index", 13.0, 13),
        ("start_index", 13.5, None),
        ("type", 7, None),
        ("label", ["not", "text"], None),
    ],
)
def test_an_odd_value_in_an_interval_is_read_as_none_not_as_an_error(
    client: IntervalsClient, server: FakeIntervals, field: str, sent: Any, read: Any
) -> None:
    server.reply({"icu_intervals": [{field: sent}]})

    (one,) = client.get_activity_intervals("i700009").icu_intervals

    assert getattr(one, field) == read


@pytest.mark.parametrize(
    "payload", [[payloads.INTERVALS_AS_SETS], "intervals", {"icu_intervals": ["not an object"]}]
)
def test_an_answer_of_the_wrong_shape_is_reported_as_such(
    client: IntervalsClient, server: FakeIntervals, payload: object
) -> None:
    server.reply(payload)

    with pytest.raises(IntervalsUnexpectedResponse) as error:
        client.get_activity_intervals("i700002")

    assert "Invented set label" not in describe(error.value)


def test_a_refused_read_carries_its_status_and_not_the_body(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({"error": "Invented set label"}, status=404)

    with pytest.raises(IntervalsRequestError) as error:
        client.get_activity_intervals("i700005")

    assert error.value.status_code == 404
    assert str(error.value) == "/activity/i700005/intervals: HTTP 404"
    assert "Invented" not in describe(error.value)


def test_a_server_error_is_unavailable_and_carries_no_body(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(status=502, text="distance 987.5 for Invented pool swim")

    with pytest.raises(IntervalsUnavailable) as error:
        client.get_activity_intervals("i700003")

    assert "987.5" not in describe(error.value)
    assert len(server.requests) == 1


# --- the record's fields of a swim's laps ----------------------------------------------------


def test_a_pool_swim_record_gives_its_pool_length_lengths_and_lap_count(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([payloads.SWIM_LAPS_AS_SETS])

    (swim,) = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert (swim.pool_length, swim.lengths, swim.icu_lap_count) == (25.0, 58, 7)


def test_a_record_without_them_has_none(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply([payloads.TRAINER_RIDE])

    (ride,) = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert (ride.pool_length, ride.lengths, ride.icu_lap_count) == (None, None, None)


@pytest.mark.parametrize(
    ("record", "read"),
    [
        ({"pool_length": "25m", "lengths": "four", "icu_lap_count": True}, (None, None, None)),
        ({"pool_length": 22.86, "lengths": 40.0, "icu_lap_count": 0}, (22.86, 40, 0)),
        ({"pool_length": 25, "lengths": 40.5, "icu_lap_count": [1]}, (25, None, None)),
    ],
)
def test_odd_values_of_them_are_read_as_none_and_the_record_still_reads(
    client: IntervalsClient, server: FakeIntervals, record: dict[str, Any], read: tuple[Any, ...]
) -> None:
    server.reply([{**payloads.SWIM_REFUSED, **record}])

    (swim,) = client.list_activities(oldest=NOV_1, newest=NOV_21)

    assert (swim.pool_length, swim.lengths, swim.icu_lap_count) == read
    assert swim.distance == 1200.0
