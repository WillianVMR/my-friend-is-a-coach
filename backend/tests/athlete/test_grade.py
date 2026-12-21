"""The grade factor of a run (spec 8.3), on made-up runs.

The expected ratios are worked out by hand from the polynomial of Minetti et al.
2002, Cr(i) = 155.4 i^5 - 30.4 i^4 - 43.3 i^3 + 46.3 i^2 + 19.5 i + 3.6, over 3.6:

    i = +0.10: 0.001554 - 0.00304 - 0.0433 + 0.463 + 1.95 + 3.6 = 5.968214, / 3.6
    i = -0.10: -0.001554 - 0.00304 + 0.0433 + 0.463 - 1.95 + 3.6 = 2.151706, / 3.6
    i = +0.05: 0.0000485625 - 0.00019 - 0.0054125 + 0.11575 + 0.975 + 3.6
             = 4.6851960625, / 3.6
    i = -0.05: -0.0000485625 - 0.00019 + 0.0054125 + 0.11575 - 0.975 + 3.6
             = 2.7459239375, / 3.6
    i = +0.45: the powers of 0.45 written out in `UP_045`
"""

import math
import random
from collections.abc import Callable

import pytest

from app.athlete.grade import (
    DESCENT_WAYS,
    DESCENTS,
    WINDOW_M,
    WINDOWS_M,
    Descents,
    cost_ratio,
    cost_ratios,
    grade_factor,
    running_cost,
)

UP_010 = 5.968214 / 3.6
DOWN_010 = 2.151706 / 3.6
UP_005 = 4.6851960625 / 3.6
DOWN_005 = 2.7459239375 / 3.6
# i = 0.45: i^2 = 0.2025, i^3 = 0.091125, i^4 = 0.04100625, i^5 = 0.0184528125;
# 19.5 x 0.45 = 8.775.
UP_045 = (
    155.4 * 0.0184528125 - 30.4 * 0.04100625 - 43.3 * 0.091125 + 46.3 * 0.2025 + 8.775 + 3.6
) / 3.6

SPEED = 3.0  # metres a second


def a_run(
    metres: float, height: Callable[[float], float], *, every: Callable[[int], int] | None = None
) -> tuple[list[float], list[float], list[float]]:
    """A run at 3 m/s over `metres`, its altitude `height(distance)`.

    Sampled each second, or after `every(k)` seconds at the k-th sample.
    """
    time, distance, altitude = [0.0], [0.0], [height(0.0)]
    k = 0
    while distance[-1] < metres:
        seconds = 1 if every is None else every(k)
        k += 1
        time.append(time[-1] + seconds)
        distance.append(min(metres, distance[-1] + SPEED * seconds))
        altitude.append(height(distance[-1]))
    return time, distance, altitude


def factor(
    run: tuple[list[float], list[float], list[float]], descents: Descents, window_m: float
) -> float:
    found = grade_factor(*run, descents=descents, window_m=window_m)
    assert found is not None
    return found


# --- the curve --------------------------------------------------------------------------------


def test_the_curve_is_the_published_polynomial() -> None:
    assert running_cost(0.0) == 3.6
    assert running_cost(0.10) == pytest.approx(5.968214)
    assert running_cost(-0.10) == pytest.approx(2.151706)
    assert running_cost(0.05) == pytest.approx(4.6851960625)


def test_a_gradient_beyond_the_range_is_held_to_its_end() -> None:
    assert running_cost(0.60) == running_cost(0.45)
    assert running_cost(-0.70) == running_cost(-0.45)
    assert cost_ratio(0.60, "curve") == pytest.approx(UP_045)


@pytest.mark.parametrize(
    ("descents", "expected"),
    [("curve", DOWN_010), ("flat", 1.0), ("half", (DOWN_010 + 1) / 2)],
)
def test_the_three_ways_of_counting_a_descent(descents: Descents, expected: float) -> None:
    assert cost_ratio(-0.10, descents) == pytest.approx(expected)
    # A climb is the curve whichever way a descent counts.
    assert cost_ratio(0.10, descents) == pytest.approx(UP_010)


def test_the_default_is_one_of_the_variants_measured() -> None:
    assert DESCENTS in DESCENT_WAYS
    assert WINDOW_M in WINDOWS_M


# --- runs -------------------------------------------------------------------------------------


