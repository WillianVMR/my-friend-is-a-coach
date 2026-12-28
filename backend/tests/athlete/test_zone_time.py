"""The time at each power and at each speed. Every recording is made up.

A sample stands for the time to the next one, at most 10 s, and the last for none. A
window's average is that of the usable samples of the last seconds of the clock, never
from before a pause. The expected seconds are worked out by hand from that.
"""

import math

import pytest

from app.athlete.heart import time_at_heart_rate
from app.athlete.quality import POWER_CEILING_WATTS
from app.athlete.zone_time import SPEED_CEILING, SPEED_STEP, time_at_power, time_at_speed

NAN = math.nan


def at(seconds: dict[int, float]) -> list[float]:
    """The list with these seconds at these items and 0 at the others, up to the highest."""
    return [seconds.get(item, 0.0) for item in range(max(seconds) + 1)]


def clock(count: int) -> list[float]:
    """The time channel of `count` samples, one a second."""
    return [float(second) for second in range(count)]


# --- power as recorded -------------------------------------------------------------------------


def test_one_sample_a_second_counts_a_second_each_and_the_last_none() -> None:
    power = [100.0, 200.0, 200.0, 300.0]

    assert time_at_power(clock(4), power, None, window_seconds=None) == at({100: 1.0, 200: 2.0})


def test_uneven_steps_count_the_time_to_the_next_sample() -> None:
    # Steps of 4, 6 and 3 s.
    times = [0.0, 4.0, 10.0, 13.0]
    power = [100.0, 200.0, 100.0, 500.0]

    assert time_at_power(times, power, None, window_seconds=None) == at({100: 7.0, 200: 6.0})


def test_a_pause_counts_its_first_ten_seconds() -> None:
    times = [0.0, 1.0, 61.0, 62.0]
    power = [100.0, 200.0, 300.0, 300.0]

    assert time_at_power(times, power, None, window_seconds=None) == at(
        {100: 1.0, 200: 10.0, 300: 1.0}
    )


@pytest.mark.parametrize("sample", [NAN, math.inf, -1.0, POWER_CEILING_WATTS + 1])
def test_a_sample_that_is_no_power_is_in_no_item_as_recorded(sample: float) -> None:
    # Its second is not read as a second at 0 W either.
    power = [100.0, sample, 200.0, 200.0]

    assert time_at_power(clock(4), power, None, window_seconds=None) == at({100: 1.0, 200: 1.0})


def test_a_power_at_the_ceiling_is_no_spike() -> None:
    power = [POWER_CEILING_WATTS] * 2

    assert time_at_power(clock(2), power, None, window_seconds=None) == at({2000: 1.0})


def test_coasting_is_time_at_0_watts_as_recorded() -> None:
    power = [200.0, 0.0, 0.0, 0.0]

    assert time_at_power(clock(4), power, None, window_seconds=None) == at({0: 2.0, 200: 1.0})


def test_a_power_on_a_half_goes_up() -> None:
    power = [150.5, 150.4, 150.0]

    assert time_at_power(clock(3), power, None, window_seconds=None) == at({150: 1.0, 151: 1.0})


# --- power over a window -----------------------------------------------------------------------


def test_thirty_seconds_at_one_sample_a_second_are_the_thirty_samples_ending_at_it() -> None:
    # 30 s at 0 W, then 300 W: k samples after the change the average is 10 x k watts, and
    # from the 30th on it holds no sample from before the change.
    power = [0.0] * 30 + [300.0] * 33

    expected = {0: 30.0} | {10 * k: 1.0 for k in range(1, 30)} | {300: 3.0}
    assert time_at_power(clock(63), power, None, window_seconds=30.0) == at(expected)


def test_a_window_is_of_the_clock_not_of_samples() -> None:
    # Over 10 s, the start left out and the end in:
    #   0 s: 100                      -> 100, for 4 s
    #   4 s: 100, 200                 -> 150, for 6 s
    #  10 s: 200, 300 (0 s is out)    -> 250, for 3 s
    #  13 s: 200, 300, 400            -> 300, for 1 s
    times = [0.0, 4.0, 10.0, 13.0, 14.0]
    power = [100.0, 200.0, 300.0, 400.0, 500.0]

    assert time_at_power(times, power, None, window_seconds=10.0) == at(
        {100: 4.0, 150: 6.0, 250: 3.0, 300: 1.0}
    )


