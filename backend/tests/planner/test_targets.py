"""A target against the thresholds of its day, in whole watts or beats (spec 10.2 step 7).

Each end is the threshold times its fraction, to the nearest whole number, a
half going up; a product within 1e-6 of a half counts as the half. Every number
is made up.
"""

import pytest

from app.planner.model import Snapshot
from app.planner.targets import nearest_whole, resolve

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
