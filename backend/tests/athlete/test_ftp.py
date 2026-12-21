"""The FTP estimate, its cross-check and the verdict (spec 8.2).

Every effort here is made up. Each expected value is worked out from the
definition in the comment beside it.
"""

import math
from collections.abc import Mapping, Sequence
from datetime import date

import pytest

from app.athlete.curve import BestEffort
from app.athlete.ftp import (
    ESTIMATE_DENOMINATOR,
    ESTIMATE_NUMERATOR,
    ESTIMATE_SECONDS,
    ESTIMATE_SHARE,
    FIT_SECONDS,
    MARGIN_PERCENT,
    MARGIN_SHARE,
    SHORTER_ASSUMES,
    SHORTER_DENOMINATOR,
    SHORTER_DURATIONS_AT_LEAST,
    SHORTER_LONGEST_AT_LEAST,
    SHORTER_NUMERATOR,
    SHORTER_SHARE,
    SHORTER_SHORTEST_AT_MOST,
    SUPPORT_PERCENT_BELOW,
    SUPPORT_SHARE_BELOW,
    assess,
    cross_check,
    estimate,
    fit,
    shorter_estimate,
    stands_alone,
)
from app.athlete.power import CURVE_DURATIONS

DAY = date(2026, 11, 20)


def curve(watts: Mapping[int, float], *, day: date = DAY) -> list[BestEffort]:
    """Best efforts as `best_efforts` returns them: one per duration, shortest first."""
    return [BestEffort(seconds=seconds, watts=watts[seconds], day=day) for seconds in sorted(watts)]


def generated(critical_power: float, w_prime: float) -> dict[int, float]:
    """The nine durations of the fit, each held at CP + W' / t.

    Its work is (CP + W' / t) * t = CP * t + W', on the line exactly, so the
    fit returns CP and W' (up to the rounding of floating point).
    """
    return {seconds: critical_power + w_prime / seconds for seconds in FIT_SECONDS}


def flat(watts: float) -> dict[int, float]:
    """The same watts at the nine durations of the fit and at 20 minutes."""
    return dict.fromkeys((*FIT_SECONDS, ESTIMATE_SECONDS), watts)


# --- the fit ----------------------------------------------------------------------------------


def test_the_fit_returns_the_critical_power_and_w_prime_the_efforts_were_made_from() -> None:
    critical_power, w_prime = fit(curve(generated(250.0, 20_000.0)))

    assert critical_power == pytest.approx(250.0, rel=1e-12)
    assert w_prime == pytest.approx(20_000.0, rel=1e-9)


def test_the_fit_of_three_efforts_off_the_line_is_the_least_squares_one() -> None:
    # t = 180, 300, 600 s at 435, 317, 300 W.
    # work w = 78,300, 95,100, 180,000 J.
    # t̄ = 1,080 / 3 = 360; w̄ = 353,400 / 3 = 117,800.
    # t - t̄ = -180, -60, 240; Σ(t - t̄)² = 32,400 + 3,600 + 57,600 = 93,600.
    # w - w̄ = -39,500, -22,700, 62,200.
    # Σ(t - t̄)(w - w̄) = 7,110,000 + 1,362,000 + 14,928,000 = 23,400,000.
    # CP = 23,400,000 / 93,600 = 250.
    # W' = 117,800 - 250 * 360 = 27,800.
    # The line gives 72,800, 102,800, 177,800 J: residuals +5,500, -7,700, +2,200.
    critical_power, w_prime = fit(curve({180: 435.0, 300: 317.0, 600: 300.0}))

    assert critical_power == pytest.approx(250.0, rel=1e-12)
    assert w_prime == pytest.approx(27_800.0, rel=1e-12)


def test_a_flat_curve_fits_its_own_watts_and_no_w_prime() -> None:
    # Work = 300 * t at every duration: the line through the origin of slope 300.
    critical_power, w_prime = fit(curve(dict.fromkeys(FIT_SECONDS, 300.0)))

    assert critical_power == pytest.approx(300.0, rel=1e-12)
    assert w_prime == pytest.approx(0.0, abs=1e-6)


