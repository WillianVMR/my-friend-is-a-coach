"""The reference weeks of the triathlete with a marker goal (spec 11.3): `tests.planner.reference`,
`MARKER_TRIATHLETE`.

She is the triathlete exactly as she is (`test_reference_triathlon_weeks.py`),
with no event at all and a made-up marker goal for the FTP: its day Sunday 28
February 2027 and a block of 8 weeks (step 16 of stage 3, part 2). Her test is
the shipped `bike_ftp_test_20`.

Worked out by hand from the rules the athlete approved on 2026-12-10:

- the test week is the week that holds the goal's day, Monday 22 February to
  Sunday 28 February; the block is the 8 weeks that end with it, from Monday 4
  January, `FIRST_MONDAY`;
- her outline runs from 4 January through the test week, 8 weeks, every one a
  base week, all in one base phase with the bike as its focus (the block starts
  on the plan's first day, so there is no plain base before it);
- the places are counted back from the test week, which takes the last place of
  the Polarized file's cycle of 3 build weeks and 1 recovery week: a week n weeks
  before the test week has the place (4 - 1 - n) mod 4, so the week of 4 January
  (n = 7) has place 0, a build week, the week of 25 January (n = 4) place 3, a
  recovery week, and the test week (n = 0) place 3, a recovery week: build,
  build, build, recovery, build, build, build, recovery;
- in a focus week the key sessions' places alternate starting with the bike;
- the test week holds the test as its one key session, placed as late in the
  week as the rules allow: Sunday, her last day, in its window 07:00 to 10:00,
  which holds the test's 81 minutes (20 + 3 x (1 + 1) + 5 + 5 + 10 + 20 + 15);
- the day before the test, Saturday 27 February, is a light day (the athlete's
  decision of 2026-12-10, on reviewing these weeks): no easy session on it lasts
  more than its least, and it is not the long ride's day. Her windows are Tuesday,
  Wednesday and Thursday 06:00 to 07:30, Friday 06:00 to 07:00, Saturday 07:00 to
  12:00 and Sunday 07:00 to 10:00 (with a swim's window on Tuesday and Thursday
  evenings); the test takes Sunday's. The long ride's slot is the largest of the
  other days, the 90 minutes of Tuesday, Wednesday and Thursday, the earliest
  first: Tuesday. Her long run's day, Wednesday, is then the day after a long ride,
  where no long run goes (W-CROSS), so the long run takes the largest slot left of
  the other days: Thursday's 90 minutes.
"""

import json
from datetime import date, time
from functools import cache
from typing import Any

from app.planner.model import PlannedSession, PlannedWeek
from app.planner.outline import PlanPhase
from app.planner.week import BuiltWeek
from app.validation.outline import validate_outline
from app.validation.week import validate_week
from tests.planner.reference import (
    ATHLETES,
    BENCHMARK_TRIATHLETE,
    BRICK_TRIATHLETE,
    CYCLIST,
    EVENTS_TRIATHLETE,
    FIRST_MONDAY,
    LONG_DISTANCE_FULL_TRIATHLETE,
    LONG_DISTANCE_HALF_TRIATHLETE,
    MARKER_EVENT_TRIATHLETE,
    MARKER_FIXTURE,
    MARKER_TRIATHLETE,
    NORWEGIAN_CYCLIST,
    NORWEGIAN_DOUBLE_CYCLIST,
    NORWEGIAN_DOUBLE_TRIATHLETE,
    NORWEGIAN_TRIATHLETE,
    PYRAMIDAL_CYCLIST,
    PYRAMIDAL_TRIATHLETE,
    SEASON_TRIATHLETE,
    TRIATHLETE,
    Planned,
    context_of,
    fixture,
    outline,
    phase_ceilings,
    plan,
    polarized,
    reference_weeks,
    test_of,
)
from tests.planner.test_reference_weeks import differences

MINUTE = 60
FOCUS_WEEK = date(2027, 1, 4)
RECOVERY_WEEK = date(2027, 1, 25)
TEST_WEEK = date(2027, 2, 22)
TEST_DAY = date(2027, 2, 28)


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks(MARKER_TRIATHLETE)


