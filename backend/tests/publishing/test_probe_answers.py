"""What the probe does with an answer it cannot take at its word.

An id from an answer is kept only when the answered event is recognisably the probe's,
and an event an answer named that no read of the day ever showed is deleted by id all
the same, with a last line that says this cannot be confirmed. Every client is the
stand-in's (answers changed with `Harness.rewrite`); nothing reaches Intervals.icu.
"""

import json
from collections.abc import Callable
from typing import Any

import httpx2

from tests.ingestion.fake_calendar import Fault
from tests.publishing.conftest import FREE_DAY, MARKER, SEEDED_NAMES, Harness, as_sent

DAY = FREE_DAY
SEND = ("--send", "--day", DAY.isoformat())
COMMAND = "uv run python -m app.publishing.probe"
EMPTY = f"The day {DAY} holds no event, as before the run."
NOT_THE_PROBES = "Step 1 failed: the answer named an event that is not the probe's."
NOT_SHOWN = "the day does not hold what the answer said"
HILL_REPEATS = SEEDED_NAMES[3]

NOT_TRIED = [
    "Verdicts:",
    "  external_id matches for an update: not tried",
    "  external_id matches for a delete: not tried",
    "  the server's uid matches for an update: not tried",
    "  a uid of ours is kept: not tried",
    "  a uid of ours matches: not tried",
    "  update by the event's own id: not tried",
    "  delete by the event's own id: not tried",
    "  external_id is kept and comes back: not tried",
    "  indoor is kept and follows an update: not tried",
    "  a write's answer carries the duration and the load: not tried",
    "  the duration in a write's answer is ours: not tried",
    "  a write's answer carried the rate-limit headers: no",
]


def the_athletes_hill_repeats(harness: Harness) -> dict[str, Any]:
    (event,) = [event for event in harness.calendar.events if event["name"] == HILL_REPEATS]
    return event


def ids_in_writes(harness: Harness) -> list[int]:
    """Every event id that a write named, in its path or in its body."""
    named: list[int] = []
    for request in harness.calendar.writes:
        _, path, _, body = as_sent(request)
        tail = path.rsplit("/", 1)[-1]
        if tail.isdigit():
            named.append(int(tail))
        if isinstance(body, list):
            named.extend(entry["id"] for entry in body if "id" in entry)
    return named


def answer_with_the_athletes_event(
    harness: Harness, *, then: Callable[[], None] | None = None
) -> None:
    """Step 1's answer names the athlete's hill repeats instead of the event written."""
    own = the_athletes_hill_repeats(harness)
    rewritten: list[bool] = []

    def rewrite(request: httpx2.Request, payload: Any) -> Any:
        if request.method == "POST" and not rewritten:
            rewritten.append(True)
            if then is not None:
                then()
            return [
                {
                    **payload[0],
                    "id": own["id"],
                    "uid": own["uid"],
                    "external_id": None,
                    "name": own["name"],
                    "category": own["category"],
                }
            ]
        return payload

    harness.rewrite = rewrite


# --- finding 1: an id from an answer is kept only when the event is the probe's --------------


