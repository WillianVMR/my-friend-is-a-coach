"""What a chart of one recording is given (`app.api.recording.drawn`), rules 2 and 4 to 8 of
its module.

Every recording is made up and each expected number is worked out by hand. One of a few
seconds is thinned to one point a second, so a point's mean and highest are the sample; one
of 1,200 seconds has points of 2 seconds.
"""

import math
from collections.abc import Sequence

import pytest

from app.api.matched import touches
from app.api.recording import CHANNELS_DRAWN, HeartRateDrawn, PaceDrawn, PowerDrawn, drawn
from app.ingestion.streams import CHANNELS

NAN = math.nan


def seconds(count: int) -> list[float]:
    return [float(one) for one in range(count)]


def test_the_channels_read_are_stored_ones() -> None:
    assert set(CHANNELS_DRAWN) <= set(CHANNELS.values())


def test_a_trainer_ride() -> None:
    found = drawn(
        {
            "time": seconds(4),
            # A half goes up: 200.5 is 201.
            "power": [200.5, 210.0, 0.0, NAN],
            "heart_rate": [120.0, 121.4, 122.5, 123.0],
            "speed": [8.0, 8.0, 8.0, 8.0],
            "distance": [0.0, 8.0, 16.4, 24.0],
            "altitude": [10.0, 10.0, 10.0, 10.0],
        },
        sport="bike",
        measured_power=True,
        indoor=True,
    )

    assert found is not None
    assert (found.state, found.sentence, found.flags) == ("drawn", None, [])
    assert (found.point_seconds, found.seconds) == (1, [0, 1, 2, 3])
    assert found.power == PowerDrawn(
        mean=[201, 210, 0, None], highest=[201, 210, 0, None], axis_highest=210
    )
    assert found.heart_rate == HeartRateDrawn(
        mean=[120, 121, 123, 123], highest=[120, 121, 123, 123]
    )
    # A ride has no pace, and one indoors no altitude.
    assert found.pace is None
    assert found.altitude is None
    assert found.distance_m == [0, 8, 16, 24]


def test_a_point_of_two_seconds_is_rounded_after_its_mean() -> None:
    # 1,200 seconds in at most 600 points: two seconds each. Every pair is 100.4 and
    # 101.4 W, whose mean, 100.9, is 101 (rounded first, 100 and 101 would give 100.5),
    # and whose highest is 101. The altitude's pairs are 50 and 53: 51.5, which is 52.
    # The distance grows by 5 m a second: point j ends at (2j + 1) * 5.
    found = drawn(
        {
            "time": seconds(1200),
            "power": [100.4, 101.4] * 600,
            "altitude": [50.0, 53.0] * 600,
            "distance": [5.0 * one for one in range(1200)],
        },
        sport="bike",
        measured_power=True,
        indoor=False,
    )

    assert found is not None
    assert found.point_seconds == 2
    assert len(found.seconds) == 600
    assert found.seconds[:3] == [0, 2, 4]
    assert found.power == PowerDrawn(mean=[101] * 600, highest=[101] * 600, axis_highest=101)
    assert found.altitude == [52] * 600
    assert found.distance_m is not None
    assert (found.distance_m[0], found.distance_m[599]) == (5, 5995)


@pytest.mark.parametrize("indoor", [False, None])
def test_an_outdoor_ride_has_its_altitude(indoor: bool | None) -> None:
    found = drawn(
        {"time": seconds(3), "power": [150.0] * 3, "altitude": [700.2, 700.6, -1.5]},
        sport="bike",
        measured_power=True,
        indoor=indoor,
    )

    assert found is not None
    # A half goes up, towards the larger number: -1.5 is -1.
    assert found.altitude == [700, 701, -1]


@pytest.mark.parametrize("measured_power", [False, None])
def test_power_that_was_not_measured_is_not_drawn(measured_power: bool | None) -> None:
    found = drawn(
        {"time": seconds(2), "power": [150.0, 160.0], "heart_rate": [130.0, 131.0]},
        sport="bike",
        measured_power=measured_power,
        indoor=False,
    )

    assert found is not None
    assert found.power is None
    assert found.heart_rate is not None


def test_a_spike_is_drawn_and_the_axis_ends_under_it() -> None:
    found = drawn(
        {"time": seconds(4), "power": [250.0, 2000.4, 1999.6, 260.0]},
        sport="bike",
        measured_power=True,
        indoor=None,
    )

    assert found is not None
    # 2,000.4 W is above the ceiling of 2,000, and 1,999.6 the highest under it.
    assert found.power == PowerDrawn(
        mean=[250, 2000, 2000, 260], highest=[250, 2000, 2000, 260], axis_highest=2000
    )


