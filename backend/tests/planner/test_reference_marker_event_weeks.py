"""The reference weeks of the triathlete with an A event and a marker goal (spec 11.3):
`tests.planner.reference`, `MARKER_EVENT_TRIATHLETE`.

She is the triathlete exactly as she is (`test_reference_triathlon_weeks.py`), with her
A event on Sunday 28 March 2027 and, beside it, a made-up marker goal for the FTP: its
day Sunday 21 February 2027 and a block of 6 weeks (step 17 of stage 3, part 2). Her
test is the shipped `bike_ftp_test_20`.

Worked out by hand from the rules the athlete approved on 2026-12-11:

- her plan is the triathlete's: from Monday 4 January to the event's week, 12 weeks,
  the places counted back from the event (ruling 3: the goal moves nothing and changes
  no load), so every week has the triathlete's phase, kind and target: the base the
  three weeks from 4 January, the build phase the seven weeks from 25 January, the
  taper the weeks of 15 and 22 March, the recovery weeks those of 18 January and 15
  February;
- the goal's test week is the week that holds its day, Monday 15 February to Sunday
  21 February, a recovery week of the build phase; it is not after the event's week,
  so the goal is read (ruling 1); its block is the 6 weeks that end with it, from
  Monday 11 January: two base weeks (11 and 18 January) and four of the build phase
  (25 January, 1, 8 and 15 February), each a base or a build week, so each has the
  bike as its focus (ruling 2), and no other week has one;
- the outline's phases are split where the focus begins and ends (ruling 6): a plain
  base (4 to 10 January), a base with the focus (11 to 24 January), a build with the
  focus (25 January to 21 February), a plain build (22 February to 14 March) and the
  taper (15 to 28 March);
- the test week has the focus, so it asks its test (ruling 4), the week's one key
  session, placed as late as the rules allow: Sunday 21 February, in its window 07:00
  to 10:00, which holds the test's 81 minutes (20 + 3 x (1 + 1) + 5 + 5 + 10 + 20 +
  15); the day before it, Saturday 20 February, is light (the builder's eve rule): no
  easy session on it lasts more than its least, and it is not a long session's day;
- in a focus week of two key sessions the bike takes half, rounded up, within its
  most of 2, and the run and the swim the other (`focus.focus_counts(2, 2, 2)`, (1, 1));
- the week of 22 February, after the block, and the event's week have no focus and no
  test.
"""

import json
from datetime import date, time, timedelta
from functools import cache
from typing import Any

import pytest

from app.planner import focus
from app.planner.model import PlannedSession, PlannedWeek
from app.planner.outline import PlanPhase
from app.planner.week import BuiltWeek
from app.validation.outline import validate_outline
from app.validation.week import validate_week
from tests.planner.reference import (
    ATHLETES,
    EVENT_DAY,
    EVENTS,
    FIRST_MONDAY,
    MARKER_EVENT_FIXTURE,
    MARKER_EVENT_TRIATHLETE,
    MARKER_TRIATHLETE,
    SEASON_TRIATHLETE,
    TRIATHLETE,
    Planned,
    context_of,
    event_day_of,
    fixture,
    outline,
    phase_ceilings,
    plan,
    polarized,
    reference_weeks,
    shown,
    test_of,
)
from tests.planner.templates import template_of
from tests.planner.test_reference_weeks import differences

MINUTE = 60
TEST_DAY = date(2027, 2, 21)
BUILD_WEEK = date(2027, 2, 8)
TEST_WEEK = date(2027, 2, 15)
AFTER_BLOCK = date(2027, 2, 22)
EVENT_WEEK = date(2027, 3, 22)
# The six weeks of the block, from Monday 11 January to the test week.
BLOCK = [date(2027, 1, 11) + timedelta(weeks=n) for n in range(6)]


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks(MARKER_EVENT_TRIATHLETE)


def week_built(planned: Planned) -> PlannedWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer.week


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return week_built(planned).sessions


def keys_of(planned: Planned) -> list[PlannedSession]:
    return [one for one in sessions_of(planned) if one.key]


def week_of_monday(monday: date) -> Planned:
    return next(
        one for one in plan(MARKER_EVENT_TRIATHLETE) if one.outline_week.week.first_day == monday
    )


def stored() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(MARKER_EVENT_FIXTURE.read_text(encoding="utf-8"))
    return data


# --- who she is ----------------------------------------------------------------------------


