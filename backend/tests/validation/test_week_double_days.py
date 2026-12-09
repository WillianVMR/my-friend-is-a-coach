"""Double threshold days in the week's checks: W-DOUBLE, and what a double day does to
W-SPACING and W-KEYS (spec 9.5, 11.1, R77; double-threshold days of stage 3).

A double day is a day of exactly two key sessions, both threshold, on a phase
whose file has a `double_days` block (`app.planner.doubles`). The block is laid
on the made-up file (`tests.strategies.double_days_laid`), by default at most 2
double days a week and 6 hours from the end of the first session to the start of
the second. Weeks are planned in the build phase, which the made-up file does not
override. Every number is made up.
"""

from dataclasses import replace
from datetime import time
from pathlib import Path
from typing import Any

from app.methodology.loader import LoadedMethodology
from app.planner.model import PlannedSession
from app.validation.week import validate_week
from tests.strategies import double_days_laid
from tests.validation.weeks import (
    BEFORE,
    FRIDAY,
    MONDAY,
    SATURDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    key_ride,
    methodology,
    moderate,
    planned,
    ride,
    run,
    set_rule,
    swim,
    three_sport_methodology,
)

MINUTE = 60


def threshold_ride(day: Any, start: time, minutes: int = 60, **changes: Any) -> PlannedSession:
    """A key ride of category moderate: a threshold session."""
    made = ride(moderate(minutes * MINUTE), day=day, start=start, key=True, category="moderate")
    return replace(made, **changes)


def threshold_run(day: Any, start: time) -> PlannedSession:
    return run(day=day, start=start, key=True, category="moderate")


def threshold_swim(day: Any, start: time) -> PlannedSession:
    return swim(day=day, start=start, key=True, category="moderate")


def laid(loaded: LoadedMethodology, per_week_max: int = 2, hours: int = 6) -> LoadedMethodology:
    return double_days_laid(loaded, per_week_max, hours)


# --- W-DOUBLE ---------------------------------------------------------------------------


def test_a_phase_without_the_block_has_no_w_double(tmp_path: Path) -> None:
    # Three key sessions on a day, and two threshold rides an hour apart: every
    # case but one would be found with the block.
    week = planned(
        threshold_ride(TUESDAY, time(6, 0)),
        threshold_ride(TUESDAY, time(8, 0)),
        threshold_ride(TUESDAY, time(10, 0)),
        threshold_ride(THURSDAY, time(6, 0), level=1),
        threshold_ride(THURSDAY, time(8, 0)),
    )

    assert check(week, context(methodology(tmp_path)), "W-DOUBLE") == []


def test_a_double_day_six_hours_apart_at_first_level_passes(tmp_path: Path) -> None:
    # 06:00 to 07:00, then 13:00: 6 hours after the first ends. Levels 0 and None.
    week = planned(
        threshold_ride(TUESDAY, time(6, 0), level=0),
        threshold_ride(TUESDAY, time(13, 0)),
    )

    assert check(week, context(laid(methodology(tmp_path))), "W-DOUBLE") == []


def test_more_than_two_key_sessions_fail_at_the_third_and_each_after(tmp_path: Path) -> None:
    # Four key sessions on Tuesday: the third (12:00) and the fourth (18:00), each
    # measured 4 against 2. Not a double day, so nothing else of W-DOUBLE.
    week = planned(
        threshold_ride(TUESDAY, time(6, 0)),
        key_ride(TUESDAY, time(8, 0)),
        threshold_ride(TUESDAY, time(12, 0), level=2),
        threshold_ride(TUESDAY, time(18, 0)),
    )

    assert check(week, context(laid(methodology(tmp_path))), "W-DOUBLE") == [
        ("more_than_two", TUESDAY, time(12, 0), 4, 2),
        ("more_than_two", TUESDAY, time(18, 0), 4, 2),
    ]


