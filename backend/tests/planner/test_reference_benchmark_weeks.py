"""The reference weeks of the triathlete with a benchmark series (spec 11.3; step B4, part
1): `tests.planner.reference`, `BENCHMARK_TRIATHLETE`.

She is the triathlete exactly as she is (`test_reference_triathlon_weeks.py`), on the
shipped Polarized file, but for one made-up number: the completed load of her last build
week before the plan is 150, a third of the triathlete's 450. A benchmark series runs on
her own FTP of 250 W, with the shipped ride: 75 minutes on the trainer, 10 at 50% to
60%, 60 at 70% and 5 at 45% to 55%, a planned load of 57.2.

Worked out by hand from what the athlete approved on 2026-12-30 and the checker's
rulings A to F:

- her plan is the triathlete's week for week, from Monday 4 January to the event's week,
  12 weeks: the same phases and kinds, every target a third of the triathlete's, since
  a week's target follows the reference load and her ceilings are the triathlete's;
- her recovery weeks are those of 18 January, in the base, and 15 February, in the build
  phase; each is asked for the ride, and no other week is: the others are build weeks
  and the two weeks of the taper, the last the event's week;
- the week of 18 January aims at 109.6. Its key session is a swim of 39.3; with the
  ride's 57.2 the week comes to 96.5, within its target, and the 13.1 left are under
  the least of any easy session (a run of 30 minutes is 34.4). The ride stands on the
  latest day that holds it, Sunday 24 January, from her window's start at 07:00, alone
  on its day, with no key session on Saturday;
- the week of 15 February aims at 130.5. Its key session is a ride of 79.2; with the
  ride's 57.2 that is 136.4, above the target on any day, and the ride never costs a
  key session (ruling A): the week has no room for it and is the week built without it
  (ruling F: an honest small week), which says so in one fixed sentence;
- no reference load leaves the ride out of her first recovery week and holds it in her
  second, the order ruling F named: the first one's key session is the lighter.

The triathlete on her own reference load of 450 holds the ride in both recovery weeks;
the last tests here read those two weeks, which no file stores.
"""

import json
from dataclasses import replace
from datetime import date, time
from functools import cache
from typing import Any

import pytest

from app.methodology.benchmark_rides import shipped
from app.planner import benchmarks
from app.planner.model import PlannedSession, PlannedStep
from app.planner.week import BuiltWeek, build_week
from app.validation.week import validate_week
from tests.planner.reference import (
    ATHLETES,
    BENCHMARK_FIXTURE,
    BENCHMARK_FTP,
    BENCHMARK_TRIATHLETE,
    MARKER_EVENT_TRIATHLETE,
    TRIATHLETE,
    Athlete,
    Planned,
    benchmark_of,
    context_of,
    fixture,
    outline,
    phase_ceilings,
    plan,
    reference_weeks,
    shown,
)
from tests.planner.test_reference_weeks import differences

MINUTE = 60
RIDE = shipped().ride
RIDE_ID = "benchmark_ride"
FIRST_RECOVERY = date(2027, 1, 18)
BUILD_WEEK = date(2027, 2, 8)
RECOVERY = date(2027, 2, 15)
EVENT_WEEK = date(2027, 3, 22)


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer.week.sessions


def week_of_monday(monday: date, athlete: Athlete = BENCHMARK_TRIATHLETE) -> Planned:
    return next(one for one in plan(athlete) if one.outline_week.week.first_day == monday)


def described(planned: Planned) -> list[tuple[date, time, str, str | None, float, str]]:
    return [
        (one.day, one.start, one.sport, one.template_id, one.seconds / MINUTE, one.reason)
        for one in sessions_of(planned)
    ]


def stored() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(BENCHMARK_FIXTURE.read_text(encoding="utf-8"))
    return data


# --- who she is ----------------------------------------------------------------------------


