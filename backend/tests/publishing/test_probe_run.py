"""A run of the probe (`--send --day`): ten writes at most, a verdict per question, and a cleanup.

Every client is connected to the stand-in calendar (`tests/ingestion/fake_calendar.py`);
nothing reaches Intervals.icu. The calendar is seeded with the athlete's own made-up
events, which every test shows untouched at its end (the `make_harness` fixture).
Expected values are worked out by hand: a duration is the sum of the step lines' minutes.
"""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx2
import pytest

from app.ingestion.schemas import EventToSend
from tests.ingestion.fake_calendar import Fault
from tests.publishing.conftest import (
    FREE_DAY,
    KEY,
    MARKER,
    Harness,
    as_sent,
    as_shown,
    derived,
    shown_writes,
    steps_run,
    verdicts,
)

DAY = FREE_DAY
SEND = ("--send", "--day", DAY.isoformat())
COMMAND = "uv run python -m app.publishing.probe"
EMPTY = f"The day {DAY} holds no event, as before the run."
NOTHING_WRITTEN = "Nothing was written to the calendar."
LIMITS = {"X-RateLimit-Limit": "2500,5000", "X-RateLimit-Remaining": "2493,4871"}

# The fields of an event as the stand-in answers a write: its own, and the two it works out.
ANSWER_FIELDS = (
    "athlete_id, category, description, end_date_local, external_id, icu_training_load, id,"
    " indoor, moving_time, name, oauth_client_id, start_date_local, type, uid, updated"
)

HOPEFUL_VERDICTS = {
    "external_id matches for an update": "yes",
    "external_id matches for a delete": "yes",
    "the server's uid matches for an update": "yes",
    "a uid of ours is kept": "yes",
    "a uid of ours matches": "yes",
    "update by the event's own id": "yes",
    "delete by the event's own id": "yes",
    "external_id is kept and comes back": "yes",
    "indoor is kept and follows an update": "yes",
    "a write's answer carries the duration and the load": "yes",
    "the duration in a write's answer is ours": "yes",
    "a write's answer carried the rate-limit headers": "no",
}

ARRIVED = "name arrived: yes; hour arrived: yes; indoor arrived: yes"

HOPEFUL_RUN = [
    f"Run on {DAY}, attempt 1: two test events are written on that day and deleted again.",
    "Time zone America/Sao_Paulo: today there is 2026-12-02;"
    " the window is 2027-01-31 to 2027-03-02.",
    "The day holds no event, so the run begins.",
    "Step 1, create the first event, matched on external_id: the day holds 1 event.",
    f"  the answer carried the fields: {ANSWER_FIELDS}",
    "  external_id came back: yes",
    "  the server gave a uid: yes",
    "  oauth_client_id: empty",
    "  indoor kept: yes",
    # 10 + 5 + 5 minutes.
    "  a duration came back: yes; it is our 1200 seconds: yes",
    "  a load came back: yes",
    "Step 2, the same again: the day holds 1 event, the same one.",
    "Step 3, the same again: the day holds 1 event, the same one.",
    # 10 + 10 + 5, 15 + 10 + 5, 15 + 10 + 10 minutes.
    "Step 4, change 1, matched on external_id: the day holds 1 event, the same one;"
    f" {ARRIVED}; 1500 seconds: yes.",
    "Step 5, change 2, matched on the uid the server gave in step 1: the day holds 1 event,"
    f" the same one; {ARRIVED}; 1800 seconds: yes.",
    "Step 6, change 3, by the event's own id: the day holds 1 event, the same one;"
    f" {ARRIVED}; 2100 seconds: yes.",
    "Step 7, create the second event with a uid of ours, matched on uid: the day holds"
    " 2 events; our uid kept: yes.",
    "Step 8, the same again: the day holds 2 events, the same one.",
    "Step 9, delete the first by external_id: the server says 1 deleted;"
    " the first is gone from the day: yes; the day holds 1 event.",
    "Step 10, delete the second by its own id: the server says 1 deleted;"
    " the second is gone from the day: yes; the day holds 0 events.",
    "Verdicts:",
    *(f"  {question}: {answer}" for question, answer in HOPEFUL_VERDICTS.items()),
    "Cleanup: the day holds no event of the probe's, so nothing is deleted.",
    EMPTY,
]