def test_the_fit_needs_two_durations() -> None:
    with pytest.raises(ValueError, match="two durations"):
        fit(curve({300: 320.0}))
    with pytest.raises(ValueError, match="two durations"):
        fit([])


# --- the estimate -----------------------------------------------------------------------------


def test_the_estimate_is_95_percent_of_the_best_20_minutes_and_a_half_goes_up() -> None:
    # 230 * 19 / 20 = 4,370 / 20 = 218.5, a half: 219. (0.95 * 230 is
    # 218.49999999999997 in floating point, which would round to 218.)
    low = estimate(curve({1200: 230.0}))
    # 250 * 19 / 20 = 4,750 / 20 = 237.5, a half: 238.
    high = estimate(curve({1200: 250.0}))

    assert low is not None
    assert high is not None
    assert (low.watts, low.value) == (218.5, 219)
    assert (high.watts, high.value) == (237.5, 238)


def test_the_estimate_rounds_to_the_nearest_whole_watt() -> None:
    # 257 * 19 / 20 = 244.15: 244. 269 * 19 / 20 = 255.55: 256.
    down, up = estimate(curve({1200: 257.0})), estimate(curve({1200: 269.0}))

    assert down is not None
    assert up is not None
    assert down.value == 244
    assert up.value == 256


def test_the_estimate_names_the_20_minute_effort_with_its_day() -> None:
    ridden = date(2026, 10, 3)
    efforts = sorted(
        [*curve({300: 330.0, 3600: 240.0}), BestEffort(1200, 280.0, ridden)],
        key=lambda effort: effort.seconds,
    )

    found = estimate(efforts)

    assert found is not None
    assert found.effort == BestEffort(seconds=1200, watts=280.0, day=ridden)
    # 280 * 19 / 20 = 266.
    assert (found.watts, found.value) == (266.0, 266)


def test_without_a_20_minute_effort_there_is_no_estimate() -> None:
    efforts = curve(generated(250.0, 20_000.0))

    assert estimate(efforts) is None
    assessment = assess(efforts, ftp=240)
    assert (assessment.estimate, assessment.cross_check, assessment.share) == (None, None, None)


def test_without_any_effort_of_either_estimate_there_is_no_estimate() -> None:
    # A minute and an hour: neither 20 minutes nor any duration of the fit.
    assessment = assess(curve({60: 500.0, 3600: 240.0}), ftp=240)

    assert assessment.verdict == "no_estimate"
    assert (assessment.estimate, assessment.shorter, assessment.basis) == (None, None, None)
    assert (assessment.share, assessment.shorter_share, assessment.value) == (None, None, None)


# --- the cross-check --------------------------------------------------------------------------


def test_the_cross_check_ignores_efforts_outside_its_nine_durations() -> None:
    nine = generated(250.0, 20_000.0)
    found = estimate(curve({1200: 280.0}))
    assert found is not None

    plain = cross_check(curve(nine), found)
    other_20_minutes = cross_check(curve({**nine, 1200: 400.0}), found)
    with_a_minute = cross_check(curve({**nine, 60: 500.0, 1200: 280.0}), found)

    assert plain is not None
    assert other_20_minutes is not None
    assert with_a_minute is not None
    assert plain.critical_power == pytest.approx(250.0, rel=1e-12)
    assert other_20_minutes.critical_power == plain.critical_power
    assert with_a_minute.critical_power == plain.critical_power
    assert [effort.seconds for effort in with_a_minute.efforts] == list(FIT_SECONDS)


def test_the_cross_check_takes_whichever_of_its_durations_there_are() -> None:
    # Only 180, 300 and 600 s: the three efforts of the hand-worked fit above.
    found = estimate(curve({1200: 280.0}))
    assert found is not None

    checked = cross_check(curve({60: 600.0, 180: 435.0, 300: 317.0, 600: 300.0}), found)

    assert checked is not None
    assert [effort.seconds for effort in checked.efforts] == [180, 300, 600]
    assert checked.critical_power == pytest.approx(250.0, rel=1e-12)


