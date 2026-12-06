"""The planned load of a session (spec 8.5).

A ride: each second holds the middle of its step's range as a fraction of FTP,
the power equivalent for a step at LTHR; the normalized power of 8.2 is worked
out over those seconds, and the load is hours x normalized^2 x 100. A run:
hours x mean^2 x 100, the mean of the middles of its steps' ranges weighted by
seconds. A swim: hours x ratio^3 x 100, the ratio being its average speed over
the CSS speed. Every number is made up, and every expected value is worked out
by hand in the comment beside it.
"""

import pytest

from app.planner.load import load_of_shape, planned_load
from app.planner.model import PlannedStep, Snapshot
from tests.planner.plans import SNAPSHOT, lthr_step, repeat, step

HOUR = 3_600

# Normalized power runs a rolling sum over the seconds, so the load carries the
# float error of thousands of additions and subtractions: it is compared at a
# relative tolerance of 1e-9, far above that error and far below a load's meaning.
TOLERANCE = 1e-9


def test_a_steady_hour_scores_its_middle_squared_times_a_hundred() -> None:
    # Middle of [0.56, 0.75]: 1.31 / 2 = 0.655. Every rolling average is 0.655, so the
    # normalized power is 0.655. 1 h x 0.655^2 x 100 = 0.429025 x 100 = 42.9025.
    assert planned_load("bike", [step(HOUR, range=(0.56, 0.75))], SNAPSHOT) == pytest.approx(
        42.9025, rel=TOLERANCE
    )


def test_a_step_at_lthr_counts_by_its_power_equivalent_and_not_by_its_own_fraction() -> None:
    # The power equivalent [0.56, 0.75] has the middle 0.655: 42.9025, as above. By its
    # own fraction [0.70, 0.80], middle 0.75, it would be 0.5625 x 100 = 56.25.
    hour = lthr_step(HOUR, range=(0.70, 0.80), power_equivalent=(0.56, 0.75))

    assert planned_load("bike", [hour], SNAPSHOT) == pytest.approx(42.9025, rel=TOLERANCE)


def test_the_resolved_numbers_do_not_change_the_load() -> None:
    # The same fractions resolved against an FTP of 250 W (140 to 188) and of 300 W
    # (168 to 225): the load reads only the fractions.
    at_250 = [step(HOUR, range=(0.56, 0.75), resolved=(140, 188))]
    at_300 = [step(HOUR, range=(0.56, 0.75), resolved=(168, 225))]

    assert planned_load("bike", at_250, SNAPSHOT) == planned_load("bike", at_300, SNAPSHOT)


def test_a_repeat_counts_every_round() -> None:
    # Three rounds of 10 min at [0.55, 0.65], middle 0.60: 30 min at 0.60.
    # 0.5 h x 0.36 x 100 = 18.0. One round would be 1/6 h x 0.36 x 100 = 6.0.
    assert planned_load(
        "bike", [repeat(3, step(600, range=(0.55, 0.65)))], SNAPSHOT
    ) == pytest.approx(18.0, rel=TOLERANCE)


def test_a_session_of_fewer_than_thirty_seconds_has_no_load() -> None:
    # No 30-second rolling average fits in 29 seconds: no normalized power (spec 8.2).
    assert planned_load("bike", [step(29, range=(0.56, 0.75))], SNAPSHOT) == 0.0


def test_a_session_of_thirty_seconds_has_a_load() -> None:
    # One rolling average, 0.655. 30 / 3600 h x 0.429025 x 100 = 42.9025 / 120
    # = 0.357520833...
    assert planned_load("bike", [step(30, range=(0.56, 0.75))], SNAPSHOT) == pytest.approx(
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
    session = [step(30, range=(0.45, 0.55)), step(3, range=(0.75, 0.85))]

    assert planned_load("bike", session, SNAPSHOT) == pytest.approx(expected, rel=TOLERANCE)


def test_halves_that_alternate_every_fifteen_seconds_average_to_their_middle() -> None:
    # Four rounds of 15 s at [0.45, 0.55], middle 0.50, and 15 s at [0.85, 0.95], middle
    # 0.90: 120 s. Every 30 seconds in a row hold 15 of each, so every rolling average
    # is (0.50 + 0.90) / 2 = 0.70, and so is the normalized power.
    # Load: 120 / 3600 h x 0.49 x 100 = 49 / 30 = 1.6333...
    rounds = repeat(4, step(15, range=(0.45, 0.55)), step(15, range=(0.85, 0.95)))

    assert planned_load("bike", [rounds], SNAPSHOT) == pytest.approx(49 / 30, rel=TOLERANCE)


def test_the_same_steps_asked_twice_give_the_very_same_number() -> None:
    steps = [step(5 * HOUR, range=(0.56, 0.75))]

    assert planned_load("bike", steps, SNAPSHOT) == planned_load("bike", steps, SNAPSHOT)


def test_steps_that_differ_only_in_resolved_numbers_share_one_remembered_shape() -> None:
    # The shape is (seconds, middle) a step: (3600, 0.655) for both, whatever they resolve to.
    load_of_shape.cache_clear()

    planned_load("bike", [step(HOUR, range=(0.56, 0.75), resolved=(140, 188))], SNAPSHOT)
    planned_load("bike", [step(HOUR, range=(0.56, 0.75), resolved=(168, 225))], SNAPSHOT)

    info = load_of_shape.cache_info()
    assert (info.misses, info.hits, info.currsize) == (1, 1, 1)


def test_a_rides_load_does_not_read_the_snapshot() -> None:
    # The steady hour of above, 42.9025, against a snapshot with no threshold at all.
    no_thresholds = Snapshot(ftp=None, lthr=None)

    assert planned_load("bike", [step(HOUR, range=(0.56, 0.75))], no_thresholds) == (
        planned_load("bike", [step(HOUR, range=(0.56, 0.75))], SNAPSHOT)
    )


# --- a run ---------------------------------------------------------------------------------------

RUN_SNAPSHOT = Snapshot(ftp=None, lthr=None, threshold_pace=270.0)


def run_step(seconds: int, bounds: tuple[float, float]) -> PlannedStep:
    # The resolved paces are never read by the load, so any whole pair will do.
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="threshold_pace",
        range=bounds,
        power_equivalent=None,
        resolved=(300, 330),
    )


