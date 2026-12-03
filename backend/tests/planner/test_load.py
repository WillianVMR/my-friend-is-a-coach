"""The planned load of a session (spec 8.5).

Each second holds the middle of its step's range as a fraction of FTP, the
power equivalent for a step at LTHR; the normalized power of 8.2 is worked out
over those seconds, and the load is hours x normalized^2 x 100. Every number is
made up, and every expected value is worked out by hand in the comment beside it.
"""

import pytest

from app.planner.load import load_of_shape, planned_load
from tests.planner.plans import lthr_step, repeat, step

HOUR = 3_600

# Normalized power runs a rolling sum over the seconds, so the load carries the
# float error of thousands of additions and subtractions: it is compared at a
# relative tolerance of 1e-9, far above that error and far below a load's meaning.
TOLERANCE = 1e-9


def test_a_steady_hour_scores_its_middle_squared_times_a_hundred() -> None:
    # Middle of [0.56, 0.75]: 1.31 / 2 = 0.655. Every rolling average is 0.655, so the
    # normalized power is 0.655. 1 h x 0.655^2 x 100 = 0.429025 x 100 = 42.9025.
    assert planned_load([step(HOUR, fraction=(0.56, 0.75))]) == pytest.approx(
        42.9025, rel=TOLERANCE
    )


def test_a_step_at_lthr_counts_by_its_power_equivalent_and_not_by_its_own_fraction() -> None:
    # The power equivalent [0.56, 0.75] has the middle 0.655: 42.9025, as above. By its
    # own fraction [0.70, 0.80], middle 0.75, it would be 0.5625 x 100 = 56.25.
    hour = lthr_step(HOUR, fraction=(0.70, 0.80), power_equivalent=(0.56, 0.75))

    assert planned_load([hour]) == pytest.approx(42.9025, rel=TOLERANCE)


def test_the_resolved_numbers_do_not_change_the_load() -> None:
    # The same fractions resolved against an FTP of 250 W (140 to 188) and of 300 W
    # (168 to 225): the load reads only the fractions.
    at_250 = [step(HOUR, fraction=(0.56, 0.75), resolved=(140, 188))]
    at_300 = [step(HOUR, fraction=(0.56, 0.75), resolved=(168, 225))]

    assert planned_load(at_250) == planned_load(at_300)


def test_a_repeat_counts_every_round() -> None:
    # Three rounds of 10 min at [0.55, 0.65], middle 0.60: 30 min at 0.60.
    # 0.5 h x 0.36 x 100 = 18.0. One round would be 1/6 h x 0.36 x 100 = 6.0.
    assert planned_load([repeat(3, step(600, fraction=(0.55, 0.65)))]) == pytest.approx(
        18.0, rel=TOLERANCE
    )


def test_a_session_of_fewer_than_thirty_seconds_has_no_load() -> None:
    # No 30-second rolling average fits in 29 seconds: no normalized power (spec 8.2).
    assert planned_load([step(29, fraction=(0.56, 0.75))]) == 0.0


def test_a_session_of_thirty_seconds_has_a_load() -> None:
    # One rolling average, 0.655. 30 / 3600 h x 0.429025 x 100 = 42.9025 / 120
    # = 0.357520833...
    assert planned_load([step(30, fraction=(0.56, 0.75))]) == pytest.approx(
        42.9025 / 120, rel=TOLERANCE
    )


def test_two_intensities_go_through_the_rolling_average_and_the_fourth_power() -> None:
    # 30 s at [0.45, 0.55], middle 0.50, then 3 s at [0.75, 0.85], middle 0.80: 33 s.
    # Rolling 30-second averages start at the 30th second, so there are 33 - 29 = 4:
    #   seconds  1 to 30: 30 x 0.50 / 30              = 0.50
    #   seconds  2 to 31: (29 x 0.50 + 1 x 0.80) / 30 = 15.3 / 30 = 0.51
    #   seconds  3 to 32: (28 x 0.50 + 2 x 0.80) / 30 = 15.6 / 30 = 0.52
    #   seconds  4 to 33: (27 x 0.50 + 3 x 0.80) / 30 = 15.9 / 30 = 0.53
    # Fourth powers: 0.0625, 0.06765201, 0.07311616, 0.07890481; sum 0.28217298;
    # mean 0.28217298 / 4 = 0.070543245. Normalized power: 0.070543245^(1/4), whose
    # square is 0.070543245^(1/2).
    # Load: 33 / 3600 h x 0.070543245^(1/2) x 100.
    expected = 33 / 3600 * 0.070543245**0.5 * 100
    session = [step(30, fraction=(0.45, 0.55)), step(3, fraction=(0.75, 0.85))]

    assert planned_load(session) == pytest.approx(expected, rel=TOLERANCE)


def test_halves_that_alternate_every_fifteen_seconds_average_to_their_middle() -> None:
    # Four rounds of 15 s at [0.45, 0.55], middle 0.50, and 15 s at [0.85, 0.95], middle
    # 0.90: 120 s. Every 30 seconds in a row hold 15 of each, so every rolling average
    # is (0.50 + 0.90) / 2 = 0.70, and so is the normalized power.
    # Load: 120 / 3600 h x 0.49 x 100 = 49 / 30 = 1.6333...
    rounds = repeat(4, step(15, fraction=(0.45, 0.55)), step(15, fraction=(0.85, 0.95)))

    assert planned_load([rounds]) == pytest.approx(49 / 30, rel=TOLERANCE)


def test_the_same_steps_asked_twice_give_the_very_same_number() -> None:
    steps = [step(5 * HOUR, fraction=(0.56, 0.75))]

    assert planned_load(steps) == planned_load(steps)


def test_steps_that_differ_only_in_resolved_numbers_share_one_remembered_shape() -> None:
    # The shape is (seconds, middle) a step: (3600, 0.655) for both, whatever they resolve to.
    load_of_shape.cache_clear()

    planned_load([step(HOUR, fraction=(0.56, 0.75), resolved=(140, 188))])
    planned_load([step(HOUR, fraction=(0.56, 0.75), resolved=(168, 225))])

    info = load_of_shape.cache_info()
    assert (info.misses, info.hits, info.currsize) == (1, 1, 1)
