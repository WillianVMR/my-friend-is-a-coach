"""The checks of a run's and a swim's steps and sessions: S-TARGET by pace, W-KEYS,
S-ENV and W-DIST (spec 11.1, 8.1).

A run's target is a range of fractions of threshold speed, resolved to whole
seconds per kilometre as T / high and T / low, the faster end first; a swim's
is an offset from the CSS pace, resolved to whole seconds per 100 m as C + low
and C + high (`app.planner.targets`). Every number is made up, and each
expected one is worked out beside it.
"""

from pathlib import Path
from typing import Any

import pytest

from app.planner.model import Snapshot
from app.validation.week import validate_week
from tests.planner.plans import SNAPSHOT, repeat
from tests.validation.weeks import (
    FRIDAY,
    HOUR,
    MONDAY,
    SATURDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    measured,
    methodology,
    only,
    planned,
    run,
    run_step,
    set_rule,
    swim,
    swim_step,
    three_sport_methodology,
)


def targets(tmp_path: Path, *sessions: Any) -> list[tuple[Any, ...]]:
    """The S-TARGET violations of the week, each as (case, measured, bound)."""
    week = planned(*sessions)
    return measured(only(validate_week(week, context(methodology(tmp_path))), "S-TARGET"))


def pace(threshold_pace: float | None) -> Snapshot:
    return Snapshot(ftp=250.0, lthr=160.0, threshold_pace=threshold_pace, css=None)


def css(css: float | None) -> Snapshot:
    return Snapshot(ftp=250.0, lthr=160.0, threshold_pace=None, css=css)


# --- S-TARGET: a run ---------------------------------------------------------------------


# 270 / 0.88 = 306.82 -> 307 s/km, the faster end; 270 / 0.80 = 337.5, a half,
# up to 338 s/km, the slower end.
RUN_TARGET = (0.80, 0.88)


@pytest.mark.parametrize(
    ("resolved", "found"),
    [
        ((307, 338), []),
        ((308, 338), [("low_run_pace_not_derived", 308, 307)]),
        ((306, 338), [("low_run_pace_not_derived", 306, 307)]),
        ((307, 339), [("high_run_pace_not_derived", 339, 338)]),
        ((307, 337), [("high_run_pace_not_derived", 337, 338)]),
    ],
)
def test_a_run_target_is_what_its_threshold_pace_gives(
    tmp_path: Path, resolved: tuple[int, int], found: list[tuple[Any, ...]]
) -> None:
    session = run(run_step(range=RUN_TARGET, resolved=resolved), snapshot=pace(270.0))

    assert targets(tmp_path, session) == found


@pytest.mark.parametrize(
    ("threshold_pace", "range", "resolved", "found"),
    [
        # 150 / 1.25 = 120 and 150 / 1.00 = 150: the fastest a target can be, passes.
        (150.0, (1.00, 1.25), (120, 150), []),
        # 119 / 1.00 = 119 at both ends: one faster than the fastest.
        (119.0, (1.00, 1.00), (119, 119), [("run_pace_below_min", 119, 120)]),
        # 600 / 1.00 = 600 and 600 / 0.50 = 1,200: the slowest a target can be, passes.
        (600.0, (0.50, 1.00), (600, 1_200), []),
        # 1,201 / 1.00 = 1,201 at both ends: one slower than the slowest.
        (1_201.0, (1.00, 1.00), (1_201, 1_201), [("run_pace_above_max", 1_201, 1_200)]),
    ],
)
def test_a_run_target_from_120_to_1200_seconds_a_kilometre_passes(
    tmp_path: Path,
    threshold_pace: float,
    range: tuple[float, float],
    resolved: tuple[int, int],
    found: list[tuple[Any, ...]],
) -> None:
    session = run(run_step(range=range, resolved=resolved), snapshot=pace(threshold_pace))

    assert targets(tmp_path, session) == found


def test_a_run_without_a_threshold_pace_is_missing_it_and_still_held_to_the_bounds(
    tmp_path: Path,
) -> None:
    right = run(run_step(range=RUN_TARGET, resolved=(307, 338)), snapshot=SNAPSHOT)
    too_fast = run(run_step(range=RUN_TARGET, resolved=(100, 338)), snapshot=SNAPSHOT)

    assert targets(tmp_path, right) == [("threshold_missing", None, None)]
    assert targets(tmp_path, too_fast) == [
        ("threshold_missing", None, None),
        ("run_pace_below_min", 100, 120),
    ]


