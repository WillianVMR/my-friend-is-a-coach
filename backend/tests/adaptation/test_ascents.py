"""The climbs of a recording (`app.adaptation.ascents`), on made-up roads with each answer
worked out by hand.

A road is made of legs of one slope each, sampled at 5 m/s once a second, so a sample lies
every 5 m and the moment of x metres is x / 5 s. Every leg starts and ends on a sample. The
height of a grid point is the mean of 11 readings 10 m apart, so on a steady slope it is the
road's own, and near a change of slope it is rounded off. Three cases come back below, for a
slope g, the distances from the change being 10 + 20 + 30 + 40 + 50 = 150 m on each side:

- where the road starts, five readings are held at the first altitude: the height is
  150 g / 11 above it; where it ends, as much below the last;
- at a top between +g and -g it is 2 x 150 g / 11 below the road's; at a foot between -g and
  +g, as much above.

For g = 5% those are 0.682 m and 1.364 m.
"""

import math
from itertools import accumulate

import pytest

from app.adaptation.ascents import (
    DIP_SHARE,
    MIN_GRADIENT,
    MIN_LENGTH_M,
    Ascent,
    ascents,
    climb_rate,
)

NAN = math.nan
SPEED = 5.0

Road = tuple[list[float], list[float], list[float]]


def road(*legs: tuple[int, float]) -> Road:
    """The time, distance and altitude of legs of (metres, slope), from 100 m up."""
    slopes = [slope for metres, slope in legs for _ in range(round(metres / SPEED))]
    altitude = list(accumulate((SPEED * slope for slope in slopes), initial=100.0))
    time = [float(second) for second in range(len(altitude))]
    return time, [SPEED * second for second in time], altitude


def found(made: Road) -> list[tuple[float, float]]:
    """Where each climb of a road starts and ends, in metres."""
    climbs = ascents(*made)
    assert climbs is not None
    return [(one.start_m, one.end_m) for one in climbs]


def only(made: Road) -> Ascent:
    climbs = ascents(*made)
    assert climbs is not None
    (one,) = climbs
    return one


# --- where a climb is -----------------------------------------------------------------------------


def test_one_steady_climb_between_two_flats() -> None:
    """1 km at 5% from 1,000 to 2,000 m. The walk starts at the last lowest point, 950, whose
    furthest reading is the foot itself, and its first 100 m rise 2.5 m, to 1,050: nothing
    is cut off. The same turned round at the other end: the first highest point is 2,050. So
    all 50 m, over 1,100."""
    one = only(road((1000, 0.0), (1000, 0.05), (1000, 0.0)))

    assert (one.start_m, one.end_m) == (950, 2050)
    assert one.length == 1100
    assert one.gain == pytest.approx(50)
    assert one.gradient == pytest.approx(50 / 1100)
    assert one.start_height == pytest.approx(100)
    assert one.top_height == pytest.approx(150)
    # 950 / 5 and 2,050 / 5.
    assert (one.starts_at, one.ends_at, one.seconds) == (190, 410, 220)
    assert (one.heart_rate, one.power, one.pace) == (None, None, None)


def test_a_climb_that_is_the_whole_recording_runs_to_its_end() -> None:
    """1 km at 5%: 50 m less 0.682 at each end."""
    one = only(road((1000, 0.05)))

    assert (one.start_m, one.end_m, one.starts_at, one.ends_at) == (0, 1000, 0, 200)
    assert one.gain == pytest.approx(50 - 2 * 0.05 * 150 / 11)


def test_a_dip_of_less_than_a_fifth_is_part_of_the_climb() -> None:
    """Up 1 km at 5%, down 100 m, up 1 km again. The top reads 148.636 and the foot of the
    dip 146.364, 2.273 lower, against a fifth of 48.636 - 0.682: 9.59. The 100 m of the dip
    and the way back up are no longer than a third of 1,000 m."""
    assert found(road((1000, 0.05), (100, -0.05), (1000, 0.05))) == [(0, 2100)]


def test_a_dip_of_more_than_a_fifth_ends_the_climb() -> None:
    """Down 400 m at 5%, 20 m: the road is more than 9.59 m under its top (148.636) some
    220 m on. The second climb starts at the foot, 1,400 m."""
    assert found(road((1000, 0.05), (400, -0.05), (1000, 0.05))) == [(0, 1000), (1400, 2400)]


def test_what_is_left_after_a_dip_may_be_no_climb() -> None:
    """The same, with 300 m up after the dip: under 500 m."""
    assert found(road((1000, 0.05), (400, -0.05), (300, 0.05))) == [(0, 1000)]


