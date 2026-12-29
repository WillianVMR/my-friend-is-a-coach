"""Critical power and critical speed as readings, and the curves their fits give (spec 8.2, 8.3).

Every effort is made up, and every expected value is worked out by hand beside it.
"""

from datetime import date

import pytest

from app.athlete import critical_speed, ftp
from app.athlete.critical_speed import Fit, FittedPace, RunEffort, fit_or_why, pace_of, pace_over
from app.athlete.curve import BestEffort
from app.athlete.ftp import (
    NO_CRITICAL_POWER,
    CriticalPower,
    FittedPower,
    critical_power_of,
    shorter_estimate,
    stands_alone,
)

DAY = date(2026, 11, 20)


def rode(watts: dict[int, float]) -> list[BestEffort]:
    return [BestEffort(seconds=seconds, watts=held, day=DAY) for seconds, held in watts.items()]


# Work of 90,000, 162,000 and 234,000 J in 300, 600 and 900 s: 72,000 J more every 300 s,
# 240 W, and 90,000 - 240 x 300 = 18,000 J above it.
ON_A_LINE = {300: 300.0, 600: 270.0, 900: 260.0}


# --- critical power ---------------------------------------------------------------------------


def test_critical_power_is_the_fit_of_the_efforts_from_3_to_15_minutes() -> None:
    # A minute and 20 minutes are no part of the fit.
    found = critical_power_of(rode({60: 600.0, **ON_A_LINE, 1200: 400.0}))

    assert found is not None
    assert (found.critical_power, found.w_prime) == (240.0, 18_000.0)
    assert (found.watts, found.w_prime_joules) == (240, 18_000)
    assert [one.seconds for one in found.efforts] == [300, 600, 900]


def test_critical_power_is_whole_watts_and_joules_a_half_going_up() -> None:
    # Python's own round would give 240 and 0.
    found = CriticalPower(efforts=(), critical_power=240.5, w_prime=0.5)

    assert (found.watts, found.w_prime_joules) == (241, 1)


@pytest.mark.parametrize(
    "seconds",
    [
        pytest.param((180, 900), id="two durations"),
        pytest.param((360, 600, 900), id="the shortest over 5 minutes"),
        pytest.param((180, 300, 600), id="the longest under 12 minutes"),
        pytest.param((), id="no effort"),
    ],
)
def test_there_is_no_critical_power_where_the_fit_may_not_stand_alone(
    seconds: tuple[int, ...],
) -> None:
    efforts = rode({one: 240.0 + 18_000 / one for one in seconds})

    assert not stands_alone(efforts)
    assert critical_power_of(efforts) is None


@pytest.mark.parametrize(
    "watts",
    [
        ON_A_LINE,
        {180: 351.3, 300: 312.8, 420: 290.1, 720: 268.9},
        {240: 330.0, 600: 281.7, 900: 263.2, 1200: 255.0},
    ],
)
def test_critical_power_is_the_estimate_from_shorter_efforts_own(watts: dict[int, float]) -> None:
    efforts = rode(watts)
    found, estimated = critical_power_of(efforts), shorter_estimate(efforts)

    assert found is not None
    assert estimated is not None
    assert (found.critical_power, found.w_prime, found.efforts) == (
        estimated.critical_power,
        estimated.w_prime,
        estimated.efforts,
    )


def test_why_there_is_no_critical_power_names_the_three_conditions() -> None:
    assert NO_CRITICAL_POWER == (
        "Your rides with power of the last 90 days do not reach 3 of the durations from 3 to 15"
        " minutes, one of them 5 minutes or less and one 12 minutes or more, so there is no"
        " critical power to show"
    )


def test_the_fitted_power_is_critical_power_plus_the_work_above_it_over_the_seconds() -> None:
    found = critical_power_of(rode(ON_A_LINE))

    assert found is not None
    # 240 + 18,000 / t, at every duration of the power curve from 300 to 900 s and no other.
    assert ftp.fitted_curve(found) == (
        FittedPower(300, 300),
        FittedPower(360, 290),
        # 282.86.
        FittedPower(420, 283),
        # 277.5: the half goes up.
        FittedPower(480, 278),
        FittedPower(600, 270),
        FittedPower(720, 265),
        FittedPower(900, 260),
    )


# --- critical speed ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("metres", "seconds", "pace"),
    [
        (4000.0, 900, 225),
        # 101,000 / 400 = 252.5: the half goes to the slower. Python's own round gives 252.
        (400.0, 101, 253),
        # 214.29.
        (840.0, 180, 214),
    ],
)
def test_a_pace_is_whole_seconds_per_km_a_half_going_to_the_slower(
    metres: float, seconds: int, pace: int
) -> None:
    assert pace_over(metres, seconds) == pace


def test_no_distance_has_no_pace() -> None:
    assert pace_over(0.0, 180) is None


@pytest.mark.parametrize("speed", [2.5, 3.21, 4.0, 1000 / 252.5, 5.7])
def test_the_two_ways_to_a_pace_round_alike(speed: float) -> None:
    assert pace_over(speed, 1) == pace_of(speed)


def test_the_fitted_distance_is_critical_speed_times_the_seconds_plus_the_distance_above() -> None:
    # On 4 m/s and 120 m: 4 x 240 + 120 = 1,080 m, 2,520 in 600 s, 3,720 in 900.
    found = fit_or_why([RunEffort(s, 4.0 * s + 120.0, DAY) for s in (240, 600, 900)])

    assert isinstance(found, Fit)
    assert found.d_prime_metres == 120
    fitted = critical_speed.fitted_curve(found)
    # From the shortest effort to the longest: not 180 s, nor 1200.
    assert [(one.seconds, round(one.metres, 6), one.pace) for one in fitted] == [
        (240, 1080.0, 222),
        (300, 1320.0, 227),
        (360, 1560.0, 231),
        (420, 1800.0, 233),
        (480, 2040.0, 235),
        (600, 2520.0, 238),
        (720, 3000.0, 240),
        (900, 3720.0, 242),
    ]


def test_a_duration_the_fit_gives_no_distance_at_is_left_out_of_the_fitted_curve() -> None:
    efforts = tuple(RunEffort(seconds, 1.0, DAY) for seconds in (180, 240, 300))
    found = Fit(efforts=efforts, critical_speed=1.0, d_prime=-240.0)

    # -60 m, 0 m and 60 m, and 300 s over 60 m is 5,000 s per km.
    assert critical_speed.fitted_curve(found) == (FittedPace(300, 60.0, 5000),)
