"""A planned week's shares of time in the three zones (`app/planner/shares.py`, spec 8.1, 11.1).

The distribution is made up: low 70% to 90%, moderate 0% to 10%, high 5% to
25%, targets 80%, 5% and 15% (summing to 1); a week is short under 4 hours,
14,400 s, and may then miss a bound by 15 minutes, 900 s. Every number is
worked out by hand beside it.
"""

from app.methodology.schema import Distribution
from app.planner.shares import ZoneAgainst, ZoneShare, shares_against, shares_alone
from app.planner.zones import TimeInZones

DISTRIBUTION = Distribution.model_validate(
    {
        "basis": "time_in_zone",
        "scope": "week",
        "zones": {
            "low": {"target": 0.80, "min": 0.70, "max": 0.90},
            "moderate": {"target": 0.05, "min": 0.00, "max": 0.10},
            "high": {"target": 0.15, "min": 0.05, "max": 0.25},
        },
        "short_week": {"under": "4h", "tolerance": "15m"},
    }
)


def low(seconds: int, total: int, *, below_min: bool = False) -> ZoneAgainst:
    return ZoneAgainst(
        zone="low",
        seconds=seconds,
        share=seconds / total,
        target=0.80,
        min=0.70,
        max=0.90,
        below_min=below_min,
        above_max=False,
    )


def moderate(seconds: int, total: int) -> ZoneAgainst:
    return ZoneAgainst(
        zone="moderate",
        seconds=seconds,
        share=seconds / total,
        target=0.05,
        min=0.00,
        max=0.10,
        below_min=False,
        above_max=False,
    )


def high(seconds: int, total: int, *, above_max: bool = False) -> ZoneAgainst:
    return ZoneAgainst(
        zone="high",
        seconds=seconds,
        share=seconds / total,
        target=0.15,
        min=0.05,
        max=0.25,
        below_min=False,
        above_max=above_max,
    )


def test_a_week_inside_every_bound() -> None:
    # 5 hours, 18,000 s, not short: low 14,400 s is 0.80, moderate 900 s is
    # 0.05, high 2,700 s is 0.15, each inside its min and max.
    shares = shares_against(TimeInZones(low=14_400, moderate=900, high=2_700), DISTRIBUTION)
    assert shares == (low(14_400, 18_000), moderate(900, 18_000), high(2_700, 18_000))
    assert shares is not None
    assert [one.within for one in shares] == [True, True, True]
    assert [one.verdict for one in shares] == ["within", "within", "within"]
    assert [one.share for one in shares] == [0.80, 0.05, 0.15]


def test_a_zone_under_its_min_by_one_second_in_a_normal_week() -> None:
    # 12,599 + 1,500 + 3,901 = 18,000 s, not short. Low's min is 0.70 x 18,000
    # = 12,600 s: 12,599 s misses it by one second. Moderate 1,500 s is at most
    # 1,800 s; high 3,901 s is from 900 s to 4,500 s.
    shares = shares_against(TimeInZones(low=12_599, moderate=1_500, high=3_901), DISTRIBUTION)
    assert shares == (
        low(12_599, 18_000, below_min=True),
        moderate(1_500, 18_000),
        high(3_901, 18_000),
    )
    assert shares is not None
    assert [one.within for one in shares] == [False, True, True]
    # The verdict says which bound it misses.
    assert [one.verdict for one in shares] == ["below_min", "within", "within"]


def test_a_zone_over_its_max_by_one_second_in_a_normal_week() -> None:
    # 13,000 + 499 + 4,501 = 18,000 s. High's max is 0.25 x 18,000 = 4,500 s.
    # Low 13,000 s is from 12,600 s to 16,200 s; moderate 499 s at most 1,800 s.
    shares = shares_against(TimeInZones(low=13_000, moderate=499, high=4_501), DISTRIBUTION)
    assert shares == (
        low(13_000, 18_000),
        moderate(499, 18_000),
        high(4_501, 18_000, above_max=True),
    )
    assert shares is not None
    assert [one.verdict for one in shares] == ["within", "within", "above_max"]


