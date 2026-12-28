"""The heart-rate load (spec 8.5). Every recording is made up.

x(hr) = max(0, (hr - rest) / (max - rest)); each counted sample adds
dt x x x 0.64 x exp(k x x); the sum is scaled so one hour at LTHR scores 100.
dt is the time to the next sample, at most 10 s.
"""

import math

import pytest

from app.athlete.heart import WEIGHTINGS, counted_seconds, hr_load, time_at_heart_rate

NAN = math.nan

# Made-up heart rates: LTHR 160, maximum 190, resting 50. The reserve is 140.
LTHR, MAX_HR, REST = 160.0, 190.0, 50.0


def w(hr: float, k: float) -> float:
    """One second's weight at a heart rate, written out from the definition."""
    x = max(0.0, (hr - REST) / (MAX_HR - REST))
    return x * 0.64 * math.exp(k * x)


def load(time_at: list[float], k: float) -> float | None:
    return hr_load(time_at, lthr=LTHR, max_hr=MAX_HR, rest=REST, k=k)


def at(**seconds: float) -> list[float]:
    """A time at each heart rate from `b<beat>=seconds`, as `time_at_heart_rate` gives it."""
    beats = {int(name[1:]): value for name, value in seconds.items()}
    result = [0.0] * (max(beats) + 1)
    for beat, value in beats.items():
        result[beat] = value
    return result


# --- the seconds that count ---------------------------------------------------------------------


def test_a_sample_counts_its_step_at_most_ten_seconds_and_the_last_none() -> None:
    # Steps of 1, 3 and 60 s, the last a pause; the last sample stands for none.
    assert counted_seconds([0.0, 1.0, 4.0, 64.0], None, 4) == [1.0, 3.0, 10.0, 0.0]


def test_only_a_sample_that_moved_counts_when_there_is_a_distance() -> None:
    # The first sample counts; the third did not move; the fifth is past the distance's end.
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]

    assert counted_seconds(times, [0.0, 5.0, 5.0, 9.0], 6) == [1.0, 1.0, 0.0, 1.0, 0.0, 0.0]


def test_only_the_first_samples_asked_for_are_read() -> None:
    # Of the first two samples the second is the last, so it stands for none.
    assert counted_seconds([0.0, 1.0, 2.0], None, 2) == [1.0, 0.0]


def test_a_sample_without_a_time_counts_nothing_and_lengthens_the_one_before() -> None:
    assert counted_seconds([0.0, NAN, 2.0, 3.0], None, 4) == [2.0, 0.0, 1.0, 0.0]


# --- the time at each heart rate ---------------------------------------------------------------


def test_one_sample_a_second_counts_a_second_each_and_the_last_none() -> None:
    times = [float(second) for second in range(3601)]

    assert time_at_heart_rate(times, [160.0] * 3601, None) == at(b160=3600.0)


def test_uneven_sampling_counts_the_time_to_the_next_sample() -> None:
    # Steps of 1, 3, 1 and 8 s; the last sample stands for none.
    times = [0.0, 1.0, 4.0, 5.0, 13.0]
    heart = [150.0, 150.0, 170.0, 170.0, 170.0]

    assert time_at_heart_rate(times, heart, None) == at(b150=1.0 + 3.0, b170=1.0 + 8.0)


def test_a_pause_longer_than_ten_seconds_counts_ten() -> None:
    # A minute's pause between the third sample and the fourth.
    times = [0.0, 1.0, 2.0, 62.0, 63.0]

    assert time_at_heart_rate(times, [160.0] * 5, None) == at(b160=1.0 + 1.0 + 10.0 + 1.0)


def test_a_step_back_in_time_counts_nothing() -> None:
    # 0 -> 5 is 5 s; 5 -> 3 goes back, 0 s; 3 -> 4 is 1 s; the last none.
    times = [0.0, 5.0, 3.0, 4.0]

    assert time_at_heart_rate(times, [160.0] * 4, None) == at(b160=5.0 + 0.0 + 1.0)


def test_a_sample_without_a_time_counts_nothing_and_its_neighbour_reaches_the_next() -> None:
    # The first sample stands for 0 -> 2, the second none, the third 2 -> 3.
    times = [0.0, NAN, 2.0, 3.0]

    assert time_at_heart_rate(times, [160.0] * 4, None) == at(b160=2.0 + 1.0)


def test_a_pool_swims_rests_where_the_distance_stands_still_are_left_out() -> None:
    # Six seconds, two lengths of 25 m: the distance rises at the second and
    # the fifth sample and stands still between. The first sample counts.
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    distance = [0.0, 25.0, 25.0, 25.0, 50.0, 50.0]

    # Samples 0, 1 and 4 count, a second each; a sample left out lengthens no other.
    assert time_at_heart_rate(times, [140.0] * 6, distance) == at(b140=3.0)


def test_without_a_distance_stream_every_sample_counts() -> None:
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]

    assert time_at_heart_rate(times, [140.0] * 6, None) == at(b140=5.0)


def test_a_missing_distance_never_counts_and_the_next_compares_with_the_last_seen() -> None:
    # Sample 1 has no distance; sample 2 rose above 10, the last seen; sample 3
    # did not rise above 30.
    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    distance = [10.0, NAN, 30.0, 20.0, 40.0]

    assert time_at_heart_rate(times, [140.0] * 5, distance) == at(b140=1.0 + 1.0)