def test_she_is_the_triathlete_with_her_a_event_and_a_marker_goal_for_the_ftp() -> None:
    for field in (
        "snapshot",
        "template",
        "limits",
        "preferences",
        "levels",
        "sports",
        "reference_load",
        "fitness",
        "file",
        "doubles",
        "events",
        "distance",
        "first_monday",
    ):
        assert getattr(MARKER_EVENT_TRIATHLETE, field) == getattr(TRIATHLETE, field), field
    goal = MARKER_EVENT_TRIATHLETE.goal
    assert goal is not None
    assert (goal.marker, goal.sport, goal.day, goal.focus_weeks) == ("ftp", "bike", TEST_DAY, 6)
    assert TEST_DAY.weekday() == 6
    assert MARKER_EVENT_TRIATHLETE.beside_event
    assert event_day_of(MARKER_EVENT_TRIATHLETE) == EVENT_DAY
    assert MARKER_EVENT_TRIATHLETE.fixture.name == "reference_marker_event_weeks.json"
    test = test_of(MARKER_EVENT_TRIATHLETE)
    assert test is not None
    assert test.id == "bike_ftp_test_20"


def test_she_stands_fifteenth_and_no_other_has_a_goal_beside_an_event() -> None:
    # Before the triathlete with a benchmark series, the sixteenth (step B4).
    assert len(ATHLETES) == 16
    assert ATHLETES[-2] is MARKER_EVENT_TRIATHLETE
    assert ATHLETES[-3] is SEASON_TRIATHLETE
    assert [one.name for one in ATHLETES if one.beside_event] == [MARKER_EVENT_TRIATHLETE.name]
    # The triathlete with a marker goal has no A event; every other has one.
    assert event_day_of(MARKER_TRIATHLETE) is None
    assert [one.name for one in ATHLETES if event_day_of(one) is None] == [MARKER_TRIATHLETE.name]


def test_her_goal_is_read_beside_her_event() -> None:
    goal = MARKER_EVENT_TRIATHLETE.goal
    assert goal is not None
    assert focus.read_beside_event(goal, EVENT_DAY)
    assert focus.test_week(goal).first_day == TEST_WEEK
    assert focus.block_first_day(goal) == BLOCK[0]
    assert BLOCK[-1] == TEST_WEEK


# --- her outline ---------------------------------------------------------------------------


def test_her_outline_is_the_triathletes_week_for_week() -> None:
    hers = outline(phase_ceilings(MARKER_EVENT_TRIATHLETE), MARKER_EVENT_TRIATHLETE).weeks
    triathletes = outline(phase_ceilings(TRIATHLETE), TRIATHLETE).weeks
    assert [
        (one.week.first_day, one.phase, one.kind, one.planned_days, one.set_by, one.weights)
        for one in hers
    ] == [
        (one.week.first_day, one.phase, one.kind, one.planned_days, one.set_by, one.weights)
        for one in triathletes
    ]
    assert [one.target_load for one in hers] == pytest.approx(
        [one.target_load for one in triathletes]
    )
    assert [(one.week.first_day, one.phase, one.kind) for one in hers] == [
        (date(2027, 1, 4), "base", "build"),
        (date(2027, 1, 11), "base", "build"),
        (date(2027, 1, 18), "base", "recovery"),
        (date(2027, 1, 25), "build", "build"),
        (date(2027, 2, 1), "build", "build"),
        (date(2027, 2, 8), "build", "build"),
        (date(2027, 2, 15), "build", "recovery"),
        (date(2027, 2, 22), "build", "build"),
        (date(2027, 3, 1), "build", "build"),
        (date(2027, 3, 8), "build", "build"),
        (date(2027, 3, 15), "taper", "taper"),
        (date(2027, 3, 22), "taper", "taper"),
    ]


def test_her_outlines_phases_are_split_where_the_focus_begins_and_ends() -> None:
    found = outline(phase_ceilings(MARKER_EVENT_TRIATHLETE), MARKER_EVENT_TRIATHLETE)
    assert found.phases == (
        PlanPhase("base", FIRST_MONDAY, date(2027, 1, 10), None),
        PlanPhase("base", date(2027, 1, 11), date(2027, 1, 24), "bike"),
        PlanPhase("build", date(2027, 1, 25), date(2027, 2, 21), "bike"),
        PlanPhase("build", date(2027, 2, 22), date(2027, 3, 14), None),
        PlanPhase("taper", date(2027, 3, 15), EVENT_DAY, None),
    )
    assert validate_outline(found, polarized(), MARKER_EVENT_TRIATHLETE.fitness) == []