def test_two_key_sessions_not_both_threshold_fail_at_each_that_is_not(tmp_path: Path) -> None:
    # Tuesday: a threshold ride and a high one, at the high one. Thursday: two
    # high ones, at both. Neither is a double day, so no level and no hours.
    week = planned(
        threshold_ride(TUESDAY, time(6, 0)),
        key_ride(TUESDAY, time(7, 0)),
        replace(key_ride(THURSDAY, time(6, 0)), level=3),
        key_ride(THURSDAY, time(18, 0)),
    )

    assert check(week, context(laid(methodology(tmp_path))), "W-DOUBLE") == [
        ("not_threshold", TUESDAY, time(7, 0), None, None),
        ("not_threshold", THURSDAY, time(6, 0), None, None),
        ("not_threshold", THURSDAY, time(18, 0), None, None),
    ]


def test_an_easy_session_beside_two_threshold_ones_is_not_counted(tmp_path: Path) -> None:
    # An easy ride between them leaves Tuesday a double day, 6 hours apart.
    week = planned(
        threshold_ride(TUESDAY, time(6, 0)),
        ride(day=TUESDAY, start=time(9, 0)),
        threshold_ride(TUESDAY, time(13, 0)),
    )

    assert check(week, context(laid(methodology(tmp_path))), "W-DOUBLE") == []


def test_a_session_of_a_double_day_above_its_first_level_fails_at_it(tmp_path: Path) -> None:
    # Levels 1 and 2: both above the first, level 0.
    week = planned(
        threshold_ride(TUESDAY, time(6, 0), level=1),
        threshold_ride(TUESDAY, time(13, 0), level=2),
        threshold_ride(THURSDAY, time(6, 0), level=0),
        threshold_ride(THURSDAY, time(13, 0), level=1),
    )

    assert check(week, context(laid(methodology(tmp_path))), "W-DOUBLE") == [
        ("above_first_level", TUESDAY, time(6, 0), None, None),
        ("above_first_level", TUESDAY, time(13, 0), None, None),
        ("above_first_level", THURSDAY, time(13, 0), None, None),
    ]


def test_the_hours_from_the_first_end_on_the_bound_and_a_minute_either_side(
    tmp_path: Path,
) -> None:
    # The first from 06:00 to 07:15; at least 6 hours: from 13:15 on.
    loaded = laid(methodology(tmp_path))
    first = threshold_ride(TUESDAY, time(6, 0), minutes=75)

    def found(at: time) -> list[tuple[Any, ...]]:
        return check(planned(first, threshold_ride(TUESDAY, at)), context(loaded), "W-DOUBLE")

    # 13:15 - 07:15 = 6 h, on the bound.
    assert found(time(13, 15)) == []
    # 13:16 - 07:15 = 6 h 1 min.
    assert found(time(13, 16)) == []
    # 13:14 - 07:15 = 5 h 59 min = 5 + 59/60 = 5.98333... h.
    assert found(time(13, 14)) == [("too_soon_after_first", TUESDAY, time(13, 14), 5 + 59 / 60, 6)]


def test_overlapping_sessions_of_a_double_day_measure_below_zero(tmp_path: Path) -> None:
    # The first from 06:00 to 07:00; the second at 06:30, half an hour before
    # the first ends: -0.5 h. That they overlap is S-WINDOW's to say.
    week = planned(threshold_ride(TUESDAY, time(6, 0)), threshold_ride(TUESDAY, time(6, 30)))

    assert check(week, context(laid(methodology(tmp_path))), "W-DOUBLE") == [
        ("too_soon_after_first", TUESDAY, time(6, 30), -0.5, 6)
    ]


def test_more_double_days_than_the_most_fail_at_the_week(tmp_path: Path) -> None:
    # Three double days, each 06:00 to 07:00 then 13:00, against at most 2.
    days = (TUESDAY, THURSDAY, SATURDAY)
    sessions = [
        one
        for day in days
        for one in (threshold_ride(day, time(6, 0)), threshold_ride(day, time(13, 0)))
    ]
    loaded = methodology(tmp_path)

    assert check(planned(*sessions), context(laid(loaded)), "W-DOUBLE") == [
        ("too_many_days", None, None, 3, 2)
    ]
    assert check(planned(*sessions), context(laid(loaded, per_week_max=3)), "W-DOUBLE") == []