def test_with_fewer_than_two_of_its_durations_there_is_no_cross_check() -> None:
    # A 5-minute effort is the only one of the nine. The 20-minute one is the
    # estimate's: 250 * 19 / 20 = 237.5, value 238.
    efforts = curve({60: 500.0, 300: 330.0, 1200: 250.0})
    found = estimate(efforts)
    assert found is not None

    assert cross_check(efforts, found) is None

    # FTP 200: 238 is (238 - 200) / 200 = 19% above, more than 2%, with
    # nothing to support it.
    above = assess(efforts, ftp=200)
    assert above.cross_check is None
    assert above.verdict == "unsupported"
    # With no FTP in force it is a candidate all the same.
    assert assess(efforts, ftp=None).verdict == "candidate"


def test_a_flat_curve_is_supported_and_above_the_ftp_is_proposed() -> None:
    # 300 W at every duration. The estimate is 300 * 19 / 20 = 285, value 285.
    # The fit is work = 300 * t: CP = 300.
    # Difference (300 - 285) / 285 = 15 / 285 = 1 / 19 = 1 / 0.95 - 1 ≈ 5.26%.
    # FTP 250: (285 - 250) / 250 = 14% above, more than 2%.
    assessment = assess(curve(flat(300.0)), ftp=250)

    assert assessment.cross_check is not None
    assert assessment.cross_check.critical_power == pytest.approx(300.0, rel=1e-12)
    assert assessment.cross_check.difference == pytest.approx(1 / 0.95 - 1, rel=1e-9)
    assert assessment.cross_check.difference == pytest.approx(1 / 19, rel=1e-9)
    assert assessment.cross_check.supports
    assert assessment.share == pytest.approx(0.14)
    assert assessment.verdict == "proposed"


def test_a_critical_power_a_little_less_than_3_percent_lower_supports() -> None:
    # 20 minutes at 300 W: estimate 285, value 285. 3% lower is 0.97 * 285 = 276.45.
    # Efforts made from CP 277 and W' 20,000: the fit returns CP 277.
    # Difference (277 - 285) / 285 = -8 / 285 ≈ -2.81%: not below -3%.
    # FTP 270: (285 - 270) / 270 ≈ 5.6% above.
    assessment = assess(curve({**generated(277.0, 20_000.0), 1200: 300.0}), ftp=270)

    assert assessment.cross_check is not None
    assert assessment.cross_check.critical_power == pytest.approx(277.0, rel=1e-12)
    assert assessment.cross_check.difference == pytest.approx(-8 / 285, rel=1e-9)
    assert assessment.cross_check.supports
    assert assessment.verdict == "proposed"


def test_a_critical_power_a_little_more_than_3_percent_lower_does_not_support() -> None:
    # The same estimate, 285. Efforts made from CP 276 and W' 20,000.
    # Difference (276 - 285) / 285 = -9 / 285 ≈ -3.16%: below -3%.
    assessment = assess(curve({**generated(276.0, 20_000.0), 1200: 300.0}), ftp=270)

    assert assessment.cross_check is not None
    assert assessment.cross_check.critical_power == pytest.approx(276.0, rel=1e-12)
    assert assessment.cross_check.difference == pytest.approx(-9 / 285, rel=1e-9)
    assert not assessment.cross_check.supports
    assert assessment.verdict == "unsupported"


def test_a_critical_power_far_above_the_estimate_still_supports() -> None:
    # Estimate 285 from 300 W; CP 400 from W' 20,000.
    # Difference (400 - 285) / 285 ≈ +40%: higher by any amount is support.
    assessment = assess(curve({**generated(400.0, 20_000.0), 1200: 300.0}), ftp=270)

    assert assessment.cross_check is not None
    assert assessment.cross_check.difference == pytest.approx(115 / 285, rel=1e-9)
    assert assessment.cross_check.supports
    assert assessment.verdict == "proposed"


# --- the verdict against the FTP in force -----------------------------------------------------