def test_a_short_week_may_miss_by_the_tolerance() -> None:
    # 8,399 + 1,000 + 2,601 = 12,000 s, under 14,400 s: short. Low's min is
    # 0.70 x 12,000 = 8,400 s; 8,399 s misses it by one second, inside the
    # 900 s the tolerance allows (8,400 - 900 = 7,500 s).
    shares = shares_against(TimeInZones(low=8_399, moderate=1_000, high=2_601), DISTRIBUTION)
    assert shares == (low(8_399, 12_000), moderate(1_000, 12_000), high(2_601, 12_000))


def test_a_short_week_missing_by_more_than_the_tolerance_is_not_within() -> None:
    # 7,499 + 1,000 + 3,501 = 12,000 s, short. Low's least is 8,400 - 900 =
    # 7,500 s: 7,499 s is one second under. High 3,501 s is over 0.25 x 12,000
    # = 3,000 s, but within 3,000 + 900 = 3,900 s.
    shares = shares_against(TimeInZones(low=7_499, moderate=1_000, high=3_501), DISTRIBUTION)
    assert shares == (
        low(7_499, 12_000, below_min=True),
        moderate(1_000, 12_000),
        high(3_501, 12_000),
    )


def test_a_week_of_exactly_under_is_not_short() -> None:
    # 10,079 + 1,000 + 3,321 = 14,400 s, exactly 4 hours: not short (strictly
    # under, spec 11.1). Low's min is 0.70 x 14,400 = 10,080 s: one second short,
    # and no tolerance. High 3,321 s is from 720 s to 3,600 s.
    shares = shares_against(TimeInZones(low=10_079, moderate=1_000, high=3_321), DISTRIBUTION)
    assert shares == (
        low(10_079, 14_400, below_min=True),
        moderate(1_000, 14_400),
        high(3_321, 14_400),
    )


def test_a_week_one_second_longer_than_under_is_not_short() -> None:
    # 10,080 + 1,000 + 3,321 = 14,401 s, one second over 4 hours: not short.
    # Low's min is 0.70 x 14,401 = 10,080.7 s: 10,080 s misses it by 0.7 s,
    # which a short week's 900 s would have let in. High 3,321 s is at most
    # 0.25 x 14,401 = 3,600.25 s.
    shares = shares_against(TimeInZones(low=10_080, moderate=1_000, high=3_321), DISTRIBUTION)
    assert shares == (
        low(10_080, 14_401, below_min=True),
        moderate(1_000, 14_401),
        high(3_321, 14_401),
    )


def test_exactly_on_a_bound_is_within() -> None:
    # 12,600 + 1,800 + 3,600 = 18,000 s. Low is 0.70 x 18,000 = 12,600 s, on its
    # min; moderate 0.10 x 18,000 = 1,800 s, on its max. 0.70 x 18,000 in floats
    # may miss 12,600 by a rounding error; the allowance on a bound keeps it on.
    shares = shares_against(TimeInZones(low=12_600, moderate=1_800, high=3_600), DISTRIBUTION)
    assert shares == (low(12_600, 18_000), moderate(1_800, 18_000), high(3_600, 18_000))


def test_a_week_with_no_planned_time_has_no_shares() -> None:
    nothing = TimeInZones(low=0, moderate=0, high=0)
    assert shares_against(nothing, DISTRIBUTION) is None
    assert shares_alone(nothing) is None


def test_the_shares_alone() -> None:
    # 3,600 + 0 + 1,200 = 4,800 s: 3,600 / 4,800 = 0.75, 0, 1,200 / 4,800 = 0.25.
    assert shares_alone(TimeInZones(low=3_600, moderate=0, high=1_200)) == (
        ZoneShare(zone="low", seconds=3_600, share=0.75),
        ZoneShare(zone="moderate", seconds=0, share=0.0),
        ZoneShare(zone="high", seconds=1_200, share=0.25),
    )
