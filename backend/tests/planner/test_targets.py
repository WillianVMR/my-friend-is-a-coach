"""A target against the thresholds of its day, in whole numbers (spec 10.2 step 7).

Against FTP or LTHR each end is the threshold times its fraction; against
threshold pace, the pace divided by its fraction, the high fraction first;
against CSS, the CSS plus its offset. Each goes to the nearest whole number, a
half going up; a value within 1e-6 of a half counts as the half. Every number
is made up.
"""

import pytest

from app.planner.model import Snapshot
from app.planner.targets import nearest_whole, resolve, seconds_by_distance

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0)


def test_an_ftp_target_resolves_to_whole_watts() -> None:
    # 250 x 0.55 = 137.5, a half, up to 138; 250 x 0.65 = 162.5, up to 163.
    assert resolve("ftp", (0.55, 0.65), SNAPSHOT) == (138, 163)


def test_an_lthr_target_resolves_to_whole_beats_per_minute() -> None:
    # 160 x 0.70 = 112; 160 x 0.80 = 128.
    assert resolve("lthr", (0.70, 0.80), SNAPSHOT) == (112, 128)


def test_an_lthr_target_is_resolved_against_the_lthr_and_not_the_ftp() -> None:
    # 160 x 0.90 = 144 and 160 x 0.95 = 152, where the FTP would give 225 and 237.5.
    assert resolve("lthr", (0.90, 0.95), SNAPSHOT) == (144, 152)


def test_a_half_goes_up() -> None:
    # 250 x 1.01 = 252.5 on paper and in floating point: up to 253, where rounding
    # a half to even would give 252.
    assert resolve("ftp", (1.01, 1.01), SNAPSHOT) == (253, 253)


def test_a_product_a_hair_under_a_half_through_float_noise_counts_as_the_half() -> None:
    # 300 x 0.205 = 61.5 on paper, 61.49999999999999 in floating point: up to 62.
    assert resolve("ftp", (0.205, 0.205), Snapshot(ftp=300.0, lthr=None)) == (62, 62)


def test_a_product_a_hair_over_a_half_through_float_noise_goes_up() -> None:
    # 300 x 0.035 = 10.5 on paper, 10.500000000000002 in floating point: up to 11.
    assert resolve("ftp", (0.035, 0.035), Snapshot(ftp=300.0, lthr=None)) == (11, 11)


def test_a_product_short_of_a_half_by_more_than_the_tolerance_goes_down() -> None:
    # 252.4999 is 1e-4 under the half, more than 1e-6: down to 252.
    assert nearest_whole(252.4999) == 252


def test_a_product_short_of_a_half_by_less_than_the_tolerance_counts_as_the_half() -> None:
    # 252.4999995 is 5e-7 under the half, within 1e-6: up to 253.
    assert nearest_whole(252.4999995) == 253


@pytest.mark.parametrize(
    ("product", "whole"),
    [(252.0, 252), (252.2, 252), (252.7, 253), (252.9999999, 253)],
)
def test_a_product_away_from_a_half_goes_to_the_nearest_whole_number(
    product: float, whole: int
) -> None:
    assert nearest_whole(product) == whole


def test_a_target_needs_the_threshold_of_its_anchor_and_none_is_resolved_without_it() -> None:
    assert resolve("ftp", (0.55, 0.65), Snapshot(ftp=None, lthr=160.0)) is None
    assert resolve("lthr", (0.70, 0.80), Snapshot(ftp=250.0, lthr=None)) is None


# --- a run against threshold pace, a swim against CSS ---------------------------------------

RUN_AND_SWIM = Snapshot(ftp=None, lthr=None, threshold_pace=270.0, css=100.0)


def test_a_threshold_pace_target_resolves_to_whole_seconds_per_kilometre_faster_end_first() -> None:
    # 270 / 0.88 = 306.818..., to 307; 270 / 0.80 = 337.5, a half, up to 338.
    # The high fraction is the faster pace, the smaller number, so it comes first.
    assert resolve("threshold_pace", (0.80, 0.88), RUN_AND_SWIM) == (307, 338)


