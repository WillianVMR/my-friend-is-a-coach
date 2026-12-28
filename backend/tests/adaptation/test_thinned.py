"""One recording thinned for a chart, the rules of `app.adaptation.thinned`.

Every recording is made up and each expected number is worked out by hand from the
rules in the module's docstring. A recording sampled once a second has the time
channel 0, 1, 2, ...
"""

import math

import pytest

from app.adaptation.measured import on_seconds
from app.adaptation.thinned import POINTS, Thinned, ThinnedChannel, moments, thin

NAN = math.nan


# The clock (rules 1 and 2).


def test_the_moments_of_a_five_second_step_and_a_pause() -> None:
    # 0 stands for 0 to 4, 5 for 5 to 9; 10 is before a step of 100 s, a pause, and
    # stands for itself alone, as 110 (a step of 1 s) and 111 (the last) do.
    time = [0.0, 5.0, 10.0, 110.0, 111.0]
    assert moments(time) == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 110, 111]
    assert len(moments(time)) == sum(on_seconds(time)) == 13


def test_a_step_of_ten_seconds_is_filled_and_one_of_eleven_is_a_pause() -> None:
    assert moments([0.0, 10.0]) == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert moments([0.0, 11.0]) == [0, 11]


# The points (rules 3 to 5).


def test_a_short_recording_is_drawn_second_by_second() -> None:
    thinned = thin([0.0, 1.0, 2.0], {"watts": [100.0, 150.0, 130.0]})
    assert thinned == Thinned(
        point_seconds=1,
        seconds=(0, 1, 2),
        channels={
            "watts": ThinnedChannel(
                mean=(100, 150, 130), highest=(100, 150, 130), last=(100, 150, 130)
            )
        },
    )


def test_six_hundred_seconds_are_points_of_one_second() -> None:
    time = [float(second) for second in range(600)]
    thinned = thin(time, {"watts": time})
    assert thinned.point_seconds == 1
    assert thinned.seconds == tuple(range(600))
    assert thinned.channels["watts"].mean == tuple(time)


def test_one_second_more_makes_points_of_two() -> None:
    # ceil(601 / 600) = 2 seconds a point, ceil(601 / 2) = 301 points. The channel is
    # the second itself: point j holds 2j and 2j + 1, the last one 600 alone.
    time = [float(second) for second in range(601)]
    thinned = thin(time, {"watts": time})
    watts = thinned.channels["watts"]
    assert thinned.point_seconds == 2
    assert thinned.seconds == tuple(range(0, 601, 2))
    assert len(thinned.seconds) == 301
    assert (watts.mean[0], watts.highest[0], watts.last[0]) == (0.5, 1, 1)
    assert (watts.mean[299], watts.highest[299], watts.last[299]) == (598.5, 599, 599)
    assert (watts.mean[300], watts.highest[300], watts.last[300]) == (600, 600, 600)


@pytest.mark.parametrize(
    ("seconds", "point_seconds", "count"), [(3_600, 6, 600), (18_000, 30, 600), (3_601, 7, 515)]
)
def test_the_length_of_a_point(seconds: int, point_seconds: int, count: int) -> None:
    # 3600 / 600 = 6; 18000 / 600 = 30; ceil(3601 / 600) = 7 and ceil(3601 / 7) = 515.
    time = [float(second) for second in range(seconds)]
    thinned = thin(time, {})
    assert thinned.point_seconds == point_seconds
    assert len(thinned.seconds) == count
    assert thinned.seconds[-1] == (count - 1) * point_seconds


def test_the_number_of_points_can_be_asked() -> None:
    # Five seconds in at most two points: ceil(5 / 2) = 3 seconds a point.
    # 10, 20, 60 make 90 / 3 = 30; 40, 20 make 60 / 2 = 30.
    thinned = thin([0.0, 1.0, 2.0, 3.0, 4.0], {"watts": [10.0, 20.0, 60.0, 40.0, 20.0]}, points=2)
    assert thinned.point_seconds == 3
    assert thinned.seconds == (0, 3)
    assert thinned.channels["watts"] == ThinnedChannel(
        mean=(30, 30), highest=(60, 40), last=(60, 20)
    )


def test_a_sample_every_five_seconds_fills_its_five_seconds() -> None:
    # The last sample stands for one second: 5 + 5 + 1 = 11 points.
    thinned = thin([0.0, 5.0, 10.0], {"heartrate": [120.0, 130.0, 140.0]})
    expected = (120.0,) * 5 + (130.0,) * 5 + (140.0,)
    assert thinned.point_seconds == 1
    assert thinned.seconds == tuple(range(11))
    assert thinned.channels["heartrate"] == ThinnedChannel(expected, expected, expected)


def test_a_mean_is_over_seconds_and_not_over_samples() -> None:
    # One point of 6 s: 100 for five seconds and 160 for one, (500 + 160) / 6 = 110.
    thinned = thin([0.0, 5.0], {"watts": [100.0, 160.0]}, points=1)
    assert thinned.channels["watts"] == ThinnedChannel(mean=(110,), highest=(160,), last=(160,))


def test_a_pause_is_empty_points_and_the_clock_keeps_counting() -> None:
    # 2 to 302 is a step of 300 s: the points of 3 to 301, 299 of them, hold nothing.
    thinned = thin(
        [0.0, 1.0, 2.0, 302.0, 303.0],
        {"watts": [100.0, 110.0, 120.0, 200.0, 210.0], "heartrate": [90.0, 91.0, 92.0, 80.0, 81.0]},
    )
    assert thinned.point_seconds == 1
    assert thinned.seconds == tuple(range(304))
    watts = (100.0, 110.0, 120.0, *(None,) * 299, 200.0, 210.0)
    beats = (90.0, 91.0, 92.0, *(None,) * 299, 80.0, 81.0)
    assert thinned.channels["watts"] == ThinnedChannel(watts, watts, watts)
    assert thinned.channels["heartrate"] == ThinnedChannel(beats, beats, beats)


