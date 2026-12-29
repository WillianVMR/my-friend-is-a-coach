"""The benchmark rides done, compared along their series: each value worked out by hand.

Every ride is made up. The planned one is the shipped benchmark on an FTP of 250 W: 600 s of
warm-up, 3,600 s at 175 W (70%) and 300 s of cool-down. It is ridden here at one sample a
second.
"""

import dataclasses
import math
from dataclasses import dataclass
from datetime import date, time

import pytest

from app.adaptation.benchmarks import (
    HELD_WITHIN,
    LeftOffCase,
    Ridden,
    SteadyPart,
    ridden,
    series_of,
    steady_hour,
    steady_part,
)
from app.athlete.decoupling import Half, NotMeasured, Steady, assess
from app.methodology.benchmark_rides import shipped
from app.planner.model import PlannedSession, Snapshot
from app.planner.sessions import benchmark_session

NAN = math.nan
PLANNED = benchmark_session(
    shipped().ride, Snapshot(ftp=250, lthr=160), day=date(2026, 11, 14), start=time(17, 30)
)
WATTS = 175


@dataclass(frozen=True)
class Ride:
    time: list[float]
    power: list[float]
    heart_rate: list[float]


def a_ride(
    *,
    first_watts: float = 175.0,
    second_watts: float = 175.0,
    first_bpm: float = 130.0,
    second_bpm: float = 137.0,
    before: int = 0,
    starts: float = 0.0,
) -> Ride:
    """The benchmark ridden, its hour in two halves of 1,800 s. `before` is how many seconds
    without pedalling come before the warm-up."""
    power = (
        [0.0] * before
        + [140.0] * 600
        + [first_watts] * 1800
        + [second_watts] * 1800
        + [125.0] * 300
    )
    heart_rate = (
        [90.0] * before + [110.0] * 600 + [first_bpm] * 1800 + [second_bpm] * 1800 + [120.0] * 300
    )
    return Ride([starts + one for one in range(len(power))], power, heart_rate)


def cut(ride: Ride, seconds: int) -> Ride:
    return Ride(ride.time[:seconds], ride.power[:seconds], ride.heart_rate[:seconds])


def hour(ride: Ride, flagged: tuple[tuple[float, float], ...] = ()) -> Steady | NotMeasured | None:
    return steady_hour(PLANNED.steps, ride.time, ride.power, ride.heart_rate, flagged=flagged)


def measured(ride: Ride) -> Steady:
    found = hour(ride)
    assert isinstance(found, Steady), found
    return found


def case(ride: Ride, flagged: tuple[tuple[float, float], ...] = ()) -> LeftOffCase | None:
    return ridden(hour(ride, flagged), WATTS).left_off


# --- the planned session ------------------------------------------------------------------------


def test_the_steady_part_is_the_sessions_own_watts_and_ftp() -> None:
    assert steady_part(PLANNED) == SteadyPart(watts=175, ftp=250)


def test_only_a_benchmark_has_a_steady_part() -> None:
    another: PlannedSession = dataclasses.replace(PLANNED, template_id="made_up")
    with pytest.raises(ValueError, match="only a benchmark"):
        steady_part(another)


# --- its series ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Series:
    ftp: int
    steady_w: int
    started_on: date
    name: str = ""


PART = SteadyPart(watts=175, ftp=250)
OCTOBER = Series(250, 175, date(2026, 10, 5))
JUNE = Series(250, 175, date(2026, 6, 1))
OTHER_FTP = Series(240, 168, date(2026, 8, 1))


def test_of_two_series_of_the_same_watts_it_is_the_one_started_latest_before() -> None:
    newest_first = [OCTOBER, OTHER_FTP, JUNE]

    assert series_of(PART, date(2026, 11, 14), newest_first) == OCTOBER
    # On the day it started.
    assert series_of(PART, date(2026, 10, 5), newest_first) == OCTOBER
    assert series_of(PART, date(2026, 10, 4), newest_first) == JUNE


def test_a_session_before_every_series_of_its_watts_belongs_to_none() -> None:
    assert series_of(PART, date(2026, 5, 31), [OCTOBER, JUNE]) is None
    assert series_of(PART, date(2026, 11, 14), [OTHER_FTP]) is None
    assert series_of(PART, date(2026, 11, 14), []) is None


def test_the_ftp_and_the_watts_are_both_the_series() -> None:
    """The ride's numbers may change under one FTP, and two FTPs may round to one watt."""
    assert series_of(PART, date(2026, 11, 14), [Series(250, 170, date(2026, 10, 5))]) is None
    assert series_of(PART, date(2026, 11, 14), [Series(251, 175, date(2026, 10, 5))]) is None


def test_of_two_started_on_one_day_it_is_the_first_given() -> None:
    newer, older = (Series(250, 175, date(2026, 10, 5), name) for name in ("newer", "older"))

    assert series_of(PART, date(2026, 11, 14), [newer, older]) is newer


# --- the steady hour ----------------------------------------------------------------------------


def test_the_hour_is_measured_alone() -> None:
    """175/130 then 175/137: 1 - 130/137 = 5.11%. Over the hour, 133.5 bpm at 175 W."""
    found = measured(a_ride())

    assert (found.starts_at, found.ends_at) == (600.0, 4200.0)
    assert (found.first, found.second) == (Half(175.0, 130.0), Half(175.0, 137.0))
    assert found.whole == Half(175.0, 133.5)
    assert found.decoupling_percent == pytest.approx(700 / 137)


