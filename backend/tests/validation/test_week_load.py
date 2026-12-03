"""The week's checks on time and load: W-DIST, W-KEYS, W-HOURS, W-RAMP (spec 11.1).

The made-up file (`tests.methodology.documents`) holds, unless a test changes
it: shares low 0.6 to 0.8, moderate 0.1 to 0.3, high 0.05 to 0.2; a short week
under 3 h with a tolerance of 20 min; 1 to 2 key sessions, at most 2 on the
bike, and in its base phase 1 to 1; a ramp of at most 4. Every number is made up.
"""

import math
from datetime import time
from pathlib import Path
from typing import Any

import pytest

from app.athlete.availability import Limits
from app.validation.week import validate_week
from tests.planner.plans import step
from tests.validation.weeks import (
    DAYS,
    FRIDAY,
    HOUR,
    MONDAY,
    SATURDAY,
    SUNDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    high,
    key_ride,
    low,
    measured,
    methodology,
    moderate,
    only,
    planned,
    ride,
    set_rule,
)

# --- W-DIST -----------------------------------------------------------------------------


def a_week(low_seconds: int, moderate_seconds: int, high_seconds: int) -> Any:
    """One session a day from Monday, the zones' time in that order, one step each."""
    sessions = [
        ride(make(seconds), day=day)
        for day, (make, seconds) in zip(
            DAYS,
            [(low, low_seconds), (moderate, moderate_seconds), (high, high_seconds)],
            strict=False,
        )
        if seconds
    ]
    return planned(*sessions)


def test_an_empty_week_has_nothing_to_check(tmp_path: Path) -> None:
    assert check(planned(), context(methodology(tmp_path)), "W-DIST") == []


def test_a_week_inside_every_share_passes(tmp_path: Path) -> None:
    # 7 h, 2 h and 1 h of 10 h: 0.7, 0.2 and 0.1.
    week = a_week(7 * HOUR, 2 * HOUR, 1 * HOUR)

    assert check(week, context(methodology(tmp_path)), "W-DIST") == []


@pytest.mark.parametrize(
    "hours",
    [
        (6, 3, 1),  # low on its min 0.6, moderate on its max 0.3
        (8, 1, 1),  # low on its max 0.8, moderate on its min 0.1
        (7.5, 2, 0.5),  # high on its min 0.05 of 10 h
        (6, 2, 2),  # high on its max 0.2
    ],
)
def test_a_week_on_a_min_or_a_max_exactly_passes(
    tmp_path: Path, hours: tuple[float, float, float]
) -> None:
    week = a_week(*(round(one * HOUR) for one in hours))

    assert check(week, context(methodology(tmp_path)), "W-DIST") == []


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        # 5 h of 10 h low is 0.5, under 0.6; 3.5 h moderate is 0.35, over 0.3.
        ((5, 3.5, 1.5), [("low_below_min", 0.5, 0.6), ("moderate_above_max", 0.35, 0.3)]),
        # 8.5 h low is 0.85, over 0.8; 0.5 h moderate is 0.05, under 0.1.
        ((8.5, 0.5, 1), [("low_above_max", 0.85, 0.8), ("moderate_below_min", 0.05, 0.1)]),
        # 0.4 h high is 0.04, under 0.05.
        ((7.6, 2, 0.4), [("high_below_min", 0.04, 0.05)]),
        # 2.5 h high is 0.25, over 0.2.
        ((6.5, 1, 2.5), [("high_above_max", 0.25, 0.2)]),
    ],
)
def test_a_week_outside_a_share_fails_once_per_zone_and_side(
    tmp_path: Path,
    hours: tuple[float, float, float],
    expected: list[tuple[str, float, float]],
) -> None:
    week = a_week(*(round(one * HOUR) for one in hours))

    found = only(validate_week(week, context(methodology(tmp_path))), "W-DIST")

    assert measured(found) == [
        (case, pytest.approx(share), bound) for case, share, bound in expected
    ]
    assert all(one.where.day is None and one.where.week_first_day == MONDAY for one in found)