def week_built(planned: Planned) -> PlannedWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer.week


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return week_built(planned).sessions


def keys_of(planned: Planned) -> list[PlannedSession]:
    return [one for one in sessions_of(planned) if one.key]


def week_of_monday(monday: date) -> Planned:
    return next(one for one in weeks() if one.outline_week.week.first_day == monday)


def stored() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(MARKER_FIXTURE.read_text(encoding="utf-8"))
    return data


# --- who she is ----------------------------------------------------------------------------


def test_she_is_the_triathlete_with_a_marker_goal_for_the_ftp_and_no_event() -> None:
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
    ):
        assert getattr(MARKER_TRIATHLETE, field) == getattr(TRIATHLETE, field), field
    assert MARKER_TRIATHLETE.events == ()
    assert not MARKER_TRIATHLETE.beside_event
    goal = MARKER_TRIATHLETE.goal
    assert goal is not None
    assert (goal.marker, goal.sport, goal.day, goal.focus_weeks) == ("ftp", "bike", TEST_DAY, 8)
    assert TEST_DAY.weekday() == 6
    # The fourteen others but the triathlete with an A event and a marker goal have none.
    others = (MARKER_TRIATHLETE, MARKER_EVENT_TRIATHLETE)
    assert [one.goal for one in ATHLETES if one not in others] == [None] * 14


def test_her_test_is_the_shipped_ftp_test_read_through_the_loader() -> None:
    test = test_of(MARKER_TRIATHLETE)
    assert test is not None
    assert (test.id, test.name, test.marker, test.sport, test.environment) == (
        "bike_ftp_test_20",
        "FTP test, 20 minutes",
        "ftp",
        "bike",
        "trainer",
    )
    assert test_of(TRIATHLETE) is None


def test_she_stands_after_the_twelve_of_before_and_before_the_season_triathlete() -> None:
    assert ATHLETES == (
        CYCLIST,
        TRIATHLETE,
        BRICK_TRIATHLETE,
        PYRAMIDAL_CYCLIST,
        PYRAMIDAL_TRIATHLETE,
        NORWEGIAN_CYCLIST,
        NORWEGIAN_TRIATHLETE,
        NORWEGIAN_DOUBLE_CYCLIST,
        NORWEGIAN_DOUBLE_TRIATHLETE,
        LONG_DISTANCE_HALF_TRIATHLETE,
        LONG_DISTANCE_FULL_TRIATHLETE,
        EVENTS_TRIATHLETE,
        MARKER_TRIATHLETE,
        SEASON_TRIATHLETE,
        MARKER_EVENT_TRIATHLETE,
        BENCHMARK_TRIATHLETE,
    )
    assert len(ATHLETES) == 16


# --- her outline ---------------------------------------------------------------------------


def test_her_outline_runs_to_the_test_week_all_base_with_the_bike_as_focus() -> None:
    found = outline(phase_ceilings(MARKER_TRIATHLETE), MARKER_TRIATHLETE)
    assert found.phases == (PlanPhase("base", FIRST_MONDAY, TEST_DAY, "bike"),)
    assert [(one.week.first_day, one.phase, one.kind) for one in found.weeks] == [
        (date(2027, 1, 4), "base", "build"),
        (date(2027, 1, 11), "base", "build"),
        (date(2027, 1, 18), "base", "build"),
        (date(2027, 1, 25), "base", "recovery"),
        (date(2027, 2, 1), "base", "build"),
        (date(2027, 2, 8), "base", "build"),
        (date(2027, 2, 15), "base", "build"),
        (date(2027, 2, 22), "base", "recovery"),
    ]
    assert all(one.planned_days == 7 for one in found.weeks)


def test_her_outline_passes_its_checks() -> None:
    found = outline(phase_ceilings(MARKER_TRIATHLETE), MARKER_TRIATHLETE)
    assert validate_outline(found, polarized(), MARKER_TRIATHLETE.fitness) == []