def test_a_run_step_inside_a_repeat_is_named_by_its_place_and_checked_once(
    tmp_path: Path,
) -> None:
    # The repeat's first step is one second slow at its slower end (339, not 338),
    # three times over; it is reported once, at item 1, inner 0.
    off = run_step(300, range=RUN_TARGET, resolved=(307, 339))
    week = planned(run(run_step(), repeat(3, off, run_step(120)), run_step()))

    found = only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")

    assert [(one.case, one.where.step, one.measured, one.bound) for one in found] == [
        ("high_run_pace_not_derived", (1, 0), 339, 338)
    ]


# --- S-TARGET: a swim --------------------------------------------------------------------


# 100 + 2 = 102 and 100 + 6 = 106 s/100 m.
SWIM_TARGET = (2.0, 6.0)


@pytest.mark.parametrize(
    ("resolved", "found"),
    [
        ((102, 106), []),
        ((103, 106), [("low_swim_pace_not_derived", 103, 102)]),
        ((101, 106), [("low_swim_pace_not_derived", 101, 102)]),
        ((102, 107), [("high_swim_pace_not_derived", 107, 106)]),
        ((102, 105), [("high_swim_pace_not_derived", 105, 106)]),
    ],
)
def test_a_swim_target_is_what_its_css_gives(
    tmp_path: Path, resolved: tuple[int, int], found: list[tuple[Any, ...]]
) -> None:
    session = swim(swim_step(range=SWIM_TARGET, resolved=resolved), snapshot=css(100.0))

    assert targets(tmp_path, session) == found


@pytest.mark.parametrize(
    ("threshold", "range", "resolved", "found"),
    [
        # 50 - 10 = 40 and 50 + 0 = 50: the fastest a target can be, passes.
        (50.0, (-10.0, 0.0), (40, 50), []),
        # 50 - 11 = 39: one faster than the fastest.
        (50.0, (-11.0, 0.0), (39, 50), [("swim_pace_below_min", 39, 40)]),
        # 500 + 0 = 500 and 500 + 100 = 600: the slowest a target can be, passes.
        (500.0, (0.0, 100.0), (500, 600), []),
        # 500 + 101 = 601: one slower than the slowest.
        (500.0, (0.0, 101.0), (500, 601), [("swim_pace_above_max", 601, 600)]),
        # 56 - 60 = -4 and 56 - 50 = 6: derived as the CSS gives, and far faster than
        # the fastest.
        (56.0, (-60.0, -50.0), (-4, 6), [("swim_pace_below_min", -4, 40)]),
    ],
)
def test_a_swim_target_from_40_to_600_seconds_a_100_m_passes(
    tmp_path: Path,
    threshold: float,
    range: tuple[float, float],
    resolved: tuple[int, int],
    found: list[tuple[Any, ...]],
) -> None:
    session = swim(swim_step(range=range, resolved=resolved), snapshot=css(threshold))

    assert targets(tmp_path, session) == found


def test_a_swim_without_a_css_is_missing_it_and_still_held_to_the_bounds(tmp_path: Path) -> None:
    right = swim(swim_step(range=SWIM_TARGET, resolved=(102, 106)), snapshot=SNAPSHOT)
    too_slow = swim(swim_step(range=SWIM_TARGET, resolved=(102, 700)), snapshot=SNAPSHOT)

    assert targets(tmp_path, right) == [("threshold_missing", None, None)]
    assert targets(tmp_path, too_slow) == [
        ("threshold_missing", None, None),
        ("swim_pace_above_max", 700, 600),
    ]


# --- S-TARGET: the time of a swim step by distance -----------------------------------------


# 100 + 4 = 104 and 100 + 8 = 108 s/100 m; the middle, 106 s/100 m, over 400 m
# takes 400 x 106 / 100 = 424 s.
BY_DISTANCE = (4.0, 8.0)


@pytest.mark.parametrize(
    ("seconds", "found"),
    [
        (424, []),
        (425, [("seconds_not_derived", 425, 424)]),
        (423, [("seconds_not_derived", 423, 424)]),
    ],
)
def test_a_swim_step_by_distance_lasts_what_its_metres_take_at_its_pace(
    tmp_path: Path, seconds: int, found: list[tuple[Any, ...]]
) -> None:
    step = swim_step(seconds, range=BY_DISTANCE, resolved=(104, 108), metres=400)

    assert targets(tmp_path, swim(step, snapshot=css(100.0))) == found