def test_a_threshold_pace_target_above_threshold_speed_is_faster_than_the_threshold_pace() -> None:
    # 270 / 1.05 = 257.142..., to 257; 270 / 0.95 = 284.210..., to 284.
    assert resolve("threshold_pace", (0.95, 1.05), RUN_AND_SWIM) == (257, 284)


def test_a_css_target_resolves_to_whole_seconds_per_100_metres() -> None:
    # 100 + 2 = 102; 100 + 6 = 106.
    assert resolve("css", (2.0, 6.0), RUN_AND_SWIM) == (102, 106)


def test_a_css_target_faster_than_css_goes_below_it_and_a_half_goes_up() -> None:
    # 97.5 - 3 = 94.5, a half, up to 95; 97.5 + 0 = 97.5, up to 98.
    assert resolve("css", (-3.0, 0.0), Snapshot(ftp=None, lthr=None, css=97.5)) == (95, 98)


def test_a_run_or_a_swim_target_needs_its_own_threshold() -> None:
    bike_only = Snapshot(ftp=250.0, lthr=160.0)
    assert resolve("threshold_pace", (0.80, 0.88), bike_only) is None
    assert resolve("css", (2.0, 6.0), bike_only) is None
    # Each its own: a CSS does not resolve a run, nor a threshold pace a swim.
    assert resolve("threshold_pace", (0.80, 0.88), Snapshot(ftp=None, lthr=None, css=100.0)) is None
    assert resolve("css", (2.0, 6.0), Snapshot(ftp=None, lthr=None, threshold_pace=270.0)) is None


def test_a_bike_target_is_not_resolved_against_a_pace_or_a_css() -> None:
    assert resolve("ftp", (0.55, 0.65), RUN_AND_SWIM) is None
    assert resolve("lthr", (0.70, 0.80), RUN_AND_SWIM) is None


@pytest.mark.parametrize(
    ("value", "whole"),
    [
        # Below zero a half goes up too, towards the larger number: -2.5 to -2.
        (-2.5, -2),
        # 5e-7 short of the half -2.5, within the tolerance: the half, so -2.
        (-2.5000005, -2),
        (-2.6, -3),
        (-2.4, -2),
        (-0.5, 0),
        (0.0, 0),
    ],
)
def test_nearest_whole_rounds_a_half_up_below_zero_too(value: float, whole: int) -> None:
    assert nearest_whole(value) == whole


# --- the time of a swim step by distance --------------------------------------------------------


def test_a_swim_step_by_distance_takes_its_metres_at_the_middle_of_its_offsets() -> None:
    # Middle of (4, 8) is 6: a pace of 100 + 6 = 106 s/100 m; 400 x 106 / 100 = 424 s.
    assert seconds_by_distance(400, (4.0, 8.0), 100.0) == 424


def test_a_swim_step_faster_than_css_takes_less_than_its_css_time() -> None:
    # Middle of (-3, 0) is -1.5: a pace of 97.5 - 1.5 = 96.0 s/100 m;
    # 100 x 96.0 / 100 = 96 s.
    assert seconds_by_distance(100, (-3.0, 0.0), 97.5) == 96


def test_a_swim_steps_time_goes_to_the_nearest_second_a_half_going_up() -> None:
    # Middle of (0, 0) is 0: 25 x 102 / 100 = 25.5 s, up to 26.
    assert seconds_by_distance(25, (0.0, 0.0), 102.0) == 26
    # Middle of (1, 2) is 1.5: 50 x 101.5 / 100 = 50.75 s, to 51; and
    # 50 x 100.4 / 100 = 50.2 s with (0.4, 0.4), to 50.
    assert seconds_by_distance(50, (1.0, 2.0), 100.0) == 51
    assert seconds_by_distance(50, (0.4, 0.4), 100.0) == 50