@pytest.mark.parametrize(
    ("twenty_minutes", "value", "verdict"),
    [
        # 268 * 19 / 20 = 254.6: 255. (255 - 250) / 250 = 2.0%: not more than 2%.
        (268.0, 255, "in_line"),
        # 269 * 19 / 20 = 255.55: 256. (256 - 250) / 250 = 2.4%: more than 2%.
        (269.0, 256, "proposed"),
        # 258 * 19 / 20 = 245.1: 245. (245 - 250) / 250 = -2.0%: not more than 2% below.
        (258.0, 245, "in_line"),
        # 257 * 19 / 20 = 244.15: 244. (244 - 250) / 250 = -2.4%: more than 2% below.
        (257.0, 244, "below"),
    ],
)
def test_the_edges_of_2_percent_in_whole_watts(
    twenty_minutes: float, value: int, verdict: str
) -> None:
    # A flat curve at the 20-minute watts: CP is those watts, 1 / 0.95 - 1
    # above the estimate, so the cross-check supports.
    assessment = assess(curve(flat(twenty_minutes)), ftp=250)

    assert assessment.estimate is not None
    assert assessment.estimate.value == value
    assert assessment.cross_check is not None
    assert assessment.cross_check.supports
    assert assessment.share == (value - 250) / 250
    assert assessment.verdict == verdict


def test_an_estimate_more_than_2_percent_below_is_below_whether_supported_or_not() -> None:
    # 20 minutes at 250 W: estimate 237.5, value 238. FTP 300: (238 - 300) / 300 ≈ -20.7%.
    supported = assess(curve(flat(250.0)), ftp=300)
    # CP 200 from W' 20,000: (200 - 237.5) / 237.5 ≈ -15.8%, below -3%.
    unsupported = assess(curve({**generated(200.0, 20_000.0), 1200: 250.0}), ftp=300)

    assert supported.cross_check is not None
    assert supported.cross_check.supports
    assert unsupported.cross_check is not None
    assert not unsupported.cross_check.supports
    assert supported.verdict == unsupported.verdict == "below"
    assert supported.share == unsupported.share == pytest.approx(-62 / 300)


def test_an_estimate_within_2_percent_is_in_line_whether_supported_or_not() -> None:
    # The same two curves, value 238, against an FTP of 238: share 0.
    supported = assess(curve(flat(250.0)), ftp=238)
    unsupported = assess(curve({**generated(200.0, 20_000.0), 1200: 250.0}), ftp=238)

    assert supported.cross_check is not None
    assert supported.cross_check.supports
    assert unsupported.cross_check is not None
    assert not unsupported.cross_check.supports
    assert supported.verdict == unsupported.verdict == "in_line"
    assert supported.share == unsupported.share == 0.0


def test_with_no_ftp_in_force_the_estimate_is_a_candidate_with_or_without_support() -> None:
    # Value 238 from 250 W, as above; the support is reported beside the verdict.
    supported = assess(curve(flat(250.0)), ftp=None)
    unsupported = assess(curve({**generated(200.0, 20_000.0), 1200: 250.0}), ftp=None)

    assert supported.cross_check is not None
    assert supported.cross_check.supports
    assert unsupported.cross_check is not None
    assert not unsupported.cross_check.supports
    assert supported.verdict == unsupported.verdict == "candidate"
    assert supported.share is None
    assert unsupported.share is None
    assert supported.estimate is not None
    assert supported.estimate.value == 238


def test_the_assessment_keeps_the_ftp_it_was_held_against() -> None:
    assert assess(curve(flat(250.0)), ftp=238).ftp == 238
    assert assess(curve(flat(250.0)), ftp=None).ftp is None


# --- the durations ----------------------------------------------------------------------------


def test_the_durations_are_stored_ones() -> None:
    assert FIT_SECONDS == (180, 240, 300, 360, 420, 480, 600, 720, 900)
    assert set(FIT_SECONDS) <= set(CURVE_DURATIONS)
    assert ESTIMATE_SECONDS == 1200
    assert ESTIMATE_SECONDS in CURVE_DURATIONS
    assert ESTIMATE_SECONDS not in FIT_SECONDS


# --- the shares a screen is told --------------------------------------------------------------


def test_the_shares_are_the_rules_constants_as_fractions() -> None:
    # 19 / 20 = 0.95: the estimate is 95% of the best 20 minutes.
    assert ESTIMATE_SHARE == 0.95
    # 2 / 100 = 0.02: more than 2% from the FTP in force is more than in line.
    assert MARGIN_SHARE == 0.02
    # 3 / 100 = 0.03: the cross-check may be up to 3% below the estimate.
    assert SUPPORT_SHARE_BELOW == 0.03


