"""The checks of each session, day and step: S-WINDOW, S-DAYMAX, S-ENV, S-TARGET (spec 11.1).

Every number is made up.
"""

from datetime import date, time
from pathlib import Path
from typing import Any

from app.athlete.availability import Limits, Window
from app.planner.model import PlannedSession, Snapshot
from app.validation.week import sessions_per_day_max, validate_week
from tests.planner.plans import lthr_step, repeat, step
from tests.validation.weeks import (
    DAYS,
    FRIDAY,
    HOUR,
    MONDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    by_heart_rate,
    check,
    context,
    high,
    low,
    methodology,
    only,
    planned,
    ride,
    set_rule,
    swim,
)


def window(start: time, end: time, sports: tuple[str, ...] | None = None) -> Window:
    return Window(start=start, end=end, sports=sports)


def on(day: date, *windows: Window) -> dict[date, list[Window]]:
    """Windows on one day only; every other day of the week has none."""
    return {day: list(windows)}


# --- S-WINDOW ---------------------------------------------------------------------------


def test_a_session_that_ends_when_its_window_ends_is_inside(tmp_path: Path) -> None:
    # 18:00 for one hour ends at 19:00, when the window ends.
    week = planned(ride(low(HOUR), day=TUESDAY, start=time(18, 0)))
    windows = on(TUESDAY, window(time(18, 0), time(19, 0)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == []


def test_a_session_one_second_longer_than_its_window_is_outside(tmp_path: Path) -> None:
    week = planned(ride(low(HOUR + 1), day=TUESDAY, start=time(18, 0)))
    windows = on(TUESDAY, window(time(18, 0), time(19, 0)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("outside_window", TUESDAY, time(18, 0), None, None)
    ]


def test_a_session_that_starts_before_its_window_is_outside(tmp_path: Path) -> None:
    week = planned(ride(low(1_800), day=TUESDAY, start=time(17, 59)))
    windows = on(TUESDAY, window(time(18, 0), time(19, 0)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("outside_window", TUESDAY, time(17, 59), None, None)
    ]


def test_a_session_across_two_windows_that_touch_lies_in_neither(tmp_path: Path) -> None:
    # 06:30 to 07:30, over 06:00-07:00 and 07:00-08:00.
    week = planned(ride(low(HOUR), day=TUESDAY, start=time(6, 30)))
    windows = on(TUESDAY, window(time(6, 0), time(7, 0)), window(time(7, 0), time(8, 0)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("outside_window", TUESDAY, time(6, 30), None, None)
    ]


def test_two_sessions_in_two_windows_that_touch_pass(tmp_path: Path) -> None:
    # 06:00 to 07:00 and 07:00 to 08:00: they touch, and neither overlaps.
    week = planned(
        ride(low(HOUR), day=TUESDAY, start=time(6, 0)),
        ride(low(HOUR), day=TUESDAY, start=time(7, 0)),
    )
    windows = on(TUESDAY, window(time(6, 0), time(7, 0)), window(time(7, 0), time(8, 0)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == []


def test_a_window_that_does_not_allow_the_sport_fails(tmp_path: Path) -> None:
    week = planned(ride(low(HOUR), day=TUESDAY, start=time(6, 0)))
    windows = on(TUESDAY, window(time(6, 0), time(8, 0), ("run", "swim")))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("sport_not_allowed", TUESDAY, time(6, 0), None, None)
    ]


def test_a_window_that_names_the_sport_allows_it(tmp_path: Path) -> None:
    week = planned(ride(low(HOUR), day=TUESDAY, start=time(6, 0)))
    windows = on(TUESDAY, window(time(6, 0), time(8, 0), ("bike", "swim")))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == []


def test_a_swim_in_a_window_that_names_only_the_bike_fails(tmp_path: Path) -> None:
    week = planned(swim(day=TUESDAY, start=time(6, 0)))
    windows = on(TUESDAY, window(time(6, 0), time(8, 0), ("bike",)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("sport_not_allowed", TUESDAY, time(6, 0), None, None)
    ]


def test_a_swim_in_a_window_that_names_the_swim_passes(tmp_path: Path) -> None:
    week = planned(swim(day=TUESDAY, start=time(6, 0)))
    windows = on(TUESDAY, window(time(6, 0), time(8, 0), ("bike", "swim")))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == []


def test_a_session_on_a_day_without_windows_fails(tmp_path: Path) -> None:
    # Wednesday has an empty list and Thursday is not in the mapping: both no window.
    week = planned(ride(day=WEDNESDAY, start=time(6, 0)), ride(day=THURSDAY, start=time(6, 0)))
    windows: dict[date, list[Window]] = {WEDNESDAY: []}

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("no_window_that_day", WEDNESDAY, time(6, 0), None, None),
        ("no_window_that_day", THURSDAY, time(6, 0), None, None),
    ]


def test_a_second_session_in_one_window_fails_at_the_second(tmp_path: Path) -> None:
    # 06:00-07:00 and 08:00-09:00, both in 06:00-12:00.
    week = planned(
        ride(low(HOUR), day=TUESDAY, start=time(8, 0)),
        ride(low(HOUR), day=TUESDAY, start=time(6, 0)),
    )
    windows = on(TUESDAY, window(time(6, 0), time(12, 0)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("window_shared", TUESDAY, time(8, 0), None, None)
    ]


def test_a_session_that_passes_midnight_is_outside_and_overlaps_the_next_days(
    tmp_path: Path,
) -> None:
    # Thursday 23:00 for two hours ends at 01:00 on Friday, past 23:59, the latest
    # a window ends; Friday's session at 00:30 starts before that.
    week = planned(
        ride(low(2 * HOUR), day=THURSDAY, start=time(23, 0)),
        ride(low(1_800), day=FRIDAY, start=time(0, 30)),
    )
    windows = {
        THURSDAY: [window(time(22, 0), time(23, 59))],
        FRIDAY: [window(time(0, 30), time(2, 0))],
    }

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("outside_window", THURSDAY, time(23, 0), None, None),
        ("overlap", FRIDAY, time(0, 30), None, None),
    ]


def test_sessions_that_overlap_outside_any_window_are_reported(tmp_path: Path) -> None:
    # Monday 10:00 to 11:00 and 10:30 to 11:30, and no window that day.
    week = planned(
        ride(low(HOUR), day=MONDAY, start=time(10, 0)),
        ride(low(HOUR), day=MONDAY, start=time(10, 30)),
    )

    found = check(week, context(methodology(tmp_path), windows={}), "S-WINDOW")

    assert found == [
        ("no_window_that_day", MONDAY, time(10, 0), None, None),
        ("no_window_that_day", MONDAY, time(10, 30), None, None),
        ("overlap", MONDAY, time(10, 30), None, None),
    ]


def test_sessions_that_overlap_inside_one_window_are_shared_and_overlapping(
    tmp_path: Path,
) -> None:
    week = planned(
        ride(low(HOUR), day=MONDAY, start=time(10, 0)),
        ride(low(HOUR), day=MONDAY, start=time(10, 30)),
    )
    windows = on(MONDAY, window(time(9, 0), time(12, 0)))

    assert check(week, context(methodology(tmp_path), windows=windows), "S-WINDOW") == [
        ("window_shared", MONDAY, time(10, 30), None, None),
        ("overlap", MONDAY, time(10, 30), None, None),
    ]


# --- S-DAYMAX ---------------------------------------------------------------------------


def two_windows_a_day() -> dict[date, list[Window]]:
    return {
        day: [
            window(time(6, 0), time(9, 0)),
            window(time(12, 0), time(14, 0)),
            window(time(18, 0), time(21, 0)),
        ]
        for day in DAYS
    }


def sessions_on_tuesday(count: int) -> tuple[PlannedSession, ...]:
    starts = [time(6, 0), time(12, 0), time(18, 0)][:count]
    return tuple(ride(day=TUESDAY, start=start) for start in starts)


def test_the_athletes_limit_holds_when_it_is_the_lowest(tmp_path: Path) -> None:
    # The athlete's 1, the file's 2, the default 2: the most is 1.
    week = planned(*sessions_on_tuesday(2))
    ctx = context(
        methodology(tmp_path),
        windows=two_windows_a_day(),
        limits=Limits(max_sessions_per_day=1, weekly_minutes_max=None),
    )

    assert check(week, ctx, "S-DAYMAX") == [("above_max", TUESDAY, None, 2, 1)]


def test_the_methodologys_limit_holds_when_it_is_the_lowest(tmp_path: Path) -> None:
    # The athlete's 2, the file's 1, the default 2: the most is 1.
    loaded = methodology(tmp_path, lambda data: set_rule(data, "max_sessions_per_day", 1))
    week = planned(*sessions_on_tuesday(2))
    ctx = context(loaded, windows=two_windows_a_day())

    assert check(week, ctx, "S-DAYMAX") == [("above_max", TUESDAY, None, 2, 1)]


def test_the_default_of_two_holds_when_it_is_the_lowest(tmp_path: Path) -> None:
    # The athlete's 3 (more than the screens allow), the file names none, the
    # default 2: three sessions are one too many, and two pass.
    loaded = methodology(tmp_path, lambda data: set_rule(data, "max_sessions_per_day"))
    limits = Limits(max_sessions_per_day=3, weekly_minutes_max=None)
    three = planned(*sessions_on_tuesday(3))
    two = planned(*sessions_on_tuesday(2))

    assert check(
        three, context(loaded, windows=two_windows_a_day(), limits=limits), "S-DAYMAX"
    ) == [("above_max", TUESDAY, None, 3, 2)]
    assert check(two, context(loaded, windows=two_windows_a_day(), limits=limits), "S-DAYMAX") == []


def test_the_days_most_is_the_athletes_limit_when_it_is_the_lowest(tmp_path: Path) -> None:
    # The athlete's 1, the file's 2, the default 2: 1.
    phase = methodology(tmp_path).phase("build")

    assert sessions_per_day_max(phase, Limits(max_sessions_per_day=1, weekly_minutes_max=None)) == 1


def test_the_days_most_is_the_phases_limit_when_it_is_the_lowest(tmp_path: Path) -> None:
    # The athlete's 2, the file's 1, the default 2: 1.
    loaded = methodology(tmp_path, lambda data: set_rule(data, "max_sessions_per_day", 1))
    limits = Limits(max_sessions_per_day=2, weekly_minutes_max=None)

    assert sessions_per_day_max(loaded.phase("build"), limits) == 1


def test_the_days_most_is_the_default_when_it_is_the_lowest(tmp_path: Path) -> None:
    # The athlete's 3 (more than the screens allow), the file names none, the
    # default 2: 2.
    loaded = methodology(tmp_path, lambda data: set_rule(data, "max_sessions_per_day"))
    limits = Limits(max_sessions_per_day=3, weekly_minutes_max=None)

    assert sessions_per_day_max(loaded.phase("build"), limits) == 2


def test_the_days_most_is_read_from_the_phase_it_is_given(tmp_path: Path) -> None:
    # The build phase names 1 of its own; the base keeps the file's 2. The athlete's 2.
    def build_allows_one(data: dict[str, Any]) -> None:
        data["phases"]["build"] = {
            "weeks": 2,
            "constraints": [
                *[one for one in data["constraints"] if one["rule"] != "max_sessions_per_day"],
                {"rule": "max_sessions_per_day", "value": 1},
            ],
        }

    loaded = methodology(tmp_path, build_allows_one)
    limits = Limits(max_sessions_per_day=2, weekly_minutes_max=None)

    assert sessions_per_day_max(loaded.phase("build"), limits) == 1
    assert sessions_per_day_max(loaded.phase("base"), limits) == 2


# --- S-ENV ------------------------------------------------------------------------------


def test_key_sessions_on_the_trainer_by_power_and_easy_outdoor_rides_pass(tmp_path: Path) -> None:
    week = planned(
        ride(high(), day=TUESDAY, key=True, category="high"),
        ride(by_heart_rate(), day=WEDNESDAY, environment="outdoor"),
        # A key session at low intensity may be ridden outdoors.
        ride(by_heart_rate(), day=FRIDAY, key=True, environment="outdoor"),
    )

    assert check(week, context(methodology(tmp_path)), "S-ENV") == []


def test_a_key_session_above_low_outdoors_by_heart_rate_is_not_on_the_trainer_nor_by_power(
    tmp_path: Path,
) -> None:
    # Moderate, by heart rate: 0.92 to 0.96 of 160 bpm is 147.2 -> 147 and 153.6 -> 154.
    threshold = lthr_step(range=(0.92, 0.96), power_equivalent=(0.85, 0.9), resolved=(147, 154))
    week = planned(
        ride(threshold, day=TUESDAY, key=True, category="moderate", environment="outdoor")
    )

    assert check(week, context(methodology(tmp_path)), "S-ENV") == [
        ("key_not_on_trainer", TUESDAY, time(6, 0), None, None),
        ("key_not_by_power", TUESDAY, time(6, 0), None, None),
    ]


def test_a_key_session_on_the_trainer_with_a_heart_rate_step_is_not_by_power(
    tmp_path: Path,
) -> None:
    week = planned(ride(by_heart_rate(), high(), day=TUESDAY, key=True, category="high"))

    assert check(week, context(methodology(tmp_path)), "S-ENV") == [
        ("key_not_by_power", TUESDAY, time(6, 0), None, None)
    ]


def test_an_outdoor_ride_with_a_power_step_fails_whatever_the_methodology(
    tmp_path: Path,
) -> None:
    loaded = methodology(
        tmp_path, lambda data: set_rule(data, "key_bike_power_sessions_on_trainer")
    )
    week = planned(ride(by_heart_rate(), low(), day=TUESDAY, environment="outdoor"))

    assert check(week, context(loaded), "S-ENV") == [
        ("outdoor_not_by_heart_rate", TUESDAY, time(6, 0), None, None)
    ]


def test_a_key_session_outdoors_by_power_breaks_both_halves(tmp_path: Path) -> None:
    week = planned(ride(high(), day=TUESDAY, key=True, category="high", environment="outdoor"))

    assert check(week, context(methodology(tmp_path)), "S-ENV") == [
        ("key_not_on_trainer", TUESDAY, time(6, 0), None, None),
        ("outdoor_not_by_heart_rate", TUESDAY, time(6, 0), None, None),
    ]


def test_a_phase_that_does_not_name_the_rule_checks_only_the_outdoor_half(
    tmp_path: Path,
) -> None:
    loaded = methodology(
        tmp_path, lambda data: set_rule(data, "key_bike_power_sessions_on_trainer")
    )
    threshold = lthr_step(range=(0.92, 0.96), power_equivalent=(0.85, 0.9), resolved=(147, 154))
    week = planned(
        ride(threshold, day=TUESDAY, key=True, category="moderate", environment="outdoor")
    )

    assert check(week, context(loaded), "S-ENV") == []


# --- S-TARGET ---------------------------------------------------------------------------


def test_steps_resolved_from_their_snapshot_and_inside_the_bounds_pass(tmp_path: Path) -> None:
    week = planned(ride(low(), repeat(3, high(300), low(300)), by_heart_rate(), day=TUESDAY))

    assert check(week, context(methodology(tmp_path)), "S-TARGET") == []


def test_a_snapshot_without_the_anchors_threshold_fails_at_the_step(tmp_path: Path) -> None:
    no_lthr = Snapshot(ftp=250.0, lthr=None)
    week = planned(ride(low(), by_heart_rate(), day=TUESDAY, snapshot=no_lthr))

    found = only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")

    assert [(one.case, one.where.step, one.measured, one.bound) for one in found] == [
        ("threshold_missing", (1,), None, None)
    ]


def test_a_resolved_number_off_by_one_fails_with_what_the_snapshot_gives(tmp_path: Path) -> None:
    # 0.65 of 250 W is 162.5 -> 163, not 164; 0.70 of 160 bpm is 112, not 113.
    watts = step(range=(0.55, 0.65), resolved=(138, 164))
    beats = lthr_step(range=(0.70, 0.80), resolved=(113, 128))
    week = planned(ride(watts, beats, day=TUESDAY))

    found = only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")

    assert [(one.case, one.where.step, one.measured, one.bound) for one in found] == [
        ("high_watts_not_derived", (0,), 164, 163),
        ("low_beats_not_derived", (1,), 113, 112),
    ]


def test_power_up_to_2000_watts_passes_and_2001_fails(tmp_path: Path) -> None:
    # Against an FTP of 1,000 W: 1.9 and 2.0 are 1,900 and 2,000; 2.001 is 2,001.
    strong = Snapshot(ftp=1_000.0, lthr=160.0)
    inside = step(range=(1.9, 2.0), resolved=(1_900, 2_000))
    outside = step(range=(1.9, 2.001), resolved=(1_900, 2_001))
    loaded = methodology(tmp_path)

    found = only(
        validate_week(
            planned(ride(inside, outside, day=TUESDAY, snapshot=strong)), context(loaded)
        ),
        "S-TARGET",
    )

    assert [(one.case, one.where.step, one.measured, one.bound) for one in found] == [
        ("watts_above_max", (1,), 2_001, 2_000)
    ]


def test_power_under_1_watt_fails(tmp_path: Path) -> None:
    # 0.001 of 250 W is 0.25 -> 0, under 1; 0.004 is 1.0 -> 1.
    tiny = step(range=(0.001, 0.004), resolved=(0, 1))
    week = planned(ride(tiny, day=TUESDAY))

    assert [
        (one.case, one.measured, one.bound)
        for one in only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")
    ] == [("watts_below_min", 0, 1)]


def test_heart_rate_from_30_bpm_passes_and_29_fails(tmp_path: Path) -> None:
    # Against an LTHR of 100 bpm: 0.30 and 0.40 are 30 and 40; 0.29 is 29.
    low_heart = Snapshot(ftp=250.0, lthr=100.0)
    inside = lthr_step(range=(0.30, 0.40), power_equivalent=(0.3, 0.4), resolved=(30, 40))
    outside = lthr_step(range=(0.29, 0.40), power_equivalent=(0.3, 0.4), resolved=(29, 40))
    week = planned(ride(inside, outside, day=TUESDAY, snapshot=low_heart))

    found = only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")

    assert [(one.case, one.where.step, one.measured, one.bound) for one in found] == [
        ("beats_below_min", (1,), 29, 30)
    ]


def test_heart_rate_over_250_bpm_fails(tmp_path: Path) -> None:
    # Against an LTHR of 200 bpm: 1.20 and 1.26 are 240 and 252, over 250.
    high_heart = Snapshot(ftp=250.0, lthr=200.0)
    over = lthr_step(range=(1.20, 1.26), power_equivalent=(1.0, 1.1), resolved=(240, 252))
    week = planned(ride(over, day=TUESDAY, snapshot=high_heart))

    assert [
        (one.case, one.measured, one.bound)
        for one in only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")
    ] == [("beats_above_max", 252, 250)]


def test_a_step_inside_a_repeat_is_named_by_its_place_and_checked_once(tmp_path: Path) -> None:
    # Item 1 is the repeat; its inner item 1, a recovery at 0.40 to 0.50 of 250 W,
    # resolves to 100 and 125, and holds 100 and 126.
    wrong = step(300, kind="recovery", range=(0.40, 0.50), resolved=(100, 126))
    week = planned(ride(low(), repeat(4, high(300), wrong), low(), day=TUESDAY))

    found = only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")

    assert [
        (one.case, one.where.day, one.where.step, one.measured, one.bound) for one in found
    ] == [("high_watts_not_derived", TUESDAY, (1, 1), 126, 125)]


def test_a_step_without_its_threshold_is_still_held_to_the_bounds(tmp_path: Path) -> None:
    no_ftp = Snapshot(ftp=None, lthr=160.0)
    week = planned(ride(step(range=(0.5, 0.6), resolved=(0, 3_000)), day=TUESDAY, snapshot=no_ftp))

    found = only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")

    assert [(one.case, one.measured, one.bound) for one in found] == [
        ("threshold_missing", None, None),
        ("watts_below_min", 0, 1),
        ("watts_above_max", 3_000, 2_000),
    ]
