"""The checks on a recording's streams (spec 7.4). Every recording here is made up."""

import math

from app.athlete.quality import (
    Flag,
    flags_of,
    gaps,
    heart_rate_dropouts,
    is_spike,
    jumps,
    power_spikes,
    without_spikes,
)

NAN = math.nan


def seconds(count: int, *, step: int = 1, start: int = 0) -> list[float]:
    """The time channel of `count` samples, `step` seconds apart."""
    return [float(start + index * step) for index in range(count)]


# --- jumps in time ----------------------------------------------------------------------------


def test_a_recording_once_a_second_has_no_jump() -> None:
    assert jumps(seconds(60)) == []


def test_a_step_of_more_than_ten_seconds_is_a_jump() -> None:
    # Samples at 0 to 4, then nothing until 15: the step after the fifth sample.
    assert jumps([*seconds(5), *seconds(5, start=15)]) == [4]


def test_a_step_of_ten_seconds_is_not_a_jump() -> None:
    assert jumps([*seconds(5), *seconds(5, start=14)]) == []


def test_a_recording_at_wide_steps_needs_a_wider_step_to_jump() -> None:
    # A watch that records every six seconds: 18 seconds is three of its steps.
    every_six = seconds(10, step=6)

    assert jumps([*every_six, 54 + 18.0]) == []
    assert jumps([*every_six, 54 + 19.0]) == [9]


def test_a_recording_of_one_sample_has_no_jump() -> None:
    assert jumps([0.0]) == []
    assert jumps([]) == []


# --- power spikes -----------------------------------------------------------------------------


def test_power_up_to_the_ceiling_is_no_spike() -> None:
    power = [200.0] * 5 + [2000.0] + [200.0] * 5

    assert power_spikes(seconds(11), power) == []
    assert without_spikes(power) == power


def test_a_sample_above_the_ceiling_is_a_spike_at_that_moment() -> None:
    power = [200.0] * 5 + [2001.0] + [200.0] * 5

    assert power_spikes(seconds(11), power) == [Flag("power_spike", 5.0, 5.0)]


def test_samples_above_the_ceiling_in_a_row_are_one_spike() -> None:
    power = [200.0, 5000.0, 65535.0, 3000.0, 200.0, 200.0, 2500.0, 200.0]

    assert power_spikes(seconds(8), power) == [
        Flag("power_spike", 1.0, 3.0),
        Flag("power_spike", 6.0, 6.0),
    ]


def test_a_spike_at_either_end_of_the_recording_is_found() -> None:
    assert power_spikes(seconds(3), [3000.0, 200.0, 3000.0]) == [
        Flag("power_spike", 0.0, 0.0),
        Flag("power_spike", 2.0, 2.0),
    ]


def test_a_sample_the_device_missed_is_no_spike() -> None:
    assert power_spikes(seconds(3), [200.0, NAN, 200.0]) == []


def test_power_without_its_spikes_counts_them_as_no_power_and_keeps_the_rest() -> None:
    power = [200.0, 5000.0, 250.0, NAN]

    spared = without_spikes(power)

    assert spared[:3] == [200.0, 0.0, 250.0]
    assert math.isnan(spared[3])


# --- heart-rate dropouts ----------------------------------------------------------------------


def test_a_steady_heart_rate_has_no_dropout() -> None:
    assert heart_rate_dropouts(seconds(60), [140.0] * 60) == []


def test_a_heart_rate_under_30_for_ten_seconds_is_a_dropout() -> None:
    heart_rate = [140.0] * 20 + [0.0] * 10 + [140.0] * 20

    assert heart_rate_dropouts(seconds(50), heart_rate) == [Flag("hr_dropout", 20.0, 29.0)]


def test_a_shorter_stretch_is_not_a_dropout() -> None:
    heart_rate = [140.0] * 20 + [0.0] * 9 + [140.0] * 20

    assert heart_rate_dropouts(seconds(49), heart_rate) == []


def test_a_missing_reading_counts_like_one_under_30() -> None:
    heart_rate = [140.0] * 5 + [NAN] * 6 + [12.0] * 6 + [140.0] * 5

    assert heart_rate_dropouts(seconds(22), heart_rate) == [Flag("hr_dropout", 5.0, 16.0)]


def test_a_reading_of_30_is_a_reading() -> None:
    heart_rate = [140.0] * 5 + [30.0] * 20 + [140.0] * 5

    assert heart_rate_dropouts(seconds(30), heart_rate) == []


def test_before_the_first_reading_and_after_the_last_nothing_dropped_out() -> None:
    # The strap is put on after the start and taken off before the end.
    heart_rate = [NAN] * 30 + [140.0] * 20 + [0.0] * 30

    assert heart_rate_dropouts(seconds(80), heart_rate) == []


def test_a_channel_without_a_single_reading_has_no_dropout() -> None:
    assert heart_rate_dropouts(seconds(30), [0.0] * 30) == []


def test_two_stretches_are_two_dropouts() -> None:
    heart_rate = [140.0] * 5 + [0.0] * 10 + [140.0] * 5 + [NAN] * 12 + [140.0] * 5

    assert heart_rate_dropouts(seconds(37), heart_rate) == [
        Flag("hr_dropout", 5.0, 14.0),
        Flag("hr_dropout", 20.0, 31.0),
    ]