def test_a_double_day_of_the_week_before_is_never_reported(tmp_path: Path) -> None:
    # The Sunday before: an hour apart, level 2, and with the week's own two,
    # three double days in the two weeks against at most 1. Nothing is reported.
    sunday = BEFORE[6]
    before = [
        threshold_ride(sunday, time(6, 0), level=2),
        threshold_ride(sunday, time(8, 0)),
    ]
    week = planned(threshold_ride(TUESDAY, time(6, 0)), threshold_ride(TUESDAY, time(13, 0)))
    loaded = laid(methodology(tmp_path), per_week_max=1)

    assert check(week, context(loaded, before=before), "W-DOUBLE") == []


def test_every_case_together_in_the_table_order(tmp_path: Path) -> None:
    # Monday: three key sessions. Tuesday: a threshold and a high one.
    # Wednesday and Thursday: double days, Wednesday's second too soon (07:00
    # end to 12:00 is 5 h) and Thursday's at level 1. At most 1 double day.
    week = planned(
        threshold_ride(MONDAY, time(6, 0)),
        threshold_ride(MONDAY, time(12, 0)),
        threshold_ride(MONDAY, time(18, 0)),
        threshold_ride(TUESDAY, time(6, 0)),
        key_ride(TUESDAY, time(18, 0)),
        threshold_ride(WEDNESDAY, time(6, 0)),
        threshold_ride(WEDNESDAY, time(12, 0)),
        threshold_ride(THURSDAY, time(6, 0), level=1),
        threshold_ride(THURSDAY, time(18, 0)),
    )
    found = check(week, context(laid(methodology(tmp_path), per_week_max=1)), "W-DOUBLE")

    # The week first, then by day and start.
    assert found == [
        ("too_many_days", None, None, 2, 1),
        ("more_than_two", MONDAY, time(18, 0), 3, 2),
        ("not_threshold", TUESDAY, time(18, 0), None, None),
        ("too_soon_after_first", WEDNESDAY, time(12, 0), 5, 6),
        ("above_first_level", THURSDAY, time(6, 0), None, None),
    ]


def test_two_cases_at_one_session_come_in_the_order_of_the_cases(tmp_path: Path) -> None:
    # The second at 07:00, level 1: above its first level and too soon (0 h).
    week = planned(threshold_ride(FRIDAY, time(6, 0)), threshold_ride(FRIDAY, time(7, 0), level=1))

    assert check(week, context(laid(methodology(tmp_path))), "W-DOUBLE") == [
        ("above_first_level", FRIDAY, time(7, 0), None, None),
        ("too_soon_after_first", FRIDAY, time(7, 0), 0, 6),
    ]


def test_w_double_comes_right_after_w_spacing(tmp_path: Path) -> None:
    # A double day an hour apart on a file of 36 hours between key sessions, a
    # key ride on Wednesday at 06:00 (24 h after Tuesday's first: W-SPACING).
    week = planned(
        threshold_ride(TUESDAY, time(6, 0)),
        threshold_ride(TUESDAY, time(8, 0)),
        key_ride(WEDNESDAY, time(6, 0)),
    )
    found = validate_week(week, context(laid(methodology(tmp_path))))
    invariants = [one.invariant for one in found]

    assert "W-SPACING" in invariants
    assert "W-DOUBLE" in invariants
    spacing = max(index for index, one in enumerate(invariants) if one == "W-SPACING")
    double = min(index for index, one in enumerate(invariants) if one == "W-DOUBLE")
    assert spacing < double
    assert all(one in ("W-DIST", "W-KEYS", "W-SPACING") for one in invariants[:double]), invariants


# --- W-SPACING --------------------------------------------------------------------------


def spaced(tmp_path: Path, hours: int = 44) -> LoadedMethodology:
    return methodology(
        tmp_path, lambda data: set_rule(data, "min_hours_between_key_sessions", hours)
    )