def test_a_missing_sample_is_left_out_and_all_missing_is_none() -> None:
    # Two points of 3 s: (100 + 200) / 2 = 150 over the two readings; then no reading.
    thinned = thin(
        [0.0, 1.0, 2.0, 3.0, 4.0, 5.0], {"watts": [100.0, NAN, 200.0, NAN, NAN, NAN]}, points=2
    )
    assert thinned.channels["watts"] == ThinnedChannel(
        mean=(150, None), highest=(200, None), last=(200, None)
    )


def test_a_reading_of_zero_is_a_reading() -> None:
    thinned = thin([0.0, 1.0], {"watts": [0.0, 0.0]}, points=1)
    assert thinned.channels["watts"] == ThinnedChannel(mean=(0,), highest=(0,), last=(0,))


def test_readings_below_zero_are_kept_as_they_are() -> None:
    # An altitude below the sea: (-5 - 3) / 2 = -4.
    thinned = thin([0.0, 1.0], {"altitude": [-5.0, -3.0]}, points=1)
    assert thinned.channels["altitude"] == ThinnedChannel(mean=(-4,), highest=(-3,), last=(-3,))


def test_the_last_reading_of_a_point_that_ends_with_a_missing_one() -> None:
    thinned = thin([0.0, 1.0, 2.0], {"distance": [3.0, 6.0, NAN]}, points=1)
    assert thinned.channels["distance"] == ThinnedChannel(mean=(4.5,), highest=(6,), last=(6,))


def test_a_spike_of_one_second_shows_in_the_highest() -> None:
    # Two hours are points of 7200 / 600 = 12 s. Second 3605 is in point 300 (3600 to
    # 3611): (11 * 200 + 1400) / 12 = 3600 / 12 = 300.
    time = [float(second) for second in range(7_200)]
    watts = [200.0] * 7_200
    watts[3_605] = 1_400.0
    thinned = thin(time, {"watts": watts})
    channel = thinned.channels["watts"]
    assert thinned.point_seconds == 12
    assert thinned.seconds[300] == 3_600
    assert (channel.mean[300], channel.highest[300], channel.last[300]) == (300, 1_400, 200)
    assert set(channel.highest) == {200, 1_400}
    assert channel.highest.count(1_400) == 1


def test_the_channels_keep_their_order() -> None:
    thinned = thin([0.0], {"watts": [1.0], "altitude": [2.0], "heartrate": [3.0]})
    assert list(thinned.channels) == ["watts", "altitude", "heartrate"]


# The edges (rules 4, 7 and 8).


def test_an_empty_recording_has_no_points() -> None:
    assert thin([], {"watts": []}) == Thinned(
        point_seconds=1, seconds=(), channels={"watts": ThinnedChannel((), (), ())}
    )
    assert moments([]) == []


def test_a_recording_of_one_sample_is_one_point() -> None:
    assert thin([0.0], {"watts": [150.0]}) == Thinned(
        point_seconds=1,
        seconds=(0,),
        channels={"watts": ThinnedChannel((150,), (150,), (150,))},
    )


def test_a_channel_of_another_length_is_refused() -> None:
    with pytest.raises(ValueError, match="as long as its time channel"):
        thin([0.0, 1.0], {"watts": [100.0, 100.0], "heartrate": [120.0]})


@pytest.mark.parametrize("points", [0, -1])
def test_fewer_points_than_one_are_refused(points: int) -> None:
    with pytest.raises(ValueError, match="at least one point"):
        thin([0.0], {"watts": [100.0]}, points=points)


def test_a_broken_time_channel_does_not_raise() -> None:
    # -5 to 2 is a step of 7 s, so the first sample stands for -5 to 1: only its 0 and 1
    # are on the clock. Every other step is no number, no time or backwards, so each
    # sample after it stands for one second at its own moment, NaN and infinity in no
    # point. At 0 are 900 and then 100, a mean of 500; at 2 are 10 and then 20, 15.
    thinned = thin(
        [-5.0, 2.0, NAN, 3.0, 2.0, math.inf, 0.0],
        {"watts": [900.0, 10.0, 700.0, 40.0, 20.0, 700.0, 100.0]},
    )
    assert thinned == Thinned(
        point_seconds=1,
        seconds=(0, 1, 2, 3),
        channels={
            "watts": ThinnedChannel(
                mean=(500, 900, 15, 40), highest=(900, 900, 20, 40), last=(100, 900, 20, 40)
            )
        },
    )


def test_the_last_reading_is_by_the_clock_when_time_goes_backwards() -> None:
    # One point of 4 s holds 3 and then 0: the greatest moment is 3's.
    thinned = thin([3.0, 0.0], {"watts": [40.0, 10.0]}, points=1)
    assert thinned.channels["watts"] == ThinnedChannel(mean=(25,), highest=(40,), last=(40,))


def test_a_recording_with_no_moment_on_the_clock_has_no_points() -> None:
    assert thin([NAN, -3.0], {"watts": [1.0, 2.0]}) == Thinned(
        point_seconds=1, seconds=(), channels={"watts": ThinnedChannel((), (), ())}
    )


def test_a_chart_has_at_most_six_hundred_points() -> None:
    assert POINTS == 600