def test_on_a_recording_at_wide_steps_a_dropout_is_measured_in_seconds_not_samples() -> None:
    time = seconds(20, step=2)

    assert heart_rate_dropouts(time, [140.0] * 5 + [0.0] * 4 + [140.0] * 11) == []
    assert heart_rate_dropouts(time, [140.0] * 5 + [0.0] * 5 + [140.0] * 10) == [
        Flag("hr_dropout", 10.0, 18.0)
    ]


def test_a_pause_inside_a_stretch_does_not_make_it_longer() -> None:
    # Three seconds without a reading, a pause of some minutes, three more.
    time = [*seconds(8), *seconds(8, start=300)]
    heart_rate = [140.0] * 5 + [0.0] * 6 + [140.0] * 5

    assert heart_rate_dropouts(time, heart_rate) == []


def test_ten_seconds_of_recording_around_a_pause_are_still_a_dropout() -> None:
    # Four seconds before the pause and six after it. The sample right before
    # the pause stands for no time: the next one is minutes away.
    time = [*seconds(10), *seconds(10, start=300)]
    heart_rate = [140.0] * 5 + [0.0] * 11 + [140.0] * 4

    assert heart_rate_dropouts(time, heart_rate) == [Flag("hr_dropout", 5.0, 305.0)]


# --- gaps -------------------------------------------------------------------------------------


def moving(count: int, *, start: float = 0.0, speed: float = 8.0) -> list[float]:
    """The distance channel of `count` samples a second apart, at `speed` metres a second."""
    return [start + index * speed for index in range(count)]


def test_a_pause_is_not_a_gap() -> None:
    # The clock jumps two minutes and the distance stands still.
    time = [*seconds(10), *seconds(10, start=130)]
    distance = [*moving(10), *moving(10, start=72.0)]

    assert gaps(time, distance) == []


def test_a_jump_across_which_the_distance_went_on_is_a_gap() -> None:
    # Two minutes without samples, and the athlete is a kilometre further.
    time = [*seconds(10), *seconds(10, start=130)]
    distance = [*moving(10), *moving(10, start=1072.0)]

    assert gaps(time, distance) == [Flag("gap", 9.0, 130.0)]


def test_rolling_to_a_stop_is_not_a_gap() -> None:
    time = [*seconds(10), *seconds(10, start=130)]
    distance = [*moving(10), *moving(10, start=72.0 + 19.9)]

    assert gaps(time, distance) == []


def test_twenty_metres_at_half_a_metre_a_second_is_a_gap() -> None:
    # Forty seconds without samples, twenty metres further: exactly both limits.
    time = [*seconds(10), *seconds(10, start=49)]
    distance = [*moving(10), *moving(10, start=72.0 + 20.0)]

    assert gaps(time, distance) == [Flag("gap", 9.0, 49.0)]


def test_a_little_distance_over_a_long_pause_is_not_a_gap() -> None:
    # Positions drift while a watch lies still: 25 m in over three minutes.
    time = [*seconds(10), *seconds(10, start=209)]
    distance = [*moving(10), *moving(10, start=72.0 + 25.0)]

    assert gaps(time, distance) == []


def test_a_step_that_is_no_jump_is_no_gap_however_far_it_went() -> None:
    time = [*seconds(10), *seconds(10, start=19)]
    distance = [*moving(10), *moving(10, start=500.0)]

    assert gaps(time, distance) == []


def test_without_a_distance_on_both_sides_a_jump_cannot_be_called_a_gap() -> None:
    time = [*seconds(10), *seconds(10, start=130)]
    lost_before = [*moving(9), NAN, *moving(10, start=1072.0)]
    lost_after = [*moving(10), NAN, *moving(9, start=1080.0)]

    assert gaps(time, lost_before) == []
    assert gaps(time, lost_after) == []


def test_a_spike_is_a_power_above_the_ceiling_and_never_a_missing_sample() -> None:
    assert [is_spike(sample) for sample in (0.0, 2000.0, 2001.0, NAN)] == [
        False,
        False,
        True,
        False,
    ]


# --- all of them ------------------------------------------------------------------------------


def test_every_check_runs_on_the_channels_there_are_in_the_order_of_the_recording() -> None:
    time = [*seconds(30), *seconds(30, start=150)]
    power = [200.0] * 59 + [4000.0]
    heart_rate = [140.0] * 5 + [0.0] * 12 + [140.0] * 43
    distance = [*moving(30), *moving(30, start=1232.0)]

    assert flags_of(time, power=power, heart_rate=heart_rate, distance=distance) == [
        Flag("hr_dropout", 5.0, 16.0),
        Flag("gap", 29.0, 150.0),
        Flag("power_spike", 179.0, 179.0),
    ]


def test_a_channel_that_is_not_there_is_not_checked() -> None:
    time = seconds(30)

    assert flags_of(time) == []
    assert flags_of(time, power=[200.0] * 29 + [4000.0]) == [Flag("power_spike", 29.0, 29.0)]
    assert flags_of([], power=[], heart_rate=[], distance=[]) == []
