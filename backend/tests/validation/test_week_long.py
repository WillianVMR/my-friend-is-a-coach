"""The long session's share of the week: W-LONG (spec 9.2, 11.1).

The made-up file (`tests.methodology.documents`) gives the bike a long
session of at most 0.4 of the week's planned time, unless a test changes it.
Every number is made up.
"""

from datetime import time
from pathlib import Path
from typing import Any

import pytest

from app.validation.week import long_session_sessions_min
from tests.validation.weeks import (
    HOUR,
    MONDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    check,
    context,
    high,
    low,
    methodology,
    planned,
    ride,
)

SIX = time(6, 0)


def test_a_week_of_no_session_has_nothing_to_check(tmp_path: Path) -> None:
    assert check(planned(), context(methodology(tmp_path)), "W-LONG") == []


def test_a_long_session_exactly_on_the_share_passes(tmp_path: Path) -> None:
    # 2 h of 2 h + 1 h 30 min + 1 h 30 min = 5 h: 7,200 of 18,000 s, 0.4 exactly.
    week = planned(
        ride(low(2 * HOUR), day=MONDAY),
        ride(low(5_400), day=TUESDAY),
        ride(low(5_400), day=WEDNESDAY),
    )

    assert check(week, context(methodology(tmp_path)), "W-LONG") == []


def test_a_long_session_one_second_over_the_share_fails_with_its_share(tmp_path: Path) -> None:
    # 7,201 + 5,400 + 5,399 = 18,000 s; the most is 0.4 x 18,000 = 7,200 s, and
    # 7,201 s is one second over it: measured 7,201 / 18,000, bound 0.4.
    week = planned(
        ride(low(7_201), day=MONDAY),
        ride(low(5_400), day=TUESDAY),
        ride(low(5_399), day=WEDNESDAY),
    )

    assert check(week, context(methodology(tmp_path)), "W-LONG") == [
        ("above_max", MONDAY, SIX, 7_201 / 18_000, 0.4)
    ]


def test_a_week_of_fewer_sessions_than_the_share_can_be_met_by_is_not_checked(
    tmp_path: Path,
) -> None:
    # Two sessions cannot each be at most 0.4 of the week: 1 / 0.4 = 2.5, so
    # three are needed. 9 h of 10 h is 0.9, and is not reported.
    week = planned(ride(low(9 * HOUR), day=MONDAY), ride(low(HOUR), day=TUESDAY))

    assert check(week, context(methodology(tmp_path)), "W-LONG") == []


def test_a_key_session_is_not_a_long_session_whatever_its_share(tmp_path: Path) -> None:
    # A key session of 3 h of 3 h + 1 h + 1 h = 5 h is 0.6, and is not reported;
    # each easy hour is 0.2, under 0.4.
    week = planned(
        ride(high(3 * HOUR), day=TUESDAY, key=True, category="high"),
        ride(low(HOUR), day=WEDNESDAY),
        ride(low(HOUR), day=THURSDAY),
    )

    assert check(week, context(methodology(tmp_path)), "W-LONG") == []


def test_every_session_above_the_share_is_reported_in_time_order(tmp_path: Path) -> None:
    # 2 h + 2 h + a key session of 30 min = 4 h 30 min, 16,200 s. Each easy
    # 2 h is 7,200 / 16,200 = 4 / 9, about 0.44, above 0.4.
    week = planned(
        ride(low(2 * HOUR), day=THURSDAY),
        ride(high(1_800), day=WEDNESDAY, key=True, category="high"),
        ride(low(2 * HOUR), day=TUESDAY),
    )

    assert check(week, context(methodology(tmp_path)), "W-LONG") == [
        ("above_max", TUESDAY, SIX, 7_200 / 16_200, 0.4),
        ("above_max", THURSDAY, SIX, 7_200 / 16_200, 0.4),
    ]


def test_the_share_is_the_weeks_own_phases(tmp_path: Path) -> None:
    # The build phase allows 0.5. 2 h 30 min of 2 h 30 min + 1 h 30 min + 1 h =
    # 5 h is 9,000 / 18,000 = 0.5: on the build's share, above the base's 0.4.
    def build_allows_half(data: dict[str, Any]) -> None:
        data["phases"]["build"] = {
            "weeks": 2,
            "fill_sessions": {"long_session": {"bike": {"max_share_of_week": 0.5}}},
        }

    loaded = methodology(tmp_path, build_allows_half)
    sessions = (
        ride(low(9_000), day=MONDAY),
        ride(low(5_400), day=TUESDAY),
        ride(low(HOUR), day=WEDNESDAY),
    )

    assert check(planned(*sessions, phase="build"), context(loaded), "W-LONG") == []
    assert check(planned(*sessions, phase="base"), context(loaded), "W-LONG") == [
        ("above_max", MONDAY, SIX, 9_000 / 18_000, 0.4)
    ]


def test_a_sport_the_phase_gives_no_long_session_is_not_checked(tmp_path: Path) -> None:
    # The file names no long session, so no phase does: 9 h of 9 h + 1 h + 1 h
    # is about 0.82, and is not reported.
    def no_long_session(data: dict[str, Any]) -> None:
        data["fill_sessions"]["long_session"] = {}

    week = planned(
        ride(low(9 * HOUR), day=MONDAY),
        ride(low(HOUR), day=TUESDAY),
        ride(low(HOUR), day=WEDNESDAY),
    )

    assert check(week, context(methodology(tmp_path, no_long_session)), "W-LONG") == []


@pytest.mark.parametrize(
    ("share", "sessions"),
    [
        (0.25, 4),  # 1 / 0.25 = 4, whole
        (0.4, 3),  # 1 / 0.4 = 2.5, up to 3
        (0.5, 2),  # 1 / 0.5 = 2, whole
        (1.0, 1),  # 1 / 1 = 1, whole
    ],
)
def test_the_fewest_sessions_a_share_is_checked_with(share: float, sessions: int) -> None:
    assert long_session_sessions_min(share) == sessions
