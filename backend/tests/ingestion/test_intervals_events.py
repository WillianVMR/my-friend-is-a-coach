"""Events on the athlete's Intervals.icu calendar (spec 14.2).

Every request goes to the replaying stand-in (`tests/ingestion/fake.py`); nothing
here reaches the real Intervals.icu.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.ingestion.intervals import (
    IntervalsClient,
    IntervalsRateLimited,
    IntervalsUnexpectedResponse,
)
from app.ingestion.schemas import EventToSend
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals
from tests.ingestion.test_intervals_client import describe

FEB_1 = date(2027, 2, 1)
FEB_14 = date(2027, 2, 14)


# --- listing events -------------------------------------------------------------------


def test_list_events_asks_for_the_days(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply([])

    assert client.list_events(oldest=FEB_1, newest=FEB_14) == []

    request = server.last_request
    assert request.method == "GET"
    assert request.url.path == "/api/v1/athlete/0/events"
    assert dict(request.url.params) == {"oldest": "2027-02-01", "newest": "2027-02-14"}


def test_list_events_asks_for_categories_and_fields_when_given(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([])

    client.list_events(
        oldest=FEB_1,
        newest=FEB_14,
        category=["WORKOUT", "NOTE"],
        fields=["id", "external_id", "start_date_local"],
    )

    assert dict(server.last_request.url.params) == {
        "oldest": "2027-02-01",
        "newest": "2027-02-14",
        "category": "WORKOUT,NOTE",
        "fields": "id,external_id,start_date_local",
    }


def test_list_events_uses_the_athlete_the_client_was_built_with(
    make_client: Callable[..., IntervalsClient], server: FakeIntervals
) -> None:
    server.reply([])

    make_client(athlete_id="i0001").list_events(oldest=FEB_1, newest=FEB_14)

    assert server.last_request.url.path == "/api/v1/athlete/i0001/events"


def test_an_event_is_read_from_the_reply(client: IntervalsClient, server: FakeIntervals) -> None:
    server.reply([payloads.EVENT, payloads.NOTE_EVENT])

    workout, note = client.list_events(oldest=FEB_1, newest=FEB_14)

    assert workout.id == 4201
    assert workout.uid == "00000000-0000-4000-8000-000000000001"
    assert workout.external_id == "made-up-session-0001"
    assert workout.oauth_client_id == 9001
    assert workout.category == "WORKOUT"
    assert workout.type == "Ride"
    assert workout.name == "Invented tempo session"
    assert workout.description == "- 10m 55%\n- 3x8m 88%\n- 10m 50%"
    assert workout.start_date_local == datetime(2027, 2, 1, 7, 0, 0)
    assert workout.indoor is True
    assert workout.moving_time == 3600
    assert workout.training_load == 64
    assert workout.updated == datetime(2026, 12, 2, 10, 15, tzinfo=UTC)

    # Asked for with `fields`, a reply leaves out what is null.
    assert (note.id, note.category, note.name) == (4202, "NOTE", "Invented note")
    assert note.external_id is None
    assert note.indoor is None
    assert note.training_load is None


def test_an_event_keeps_the_record_it_was_built_from(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # So a caller can tell which field names a reply carried.
    server.reply([payloads.EVENT])

    (event,) = client.list_events(oldest=FEB_1, newest=FEB_14)

    assert event.raw == payloads.EVENT
    assert "a_field_added_by_the_api_later" not in repr(event)


@pytest.mark.parametrize(
    "payload",
    [
        {"not": "a list"},
        [{"name": "an event without an id"}],
        [{**payloads.EVENT, "moving_time": "an hour or so"}],
    ],
)
def test_events_of_the_wrong_shape_are_reported_as_such(
    client: IntervalsClient, server: FakeIntervals, payload: object
) -> None:
    server.reply(payload)

    with pytest.raises(IntervalsUnexpectedResponse):
        client.list_events(oldest=FEB_1, newest=FEB_14)


def test_wrong_shape_of_an_event_names_the_field_but_not_the_values(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([{**payloads.EVENT, "moving_time": "an hour or so"}])

    with pytest.raises(IntervalsUnexpectedResponse) as error:
        client.list_events(oldest=FEB_1, newest=FEB_14)

    text = describe(error.value)
    assert "/athlete/0/events" in text
    assert "moving_time" in text
    assert "an hour or so" not in text
    assert "Invented tempo session" not in text
    assert "made-up-session-0001" not in text


def test_listing_events_keeps_the_rule_of_the_reads_on_a_429(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "7"})
    server.reply([payloads.EVENT])

    (event,) = client.list_events(oldest=FEB_1, newest=FEB_14)

    assert event.id == 4201
    assert server.sleeps == [7]
    assert len(server.requests) == 2


def test_listing_events_hands_a_long_wait_to_the_caller(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(status=429, headers={"Retry-After": "370"})

    with pytest.raises(IntervalsRateLimited) as error:
        client.list_events(oldest=FEB_1, newest=FEB_14)

    # A read's error names the path alone, as it always has.
    assert str(error.value) == "/athlete/0/events: rate limited, retry after 370 s"
    assert server.sleeps == []
    assert len(server.requests) == 1


# --- what is sent ------------------------------------------------------------------------


def full_event() -> EventToSend:
    return EventToSend(
        start_date_local=datetime(2027, 2, 1, 7, 0),
        type="Ride",
        name="Invented tempo session",
        description="- 10m 55%\n- 3x8m 88%\n- 10m 50%",
        indoor=True,
        external_id="made-up-session-0001",
        uid="00000000-0000-4000-8000-000000000001",
    )


def test_a_full_event_to_send_is_written_as_the_api_expects() -> None:
    assert full_event().to_payload() == {
        "category": "WORKOUT",
        "start_date_local": "2027-02-01T07:00:00",
        "type": "Ride",
        "name": "Invented tempo session",
        "description": "- 10m 55%\n- 3x8m 88%\n- 10m 50%",
        "indoor": True,
        "external_id": "made-up-session-0001",
        "uid": "00000000-0000-4000-8000-000000000001",
    }


def test_what_an_event_to_send_does_not_say_is_left_out() -> None:
    event = EventToSend(
        start_date_local=datetime(2027, 2, 1, 7, 0, 5, 123456),
        type="Ride",
        name="Invented",
        description="",
    )

    # Seconds always written; no fraction, no zone.
    assert event.to_payload() == {
        "category": "WORKOUT",
        "start_date_local": "2027-02-01T07:00:05",
        "type": "Ride",
        "name": "Invented",
        "description": "",
    }


@pytest.mark.parametrize("zone", [UTC, timezone(timedelta(hours=-3))])
def test_an_event_to_send_takes_only_local_wall_clock_time(zone: timezone) -> None:
    with pytest.raises(ValidationError, match="local wall-clock time"):
        EventToSend(
            start_date_local=datetime(2027, 2, 1, 7, 0, tzinfo=zone),
            type="Ride",
            name="Invented",
            description="",
        )


def test_an_event_to_send_is_a_workout() -> None:
    with pytest.raises(ValidationError, match="category"):
        EventToSend.model_validate(
            {
                "category": "NOTE",
                "start_date_local": datetime(2027, 2, 1, 7, 0),
                "type": "Ride",
                "name": "Invented",
                "description": "",
            }
        )


def test_an_event_to_send_takes_no_field_it_does_not_know() -> None:
    # Nothing reaches the far side by accident, an id least of all: an event's id
    # only ever goes into a path or a delete entry.
    for field in ("id", "colour"):
        with pytest.raises(ValidationError, match=field):
            EventToSend.model_validate(
                {
                    "start_date_local": datetime(2027, 2, 1, 7, 0),
                    "type": "Ride",
                    "name": "Invented",
                    "description": "",
                    field: 1,
                }
            )


def test_an_event_to_send_cannot_be_changed() -> None:
    event = full_event()

    with pytest.raises(ValidationError):
        event.name = "Another"  # type: ignore[misc]
