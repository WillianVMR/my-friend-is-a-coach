"""The swim's CSS proposed from the laps of pool swims, on made-up laps (spec 8.3, 8.4).

Every lap here is made up. The expected values are worked out by hand from the CSS
test's formula, (T400 - T200) / 2 seconds per 100 m.
"""

from datetime import date, timedelta

import pytest

from app.athlete import css_laps
from app.athlete.css_laps import (
    APART_AT_LEAST_PERCENT,
    APART_AT_MOST_PERCENT,
    ASSUMES,
    MARGIN_SHARE,
    MAY_BE_TAKEN,
    NO_FIT_SENTENCES,
    NO_FITS,
    BestLap,
    SwimLap,
    assess,
    assess_on,
    counts_as,
    css_or_why,
    fastest,
    verdict_of,
    whole_seconds,
)
from app.ingestion import check

DAY = date(2026, 6, 30)


def lap(
    metres: float | None,
    seconds: float | None,
    *,
    day: date = DAY,
    pool: float | None = 25.0,
    kind: str = "work",
) -> SwimLap:
    return SwimLap(
        day=day, pool_length_m=pool, kind=kind, distance_m=metres, moving_seconds=seconds
    )


def pair(t400: int, t200: int) -> tuple[BestLap, BestLap]:
    return BestLap(400, t400, DAY), BestLap(200, t200, DAY)


def test_the_tolerances_are_the_laps_probes() -> None:
    assert css_laps.EXACTLY_WITHIN == check.EXACTLY_WITHIN
    assert css_laps.LENGTHS_WITHIN == check.LENGTHS_WITHIN


def test_the_css_is_the_tests_formula() -> None:
    # (360 - 170) / 2 = 95 s per 100 m.
    assert css_or_why(*pair(360, 170)) == 95.0


def test_a_css_stands_on_a_half_second() -> None:
    # (360 - 171) / 2 = 94.5 s per 100 m.
    assert css_or_why(*pair(360, 171)) == 94.5


def test_a_lap_is_taken_in_whole_seconds_a_half_going_up() -> None:
    assert [whole_seconds(s) for s in (359.4, 359.5, 359.6, 170.49)] == [359, 360, 360, 170]
    # 359.5 is 360 and 170.4 is 170: (360 - 170) / 2 = 95.
    found = assess_on([lap(400, 359.5), lap(200, 170.4)], DAY, None)
    assert (found.long, found.short) == (BestLap(400, 360, DAY), BestLap(200, 170, DAY))
    assert found.css == 95.0


@pytest.mark.parametrize(
    ("t400", "t200", "why"),
    [
        # The 200's pace 180 / 2 = 90 against the 400's 360 / 4 = 90: not faster at all.
        (360, 180, "too_alike"),
        # 177 / 2 = 88.5 against 90: faster by 1.5 / 90 = 1.67%, under 2%
        # (200 x 177 = 35,400 > 98 x 360 = 35,280).
        (360, 177, "too_alike"),
        # 158 / 2 = 79 against 90: faster by 11 / 90 = 12.2%, over 12%
        # (200 x 158 = 31,600 < 88 x 360 = 31,680).
        (360, 158, "too_far_apart"),
        # 500 / 2 = 250 against 1200 / 4 = 300: faster by 16.7%. Its CSS, (1200 - 500) / 2
        # = 350, would be out of bounds too, but the guard comes first.
        (1200, 500, "too_far_apart"),
        # (1200 - 560) / 2 = 320 s, above 5:00; 280 against 300 is 6.7% faster.
        (1200, 560, "out_of_bounds"),
        # (180 - 85) / 2 = 47.5 s, below 0:50; 42.5 against 45 is 5.6% faster.
        (180, 85, "out_of_bounds"),
    ],
)
def test_each_guard_gives_its_case(t400: int, t200: int, why: str) -> None:
    assert css_or_why(*pair(t400, t200)) == why


def test_the_margins_ends_are_included() -> None:
    # The 2% end: 200 x 196 = 39,200 = 98 x 400. The 200's pace 196 / 2 = 98 against the
    # 400's 400 / 4 = 100, exactly 2% faster. CSS (400 - 196) / 2 = 102.
    assert css_or_why(*pair(400, 196)) == 102.0
    # The 12% end: 200 x 176 = 35,200 = 88 x 400. CSS (400 - 176) / 2 = 112.
    assert css_or_why(*pair(400, 176)) == 112.0
    # One second either side of each end is refused.
    assert css_or_why(*pair(400, 197)) == "too_alike"
    assert css_or_why(*pair(400, 175)) == "too_far_apart"


def test_the_css_slower_than_the_400s_pace_is_checked_apart() -> None:
    # With no margin, a 200 at the 400's very pace passes the first guard: 200 / 2 = 100
    # against 400 / 4 = 100. The CSS (400 - 200) / 2 = 100 is not slower than 100.
    assert css_or_why(*pair(400, 200), at_least=0) == "not_slower"
    # With any margin above zero it follows from the first guard.
    assert css_or_why(*pair(400, 200)) == "too_alike"