def test_she_is_the_triathlete_but_for_her_reference_load_with_a_series_on_her_ftp() -> None:
    for field in (
        "snapshot",
        "template",
        "limits",
        "preferences",
        "levels",
        "sports",
        "fitness",
        "file",
        "doubles",
        "events",
        "goal",
        "beside_event",
        "distance",
        "first_monday",
    ):
        assert getattr(BENCHMARK_TRIATHLETE, field) == getattr(TRIATHLETE, field), field
    assert (TRIATHLETE.reference_load, BENCHMARK_TRIATHLETE.reference_load) == (450.0, 150.0)
    assert BENCHMARK_TRIATHLETE.benchmark == BENCHMARK_FTP == 250
    assert BENCHMARK_TRIATHLETE.snapshot.ftp == 250.0
    assert BENCHMARK_TRIATHLETE.fixture.name == "reference_benchmark_weeks.json"


def test_her_benchmark_is_the_shipped_ride_read_through_the_loader() -> None:
    assert benchmark_of(BENCHMARK_TRIATHLETE) == (RIDE, 250)
    assert (RIDE.id, RIDE.name, RIDE.environment) == (RIDE_ID, "Benchmark ride", "trainer")
    assert benchmark_of(TRIATHLETE) is None


def test_she_stands_last_the_sixteenth_and_no_other_has_a_series() -> None:
    assert len(ATHLETES) == 16
    assert ATHLETES[-1] is BENCHMARK_TRIATHLETE
    assert ATHLETES[-2] is MARKER_EVENT_TRIATHLETE
    assert [one.name for one in ATHLETES if one.benchmark is not None] == [
        "triathlete with a benchmark series"
    ]
    assert len({one.fixture for one in ATHLETES}) == 16


# --- her outline ---------------------------------------------------------------------------


def test_her_outline_is_the_triathletes_at_a_third_of_every_target() -> None:
    assert phase_ceilings(BENCHMARK_TRIATHLETE) == phase_ceilings(TRIATHLETE)
    hers = outline(phase_ceilings(BENCHMARK_TRIATHLETE), BENCHMARK_TRIATHLETE).weeks
    triathletes = outline(phase_ceilings(TRIATHLETE), TRIATHLETE).weeks

    assert [
        (one.week.first_day, one.phase, one.kind, one.planned_days, one.set_by) for one in hers
    ] == [
        (one.week.first_day, one.phase, one.kind, one.planned_days, one.set_by)
        for one in triathletes
    ]
    assert [one.target_load for one in hers] == pytest.approx(
        [one.target_load / 3 for one in triathletes]
    )
    assert [(one.week.first_day, one.kind) for one in hers if one.kind == "recovery"] == [
        (FIRST_RECOVERY, "recovery"),
        (RECOVERY, "recovery"),
    ]


# --- her weeks -----------------------------------------------------------------------------


def test_her_reference_weeks_are_her_two_recovery_weeks_a_build_week_and_the_event() -> None:
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in reference_weeks(BENCHMARK_TRIATHLETE)
    ] == [
        ("first_recovery", FIRST_RECOVERY, "base", "recovery"),
        ("build", BUILD_WEEK, "build", "build"),
        ("recovery", RECOVERY, "build", "recovery"),
        ("event", EVENT_WEEK, "taper", "taper"),
    ]


def test_her_recovery_weeks_alone_are_asked_for_the_ride_and_every_week_passes() -> None:
    asked = []
    for one in plan(BENCHMARK_TRIATHLETE):
        monday = one.outline_week.week.first_day
        if one.inputs.benchmark is not None:
            assert one.inputs.benchmark == (RIDE, 250)
            asked.append(monday)
        else:
            assert benchmarks.rides(sessions_of(one)) == ()
        assert isinstance(one.answer, BuiltWeek)
        # Nothing is excused for the ride: the week passes every check as any week does.
        assert validate_week(one.answer.week, context_of(one.inputs)) == [], monday
        assert not one.answer.above_target

    assert asked == [FIRST_RECOVERY, RECOVERY]