def test_a_double_day_is_measured_from_its_first_session_onwards(tmp_path: Path) -> None:
    # Tuesday 06:00 and 18:30, a double day (07:00 to 18:30 is 11.5 h). Thursday
    # 06:00 is 48 h after Tuesday 06:00, at least 44: passes. Without the block,
    # 18:30 is 12.5 h after 06:00 and Thursday 06:00 35.5 h after 18:30.
    loaded = spaced(tmp_path)
    tuesday = (threshold_ride(TUESDAY, time(6, 0)), threshold_ride(TUESDAY, time(18, 30)))
    week = planned(*tuesday, key_ride(THURSDAY, time(6, 0)))

    assert check(week, context(laid(loaded)), "W-SPACING") == []
    assert check(week, context(loaded), "W-SPACING") == [
        ("too_close", TUESDAY, time(18, 30), 12.5, 44),
        ("too_close", THURSDAY, time(6, 0), 35.5, 44),
    ]


def test_after_a_double_day_too_soon_fails_at_the_later_day(tmp_path: Path) -> None:
    # Thursday 01:00 is 43 h after Tuesday 06:00: under 44, at Thursday's session.
    # Nothing is ever reported at 18:30.
    tuesday = (threshold_ride(TUESDAY, time(6, 0)), threshold_ride(TUESDAY, time(18, 30)))
    week = planned(*tuesday, key_ride(THURSDAY, time(1, 0)))

    assert check(week, context(laid(spaced(tmp_path))), "W-SPACING") == [
        ("too_close", THURSDAY, time(1, 0), 43, 44)
    ]


def test_before_a_double_day_is_measured_to_its_first_session(tmp_path: Path) -> None:
    # A key ride on Sunday of the week before at 10:00; Tuesday's first at 06:00
    # is 44 h later: passes. Its second, 08:00 + 12 = 20:00, is in no pair.
    sunday = BEFORE[6]
    before = [key_ride(sunday, time(10, 0))]
    week = planned(threshold_ride(TUESDAY, time(6, 0)), threshold_ride(TUESDAY, time(20, 0)))

    assert check(week, context(laid(spaced(tmp_path)), before=before), "W-SPACING") == []


def test_a_double_day_of_the_week_before_is_one_unit_looked_back_on(tmp_path: Path) -> None:
    # The Sunday before: 06:00 and 18:00, a double day (07:00 to 18:00 is 11 h).
    # From Sunday 06:00: Tuesday 02:00 is 44 h, on the bound, and passes;
    # Monday 23:00 is 41 h, and fails. Without the block, Tuesday 02:00 is 32 h
    # after Sunday 18:00.
    sunday = BEFORE[6]
    before = [threshold_ride(sunday, time(6, 0)), threshold_ride(sunday, time(18, 0))]
    loaded = spaced(tmp_path)

    on_the_bound = planned(key_ride(TUESDAY, time(2, 0)))
    assert check(on_the_bound, context(laid(loaded), before=before), "W-SPACING") == []
    assert check(on_the_bound, context(loaded, before=before), "W-SPACING") == [
        ("too_close", TUESDAY, time(2, 0), 32, 44)
    ]
    too_soon = planned(key_ride(MONDAY, time(23, 0)))
    assert check(too_soon, context(laid(loaded), before=before), "W-SPACING") == [
        ("too_close", MONDAY, time(23, 0), 41, 44)
    ]


def test_a_day_of_a_threshold_and_a_high_session_reports_as_before(tmp_path: Path) -> None:
    # No double day: Tuesday 18:30 is 12.5 h after 06:00, Thursday 06:00 35.5 h
    # after 18:30, with the block as without it.
    loaded = spaced(tmp_path)
    week = planned(
        threshold_ride(TUESDAY, time(6, 0)),
        key_ride(TUESDAY, time(18, 30)),
        key_ride(THURSDAY, time(6, 0)),
    )
    expected = [
        ("too_close", TUESDAY, time(18, 30), 12.5, 44),
        ("too_close", THURSDAY, time(6, 0), 35.5, 44),
    ]

    assert check(week, context(laid(loaded)), "W-SPACING") == expected
    assert check(week, context(loaded), "W-SPACING") == expected


