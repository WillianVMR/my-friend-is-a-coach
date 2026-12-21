"""The probe of race legs (`app/publishing/race_probe.py`): its preview, a run, --keep, --clean.

Every client is connected to the stand-in calendar the tests of the probe of 14.2 use
(`tests/publishing/conftest.py`); nothing reaches Intervals.icu, and the guard there
fails a test that builds a real client. The calendar is seeded with the athlete's own
made-up events, which every test shows untouched and never printed. The expected texts
are worked out by hand in `test_race.py`'s olympic test.
"""

import io
import json
from datetime import date
from typing import Any

import httpx2

from app.publishing import race_probe
from app.publishing.race import leg_external_id
from tests.publishing.conftest import FREE_DAY, KEY, MARKER, Harness, Outcome

DAY = FREE_DAY
COMMAND = "uv run python -m app.publishing.race_probe"
NAME = f"{MARKER} race (safe to delete)"
EMPTY = f"The day {DAY} holds no event, as before the run."
NOTHING_WRITTEN = "Nothing was written to the calendar."

TEXTS = (
    "- 1500mtr 1:40/100m-1:43/100m Pace\n\nTime at this range: 25m to 25m45s",
    "- 40km 91-98% LTHR\n\nPower equivalent: 225-238 W",
    "- 10km 4:33/km-4:47/km Pace\n\nTime at this range: 45m30s to 47m50s",
)
# A number the server might work out from the athlete's settings: never printed.
SERVERS_OWN = 987_654


def race(harness: Harness, *argv: str) -> Outcome:
    out = io.StringIO()
    code = race_probe.main(
        list(argv),
        connect=harness.connect,
        clock=lambda: harness.now,
        sleep=harness.sleep,
        out=out,
    )
    output = out.getvalue()
    harness.outputs.append(output)
    harness.assert_nothing_personal(output)
    return Outcome(code, output)


def probes_on(harness: Harness, day: date) -> list[dict[str, Any]]:
    return [event for event in harness.calendar.events_on(day) if event["name"].startswith(MARKER)]


# --- the preview -----------------------------------------------------------------------------


def test_the_preview_chooses_the_free_day_and_shows_the_write_whole(harness: Harness) -> None:
    outcome = race(harness)

    assert outcome.code == 0
    assert harness.calendar.writes == []
    assert harness.connects == [(KEY, False)]
    assert f"Day chosen: {DAY}, the first day of the window that holds no event." in outcome.lines
    at = outcome.lines.index(
        "One write, the three legs of a made-up olympic triathlon, then a read of the day:"
    )
    assert outcome.lines[at + 1] == (
        "  POST /athlete/0/events/bulk?upsert=true&upsertOnUid=false&updatePlanApplied=false"
    )
    body = json.loads(outcome.lines[at + 2])
    assert [event["description"] for event in body] == list(TEXTS)
    assert [event["name"] for event in body] == [
        f"{NAME} · {leg}" for leg in ("Swim", "Ride", "Run")
    ]
    assert [event["start_date_local"] for event in body] == [
        f"{DAY}T07:00:00",
        f"{DAY}T07:01:00",
        f"{DAY}T07:02:00",
    ]
    # The made-up race is a triathlon: its swim in open water (the athlete, 2026-12-21).
    assert [event["type"] for event in body] == ["OpenWaterSwim", "Ride", "Run"]
    assert {event["indoor"] for event in body} == {False}
    assert [event["external_id"] for event in body] == [
        leg_external_id(race_probe.GOAL_ID, n) for n in (1, 2, 3)
    ]
    assert "    - 40km 91-98% LTHR" in outcome.lines
    assert outcome.lines[-4:] == [
        "To send it, only after the athlete's go-ahead for this run:",
        f"  {COMMAND} --send --day {DAY}",
        "To send it and leave the three legs there to look at, after the same go-ahead:",
        f"  {COMMAND} --send --keep --day {DAY}",
    ]


# --- a run -----------------------------------------------------------------------------------


def test_a_run_sends_what_the_preview_showed_reads_each_leg_and_leaves_nothing(
    harness: Harness,
) -> None:
    shown = race(harness)
    at = shown.lines.index(
        "One write, the three legs of a made-up olympic triathlon, then a read of the day:"
    )

    outcome = race(harness, "--send", "--day", DAY.isoformat())

    assert outcome.code == 0, outcome.output
    assert harness.connects[-1] == (KEY, True)
    posts = [request for request in harness.calendar.writes if request.method == "POST"]
    assert len(posts) == 1
    assert json.loads(posts[0].content) == json.loads(shown.lines[at + 2])
    assert "The write: the answer held 3 events." in outcome.lines
    assert "The day holds 3 events, 3 of them the probe's." in outcome.lines
    for place, sport in enumerate(("Swim", "Ride", "Run"), start=1):
        assert f"Leg {place}, {sport}:" in outcome.lines
    assert outcome.lines.count("  on the day: yes") == 3
    assert outcome.lines.count("  type kept: yes; text kept: yes") == 3
    # The stand-in reads no workout from a text.
    assert outcome.lines.count("  read as a workout (workout_doc): no") == 3
    assert outcome.lines.count("  steps: 0") == 3
    # The stand-in's planned time: a minute for each step line of whole minutes, none here.
    assert "  a planned time came back: yes; within our 1500 to 1545 seconds: no" in outcome.lines
    assert "  a planned time came back: yes" in outcome.lines
    assert outcome.last == EMPTY
    assert probes_on(harness, DAY) == []