def test_a_short_week_inside_the_tolerance_passes(tmp_path: Path) -> None:
    # 7,200 s is under 3 h (10,800 s), so the 20 min (1,200 s) tolerance holds.
    # low 3,300 s: at least 0.6 x 7,200 - 1,200 = 3,120, at most 0.8 x 7,200 + 1,200 = 6,960.
    # moderate 3,300 s: at most 0.3 x 7,200 + 1,200 = 3,360.
    # high 600 s: at least 0.05 x 7,200 - 1,200 < 0, at most 0.2 x 7,200 + 1,200 = 2,640.
    # Without the tolerance low (0.458) and moderate (0.458) would both fail.
    week = a_week(3_300, 3_300, 600)

    assert check(week, context(methodology(tmp_path)), "W-DIST") == []


def test_a_short_week_outside_the_tolerance_fails(tmp_path: Path) -> None:
    # Of 7,200 s: low 3,000 s is under 3,120; moderate 3,600 s is over 3,360.
    # measured is the share, 3,000 / 7,200 and 3,600 / 7,200; bound the min or max share.
    week = a_week(3_000, 3_600, 600)

    found = only(validate_week(week, context(methodology(tmp_path))), "W-DIST")

    assert measured(found) == [
        ("low_below_min", pytest.approx(3_000 / 7_200), 0.6),
        ("moderate_above_max", pytest.approx(0.5), 0.3),
    ]


def test_a_week_of_exactly_the_short_week_bound_is_not_short(tmp_path: Path) -> None:
    # 6,000 + 3,800 + 1,000 = 10,800 s, exactly 3 h: not short, so no tolerance.
    # low 6,000 / 10,800 = 0.556 is under 0.6 (with the tolerance its least would
    # be 0.6 x 10,800 - 1,200 = 5,280, and it would pass); moderate 3,800 /
    # 10,800 = 0.352 is over 0.3 (with it, its most would be 4,440).
    week = a_week(6_000, 3_800, 1_000)

    found = only(validate_week(week, context(methodology(tmp_path))), "W-DIST")

    assert measured(found) == [
        ("low_below_min", pytest.approx(6_000 / 10_800), 0.6),
        ("moderate_above_max", pytest.approx(3_800 / 10_800), 0.3),
    ]


def test_a_week_one_second_under_the_bound_is_short(tmp_path: Path) -> None:
    # 10,799 s: low 6,000 is at least 0.6 x 10,799 - 1,200 = 5,279.4, moderate
    # 3,799 at most 0.3 x 10,799 + 1,200 = 4,439.7.
    week = a_week(6_000, 3_799, 1_000)

    assert check(week, context(methodology(tmp_path)), "W-DIST") == []


def test_the_bounds_are_the_weeks_phases_and_not_the_bases(tmp_path: Path) -> None:
    def lower_low_in_build(data: dict[str, Any]) -> None:
        data["phases"]["build"] = {
            "weeks": 4,
            "intensity_distribution": {"zones": {"low": {"min": 0.4}}},
        }

    loaded = methodology(tmp_path, lower_low_in_build)
    # 5 h of 10 h low: 0.5, at least the build's 0.4 and under the file's 0.6.
    in_build = a_week(5 * HOUR, 3 * HOUR, 2 * HOUR)
    in_peak = planned(*in_build.sessions, phase="peak")

    assert check(in_build, context(loaded), "W-DIST") == []
    assert check(in_peak, context(loaded), "W-DIST") == [("low_below_min", None, None, 0.5, 0.6)]


def test_a_step_counts_by_the_middle_of_its_range(tmp_path: Path) -> None:
    # A step from 0.74 to 0.76 of FTP has its middle on 0.75: low. Seven of its
    # hours and three high ones are 0.7 low and 0.3 high, so high is over 0.2
    # and moderate, with none, under 0.1.
    straddling = ride(
        # 0.74 and 0.76 of 250 W: 185 and 190.
        step(7 * HOUR, fraction=(0.74, 0.76), resolved=(185, 190)),
        day=MONDAY,
    )
    week = planned(straddling, ride(high(3 * HOUR), day=TUESDAY))

    assert [case for case, *_ in check(week, context(methodology(tmp_path)), "W-DIST")] == [
        "moderate_below_min",
        "high_above_max",
    ]