def test_a_day_of_three_threshold_sessions_keeps_them_all_in_the_pairs(tmp_path: Path) -> None:
    # 06:00, 12:00 and 18:00: 6 h and 6 h, with the block as without it.
    loaded = spaced(tmp_path)
    week = planned(
        threshold_ride(TUESDAY, time(6, 0)),
        threshold_ride(TUESDAY, time(12, 0)),
        threshold_ride(TUESDAY, time(18, 0)),
    )
    expected = [
        ("too_close", TUESDAY, time(12, 0), 6, 44),
        ("too_close", TUESDAY, time(18, 0), 6, 44),
    ]

    assert check(week, context(laid(loaded)), "W-SPACING") == expected
    assert check(week, context(loaded), "W-SPACING") == expected


# --- W-KEYS -----------------------------------------------------------------------------


def wide(tmp_path: Path) -> LoadedMethodology:
    """Three sports, 1 to 3 key sessions a week, at most 3 on the bike, 2 runs, 2 swims."""

    def change(data: dict[str, Any]) -> None:
        data["key_sessions"]["per_week"] = {"min": 1, "max": 3}
        data["key_sessions"]["per_sport_max"] = {"bike": 3, "run": 2, "swim": 2}

    return three_sport_methodology(tmp_path, change)


def test_two_double_days_and_a_high_session_are_three_key_sessions(tmp_path: Path) -> None:
    # Five sessions: Tuesday a swim and a run (1 + 1, one each), Thursday two
    # rides (one ride), Saturday a high ride. 3 key sessions, at most 3; rides
    # 1 + 1 = 2, runs 1, swims 1. Without the block: 5 key sessions.
    loaded = wide(tmp_path)
    week = planned(
        threshold_swim(TUESDAY, time(6, 0)),
        threshold_run(TUESDAY, time(18, 0)),
        threshold_ride(THURSDAY, time(6, 0)),
        threshold_ride(THURSDAY, time(18, 0)),
        key_ride(SATURDAY),
    )

    assert check(week, context(laid(loaded)), "W-KEYS") == []
    assert check(week, context(loaded), "W-KEYS") == [("above_max", None, None, 5, 3)]


def test_two_bike_double_days_and_a_bike_high_session_are_three_rides(tmp_path: Path) -> None:
    # Tuesday and Thursday each one ride, Saturday one: 3 rides, at most 3.
    # Without the block: 5 rides, and 5 key sessions.
    loaded = wide(tmp_path)
    week = planned(
        threshold_ride(TUESDAY, time(6, 0)),
        threshold_ride(TUESDAY, time(18, 0)),
        threshold_ride(THURSDAY, time(6, 0)),
        threshold_ride(THURSDAY, time(18, 0)),
        key_ride(SATURDAY),
    )

    assert check(week, context(laid(loaded)), "W-KEYS") == []
    assert check(week, context(loaded), "W-KEYS") == [
        ("above_max", None, None, 5, 3),
        ("bike_above_max", None, None, 5, 3),
    ]


def test_a_swim_and_run_double_day_twice_and_a_high_run_are_three_runs(tmp_path: Path) -> None:
    # Tuesday and Thursday each one swim and one run; Saturday a high run. Runs
    # 1 + 1 + 1 = 3, at most 2; swims 2, at most 2; key sessions 3, at most 3.
    week = planned(
        threshold_swim(TUESDAY, time(6, 0)),
        threshold_run(TUESDAY, time(18, 0)),
        threshold_swim(THURSDAY, time(6, 0)),
        threshold_run(THURSDAY, time(18, 0)),
        run(day=SATURDAY, key=True, category="high"),
    )

    assert check(week, context(laid(wide(tmp_path))), "W-KEYS") == [
        ("run_above_max", None, None, 3, 2)
    ]


def test_a_double_day_counts_once_towards_the_least(tmp_path: Path) -> None:
    # At least 2 key sessions: one double day alone is one, below. Without the
    # block it is two.
    def change(data: dict[str, Any]) -> None:
        data["key_sessions"]["per_week"] = {"min": 2, "max": 2}

    loaded = methodology(tmp_path, change)
    week = planned(threshold_ride(TUESDAY, time(6, 0)), threshold_ride(TUESDAY, time(18, 0)))

    assert check(week, context(laid(loaded)), "W-KEYS") == [("below_min", None, None, 1, 2)]
    assert check(week, context(loaded), "W-KEYS") == []