def test_a_climb_after_the_last_top_is_not_lost() -> None:
    """3 km at 10%, down 300 m at 10%, up 520 m at 5%. The top reads 400 - 2.727 = 397.273.
    30 m down and 26 up, no new high, and the road ends 820 m on, under a third of 3 km and
    never more than a fifth of 297 m down: only the end of the road closes the climb. The
    520 m after the dip are walked too. Their foot, between -10% and 5%, is lowest after
    the change, at 3,320: there three readings are before it."""
    first, second = found(road((3000, 0.10), (300, -0.10), (520, 0.05)))

    assert first == (0, 3000)
    assert second == (3320, 3820)


def test_a_long_flat_approach_is_cut_off() -> None:
    """2 km at 1%, then 1 km at 5%. The approach rises all the way, so the walk starts at 0;
    100 m of it rise 1 m. From y metres past the change, the 100 m after it rise 2 m or more
    once y + 100 is far enough: the height over the 1% line is 0.04 / 11 x the sum of the
    readings past the change. At y = -80 that is, at 20, 70 + 60 + ... + 10 = 280: 1.018,
    with 1 m of the line 2.018. At -90, 210: 0.764, in all 1.764. So from 1,920 m."""
    assert found(road((2000, 0.01), (1000, 0.05))) == [(1920, 3000)]


def test_a_plateau_longer_than_a_third_ends_the_climb() -> None:
    """900 m at 5%, flat for 600, 900 m at 5%. The first highest point is 50 m into the
    flat, 950; the flat goes on 500 m from there, more than 317. The next climb starts at the
    last lowest point, 50 m before the flat ends."""
    assert found(road((900, 0.05), (600, 0.0), (900, 0.05))) == [(0, 950), (1450, 2400)]


def test_a_plateau_shorter_than_a_third_does_not() -> None:
    assert found(road((900, 0.05), (200, 0.0), (900, 0.05))) == [(0, 2000)]


@pytest.mark.parametrize(
    "legs", [[(3000, 0.0)], [(3000, -0.05)], [(3000, 0.019)]], ids=["flat", "down", "too gentle"]
)
def test_a_road_with_no_climb(legs: list[tuple[int, float]]) -> None:
    assert ascents(*road(*legs)) == ()


# --- the least length and gradient ----------------------------------------------------------------


def slope_read_as(gradient: float) -> float:
    """The slope of a road of 500 m that is all climb and whose grid heights rise `gradient`
    over it: they gain 500 g less 150 g / 11 at each end, so 500 g - 300 g / 11 = 5,200 g /
    11."""
    return gradient * 500 * 11 / 5200


def test_500_metres_at_3_percent_are_a_climb() -> None:
    one = only(road((500, slope_read_as(0.03))))

    assert one.length == 500
    assert one.gain == pytest.approx(15)
    assert one.gradient == pytest.approx(0.03)


def test_500_metres_at_less_than_3_percent_are_not() -> None:
    assert found(road((500, slope_read_as(0.029)))) == []


def test_499_metres_at_5_percent_are_not() -> None:
    """The last sample is at 499 m, so the grid ends at 490."""
    time, distance, altitude = road((500, 0.05))
    distance[-1] = 499.0

    assert ascents(time, distance, altitude) == ()


def test_the_numbers_of_the_rule_can_be_varied() -> None:
    """The dip that is no part of the climb by a fifth is one by a half: 20 m less twice
    1.364 is 17.27, against 23.98; and its 400 m, with the way back up to a new high, are
    longer than a third of 1,000 m but not than its whole."""
    made = road((1000, 0.05), (400, -0.05), (1000, 0.05))

    climbs = ascents(*made, dip_share=0.5, flat_share=1.0)

    assert climbs is not None
    assert [(one.start_m, one.end_m) for one in climbs] == [(0, 2400)]
    assert ascents(*made, min_length_m=1001) == ()
    assert ascents(*made, min_gradient=0.06) == ()
    assert (MIN_LENGTH_M, MIN_GRADIENT, DIP_SHARE) == (500, 0.03, 0.2)


# --- the recording --------------------------------------------------------------------------------


def test_a_pause_on_the_way_up_is_counted() -> None:
    """A stop of 60 s from the 101st second."""
    time, distance, altitude = road((1000, 0.05))
    time = [one if one <= 100 else one + 60 for one in time]

    one = only((time, distance, altitude))

    assert (one.starts_at, one.ends_at, one.seconds) == (0, 260, 260)


def test_part_seconds_are_rounded_outwards() -> None:
    time, distance, altitude = road((1000, 0.05))

    one = only(([second + 0.4 for second in time], distance, altitude))

    # From 0.4 and to 200.4.
    assert (one.starts_at, one.ends_at) == (0, 201)


def test_an_altitude_missing_for_part_of_it_is_a_straight_line() -> None:
    time, distance, altitude = road((1000, 0.05))
    altitude[60:120] = [NAN] * 60

    whole, holed = only(road((1000, 0.05))), only((time, distance, altitude))

    assert (holed.start_m, holed.end_m) == (whole.start_m, whole.end_m)
    assert holed.gain == pytest.approx(whole.gain)
    assert holed.seconds == whole.seconds


