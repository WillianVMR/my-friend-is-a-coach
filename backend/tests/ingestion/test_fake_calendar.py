"""The stand-in calendar (`tests/ingestion/fake_calendar.py`), tried through the real client.

Every client here is connected to the stand-in with `httpx2.MockTransport`; nothing
reaches the real Intervals.icu. Every event is made up. Expected durations are
worked out by hand from the step lines of the description.
"""

import contextlib
import re
from collections.abc import Callable, Iterator
from datetime import date, datetime
from typing import Any

import httpx2
import pytest

from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsClient,
    IntervalsRateLimited,
    IntervalsRequestError,
    IntervalsUnavailable,
    IntervalsUnexpectedResponse,
    IntervalsWritesOff,
    RateLimitStatus,
)
from app.ingestion.schemas import EventToSend
from tests.ingestion import payloads
from tests.ingestion.fake_calendar import FakeCalendar, Fault

FEB_1 = date(2027, 2, 1)
FEB_3 = date(2027, 2, 3)
FEB_4 = date(2027, 2, 4)

# 10 + 5 + 5 minutes of steps: 1200 seconds, and a made-up load of one point a minute.
TWENTY_MINUTES = "Warm-up\n- 10m 50-60%\n- 5m 70-75%\n- 5m 50-60%"
# 15 + 4 + 3 + 10 minutes of steps (the `5x` line is not a step): 1920 seconds.
THIRTY_TWO_MINUTES = "Warm-up\n- 15m 55-70%\n\n5x\n- 4m 106-112%\n- 3m 45-55%\n\n- 10m 50-60%"

OUR_UID = "0000aaaa-0000-4000-8000-000000000001"

LIMITS = {"X-RateLimit-Limit": "2500,5000", "X-RateLimit-Remaining": "2493,4871"}


def session(**changes: Any) -> EventToSend:
    """A made-up planned session, as the application would send it."""
    event = EventToSend(
        start_date_local=datetime(2027, 2, 3, 7, 0),
        type="Ride",
        name="Invented threshold session",
        description=TWENTY_MINUTES,
        indoor=True,
        external_id="made-up-session-0001",
    )
    return event.model_copy(update=changes)


def seed(calendar: FakeCalendar) -> None:
    """The athlete's own events: a note and a workout planned by hand, on the same days."""
    calendar.add(start_date_local="2027-02-03T00:00:00", name="Invented note")
    calendar.add(
        start_date_local="2027-02-03T18:00:00",
        category="WORKOUT",
        type="Run",
        name="Invented easy run",
        description="- 30m 70%",
    )


@pytest.fixture
def make_seeded(
    make_calendar: Callable[..., FakeCalendar],
) -> Iterator[Callable[..., FakeCalendar]]:
    """Calendars holding the athlete's own events; at the end, those are as they were."""
    made: list[FakeCalendar] = []

    def make(**switches: Any) -> FakeCalendar:
        calendar = make_calendar(**switches)
        seed(calendar)
        made.append(calendar)
        return calendar

    yield make
    for calendar in made:
        calendar.assert_own_events_untouched()


@pytest.fixture
def calendar(make_seeded: Callable[..., FakeCalendar]) -> FakeCalendar:
    return make_seeded()


@pytest.fixture
def writer(calendar: FakeCalendar) -> IntervalsClient:
    return calendar.connect(allow_writes=True)


def ours(calendar: FakeCalendar) -> list[dict[str, Any]]:
    """The events on the calendar that are not the athlete's own."""
    own = calendar.own_events()
    return [event for event in calendar.events if event["id"] not in own]


# --- the athlete ---------------------------------------------------------------------------


def test_the_athlete_is_the_made_up_one(calendar: FakeCalendar) -> None:
    athlete = calendar.connect().get_athlete()

    assert (athlete.id, athlete.name, athlete.timezone) == (
        payloads.ATHLETE["id"],
        payloads.ATHLETE["name"],
        payloads.ATHLETE["timezone"],
    )


def test_the_athlete_can_live_in_another_zone(
    make_calendar: Callable[..., FakeCalendar],
) -> None:
    calendar = make_calendar(timezone="Europe/Lisbon")

    assert calendar.connect().get_athlete().timezone == "Europe/Lisbon"


# --- creating and matching on external_id -----------------------------------------------------