def test_a_run_says_what_the_server_read_and_never_a_number_of_its_own(
    harness: Harness,
) -> None:
    def read_as_a_workout(request: httpx2.Request, payload: Any) -> Any:
        if request.method != "GET" or not isinstance(payload, list):
            return payload
        for event in payload:
            kind = event.get("type")
            if kind is not None and str(event.get("name", "")).startswith(MARKER):
                metres = {"Ride": 40_000, "OpenWaterSwim": 1500}.get(kind, 10_000)
                target: dict[str, Any] = {"hr": {"start": 91, "end": 98, "units": "%lthr"}}
                if kind != "Ride":
                    target = {
                        "pace": {"start": SERVERS_OWN, "end": SERVERS_OWN, "units": "made_up"}
                    }
                event["workout_doc"] = {
                    "steps": [{"distance": metres, "duration": SERVERS_OWN, **target}],
                    "duration": SERVERS_OWN,
                }
                event["moving_time"] = SERVERS_OWN
                event["icu_training_load"] = SERVERS_OWN
        return payload

    harness.rewrite = read_as_a_workout

    outcome = race(harness, "--send", "--day", DAY.isoformat())

    assert outcome.code == 0, outcome.output
    assert str(SERVERS_OWN) not in outcome.output
    swim = outcome.lines.index("Leg 1, Swim:")
    ride = outcome.lines.index("Leg 2, Ride:")
    assert outcome.lines[swim + 4 : swim + 15] == [
        "  read as a workout (workout_doc): yes",
        "  fields naming a workout: workout_doc",
        "  workout_doc fields: duration, steps",
        "  steps: 1",
        "  the first step's fields: distance, duration, pace",
        "  the step has a distance: yes; it is our 1500 m: yes",
        "  the step has a duration: yes",
        "  its target read as pace: yes (end, start, units)",
        "  its target read as heart rate: no",
        "  its target read as power: no",
        # 987,654 seconds is not in 25 min to 25 min 45 s.
        "  a planned time came back: yes; within our 1500 to 1545 seconds: no",
    ]
    assert "  the step has a distance: yes; it is our 40000 m: yes" in outcome.lines[ride:]
    assert "  its target read as heart rate: yes (end, start, units)" in outcome.lines[ride:]
    assert outcome.last == EMPTY


def test_keep_leaves_the_three_legs_and_clean_finds_and_deletes_them(harness: Harness) -> None:
    kept = race(harness, "--send", "--keep", "--day", DAY.isoformat())

    assert kept.code == 0, kept.output
    assert len(probes_on(harness, DAY)) == 3
    assert kept.last == (
        f'The three legs are left on {DAY}, named "{NAME} · ...". To delete them, after a new'
        f" go-ahead: {COMMAND} --clean --send --day {DAY}"
    )

    writes = len(harness.calendar.writes)
    looked = race(harness, "--clean", "--day", DAY.isoformat())
    assert looked.code == 3
    assert len(harness.calendar.writes) == writes
    assert f"The day {DAY} holds 3 events; 3 of them are the probe's." in looked.lines
    assert looked.last == (
        f"Nothing was deleted. To delete them, after a new go-ahead: {COMMAND} --clean --send"
        f" --day {DAY}"
    )

    cleaned = race(harness, "--clean", "--send", "--day", DAY.isoformat())
    assert cleaned.code == 0, cleaned.output
    assert cleaned.last == f"Nothing of the probe's is left on {DAY}."
    assert probes_on(harness, DAY) == []


def test_a_kept_run_leaves_the_day_taken_so_a_second_run_writes_nothing(harness: Harness) -> None:
    race(harness, "--send", "--keep", "--day", DAY.isoformat())
    writes = len(harness.calendar.writes)

    again = race(harness, "--send", "--day", DAY.isoformat())

    assert again.code == 3
    assert len(harness.calendar.writes) == writes
    assert again.lines[-2:] == [
        "3 of them are the probe's, left by an earlier run."
        f" To look: {COMMAND} --clean --day {DAY}",
        NOTHING_WRITTEN,
    ]


def test_a_run_on_a_day_that_holds_an_event_writes_nothing(harness: Harness) -> None:
    taken = date(2027, 2, 3)

    outcome = race(harness, "--send", "--day", taken.isoformat())

    assert outcome.code == 1
    assert harness.calendar.writes == []
    assert outcome.lines[-2:] == [
        "The day holds 1 event, so nothing is written: a run writes only on a day that holds none.",
        NOTHING_WRITTEN,
    ]


