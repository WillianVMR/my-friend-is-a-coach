"""Normalized power, load and the power curve of one ride (spec 8.2 and 8.5).

Expected values here are worked out from the definitions, by hand or with the
formula written out in the test. None comes from the code under test, and none
from a real ride.
"""

import math

import pytest

from app.athlete.power import (
    CURVE_DURATIONS,
    load,
    normalized_power,
    power_curve,
    sampled_once_a_second,
)

# --- normalized power -------------------------------------------------------------------


def test_steady_power_is_its_own_normalized_power() -> None:
    assert normalized_power([200.0] * 600) == pytest.approx(200.0)


def test_a_step_from_100_to_300_watts() -> None:
    # 30 samples at 100 W, then 30 at 300 W. The 30-sample average climbs in a
    # straight line from 100 to 300 over 31 windows: 100, 106.67, ... 300.
    averages = [100 + 200 * k / 30 for k in range(31)]
    expected = (sum(average**4 for average in averages) / 31) ** 0.25

    assert normalized_power([100.0] * 30 + [300.0] * 30) == pytest.approx(expected)
    # Hard efforts weigh more: well above the plain average of 200 W.
    assert expected == pytest.approx(223.07, abs=0.01)


def test_exactly_thirty_samples_are_one_window() -> None:
    # No shorter windows are made up for the first 29 seconds: with those, the
    # answer here would not be the plain average.
    assert normalized_power([0.0] * 15 + [200.0] * 15) == pytest.approx(100.0)


def test_fewer_than_thirty_samples_have_no_normalized_power() -> None:
    assert normalized_power([250.0] * 29) is None
    assert normalized_power([]) is None


def test_a_missing_sample_counts_as_no_power() -> None:
    assert normalized_power([300.0] * 29 + [math.nan]) == pytest.approx(290.0)


def test_normalized_power_never_drops_below_average_power() -> None:
    power = [float(50 + (17 * second) % 240) for second in range(900)]

    result = normalized_power(power)

    assert result is not None
    assert result >= sum(power) / len(power)


# --- load -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("moving_seconds", "watts", "ftp", "expected"),
    [
        (3600, 250.0, 250, 100.0),  # one hour at threshold scores 100
        (7200, 125.0, 250, 50.0),  # two hours at half of it: 2 x 0.5^2 x 100
        (1800, 300.0, 250, 72.0),  # half an hour at 120%: 0.5 x 1.2^2 x 100
        (3600, 200.0, 250, 64.0),
    ],
)
def test_load_is_hours_times_intensity_squared(
    moving_seconds: int, watts: float, ftp: int, expected: float
) -> None:
    assert load(moving_seconds, watts, ftp) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("moving_seconds", "watts", "ftp"),
    [(None, 200.0, 250), (3600, None, 250), (3600, 200.0, None), (3600, 200.0, 0)],
)
def test_no_load_without_a_duration_a_power_and_a_threshold(
    moving_seconds: int | None, watts: float | None, ftp: int | None
) -> None:
    assert load(moving_seconds, watts, ftp) is None


# --- power curve ----------------------------------------------------------------------------


def seconds(count: int) -> list[int]:
    return list(range(count))


def test_the_curve_holds_the_best_average_for_each_duration() -> None:
    # A minute at 100 W, ten seconds at 400 W, a minute at 100 W.
    curve = power_curve(seconds(130), [100.0] * 60 + [400.0] * 10 + [100.0] * 60)

    assert curve[5] == pytest.approx(400.0)
    assert curve[10] == pytest.approx(400.0)
    assert curve[20] == pytest.approx(250.0)  # the ten seconds and ten around them
    assert curve[60] == pytest.approx(150.0)  # 10 x 400 and 50 x 100
    assert curve[120] == pytest.approx(125.0)  # 10 x 400 and 110 x 100


def test_the_curve_stops_where_the_ride_does() -> None:
    curve = power_curve(seconds(100), [180.0] * 100)

    assert max(curve) == 90
    assert set(curve) == {duration for duration in CURVE_DURATIONS if duration <= 100}
    assert all(watts == pytest.approx(180.0) for watts in curve.values())


def test_a_pause_counts_as_no_power_in_the_curve() -> None:
    # A minute at 200 W, a minute stopped, a minute at 200 W. Unlike normalized
    # power, the curve runs on the clock: resting in the middle of an effort
    # is part of the effort.
    time = [*range(60), *range(120, 180)]
    curve = power_curve(time, [200.0] * 120)

    assert curve[60] == pytest.approx(200.0)  # a whole minute of riding fits
    assert curve[120] == pytest.approx(100.0)  # any two minutes hold the pause
    assert curve[180] == pytest.approx(200 * 120 / 180)
    # Three minutes on the clock, though only two were recorded.
    assert max(curve) == 180


def test_the_curve_counts_time_from_the_first_sample() -> None:
    late = power_curve([1000 + second for second in range(60)], [250.0] * 60)

    assert late == power_curve(seconds(60), [250.0] * 60)


def test_a_ride_shorter_than_five_seconds_has_no_curve() -> None:
    assert power_curve(seconds(4), [300.0] * 4) == {}
    assert power_curve([], []) == {}


def test_a_missing_sample_counts_as_no_power_in_the_curve() -> None:
    curve = power_curve(seconds(5), [300.0, 300.0, math.nan, 300.0, 300.0])

    assert curve[5] == pytest.approx(240.0)


def test_the_durations_run_from_five_seconds_to_four_hours() -> None:
    assert CURVE_DURATIONS[0] == 5
    assert CURVE_DURATIONS[-1] == 4 * 3600
    assert list(CURVE_DURATIONS) == sorted(set(CURVE_DURATIONS))
    assert len(CURVE_DURATIONS) == 38
    # The durations spec 8.8 compares with Intervals.icu.
    assert {5, 60, 300, 1200, 3600} <= set(CURVE_DURATIONS)


# --- one sample per second -------------------------------------------------------------------


def test_a_trainer_recording_with_a_pause_is_sampled_once_a_second() -> None:
    assert sampled_once_a_second([0, 1, 2, 3, 64, 65, 66]) is True


def test_a_watch_recording_at_uneven_steps_is_not() -> None:
    assert sampled_once_a_second([0, 3, 9, 10, 16, 21]) is False


def test_too_few_samples_to_tell() -> None:
    assert sampled_once_a_second([]) is False
    assert sampled_once_a_second([0]) is False