def test_a_sample_at_the_ceiling_ends_the_axis_and_one_far_above_does_not() -> None:
    at_it = drawn(
        {"time": seconds(3), "power": [250.0, 2000.0, 65000.0]},
        sport="bike",
        measured_power=True,
        indoor=None,
    )
    above_alone = drawn(
        {"time": seconds(1), "power": [2400.0]}, sport="bike", measured_power=True, indoor=None
    )

    assert at_it is not None
    assert at_it.power == PowerDrawn(
        mean=[250, 2000, 65000], highest=[250, 2000, 65000], axis_highest=2000
    )
    assert above_alone is not None
    assert above_alone.power == PowerDrawn(mean=[2400], highest=[2400], axis_highest=None)


def test_a_run() -> None:
    found = drawn(
        {
            "time": seconds(5),
            "speed": [4.0, 0.0, 3.0, 2.0, NAN],
            "power": [300.0] * 5,
        },
        sport="run",
        measured_power=True,
        indoor=False,
    )

    assert found is not None
    # 1000/4 = 250; standing has no pace; 1000/3 = 333.3; 1000/2 = 500; no reading. The
    # readings above 0 are 4, 3 and 2, whose mean is 3 m/s: one and a half times its
    # pace is 1,500 / 3 = 500.
    assert found.pace == PaceDrawn(
        mean=[250, None, 333, 500, None], fastest=[250, None, 333, 500, None], axis_slowest=500
    )
    # A running power is not drawn.
    assert found.power is None


def test_a_runs_point_has_the_pace_of_its_mean_speed_and_of_its_highest() -> None:
    # Points of 2 seconds at 2 and 3 m/s: the mean is 2.5 m/s, 400 s/km (the mean of the two
    # paces, 500 and 333, would be 417), and the fastest 3 m/s, 333. The last point is
    # standing for one of its two seconds: 1 m/s and 2 m/s.
    # The readings above 0: 599 pairs of 2 and 3, and one 2: 2,997 / 1,199 = 2.49958 m/s,
    # and 1,500 / 2.49958 = 600.1.
    found = drawn(
        {"time": seconds(1200), "speed": [*([2.0, 3.0] * 599), 0.0, 2.0]},
        sport="run",
        measured_power=None,
        indoor=False,
    )

    assert found is not None
    assert found.pace == PaceDrawn(
        mean=[*([400] * 599), 1000], fastest=[*([333] * 599), 500], axis_slowest=600
    )


def test_a_samples_seconds_weigh_in_the_slow_end_of_the_axis() -> None:
    # 0 stands for the 4 seconds to the next sample at 2 m/s, the last for one at 4 m/s:
    # (4 * 2 + 4) / 5 = 2.4 m/s, and 1,500 / 2.4 = 625.
    found = drawn(
        {"time": [0.0, 4.0], "speed": [2.0, 4.0]}, sport="run", measured_power=None, indoor=False
    )

    assert found is not None
    assert found.pace == PaceDrawn(
        mean=[500, 500, 500, 500, 250], fastest=[500, 500, 500, 500, 250], axis_slowest=625
    )


@pytest.mark.parametrize("indoor", [False, None])
def test_a_swim_has_its_heart_rate_alone(indoor: bool | None) -> None:
    found = drawn(
        {
            "time": seconds(2),
            "heart_rate": [130.0, 131.0],
            "speed": [1.2, 1.2],
            "altitude": [5.0, 5.0],
            "power": [100.0, 100.0],
        },
        sport="swim",
        measured_power=True,
        indoor=indoor,
    )

    assert found is not None
    assert found.heart_rate == HeartRateDrawn(mean=[130, 131], highest=[130, 131])
    assert (found.power, found.pace, found.altitude, found.distance_m) == (None,) * 4


def test_another_sport_has_its_heart_rate_and_altitude() -> None:
    found = drawn(
        {
            "time": seconds(1),
            "heart_rate": [99.0],
            "speed": [1.2],
            "altitude": [5.0],
            "power": [100.0],
        },
        sport="other",
        measured_power=True,
        indoor=None,
    )

    assert found is not None
    assert found.heart_rate is not None
    assert found.altitude == [5]
    assert (found.power, found.pace) == (None, None)


def test_a_heart_rate_under_the_floor_or_missing_is_no_reading() -> None:
    found = drawn(
        {"time": seconds(4), "heart_rate": [29.9, 30.0, NAN, 0.0]},
        sport="run",
        measured_power=None,
        indoor=None,
    )

    assert found is not None
    assert found.heart_rate == HeartRateDrawn(
        mean=[None, 30, None, None], highest=[None, 30, None, None]
    )