# A full hopeful run: the athlete, the first read of the day, ten writes each followed
# by a read, and the cleanup's one read.
FULL_RUN_REQUESTS = 23


def nothing_of_the_probes_left(harness: Harness) -> None:
    assert harness.probes_events == []
    assert harness.calendar.events_on(DAY) == []


# --- the hopeful calendar --------------------------------------------------------------------


def test_a_run_on_the_hopeful_calendar_says_yes_to_everything_and_leaves_nothing(
    harness: Harness,
) -> None:
    outcome = harness.run(*SEND)

    assert outcome.lines == HOPEFUL_RUN
    assert outcome.code == 0
    nothing_of_the_probes_left(harness)
    assert harness.connects == [(KEY, True)]
    assert len(harness.calendar.requests) == FULL_RUN_REQUESTS
    assert len(harness.calendar.writes) == 10
    # Half a second before every request but the first.
    assert harness.waits == [0.5] * (FULL_RUN_REQUESTS - 1)


def test_what_a_run_sends_is_what_the_preview_showed(harness: Harness) -> None:
    preview = harness.run()
    run = harness.run(*SEND)

    shown = shown_writes(preview.output)
    assert sorted(shown) == list(range(1, 11))
    (_, first_answer), *_ = harness.answers
    (_, second_answer) = harness.answers[6]
    filled = {
        "<the uid the server gave in step 1>": json.dumps(first_answer[0]["uid"]),
        "<the id the server gave in step 1>": str(first_answer[0]["id"]),
        "<the id the server gave in step 7>": str(second_answer[0]["id"]),
    }
    expected = [as_shown(*shown[number], filled) for number in steps_run(run.output)]
    assert [as_sent(request) for request in harness.calendar.writes] == expected
    assert len(expected) == 10


def test_a_run_reads_only_in_the_ways_the_preview_showed(harness: Harness) -> None:
    harness.run(*SEND)

    day = DAY.isoformat()
    shown = {
        ("/api/v1/athlete/0", ()),
        (
            "/api/v1/athlete/0/events",
            (("oldest", day), ("newest", day), ("fields", "id,uid,external_id,name,category")),
        ),
        ("/api/v1/athlete/0/events", (("oldest", day), ("newest", day))),
    }
    for request in harness.calendar.requests:
        if request.method == "GET":
            assert (request.url.path, tuple(request.url.params.multi_items())) in shown


# --- each switch of the stand-in -------------------------------------------------------------


def cleanup_writes_are_deletes_by_id(harness: Harness, steps: int) -> None:
    """After the steps' writes, only the two deletes the preview showed for the cleanup."""
    for request in harness.calendar.writes[steps:]:
        method, path, query, body = as_sent(request)
        assert query == []
        if method == "PUT":
            assert path == "/athlete/0/events/bulk-delete"
            assert all(set(entry) == {"id"} for entry in body)
        else:
            assert method == "DELETE"
            assert path.removeprefix("/athlete/0/events/").isdigit()
            assert body is None