def test_the_shares_follow_the_constants_they_come_from() -> None:
    assert ESTIMATE_SHARE == ESTIMATE_NUMERATOR / ESTIMATE_DENOMINATOR
    assert MARGIN_SHARE == MARGIN_PERCENT / 100
    assert SUPPORT_SHARE_BELOW == SUPPORT_PERCENT_BELOW / 100


# --- the estimate from shorter efforts (step A5 of stage 5) -----------------------------------
#
# Its numbers were accepted by the athlete on 2026-12-21, as built; these tests still read
# the constants and never their values: a duration, a share or a count here is worked out
# from them.

# The durations of the fit that may stand alone, at the edges the constants allow.
SHORTEST_ALLOWED = max(seconds for seconds in FIT_SECONDS if seconds <= SHORTER_SHORTEST_AT_MOST)
LONGEST_ALLOWED = min(seconds for seconds in FIT_SECONDS if seconds >= SHORTER_LONGEST_AT_LEAST)


def spread(count: int) -> tuple[int, ...]:
    """`count` durations of the fit: the shortest and the longest the constants allow, and
    the shortest of those between them. Needs `count` of at least 2."""
    assert count >= 2
    between = [one for one in FIT_SECONDS if SHORTEST_ALLOWED < one < LONGEST_ALLOWED]
    return (SHORTEST_ALLOWED, *between[: count - 2], LONGEST_ALLOWED)


def shorter_value(critical_power: float) -> int:
    """The definition: the critical power by the share, to the nearest watt, a half up."""
    return math.floor(critical_power * SHORTER_NUMERATOR / SHORTER_DENOMINATOR + 0.5)


def at(durations: Sequence[int], watts: Mapping[int, float]) -> dict[int, float]:
    return {seconds: watts[seconds] for seconds in durations}


def test_the_shorter_constants_are_the_proposed_ones_as_a_share() -> None:
    assert SHORTER_SHARE == SHORTER_NUMERATOR / SHORTER_DENOMINATOR
    assert SHORTER_DURATIONS_AT_LEAST >= 2
    assert SHORTER_SHORTEST_AT_MOST in FIT_SECONDS
    assert SHORTER_LONGEST_AT_LEAST in FIT_SECONDS
    assert SHORTER_SHORTEST_AT_MOST < SHORTER_LONGEST_AT_LEAST


def test_what_it_assumes_says_the_share_in_the_proposals_words() -> None:
    assert f"read as {round(100 * SHORTER_SHARE)}% of the power they point to" in SHORTER_ASSUMES
    assert SHORTER_ASSUMES.startswith(
        "This FTP comes from your best 3- to 15-minute efforts of the last 90 days"
    )
    assert SHORTER_ASSUMES.endswith("if some were not, it can be too high or too low.")


def test_a_fit_on_enough_durations_spread_far_enough_stands_alone() -> None:
    enough = spread(SHORTER_DURATIONS_AT_LEAST)

    assert len(enough) == SHORTER_DURATIONS_AT_LEAST
    assert stands_alone(curve(at(enough, generated(250.0, 20_000.0))))
    assert stands_alone(curve(generated(250.0, 20_000.0)))


def test_a_fit_on_too_few_durations_does_not_stand_alone() -> None:
    # One fewer than needed, at the shortest and the longest allowed: spread far enough.
    few = spread(max(2, SHORTER_DURATIONS_AT_LEAST - 1))[: SHORTER_DURATIONS_AT_LEAST - 1]
    efforts = curve(at(few, generated(250.0, 20_000.0)))

    assert not stands_alone(efforts)
    assert shorter_estimate(efforts) is None


def test_a_fit_whose_shortest_effort_is_too_long_does_not_stand_alone() -> None:
    longer = [one for one in FIT_SECONDS if one > SHORTER_SHORTEST_AT_MOST]
    assert len(longer) >= SHORTER_DURATIONS_AT_LEAST

    assert not stands_alone(curve(at(longer, generated(250.0, 20_000.0))))


def test_a_fit_whose_longest_effort_is_too_short_does_not_stand_alone() -> None:
    shorter = [one for one in FIT_SECONDS if one < SHORTER_LONGEST_AT_LEAST]
    assert len(shorter) >= SHORTER_DURATIONS_AT_LEAST

    assert not stands_alone(curve(at(shorter, generated(250.0, 20_000.0))))