def test_a_heart_rate_under_the_floor_does_not_lower_its_points_mean() -> None:
    # Points of 2 seconds, one of each with no contact: the mean is the other's.
    found = drawn(
        {"time": seconds(1200), "heart_rate": [0.0, 140.0] * 600},
        sport="run",
        measured_power=None,
        indoor=None,
    )

    assert found is not None
    assert found.heart_rate == HeartRateDrawn(mean=[140] * 600, highest=[140] * 600)


def test_a_channel_with_no_reading_is_not_drawn() -> None:
    found = drawn(
        {
            "time": seconds(2),
            "heart_rate": [130.0, 131.0],
            "speed": [0.0, 0.0],
            "altitude": [NAN, NAN],
            "distance": [NAN, NAN],
        },
        sport="run",
        measured_power=None,
        indoor=None,
    )
    ride = drawn(
        {"time": seconds(1), "power": [NAN], "heart_rate": [130.0]},
        sport="bike",
        measured_power=True,
        indoor=None,
    )

    assert found is not None
    assert (found.pace, found.altitude, found.distance_m) == (None, None, None)
    assert ride is not None
    assert ride.power is None


def test_a_channel_of_another_length_is_left_out() -> None:
    found = drawn(
        {"time": seconds(3), "heart_rate": [130.0] * 3, "power": [200.0] * 2},
        sport="bike",
        measured_power=True,
        indoor=None,
    )

    assert found is not None
    assert found.power is None
    assert found.heart_rate is not None


def test_a_pause_is_empty_in_every_part_and_the_clock_goes_on() -> None:
    # The step of 12 s, over the 10 of a pause, stands for one second: seconds 2 to 12
    # hold nothing.
    found = drawn(
        {
            "time": [0.0, 1.0, 13.0],
            "power": [200.0, 201.0, 202.0],
            "heart_rate": [130.0, 131.0, 132.0],
            "altitude": [10.0, 11.0, 12.0],
            "distance": [0.0, 8.0, 16.0],
        },
        sport="bike",
        measured_power=True,
        indoor=False,
    )
    run = drawn(
        {"time": [0.0, 1.0, 13.0], "speed": [4.0, 4.0, 4.0]},
        sport="run",
        measured_power=None,
        indoor=False,
    )

    assert found is not None
    pause = [None] * 11
    assert found.seconds == list(range(14))
    assert found.power is not None
    assert found.power.mean == found.power.highest == [200, 201, *pause, 202]
    assert found.heart_rate is not None
    assert found.heart_rate.mean == found.heart_rate.highest == [130, 131, *pause, 132]
    assert found.altitude == [10, 11, *pause, 12]
    assert found.distance_m == [0, 8, *pause, 16]
    assert run is not None
    assert run.pace is not None
    assert run.pace.mean == run.pace.fastest == [250, 250, *pause, 250]


@pytest.mark.parametrize(
    "channels",
    [
        {},
        {"heart_rate": [130.0]},
        {"time": [], "heart_rate": []},
        {"time": [0.0, 1.0]},
        {"time": [0.0, 1.0], "heart_rate": [NAN, 0.0], "power": [NAN, NAN]},
        # A distance alone draws no chart.
        {"time": [0.0, 1.0], "distance": [0.0, 5.0]},
    ],
    ids=["nothing", "no time", "an empty time", "time alone", "no reading", "distance alone"],
)
def test_nothing_to_draw(channels: dict[str, Sequence[float]]) -> None:
    assert drawn(channels, sport="bike", measured_power=True, indoor=None) is None


# --- a repeat and a flagged stretch (`app.api.matched.touches`) ---------------------------


@pytest.mark.parametrize(
    ("stretch", "touched"),
    [
        ((12.0, 14.0), True),
        ((5.0, 40.0), True),
        # Both ends of a stretch are inside it, and the span's first second is in the span.
        ((5.0, 10.0), True),
        ((5.0, 9.5), False),
        # The span ends as its last second does: 20 is not in it, 19.5 is.
        ((19.5, 30.0), True),
        ((20.0, 30.0), False),
        ((15.0, 15.0), True),
    ],
)
def test_a_span_from_10_to_20_and_a_flagged_stretch(
    stretch: tuple[float, float], touched: bool
) -> None:
    assert touches(10, 20, [stretch]) is touched
    # Any one of them is enough.
    assert touches(10, 20, [(0.0, 1.0), stretch]) is touched


def test_nothing_is_touched_without_a_place_on_the_clock_or_a_stretch() -> None:
    assert touches(None, None, [(0.0, 100.0)]) is False
    assert touches(10, 20, []) is False