# --- her weeks -----------------------------------------------------------------------------


def test_her_reference_weeks_are_the_first_focus_week_the_first_recovery_and_the_test_week() -> (
    None
):
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks()
    ] == [
        ("focus", FOCUS_WEEK, "base", "build"),
        ("focus_recovery", RECOVERY_WEEK, "base", "recovery"),
        ("test", TEST_WEEK, "base", "recovery"),
    ]


def test_every_week_of_her_plan_takes_the_focus_no_event_and_passes_the_checks() -> None:
    test = test_of(MARKER_TRIATHLETE)
    for one in plan(MARKER_TRIATHLETE):
        assert one.inputs.events == ()
        assert one.inputs.focus == "bike"
        # Only the test week takes the test.
        monday = one.outline_week.week.first_day
        assert one.inputs.test == (test if monday == TEST_WEEK else None)
        assert validate_week(week_built(one), context_of(one.inputs)) == []


def test_the_focus_weeks_key_sessions_start_with_a_ride() -> None:
    keys = keys_of(week_of_monday(FOCUS_WEEK))
    assert [one.sport for one in keys] == ["bike"]
    assert [one.template_id for one in keys] == ["bike_short_intervals"]
    assert keys[0].environment == "trainer"


def test_the_blocks_recovery_week_holds_one_key_ride_and_aims_lower() -> None:
    recovery = week_of_monday(RECOVERY_WEEK)
    keys = keys_of(recovery)
    assert [(one.sport, one.template_id) for one in keys] == [("bike", "bike_long_intervals")]
    # A recovery week aims below each build week before it in the block.
    builds = [
        one.outline_week.target_load
        for one in plan(MARKER_TRIATHLETE)
        if one.outline_week.week.first_day < RECOVERY_WEEK
    ]
    assert len(builds) == 3
    assert recovery.outline_week.target_load < min(builds)
    assert recovery.inputs.test is None


def test_the_test_week_holds_the_test_alone_on_sunday_on_the_trainer() -> None:
    test_week = week_of_monday(TEST_WEEK)
    keys = keys_of(test_week)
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
    test_week = week_of_monday(TEST_WEEK)
    saturday = date(2027, 2, 27)
    on_saturday = [one for one in sessions_of(test_week) if one.day == saturday]
    # The least of her easy sessions on Polarized's base: a ride outdoors 60 minutes, a
    # run 30 minutes, a swim in the pool 30 minutes.
    least = {"bike": 60 * MINUTE, "run": 30 * MINUTE, "swim": 30 * MINUTE}
    assert all(one.seconds <= least[one.sport] for one in on_saturday)
    assert all(one.reason != "long" for one in on_saturday)


def test_the_test_weeks_long_ride_is_on_tuesday_and_its_long_run_on_thursday() -> None:
    longs = [
        (one.sport, one.day)
        for one in sessions_of(week_of_monday(TEST_WEEK))
        if one.reason == "long"
    ]
    assert longs == [("bike", date(2027, 2, 23)), ("run", date(2027, 2, 25))]


# --- the stored file -----------------------------------------------------------------------


def test_her_weeks_write_their_focus_and_the_test_week_its_test() -> None:
    assert [(one["which"], one["focus"], one.get("test")) for one in stored()] == [
        ("focus", "bike", None),
        ("focus_recovery", "bike", None),
        ("test", "bike", "bike_ftp_test_20"),
    ]


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = MARKER_FIXTURE.read_text(encoding="utf-8")
    assert differences(json.loads(text), fixture(MARKER_TRIATHLETE)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(json.loads(text), indent=2) + "\n"


def test_no_other_athletes_file_writes_a_focus_or_a_test() -> None:
    for athlete in ATHLETES:
        if athlete in (MARKER_TRIATHLETE, MARKER_EVENT_TRIATHLETE):
            continue
        data = json.loads(athlete.fixture.read_text(encoding="utf-8"))
        for week in data:
            assert "focus" not in week, athlete.name
            assert "test" not in week, athlete.name