def test_a_run_outside_the_window_writes_nothing(harness: Harness) -> None:
    outcome = race(harness, "--send", "--day", "2027-01-30")

    assert outcome.code == 1
    assert harness.calendar.writes == []
    assert outcome.lines[-2:] == [
        "2027-01-30 is not in the window from 2027-01-31 to 2027-03-02.",
        NOTHING_WRITTEN,
    ]


def test_keep_goes_with_send_alone(harness: Harness) -> None:
    assert race(harness, "--keep").code == 2
    assert race(harness, "--clean", "--keep", "--day", DAY.isoformat()).code == 2
    assert race(harness, "--day", DAY.isoformat()).code == 2
    assert harness.connects == []


# --- --race half: a run's step as a decimal of kilometres (R420) ------------------------------

HALF_STEPS = ("- 1900mtr ", "- 90km ", "- 21.097km ")
HALF_LINE = (
    "One write, the three legs of a made-up half-distance triathlon, then a read of the day:"
)


def test_race_olympic_is_the_default_byte_for_byte(harness: Harness) -> None:
    default = race(harness)
    named = race(harness, "--race", "olympic")

    assert named.code == default.code == 0
    assert named.output == default.output

    race(harness, "--send", "--day", DAY.isoformat())
    race(harness, "--send", "--race", "olympic", "--day", DAY.isoformat())
    posts = [request.content for request in harness.calendar.writes if request.method == "POST"]
    assert len(posts) == 2
    assert posts[0] == posts[1]
    assert [event["description"] for event in json.loads(posts[0])] == list(TEXTS)


def test_the_preview_of_half_names_the_race_and_repeats_it_in_the_commands(
    harness: Harness,
) -> None:
    outcome = race(harness, "--race", "half")

    assert outcome.code == 0
    assert harness.calendar.writes == []
    assert harness.connects == [(KEY, False)]
    at = outcome.lines.index(HALF_LINE)
    body = json.loads(outcome.lines[at + 2])
    assert [event["description"].splitlines()[0] for event in body] == [
        "- 1900mtr 1:42/100m-1:46/100m Pace",
        "- 90km 81-88% LTHR",
        "- 21.097km 4:57/km-5:14/km Pace",
    ]
    # The same names and ids as the olympic race, so the cleanup and --clean know them.
    assert [event["name"] for event in body] == [
        f"{NAME} · {leg}" for leg in ("Swim", "Ride", "Run")
    ]
    assert [event["external_id"] for event in body] == [
        leg_external_id(race_probe.GOAL_ID, n) for n in (1, 2, 3)
    ]
    assert outcome.lines[-4:] == [
        "To send it, only after the athlete's go-ahead for this run:",
        f"  {COMMAND} --send --day {DAY} --race half",
        "To send it and leave the three legs there to look at, after the same go-ahead:",
        f"  {COMMAND} --send --keep --day {DAY} --race half",
    ]


def test_a_run_of_half_sends_the_decimal_and_says_its_own_metres_and_times(
    harness: Harness,
) -> None:
    def read_as_a_workout(request: httpx2.Request, payload: Any) -> Any:
        if request.method != "GET" or not isinstance(payload, list):
            return payload
        for event in payload:
            kind = event.get("type")
            if kind is not None and str(event.get("name", "")).startswith(MARKER):
                metres = {"Ride": 90_000, "OpenWaterSwim": 1900}.get(kind, 21_097)
                event["workout_doc"] = {"steps": [{"distance": metres, "duration": 1}]}
                # Inside the run's 6266 to 6624 s, outside the swim's 1938 to 2014 s.
                event["moving_time"] = 6300
        return payload

    harness.rewrite = read_as_a_workout

    outcome = race(harness, "--send", "--race", "half", "--day", DAY.isoformat())

    assert outcome.code == 0, outcome.output
    posts = [request for request in harness.calendar.writes if request.method == "POST"]
    assert len(posts) == 1
    sent = [event["description"] for event in json.loads(posts[0].content)]
    assert [text.startswith(step) for text, step in zip(sent, HALF_STEPS, strict=True)] == [
        True,
        True,
        True,
    ]
    assert "  the step has a distance: yes; it is our 1900 m: yes" in outcome.lines
    assert "  the step has a distance: yes; it is our 90000 m: yes" in outcome.lines
    assert "  the step has a distance: yes; it is our 21097 m: yes" in outcome.lines
    assert "  a planned time came back: yes; within our 1938 to 2014 seconds: no" in outcome.lines
    assert "  a planned time came back: yes; within our 6266 to 6624 seconds: yes" in outcome.lines
    assert outcome.last == EMPTY
    assert probes_on(harness, DAY) == []


def test_a_mistyped_race_is_refused(harness: Harness) -> None:
    assert race(harness, "--race", "full").code == 2
    assert race(harness, "--race", "Half").code == 2
    assert race(harness, "--send", "--race", "", "--day", DAY.isoformat()).code == 2
    assert harness.connects == []
    assert harness.calendar.writes == []