SWITCHES: list[tuple[dict[str, Any], dict[str, str], list[str]]] = [
    (
        {"upsert_matches_external_id": False},
        {"external_id matches for an update": "no"},
        [
            "Step 2, the same again: the day holds 2 events, a new one: external_id did not match.",
            "Step 3, the same again: not tried, because step 2 left more than one event"
            " on the day.",
            "Step 4, change 1, matched on external_id: not tried, because step 2 left more than"
            " one event on the day.",
            "Step 9, delete the first by external_id: the server says 2 deleted;"
            " the first is gone from the day: yes; the day holds 1 event.",
            "Cleanup: the day holds no event of the probe's, so nothing is deleted.",
        ],
    ),
    (
        # The telling pair: copies are made, and a delete by external_id deletes none.
        {"upsert_matches_external_id": False, "bulk_delete_matches_external_id": False},
        {"external_id matches for an update": "no", "external_id matches for a delete": "no"},
        [
            "Step 9, delete the first by external_id: the server says 0 deleted;"
            " the first is gone from the day: no; the day holds 3 events.",
            "Step 10, delete the second by its own id: the server says 1 deleted;"
            " the second is gone from the day: yes; the day holds 2 events.",
            "Cleanup: the day holds 2 events of the probe's; deleting them by id,"
            " the server says 2 deleted.",
            "Cleanup: read again, the day holds no event of the probe's.",
        ],
    ),
    (
        {"bulk_delete_matches_external_id": False},
        {"external_id matches for a delete": "no"},
        [
            "Step 9, delete the first by external_id: the server says 0 deleted;"
            " the first is gone from the day: no; the day holds 2 events.",
            "Cleanup: the day holds 1 event of the probe's; deleting them by id,"
            " the server says 1 deleted.",
            "Cleanup: read again, the day holds no event of the probe's.",
        ],
    ),
    (
        # Without its external_id stored, the events are still known by their ids.
        {"keeps_external_id": False},
        {
            "external_id matches for an update": "no",
            "external_id matches for a delete": "no",
            "external_id is kept and comes back": "no",
        },
        [
            "  external_id came back: no",
            "Step 2, the same again: the day holds 2 events, a new one: external_id did not match.",
            "Step 9, delete the first by external_id: the server says 0 deleted;"
            " the first is gone from the day: no; the day holds 3 events.",
            "Cleanup: the day holds 2 events of the probe's; deleting them by id,"
            " the server says 2 deleted.",
        ],
    ),
    (
        {"upsert_matches_uid": False},
        {"the server's uid matches for an update": "no", "a uid of ours matches": "no"},
        [
            "Step 5, change 2, matched on the uid the server gave in step 1: the day holds"
            " 2 events, a new one: the uid did not match.",
            "Step 8, the same again: the day holds 4 events, a new one: the uid did not match.",
            # The first and its copy from step 5 both carry the first's external_id.
            "Step 9, delete the first by external_id: the server says 2 deleted;"
            " the first is gone from the day: yes; the day holds 2 events.",
            "Cleanup: the day holds 1 event of the probe's; deleting them by id,"
            " the server says 1 deleted.",
        ],
    ),
    (
        {"keeps_sent_uid": False},
        {"a uid of ours is kept": "no", "a uid of ours matches": "not tried"},
        [
            "Step 7, create the second event with a uid of ours, matched on uid: the day holds"
            " 2 events; our uid kept: no.",
            "Step 8, the same again: not tried, because step 7 did not keep our uid.",
        ],
    ),
    (
        {"keeps_indoor": False},
        {"indoor is kept and follows an update": "no"},
        [
            "  indoor kept: no",
            "Step 4, change 1, matched on external_id: the day holds 1 event, the same one;"
            " name arrived: yes; hour arrived: yes; indoor arrived: no; 1500 seconds: yes.",
        ],
    ),
    (
        {"answers_duration_and_load": False},
        {
            "a write's answer carries the duration and the load": "no",
            "the duration in a write's answer is ours": "not tried",
        },
        [
            "  a duration came back: no",
            "  a load came back: no",
            "Step 4, change 1, matched on external_id: the day holds 1 event, the same one;"
            f" {ARRIVED}; 1500 seconds: no.",
        ],
    ),
    (
        {"rate_limit_headers": LIMITS},
        {
            "a write's answer carried the rate-limit headers": "yes, 2493 of 2500 left in this"
            " 15-minute window, 4871 of 5000 today"
        },
        [],
    ),
    (
        # The bulk delete by id deletes nothing: deleting one by one takes over.
        {"bulk_delete_matches_id": False},
        {"delete by the event's own id": "no"},
        [
            "Step 10, delete the second by its own id: the server says 0 deleted;"
            " the second is gone from the day: no; the day holds 1 event.",
            "Cleanup: the day holds 1 event of the probe's; deleting them by id,"
            " the server says 0 deleted.",
            "Cleanup: read again, the day holds 1 event of the probe's.",
            "Cleanup: deleting them one by one: 1 of 1 accepted.",
            "Cleanup: read again, the day holds no event of the probe's.",
        ],
    ),
]


