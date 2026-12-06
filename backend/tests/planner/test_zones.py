"""The zone of a target, and the time a plan spends in each zone (spec 8.1).

A step's zone is that of the middle of its target range, (low + high) / 2,
against its own anchor's boundaries: for FTP, low up to 0.75 and moderate up to
1.00; for LTHR, low under 0.90 and moderate under 1.00; for threshold pace,
low up to 0.88 and moderate up to 1.00; for CSS, an offset in seconds per
100 m, low above 6, moderate from 6 to 0 and high under 0. Every number is
made up.
"""

from dataclasses import replace

import pytest

from app.planner.model import Anchor, PlannedStep
from app.planner.zones import TimeInZones, Zone, time_in_zones, zone_of
from tests.planner.plans import lthr_step, repeat, session, step


@pytest.mark.parametrize(
    ("fraction", "zone"),
    [
        # Middles 0.60, 0.75 (on the boundary), 0.85, 1.00 (on the boundary), 1.13.
        ((0.55, 0.65), "low"),
        ((0.75, 0.75), "low"),
        ((0.80, 0.90), "moderate"),
        ((1.00, 1.00), "moderate"),
        ((1.06, 1.20), "high"),
    ],
)
def test_the_zone_of_an_ftp_target_is_that_of_its_middle(
    fraction: tuple[float, float], zone: Zone
) -> None:
    assert zone_of("ftp", fraction) == zone


@pytest.mark.parametrize(
    ("fraction", "zone"),
    [
        # Middles 0.75, 0.89, 0.90 (on the boundary), 0.95, 1.00 (on the boundary).
        ((0.70, 0.80), "low"),
        ((0.89, 0.89), "low"),
        ((0.90, 0.90), "moderate"),
        ((0.92, 0.98), "moderate"),
        ((1.00, 1.00), "high"),
    ],
)
def test_the_zone_of_an_lthr_target_is_that_of_its_middle(
    fraction: tuple[float, float], zone: Zone
) -> None:
    assert zone_of("lthr", fraction) == zone


def test_an_ftp_range_whose_middle_is_on_the_first_boundary_is_low() -> None:
    # (0.74 + 0.76) / 2 = 0.75, and low is up to 0.75 included.
    assert zone_of("ftp", (0.74, 0.76)) == "low"


def test_an_ftp_range_whose_middle_is_on_the_second_boundary_is_moderate() -> None:
    # (0.95 + 1.05) / 2 = 1.00, and moderate is up to 1.00 included.
    assert zone_of("ftp", (0.95, 1.05)) == "moderate"


def test_an_lthr_range_whose_middle_is_on_the_first_boundary_is_moderate() -> None:
    # (0.85 + 0.95) / 2 = 0.90 on paper, 0.8999999999999999 in floating point;
    # within 1e-9 of 0.90 it is on it, and low is under 0.90 only.
    assert zone_of("lthr", (0.85, 0.95)) == "moderate"


def test_an_lthr_range_whose_middle_is_on_the_second_boundary_is_high() -> None:
    # (0.95 + 1.05) / 2 = 1.00, and moderate is under 1.00 only.
    assert zone_of("lthr", (0.95, 1.05)) == "high"


@pytest.mark.parametrize(
    ("anchor", "fraction", "zone"),
    [
        # A millionth past each boundary is past it: 0.750001, 1.000001, 0.899999, 0.999999.
        ("ftp", (0.750001, 0.750001), "moderate"),
        ("ftp", (1.000001, 1.000001), "high"),
        ("lthr", (0.899999, 0.899999), "low"),
        ("lthr", (0.999999, 0.999999), "moderate"),
    ],
)
def test_a_middle_just_off_a_boundary_is_not_on_it(
    anchor: Anchor, fraction: tuple[float, float], zone: Zone
) -> None:
    assert zone_of(anchor, fraction) == zone


def test_an_lthr_step_is_zoned_by_its_heart_rate_and_not_its_power_equivalent() -> None:
    # Middle of the LTHR range 0.95: moderate. The power equivalent's middle, 0.60,
    # would be low for FTP.
    assert zone_of("lthr", (0.92, 0.98)) == "moderate"


def test_the_time_in_zones_adds_each_steps_seconds_to_its_zone_with_repeats_unrolled() -> None:
    steps = (
        step(600, kind="warmup", range=(0.55, 0.65)),
        repeat(
            4,
            step(240, range=(1.06, 1.20)),
            step(180, kind="recovery", range=(0.50, 0.55)),
        ),
        step(300, range=(0.88, 0.94)),
        lthr_step(900, range=(0.92, 0.98)),
        step(600, kind="cooldown", range=(0.50, 0.60)),
    )

    # low: 600 + 4 x 180 + 600 = 1,920; moderate: 300 + 900 = 1,200; high: 4 x 240 = 960.
    assert time_in_zones(steps) == TimeInZones(low=1_920, moderate=1_200, high=960)
    # 1,920 + 1,200 + 960 = 4,080.
    assert time_in_zones(steps).total == 4_080