def test_an_event_created_by_external_id_is_on_its_day(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    (reply,) = writer.upsert_events([session()], match="external_id")

    assert reply.id > 0
    assert reply.uid
    assert reply.external_id == "made-up-session-0001"
    assert reply.oauth_client_id is None
    assert reply.moving_time == 1200
    assert reply.training_load == 20
    assert reply.indoor is True
    assert reply.start_date_local == datetime(2027, 2, 3, 7, 0)
    assert reply.updated is not None

    (stored,) = ours(calendar)
    assert stored["id"] == reply.id
    assert stored["athlete_id"] == payloads.ATHLETE["id"]
    assert stored["category"] == "WORKOUT"
    assert stored in calendar.events_on(FEB_3)
    assert calendar.events_on(FEB_4) == []

    listed = writer.list_events(oldest=FEB_3, newest=FEB_3)
    assert reply.id in [event.id for event in listed]


def test_ids_count_up_from_a_base(make_calendar: Callable[..., FakeCalendar]) -> None:
    calendar = make_calendar(first_event_id=7001)

    replies = calendar.connect(allow_writes=True).upsert_events(
        [session(), session(external_id="made-up-session-0002")], match="external_id"
    )

    assert [reply.id for reply in replies] == [7001, 7002]
    assert replies[0].uid != replies[1].uid


def test_a_reply_lists_the_events_in_the_order_sent(writer: IntervalsClient) -> None:
    replies = writer.upsert_events(
        [
            session(external_id="made-up-session-0002", name="Second"),
            session(external_id="made-up-session-0001", name="First"),
        ],
        match="external_id",
    )

    assert [reply.name for reply in replies] == ["Second", "First"]


def test_the_duration_is_the_sum_of_the_step_lines(writer: IntervalsClient) -> None:
    replies = writer.upsert_events(
        [
            session(description=THIRTY_TWO_MINUTES),
            # Not steps of minutes: a distance, hours, a line that does not start with
            # `- `, and a repeat written on one line. Only the 10 minutes count.
            session(
                external_id="made-up-session-0002",
                description="- 400mtr 1:33/100m\n- 2h 70% LTHR\nthen - 5m\n- 3x8m 88%\n- 10m 50%",
            ),
            session(external_id="made-up-session-0003", description="No steps at all"),
        ],
        match="external_id",
    )

    assert [reply.moving_time for reply in replies] == [1920, 600, 0]
    assert [reply.training_load for reply in replies] == [32, 10, 0]


def test_sent_again_to_a_calendar_that_matches_it_is_the_same_event(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    (first,) = writer.upsert_events([session()], match="external_id")

    (second,) = writer.upsert_events(
        [session(name="Renamed", description=THIRTY_TWO_MINUTES)], match="external_id"
    )

    assert second.id == first.id
    assert second.uid == first.uid
    assert second.name == "Renamed"
    assert second.moving_time == 1920
    assert second.updated is not None
    assert first.updated is not None
    assert second.updated > first.updated
    (stored,) = ours(calendar)
    assert (stored["id"], stored["name"]) == (first.id, "Renamed")


def test_an_external_id_set_by_another_application_is_not_matched(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    # The API matches only events "created by the same OAuth application"; a
    # personal key belongs to none, so another application's event is never ours.
    theirs = calendar.add(
        start_date_local="2027-02-03T06:00:00",
        category="WORKOUT",
        name="Invented workout from another application",
        external_id="made-up-session-0001",
        oauth_client_id=7001,
    )

    (reply,) = writer.upsert_events([session()], match="external_id")
    deleted = writer.delete_events_by_external_id(["made-up-session-0001"])

    assert reply.id != theirs["id"]
    assert deleted == 1
    assert calendar.event(theirs["id"]) == theirs


# --- matching on uid ---------------------------------------------------------------------


def test_sent_again_with_the_servers_uid_it_is_the_same_event(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    (first,) = writer.upsert_events([session()], match="external_id")
    assert first.uid is not None

    (second,) = writer.upsert_events([session(uid=first.uid, name="Renamed")], match="uid")

    assert (second.id, second.uid, second.name) == (first.id, first.uid, "Renamed")
    assert len(ours(calendar)) == 1


def test_a_uid_of_ours_is_kept_and_matched(calendar: FakeCalendar, writer: IntervalsClient) -> None:
    (first,) = writer.upsert_events([session(external_id=None, uid=OUR_UID)], match="uid")
    (second,) = writer.upsert_events(
        [session(external_id=None, uid=OUR_UID, name="Renamed")], match="uid"
    )

    assert first.uid == OUR_UID
    assert (second.id, second.uid, second.name) == (first.id, OUR_UID, "Renamed")
    assert len(ours(calendar)) == 1


def test_upsert_on_uid_does_not_match_on_external_id(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    # The flags are upsert=false, upsertOnUid=true: an external_id alone matches nothing.
    writer.upsert_events([session()], match="external_id")

    writer.upsert_events([session(uid=OUR_UID)], match="uid")

    assert len(ours(calendar)) == 2


# --- deleting ------------------------------------------------------------------------------


def test_a_bulk_delete_by_external_id_deletes_every_event_that_carries_it(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    writer.upsert_events([session(external_id=None, uid=OUR_UID)], match="uid")
    writer.upsert_events([session()], match="external_id")
    # A second event with the same external_id, made through a uid.
    writer.upsert_events([session(uid="0000aaaa-0000-4000-8000-000000000002")], match="uid")

    deleted = writer.delete_events_by_external_id(
        ["made-up-session-0001", "made-up-session-not-there"]
    )

    assert deleted == 2
    assert [event["uid"] for event in ours(calendar)] == [OUR_UID]


def test_a_bulk_delete_by_id(calendar: FakeCalendar, writer: IntervalsClient) -> None:
    first, second = writer.upsert_events(
        [session(), session(external_id="made-up-session-0002")], match="external_id"
    )

    deleted = writer.delete_events_by_id([first.id, 999_999])

    assert deleted == 1
    assert [event["id"] for event in ours(calendar)] == [second.id]


def test_an_event_is_updated_by_its_id(calendar: FakeCalendar, writer: IntervalsClient) -> None:
    (first,) = writer.upsert_events([session()], match="external_id")

    updated = writer.update_event(
        first.id, session(name="Renamed", description=THIRTY_TWO_MINUTES, indoor=False)
    )

    assert (updated.id, updated.uid, updated.name) == (first.id, first.uid, "Renamed")
    assert updated.moving_time == 1920
    assert updated.indoor is False
    assert updated.updated is not None
    assert first.updated is not None
    assert updated.updated > first.updated
    assert ours(calendar) == [calendar.event(first.id)]


def test_an_event_is_deleted_by_its_id(calendar: FakeCalendar, writer: IntervalsClient) -> None:
    (first,) = writer.upsert_events([session()], match="external_id")

    writer.delete_event(first.id)

    assert ours(calendar) == []
    assert calendar.event(first.id) is None
    assert calendar.requests[-1].method == "DELETE"


def test_an_id_that_is_not_there_is_not_found(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    before = calendar.events

    with pytest.raises(IntervalsRequestError) as updating:
        writer.update_event(999_999, session())
    with pytest.raises(IntervalsRequestError) as deleting:
        writer.delete_event(999_999)

    assert updating.value.status_code == 404
    assert deleting.value.status_code == 404
    assert calendar.events == before


# --- listing ---------------------------------------------------------------------------------


def test_a_list_holds_the_days_of_the_range_and_both_ends(
    make_calendar: Callable[..., FakeCalendar],
) -> None:
    calendar = make_calendar()
    for day in ("2027-01-31", "2027-02-01", "2027-02-02", "2027-02-03", "2027-02-04"):
        calendar.add(start_date_local=f"{day}T09:00:00", name=f"Invented note {day}")

    listed = calendar.connect().list_events(oldest=FEB_1, newest=FEB_3)

    assert [event.name for event in listed] == [
        "Invented note 2027-02-01",
        "Invented note 2027-02-02",
        "Invented note 2027-02-03",
    ]


def test_an_event_over_several_days_is_found_on_each(
    make_calendar: Callable[..., FakeCalendar],
) -> None:
    calendar = make_calendar()
    calendar.add(
        start_date_local="2027-02-05T00:00:00",
        end_date_local="2027-02-07T00:00:00",
        name="Invented holiday",
    )
    client = calendar.connect()

    def found(day: int) -> bool:
        listed = client.list_events(oldest=date(2027, 2, day), newest=date(2027, 2, day))
        return [event.name for event in listed] == ["Invented holiday"]

    assert [found(day) for day in (4, 5, 6, 7, 8)] == [False, True, True, True, False]
    assert len(calendar.events_on(date(2027, 2, 6))) == 1


def test_a_list_honours_the_categories(calendar: FakeCalendar, writer: IntervalsClient) -> None:
    writer.upsert_events([session()], match="external_id")

    workouts = writer.list_events(oldest=FEB_3, newest=FEB_3, category=["WORKOUT"])
    notes = writer.list_events(oldest=FEB_3, newest=FEB_3, category=["NOTE"])
    both = writer.list_events(oldest=FEB_3, newest=FEB_3, category=["NOTE", "WORKOUT"])

    assert sorted(event.name or "" for event in workouts) == [
        "Invented easy run",
        "Invented threshold session",
    ]
    assert [event.name for event in notes] == ["Invented note"]
    assert len(both) == 3


def test_a_list_with_fields_holds_only_those_and_no_nulls(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    (created,) = writer.upsert_events([session()], match="external_id")

    listed = writer.list_events(
        oldest=FEB_3, newest=FEB_3, fields=["id", "external_id", "end_date_local"]
    )

    # Nobody gave these events an end, so end_date_local is null and left out.
    by_id = {event.id: event.raw for event in listed}
    assert by_id[created.id] == {"id": created.id, "external_id": "made-up-session-0001"}
    note_id = next(event["id"] for event in calendar.events if event["category"] == "NOTE")
    assert by_id[note_id] == {"id": note_id}


def test_without_fields_a_list_holds_whole_events(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    (created,) = writer.upsert_events([session()], match="external_id")

    listed = writer.list_events(oldest=FEB_3, newest=FEB_3)

    (raw,) = [event.raw for event in listed if event.id == created.id]
    assert raw == calendar.event(created.id)
    assert raw["end_date_local"] is None
    assert raw["oauth_client_id"] is None


# --- what it records -----------------------------------------------------------------------


def test_every_request_is_recorded_and_the_writes_apart(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    writer.list_events(oldest=FEB_3, newest=FEB_3)
    (created,) = writer.upsert_events([session()], match="external_id")
    writer.update_event(created.id, session(name="Renamed"))
    writer.delete_events_by_id([created.id])

    assert [request.method for request in calendar.requests] == ["GET", "POST", "PUT", "PUT"]
    assert [request.method for request in calendar.writes] == ["POST", "PUT", "PUT"]
    assert calendar.writes == calendar.requests[1:]


def test_it_sleeps_for_nobody(calendar: FakeCalendar) -> None:
    calendar.sleep(7)
    calendar.sleep(1.5)

    assert calendar.sleeps == [7, 1.5]


def test_what_it_hands_out_is_a_copy(calendar: FakeCalendar, writer: IntervalsClient) -> None:
    (created,) = writer.upsert_events([session()], match="external_id")

    for event in (calendar.event(created.id), *calendar.events, *calendar.events_on(FEB_3)):
        assert event is not None
        event["name"] = "Changed by a test"

    assert {event["name"] for event in calendar.events} == {
        "Invented note",
        "Invented easy run",
        "Invented threshold session",
    }


# --- the switches: each a way the real service may turn out to behave ---------------------------


def test_with_upsert_not_matching_external_id_sending_twice_leaves_two(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(upsert_matches_external_id=False)
    writer = calendar.connect(allow_writes=True)

    (first,) = writer.upsert_events([session()], match="external_id")
    (second,) = writer.upsert_events([session()], match="external_id")

    assert second.id != first.id
    assert [event["id"] for event in calendar.with_external_id("made-up-session-0001")] == [
        first.id,
        second.id,
    ]
    # Deleting by external_id is a separate switch, still on here.
    assert writer.delete_events_by_external_id(["made-up-session-0001"]) == 2


def test_with_bulk_delete_not_matching_external_id_nothing_is_deleted(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(bulk_delete_matches_external_id=False)
    writer = calendar.connect(allow_writes=True)
    (created,) = writer.upsert_events([session()], match="external_id")

    assert writer.delete_events_by_external_id(["made-up-session-0001"]) == 0

    assert calendar.event(created.id) is not None
    # By id it still works.
    assert writer.delete_events_by_id([created.id]) == 1


def test_with_the_external_id_dropped_it_is_neither_stored_nor_answered(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(keeps_external_id=False)
    writer = calendar.connect(allow_writes=True)

    (first,) = writer.upsert_events([session()], match="external_id")
    (second,) = writer.upsert_events([session()], match="external_id")
    listed = writer.list_events(oldest=FEB_3, newest=FEB_3, fields=["id", "external_id"])

    assert first.external_id is None
    assert first.raw["external_id"] is None
    assert calendar.with_external_id("made-up-session-0001") == []
    assert [event.raw for event in listed if event.id == first.id] == [{"id": first.id}]
    # So nothing can match on it: the second send made a second event.
    assert second.id != first.id
    assert writer.delete_events_by_external_id(["made-up-session-0001"]) == 0


def test_with_upsert_not_matching_uid_sending_twice_leaves_two(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(upsert_matches_uid=False)
    writer = calendar.connect(allow_writes=True)

    (first,) = writer.upsert_events([session(external_id=None, uid=OUR_UID)], match="uid")
    (second,) = writer.upsert_events([session(external_id=None, uid=OUR_UID)], match="uid")

    assert second.id != first.id
    assert len(ours(calendar)) == 2


def test_with_sent_uids_replaced_the_server_makes_its_own(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(keeps_sent_uid=False)
    writer = calendar.connect(allow_writes=True)

    (first,) = writer.upsert_events([session(external_id=None, uid=OUR_UID)], match="uid")
    assert first.uid is not None
    assert first.uid != OUR_UID
    # Ours matches nothing now, and the server's still does.
    (second,) = writer.upsert_events([session(external_id=None, uid=OUR_UID)], match="uid")
    (third,) = writer.upsert_events(
        [session(external_id=None, uid=first.uid, name="Renamed")], match="uid"
    )

    assert second.id != first.id
    assert (third.id, third.uid, third.name) == (first.id, first.uid, "Renamed")


def test_with_indoor_dropped_it_is_answered_as_null(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(keeps_indoor=False)
    writer = calendar.connect(allow_writes=True)

    (created,) = writer.upsert_events([session(indoor=True)], match="external_id")
    updated = writer.update_event(created.id, session(indoor=True))

    assert created.indoor is None
    assert updated.indoor is None
    stored = calendar.event(created.id)
    assert stored is not None
    assert stored["indoor"] is None


def test_with_duration_and_load_left_out_no_answer_carries_them(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(answers_duration_and_load=False)
    writer = calendar.connect(allow_writes=True)

    (created,) = writer.upsert_events([session()], match="external_id")
    updated = writer.update_event(created.id, session(name="Renamed"))
    listed = writer.list_events(oldest=FEB_3, newest=FEB_3)

    for raw in (created.raw, updated.raw, *(event.raw for event in listed)):
        assert "moving_time" not in raw
        assert "icu_training_load" not in raw
    assert (created.moving_time, created.training_load) == (None, None)


def test_with_bulk_delete_not_matching_ids_nothing_is_deleted(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(bulk_delete_matches_id=False)
    writer = calendar.connect(allow_writes=True)
    (created,) = writer.upsert_events([session()], match="external_id")

    assert writer.delete_events_by_id([created.id]) == 0

    assert calendar.event(created.id) is not None
    # By external_id it still works.
    assert writer.delete_events_by_external_id(["made-up-session-0001"]) == 1


@pytest.mark.parametrize(
    ("status", "error_type"), [(403, IntervalsAuthError), (405, IntervalsRequestError)]
)
def test_deleting_one_event_can_be_refused(
    make_seeded: Callable[..., FakeCalendar], status: int, error_type: type[Exception]
) -> None:
    calendar = make_seeded(delete_event_refused_with=status)
    writer = calendar.connect(allow_writes=True)
    (created,) = writer.upsert_events([session()], match="external_id")

    with pytest.raises(error_type, match=f"HTTP {status}"):
        writer.delete_event(created.id)

    assert calendar.event(created.id) is not None
    # Refused for an id that is not there too: the refusal comes first.
    with pytest.raises(error_type):
        writer.delete_event(999_999)


def test_every_answer_can_carry_rate_limit_headers(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(rate_limit_headers=LIMITS)
    writer = calendar.connect(allow_writes=True)
    expected = RateLimitStatus(
        window_limit=2500, window_remaining=2493, daily_limit=5000, daily_remaining=4871
    )

    writer.get_athlete()
    assert writer.rate_limit == expected
    writer.rate_limit = None
    writer.upsert_events([session()], match="external_id")
    assert writer.rate_limit == expected
    writer.rate_limit = None
    with pytest.raises(IntervalsRequestError):
        writer.delete_event(999_999)
    assert writer.rate_limit == expected


def test_without_rate_limit_headers_none_are_sent(calendar: FakeCalendar) -> None:
    client = calendar.connect()

    client.get_athlete()

    assert client.rate_limit is None


# --- failures on demand ------------------------------------------------------------------------


def test_requests_are_numbered_from_1(calendar: FakeCalendar, writer: IntervalsClient) -> None:
    assert calendar.next_request_number == 1

    writer.get_athlete()
    writer.list_events(oldest=FEB_3, newest=FEB_3)

    assert calendar.next_request_number == 3


def test_a_fault_cannot_be_arranged_for_a_request_already_received(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    writer.get_athlete()

    with pytest.raises(ValueError, match="already received"):
        calendar.fault_at(1, Fault.answer(500))


@pytest.mark.parametrize(
    ("status", "headers", "error_type"),
    [
        (500, {}, IntervalsUnavailable),
        (429, {"Retry-After": "7"}, IntervalsRateLimited),
        (403, {}, IntervalsAuthError),
        (422, {}, IntervalsRequestError),
    ],
)
def test_an_answer_on_demand_does_not_apply_the_request(
    calendar: FakeCalendar,
    writer: IntervalsClient,
    status: int,
    headers: dict[str, str],
    error_type: type[Exception],
) -> None:
    writer.get_athlete()
    calendar.fault_at(2, Fault.answer(status, headers=headers))

    with pytest.raises(error_type):
        writer.upsert_events([session()], match="external_id")

    assert ours(calendar) == []
    assert calendar.sleeps == []
    # Only request 2 was arranged: the same write goes through as request 3.
    (created,) = writer.upsert_events([session()], match="external_id")
    assert [event["id"] for event in ours(calendar)] == [created.id]


def test_a_429_on_demand_to_a_read_is_waited_out_by_the_client(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    calendar.fault_at(1, Fault.answer(429, headers={"Retry-After": "7"}))

    listed = writer.list_events(oldest=FEB_3, newest=FEB_3)

    assert len(listed) == 2
    assert calendar.sleeps == [7]
    assert len(calendar.requests) == 2


def test_an_error_before_the_request_does_not_apply_it(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    calendar.fault_at(1, Fault.before(httpx2.ConnectError("made-up failure")))

    with pytest.raises(IntervalsUnavailable, match="ConnectError"):
        writer.upsert_events([session()], match="external_id")

    assert ours(calendar) == []
    assert len(calendar.requests) == 1


def test_a_cut_applies_the_request_and_loses_its_answer(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    calendar.fault_at(1, Fault.cut(httpx2.ReadTimeout("made-up failure")))

    with pytest.raises(IntervalsUnavailable, match="ReadTimeout"):
        writer.upsert_events([session()], match="external_id")

    (landed,) = ours(calendar)
    assert landed["external_id"] == "made-up-session-0001"

    calendar.fault_at(2, Fault.cut(httpx2.ReadTimeout("made-up failure")))
    with pytest.raises(IntervalsUnavailable):
        writer.delete_event(landed["id"])
    assert ours(calendar) == []


def test_a_garbled_answer_applies_the_request(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    calendar.fault_at(1, Fault.garbled())

    with pytest.raises(IntervalsUnexpectedResponse):
        writer.upsert_events([session()], match="external_id")

    (landed,) = ours(calendar)

    calendar.fault_at(2, Fault.garbled(text="not JSON"))
    with pytest.raises(IntervalsUnexpectedResponse, match="not JSON"):
        writer.update_event(landed["id"], session(name="Renamed"))
    renamed = calendar.event(landed["id"])
    assert renamed is not None
    assert renamed["name"] == "Renamed"
    assert renamed["updated"] > landed["updated"]

    calendar.fault_at(3, Fault.garbled())
    with pytest.raises(IntervalsUnexpectedResponse, match="eventsDeleted"):
        writer.delete_events_by_id([landed["id"]])
    assert ours(calendar) == []


def test_a_garbled_answer_to_deleting_one_event_goes_unnoticed_by_the_client(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    # delete_event does not read the reply: any success will do.
    (created,) = writer.upsert_events([session()], match="external_id")
    calendar.fault_at(2, Fault.garbled(text="not JSON"))

    writer.delete_event(created.id)

    assert ours(calendar) == []


def test_every_read_of_the_events_can_fail_from_now_on(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    (created,) = writer.upsert_events([session()], match="external_id")
    calendar.fault_every("list_events", Fault.answer(503))

    for _ in range(3):
        with pytest.raises(IntervalsUnavailable, match="HTTP 503"):
            writer.list_events(oldest=FEB_3, newest=FEB_3)
    # Other calls still work.
    writer.get_athlete()
    assert writer.delete_events_by_id([created.id]) == 1

    calendar.stop_faults()
    assert len(writer.list_events(oldest=FEB_3, newest=FEB_3)) == 2


def test_a_fault_by_number_comes_before_a_fault_by_call(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    calendar.fault_every("list_events", Fault.before(httpx2.ConnectError("made-up failure")))
    calendar.fault_at(1, Fault.answer(500))

    with pytest.raises(IntervalsUnavailable, match="HTTP 500"):
        writer.list_events(oldest=FEB_3, newest=FEB_3)
    with pytest.raises(IntervalsUnavailable, match="ConnectError"):
        writer.list_events(oldest=FEB_3, newest=FEB_3)


def test_faults_by_call_can_be_stopped_one_call_at_a_time(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    calendar.fault_every("list_events", Fault.answer(503))
    calendar.fault_every("bulk_delete", Fault.answer(503))

    calendar.stop_faults("bulk_delete")

    assert writer.delete_events_by_id([999_999]) == 0
    with pytest.raises(IntervalsUnavailable):
        writer.list_events(oldest=FEB_3, newest=FEB_3)


def test_an_answer_on_demand_carries_the_rate_limit_headers(
    make_seeded: Callable[..., FakeCalendar],
) -> None:
    calendar = make_seeded(rate_limit_headers=LIMITS)
    writer = calendar.connect(allow_writes=True)
    calendar.fault_at(1, Fault.answer(500))

    with pytest.raises(IntervalsUnavailable):
        writer.get_athlete()

    assert writer.rate_limit is not None
    assert writer.rate_limit.window_remaining == 2493


def test_a_violation_is_raised_whatever_fault_was_arranged(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    calendar.fault_at(1, Fault.cut(httpx2.ReadTimeout("made-up failure")))

    with pytest.raises(AssertionError, match="every event of a period"):
        raw_request(writer, "DELETE", "/athlete/0/events")

    assert len(calendar.violations) == 1
    calendar.violations.clear()


# --- the athlete's own events ------------------------------------------------------------------


def test_the_athletes_own_events_are_untouched_by_every_call(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    before = calendar.own_events()
    assert len(before) == 2

    writer.list_events(oldest=FEB_1, newest=FEB_4)
    first, second = writer.upsert_events(
        [session(), session(external_id="made-up-session-0002")], match="external_id"
    )
    writer.upsert_events([session(name="Renamed")], match="external_id")
    assert first.uid is not None
    writer.upsert_events([session(uid=first.uid)], match="uid")
    writer.update_event(first.id, session(name="Renamed again"))
    writer.delete_events_by_external_id(["made-up-session-0002"])
    writer.delete_events_by_id([first.id])
    writer.upsert_events([session()], match="external_id")
    writer.delete_event(ours(calendar)[0]["id"])

    assert calendar.own_events() == before
    calendar.assert_own_events_untouched()
    assert ours(calendar) == []
    assert second.id not in [event["id"] for event in calendar.events]


def test_a_change_to_the_athletes_own_events_is_seen(
    make_calendar: Callable[..., FakeCalendar],
) -> None:
    calendar = make_calendar()
    seed(calendar)
    note_id, run_id = calendar.own_events()
    writer = calendar.connect(allow_writes=True)

    writer.update_event(run_id, session())
    with pytest.raises(AssertionError, match=f"changed: {run_id}"):
        calendar.assert_own_events_untouched()

    writer.delete_event(note_id)
    with pytest.raises(AssertionError, match=f"gone: {note_id}"):
        calendar.assert_own_events_untouched()


def test_a_client_not_built_to_write_reads_and_cannot_write(calendar: FakeCalendar) -> None:
    reader = calendar.connect()
    before = calendar.events

    assert len(reader.list_events(oldest=FEB_3, newest=FEB_3)) == 2
    with pytest.raises(IntervalsWritesOff):
        reader.upsert_events([session()], match="external_id")
    with pytest.raises(IntervalsWritesOff):
        reader.delete_events_by_external_id(["made-up-session-0001"])
    with pytest.raises(IntervalsWritesOff):
        reader.delete_event(calendar.events[0]["id"])

    assert calendar.events == before
    assert calendar.writes == []
    assert [request.method for request in calendar.requests] == ["GET"]


# --- what it never lets pass ---------------------------------------------------------------------
#
# The client has no call for any of these, which is the point: each is made on the
# client's HTTP object directly (the private `_http`), to show that the stand-in
# would catch the client if it ever made one.


def raw_request(client: IntervalsClient, method: str, path: str, **options: Any) -> None:
    client._http.request(method, path, **options)


def assert_refused(
    calendar: FakeCalendar,
    writer: IntervalsClient,
    method: str,
    path: str,
    sentence: str,
    **options: Any,
) -> None:
    before = calendar.events

    with pytest.raises(AssertionError, match=re.escape(sentence)):
        raw_request(writer, method, path, **options)

    assert calendar.events == before
    assert len(calendar.violations) == 1
    assert sentence in calendar.violations[0]
    # Made on purpose: cleared, so the fixture's check at the end passes.
    calendar.violations.clear()


@pytest.mark.parametrize("method", ["DELETE", "PUT"])
def test_a_call_on_every_event_of_a_period_is_a_violation(
    calendar: FakeCalendar, writer: IntervalsClient, method: str
) -> None:
    assert_refused(
        calendar,
        writer,
        method,
        "/athlete/0/events",
        "changes every event of a period",
        params={"oldest": "2027-02-01", "newest": "2027-02-28"},
        json=[],
    )


@pytest.mark.parametrize(
    "query", [{"others": "true"}, {"notBefore": "2027-02-01"}, {"others": "false"}]
)
def test_a_query_on_deleting_one_event_is_a_violation(
    calendar: FakeCalendar, writer: IntervalsClient, query: dict[str, str]
) -> None:
    (created,) = writer.upsert_events([session()], match="external_id")

    assert_refused(
        calendar,
        writer,
        "DELETE",
        f"/athlete/0/events/{created.id}",
        f"a query ({next(iter(query))})",
        params=query,
    )


@pytest.mark.parametrize(
    "flags",
    [
        {},
        {"upsert": "true", "upsertOnUid": "false"},
        {"upsert": "true", "updatePlanApplied": "false"},
        {"upsertOnUid": "false", "updatePlanApplied": "false"},
        {"upsert": "yes", "upsertOnUid": "false", "updatePlanApplied": "false"},
        {"upsert": "true", "upsertOnUid": "False", "updatePlanApplied": "false"},
        {"upsert": "true", "upsertOnUid": "false", "updatePlanApplied": ""},
    ],
)
def test_a_bulk_create_without_its_three_flags_is_a_violation(
    calendar: FakeCalendar, writer: IntervalsClient, flags: dict[str, str]
) -> None:
    assert_refused(
        calendar,
        writer,
        "POST",
        "/athlete/0/events/bulk",
        "three flags",
        params=flags,
        json=[session().to_payload()],
    )


@pytest.mark.parametrize(
    "entry", [{"id": 5001, "external_id": "made-up-session-0001"}, {}, {"uid": OUR_UID}]
)
def test_a_bulk_delete_entry_with_both_keys_or_neither_is_a_violation(
    calendar: FakeCalendar, writer: IntervalsClient, entry: dict[str, Any]
) -> None:
    writer.upsert_events([session()], match="external_id")

    assert_refused(
        calendar,
        writer,
        "PUT",
        "/athlete/0/events/bulk-delete",
        "exactly one of id and external_id",
        json=[{"external_id": "made-up-session-0001"}, entry],
    )


@pytest.mark.parametrize(
    "days", [{}, {"oldest": "2027-02-01"}, {"newest": "2027-02-01"}, {"oldest": "", "newest": ""}]
)
def test_a_list_without_both_days_is_a_violation(
    calendar: FakeCalendar, writer: IntervalsClient, days: dict[str, str]
) -> None:
    assert_refused(calendar, writer, "GET", "/athlete/0/events", "both days", params=days)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/athlete/0/events"),
        ("GET", "/athlete/0/events/5001"),
        ("PATCH", "/athlete/0/events/5001"),
        ("DELETE", "/athlete/0/events/"),
        ("PUT", "/athlete/0/events/bulk"),
        ("POST", "/athlete/0/events/5001/mark-done"),
        ("GET", "/athlete/i9999"),
        ("GET", "/athlete/0/activities"),
        ("DELETE", "/athlete/0"),
    ],
)
def test_a_call_it_does_not_know_is_a_violation(
    calendar: FakeCalendar, writer: IntervalsClient, method: str, path: str
) -> None:
    assert_refused(calendar, writer, method, path, "not a call this calendar knows", json=[])


def test_a_violation_is_kept_even_when_the_caller_swallows_it(
    calendar: FakeCalendar, writer: IntervalsClient
) -> None:
    # Code under test may catch a broad exception; the list still says what happened.
    with contextlib.suppress(Exception):
        raw_request(writer, "DELETE", "/athlete/0/events")

    assert calendar.violations == [
        "DELETE /api/v1/athlete/0/events: changes every event of a period,"
        " which the application never does"
    ]
    calendar.violations.clear()


def test_the_athlete_id_of_the_client_is_accepted_as_well_as_0(
    calendar: FakeCalendar,
) -> None:
    client = calendar.connect(athlete_id=payloads.ATHLETE["id"])

    assert len(client.list_events(oldest=FEB_3, newest=FEB_3)) == 2