def test_her_first_recovery_week_holds_the_ride_alone_on_sunday() -> None:
    week = week_of_monday(FIRST_RECOVERY)
    sunday = date(2027, 1, 24)

    assert described(week) == [
        (
            date(2027, 1, 19),
            time(6, 0),
            "swim",
            "swim_short_intervals",
            pytest.approx(27.7, abs=0.05),
            "key",
        ),
        (sunday, time(7, 0), "bike", RIDE_ID, 75, "fill"),
    ]
    [ride] = benchmarks.rides(sessions_of(week))
    assert ride.steps == (
        PlannedStep("warmup", 600, "ftp", (0.50, 0.60), None, (125, 150)),
        PlannedStep("work", 3_600, "ftp", (0.70, 0.70), None, (175, 175)),
        PlannedStep("cooldown", 300, "ftp", (0.45, 0.55), None, (113, 138)),
    )
    assert (ride.environment, ride.key, ride.level) == ("trainer", False, None)
    assert benchmarks.held(sessions_of(week), week.inputs.before)
    assert not benchmarks.left_out(week.inputs.benchmark, sessions_of(week))
    # 39.3 and 57.2, within the target of 109.6; what is left is under any easy
    # session's least.
    assert isinstance(week.answer, BuiltWeek)
    assert week.outline_week.target_load == pytest.approx(109.6, abs=0.05)
    assert ride.load == pytest.approx(57.2, abs=0.05)
    assert week.answer.load == pytest.approx(39.3 + 57.2, abs=0.1)


def test_her_second_recovery_week_has_no_room_for_the_ride() -> None:
    week = week_of_monday(RECOVERY)
    assert isinstance(week.answer, BuiltWeek)
    sessions = sessions_of(week)

    assert described(week) == [
        (date(2027, 2, 16), time(6, 0), "bike", "bike_short_intervals", 65, "key"),
        (date(2027, 2, 17), time(6, 0), "run", "run_endurance_outdoor", 30, "fill"),
    ]
    assert week.inputs.benchmark == (RIDE, 250)
    assert benchmarks.left_out(week.inputs.benchmark, sessions)
    # The key ride's 79.2 and the ride's 57.2 are above the target of 130.5, and the ride
    # never costs a key session (ruling A).
    key = sessions[0]
    assert week.outline_week.target_load == pytest.approx(130.5, abs=0.05)
    assert key.load == pytest.approx(79.2, abs=0.05)
    assert key.load + 57.2 > week.outline_week.target_load
    # The week built without it, field for field (ruling F).
    assert week.answer == build_week(replace(week.inputs, benchmark=None))


def test_her_build_week_and_her_events_week_are_asked_for_none() -> None:
    for monday in (BUILD_WEEK, EVENT_WEEK):
        week = week_of_monday(monday)
        assert week.inputs.benchmark is None
        assert all(one.template_id != RIDE_ID for one in sessions_of(week))


# --- the stored file -----------------------------------------------------------------------