# --- W-KEYS -----------------------------------------------------------------------------


def test_key_sessions_within_their_bounds_pass(tmp_path: Path) -> None:
    week = planned(key_ride(TUESDAY), key_ride(FRIDAY), ride(day=WEDNESDAY))

    assert check(week, context(methodology(tmp_path)), "W-KEYS") == []


def test_fewer_key_sessions_than_the_min_fail(tmp_path: Path) -> None:
    # No key session, and the least is 1.
    week = planned(ride(day=TUESDAY), ride(day=THURSDAY))

    assert check(week, context(methodology(tmp_path)), "W-KEYS") == [
        ("below_min", None, None, 0, 1)
    ]


def test_more_key_sessions_than_the_max_fail_overall_and_for_the_sport(tmp_path: Path) -> None:
    # Three key bike sessions: more than 2 in all, and more than 2 on the bike.
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY), key_ride(FRIDAY))

    assert check(week, context(methodology(tmp_path)), "W-KEYS") == [
        ("above_max", None, None, 3, 2),
        ("bike_above_max", None, None, 3, 2),
    ]


def test_the_key_sessions_are_counted_against_the_weeks_phase(tmp_path: Path) -> None:
    # The base phase allows 1 key session in all, the bike still 2.
    week = planned(key_ride(TUESDAY), key_ride(FRIDAY), phase="base")

    assert check(week, context(methodology(tmp_path)), "W-KEYS") == [
        ("above_max", None, None, 2, 1)
    ]


@pytest.mark.parametrize(
    ("days", "found"), [(7, [("below_min", None, None, 0, 1)]), (6, []), (1, []), (0, [])]
)
def test_a_week_of_fewer_than_seven_planned_days_is_not_held_to_the_least(
    tmp_path: Path, days: int, found: list[tuple[Any, ...]]
) -> None:
    # No key session, and the least is 1: a fault in a week of seven planned
    # days, and none in the week of an event, which plans only the days before it.
    week = planned(ride(day=TUESDAY))

    assert check(week, context(methodology(tmp_path), planned_days=days), "W-KEYS") == found


@pytest.mark.parametrize("days", [7, 6, 1, 0])
def test_more_key_sessions_than_the_most_fail_whatever_the_planned_days(
    tmp_path: Path, days: int
) -> None:
    # Three key bike sessions: more than 2 in all, and more than 2 on the bike.
    week = planned(key_ride(MONDAY), key_ride(WEDNESDAY), key_ride(FRIDAY))

    assert check(week, context(methodology(tmp_path), planned_days=days), "W-KEYS") == [
        ("above_max", None, None, 3, 2),
        ("bike_above_max", None, None, 3, 2),
    ]


@pytest.mark.parametrize("days", [-1, 8, 6.5, True, "7", None])
def test_the_planned_days_are_a_whole_number_from_zero_to_seven(tmp_path: Path, days: Any) -> None:
    with pytest.raises(ValueError, match="planned days"):
        context(methodology(tmp_path), planned_days=days)


# --- W-HOURS ----------------------------------------------------------------------------


def hours_limit(minutes: int | None) -> Limits:
    return Limits(max_sessions_per_day=2, weekly_minutes_max=minutes)


def test_planned_time_up_to_the_weekly_hours_passes(tmp_path: Path) -> None:
    # 4 h + 6 h = 10 h, the most of 600 min, exactly.
    week = planned(ride(low(4 * HOUR), day=MONDAY), ride(low(6 * HOUR), day=SATURDAY))

    assert check(week, context(methodology(tmp_path), limits=hours_limit(600)), "W-HOURS") == []