def test_dropouts_below_thirty_and_missing_heart_rates_count_nothing() -> None:
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    heart = [140.0, NAN, 0.0, 29.9, 30.0, 140.0]

    # 140 at sample 0, 30 at sample 4; sample 5 is the last and stands for none.
    assert time_at_heart_rate(times, heart, None) == at(b30=1.0, b140=1.0)


def test_a_heart_rate_is_put_at_its_nearest_whole_beat_a_half_going_up() -> None:
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    heart = [139.5, 140.49, 140.5, 141.2, 29.5, 30.0]

    # 139.5 and 140.49 make 140; 140.5 and 141.2 make 141; 29.5 is below 30.
    assert time_at_heart_rate(times, heart, None) == at(b140=2.0, b141=2.0)


def test_streams_of_unequal_length_are_read_to_the_shorter() -> None:
    # Three heart-rate samples: the third is the last read, and stands for none.
    times = [0.0, 1.0, 2.0, 3.0, 4.0]

    assert time_at_heart_rate(times, [160.0] * 3, None) == at(b160=2.0)


def test_no_sample_that_counts_gives_no_time() -> None:
    assert time_at_heart_rate([0.0, 1.0, 2.0], [0.0, NAN, 20.0], None) == []
    assert time_at_heart_rate([], [], None) == []


# --- the load ----------------------------------------------------------------------------------


@pytest.mark.parametrize("k", WEIGHTINGS)
def test_an_hour_at_lthr_scores_100(k: float) -> None:
    times = [float(second) for second in range(3601)]

    assert load(time_at_heart_rate(times, [LTHR] * 3601, None), k) == pytest.approx(100.0)


@pytest.mark.parametrize("k", WEIGHTINGS)
def test_the_load_sums_each_heart_rates_time_by_its_weight(k: float) -> None:
    # The uneven recording above: 4 s at 150 and 9 s at 170.
    time_at = at(b150=4.0, b170=9.0)

    expected = 100 * (4 * w(150, k) + 9 * w(170, k)) / (3600 * w(LTHR, k))
    assert load(time_at, k) == pytest.approx(expected)


@pytest.mark.parametrize("k", WEIGHTINGS)
def test_a_pause_longer_than_ten_seconds_in_the_load(k: float) -> None:
    # 13 s at LTHR: 13 / 3600 of an hour at LTHR.
    time_at = time_at_heart_rate([0.0, 1.0, 2.0, 62.0, 63.0], [LTHR] * 5, None)

    assert load(time_at, k) == pytest.approx(100 * 13 / 3600)


@pytest.mark.parametrize("k", WEIGHTINGS)
def test_a_heart_rate_below_rest_counts_nothing(k: float) -> None:
    # Half an hour at 40, below the resting 50, and an hour at LTHR.
    assert load(at(b40=1800.0), k) == 0.0
    assert load(at(b40=1800.0, b160=3600.0), k) == pytest.approx(100.0)


def test_the_two_weightings_part_away_from_lthr() -> None:
    # Above LTHR the larger constant weighs a second more, relative to LTHR.
    time_at = at(b180=3600.0)

    expected = {k: 100 * 3600 * w(180, k) / (3600 * w(LTHR, k)) for k in WEIGHTINGS}
    assert {k: load(time_at, k) for k in WEIGHTINGS} == pytest.approx(expected)
    assert expected[1.92] > expected[1.67] > 100


@pytest.mark.parametrize("k", WEIGHTINGS)
def test_no_time_scores_0(k: float) -> None:
    assert load([], k) == 0.0
    assert load([0.0] * 200, k) == 0.0


@pytest.mark.parametrize(
    ("lthr", "max_hr", "rest", "k"),
    [
        pytest.param(None, MAX_HR, REST, 1.92, id="no lthr"),
        pytest.param(LTHR, None, REST, 1.92, id="no maximum"),
        pytest.param(LTHR, MAX_HR, None, 1.92, id="no resting"),
        pytest.param(LTHR, MAX_HR, REST, None, id="no weighting"),
        pytest.param(NAN, MAX_HR, REST, 1.67, id="lthr not a number"),
        pytest.param(LTHR, math.inf, REST, 1.67, id="maximum infinite"),
        pytest.param(LTHR, MAX_HR, NAN, 1.67, id="resting not a number"),
        pytest.param(0.0, MAX_HR, REST, 1.92, id="lthr zero"),
        pytest.param(LTHR, MAX_HR, 0.0, 1.92, id="resting zero"),
        pytest.param(LTHR, -190.0, REST, 1.92, id="maximum below zero"),
        pytest.param(LTHR, MAX_HR, LTHR, 1.92, id="resting at lthr"),
        pytest.param(LTHR, MAX_HR, 170.0, 1.92, id="resting above lthr"),
        pytest.param(MAX_HR, MAX_HR, REST, 1.67, id="lthr at the maximum"),
        pytest.param(195.0, MAX_HR, REST, 1.67, id="lthr above the maximum"),
        pytest.param(LTHR, MAX_HR, REST, 2.0, id="another weighting"),
        pytest.param(LTHR, MAX_HR, REST, 1.9, id="a weighting near one"),
    ],
)
def test_without_heart_rates_that_make_sense_or_a_published_weighting_there_is_no_load(
    lthr: float | None, max_hr: float | None, rest: float | None, k: float | None
) -> None:
    assert hr_load(at(b160=3600.0), lthr=lthr, max_hr=max_hr, rest=rest, k=k) is None
    assert hr_load([], lthr=lthr, max_hr=max_hr, rest=rest, k=k) is None
