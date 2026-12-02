"""The probe's preview: it reads, chooses a day, and shows every request a run would send.

Every client is connected to the stand-in calendar; nothing reaches Intervals.icu.
Expected days are worked out by hand in `conftest.py` and in the comments below.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import httpx2

from tests.ingestion.fake_calendar import Fault
from tests.publishing.conftest import (
    FREE_DAY,
    KEY,
    LOOK_AHEAD,
    LOOK_BACK,
    WINDOW_END,
    WINDOW_START,
    Harness,
    derived,
)

BASE = "/api/v1/athlete/0"
DESCRIPTION = "Test event written by the probe of my-friend-is-a-coach. Safe to delete.\\n\\n"
FIVE_FIELDS = "fields=id,uid,external_id,name,category"


def preview_lines(day: date, attempt: int = 1) -> list[str]:
    """What the preview prints from the line naming the run on, worked out by hand."""
    first = derived(day, attempt, "first-external-id")
    second = derived(day, attempt, "second-external-id")
    second_uid = derived(day, attempt, "second-uid")
    bulk = "POST /athlete/0/events/bulk"
    by_external_id = f"{bulk}?upsert=true&upsertOnUid=false&updatePlanApplied=false"
    by_uid = f"{bulk}?upsert=false&upsertOnUid=true&updatePlanApplied=false"

    def body(start: str, name: str, steps: str, indoor: str, external_id: str) -> str:
        return (
            f'"category": "WORKOUT", "start_date_local": "{day}T{start}", "type": "Ride",'
            f' "name": "TEST my-friend-is-a-coach probe{name} (safe to delete)",'
            f' "description": "{DESCRIPTION}{steps}", "indoor": {indoor},'
            f' "external_id": "{external_id}"'
        )

    created = body("06:00:00", "", "- 10m 50-60%\\n- 5m 70-75%\\n- 5m 50-60%", "true", first)
    change_1 = body(
        "07:00:00", ", change 1", "- 10m 50-60%\\n- 10m 70-75%\\n- 5m 50-60%", "false", first
    )
    change_2 = body(
        "07:00:00", ", change 2", "- 15m 50-60%\\n- 10m 70-75%\\n- 5m 50-60%", "false", first
    )
    change_3 = body(
        "07:00:00", ", change 3", "- 15m 50-60%\\n- 10m 70-75%\\n- 10m 50-60%", "false", first
    )
    second_event = body(
        "08:00:00", ", second event", "- 10m 50-60%\\n- 5m 70-75%\\n- 5m 50-60%", "true", second
    )
    read = f"GET /athlete/0/events?oldest={day}&newest={day}"
    command = f"  uv run python -m app.publishing.probe --send --day {day}"
    if attempt != 1:
        command += f" --attempt {attempt}"
    return [
        f"A run on {day}, attempt {attempt}, sends these requests in this order;"
        " paths are under https://intervals.icu/api/v1.",
        "Before it writes:",
        "  GET /athlete/0",
        f"  {read}&{FIVE_FIELDS}",
        "  It writes only when this read finds no event at all on the day.",
        f"Ten writes, each followed by {read}:",
        "  Step 1, create the first event, matched on external_id:",
        f"    {by_external_id}",
        f"    [{{{created}}}]",
        "  Step 2, the same again:",
        f"    {by_external_id}",
        f"    [{{{created}}}]",
        "  Step 3, the same again:",
        f"    {by_external_id}",
        f"    [{{{created}}}]",
        "  Step 4, change 1, matched on external_id:",
        f"    {by_external_id}",
        f"    [{{{change_1}}}]",
        "  Step 5, change 2, matched on the uid the server gave in step 1:",
        f"    {by_uid}",
        f'    [{{{change_2}, "uid": <the uid the server gave in step 1>}}]',
        "  Step 6, change 3, by the event's own id:",
        "    PUT /athlete/0/events/<the id the server gave in step 1>",
        f"    {{{change_3}}}",
        "  Step 7, create the second event with a uid of ours, matched on uid:",
        f"    {by_uid}",
        f'    [{{{second_event}, "uid": "{second_uid}"}}]',
        "  Step 8, the same again:",
        f"    {by_uid}",
        f'    [{{{second_event}, "uid": "{second_uid}"}}]',
        "  Step 9, delete the first by external_id:",
        "    PUT /athlete/0/events/bulk-delete",
        f'    [{{"external_id": "{first}"}}]',
        "  Step 10, delete the second by its own id:",
        "    PUT /athlete/0/events/bulk-delete",
        '    [{"id": <the id the server gave in step 7>}]',
        "Steps left out: 3 and 4 when step 2 left more than one event on the day;"
        " 5 when the server gave no uid in step 1; 8 when step 7 did not keep our uid.",
        "When a step fails, nothing more is asked, and the cleanup runs.",
        "The cleanup always runs: after the last step, after a failure, after Ctrl-C.",
        f"  {read}&{FIVE_FIELDS}",
        "  when that finds events of the probe's:",
        "    PUT /athlete/0/events/bulk-delete",
        '    [{"id": <the id of an event of the probe\'s on the day>}, one entry for each]',
        f"    {read}&{FIVE_FIELDS}",
        "  when that still finds events of the probe's, for each of them:",
        "    DELETE /athlete/0/events/<the id of an event of the probe's on the day>",
        "  and then:",
        f"    {read}&{FIVE_FIELDS}",
        "  A read of the cleanup that fails is tried up to three times. When the day cannot"
        " be read, the events whose ids came from answers of the run are deleted in the"
        " same two ways all the same.",
        "  An event that an answer named and that no read of the day showed is deleted by id"
        " in the same two ways all the same, and the run then ends saying that this cannot"
        " be confirmed from the day.",
        "An event is the probe's when its id came from an answer of the run, when its"
        " external_id or uid is one the probe makes for that day, or when it is a WORKOUT"
        ' whose name begins with "TEST my-friend-is-a-coach probe".'
        " Nothing else is changed or deleted.",
        "Every request but the first waits half a second.",
        "To send it, only after the athlete's go-ahead for this run:",
        command,
    ]


def test_the_preview_says_what_it_read_and_every_request_of_a_run(harness: Harness) -> None:
    outcome = harness.run()

    assert outcome.code == 0
    assert outcome.lines == [
        "Preview: nothing is written to the calendar.",
        "Time zone America/Sao_Paulo: today there is 2026-12-02.",
        "Events from 2026-09-03 to 2027-01-01: 2, all read.",
        "  per category: NOTE 1, WORKOUT 1",
        "  fields seen: athlete_id, category, description, end_date_local, external_id, id,"
        " indoor, name, oauth_client_id, start_date_local, type, uid, updated",
        # The trip covers 31 January to 2 February, and the hill repeats 3 February.
        "Window from 2027-01-31 to 2027-03-02: 4 of its 31 days hold an event.",
        "Day chosen: 2027-02-04, the first day of the window that holds no event.",
        *preview_lines(FREE_DAY),
    ]


def test_the_preview_only_reads_with_a_client_that_cannot_write(harness: Harness) -> None:
    harness.run()

    assert harness.connects == [(KEY, False)]
    assert harness.calendar.writes == []
    athlete, around_today, window = harness.calendar.requests
    assert athlete.url.path == BASE
    assert around_today.url.path == f"{BASE}/events"
    # The 120 days are read whole, so that every field our parser reads is tried.
    assert dict(around_today.url.params) == {
        "oldest": LOOK_BACK.isoformat(),
        "newest": LOOK_AHEAD.isoformat(),
    }
    # The window is read without a name or a text of any event.
    assert window.url.path == f"{BASE}/events"
    assert dict(window.url.params) == {
        "oldest": WINDOW_START.isoformat(),
        "newest": WINDOW_END.isoformat(),
        "fields": "id,category,start_date_local,end_date_local",
    }
    assert harness.waits == [0.5, 0.5]
    assert harness.probes_events == []


def test_another_attempt_has_ids_of_its_own_and_says_so_in_the_command(
    harness: Harness,
) -> None:
    outcome = harness.run("--attempt", "7")

    assert outcome.code == 0
    assert outcome.lines[7:] == preview_lines(FREE_DAY, attempt=7)
    assert derived(FREE_DAY, 1, "first-external-id") not in outcome.output


def test_an_event_over_several_days_and_busy_first_days_push_the_day_on(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness()
    # A note from 4 to 6 February, both included, and a workout on 7 February.
    harness.calendar.add(
        start_date_local="2027-02-04T00:00:00", end_date_local="2027-02-06T00:00:00"
    )
    harness.calendar.add(start_date_local="2027-02-07T05:30:00", category="WORKOUT")

    outcome = harness.run()

    assert "Window from 2027-01-31 to 2027-03-02: 8 of its 31 days hold an event." in outcome.lines
    assert "Day chosen: 2027-02-08, the first day of the window that holds no event." in (
        outcome.lines
    )


def test_an_event_that_began_before_the_window_covers_its_first_days(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness(seeded=False)
    # From 28 January to 1 February: of the window, 31 January and 1 February.
    harness.calendar.add(
        start_date_local="2027-01-28T00:00:00", end_date_local="2027-02-01T00:00:00"
    )

    outcome = harness.run()

    assert "Window from 2027-01-31 to 2027-03-02: 2 of its 31 days hold an event." in outcome.lines
    assert "Day chosen: 2027-02-02, the first day of the window that holds no event." in (
        outcome.lines
    )


def test_today_is_the_athletes_day_before_midnight_utc_in_sao_paulo(
    make_harness: Callable[..., Harness],
) -> None:
    # 01:30 UTC on 2 December is 22:30 on 1 December in São Paulo (UTC-3). Plus 60
    # days: 30 to 31 December and 30 more is 30 January. Plus 90: 31 January is 61,
    # 28 February is 89, and 1 March is 90.
    harness = make_harness(now=datetime(2026, 12, 2, 1, 30, tzinfo=UTC), seeded=False)

    outcome = harness.run()

    assert outcome.lines[1:2] == ["Time zone America/Sao_Paulo: today there is 2026-12-01."]
    assert "Window from 2027-01-30 to 2027-03-01: 0 of its 31 days hold an event." in outcome.lines
    assert "Day chosen: 2027-01-30, the first day of the window that holds no event." in (
        outcome.lines
    )


def test_today_is_the_athletes_day_after_midnight_utc_in_auckland(
    make_harness: Callable[..., Harness],
) -> None:
    # 12:30 UTC on 2 December is 01:30 on 3 December in Auckland (UTC+13 in its
    # summer). Plus 60 days: 28 to 31 December, 31 to 31 January, and 1 more is
    # 1 February. Plus 90: 28 February is 87 and 3 March is 90.
    harness = make_harness(
        now=datetime(2026, 12, 2, 12, 30, tzinfo=UTC), seeded=False, timezone="Pacific/Auckland"
    )

    outcome = harness.run()

    assert outcome.lines[1:2] == ["Time zone Pacific/Auckland: today there is 2026-12-03."]
    assert "Window from 2027-02-01 to 2027-03-03: 0 of its 31 days hold an event." in outcome.lines
    assert "Day chosen: 2027-02-01, the first day of the window that holds no event." in (
        outcome.lines
    )


# --- refusals ------------------------------------------------------------------------------


def test_with_every_day_of_the_window_taken_no_day_is_offered(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness(seeded=False)
    harness.calendar.add(
        start_date_local="2027-01-30T00:00:00", end_date_local="2027-03-03T00:00:00"
    )

    outcome = harness.run()

    assert outcome.code == 1
    assert outcome.lines[-2:] == [
        "Window from 2027-01-31 to 2027-03-02: 31 of its 31 days hold an event.",
        "Every day of the window holds an event, so no day can be chosen.",
    ]
    assert harness.calendar.writes == []


def test_an_event_of_the_window_without_a_readable_start_stops_the_choice(
    harness: Harness,
) -> None:
    def drop_a_start(request: httpx2.Request, payload: Any) -> Any:
        if request.url.params.get("fields") == "id,category,start_date_local,end_date_local":
            return [
                {name: value for name, value in payload[0].items() if name != "start_date_local"}
            ]
        return payload

    harness.rewrite = drop_a_start

    outcome = harness.run()

    assert outcome.code == 1
    assert outcome.last == (
        "An event of the window has no start that can be read, so no day can be chosen."
    )
    assert "Day chosen" not in outcome.output


def test_without_a_time_zone_the_preview_refuses(harness: Harness) -> None:
    def no_zone(request: httpx2.Request, payload: Any) -> Any:
        if request.url.path == BASE:
            return {**payload, "timezone": None}
        return payload

    harness.rewrite = no_zone

    outcome = harness.run()

    assert outcome.code == 1
    assert outcome.lines == [
        "Preview: nothing is written to the calendar.",
        "The athlete's time zone is not set, or is not one this machine knows,"
        " so the days cannot be worked out.",
    ]
    assert len(harness.calendar.requests) == 1


def test_with_a_time_zone_python_does_not_know_the_preview_refuses(
    make_harness: Callable[..., Harness],
) -> None:
    harness = make_harness(timezone="Mars/Olympus_Mons")

    outcome = harness.run()

    assert outcome.code == 1
    assert outcome.last == (
        "The athlete's time zone is not set, or is not one this machine knows,"
        " so the days cannot be worked out."
    )


def test_events_that_cannot_be_read_offer_no_run(harness: Harness) -> None:
    # Made up: a value of `indoor` that is neither true nor false. Sorted by start, it
    # is the second of the 120 days' events (index 1).
    harness.calendar.add(start_date_local="2026-11-25T09:00:00", indoor="now and then")

    outcome = harness.run()

    assert outcome.code == 1
    assert outcome.lines[2:] == [
        "The events from 2026-09-03 to 2027-01-01 could not be read:"
        " /athlete/0/events: unexpected reply: 1.indoor (bool_parsing)",
        "A run could not read the day either, so none is offered.",
    ]
    assert "now and then" not in outcome.output
    assert len(harness.calendar.requests) == 2


def test_a_failed_read_of_the_athlete_offers_nothing(harness: Harness) -> None:
    harness.calendar.fault_at(1, Fault.answer(503))

    outcome = harness.run()

    assert outcome.code == 1
    assert outcome.lines == [
        "Preview: nothing is written to the calendar.",
        "Could not read the athlete: /athlete/0: HTTP 503.",
    ]