@pytest.mark.parametrize("window_m", WINDOWS_M)
@pytest.mark.parametrize("descents", DESCENT_WAYS)
def test_a_flat_run_has_a_factor_of_one(descents: Descents, window_m: int) -> None:
    run = a_run(3000, lambda _: 120.0)

    assert factor(run, descents, window_m) == pytest.approx(1.0)


@pytest.mark.parametrize("window_m", WINDOWS_M)
@pytest.mark.parametrize("descents", DESCENT_WAYS)
def test_a_steady_climb_is_the_ratio_of_its_gradient(descents: Descents, window_m: int) -> None:
    run = a_run(2000, lambda x: 100.0 + 0.10 * x)

    assert factor(run, descents, window_m) == pytest.approx(UP_010)


@pytest.mark.parametrize(
    ("descents", "expected"),
    [("curve", DOWN_010), ("flat", 1.0), ("half", (DOWN_010 + 1) / 2)],
)
@pytest.mark.parametrize("window_m", WINDOWS_M)
def test_a_steady_descent_is_counted_the_way_asked(
    descents: Descents, expected: float, window_m: int
) -> None:
    run = a_run(2000, lambda x: 300.0 - 0.10 * x)

    assert factor(run, descents, window_m) == pytest.approx(expected)


def hill(x: float) -> float:
    """Out and back over a hill: up 1 km at 5%, down 1 km, turn, up 1 km, down 1 km."""
    within = x % 2000
    return 50.0 + 0.05 * (within if within <= 1000 else 2000 - within)


@pytest.mark.parametrize(
    ("descents", "expected"),
    [
        ("curve", (UP_005 + DOWN_005) / 2),
        ("flat", (UP_005 + 1) / 2),
        ("half", (UP_005 + (DOWN_005 + 1) / 2) / 2),
    ],
)
def test_out_and_back_over_a_hill_is_the_mean_of_the_climb_and_the_descent(
    descents: Descents, expected: float
) -> None:
    run = a_run(4000, hill)

    # Within 10 m of each of the three turns of the slope a 20 m window reads less
    # than 5%: 60 m of 4000, each off by less than the ratios differ, so at most
    # 1.5% x 0.54 of the factor.
    assert factor(run, descents, 20) == pytest.approx(expected, abs=0.009)


def test_a_steeper_window_than_the_range_is_held_to_it() -> None:
    run = a_run(1000, lambda x: 0.60 * x)

    assert factor(run, "curve", 50) == pytest.approx(UP_045)


# --- noise, pauses, sampling, gaps ------------------------------------------------------------


@pytest.mark.parametrize(
    ("descents", "window_m", "within"),
    # Altitude with a made-up noise of up to 1 m each sample on a flat road (20 m
    # window: 1.015 by the curve, 1.083 counting descents as flat). Each window
    # reads the noise at its two ends over its length; the longer the window, the
    # smaller the slopes it makes up. By the curve, its square term alone biases
    # the factor upwards. Counting a descent as the flat, or half, also leaves the
    # noise's climbs unpaid by its descents, so the bias is larger.
    [
        ("curve", 50, 0.005),
        ("curve", 100, 0.002),
        ("half", 50, 0.02),
        ("half", 100, 0.01),
        ("flat", 50, 0.04),
        ("flat", 100, 0.02),
    ],
)
def test_noisy_altitude_on_a_flat_road_stays_near_one_at_the_longer_windows(
    descents: Descents, window_m: int, within: float
) -> None:
    noise = random.Random(20261218)  # noqa: S311 - made-up noise, the same each run
    run = a_run(5000, lambda _: 80.0 + noise.uniform(-1.0, 1.0))

    assert factor(run, descents, window_m) == pytest.approx(1.0, abs=within)


def test_a_pause_counts_its_distance_once_at_its_slope() -> None:
    # A steady climb with the watch paused for five minutes halfway, the runner
    # having gone 150 m meanwhile: it is the same climb.
    time, distance, altitude = a_run(2000, lambda x: 100.0 + 0.10 * x)
    half = len(time) // 2
    paused_time = time[:half] + [t + 300 for t in time[half + 50 :]]
    paused_distance = distance[:half] + distance[half + 50 :]
    paused_altitude = altitude[:half] + altitude[half + 50 :]

    found = grade_factor(
        paused_time, paused_distance, paused_altitude, descents="curve", window_m=50
    )

    assert found == pytest.approx(UP_010)


