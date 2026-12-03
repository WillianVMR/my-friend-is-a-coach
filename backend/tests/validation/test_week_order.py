"""What `validate_week` gives as a whole: nothing for a sound week, and a fixed order.

Every number is made up.
"""

from datetime import time
from pathlib import Path

from app.athlete.availability import Limits, Window
from app.planner.model import Snapshot
from app.validation.week import validate_week
from tests.planner.plans import step
from tests.validation.weeks import (
    ALL_DAY,
    HOUR,
    MONDAY,
    SATURDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    context,
    high,
    low,
    methodology,
    moderate,
    planned,
    ride,
)


def test_a_sound_week_has_no_violation(tmp_path: Path) -> None:
    # Of 10 h: low 2 + 0.5 + 1.5 + 0.5 + 2.5 = 7 h (0.7), moderate 2 h (0.2),
    # high 1 h (0.1). Two key sessions, Tuesday and Thursday at 06:00, 48 h
    # apart; no two hard days in a row; one session a day, each inside the
    # day's window from 05:00 to 23:00; fitness from 40 with at most 40 a day
    # cannot rise.
    week = planned(
        ride(low(2 * HOUR), day=MONDAY),
        ride(low(1_800), moderate(2 * HOUR), day=TUESDAY, key=True, category="moderate"),
        ride(low(5_400), day=WEDNESDAY),
        ride(low(1_800), high(HOUR), day=THURSDAY, key=True, category="high"),
        ride(low(9_000), day=SATURDAY),
    )
    ctx = context(
        methodology(tmp_path),
        limits=Limits(max_sessions_per_day=2, weekly_minutes_max=600),
        fitness_before=40.0,
    )

    assert validate_week(week, ctx) == []


def test_violations_come_in_the_tables_order_whatever_the_order_given(tmp_path: Path) -> None:
    no_ftp = Snapshot(ftp=None, lthr=160.0)
    sessions = [
        # Saturday: a step without its threshold (S-TARGET).
        ride(low(HOUR), day=SATURDAY, start=time(7, 0), snapshot=no_ftp),
        # Wednesday: three sessions (S-DAYMAX), two in one window (S-WINDOW).
        ride(low(HOUR), day=WEDNESDAY, start=time(6, 0)),
        ride(low(HOUR), day=WEDNESDAY, start=time(8, 0)),
        ride(low(HOUR), day=WEDNESDAY, start=time(18, 0)),
        # Monday: twelve hours of high (W-DIST, W-HOURS), outside its window (S-WINDOW),
        # a power target off by one (S-TARGET).
        ride(
            high(12 * HOUR),
            step(fraction=(0.55, 0.65), resolved=(137, 163)),
            day=MONDAY,
            start=time(6, 0),
            key=True,
            category="high",
        ),
    ]
    windows = {
        MONDAY: [Window(time(20, 0), time(22, 0), None), Window(time(6, 0), time(7, 0), None)],
        WEDNESDAY: [Window(time(18, 0), time(20, 0), None), Window(time(5, 0), time(10, 0), None)],
        SATURDAY: [ALL_DAY],
    }
    reordered = {day: list(reversed(one)) for day, one in reversed(windows.items())}
    loaded = methodology(tmp_path)
    limits = Limits(max_sessions_per_day=2, weekly_minutes_max=600)

    found = validate_week(planned(*sessions), context(loaded, windows=windows, limits=limits))
    again = validate_week(
        planned(*reversed(sessions)), context(loaded, windows=reordered, limits=limits)
    )

    assert found == again
    assert [(one.invariant, one.case, one.where.day) for one in found] == [
        ("W-DIST", "low_below_min", None),
        ("W-DIST", "moderate_below_min", None),
        ("W-DIST", "high_above_max", None),
        ("W-HOURS", "above_max", None),
        ("S-WINDOW", "outside_window", MONDAY),
        ("S-WINDOW", "window_shared", WEDNESDAY),
        ("S-DAYMAX", "above_max", WEDNESDAY),
        ("S-TARGET", "low_watts_not_derived", MONDAY),
        ("S-TARGET", "threshold_missing", SATURDAY),
    ]