def test_a_window_starts_anew_after_a_pause() -> None:
    # A pause of 60 s, whose first 10 s count at the power before it. The window is long
    # enough to reach over it, and does not: at 62 s it holds 300 alone, at 63 s 300 and 200.
    times = [0.0, 1.0, 2.0, 62.0, 63.0, 64.0]
    power = [100.0, 100.0, 100.0, 300.0, 200.0, 200.0]

    assert time_at_power(times, power, None, window_seconds=120.0) == at(
        {100: 12.0, 300: 1.0, 250: 1.0}
    )


def test_a_step_of_ten_seconds_is_no_pause() -> None:
    times = [0.0, 10.0, 20.0]
    power = [100.0, 200.0, 200.0]

    assert time_at_power(times, power, None, window_seconds=30.0) == at({100: 10.0, 150: 10.0})


def test_a_window_starts_anew_when_the_clock_steps_back() -> None:
    # The sample before the step back stands for no time, and is in no later average.
    times = [0.0, 1.0, 2.0, 1.0, 2.0, 3.0]
    power = [100.0, 100.0, 100.0, 300.0, 300.0, 300.0]

    assert time_at_power(times, power, None, window_seconds=30.0) == at({100: 2.0, 300: 2.0})


def test_a_stop_counts_nothing_and_its_samples_are_in_the_average() -> None:
    # The distance stands still at 2 and 3 s. At 4 s the average is of 200, 200, 0, 0, 200.
    distance = [0.0, 5.0, 5.0, 5.0, 10.0, 15.0]
    power = [200.0, 200.0, 0.0, 0.0, 200.0, 200.0]

    assert time_at_power(clock(6), power, distance, window_seconds=30.0) == at({200: 2.0, 120: 1.0})
    assert time_at_power(clock(6), power, distance, window_seconds=None) == at({200: 3.0})


@pytest.mark.parametrize("sample", [NAN, math.inf, -1.0, POWER_CEILING_WATTS + 1])
def test_a_sample_that_is_no_power_is_left_out_of_the_average(sample: float) -> None:
    # Its own second is at the average of the others, 100; were it a 0 the average would be
    # 50 there and 100 after, not 150.
    power = [100.0, sample, 200.0, 200.0]

    assert time_at_power(clock(4), power, None, window_seconds=30.0) == at({100: 2.0, 150: 1.0})


def test_coasting_is_in_the_average() -> None:
    # 200, then 200 / 2, then 200 / 3 = 66.7.
    power = [200.0, 0.0, 0.0, 0.0]

    assert time_at_power(clock(4), power, None, window_seconds=30.0) == at(
        {200: 1.0, 100: 1.0, 67: 1.0}
    )


def test_a_sample_whose_window_holds_no_power_is_in_no_item() -> None:
    # Over 2 s: the second sample still has the first; the third and the fourth have none.
    power = [100.0, NAN, NAN, NAN, 200.0, 200.0]

    assert time_at_power(clock(6), power, None, window_seconds=2.0) == at({100: 2.0, 200: 1.0})


def test_an_average_on_a_half_goes_up() -> None:
    power = [100.0, 101.0, 0.0]

    assert time_at_power(clock(3), power, None, window_seconds=30.0) == at({100: 1.0, 101: 1.0})


def test_a_sample_without_a_time_is_in_no_average() -> None:
    # The first sample stands for the 2 s to the next one with a time.
    times = [0.0, NAN, 2.0, 3.0]
    power = [100.0, 900.0, 200.0, 200.0]

    assert time_at_power(times, power, None, window_seconds=30.0) == at({100: 2.0, 150: 1.0})


@pytest.mark.parametrize("window", [0.0, -1.0, NAN])
def test_a_window_of_no_length_is_refused(window: float) -> None:
    with pytest.raises(ValueError, match="window"):
        time_at_power(clock(2), [100.0, 100.0], None, window_seconds=window)


# --- speed -------------------------------------------------------------------------------------


def test_a_speed_is_put_at_its_nearest_hundredth() -> None:
    # 2.504 is nearest 2.50; 0.125 is 12.5 steps exactly, and goes up.
    speed = [3.0, 2.504, 0.125, 0.0, 3.0]

    assert SPEED_STEP == 0.01
    assert time_at_speed(clock(5), speed, None, ratios=None, window_seconds=None) == at(
        {300: 1.0, 250: 1.0, 13: 1.0, 0: 1.0}
    )


def test_a_speed_is_averaged_over_a_window() -> None:
    speed = [2.0, 3.0, 4.0, 4.0]

    assert time_at_speed(clock(4), speed, None, ratios=None, window_seconds=2.0) == at(
        {200: 1.0, 250: 1.0, 350: 1.0}
    )