def test_planned_time_over_the_weekly_hours_fails(tmp_path: Path) -> None:
    # 4 h + 6 h + 1 s = 36,001 s, over 600 min: measured 36,001 / 3,600 h, bound 10 h.
    week = planned(ride(low(4 * HOUR), day=MONDAY), ride(low(6 * HOUR + 1), day=SATURDAY))

    found = check(week, context(methodology(tmp_path), limits=hours_limit(600)), "W-HOURS")

    assert found == [("above_max", None, None, pytest.approx(36_001 / 3_600), 10)]


def test_no_weekly_hours_checks_nothing(tmp_path: Path) -> None:
    week = planned(ride(low(30 * HOUR), day=MONDAY))

    assert check(week, context(methodology(tmp_path), limits=hours_limit(None)), "W-HOURS") == []


# --- W-RAMP -----------------------------------------------------------------------------

# One day's step of fitness, spec 8.6: k = 1 - e^(-1/42) = 0.0235283...
K = 1 - math.exp(-1 / 42)


def test_a_hand_worked_week_that_raises_fitness_too_far_fails(tmp_path: Path) -> None:
    # From 30, with k = 0.0235283, fitness += (load - fitness) x k each day:
    #   Mon 150:  30.0000 + (150 - 30.0000) x k = 32.8234
    #   Tue  90:  32.8234 + ( 90 - 32.8234) x k = 34.1687
    #   Wed 120:  34.1687 + (120 - 34.1687) x k = 36.1881
    #   Thu   0:  36.1881 + (  0 - 36.1881) x k = 35.3367
    #   Fri 100:  35.3367 + (100 - 35.3367) x k = 36.8581
    #   Sat 200:  36.8581 + (200 - 36.8581) x k = 40.6966  (two sessions, 120 + 80)
    #   Sun 120:  40.6966 + (120 - 40.6966) x k = 42.5624
    # The gain, 42.5624 - 30 = 12.5624, is over 4.
    week = planned(
        ride(day=MONDAY, load=150),
        ride(day=TUESDAY, load=90),
        ride(day=WEDNESDAY, load=120),
        ride(day=FRIDAY, load=100),
        ride(day=SATURDAY, load=120),
        ride(day=SATURDAY, start=time(15, 0), load=80),
        ride(day=SUNDAY, load=120),
    )

    found = check(week, context(methodology(tmp_path), fitness_before=30.0), "W-RAMP")

    assert found == [("above_max", None, None, pytest.approx(12.5624, abs=1e-4), 4)]


def test_a_week_that_raises_fitness_little_passes(tmp_path: Path) -> None:
    # From 40 with 40 a day, fitness stays at 40: a gain of 0.
    week = planned(*(ride(day=day, load=40) for day in DAYS))

    assert check(week, context(methodology(tmp_path), fitness_before=40.0), "W-RAMP") == []


def test_a_gain_exactly_on_the_bound_passes_and_above_it_fails(tmp_path: Path) -> None:
    # The same load L every day from fitness F leaves L + (F - L) x e^(-7/42)
    # after Sunday: a gain of (L - F) x (1 - e^(-1/6)). On the bound 4 when
    # L = F + 4 / (1 - e^(-1/6)) = 20 + 26.0555... = 46.0555...
    on_the_bound = 20 + 4 / (1 - math.exp(-1 / 6))
    loaded = methodology(tmp_path)

    exactly = planned(*(ride(day=day, load=on_the_bound) for day in DAYS))
    above = planned(*(ride(day=day, load=on_the_bound + 0.01) for day in DAYS))

    assert check(exactly, context(loaded, fitness_before=20.0), "W-RAMP") == []
    assert [case for case, *_ in check(above, context(loaded, fitness_before=20.0), "W-RAMP")] == [
        "above_max"
    ]


def test_a_phase_without_the_ramp_rule_checks_nothing(tmp_path: Path) -> None:
    loaded = methodology(tmp_path, lambda data: set_rule(data, "max_fitness_ramp_per_week"))
    week = planned(*(ride(day=day, load=500) for day in DAYS))

    assert check(week, context(loaded, fitness_before=0.0), "W-RAMP") == []
