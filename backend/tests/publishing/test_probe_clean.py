"""`--clean --day`: looks for the probe's leftovers on any day, and deletes them only with --send.

Every client is connected to the stand-in calendar; nothing reaches Intervals.icu. The
leftovers are written by the test as an earlier run could have left them; the athlete's
own events, two of them with the marker's words in their names, are left untouched.
"""

import json
from collections.abc import Callable
from datetime import datetime

import pytest

from app.ingestion.schemas import EventToSend
from tests.ingestion.fake_calendar import Fault
from tests.publishing.conftest import FREE_DAY, KEY, MARKER, Harness, as_sent, derived

DAY = FREE_DAY
COMMAND = "uv run python -m app.publishing.probe"
FIVE_FIELDS = "id,uid,external_id,name,category"

# The athlete's own, on the day: a workout whose name holds the marker's words later
# on, and a note whose name begins with the marker. Neither is the probe's.
OWN_WORKOUT = f"Invented ride, not a {MARKER}"
OWN_NOTE = f"{MARKER} note of the athlete's own"


def leave_leftovers(harness: Harness) -> list[int]:
    """Three events an earlier run could have left, each known in one way; their ids."""

    def event(name: str, **ids: str) -> EventToSend:
        return EventToSend(
            start_date_local=datetime(2027, 2, 4, 6, 0),
            type="Ride",
            name=name,
            description="made up",
            **ids,
        )

    with harness.writer() as writer:
        by_external_id = writer.upsert_events(
            [
                event(
                    "Invented leftover known by its external_id",
                    external_id=derived(DAY, 7, "first-external-id"),
                )
            ],
            match="external_id",
        )
        by_uid = writer.upsert_events(
            [event("Invented leftover known by its uid", uid=derived(DAY, 3, "second-uid"))],
            match="uid",
        )
        by_name = writer.upsert_events(
            [
                event(
                    f"{MARKER}, change 2 (safe to delete)",
                    uid="00000000-0000-4000-8000-00000000abcd",
                )
            ],
            match="uid",
        )
    return [by_external_id[0].id, by_uid[0].id, by_name[0].id]


def add_the_athletes_own(harness: Harness) -> None:
    harness.calendar.add(
        start_date_local="2027-02-04T18:00:00", category="WORKOUT", type="Ride", name=OWN_WORKOUT
    )
    harness.calendar.add(start_date_local="2027-02-04T00:00:00", name=OWN_NOTE)


@pytest.fixture
def leftovers(harness: Harness) -> list[int]:
    add_the_athletes_own(harness)
    return leave_leftovers(harness)


def test_without_send_it_only_reads_and_counts(harness: Harness, leftovers: list[int]) -> None:
    requests_before = len(harness.calendar.requests)

    outcome = harness.run("--clean", "--day", DAY.isoformat())

    assert outcome.lines == [
        f"Clean {DAY}: looks for events of the probe's on that day; nothing is deleted.",
        f"The day {DAY} holds 5 events; 3 of them are the probe's.",
        "Nothing was deleted. To delete them, after a new go-ahead:"
        f" {COMMAND} --clean --send --day {DAY}",
    ]
    assert outcome.code == 3
    assert harness.connects == [(KEY, False)]
    (read,) = harness.calendar.requests[requests_before:]
    assert read.method == "GET"
    assert dict(read.url.params) == {
        "oldest": DAY.isoformat(),
        "newest": DAY.isoformat(),
        "fields": FIVE_FIELDS,
    }
    assert len(harness.probes_events) == 3
    assert OWN_WORKOUT not in outcome.output
    assert OWN_NOTE not in outcome.output


def test_with_send_it_deletes_exactly_the_probes(harness: Harness, leftovers: list[int]) -> None:
    writes_before = len(harness.calendar.writes)

    outcome = harness.run("--clean", "--send", "--day", DAY.isoformat())

    assert outcome.lines == [
        f"Clean {DAY}: deletes the probe's events on that day.",
        f"The day {DAY} holds 5 events; 3 of them are the probe's.",
        "Cleanup: the day holds 3 events of the probe's; deleting them by id,"
        " the server says 3 deleted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        f"Nothing of the probe's is left on {DAY}; the 2 events on it that are not the"
        " probe's were not touched.",
    ]
    assert outcome.code == 0
    assert harness.connects == [(KEY, True)]
    (delete,) = harness.calendar.writes[writes_before:]
    assert as_sent(delete)[:3] == ("PUT", "/athlete/0/events/bulk-delete", [])
    assert sorted(entry["id"] for entry in json.loads(delete.content)) == sorted(leftovers)
    assert harness.probes_events == []
    assert sorted(event["name"] for event in harness.calendar.events_on(DAY)) == sorted(
        [OWN_WORKOUT, OWN_NOTE]
    )
    assert OWN_WORKOUT not in outcome.output