def test_a_hill_multiplies_each_speed_before_the_average() -> None:
    # A made-up hill: flat, then a climb of cost 1.5, then a descent of cost 0.5. The speeds
    # on the flat are 3.0, 3.0 and 2.0; their averages 3.0, 3.0 and 8 / 3 = 2.67. The
    # average of the speeds as recorded, 3.0, 2.5 and 3.0, would give other items.
    speed = [3.0, 2.0, 4.0, 4.0]
    ratios = [1.0, 1.5, 0.5, 0.5]

    assert time_at_speed(clock(4), speed, None, ratios=ratios, window_seconds=None) == at(
        {300: 2.0, 200: 1.0}
    )
    assert time_at_speed(clock(4), speed, None, ratios=ratios, window_seconds=30.0) == at(
        {300: 2.0, 267: 1.0}
    )


def test_a_ratio_past_the_end_is_one() -> None:
    speed = [3.0, 3.0, 3.0]

    assert time_at_speed(clock(3), speed, None, ratios=[1.5], window_seconds=None) == at(
        {450: 1.0, 300: 1.0}
    )


@pytest.mark.parametrize("sample", [NAN, math.inf, -0.1, SPEED_CEILING + 0.01])
def test_a_sample_that_is_no_speed_is_left_out(sample: float) -> None:
    speed = [2.0, sample, 4.0, 4.0]

    assert time_at_speed(clock(4), speed, None, ratios=None, window_seconds=None) == at(
        {200: 1.0, 400: 1.0}
    )
    assert time_at_speed(clock(4), speed, None, ratios=None, window_seconds=30.0) == at(
        {200: 2.0, 300: 1.0}
    )


def test_the_ceiling_is_asked_of_the_speed_on_the_flat() -> None:
    # The ceiling itself is a speed. 8 x 2 is above it and out; 15 x 0.5 is under it and in.
    speed = [SPEED_CEILING, 8.0, 15.0, 3.0]
    ratios = [1.0, 2.0, 0.5, 1.0]

    assert time_at_speed(clock(4), speed, None, ratios=ratios, window_seconds=None) == at(
        {1250: 1.0, 750: 1.0}
    )


def test_a_stop_counts_nothing_at_a_speed() -> None:
    distance = [0.0, 3.0, 3.0, 6.0]
    speed = [3.0, 3.0, 0.0, 3.0]

    assert time_at_speed(clock(4), speed, distance, ratios=None, window_seconds=None) == at(
        {300: 2.0}
    )


# --- both --------------------------------------------------------------------------------------


@pytest.mark.parametrize("window", [None, 30.0])
def test_channels_are_read_to_the_shorter_of_time_and_value(window: float | None) -> None:
    # Of two samples the second is the last. A distance past its end did not move.
    assert time_at_power(clock(4), [100.0, 100.0], None, window_seconds=window) == at({100: 1.0})
    assert time_at_power(clock(2), [100.0] * 4, None, window_seconds=window) == at({100: 1.0})
    assert time_at_power(clock(4), [100.0] * 4, [0.0, 5.0], window_seconds=window) == at({100: 2.0})
    assert time_at_speed(clock(4), [3.0, 3.0], None, ratios=None, window_seconds=window) == at(
        {300: 1.0}
    )


@pytest.mark.parametrize("window", [None, 30.0])
def test_nothing_that_counts_is_an_empty_list(window: float | None) -> None:
    assert time_at_power([], [], None, window_seconds=window) == []
    assert time_at_power([0.0], [100.0], None, window_seconds=window) == []
    assert time_at_power(clock(3), [NAN] * 3, None, window_seconds=window) == []
    assert time_at_speed([], [], None, ratios=None, window_seconds=window) == []
    assert time_at_speed([], [], None, ratios=[], window_seconds=window) == []


def test_the_same_seconds_count_as_at_a_heart_rate() -> None:
    # Uneven steps, a pause, a stop and a missing time.
    times = [0.0, 3.0, 4.0, NAN, 70.0, 71.0, 75.0, 76.0]
    distance = [0.0, 9.0, 12.0, 13.0, 15.0, 15.0, 20.0, 22.0]
    values = [140.0] * 8

    beats = time_at_heart_rate(times, values, distance)
    # 3 + 1 + 10 (the pause) + 1 + 0 (the stop) + 1
    assert beats == at({140: 16.0})
    assert time_at_power(times, values, distance, window_seconds=None) == beats
    assert time_at_power(times, values, distance, window_seconds=30.0) == beats