def test_a_steady_hour_of_running_scores_its_middle_squared_times_a_hundred() -> None:
    # Middle of [0.80, 0.88]: 0.84. 1 h x 0.84^2 x 100 = 0.7056 x 100 = 70.56.
    assert planned_load("run", [run_step(HOUR, (0.80, 0.88))], RUN_SNAPSHOT) == pytest.approx(
        70.56, rel=TOLERANCE
    )


def test_a_runs_mean_is_weighted_by_seconds() -> None:
    # Middles 0.75, 1.00 and 0.75 over 600, 1,200 and 600 s:
    # mean = (600 x 0.75 + 1,200 x 1.00 + 600 x 0.75) / 2,400 = (450 + 1,200 + 450) / 2,400
    #      = 2,100 / 2,400 = 0.875.
    # Load = 2,400 / 3,600 x 0.875^2 x 100 = 2/3 x 0.765625 x 100 = 51.041666...
    steps = [
        run_step(600, (0.70, 0.80)),
        run_step(1_200, (0.95, 1.05)),
        run_step(600, (0.70, 0.80)),
    ]

    assert planned_load("run", steps, RUN_SNAPSHOT) == pytest.approx(1_225 / 24, rel=TOLERANCE)


def test_a_runs_repeat_counts_every_round() -> None:
    # Two rounds of 900 s at middle 1.00 and 900 s at middle 0.50: 3,600 s;
    # mean = 2 x (900 x 1.00 + 900 x 0.50) / 3,600 = 2,700 / 3,600 = 0.75.
    # Load = 1 h x 0.5625 x 100 = 56.25.
    rounds = repeat(2, run_step(900, (0.95, 1.05)), run_step(900, (0.45, 0.55)))

    assert planned_load("run", [rounds], RUN_SNAPSHOT) == pytest.approx(56.25, rel=TOLERANCE)


def test_a_run_has_no_thirty_second_rule() -> None:
    # 29 s at middle 1.00: 29 / 3,600 h x 1 x 100 = 29 / 36 = 0.80555...
    assert planned_load("run", [run_step(29, (0.95, 1.05))], RUN_SNAPSHOT) == pytest.approx(
        29 / 36, rel=TOLERANCE
    )


def test_a_runs_load_does_not_read_the_threshold_pace() -> None:
    steps = [run_step(HOUR, (0.80, 0.88))]
    faster = Snapshot(ftp=None, lthr=None, threshold_pace=240.0)
    none = Snapshot(ftp=None, lthr=None)

    assert planned_load("run", steps, RUN_SNAPSHOT) == planned_load("run", steps, faster)
    assert planned_load("run", steps, RUN_SNAPSHOT) == planned_load("run", steps, none)


@pytest.mark.parametrize("sport", ["bike", "run", "swim"])
def test_no_steps_is_no_load(sport: str) -> None:
    assert planned_load(sport, [], Snapshot(ftp=None, lthr=None, css=100.0)) == 0.0  # type: ignore[arg-type]


# --- a swim --------------------------------------------------------------------------------------

SWIM_SNAPSHOT = Snapshot(ftp=None, lthr=None, css=100.0)


def swim_step(seconds: int, bounds: tuple[float, float], metres: int | None = None) -> PlannedStep:
    # The resolved paces are never read by the load, so any whole pair will do.
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="css",
        range=bounds,
        power_equivalent=None,
        resolved=(100, 110),
        metres=metres,
    )


# 400 m at CSS + 4 to + 8 s/100 m, 424 s: 400 x (100 + 6) / 100.
BY_DISTANCE = swim_step(424, (4.0, 8.0), metres=400)
# 600 s at CSS + 5 to + 10 s/100 m.
BY_TIME = swim_step(600, (5.0, 10.0))