@pytest.mark.parametrize(
    ("switches", "changed", "lines"),
    SWITCHES,
    ids=["-".join(switches) for switches, _, _ in SWITCHES],
)
def test_each_switch_turns_its_verdict_and_the_day_is_left_clean(
    make_harness: Callable[..., Harness],
    switches: dict[str, Any],
    changed: dict[str, str],
    lines: list[str],
) -> None:
    harness = make_harness(**switches)
    preview = harness.run()

    outcome = harness.run(*SEND)

    assert verdicts(outcome.output) == {**HOPEFUL_VERDICTS, **changed}
    for line in lines:
        assert line in outcome.lines
    assert (outcome.code, outcome.last) == (0, EMPTY)
    nothing_of_the_probes_left(harness)
    # Nothing was sent that the preview did not show: the steps' own writes, then the
    # cleanup's deletes by id.
    shown = shown_writes(preview.output)
    ran = steps_run(outcome.output)
    first = harness.answers[0][1][0]
    second = harness.answers[ran.index(7)][1][0]
    filled = {
        "<the uid the server gave in step 1>": json.dumps(first["uid"]),
        "<the id the server gave in step 1>": str(first["id"]),
        "<the id the server gave in step 7>": str(second["id"]),
    }
    steps = [as_sent(request) for request in harness.calendar.writes[: len(ran)]]
    assert steps == [as_shown(*shown[number], filled) for number in ran]
    cleanup_writes_are_deletes_by_id(harness, len(ran))


def test_without_a_uid_from_the_server_step_5_is_not_tried(harness: Harness) -> None:
    def no_uid(request: httpx2.Request, payload: Any) -> Any:
        if request.method == "POST":
            return [
                {name: value for name, value in event.items() if name != "uid"} for event in payload
            ]
        return payload

    harness.rewrite = no_uid

    outcome = harness.run(*SEND)

    assert "  the server gave a uid: no" in outcome.lines
    assert (
        "Step 5, change 2, matched on the uid the server gave in step 1: not tried,"
        " because the server gave no uid in step 1."
    ) in outcome.lines
    assert verdicts(outcome.output)["the server's uid matches for an update"] == "not tried"
    assert (outcome.code, outcome.last) == (0, EMPTY)
    nothing_of_the_probes_left(harness)


# --- a failure at every request --------------------------------------------------------------

FAULTS: dict[str, Callable[[], Fault]] = {
    "500": lambda: Fault.answer(500),
    "429": lambda: Fault.answer(429),
    "error-before": lambda: Fault.before(httpx2.ConnectError("made-up failure")),
    "cut": lambda: Fault.cut(httpx2.ReadTimeout("made-up failure")),
    "garbled": lambda: Fault.garbled(),
}


@pytest.mark.parametrize("kind", sorted(FAULTS))
@pytest.mark.parametrize("number", range(1, FULL_RUN_REQUESTS + 1))
def test_a_failure_at_any_request_leaves_nothing_of_the_probes(
    make_harness: Callable[..., Harness], number: int, kind: str
) -> None:
    harness = make_harness()
    harness.calendar.fault_at(number, FAULTS[kind]())

    outcome = harness.run(*SEND)

    nothing_of_the_probes_left(harness)
    assert outcome.code != 3
    if number <= 2:
        # The athlete or the first read of the day: nothing was written.
        assert (outcome.code, outcome.last) == (1, NOTHING_WRITTEN)
        assert harness.calendar.writes == []
    elif number == FULL_RUN_REQUESTS:
        # The cleanup's read, tried again: every step had run.
        assert (outcome.code, outcome.last) == (0, EMPTY)
    else:
        assert (outcome.code, outcome.last) == (1, EMPTY)