def test_one_leftover_is_counted_in_the_singular(harness: Harness) -> None:
    with harness.writer() as writer:
        writer.upsert_events(
            [
                EventToSend(
                    start_date_local=datetime(2027, 2, 4, 6, 0),
                    type="Ride",
                    name=f"{MARKER} (safe to delete)",
                    description="made up",
                    external_id=derived(DAY, 1, "first-external-id"),
                )
            ],
            match="external_id",
        )

    outcome = harness.run("--clean", "--day", DAY.isoformat())

    assert outcome.lines[1] == f"The day {DAY} holds 1 event; 1 of them is the probe's."
    assert outcome.code == 3


def test_a_day_with_nothing_of_the_probes_is_said_to_be_so(
    make_harness: Callable[..., Harness],
) -> None:
    for argv in (("--clean",), ("--clean", "--send")):
        harness = make_harness()
        add_the_athletes_own(harness)

        outcome = harness.run(*argv, "--day", DAY.isoformat())

        assert outcome.lines[1:] == [
            f"The day {DAY} holds 2 events; 0 of them are the probe's.",
            f"Nothing of the probe's is on {DAY}.",
        ]
        assert outcome.code == 0
        assert harness.calendar.writes == []


def test_it_works_on_any_day_and_reads_nothing_but_that_day(
    make_harness: Callable[..., Harness],
) -> None:
    # A day long past, outside any window: --clean does not ask for the athlete.
    harness = make_harness()

    outcome = harness.run("--clean", "--send", "--day", "2026-11-20")

    # The athlete's note on that day is not the probe's.
    assert outcome.lines[1:] == [
        "The day 2026-11-20 holds 1 event; 0 of them are the probe's.",
        "Nothing of the probe's is on 2026-11-20.",
    ]
    assert outcome.code == 0
    (read,) = harness.calendar.requests
    assert read.url.path == "/api/v1/athlete/0/events"


def test_when_the_day_cannot_be_read_nothing_is_deleted(
    harness: Harness, leftovers: list[int]
) -> None:
    harness.calendar.fault_every("list_events", Fault.answer(503))
    writes_before = len(harness.calendar.writes)

    outcome = harness.run("--clean", "--send", "--day", DAY.isoformat())

    assert outcome.lines[1:] == [
        "Cleanup: a read of the day failed: /athlete/0/events: HTTP 503.",
        "Cleanup: a read of the day failed: /athlete/0/events: HTTP 503.",
        "Cleanup: a read of the day failed: /athlete/0/events: HTTP 503.",
        f"Could not read the day {DAY}, so it is not known whether anything of the probe's"
        f" is on it. Nothing was deleted. To look again: {COMMAND} --clean --day {DAY}",
    ]
    assert outcome.code == 3
    assert len(harness.calendar.writes) == writes_before


def test_when_nothing_can_be_deleted_it_says_so(make_harness: Callable[..., Harness]) -> None:
    harness = make_harness(bulk_delete_matches_id=False, delete_event_refused_with=403)
    add_the_athletes_own(harness)
    leave_leftovers(harness)

    outcome = harness.run("--clean", "--send", "--day", DAY.isoformat())

    assert outcome.lines[-6:] == [
        "Cleanup: the day holds 3 events of the probe's; deleting them by id,"
        " the server says 0 deleted.",
        "Cleanup: read again, the day holds 3 events of the probe's.",
        "Cleanup: deleting them one by one: 0 of 3 accepted.",
        "Cleanup: read again, the day holds 3 events of the probe's.",
        f"On {DAY}, the 2 events on it that are not the probe's were not touched.",
        f"Could not delete 3 of its events on {DAY}. They are named"
        f' "{MARKER} ...": delete them on the Intervals.icu calendar, or, after a new'
        f" go-ahead, run: {COMMAND} --clean --send --day {DAY}",
    ]
    assert outcome.code == 3


def test_when_the_day_cannot_be_read_after_deleting_it_says_at_most_how_many(
    harness: Harness, leftovers: list[int]
) -> None:
    def reads_fail_after_the_first(wait: int) -> None:
        # The first wait comes before the bulk delete, after the first read.
        if wait == 1:
            harness.calendar.fault_every("list_events", Fault.answer(503))

    harness.on_wait = reads_fail_after_the_first

    outcome = harness.run("--clean", "--send", "--day", DAY.isoformat())

    assert outcome.code == 3
    assert outcome.last == (
        f"Could not read the day {DAY}, so it is not known whether anything is left:"
        f' at most 3 events named "{MARKER} ..." may be on it.'
        f" To look: {COMMAND} --clean --day {DAY}"
    )
    harness.calendar.stop_faults()
    assert harness.probes_events == []