def test_a_swim_step_by_distance_scores_its_speed_over_css_cubed() -> None:
    # CSS 100 s/100 m. Speed = 400 / 424 m/s; CSS speed = 100 / 100 = 1 m/s.
    # Ratio = 400 / 424 = 50 / 53 = 0.9433962...; ratio^3 = 125,000 / 148,877 = 0.8396193...
    # Load = 424 / 3,600 x 125,000 / 148,877 x 100; with 424 = 8 x 53 and 148,877 = 53^3,
    # = 12,500,000 / (450 x 2,809) = 250,000 / 25,281 = 9.8888493...
    assert planned_load("swim", [BY_DISTANCE], SWIM_SNAPSHOT) == pytest.approx(
        250_000 / 25_281, rel=TOLERANCE
    )


def test_a_swim_step_by_time_covers_its_length_at_the_middle_of_its_offsets() -> None:
    # CSS 100. Middle of (5, 10) is 7.5: a pace of 107.5 s/100 m, so 600 s cover
    # 100 x 600 / 107.5 = 558.139534... m. Speed = 558.139534 / 600 = 40 / 43 m/s;
    # ratio = 40 / 43 x 100 / 100 = 0.9302325...; ratio^3 = 64,000 / 79,507 = 0.8049605...
    # Load = 600 / 3,600 x 64,000 / 79,507 x 100 = 3,200,000 / 238,521 = 13.4160094...
    assert planned_load("swim", [BY_TIME], SWIM_SNAPSHOT) == pytest.approx(
        3_200_000 / 238_521, rel=TOLERANCE
    )


def test_a_swim_of_steps_by_distance_and_by_time_scores_its_average_speed() -> None:
    # CSS 100. Metres: 400 + 24,000 / 43 (558.139534...) = 41,200 / 43 = 958.139534...;
    # seconds: 424 + 600 = 1,024. Speed = 41,200 / 43 / 1,024 = 0.9356831... m/s, and so
    # is the ratio over a CSS speed of 1 m/s; ratio^3 = 0.8191933...
    # Load = 1,024 / 3,600 x 0.8191933... x 100 = 23.3014993...
    expected = 1_024 / 3_600 * (41_200 / 43 / 1_024) ** 3 * 100

    assert planned_load("swim", [BY_DISTANCE, BY_TIME], SWIM_SNAPSHOT) == pytest.approx(
        expected, rel=TOLERANCE
    )
    assert expected == pytest.approx(23.3014993, rel=1e-8)


def test_a_swims_repeat_counts_every_round() -> None:
    # Four rounds of the 400 m step: 1,600 m in 1,696 s, the same ratio 50 / 53 as one;
    # load = 4 x 9.8888493... = 1,000,000 / 25,281 = 39.5553973...
    assert planned_load("swim", [repeat(4, BY_DISTANCE)], SWIM_SNAPSHOT) == pytest.approx(
        1_000_000 / 25_281, rel=TOLERANCE
    )


def test_a_swims_load_reads_the_css() -> None:
    # CSS 80. Pace 80 + 7.5 = 87.5 s/100 m: 600 s cover 100 x 600 / 87.5 = 685.714... m;
    # speed = 8 / 7 m/s; CSS speed = 100 / 80 = 1.25 m/s; ratio = 8 / 7 / 1.25 = 32 / 35.
    # Load = 1/6 x (32 / 35)^3 x 100 = 1/6 x 32,768 / 42,875 x 100 = 12.7378036...,
    # where a CSS of 100 gives 13.4160094... (above).
    slower = Snapshot(ftp=None, lthr=None, css=80.0)

    assert planned_load("swim", [BY_TIME], slower) == pytest.approx(
        100 / 6 * 32_768 / 42_875, rel=TOLERANCE
    )


def test_a_swims_load_needs_the_css() -> None:
    with pytest.raises(ValueError, match="CSS"):
        planned_load("swim", [BY_DISTANCE], Snapshot(ftp=250.0, lthr=160.0))


@pytest.mark.parametrize("bounds", [(-60.0, -50.0), (-50.0, -50.0)])
def test_a_swim_step_by_time_with_no_pace_above_zero_has_no_load(
    bounds: tuple[float, float],
) -> None:
    # CSS 50: the middles -55 and -50 leave paces of -5 and 0 s/100 m.
    with pytest.raises(ValueError, match="pace above zero"):
        planned_load("swim", [swim_step(60, bounds)], Snapshot(ftp=None, lthr=None, css=50.0))


def test_a_swim_step_by_distance_needs_no_pace_of_its_own() -> None:
    # 100 m in 50 s at CSS 50, whatever its offsets: ratio = 100 / 50 x 50 / 100 = 1;
    # load = 50 / 3,600 x 1 x 100 = 25 / 18 = 1.3888...
    one = swim_step(50, (-60.0, -50.0), metres=100)

    assert planned_load("swim", [one], Snapshot(ftp=None, lthr=None, css=50.0)) == pytest.approx(
        25 / 18, rel=TOLERANCE
    )