def test_the_ride_as_any_other_has_another_stretch() -> None:
    """The cool-down is in it, so it is not the number of the hour."""
    ride = a_ride()

    as_any = assess(ride.time, ride.power, ride.heart_rate)

    assert isinstance(as_any, Steady)
    assert (as_any.starts_at, as_any.ends_at) == (600.0, 4500.0)
    assert as_any.decoupling_percent != pytest.approx(700 / 137, abs=1)


def test_a_recording_that_starts_late_and_a_stop_before_it_move_the_hour() -> None:
    """120 s without pedalling, on a clock that starts at 1,000: from 1,720 to 5,320."""
    found = measured(a_ride(before=120, starts=1000.0))

    assert (found.starts_at, found.ends_at) == (1720.0, 5320.0)
    assert found.whole == Half(175.0, 133.5)


def test_a_pause_in_the_hour_is_no_time() -> None:
    """300 s stopped after its first half: the hour is the same 3,600 s, over 3,900."""
    ride = a_ride()
    paused = Ride(
        [one if one < 2400 else one + 300 for one in ride.time], ride.power, ride.heart_rate
    )

    found = measured(paused)

    assert (found.starts_at, found.ends_at) == (600.0, 4500.0)
    assert (found.first.heart_rate, found.second.heart_rate) == (130.0, 137.0)


def test_a_recording_that_ends_with_the_hour_is_whole_and_one_shorter_than_it_is_not() -> None:
    assert measured(cut(a_ride(), 4200)).ends_at == 4200.0
    assert hour(cut(a_ride(), 3599)) is None


def test_a_flag_outside_the_hour_is_not_its_own() -> None:
    assert isinstance(hour(a_ride(), ((100.0, 120.0), (4200.0, 4210.0))), Steady)
    assert hour(a_ride(), ((4190.0, 4210.0),)) == NotMeasured("holes")


# --- on the line, or why not --------------------------------------------------------------------


def test_a_ride_at_its_watts_is_on_the_line() -> None:
    found = measured(a_ride())

    assert ridden(found, WATTS) == Ridden(steady=found, left_off=None)


@pytest.mark.parametrize(
    ("first", "second", "left_off"),
    [
        # 3% of 175 W is 5.25 W. Rounded, 180.3 is still 180 W.
        (180.25, 180.25, None),
        (180.3, 180.3, "other_watts"),
        (169.75, 169.75, None),
        (169.7, 169.7, "other_watts"),
        # One half off, though the hour's mean, 178 or 172 W, is within 3 W.
        (181.0, 175.0, "other_watts"),
        (175.0, 181.0, "other_watts"),
        (169.0, 175.0, "other_watts"),
        (175.0, 169.0, "other_watts"),
        # One half on the bound and the other at its watts.
        (180.25, 175.0, None),
        (175.0, 169.75, None),
    ],
)
def test_held_at_its_watts_through_both_halves(
    first: float, second: float, left_off: LeftOffCase | None
) -> None:
    assert HELD_WITHIN == 0.03
    found = measured(a_ride(first_watts=first, second_watts=second))

    # What was measured is given all the same.
    assert ridden(found, WATTS) == Ridden(steady=found, left_off=left_off)


def test_a_steady_part_five_minutes_short_is_caught_by_its_first_half() -> None:
    """600 s at 140 W, 3,300 s at 175 W, 300 s at 125 W. The hour placed takes in the last
    300 s of the warm-up: its first half is (300 x 140 + 1,500 x 175) / 1,800 = 169.2 W, 3.3%
    below, while the hour's mean, 172.1 W, is 1.7% below."""
    power = [140.0] * 600 + [175.0] * 3300 + [125.0] * 300
    short = Ride([float(one) for one in range(4200)], power, [130.0] * 4200)

    found = measured(short)

    assert (found.starts_at, found.ends_at) == (300.0, 3900.0)
    assert found.first.power == pytest.approx(304_500 / 1800)
    assert found.second.power == 175.0
    assert found.whole.power == pytest.approx(619_500 / 3600)
    assert ridden(found, WATTS) == Ridden(steady=found, left_off="other_watts")


def test_nothing_measured_has_no_numbers() -> None:
    assert ridden(None, WATTS) == Ridden(steady=None, left_off="cut_short")
    assert ridden(NotMeasured("too_short"), WATTS) == Ridden(steady=None, left_off="too_short")


def test_cut_short_is_said_before_what_is_missing_and_before_the_watts() -> None:
    ride = cut(a_ride(first_watts=220.0), 3599)
    with_holes = dataclasses.replace(ride, heart_rate=[NAN] * 3000 + [130.0] * 599)

    assert case(with_holes) == "cut_short"


def test_holes_are_said_before_a_power_not_steady_and_before_the_watts() -> None:
    """190 then 210 W is 10.5% apart. More than a tenth of the hour has no heart rate."""
    uneven = a_ride(first_watts=190.0, second_watts=210.0)
    with_holes = dataclasses.replace(
        uneven, heart_rate=[NAN if 1000 <= at < 1361 else 130.0 for at in range(4500)]
    )

    assert case(with_holes) == "holes"


def test_a_power_not_steady_is_said_before_the_watts() -> None:
    """190 then 220 W is 15.8% apart, and 205 W on the whole, 17% above 175."""
    assert case(a_ride(first_watts=190.0, second_watts=220.0)) == "not_steady"
    assert case(a_ride(first_watts=205.0, second_watts=205.0)) == "other_watts"