def test_an_answer_naming_the_athletes_event_is_refused_and_its_id_never_deleted(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    own = the_athletes_hill_repeats(harness)
    answer_with_the_athletes_event(
        harness,
        then=lambda: harness.calendar.fault_every("list_events", Fault.answer(503)),
    )

    outcome = harness.run(*SEND)

    assert f"{NOT_THE_PROBES} Nothing more is asked." in outcome.lines
    assert own["id"] not in ids_in_writes(harness)
    assert [request.method for request in harness.calendar.writes] == ["POST"]
    assert outcome.code == 3
    assert outcome.last == (
        f"Could not read the day {DAY}, so it is not known whether anything is left:"
        f' at most 1 event named "{MARKER} ..." may be on it.'
        f" To look: {COMMAND} --clean --day {DAY}"
    )
    assert the_athletes_hill_repeats(harness) == own
    # The probe's own event did land: it is cleaned as an earlier run's leftover would be.
    harness.calendar.stop_faults()
    harness.rewrite = None
    assert [event["name"] for event in harness.probes_events] == [f"{MARKER} (safe to delete)"]
    cleaned = harness.run("--clean", "--send", "--day", DAY.isoformat())
    assert cleaned.code == 0
    assert harness.probes_events == []


def test_with_the_day_readable_the_probes_real_event_is_found_and_deleted(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    own = the_athletes_hill_repeats(harness)
    answer_with_the_athletes_event(harness)

    outcome = harness.run(*SEND)

    assert f"{NOT_THE_PROBES} Nothing more is asked." in outcome.lines
    assert own["id"] not in ids_in_writes(harness)
    assert outcome.lines[-3:] == [
        "Cleanup: the day holds 1 event of the probe's; deleting them by id,"
        " the server says 1 deleted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        EMPTY,
    ]
    assert outcome.code == 1
    assert harness.probes_events == []
    assert the_athletes_hill_repeats(harness) == own


# --- finding 2: an event an answer named that no read of the day showed ----------------------


def hide_from_reads(harness: Harness, *, step_of_write: int, reads: int | None) -> list[int]:
    """Hide the event the write of the given step named from reads of the day after it.

    `reads` is how many reads after that write hide it; None is every one. Returns a
    list that holds the hidden id once the write was answered.
    """
    hidden: list[int] = []
    writes_seen: list[int] = []
    hiding: list[int] = [] if reads is None else [reads]

    def rewrite(request: httpx2.Request, payload: Any) -> Any:
        if request.method != "GET":
            writes_seen.append(1)
            if len(writes_seen) == step_of_write and isinstance(payload, list):
                hidden.append(payload[0]["id"])
            return payload
        if not hidden or not request.url.path.endswith("/events"):
            return payload
        if hiding:
            if hiding[0] == 0:
                return payload
            hiding[0] -= 1
        return [event for event in payload if event.get("id") != hidden[0]]

    harness.rewrite = rewrite
    return hidden


def test_an_event_no_read_ever_shows_is_deleted_by_id_and_said_to_be_unconfirmed(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    hidden = hide_from_reads(harness, step_of_write=1, reads=None)

    outcome = harness.run(*SEND)

    assert outcome.lines == [
        f"Run on {DAY}, attempt 1: two test events are written on that day and deleted again.",
        "Time zone America/Sao_Paulo: today there is 2026-12-02;"
        " the window is 2027-01-31 to 2027-03-02.",
        "The day holds no event, so the run begins.",
        f"Step 1 failed: {NOT_SHOWN}. Nothing more is asked.",
        *NOT_TRIED,
        "Cleanup: the day holds no event of the probe's, and 1 event that an answer named"
        " was never shown in a read of the day; deleting them by id, the server says"
        " 1 deleted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        "Cleanup: deleting them one by one: 0 of 1 accepted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        f"1 event that an answer named never showed in a read of the day {DAY}. It was"
        " deleted by id: the server said 1 deleted of the 1 asked; one by one, 0 of 1"
        " accepted. That cannot be confirmed from the day. It is named"
        f' "{MARKER} ...": look at the Intervals.icu calendar around {DAY}.',
    ]
    assert outcome.code == 3
    (bulk,) = [request for request in harness.calendar.writes if request.method == "PUT"]
    assert json.loads(bulk.content) == [{"id": hidden[0]}]
    assert harness.probes_events == []


def test_an_event_a_lagging_read_did_not_show_is_found_by_the_cleanup(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    hide_from_reads(harness, step_of_write=1, reads=1)

    outcome = harness.run(*SEND)

    assert f"Step 1 failed: {NOT_SHOWN}. Nothing more is asked." in outcome.lines
    assert outcome.lines[-3:] == [
        "Cleanup: the day holds 1 event of the probe's; deleting them by id,"
        " the server says 1 deleted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        EMPTY,
    ]
    assert outcome.code == 1
    assert harness.probes_events == []


def test_a_second_event_never_shown_is_deleted_with_the_first(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    hidden = hide_from_reads(harness, step_of_write=7, reads=None)

    outcome = harness.run(*SEND)

    assert f"Step 7 failed: {NOT_SHOWN}. Nothing more is asked." in outcome.lines
    # The first, shown on the day, and the second, never shown, are deleted together.
    assert outcome.lines[-5:] == [
        "Cleanup: the day holds 1 event of the probe's, and 1 event that an answer named"
        " was never shown in a read of the day; deleting them by id, the server says"
        " 2 deleted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        "Cleanup: deleting them one by one: 0 of 1 accepted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        f"1 event that an answer named never showed in a read of the day {DAY}. It was"
        " deleted by id: the server said 2 deleted of the 2 asked; one by one, 0 of 1"
        " accepted. That cannot be confirmed from the day. It is named"
        f' "{MARKER} ...": look at the Intervals.icu calendar around {DAY}.',
    ]
    assert outcome.code == 3
    assert hidden[0] in ids_in_writes(harness)
    assert harness.probes_events == []