def test_the_time_in_zones_of_several_sessions_is_the_sum_of_their_steps() -> None:
    sessions = (
        session(step(3_600, range=(0.55, 0.65))),
        session(step(1_200, range=(1.06, 1.20))),
    )

    zones = time_in_zones(item for planned in sessions for item in planned.steps)

    assert zones == TimeInZones(low=3_600, moderate=0, high=1_200)


def test_no_steps_spend_no_time_in_any_zone() -> None:
    assert time_in_zones(()) == TimeInZones(low=0, moderate=0, high=0)


def test_the_time_in_one_zone_is_read_by_its_name() -> None:
    zones = TimeInZones(low=10, moderate=20, high=30)

    assert [zones.seconds(zone) for zone in ("low", "moderate", "high")] == [10, 20, 30]


# --- a run against threshold pace ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("bounds", "zone"),
    [
        # Middles 0.75, 0.88 (on the boundary), 0.94, 1.00 (on the boundary), 1.05.
        ((0.70, 0.80), "low"),
        ((0.88, 0.88), "low"),
        ((0.90, 0.98), "moderate"),
        ((1.00, 1.00), "moderate"),
        ((1.00, 1.10), "high"),
        # A millionth either side of each boundary: 0.879999 and 0.880001,
        # 0.999999 and 1.000001.
        ((0.879999, 0.879999), "low"),
        ((0.880001, 0.880001), "moderate"),
        ((0.999999, 0.999999), "moderate"),
        ((1.000001, 1.000001), "high"),
        # (0.83 + 0.93) / 2 = 0.88 and (0.95 + 1.05) / 2 = 1.00: on the boundaries.
        ((0.83, 0.93), "low"),
        ((0.95, 1.05), "moderate"),
    ],
)
def test_the_zone_of_a_threshold_pace_target_is_that_of_its_middle(
    bounds: tuple[float, float], zone: Zone
) -> None:
    assert zone_of("threshold_pace", bounds) == zone


def test_a_threshold_pace_range_on_the_first_boundary_on_paper_is_on_it_in_floating_point() -> None:
    # (0.64 + 1.12) / 2 = 0.88 on paper, 0.8800000000000001 in floating point;
    # within 1e-9 of 0.88 it is on it, and low is up to 0.88 included.
    assert zone_of("threshold_pace", (0.64, 1.12)) == "low"


# --- a swim against CSS -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("bounds", "zone"),
    [
        # Middles in seconds per 100 m from CSS: 10, 6 (on the boundary), 4, 0
        # (on the boundary), -2.
        ((8.0, 12.0), "low"),
        ((6.0, 6.0), "moderate"),
        ((2.0, 6.0), "moderate"),
        ((0.0, 0.0), "moderate"),
        ((-3.0, -1.0), "high"),
        # (4 + 8) / 2 = 6 and (-3 + 3) / 2 = 0: on the boundaries.
        ((4.0, 8.0), "moderate"),
        ((-3.0, 3.0), "moderate"),
        # A millionth either side of each boundary: 6.000001 and 5.999999,
        # 0.000001 and -0.000001.
        ((6.000001, 6.000001), "low"),
        ((5.999999, 5.999999), "moderate"),
        ((0.000001, 0.000001), "moderate"),
        ((-0.000001, -0.000001), "high"),
        # Within 1e-9 of a boundary is on it: 6 + 5e-10 and 0 - 5e-10.
        ((6.0000000005, 6.0000000005), "moderate"),
        ((-0.0000000005, -0.0000000005), "moderate"),
    ],
)
def test_the_zone_of_a_css_target_is_that_of_the_middle_of_its_offsets(
    bounds: tuple[float, float], zone: Zone
) -> None:
    assert zone_of("css", bounds) == zone


def test_a_run_and_a_swim_count_their_steps_time_in_their_zones() -> None:
    run = PlannedStep(
        kind="work",
        seconds=1_200,
        anchor="threshold_pace",
        range=(0.95, 1.05),
        power_equivalent=None,
        resolved=(257, 284),
    )
    easy_run = replace(run, seconds=600, range=(0.70, 0.80), resolved=(338, 386))
    swim = replace(run, seconds=424, anchor="css", range=(4.0, 8.0), resolved=(104, 108))
    fast_swim = replace(swim, seconds=90, range=(-3.0, -1.0), resolved=(97, 99))

    # Run: 600 s low (middle 0.75) + 1,200 s moderate (middle 1.00).
    assert time_in_zones([easy_run, run]) == TimeInZones(low=600, moderate=1_200, high=0)
    # Swim: 424 s moderate (middle 6) + 4 x 90 = 360 s high (middle -2).
    assert time_in_zones([swim, repeat(4, fast_swim)]) == TimeInZones(low=0, moderate=424, high=360)