def test_efforts_outside_the_fits_durations_do_not_count_towards_standing_alone() -> None:
    few = spread(max(2, SHORTER_DURATIONS_AT_LEAST - 1))[: SHORTER_DURATIONS_AT_LEAST - 1]
    others = {60: 500.0, 1200: 260.0, 3600: 230.0}

    assert not stands_alone(curve({**at(few, generated(250.0, 20_000.0)), **others}))


def test_the_estimate_from_shorter_efforts_is_the_share_of_the_fits_critical_power() -> None:
    # Every effort on the line work = 250 * t + 20,000, so CP is 250.
    found = shorter_estimate(curve({**generated(250.0, 20_000.0), 1200: 400.0, 60: 600.0}))

    assert found is not None
    assert found.critical_power == pytest.approx(250.0, rel=1e-12)
    assert found.w_prime == pytest.approx(20_000.0, rel=1e-9)
    assert found.watts == pytest.approx(250.0 * SHORTER_SHARE, rel=1e-12)
    assert found.value == shorter_value(found.critical_power)
    # The efforts it rests on are the fit's, shortest first, without 20 minutes or 1.
    assert [one.seconds for one in found.efforts] == list(FIT_SECONDS)


def test_the_estimate_from_shorter_efforts_rounds_a_half_up() -> None:
    # Four durations whose mean is a whole number (180 + 300 + 600 + 720 = 1,800, mean
    # 450), held flat: every sum of the fit is exact in floating point, and CP is the
    # flat watts exactly. Those watts are the denominator * 23 / 2, so the estimate is
    # the numerator * 23 / 2: a half whenever the numerator is odd (230 W: 218.5, 219).
    durations = (180, 300, 600, 720)
    assume = len(durations) >= SHORTER_DURATIONS_AT_LEAST and stands_alone(
        curve(dict.fromkeys(durations, 1.0))
    )
    if not assume:
        pytest.skip("these four durations do not stand alone under the constants")
    flat_watts = SHORTER_DENOMINATOR * 23 / 2
    found = shorter_estimate(curve(dict.fromkeys(durations, flat_watts)))

    assert found is not None
    assert found.critical_power == flat_watts
    assert found.watts == SHORTER_NUMERATOR * 23 / 2
    # A half goes up; a whole number stays.
    assert found.value == (SHORTER_NUMERATOR * 23 + 1) // 2


def test_the_estimate_from_shorter_efforts_rounds_to_the_nearest_whole_watt() -> None:
    for critical_power in (257.0, 269.0):
        found = shorter_estimate(curve(dict.fromkeys(FIT_SECONDS, critical_power)))
        assert found is not None
        assert found.value == shorter_value(found.critical_power)
        assert abs(found.value - found.watts) <= 0.5


# The FTP in force just below what the estimate from shorter efforts must pass to be above:
# its value is then more than MARGIN_PERCENT above it.
def an_ftp_below(value: int) -> int:
    ftp = value * 100 // (100 + MARGIN_PERCENT)
    while 100 * (value - ftp) <= MARGIN_PERCENT * ftp:
        ftp -= 1
    return ftp


def twenty_minutes_at(value: int) -> float:
    """20-minute watts whose estimate is exactly `value`."""
    return value * ESTIMATE_DENOMINATOR / ESTIMATE_NUMERATOR


def test_only_the_estimate_from_shorter_efforts_with_no_ftp_is_a_candidate() -> None:
    assessment = assess(curve(generated(250.0, 20_000.0)), ftp=None)

    assert assessment.estimate is None
    assert assessment.shorter is not None
    assert (assessment.verdict, assessment.basis) == ("candidate", "shorter_efforts")
    assert assessment.value == assessment.shorter.value
    assert assessment.shorter_share is None


def test_only_the_estimate_from_shorter_efforts_above_the_ftp_is_proposed() -> None:
    efforts = curve(generated(250.0, 20_000.0))
    found = shorter_estimate(efforts)
    assert found is not None
    ftp = an_ftp_below(found.value)

    assessment = assess(efforts, ftp=ftp)

    assert (assessment.verdict, assessment.basis) == ("proposed", "shorter_efforts")
    assert assessment.value == found.value
    assert assessment.shorter_share == (found.value - ftp) / ftp
    assert assessment.share is None
    assert assessment.cross_check is None