def test_a_swim_step_by_distance_without_a_css_is_only_missing_its_threshold(
    tmp_path: Path,
) -> None:
    # 425 s is not what 400 m take at CSS 100 + 6, but without a CSS there is
    # nothing to work the time out from.
    step = swim_step(425, range=BY_DISTANCE, resolved=(104, 108), metres=400)

    assert targets(tmp_path, swim(step, snapshot=SNAPSHOT)) == [("threshold_missing", None, None)]


def test_a_swim_step_by_time_is_never_held_to_a_distance(tmp_path: Path) -> None:
    # 425 s with no metres: a step by time, whatever its seconds.
    step = swim_step(425, range=BY_DISTANCE, resolved=(104, 108))

    assert targets(tmp_path, swim(step, snapshot=css(100.0))) == []


def test_the_time_of_a_step_by_distance_inside_a_repeat_is_checked_once_by_its_place(
    tmp_path: Path,
) -> None:
    # 200 m at the middle of (-2, 2), CSS 100: 200 x 100 / 100 = 200 s, not 201.
    # Resolved: 100 - 2 = 98 and 100 + 2 = 102.
    off = swim_step(201, range=(-2.0, 2.0), resolved=(98, 102), metres=200)
    week = planned(swim(swim_step(), repeat(4, off, swim_step(30)), snapshot=css(100.0)))

    found = only(validate_week(week, context(methodology(tmp_path))), "S-TARGET")

    assert [(one.case, one.where.step, one.measured, one.bound) for one in found] == [
        ("seconds_not_derived", (1, 0), 201, 200)
    ]


# --- W-KEYS ------------------------------------------------------------------------------


def test_one_key_run_and_one_key_swim_pass_where_the_file_allows_one_of_each(
    tmp_path: Path,
) -> None:
    week = planned(
        run(day=MONDAY, key=True, category="high"), swim(day=THURSDAY, key=True, category="high")
    )

    assert check(week, context(three_sport_methodology(tmp_path)), "W-KEYS") == []


def test_two_key_runs_are_more_than_the_one_the_file_allows(tmp_path: Path) -> None:
    # Two key sessions, the most of the week; two runs, one more than 1.
    week = planned(
        run(day=MONDAY, key=True, category="high"), run(day=THURSDAY, key=True, category="high")
    )

    assert check(week, context(three_sport_methodology(tmp_path)), "W-KEYS") == [
        ("run_above_max", None, None, 2, 1)
    ]


def test_two_key_swims_are_more_than_the_one_the_file_allows(tmp_path: Path) -> None:
    week = planned(
        swim(day=MONDAY, key=True, category="high"), swim(day=THURSDAY, key=True, category="high")
    )

    assert check(week, context(three_sport_methodology(tmp_path)), "W-KEYS") == [
        ("swim_above_max", None, None, 2, 1)
    ]


def test_a_key_run_where_the_file_names_no_run_is_more_than_none(tmp_path: Path) -> None:
    def no_run(data: dict[str, Any]) -> None:
        data["key_sessions"]["per_sport_max"] = {"bike": 2, "swim": 1}

    week = planned(run(day=MONDAY, key=True, category="high"))

    assert check(week, context(three_sport_methodology(tmp_path, no_run)), "W-KEYS") == [
        ("run_above_max", None, None, 1, 0)
    ]


# --- S-ENV -------------------------------------------------------------------------------


@pytest.mark.parametrize("on_trainer", [True, False])
def test_a_key_run_outdoors_and_a_key_swim_in_the_pool_are_not_held_to_the_bikes_rule(
    tmp_path: Path, on_trainer: bool
) -> None:
    # Above low, key, and by pace: the bike's rule of the trainer and of heart
    # rate outdoors is the bike's alone, named in the file or not.
    def rule(data: dict[str, Any]) -> None:
        set_rule(data, "key_bike_power_sessions_on_trainer", True if on_trainer else None)

    week = planned(
        run(day=MONDAY, key=True, category="high", environment="outdoor"),
        swim(day=THURSDAY, key=True, category="moderate", environment="pool"),
        run(day=SATURDAY, environment="treadmill"),
        swim(day=TUESDAY, environment="open_water"),
    )

    assert check(week, context(three_sport_methodology(tmp_path, rule)), "S-ENV") == []


