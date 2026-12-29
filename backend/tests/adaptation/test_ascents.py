"""The climbs of a recording (`app.adaptation.ascents`), on made-up roads with each answer
worked out by hand.

A road is made of legs of one slope each, from 100 m up, sampled at 5 m/s once a second, so
a sample lies every 5 m and the moment of x metres is x / 5 s. A climb's ends and heights
are the road's own at points 10 m apart. Only the walk, which says roughly where a climb is,
reads a mean of 11 of them; where that decides an answer the test says how.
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
    """1 km at 5% from 1,000 to 2,000 m: from its foot to its summit, 50 m up."""
    one = only(road((1000, 0.0), (1000, 0.05), (1000, 0.0)))

    assert (one.start_m, one.end_m, one.length) == (1000, 2000, 1000)
    assert one.start_height == pytest.approx(100)
    assert one.top_height == pytest.approx(150)
    assert one.gain == pytest.approx(50)
    assert one.gradient == pytest.approx(0.05)
    # 1,000 / 5 and 2,000 / 5.
    assert (one.starts_at, one.ends_at, one.seconds) == (200, 400, 200)
    assert (one.heart_rate, one.power, one.pace) == (None, None, None)


def test_a_climb_that_is_the_whole_recording_runs_to_its_end() -> None:
    one = only(road((1000, 0.05)))

    assert (one.start_m, one.end_m, one.starts_at, one.ends_at) == (0, 1000, 0, 200)
    assert one.gain == pytest.approx(50)


def test_a_pointed_summit_has_its_own_height() -> None:
    """Up 1 km at 5% and down at 8%: the top is the summit at 150 m, not a mean around it."""
    one = only(road((1000, 0.05), (1000, -0.08)))

    assert (one.start_m, one.end_m) == (0, 1000)
    assert one.top_height == pytest.approx(150)


def test_a_dip_of_less_than_a_fifth_is_part_of_the_climb() -> None:
    """Up 50 m, down 5 in 100 m, up 50 again: a tenth of the gain, and back at the old height
    200 m after the first top, under a third of 1,000."""
    one = only(road((1000, 0.05), (100, -0.05), (1000, 0.05)))

    assert (one.start_m, one.end_m) == (0, 2100)
    assert one.gain == pytest.approx(95)


def test_a_dip_of_more_than_a_fifth_ends_the_climb() -> None:
    """Down 400 m at 5% gives back 20 m of 50. The second climb starts at the foot of the
    dip."""
    assert found(road((1000, 0.05), (400, -0.05), (1000, 0.05))) == [(0, 1000), (1400, 2400)]


def test_what_is_left_after_a_dip_may_be_no_climb() -> None:
    """The same, with 300 m up after the dip: under 500 m."""
    assert found(road((1000, 0.05), (400, -0.05), (300, 0.05))) == [(0, 1000)]


def test_a_climb_after_the_last_top_is_not_lost() -> None:
    """3 km at 10%, down 300 m at 10%, up 520 m at 5%. The dip gives back 30 m of 300 and the
    road ends 820 m past the top, under a third of 3 km: only the end of the road closes the
    climb. The 520 m after the dip are walked too."""
    assert found(road((3000, 0.10), (300, -0.10), (520, 0.05))) == [(0, 3000), (3300, 3820)]


def test_a_long_flat_approach_is_cut_off() -> None:
    """2 km at 1%, then 1 km at 5%. The start is where the next 100 m first rise 2 m: at 1,930
    they rise 70 at 1% and 30 at 5%, 0.7 + 1.5 = 2.2; at 1,920, 0.8 + 1.0 = 1.8."""
    one = only(road((2000, 0.01), (1000, 0.05)))

    assert (one.start_m, one.end_m) == (1930, 3000)
    # 170 less 100 + 19.3.
    assert one.gain == pytest.approx(50.7)


def test_a_long_flat_end_is_cut_off() -> None:
    """The same turned round."""
    assert found(road((1000, 0.05), (300, 0.01))) == [(0, 1070)]


def test_a_plateau_longer_than_a_third_ends_the_climb() -> None:
    """900 m at 5%, flat for 600, 900 m at 5%."""
    assert found(road((900, 0.05), (600, 0.0), (900, 0.05))) == [(0, 900), (1500, 2400)]


def test_a_plateau_shorter_than_a_third_does_not() -> None:
    assert found(road((900, 0.05), (200, 0.0), (900, 0.05))) == [(0, 2000)]


@pytest.mark.parametrize(
    "legs", [[(3000, 0.0)], [(3000, -0.05)], [(3000, 0.019)]], ids=["flat", "down", "too gentle"]
)
def test_a_road_with_no_climb(legs: list[tuple[int, float]]) -> None:
    assert ascents(*road(*legs)) == ()


# --- two climbs close together --------------------------------------------------------------------


def test_two_climbs_either_side_of_a_short_dip() -> None:
    """Down 18 m of 50 in 60 m: the climbs' ends are nearer than the 100 m that the two looks
    for them span, and each is the road's own."""
    assert found(road((1000, 0.05), (60, -0.3), (1000, 0.05))) == [(0, 1000), (1060, 2060)]