@pytest.mark.parametrize("window_m", WINDOWS_M)
@pytest.mark.parametrize("descents", DESCENT_WAYS)
def test_uneven_sampling_gives_the_factor_of_the_same_run_each_second(
    descents: Descents, window_m: int
) -> None:
    each_second = a_run(4000, hill)
    uneven = a_run(4000, hill, every=lambda k: 1 + (k * 7) % 6)

    # The two profiles differ only where the hill turns between two samples.
    assert factor(uneven, descents, window_m) == pytest.approx(
        factor(each_second, descents, window_m), abs=0.002
    )


def test_a_sample_without_an_altitude_counts_its_step_as_flat() -> None:
    time, distance, altitude = a_run(300, lambda x: 0.10 * x)
    # The steps to and from sample 40 count as flat: 6 m of 300.
    altitude[40] = math.nan

    found = grade_factor(time, distance, altitude, descents="curve", window_m=20)

    assert found == pytest.approx((294 * UP_010 + 6) / 300)


def test_a_sample_without_a_distance_adds_its_step_to_the_next() -> None:
    time, distance, altitude = a_run(300, lambda x: 0.10 * x)
    distance[40] = math.nan

    found = grade_factor(time, distance, altitude, descents="curve", window_m=20)

    assert found == pytest.approx(UP_010)


def test_standing_still_and_a_step_back_add_nothing() -> None:
    time, distance, altitude = a_run(300, lambda x: 0.10 * x)
    # A minute standing, the altitude drifting, then a step back of the distance.
    time = time[:50] + [time[49] + s for s in range(1, 61)] + [t + 60 for t in time[50:]]
    distance = distance[:50] + [distance[49]] * 59 + [distance[49] - 5] + distance[50:]
    altitude = altitude[:50] + [altitude[49] + s / 10 for s in range(60)] + altitude[50:]

    found = grade_factor(time, distance, altitude, descents="curve", window_m=20)

    assert found == pytest.approx(UP_010)


def test_no_factor_without_altitude_distance_or_a_window() -> None:
    time, distance, altitude = a_run(1000, lambda _: 10.0)

    assert grade_factor(time, distance, [math.nan] * len(time), descents="curve", window_m=50) is (
        None
    )
    assert grade_factor(time, [5.0] * len(time), altitude, descents="curve", window_m=50) is None
    assert grade_factor(time[:10], distance[:10], altitude[:10], descents="curve", window_m=50) is (
        None
    )
    assert grade_factor([], [], [], descents="curve", window_m=50) is None


# --- the ratio at each sample -----------------------------------------------------------------


def test_the_accepted_variant_is_the_curve_over_100_m() -> None:
    assert (DESCENTS, WINDOW_M) == ("curve", 100)


def test_each_sample_of_a_steady_climb_has_the_ratio_of_its_gradient() -> None:
    run = a_run(600, lambda x: 0.10 * x)

    ratios = cost_ratios(*run, descents="curve", window_m=100)

    assert ratios is not None
    assert len(ratios) == len(run[0])
    assert ratios == pytest.approx([UP_010] * len(ratios))


def test_a_sample_whose_ratio_cannot_be_told_has_1() -> None:
    time, distance, altitude = a_run(600, lambda x: 300.0 - 0.10 * x)
    altitude[10] = math.nan
    distance[20] = math.nan
    time[30] = math.nan

    ratios = cost_ratios(time, distance, altitude[:-5], descents="curve", window_m=100)

    assert ratios is not None
    assert len(ratios) == len(time)
    told = [k for k in range(len(time)) if k not in (10, 20, 30) and k < len(time) - 5]
    assert [ratios[k] for k in (10, 20, 30)] == [1.0, 1.0, 1.0]
    assert ratios[-5:] == [1.0] * 5
    assert [ratios[k] for k in told] == pytest.approx([DOWN_010] * len(told))


def test_no_ratios_where_there_is_no_factor() -> None:
    time, distance, altitude = a_run(80, lambda x: 0.10 * x)

    assert cost_ratios(time, distance, altitude, descents="curve", window_m=100) is None
    assert grade_factor(time, distance, altitude, descents="curve", window_m=100) is None