def test_only_the_estimate_from_shorter_efforts_in_line_or_below_is_never_proposed() -> None:
    efforts = curve(generated(250.0, 20_000.0))
    found = shorter_estimate(efforts)
    assert found is not None

    in_line = assess(efforts, ftp=found.value)
    # Upward only: far below the FTP in force is shown, never proposed.
    below = assess(efforts, ftp=2 * found.value)

    assert (in_line.verdict, in_line.basis) == ("in_line", "shorter_efforts")
    assert (below.verdict, below.basis) == ("below", "shorter_efforts")


def test_only_the_20_minute_estimate_rests_on_twenty_minutes() -> None:
    # The fit has a single duration of its own: no estimate from shorter efforts.
    efforts = curve({300: 330.0, 1200: 300.0})

    assessment = assess(efforts, ftp=None)

    assert assessment.shorter is None
    assert (assessment.verdict, assessment.basis) == ("candidate", "twenty_minutes")
    assert assessment.estimate is not None
    assert assessment.value == assessment.estimate.value


def test_with_both_and_no_ftp_the_20_minute_estimate_leads() -> None:
    assessment = assess(curve(flat(300.0)), ftp=None)

    assert assessment.estimate is not None
    assert assessment.shorter is not None
    assert (assessment.verdict, assessment.basis) == ("candidate", "twenty_minutes")


def test_with_both_above_the_20_minute_estimate_leads() -> None:
    # A flat 300 W: both estimates are 300 by the shares, far above an FTP of 200.
    assessment = assess(curve(flat(300.0)), ftp=200)

    assert assessment.shorter is not None
    assert (assessment.verdict, assessment.basis) == ("proposed", "twenty_minutes")
    assert assessment.estimate is not None
    assert assessment.value == assessment.estimate.value


def test_an_unsupported_20_minute_estimate_above_still_leads() -> None:
    # 20 minutes at 300 W, the fit's CP 200: the cross-check is far below, and the 20-minute
    # estimate is above an FTP of 200. It is above, so the other does not speak.
    assessment = assess(curve({**generated(200.0, 20_000.0), 1200: 300.0}), ftp=200)

    assert (assessment.verdict, assessment.basis) == ("unsupported", "twenty_minutes")


@pytest.mark.parametrize("side", ["in_line", "below"])
def test_the_estimate_from_shorter_efforts_speaks_where_the_20_minute_one_is_not_above(
    side: str,
) -> None:
    # The fit's CP 300 gives the estimate from shorter efforts; the FTP is just low enough
    # for it to be above. The 20-minute estimate is set at that FTP (in line) or well
    # below it.
    fitted = generated(300.0, 20_000.0)
    found = shorter_estimate(curve(fitted))
    assert found is not None
    ftp = an_ftp_below(found.value)
    first = ftp if side == "in_line" else ftp // 2
    efforts = curve({**fitted, ESTIMATE_SECONDS: twenty_minutes_at(first)})

    assessment = assess(efforts, ftp=ftp)

    assert assessment.estimate is not None
    assert assessment.estimate.value == first
    assert (assessment.verdict, assessment.basis) == ("proposed", "shorter_efforts")
    assert assessment.value == found.value
    assert assessment.share == (first - ftp) / ftp
    assert assessment.shorter_share == (found.value - ftp) / ftp


def test_with_both_not_above_the_20_minute_estimate_leads() -> None:
    # The fit's CP set so that the estimate from shorter efforts is the FTP itself.
    ftp = 250
    fitted = dict.fromkeys(FIT_SECONDS, ftp * SHORTER_DENOMINATOR / SHORTER_NUMERATOR)
    efforts = curve({**fitted, ESTIMATE_SECONDS: twenty_minutes_at(ftp)})

    assessment = assess(efforts, ftp=ftp)

    assert assessment.shorter is not None
    assert abs(assessment.shorter.value - ftp) <= 1
    assert (assessment.verdict, assessment.basis) == ("in_line", "twenty_minutes")