def test_with_no_400_or_no_200_there_is_no_css() -> None:
    long, short = pair(360, 170)
    assert css_or_why(None, short) == "no_400"
    assert css_or_why(None, None) == "no_400"
    assert css_or_why(long, None) == "no_200"


def test_every_case_has_a_fixed_sentence_holding_the_limits() -> None:
    assert set(NO_FIT_SENTENCES) == set(NO_FITS)
    assert f"{APART_AT_LEAST_PERCENT}%" in NO_FIT_SENTENCES["too_alike"]
    assert f"{APART_AT_MOST_PERCENT}%" in NO_FIT_SENTENCES["too_far_apart"]
    assert "0:50 to 5:00" in NO_FIT_SENTENCES["out_of_bounds"]
    assert NO_FIT_SENTENCES["no_400"] == (
        "No pool swim of the last 90 days has a lap of exactly 400 m, so there is no CSS to propose"
    )
    assert "never proposed" in ASSUMES


@pytest.mark.parametrize(
    ("given", "counts"),
    [
        (lap(400, 360), True),
        # Within a quarter of a metre.
        (lap(400.2, 360), True),
        (lap(399.7, 360), False),
        # Not a work lap.
        (lap(400, 360, kind="recovery"), False),
        (lap(400, 360, kind="other"), False),
        # No distance, no moving time, a moving time of zero.
        (lap(None, 360), False),
        (lap(400, None), False),
        (lap(400, 0.0), False),
        # No pool length, or one of zero.
        (lap(400, 360, pool=None), False),
        (lap(400, 360, pool=0.0), False),
        # 400 m is 10 lengths of 40 m and 16 of 25 m; 400 / 33 = 12.12 lengths is not whole.
        (lap(400, 360, pool=40.0), True),
        (lap(400, 360, pool=33.0), False),
        # 400 m in a 33.33 m pool is 12.0012 lengths: whole within a hundredth.
        (lap(400, 360, pool=33.33), True),
    ],
)
def test_which_laps_count(given: SwimLap, counts: bool) -> None:
    assert counts_as(given, 400) is counts


def test_the_fastest_lap_of_each_distance_a_tie_going_to_the_later_swim() -> None:
    earlier, later = DAY - timedelta(days=5), DAY - timedelta(days=1)
    laps = [
        lap(400, 370, day=earlier),
        lap(400, 361, day=earlier),
        lap(400, 361, day=later),
        # Faster, but not a whole number of this pool's lengths.
        lap(400, 300, pool=33.0),
        # Faster, but a rest.
        lap(400, 300, kind="recovery"),
        lap(200, 175, day=earlier),
        lap(100, 60),
    ]

    assert fastest(laps, 400) == BestLap(400, 361, later)
    assert fastest(laps, 200) == BestLap(200, 175, earlier)
    assert fastest(laps, 800) is None


def test_only_the_last_90_days_are_read() -> None:
    # The 90 days that end DAY start 89 days before it.
    first = DAY - timedelta(days=89)
    laps = [
        lap(400, 360, day=first),
        lap(200, 170, day=first),
        lap(400, 300, day=first - timedelta(days=1)),
        lap(200, 140, day=first - timedelta(days=1)),
    ]

    found = assess_on(laps, DAY, None)

    assert (found.long, found.short) == (BestLap(400, 360, first), BestLap(200, 170, first))
    assert found.css == 95.0
    assert assess_on(laps, DAY + timedelta(days=1), None).no_fit == "no_400"


@pytest.mark.parametrize(
    ("css", "in_force", "verdict"),
    [
        # 95 against 98: 100 x 6 = 600 > 2 x 196 = 392 in half seconds: faster.
        (95.0, 98.0, "faster"),
        # 98 against 100: 100 x 4 = 400 <= 2 x 200 = 400, the end included: in line.
        (98.0, 100.0, "in_line"),
        # 97.5 against 100: 100 x 5 = 500 > 400: faster.
        (97.5, 100.0, "faster"),
        # 102 against 100: in line, the end included; 102.5 slower.
        (102.0, 100.0, "in_line"),
        (102.5, 100.0, "slower"),
    ],
)
def test_the_verdict_against_the_css_in_force(css: float, in_force: float, verdict: str) -> None:
    assert verdict_of(css, in_force) == verdict


def test_the_assessment() -> None:
    long, short = pair(360, 171)

    candidate = assess(long, short, None)
    assert (candidate.css, candidate.verdict, candidate.share) == (94.5, "candidate", None)
    assert candidate.verdict in MAY_BE_TAKEN

    faster = assess(long, short, 100.0)
    assert (faster.css, faster.verdict) == (94.5, "faster")
    assert faster.share == (94.5 - 100) / 100
    assert faster.verdict in MAY_BE_TAKEN

    slower = assess(long, short, 90.0)
    assert slower.verdict == "slower"
    assert slower.verdict not in MAY_BE_TAKEN
    assert "in_line" not in MAY_BE_TAKEN

    none = assess(None, short, 100.0)
    assert (none.css, none.share, none.verdict, none.no_fit) == (None, None, "no_fit", "no_400")
    assert none.in_force == 100.0
    assert MARGIN_SHARE == 0.02