# --- W-DIST ------------------------------------------------------------------------------

# The file's shares: low 0.6 to 0.8, moderate 0.1 to 0.3, high 0.05 to 0.2.
# Resolved against 270 s/km and 100 s/100 m:
#   (0.86, 0.90): 270 / 0.90 = 300, 270 / 0.86 = 313.95 -> 314; middle 0.88, low (included).
#   (0.88, 0.90): 300, 270 / 0.88 = 306.82 -> 307; middle 0.89, moderate.
#   (0.95, 1.05): 270 / 1.05 = 257.14 -> 257, 270 / 0.95 = 284.21 -> 284; middle 1.00,
#   moderate (included).
#   (6, 8): 106 and 108; middle 7, above 6, low.
#   (4, 8): 104 and 108; middle 6, moderate (included).
#   (-4, 2): 96 and 102; middle -1, faster than CSS, high.
#   (-2, 2): 98 and 102; middle 0, moderate (included).


def run_low(seconds: int) -> Any:
    return run_step(seconds, range=(0.86, 0.90), resolved=(300, 314))


def run_moderate(seconds: int) -> Any:
    return run_step(seconds, range=(0.95, 1.05), resolved=(257, 284))


def swim_week(*, run_easy: Any, swim_hard: Any) -> Any:
    return planned(
        run(run_easy, run_moderate(1 * HOUR), day=MONDAY),
        swim(swim_step(2 * HOUR, range=(6.0, 8.0), resolved=(106, 108)), day=TUESDAY),
        swim(
            swim_step(1 * HOUR, range=(4.0, 8.0), resolved=(104, 108)),
            swim_hard,
            day=WEDNESDAY,
        ),
        # One easy hour, middle 0.75 of threshold speed: low.
        run(day=FRIDAY),
    )


def test_the_weeks_shares_count_a_run_by_pace_and_a_swim_by_its_offset(tmp_path: Path) -> None:
    # Low: run 4 h at middle 0.88 + run 1 h easy (middle 0.75) + swim 2 h at middle 7
    #   = 7 h of 10 h, 0.7.
    # Moderate: run 1 h at middle 1.00 + swim 1 h at middle 6 = 2 h, 0.2.
    # High: swim 1 h at middle -1 = 1 h, 0.1.
    week = swim_week(
        run_easy=run_low(4 * HOUR),
        swim_hard=swim_step(1 * HOUR, range=(-4.0, 2.0), resolved=(96, 102)),
    )

    assert check(week, context(methodology(tmp_path)), "W-DIST") == []


def test_a_run_just_past_088_of_threshold_speed_is_moderate(tmp_path: Path) -> None:
    # The run's 4 h at middle 0.89 move from low to moderate: low 3 h of 10 h, 0.3,
    # below 0.6; moderate 6 h, 0.6, above 0.3.
    week = swim_week(
        run_easy=run_step(4 * HOUR, range=(0.88, 0.90), resolved=(300, 307)),
        swim_hard=swim_step(1 * HOUR, range=(-4.0, 2.0), resolved=(96, 102)),
    )

    assert check(week, context(methodology(tmp_path)), "W-DIST") == [
        ("low_below_min", None, None, 0.3, 0.6),
        ("moderate_above_max", None, None, 0.6, 0.3),
    ]


def test_a_swim_at_css_is_moderate_and_not_high(tmp_path: Path) -> None:
    # The swim's hard hour at middle 0 moves from high to moderate: high 0 h, 0.0,
    # below 0.05; moderate 3 h of 10 h, 0.3, on its most.
    week = swim_week(
        run_easy=run_low(4 * HOUR),
        swim_hard=swim_step(1 * HOUR, range=(-2.0, 2.0), resolved=(98, 102)),
    )

    assert check(week, context(methodology(tmp_path)), "W-DIST") == [
        ("high_below_min", None, None, 0.0, 0.05)
    ]


def test_a_run_and_a_swim_resolved_right_break_no_target(tmp_path: Path) -> None:
    # Every step of the weeks above is resolved as `resolve` gives it.
    week = swim_week(
        run_easy=run_low(4 * HOUR),
        swim_hard=swim_step(1 * HOUR, range=(-4.0, 2.0), resolved=(96, 102)),
    )

    assert check(week, context(methodology(tmp_path)), "S-TARGET") == []