def test_the_road_starts_at_the_first_altitude() -> None:
    """None until 100 m: the grid starts there, and ends at 1,000."""
    time, distance, altitude = road((1000, 0.05))
    altitude[:20] = [NAN] * 20

    one = only((time, distance, altitude))

    assert (one.start_m, one.end_m, one.starts_at) == (100, 1000, 20)


@pytest.mark.parametrize("missing", ["altitude", "distance"])
def test_with_no_altitude_or_no_distance_none_is_looked_for(missing: str) -> None:
    time, distance, altitude = road((1000, 0.05))
    none = [NAN] * len(time)

    if missing == "altitude":
        assert ascents(time, distance, none) is None
    else:
        assert ascents(time, none, altitude) is None
        assert ascents(time, [0.0] * len(time), altitude) is None


def test_a_road_shorter_than_a_window_is_not_looked_at() -> None:
    assert ascents(*road((95, 0.05))) is None
    assert ascents(*road((100, 0.05))) == ()


def test_uneven_sampling_gives_the_same_climb() -> None:
    """Samples 1 to 6 s apart, every one at a whole ten seconds among them, which holds the
    changes of slope (200 and 400 s) and the climb's two ends (190 and 410 s)."""
    time, distance, altitude = road((1000, 0.0), (1000, 0.05), (1000, 0.0))
    kept = [k for k in range(len(time)) if k % 10 in (0, 1, 7)]

    even = only((time, distance, altitude))
    uneven = only(
        ([time[k] for k in kept], [distance[k] for k in kept], [altitude[k] for k in kept])
    )

    assert (uneven.start_m, uneven.end_m) == (even.start_m, even.end_m)
    assert (uneven.starts_at, uneven.ends_at) == (even.starts_at, even.ends_at)
    assert uneven.gain == pytest.approx(even.gain)


def test_one_noisy_sample_starts_no_climb() -> None:
    """30 m too high for one sample of a flat road: the grid reads it in 11 points, 30 / 11
    = 2.7 m up, and the rise is under 500 m long."""
    time, distance, altitude = road((3000, 0.0))
    altitude[300] += 30

    assert ascents(time, distance, altitude) == ()


def test_a_climb_with_no_place_on_the_clock_is_left_out() -> None:
    time, distance, altitude = road((1000, 0.05))
    assert ascents([7.0] * len(time), distance, altitude) == ()

    # Four samples, down 500 m at 100%, up 1 km at 5% and down again. Beside slopes as steep
    # the climb reads from past its foot to short of its top, so the first sample at or
    # beyond each of its ends is the one at the top.
    assert ascents([0.0, 90.0, 290.0, 380.0], [0, 500, 1500, 2000], [600, 100, 150, -350]) == ()


# --- what it held ---------------------------------------------------------------------------------


def test_what_a_climb_held() -> None:
    """200 s from 0, the sample at 200 being the top's, outside. Heart rate: 100 s at 140 and
    98 at 160, a missing one and one of 20 left out: (14,000 + 15,680) / 198. Power: 100 s
    at 200 W and 100 at 300. Speed: 100 s at 5 m/s and 100 at 3, 4 on average: 250 s/km."""
    time, distance, altitude = road((1000, 0.05))

    climbs = ascents(
        time,
        distance,
        altitude,
        heart_rate=[140.0] * 100 + [NAN, 20.0] + [160.0] * 98 + [220.0],
        power=[200.0] * 100 + [300.0] * 100 + [2000.0],
        speed=[5.0] * 100 + [3.0] * 100 + [50.0],
    )

    assert climbs is not None
    (one,) = climbs
    assert one.heart_rate == pytest.approx(29_680 / 198)
    assert (one.power, one.pace) == (250, 250)


def test_a_sample_weighs_the_seconds_it_stands_for() -> None:
    """Samples 2 s apart, but for one that stands for 4: 5 m/s all the way, so 1,000 m in
    200 s. 100 W for 196 s and 300 W for 4: 104 W."""
    seconds = [one for one in range(0, 201, 2) if one != 102]
    distance = [5.0 * one for one in seconds]

    climbs = ascents(
        [float(one) for one in seconds],
        distance,
        [0.05 * one for one in distance],
        power=[300.0 if one == 100 else 100.0 for one in seconds],
    )

    assert climbs is not None
    assert [one.power for one in climbs] == [104]


def test_nothing_read_is_none() -> None:
    time, distance, altitude = road((1000, 0.05))

    climbs = ascents(
        time,
        distance,
        altitude,
        heart_rate=[0.0] * len(time),
        # Not as long as the time channel.
        power=[200.0] * 10,
        speed=[0.0] * len(time),
    )

    assert climbs is not None
    assert [(one.heart_rate, one.power, one.pace) for one in climbs] == [(None, None, None)]


def test_the_metres_climbed_per_hour() -> None:
    """120 m in 10 minutes are 720 in an hour."""
    assert climb_rate(120, 600) == 720