# --- her weeks -----------------------------------------------------------------------------


def test_her_reference_weeks_are_build_recovery_after_the_block_and_the_event() -> None:
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks()
    ] == [
        ("build", BUILD_WEEK, "build", "build"),
        ("recovery", TEST_WEEK, "build", "recovery"),
        ("after_block", AFTER_BLOCK, "build", "build"),
        ("event", EVENT_WEEK, "taper", "taper"),
    ]


def test_the_weeks_of_the_block_alone_take_the_focus_and_the_test_week_alone_its_test() -> None:
    test = test_of(MARKER_EVENT_TRIATHLETE)
    for one in plan(MARKER_EVENT_TRIATHLETE):
        monday = one.outline_week.week.first_day
        assert one.inputs.events == EVENTS
        assert one.inputs.focus == ("bike" if monday in BLOCK else None), monday
        assert one.inputs.test == (test if monday == TEST_WEEK else None), monday
        assert validate_week(week_built(one), context_of(one.inputs)) == [], monday


def test_the_build_weeks_key_sessions_are_split_by_the_focus() -> None:
    build = week_of_monday(BUILD_WEEK)
    keys = keys_of(build)
    assert len(keys) == 2
    # Two key sessions, the bike's most 2 and the run's and the swim's 1 each: one for the
    # bike, one for the run or the swim.
    assert focus.focus_counts(2, 2, 2) == (1, 1)
    bikes = sum(one.sport == "bike" for one in keys)
    assert (bikes, len(keys) - bikes) == (1, 1)
    assert [(one.sport, one.template_id) for one in keys] == [
        ("bike", "bike_long_intervals"),
        ("swim", "swim_short_intervals"),
    ]


def test_the_test_week_holds_the_test_alone_on_sunday_on_the_trainer() -> None:
    keys = keys_of(week_of_monday(TEST_WEEK))
    assert len(keys) == 1
    [one] = keys
    assert (one.template_id, one.sport, one.environment, one.reason, one.level) == (
        "bike_ftp_test_20",
        "bike",
        "trainer",
        "key",
        None,
    )
    assert one.seconds == 81 * MINUTE
    assert (one.day, one.start) == (TEST_DAY, time(7, 0))


def test_the_saturday_before_the_test_is_a_light_day() -> None:
    saturday = date(2027, 2, 20)
    on_saturday = [one for one in sessions_of(week_of_monday(TEST_WEEK)) if one.day == saturday]
    # The least of her easy sessions on Polarized's build: a ride outdoors 60 minutes, a
    # run 30 minutes, a swim in the pool 30 minutes.
    least = {"bike": 60 * MINUTE, "run": 30 * MINUTE, "swim": 30 * MINUTE}
    assert all(one.seconds <= least[one.sport] for one in on_saturday)
    assert all(one.reason != "long" for one in on_saturday)


def test_the_week_after_the_block_and_the_events_week_have_no_focus_and_no_test() -> None:
    for monday in (AFTER_BLOCK, EVENT_WEEK):
        one = week_of_monday(monday)
        assert one.inputs.focus is None
        assert one.inputs.test is None
        assert all(not template_of(session).endswith("_test_20") for session in sessions_of(one))


# --- the stored file -----------------------------------------------------------------------


def test_her_weeks_write_their_focus_and_the_test_week_its_test() -> None:
    assert [(one["which"], one.get("focus"), one.get("test")) for one in stored()] == [
        ("build", "bike", None),
        ("recovery", "bike", "bike_ftp_test_20"),
        ("after_block", None, None),
        ("event", None, None),
    ]


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = MARKER_EVENT_FIXTURE.read_text(encoding="utf-8")
    assert differences(json.loads(text), fixture(MARKER_EVENT_TRIATHLETE)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(json.loads(text), indent=2) + "\n"


def test_her_lines_say_each_weeks_focus_and_the_test() -> None:
    lines = shown(MARKER_EVENT_TRIATHLETE).splitlines()
    assert lines[0].startswith(
        "Build week, Mon 8 Feb to Sun 14 Feb 2027: build phase, build week; "
        "target 602.2 (progression)"
    )
    assert "  Focus: bike" in lines
    assert "  Test: FTP test, 20 minutes on Sun 21 Feb at 07:00" in lines
    assert any(line.startswith("After block week, Mon 22 Feb to Sun 28 Feb 2027") for line in lines)
    assert lines.count("  Focus: bike") == 2
