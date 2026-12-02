"""Events on the athlete's Intervals.icu calendar (spec 14.2).

Every request goes to the replaying stand-in (`tests/ingestion/fake.py`); nothing
here reaches the real Intervals.icu.
"""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any, Literal

import httpx2
import pytest
from pydantic import ValidationError

from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsClient,
    IntervalsRateLimited,
    IntervalsRequestError,
    IntervalsUnavailable,
    IntervalsUnexpectedResponse,
    IntervalsWritesOff,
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


def test_an_event_over_several_days_has_its_end(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # A note over a holiday, made up: it covers the days from its start to its end.
    server.reply(
        [
            {**payloads.NOTE_EVENT, "end_date_local": "2027-02-04T00:00:00"},
            payloads.NOTE_EVENT,
            payloads.EVENT,
        ]
    )

    over_days, without_end, with_null_end = client.list_events(oldest=FEB_1, newest=FEB_14)

    assert over_days.end_date_local == datetime(2027, 2, 4, 0, 0, 0)
    assert without_end.end_date_local is None
    assert with_null_end.end_date_local is None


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


# --- the calls that write ------------------------------------------------------------------


@pytest.fixture
def writer(make_client: Callable[..., IntervalsClient]) -> IntervalsClient:
    """A client built to send writes, to the stand-in."""
    return make_client(allow_writes=True)


def sent_json(request: httpx2.Request) -> Any:
    return json.loads(request.content)


def test_upsert_on_external_id_sends_the_events_and_the_three_flags(
    writer: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([payloads.EVENT])

    (event,) = writer.upsert_events([full_event()], match="external_id")

    request = server.last_request
    assert request.method == "POST"
    assert request.url.path == "/api/v1/athlete/0/events/bulk"
    assert dict(request.url.params) == {
        "upsert": "true",
        "upsertOnUid": "false",
        "updatePlanApplied": "false",
    }
    assert request.headers["content-type"] == "application/json"
    assert sent_json(request) == [full_event().to_payload()]
    assert (event.id, event.external_id, event.training_load) == (
        4201,
        "made-up-session-0001",
        64,
    )
    assert len(server.requests) == 1


def test_upsert_on_uid_sends_the_three_flags_the_other_way(
    writer: IntervalsClient, server: FakeIntervals
) -> None:
    event = EventToSend(
        start_date_local=datetime(2027, 2, 1, 7, 0),
        type="Ride",
        name="Invented",
        description="- 1h 60%",
        uid="00000000-0000-4000-8000-000000000001",
    )
    server.reply([payloads.EVENT, payloads.NOTE_EVENT])

    replies = writer.upsert_events([event, event], match="uid")

    request = server.last_request
    assert request.method == "POST"
    assert request.url.path == "/api/v1/athlete/0/events/bulk"
    assert dict(request.url.params) == {
        "upsert": "false",
        "upsertOnUid": "true",
        "updatePlanApplied": "false",
    }
    assert sent_json(request) == [event.to_payload(), event.to_payload()]
    assert [reply.id for reply in replies] == [4201, 4202]


def test_writes_use_the_athlete_the_client_was_built_with(
    make_client: Callable[..., IntervalsClient], server: FakeIntervals
) -> None:
    client = make_client(athlete_id="i0001", allow_writes=True)
    server.reply([payloads.EVENT])
    server.reply(payloads.BULK_DELETED)
    server.reply(payloads.EVENT)
    server.reply({})

    client.upsert_events([full_event()], match="external_id")
    client.delete_events_by_id([4201])
    client.update_event(4201, full_event())
    client.delete_event(4201)

    assert [request.url.path for request in server.requests] == [
        "/api/v1/athlete/i0001/events/bulk",
        "/api/v1/athlete/i0001/events/bulk-delete",
        "/api/v1/athlete/i0001/events/4201",
        "/api/v1/athlete/i0001/events/4201",
    ]


@pytest.mark.parametrize(
    ("match", "missing"),
    [
        ("external_id", {"external_id": None}),
        ("external_id", {"external_id": ""}),
        ("uid", {"uid": None}),
        ("uid", {"uid": ""}),
    ],
)
def test_an_event_without_what_it_is_matched_on_is_not_sent(
    writer: IntervalsClient,
    server: FakeIntervals,
    match: Literal["external_id", "uid"],
    missing: dict[str, Any],
) -> None:
    lacking = full_event().model_copy(update=missing)

    with pytest.raises(ValueError, match=match):
        writer.upsert_events([full_event(), lacking], match=match)

    assert server.requests == []


def test_upserting_nothing_sends_nothing(writer: IntervalsClient, server: FakeIntervals) -> None:
    assert writer.upsert_events([], match="external_id") == []
    assert server.requests == []


def test_a_reply_to_an_upsert_of_the_wrong_shape_is_reported_as_such(
    writer: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({"not": "a list"})

    with pytest.raises(IntervalsUnexpectedResponse, match="POST /athlete/0/events/bulk"):
        writer.upsert_events([full_event()], match="external_id")


def test_delete_by_external_id_sends_one_entry_per_event(
    writer: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.BULK_DELETED)

    deleted = writer.delete_events_by_external_id(["made-up-session-0001", "made-up-session-0002"])

    request = server.last_request
    assert request.method == "PUT"
    assert request.url.path == "/api/v1/athlete/0/events/bulk-delete"
    assert dict(request.url.params) == {}
    # Never both keys in one entry: the API would use external_id and ignore the id.
    assert sent_json(request) == [
        {"external_id": "made-up-session-0001"},
        {"external_id": "made-up-session-0002"},
    ]
    assert deleted == 2


def test_delete_by_id_sends_one_entry_per_event(
    writer: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply({"eventsDeleted": 1})

    deleted = writer.delete_events_by_id([4201, 4202])

    request = server.last_request
    assert request.method == "PUT"
    assert request.url.path == "/api/v1/athlete/0/events/bulk-delete"
    assert dict(request.url.params) == {}
    assert sent_json(request) == [{"id": 4201}, {"id": 4202}]
    assert deleted == 1


def test_deleting_nothing_sends_nothing(writer: IntervalsClient, server: FakeIntervals) -> None:
    assert writer.delete_events_by_external_id([]) == 0
    assert writer.delete_events_by_id([]) == 0
    assert server.requests == []


@pytest.mark.parametrize("external_ids", [["made-up-session-0001", ""], "made-up-session-0001"])
def test_an_empty_or_unlisted_external_id_is_not_sent(
    writer: IntervalsClient, server: FakeIntervals, external_ids: Any
) -> None:
    # A bare string would otherwise be read as one external id per character.
    with pytest.raises(ValueError, match="external"):
        writer.delete_events_by_external_id(external_ids)

    assert server.requests == []


@pytest.mark.parametrize(
    "reply",
    [{}, {"eventsDeleted": "2"}, {"eventsDeleted": True}, {"eventsDeleted": 2.5}, [2], None],
)
def test_a_bulk_delete_reply_without_a_count_is_reported_as_such(
    writer: IntervalsClient, server: FakeIntervals, reply: object
) -> None:
    server.reply(reply)

    with pytest.raises(IntervalsUnexpectedResponse, match="PUT /athlete/0/events/bulk-delete"):
        writer.delete_events_by_id([4201])


def test_update_event_sends_the_event_to_its_own_path(
    writer: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.EVENT)

    event = writer.update_event(4201, full_event())

    request = server.last_request
    assert request.method == "PUT"
    assert request.url.path == "/api/v1/athlete/0/events/4201"
    assert dict(request.url.params) == {}
    assert sent_json(request) == full_event().to_payload()
    assert (event.id, event.name) == (4201, "Invented tempo session")


def test_delete_event_sends_no_query_at_all(writer: IntervalsClient, server: FakeIntervals) -> None:
    # Never `others` (which deletes the events added at the same time) and never
    # `notBefore`.
    server.reply({"anything": "at all"})

    writer.delete_event(4201)

    request = server.last_request
    assert request.method == "DELETE"
    assert str(request.url) == "https://intervals.icu/api/v1/athlete/0/events/4201"
    assert request.content == b""


@pytest.mark.parametrize("status", [200, 204])
def test_delete_event_does_not_read_the_reply(
    writer: IntervalsClient, server: FakeIntervals, status: int
) -> None:
    server.reply(status=status, text="not JSON")

    writer.delete_event(4201)

    assert len(server.requests) == 1


BAD_EVENT_IDS = [0, -1, True, False, "4201", 4201.0, None]


@pytest.mark.parametrize("bad", BAD_EVENT_IDS)
def test_an_event_id_must_be_a_positive_whole_number(
    writer: IntervalsClient, server: FakeIntervals, bad: Any
) -> None:
    # The calls that change every event of a period are the by-id paths without
    # the id. No path may end at /events.
    with pytest.raises(ValueError, match="event id"):
        writer.update_event(bad, full_event())
    with pytest.raises(ValueError, match="event id"):
        writer.delete_event(bad)
    with pytest.raises(ValueError, match="event id"):
        writer.delete_events_by_id([4201, bad])

    assert server.requests == []


# --- how a write is sent --------------------------------------------------------------------

WRITES: dict[str, Callable[[IntervalsClient], object]] = {
    "upsert on external_id": lambda c: c.upsert_events([full_event()], match="external_id"),
    "upsert on uid": lambda c: c.upsert_events([full_event()], match="uid"),
    "delete by external_id": lambda c: c.delete_events_by_external_id(["made-up-session-0001"]),
    "delete by id": lambda c: c.delete_events_by_id([4201]),
    "update": lambda c: c.update_event(4201, full_event()),
    "delete one": lambda c: c.delete_event(4201),
}

WHERE = {
    "upsert on external_id": "POST /athlete/0/events/bulk",
    "upsert on uid": "POST /athlete/0/events/bulk",
    "delete by external_id": "PUT /athlete/0/events/bulk-delete",
    "delete by id": "PUT /athlete/0/events/bulk-delete",
    "update": "PUT /athlete/0/events/4201",
    "delete one": "DELETE /athlete/0/events/4201",
}


@pytest.mark.parametrize("write", sorted(WRITES))
def test_a_client_not_built_to_write_refuses_each_write(
    client: IntervalsClient, server: FakeIntervals, write: str
) -> None:
    with pytest.raises(IntervalsWritesOff) as error:
        WRITES[write](client)

    assert str(error.value) == (
        f"{WHERE[write]}: writes to Intervals.icu are off (ALLOW_INTERVALS_WRITES)"
    )
    assert server.requests == []


@pytest.mark.parametrize("write", sorted(WRITES))
def test_a_429_on_a_write_is_handed_back_at_once(
    writer: IntervalsClient, server: FakeIntervals, write: str
) -> None:
    # Even a short wait is not slept through: a write is sent once.
    server.reply(status=429, headers={"Retry-After": "7"})

    with pytest.raises(IntervalsRateLimited) as error:
        WRITES[write](writer)

    assert error.value.retry_after_seconds == 7
    assert str(error.value) == f"{WHERE[write]}: rate limited, retry after 7 s"
    assert server.sleeps == []
    assert len(server.requests) == 1


@pytest.mark.parametrize("write", sorted(WRITES))
@pytest.mark.parametrize("status", [500, 502, 503])
def test_a_server_error_on_a_write_is_unavailable_and_not_sent_again(
    writer: IntervalsClient, server: FakeIntervals, write: str, status: int
) -> None:
    server.reply(status=status, text="upstream trouble")

    with pytest.raises(IntervalsUnavailable) as error:
        WRITES[write](writer)

    assert str(error.value) == f"{WHERE[write]}: HTTP {status}"
    assert len(server.requests) == 1


@pytest.mark.parametrize("write", sorted(WRITES))
@pytest.mark.parametrize(
    "failure", [httpx2.ReadTimeout("too slow"), httpx2.ConnectError("no route")]
)
def test_a_write_that_fails_on_the_way_is_unavailable_and_not_sent_again(
    writer: IntervalsClient, server: FakeIntervals, write: str, failure: Exception
) -> None:
    server.fail_with(failure)

    with pytest.raises(IntervalsUnavailable) as error:
        WRITES[write](writer)

    assert str(error.value) == f"{WHERE[write]}: {type(failure).__name__}"
    assert len(server.requests) == 1


@pytest.mark.parametrize("write", sorted(WRITES))
def test_a_rejected_key_on_a_write_is_an_auth_error(
    writer: IntervalsClient, server: FakeIntervals, write: str
) -> None:
    server.reply({"error": "nope"}, status=401)

    with pytest.raises(IntervalsAuthError, match=WHERE[write]):
        WRITES[write](writer)

    assert len(server.requests) == 1


@pytest.mark.parametrize("write", sorted(WRITES))
@pytest.mark.parametrize("status", [404, 422])
def test_a_refused_write_carries_its_status(
    writer: IntervalsClient, server: FakeIntervals, write: str, status: int
) -> None:
    server.reply({"error": "no"}, status=status)

    with pytest.raises(IntervalsRequestError) as error:
        WRITES[write](writer)

    assert error.value.status_code == status
    assert str(error.value) == f"{WHERE[write]}: HTTP {status}"
    assert len(server.requests) == 1


@pytest.mark.parametrize("write", sorted(WRITES))
def test_a_write_answered_with_a_redirect_is_not_done(
    writer: IntervalsClient, server: FakeIntervals, write: str
) -> None:
    # Only 200 to 299 is a success for a write. A redirect is neither followed nor
    # sent again, and its body is not read into the error.
    server.reply(
        {"error": "Invented tempo session made-up-session-0001 moved"},
        status=302,
        headers={"Location": "https://intervals.icu/api/v1/athlete/0/events"},
    )

    with pytest.raises(IntervalsUnexpectedResponse) as error:
        WRITES[write](writer)

    assert str(error.value) == f"{WHERE[write]}: HTTP 302"
    text = describe(error.value)
    assert "Invented tempo session" not in text
    assert "made-up-session-0001" not in text
    assert "3x8m" not in text
    assert len(server.requests) == 1
    assert server.sleeps == []


@pytest.mark.parametrize("status", [101, 301, 302, 304, 307])
def test_delete_event_answered_with_anything_but_a_success_raises(
    writer: IntervalsClient, server: FakeIntervals, status: int
) -> None:
    # It does not read the reply, so the status alone says whether it was deleted.
    server.reply(status=status, headers={"Location": "https://intervals.icu/api/v1/"})

    with pytest.raises(
        IntervalsUnexpectedResponse, match=f"DELETE /athlete/0/events/4201: HTTP {status}"
    ):
        writer.delete_event(4201)

    assert len(server.requests) == 1


@pytest.mark.parametrize("write", sorted(WRITES))
@pytest.mark.parametrize(
    ("status", "error_type"),
    [(422, IntervalsRequestError), (500, IntervalsUnavailable), (401, IntervalsAuthError)],
)
def test_an_error_of_a_write_holds_neither_body(
    writer: IntervalsClient,
    server: FakeIntervals,
    write: str,
    status: int,
    error_type: type[Exception],
) -> None:
    server.reply({"error": "Invented tempo session made-up-session-0001 is wrong"}, status=status)

    with pytest.raises(error_type) as error:
        WRITES[write](writer)

    text = describe(error.value)
    assert "Invented tempo session" not in text
    assert "made-up-session-0001" not in text
    assert "3x8m" not in text
    assert "00000000-0000-4000-8000-000000000001" not in text


@pytest.mark.parametrize("write", sorted(WRITES))
def test_an_error_of_a_write_that_failed_on_the_way_holds_no_body(
    writer: IntervalsClient, server: FakeIntervals, write: str
) -> None:
    server.fail_with(httpx2.ReadTimeout("too slow"))

    with pytest.raises(IntervalsUnavailable) as error:
        WRITES[write](writer)

    text = describe(error.value)
    assert "Invented tempo session" not in text
    assert "made-up-session-0001" not in text
    assert error.value.__cause__ is None
    assert error.value.__context__ is None


@pytest.mark.parametrize("write", sorted(WRITES))
@pytest.mark.parametrize(
    "failure",
    [
        httpx2.DecodingError("Invented tempo session made-up-session-0001"),
        httpx2.TooManyRedirects("Invented tempo session made-up-session-0001"),
    ],
)
def test_a_write_whose_request_failed_otherwise_is_unavailable_too(
    writer: IntervalsClient, server: FakeIntervals, write: str, failure: Exception
) -> None:
    # Failures of a request that are not transport errors: the write was sent, and
    # it is not known whether it was applied.
    server.fail_with(failure)

    with pytest.raises(IntervalsUnavailable) as error:
        WRITES[write](writer)

    assert str(error.value) == f"{WHERE[write]}: {type(failure).__name__}"
    assert error.value.__cause__ is None
    assert error.value.__context__ is None
    assert "made-up-session-0001" not in describe(error.value)
    assert len(server.requests) == 1