def test_a_failed_step_says_which_with_the_errors_own_sentence(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    # Request 9 is step 4's write.
    harness.calendar.fault_at(9, Fault.answer(500))

    outcome = harness.run(*SEND)

    assert (
        "Step 4 failed: POST /athlete/0/events/bulk: HTTP 500. Nothing more is asked."
        in outcome.lines
    )
    assert not any(line.startswith("Step 5") for line in outcome.lines)
    assert verdicts(outcome.output) == {
        **HOPEFUL_VERDICTS,
        "external_id matches for a delete": "not tried",
        "the server's uid matches for an update": "not tried",
        "a uid of ours is kept": "not tried",
        "a uid of ours matches": "not tried",
        "update by the event's own id": "not tried",
        "delete by the event's own id": "not tried",
        "indoor is kept and follows an update": "not tried",
    }
    assert outcome.lines[-3:] == [
        "Cleanup: the day holds 1 event of the probe's; deleting them by id,"
        " the server says 1 deleted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        EMPTY,
    ]
    assert outcome.code == 1


def test_a_failed_read_after_a_write_is_a_failed_step(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    # Request 4 is the read after step 1's write.
    harness.calendar.fault_at(4, Fault.answer(503))

    outcome = harness.run(*SEND)

    assert (
        "Step 1 failed: the read of the day after it failed: /athlete/0/events: HTTP 503."
        " Nothing more is asked."
    ) in outcome.lines
    assert (outcome.code, outcome.last) == (1, EMPTY)
    nothing_of_the_probes_left(harness)


def test_a_cut_first_write_without_its_external_id_is_found_by_its_name(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness(keeps_external_id=False)
    # Step 1's write lands, its answer is lost, and the server dropped the external_id:
    # neither its id nor its external_id can find it, its name can.
    harness.calendar.fault_at(3, Fault.cut(httpx2.ReadTimeout("made-up failure")))

    outcome = harness.run(*SEND)

    assert "Step 1 failed: POST /athlete/0/events/bulk: ReadTimeout. Nothing more is asked." in (
        outcome.lines
    )
    assert outcome.lines[-3:] == [
        "Cleanup: the day holds 1 event of the probe's; deleting them by id,"
        " the server says 1 deleted.",
        "Cleanup: read again, the day holds no event of the probe's.",
        EMPTY,
    ]
    assert outcome.code == 1
    nothing_of_the_probes_left(harness)


def test_ctrl_c_in_the_middle_still_cleans_up(make_harness: Callable[..., Harness]) -> None:
    harness = make_harness()

    def interrupt(wait: int) -> None:
        # The sixth wait comes before request 7, step 3's write, which is not sent.
        if wait == 6:
            raise KeyboardInterrupt

    harness.on_wait = interrupt

    outcome = harness.run(*SEND)

    assert "Stopped by Ctrl-C during step 3. Nothing more is asked." in outcome.lines
    assert "Verdicts:" in outcome.lines
    assert (outcome.code, outcome.last) == (1, EMPTY)
    nothing_of_the_probes_left(harness)
    assert len(harness.calendar.writes) == 3


def test_ctrl_c_during_the_cleanup_is_not_taken_as_a_clean_day(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    # Request 9 is step 4's write; the cleanup then begins with the tenth wait.
    harness.calendar.fault_at(9, Fault.answer(500))

    def interrupt(wait: int) -> None:
        if wait == 9:
            raise KeyboardInterrupt

    harness.on_wait = interrupt

    outcome = harness.run(*SEND)

    assert "Cleanup: stopped by Ctrl-C." in outcome.lines
    assert outcome.code == 3
    # The last read that worked, after step 3, found one event of the probe's; step 4's
    # write was answered 500, which does not prove that it did not land.
    assert outcome.last == (
        f"Could not read the day {DAY}, so it is not known whether anything is left:"
        f' at most 2 events named "{MARKER} ..." may be on it.'
        f" To look: {COMMAND} --clean --day {DAY}"
    )


# --- when the cleanup cannot do its work -----------------------------------------------------


def test_when_nothing_can_be_deleted_it_says_how_many_are_left_and_how_to_delete_them(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness(
        bulk_delete_matches_external_id=False,
        bulk_delete_matches_id=False,
        delete_event_refused_with=403,
    )

    outcome = harness.run(*SEND)

    assert outcome.lines[-5:] == [
        "Cleanup: the day holds 2 events of the probe's; deleting them by id,"
        " the server says 0 deleted.",
        "Cleanup: read again, the day holds 2 events of the probe's.",
        "Cleanup: deleting them one by one: 0 of 2 accepted.",
        "Cleanup: read again, the day holds 2 events of the probe's.",
        f"Could not delete 2 of its events on {DAY}. They are named"
        f' "{MARKER} ...": delete them on the Intervals.icu calendar, or, after a new'
        f" go-ahead, run: {COMMAND} --clean --send --day {DAY}",
    ]
    assert outcome.code == 3
    # Only the probe's two are left, and the athlete's own are as they were.
    assert [event["name"] for event in harness.probes_events] == [
        f"{MARKER}, change 3 (safe to delete)",
        f"{MARKER}, second event (safe to delete)",
    ]


def test_when_the_day_cannot_be_read_any_more_it_says_at_most_how_many_may_be_left(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()

    def reads_fail_from_now_on(wait: int) -> None:
        # The sixth wait comes before step 3's write, which lands; its read fails.
        if wait == 6:
            harness.calendar.fault_every("list_events", Fault.answer(503))

    harness.on_wait = reads_fail_from_now_on

    outcome = harness.run(*SEND)

    assert (
        "Step 3 failed: the read of the day after it failed: /athlete/0/events: HTTP 503."
        " Nothing more is asked."
    ) in outcome.lines
    assert outcome.code == 3
    # The last read that worked, after step 2, showed one event of the probe's, and
    # one write that could add one was sent since: step 3's.
    assert outcome.last == (
        f"Could not read the day {DAY}, so it is not known whether anything is left:"
        f' at most 2 events named "{MARKER} ..." may be on it.'
        f" To look: {COMMAND} --clean --day {DAY}"
    )
    assert (
        "Cleanup: the day could not be read; deleting by id the 1 event whose id came from"
        " an answer of the run: the server says 1 deleted."
    ) in outcome.lines
    harness.calendar.stop_faults()
    nothing_of_the_probes_left(harness)


# --- the day of a run ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("day", "refusal"),
    [
        ("2027-01-30", "2027-01-30 is not in the window from 2027-01-31 to 2027-03-02."),
        ("2027-03-03", "2027-03-03 is not in the window from 2027-01-31 to 2027-03-02."),
        (
            # The athlete's hill repeats are on that day.
            "2027-02-03",
            "The day holds 1 event, so nothing is written: a run writes only on a day"
            " that holds none.",
        ),
    ],
)
def test_a_run_on_a_day_it_may_not_use_writes_nothing(
    harness: Harness, day: str, refusal: str
) -> None:
    outcome = harness.run("--send", "--day", day)

    assert outcome.lines[-2:] == [refusal, NOTHING_WRITTEN]
    assert outcome.code == 1
    assert harness.calendar.writes == []


def test_the_ends_of_the_window_may_be_used(make_harness: Callable[..., Harness]) -> None:
    for day in ("2027-01-31", "2027-03-02"):
        harness = make_harness(seeded=False)

        outcome = harness.run("--send", "--day", day)

        assert outcome.code == 0
        assert outcome.last == f"The day {day} holds no event, as before the run."


def test_a_leftover_of_the_probe_on_the_day_is_named_and_points_to_clean(
    harness: Harness,
) -> None:
    # Made up: what an earlier run, cut short, could have left.
    with harness.writer() as writer:
        writer.upsert_events(
            [
                EventToSend(
                    start_date_local=datetime(2027, 2, 4, 6, 0),
                    type="Ride",
                    name=f"{MARKER} (safe to delete)",
                    description="made up",
                    external_id=derived(DAY, 4, "first-external-id"),
                )
            ],
            match="external_id",
        )
    writes_before = len(harness.calendar.writes)

    outcome = harness.run(*SEND)

    assert outcome.lines[-3:] == [
        "The day holds 1 event, so nothing is written: a run writes only on a day that holds none.",
        f"1 of them is the probe's, left by an earlier run. To look: {COMMAND} --clean --day {DAY}",
        NOTHING_WRITTEN,
    ]
    assert outcome.code == 3
    assert len(harness.calendar.writes) == writes_before


def test_a_failed_first_read_of_the_day_writes_nothing(harness: Harness) -> None:
    harness.calendar.fault_at(2, Fault.answer(500))

    outcome = harness.run(*SEND)

    assert outcome.lines[-2:] == [
        "Could not read the day: /athlete/0/events: HTTP 500.",
        NOTHING_WRITTEN,
    ]
    assert outcome.code == 1
    assert harness.calendar.writes == []