def test_a_climb_never_starts_before_the_top_of_the_one_before() -> None:
    """The first climb's summit is at 610 m, 100 + 18 + 4 = 122 m high; the dip's foot is at
    650, 98 m. A faulty sample at 560 reads 116.8 - 20 = 96.8 m, lower than the foot and within
    50 m of where the walk starts the second climb (610): but it is road of the first, so the
    second starts at the foot."""
    time, distance, altitude = road((600, 0.03), (10, 0.4), (40, -0.6), (20, 1.0), (700, 0.1))
    altitude[560 // 5] -= 20

    climbs = ascents(time, distance, altitude)

    assert climbs is not None
    first, second = climbs
    assert (first.start_m, first.end_m) == (0, 610)
    assert first.top_height == pytest.approx(122)
    assert (second.start_m, second.end_m) == (650, 1370)
    assert second.start_height == pytest.approx(98)


# --- a noisy sample -------------------------------------------------------------------------------


def test_one_noisy_sample_starts_no_climb() -> None:
    """30 m too high for one sample of a flat road."""
    time, distance, altitude = road((3000, 0.0))
    altitude[300] += 30

    assert ascents(time, distance, altitude) == ()


def test_a_noisy_sample_by_an_end_is_the_road_as_recorded() -> None:
    """2 m too low 30 m before the foot, and 2 m too high 20 m past the summit. The walk still
    ends within 50 m of both, and the lowest and the highest recorded points there are the
    two samples: the climb is 50 m longer and 4 m higher than the road, which nothing in the
    recording says is wrong."""
    time, distance, altitude = road((1000, 0.0), (1000, 0.05), (1000, 0.0))
    altitude[970 // 5] -= 2
    altitude[2020 // 5] += 2

    one = only((time, distance, altitude))

    assert (one.start_m, one.end_m) == (970, 2020)
    assert one.start_height == pytest.approx(98)
    assert one.top_height == pytest.approx(152)


# --- the least length and gradient ----------------------------------------------------------------


def test_500_metres_at_3_percent_are_a_climb() -> None:
    one = only(road((500, 0.0), (500, 0.03), (500, 0.0)))

    assert (one.start_m, one.end_m, one.length) == (500, 1000, 500)
    assert one.gain == pytest.approx(15)
    assert one.gradient == pytest.approx(0.03)


def test_500_metres_at_2_9_percent_are_not() -> None:
    assert found(road((500, 0.0), (500, 0.029), (500, 0.0))) == []


def test_499_metres_at_5_percent_are_not() -> None:
    """The road ends at 499 m, so its last point is at 490."""
    time, distance, altitude = road((500, 0.05))
    distance[-1] = 499.0

    assert ascents(time, distance, altitude) == ()


def test_a_length_is_read_to_the_ten_metres() -> None:
    """Between two flats, 490 m at 5% are 490; 495 m end between two points, and the first as
    high as the summit is the next, so they read 500 m, 24.75 m up."""
    assert found(road((500, 0.0), (490, 0.05), (510, 0.0))) == []

    one = only(road((500, 0.0), (495, 0.05), (505, 0.0)))

    assert (one.start_m, one.end_m) == (500, 1000)
    assert one.gain == pytest.approx(24.75)


def test_the_numbers_of_the_rule_can_be_varied() -> None:
    """The dip that gives back 20 m of 50 is part of the climb by a half; and the road is back
    at the old height 800 m past the first top, longer than a third of 1,000 m but not than
    its whole."""
    made = road((1000, 0.05), (400, -0.05), (1000, 0.05))

    climbs = ascents(*made, dip_share=0.5, flat_share=1.0)

    assert climbs is not None
    assert [(one.start_m, one.end_m) for one in climbs] == [(0, 2400)]
    assert ascents(*made, min_length_m=1001) == ()
    assert ascents(*made, min_gradient=0.06) == ()
    assert (MIN_LENGTH_M, MIN_GRADIENT, DIP_SHARE) == (500, 0.03, 0.2)


# --- a stop ---------------------------------------------------------------------------------------

# How a recording shows a stop of 300 s: no samples meanwhile, or one a second where it stands.
PAUSED, STANDING = "paused", "standing"
both_ways = pytest.mark.parametrize("shown", [PAUSED, STANDING])


def stopped(made: Road, at: float, shown: str, seconds: int = 300) -> Road:
    """The recording with a stop at its sample at this distance."""
    time, distance, altitude = made
    k = distance.index(at)
    stood = seconds if shown == STANDING else 0
    return (
        time[: k + 1]
        + [time[k] + second for second in range(1, stood + 1)]
        + [one + seconds for one in time[k + 1 :]],
        distance[: k + 1] + [at] * stood + distance[k + 1 :],
        altitude[: k + 1] + [altitude[k]] * stood + altitude[k + 1 :],
    )


def on_the_points() -> Road:
    """1 km at 5% from 500 to 1,500 m, a sample on each: 100 to 300 s with no stop."""
    return road((500, 0.0), (1000, 0.05), (500, 0.0))


def between_the_points() -> Road:
    """1 km at 5% from 498 to 1,498 m, a sample at 0 and then at 5 k - 2 m at k s. The lowest
    point is 490, between the samples at 488 (98 s) and 493; the highest is 1,500, between
    those at 1,498 (300 s) and 1,503: 98 to 301 s with no stop."""
    time = [float(k) for k in range(401)]
    distance = [0.0] + [5.0 * k - 2 for k in range(1, 401)]
    return time, distance, [100 + 0.05 * min(max(one - 498, 0), 1000) for one in distance]


def times(made: Road) -> tuple[int, int]:
    one = only(made)
    return one.starts_at, one.ends_at


def test_with_no_stop() -> None:
    assert times(on_the_points()) == (100, 300)
    assert times(between_the_points()) == (98, 301)


@pytest.mark.parametrize(
    ("made", "at", "shown", "expected"),
    [
        # The first sample beyond the foot is at 101 + 300 s, and the summit at 300 + 300.
        (on_the_points(), 500, PAUSED, (401, 600)),
        (on_the_points(), 500, STANDING, (401, 600)),
        # From 488 m the next is 493, at 99 + 300.
        (between_the_points(), 488, PAUSED, (399, 601)),
        (between_the_points(), 488, STANDING, (399, 601)),
    ],
)
def test_a_stop_at_the_foot_is_not_counted(
    made: Road, at: float, shown: str, expected: tuple[int, int]
) -> None:
    assert times(stopped(made, at, shown)) == expected


@both_ways
def test_a_stop_at_the_summit_is_not_counted(shown: str) -> None:
    """The summit is reached at 300 s; 2 m short of the point, 1,498 m is."""
    assert times(stopped(on_the_points(), 1500, shown)) == (100, 300)
    assert times(stopped(between_the_points(), 1498, shown)) == (98, 300)


@both_ways
def test_a_stop_on_the_way_up_is_counted(shown: str) -> None:
    assert times(stopped(on_the_points(), 1000, shown)) == (100, 600)
    assert times(stopped(between_the_points(), 998, shown)) == (98, 601)


@both_ways
def test_a_stop_within_ten_metres_of_an_end_is_not_counted(shown: str) -> None:
    """At 493 m, 3 past the start, the next sample is at 498, at 100 + 300 s. At 1,493, 7 short
    of the top and with a sample at 1,498 between, it was reached at 299."""
    assert times(stopped(between_the_points(), 493, shown)) == (400, 601)
    assert times(stopped(between_the_points(), 1493, shown)) == (98, 299)


@both_ways
def test_the_edge_of_the_ten_metres(shown: str) -> None:
    """After the start, the step from 505 m ends at 510, 10 m on, at 102 + 300 s; the one from
    510 ends beyond. Before the top, the step from 1,490 (298 s) begins 10 m short of it, and
    the one from 1,485 is farther. So is the one from 1,488 to 1,493, though it ends nearer."""
    assert times(stopped(on_the_points(), 505, shown)) == (402, 600)
    assert times(stopped(on_the_points(), 510, shown)) == (100, 600)
    assert times(stopped(on_the_points(), 1490, shown)) == (100, 298)
    assert times(stopped(on_the_points(), 1485, shown)) == (100, 600)
    assert times(stopped(between_the_points(), 1488, shown)) == (98, 601)


@both_ways
def test_of_two_stops_by_an_end_neither_is_counted(shown: str) -> None:
    """300 s at 500 m and at 505: it starts at 510, at 102 + 600. The same at 1,490 and 1,495:
    it ends at 298."""
    foot = stopped(stopped(on_the_points(), 505, shown), 500, shown)
    summit = stopped(stopped(on_the_points(), 1495, shown), 1490, shown)

    assert times(foot) == (702, 900)
    assert times(summit) == (100, 298)


@both_ways
def test_setting_off_slowly_after_a_stop(shown: str) -> None:
    """Samples 1 s apart at 501, 503 and 506 m between those at 500 and 510 (100 and 104 s),
    and so at 1,491, 1,493 and 1,496 before the summit. Stopped at 503, the next is 506, at
    103 + 300 s. Stopped at 1,491, it was reached at 301 s, 1 s after 1,490."""
    near = [one + ahead for one in (500, 1490) for ahead in (0, 1, 3, 6)]
    distance = sorted({5.0 * k for k in range(401)} - {505.0, 1495.0} | {float(m) for m in near})
    made = (
        [float(second) for second in range(len(distance))],
        distance,
        [100 + 0.05 * min(max(one - 500, 0), 1000) for one in distance],
    )
    # 104 s at 510 m, 196 more to 1,490 and 4 more to the summit.
    assert times(made) == (100, 304)

    assert times(stopped(made, 503, shown)) == (403, 604)
    assert times(stopped(made, 1491, shown)) == (100, 301)


@both_ways
def test_a_step_across_an_end_is_looked_at_however_long_it_is(shown: str) -> None:
    """Samples 25 m and 5 s apart, at 25 k - 20 m at 5 k s, up 5% from 505 to 1,505 m and down
    again. The start is the point at 500, between 480 (100 s) and 505; the top the one at
    1,500, between 1,480 (300 s) and 1,505, 20 m short of it."""
    distance = [0.0] + [25.0 * k - 20 for k in range(1, 80)]
    made = (
        [5.0 * k for k in range(80)],
        distance,
        [100 + 0.05 * (max(m - 505, 0) - 3 * max(m - 1505, 0)) for m in distance],
    )
    assert times(made) == (100, 305)

    assert times(stopped(made, 480, shown)) == (405, 605)
    assert times(stopped(made, 1480, shown)) == (100, 300)


@both_ways
def test_a_stop_is_longer_than_a_pause(shown: str) -> None:
    """From 1,498 m to 1,503 in 1 s and 9 more is no pause; 10 more is one."""
    assert times(stopped(between_the_points(), 1498, shown, 9)) == (98, 310)
    assert times(stopped(between_the_points(), 1498, shown, 10)) == (98, 300)


def test_two_climbs_between_the_same_two_samples_share_no_second() -> None:
    """Up 590 m at 3%, a summit of 123 m at 599 (119 s) and a foot of 103 at 611 (120 s),
    then 20%. The highest point is 600 and the next start 610 (104.7 m, and 620 is at 104.8),
    both between those two samples: the first climb ends at 120, and the second starts there,
    not at 119."""
    distance = [5.0 * k for k in range(119)] + [599.0] + [611 + 5.0 * k for k in range(121)]
    altitude = [100 + 0.15 * k for k in range(119)] + [123.0] + [103 + float(k) for k in range(121)]

    climbs = ascents([float(k) for k in range(len(distance))], distance, altitude)

    assert climbs is not None
    first, second = climbs
    assert (first.end_m, second.start_m) == (600, 610)
    assert (first.ends_at, second.starts_at) == (120, 120)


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
    climb's two ends (200 and 400 s)."""
    time, distance, altitude = road((1000, 0.0), (1000, 0.05), (1000, 0.0))
    kept = [k for k in range(len(time)) if k % 10 in (0, 1, 7)]

    even = only((time, distance, altitude))
    uneven = only(
        ([time[k] for k in kept], [distance[k] for k in kept], [altitude[k] for k in kept])
    )

    assert (uneven.start_m, uneven.end_m) == (even.start_m, even.end_m)
    assert (uneven.starts_at, uneven.ends_at) == (even.starts_at, even.ends_at)
    assert uneven.gain == pytest.approx(even.gain)


def test_a_climb_with_no_place_on_the_clock_is_left_out() -> None:
    time, distance, altitude = road((1000, 0.05))
    assert ascents([7.0] * len(time), distance, altitude) == ()

    # Four samples: down 503 m at 100%, up 1 km at 5% and down again at 100%. The foot, at 503,
    # and the summit, at 1,503, lie between points: the lowest is 510 and the highest 1,500, and
    # the first sample at or beyond each is the one at the summit.
    four = [0.0, 90.0, 290.0, 380.0], [0.0, 503.0, 1503.0, 2003.0], [603.0, 100.0, 150.0, -350.0]
    assert ascents(*four) == ()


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