def test_her_recovery_weeks_write_their_benchmark_and_the_others_nothing_of_it() -> None:
    assert [(one["which"], one.get("benchmark")) for one in stored()] == [
        ("first_recovery", {"ftp": 250, "held": True}),
        ("build", None),
        ("recovery", {"ftp": 250, "held": False}),
        ("event", None),
    ]
    assert ["benchmark" in one for one in stored()] == [True, False, True, False]
    # Nothing marks the ride itself: it is known by its template's id.
    rides = [
        session
        for week in stored()
        for session in week["sessions"]
        if session["template_id"] == RIDE_ID
    ]
    assert [(one["date"], one["start"], one["environment"], one["reason"]) for one in rides] == [
        ("2027-01-24", "07:00", "trainer", "fill")
    ]


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = BENCHMARK_FIXTURE.read_text(encoding="utf-8")
    assert differences(json.loads(text), fixture(BENCHMARK_TRIATHLETE)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(json.loads(text), indent=2) + "\n"


def test_no_other_athletes_file_writes_a_benchmark_or_holds_the_ride() -> None:
    for athlete in ATHLETES:
        if athlete is BENCHMARK_TRIATHLETE:
            continue
        for week in json.loads(athlete.fixture.read_text(encoding="utf-8")):
            assert "benchmark" not in week, athlete.name
            assert week["which"] != "first_recovery", athlete.name
            assert all(one["template_id"] != RIDE_ID for one in week["sessions"]), athlete.name


def test_no_other_athletes_week_is_asked_for_the_ride() -> None:
    for athlete in ATHLETES:
        if athlete is BENCHMARK_TRIATHLETE:
            continue
        assert all(one.inputs.benchmark is None for one in plan(athlete)), athlete.name


def test_her_lines_say_where_the_ride_stands_and_that_it_was_left_out() -> None:
    lines = shown(BENCHMARK_TRIATHLETE).splitlines()

    assert lines[0].startswith(
        "First recovery week, Mon 18 Jan to Sun 24 Jan 2027: base phase, recovery week; "
        "target 109.6 (progression)"
    )
    assert "  Benchmark ride: Sun 24 Jan at 07:00, on the series' FTP of 250 W" in lines
    assert f"  Benchmark ride: {benchmarks.LEFT_OUT}" in lines
    assert sum(line.startswith("  Benchmark ride: ") for line in lines) == 2
    # In the lines of the whole plan, her two recovery weeks alone.
    assert [line[:10] for line in lines if line.endswith("  benchmark: held")] == ["2027-01-18"]
    assert [line[:10] for line in lines if line.endswith("  benchmark: left out")] == ["2027-02-15"]
    assert sum("benchmark: " in line for line in lines) == 2


def test_the_triathletes_lines_say_nothing_of_a_benchmark() -> None:
    assert "enchmark" not in shown(TRIATHLETE)


# --- the triathlete on her own reference load ----------------------------------------------


@cache
def on_her_own_load() -> Athlete:
    """The triathlete exactly, her reference load of 450, with the same series: stored in
    no file, read here for two weeks with room for the ride."""
    return replace(
        BENCHMARK_TRIATHLETE,
        name="triathlete with a benchmark series on her own load",
        reference_load=TRIATHLETE.reference_load,
    )


def test_on_her_own_load_both_recovery_weeks_hold_the_ride() -> None:
    first = week_of_monday(FIRST_RECOVERY, on_her_own_load())
    second = week_of_monday(RECOVERY, on_her_own_load())

    # The key ride on Tuesday, a run and a swim, and the ride on Sunday in place of the
    # week's easy riding.
    assert described(first) == [
        (date(2027, 1, 19), time(6, 0), "bike", "bike_long_intervals", 75, "key"),
        (date(2027, 1, 20), time(6, 0), "run", "run_endurance_outdoor", 90, "fill"),
        (date(2027, 1, 21), time(18, 30), "swim", "swim_endurance_pool", 60, "fill"),
        (date(2027, 1, 24), time(7, 0), "bike", RIDE_ID, 75, "fill"),
    ]
    # A key run, and beside the ride one easy ride, on her long ride's day and called
    # long as beside any other easy ride; the benchmark ride never is (ruling D).
    assert described(second) == [
        (date(2027, 2, 16), time(6, 0), "run", "run_long_intervals", 55, "key"),
        (date(2027, 2, 16), time(18, 30), "swim", "swim_endurance_pool", 30, "fill"),
        (date(2027, 2, 17), time(6, 0), "run", "run_endurance_outdoor", 65, "fill"),
        (date(2027, 2, 18), time(18, 30), "swim", "swim_endurance_pool", 50, "fill"),
        (date(2027, 2, 20), time(7, 0), "bike", "bike_endurance_outdoor", 120, "long"),
        (date(2027, 2, 21), time(7, 0), "bike", RIDE_ID, 75, "fill"),
    ]
    for week in (first, second):
        assert isinstance(week.answer, BuiltWeek)
        assert benchmarks.held(sessions_of(week), week.inputs.before)
        assert validate_week(week.answer.week, context_of(week.inputs)) == []
        assert not week.answer.above_target
        assert week.answer.load <= week.outline_week.target_load


def test_on_her_own_load_no_week_holds_fewer_key_sessions_for_the_ride() -> None:
    for monday in (FIRST_RECOVERY, RECOVERY):
        week = week_of_monday(monday, on_her_own_load())
        plain = build_week(replace(week.inputs, benchmark=None))
        assert isinstance(plain, BuiltWeek)
        assert sum(one.key for one in sessions_of(week)) == sum(
            one.key for one in plain.week.sessions
        )
