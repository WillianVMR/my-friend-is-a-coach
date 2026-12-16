"""A key session's work measured on its recording (spec 13.1; step 3 of stage 4), the rules
of `app.adaptation.measured`.

Every session and recording is made up and short enough to check on paper; each
expected number is worked out by hand from the rules in the module's docstring. A
recording sampled once a second has the time channel 0, 1, 2, ...
"""

import itertools
import math
import time as clock
from collections.abc import Sequence
from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.measured import (
    CEILING_OVER_SHARE,
    PAUSE_OVER,
    Measured,
    measure,
    on_seconds,
    place,
)
from app.planner.model import (
    Item,
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedStep,
    StepKind,
)

NAN = math.nan


def ftp(
    kind: StepKind,
    seconds: int,
    low: int = 200,
    high: int = 220,
    ceiling: int | None = None,
    *,
    no_beats: bool = False,
) -> PlannedStep:
    """A step against FTP of 250 W: 0.8 to 0.88 is 200 to 220 W, worked out by hand."""
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor="ftp",
        range=(0.8, 0.88),
        power_equivalent=None,
        resolved=(low, high),
        hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=None if no_beats else ceiling)
        if ceiling is not None or no_beats
        else None,
    )


def pace(kind: StepKind, seconds: int) -> PlannedStep:
    """A step against a threshold pace of 270 s/km: 0.8 to 0.9 of its speed is 300 to 338
    s/km (270 / 0.9 = 300, 270 / 0.8 = 337.5 -> 338), the faster end first."""
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor="threshold_pace",
        range=(0.8, 0.9),
        power_equivalent=None,
        resolved=(300, 338),
    )


def lthr(kind: StepKind, seconds: int) -> PlannedStep:
    """A step against an LTHR of 160: 0.94 to 1.0 is 150 to 160 bpm."""
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor="lthr",
        range=(0.9375, 1.0),
        power_equivalent=(0.85, 0.95),
        resolved=(150, 160),
    )


def css(kind: StepKind, seconds: int) -> PlannedStep:
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor="css",
        range=(4.0, 8.0),
        power_equivalent=None,
        resolved=(104, 108),
    )


def repeat(count: int, *steps: PlannedStep) -> PlannedRepeat:
    return PlannedRepeat(count=count, steps=steps)


def every_second(count: int) -> list[float]:
    return [float(one) for one in range(count)]


def measured(
    items: Sequence[Item],
    effort: Sequence[float],
    *,
    time: Sequence[float] | None = None,
    heart_rate: Sequence[float] | None = None,
) -> Measured:
    return measure(
        items,
        time=every_second(len(effort)) if time is None else time,
        effort=effort,
        heart_rate=heart_rate,
    )


def counts(found: Measured) -> tuple[int, int, int, int, int]:
    """seconds, found, in range, below, above."""
    return found.seconds, found.found, found.in_range, found.below, found.above


# 2 x (4 s of work, 3 s easy) after a warm-up of 2 s: 8 s of work.
TWO_BY_FOUR = (ftp("warmup", 2, 100, 150), repeat(2, ftp("work", 4), ftp("recovery", 3, 100, 150)))


def ride(work: float) -> list[float]:
    """2 s at 100 W, 4 s at `work`, 3 s at 100, 4 s at `work`, 3 s at 100: 16 s."""
    return [100.0] * 2 + [work] * 4 + [100.0] * 3 + [work] * 4 + [100.0] * 3


# --- in range, above, below ------------------------------------------------------------------


def test_a_session_done_square_in_range() -> None:
    found = measured(TWO_BY_FOUR, ride(210))
    assert found.channel == "power"
    assert found.starts == (2, 9)
    assert counts(found) == (8, 8, 8, 0, 0)
    assert found.ceiling is None


def test_all_above() -> None:
    found = measured(TWO_BY_FOUR, ride(300))
    assert (found.starts, counts(found)) == ((2, 9), (8, 8, 0, 0, 8))


def test_all_below() -> None:
    # The work at 150 W is still the hardest: the windows lie on it.
    found = measured(TWO_BY_FOUR, ride(150))
    assert (found.starts, counts(found)) == ((2, 9), (8, 8, 0, 8, 0))


def test_both_ends_of_the_range_are_inside() -> None:
    found = measured((ftp("work", 2),), [200.0, 200.0, 0.0, 0.0])
    assert counts(found) == (2, 2, 2, 0, 0)
    found = measured((ftp("work", 2),), [220.0, 220.0, 0.0, 0.0])
    assert counts(found) == (2, 2, 2, 0, 0)


# --- the recording on seconds ------------------------------------------------------------------


def test_uneven_steps_of_two_to_ten_seconds_stand_for_their_seconds() -> None:
    # Steps of 2, 2, 3 and 10 s, then the last sample: 2 + 2 + 3 + 10 + 1 = 18 s.
    assert on_seconds([0.0, 2.0, 4.0, 7.0, 17.0]) == [2, 2, 3, PAUSE_OVER, 1]


def test_a_step_over_ten_seconds_is_a_pause_of_one_second() -> None:
    assert on_seconds([0.0, 1.0, 12.0, 13.0]) == [1, 1, 1, 1]
    assert on_seconds([]) == []
    assert on_seconds([5.0]) == [1]


def test_a_pause_in_the_middle_of_a_repeat() -> None:
    """One work step of 6 s with a stop of 30 s after its third second: the sample before
    the pause stands for one second, so the six samples are six seconds of work."""
    time = [0.0, 1.0, 2.0, 32.0, 33.0, 34.0]
    found = measure((ftp("work", 6),), time=time, effort=[210.0] * 6)
    assert (found.starts, counts(found)) == ((0,), (6, 6, 6, 0, 0))


def test_a_run_on_uneven_steps() -> None:
    """Samples every 2 s and one of 3 s; a work step of 8 s. The samples at 0, 2, 4, 7 and 9
    stand for 2, 2, 3, 2 and 1 s: 10 s. Speeds 3.0, 3.5, 3.5, 2.5, 2.5 m/s laid on them are
    3.0 3.0 3.5 3.5 3.5 3.5 3.5 2.5 2.5 2.5. The 8 s of greatest speed start at 0 (sum
    26.0, against 25.5 from 1 and 25.0 from 2). Paces: 1000 / 3.0 = 333.3 -> 333 in range,
    1000 / 3.5 = 285.7 -> 286 above (faster than 300), 1000 / 2.5 = 400 below: 2 in, 5 above,
    1 below."""
    found = measure(
        (pace("work", 8),),
        time=[0.0, 2.0, 4.0, 7.0, 9.0],
        effort=[3.0, 3.5, 3.5, 2.5, 2.5],
    )
    assert found.channel == "pace"
    assert (found.starts, counts(found)) == ((0,), (8, 8, 2, 1, 5))


# --- placing -------------------------------------------------------------------------------------


def test_a_longer_rest_than_planned() -> None:
    """Rests of 8 s instead of 3: the windows still lie on the work."""
    effort = [100.0] * 2 + [210.0] * 4 + [100.0] * 8 + [210.0] * 4 + [100.0] * 3
    found = measured(TWO_BY_FOUR, effort)
    assert (found.starts, counts(found)) == ((2, 14), (8, 8, 8, 0, 0))


def test_a_session_cut_short() -> None:
    """3 x 4 s of work on 10 s of recording: two windows fit, the third is left out and its
    seconds are not found. Leaving out the second or the third sums the same; the third is
    left out, since the second's window then starts earlier than none."""
    effort = [210.0] * 4 + [100.0] * 2 + [210.0] * 4
    found = measured((repeat(3, ftp("work", 4)),), effort)
    assert (found.starts, counts(found)) == ((0, 6, None), (12, 8, 8, 0, 0))


def test_a_repeat_ridden_longer_than_planned() -> None:
    """Each 4 s repeat ridden for 6 s: of equal sums, the windows that start earliest."""
    effort = [210.0] * 6 + [100.0] * 3 + [210.0] * 6
    found = measured((repeat(2, ftp("work", 4)),), effort)
    assert (found.starts, counts(found)) == ((0, 9), (8, 8, 8, 0, 0))


def hard_finish(finish: float) -> list[float]:
    """Two repeats of 4 s at 210 W, rests of 3 s, and a finish of 4 s at `finish`."""
    return [210.0] * 4 + [100.0] * 3 + [210.0] * 4 + [100.0] * 3 + [finish] * 4


def test_a_finish_easier_than_the_repeats_takes_no_window() -> None:
    found = measured((repeat(2, ftp("work", 4)),), hard_finish(205))
    assert (found.starts, counts(found)) == ((0, 7), (8, 8, 8, 0, 0))


def test_a_finish_as_hard_as_a_repeat_takes_no_window_the_earliest_do() -> None:
    found = measured((repeat(2, ftp("work", 4)),), hard_finish(210))
    assert (found.starts, counts(found)) == ((0, 7), (8, 8, 8, 0, 0))


def test_a_finish_harder_than_the_repeats_takes_the_last_window() -> None:
    """The sums decide (pick 1a): 4 x 210 + 4 x 400 beats 8 x 210, and the order is kept."""
    found = measured((repeat(2, ftp("work", 4)),), hard_finish(400))
    assert (found.starts, counts(found)) == ((0, 14), (8, 8, 4, 0, 4))


def test_of_equal_sums_fewer_left_out() -> None:
    """A recording of nothing: every placement sums 0, and both windows are placed."""
    assert place([0] * 8, [4, 4]) == (0, 4)
    # Room for one: the first is placed, at the start.
    assert place([0] * 5, [4, 4]) == (0, None)
    # Room for none.
    assert place([0] * 3, [4, 4]) == (None, None)


def test_of_equal_sums_both_placed_rather_than_one_on_the_peak() -> None:
    """Two windows of 2 s at 0 and 2 sum 0 + 9 + 9 + 0 = 18, as one window on the 9s does:
    of equal sums the placement that leaves out fewer. With 1s at the ends, 20 beats 18."""
    assert place([0, 9, 9, 0], [2, 2]) == (0, 2)
    assert place([1, 9, 9, 1], [2, 2]) == (0, 2)


def test_a_step_longer_than_the_recording_is_left_out_and_the_next_placed() -> None:
    assert place([5, 5, 5], [4, 2]) == (None, 0)


def brute_force(effort: Sequence[int], lengths: Sequence[int]) -> tuple[int | None, ...]:
    """Every placement tried, the best by the rule as written."""
    n = len(effort)
    options: list[tuple[tuple[int, int, tuple[float, ...]], tuple[int | None, ...]]] = []
    for starts in itertools.product(*[[None, *range(n)] for _ in lengths]):
        end = 0
        total = 0
        fits = True
        for start, length in zip(starts, lengths, strict=True):
            if start is None:
                continue
            if start < end or start + length > n:
                fits = False
                break
            total += sum(effort[start : start + length])
            end = start + length
        if fits:
            key = (
                -total,
                sum(one is None for one in starts),
                tuple(math.inf if one is None else one for one in starts),
            )
            options.append((key, starts))
    return min(options)[1]


@given(
    st.lists(st.integers(min_value=0, max_value=3), max_size=7),
    st.lists(st.integers(min_value=1, max_value=3), min_size=1, max_size=3),
)
def test_placing_is_the_best_placement_by_the_rule(effort: list[int], lengths: list[int]) -> None:
    """Small values, so ties are many: the tie rules are tried on every one."""
    assert place(effort, lengths) == brute_force(effort, lengths)


# --- reading a second ----------------------------------------------------------------------------


def test_powers_mean_at_a_windows_first_seconds() -> None:
    """The window starts at 2 (sum 1,000 against 700 and 400). Its means: 100 alone, below;
    (100 + 300) / 2 = 200, in; 700 / 3 = 233.3 -> 233, above; 1,000 / 4 = 250, above. The
    zeros before the window are not in the mean."""
    found = measured((ftp("work", 4),), [0.0, 0.0, 100.0, 300.0, 300.0, 300.0])
    assert (found.starts, counts(found)) == ((2,), (4, 4, 1, 1, 2))


def test_powers_mean_holds_thirty_seconds() -> None:
    """35 s of work: 5 s at 400 W, then 30 s at 200, range 200 to 205. Second i < 30 has the
    mean 200 + 1,000 / (i + 1), above 205 for every one; seconds 30 to 33 still hold one to
    four of the 400s (226.7, 220, 213.3, 206.7 -> 207), above; second 34 holds only the
    200s: in range."""
    found = measured((ftp("work", 35, 200, 205),), [400.0] * 5 + [200.0] * 30)
    assert counts(found) == (35, 35, 1, 0, 34)


def test_missing_power_is_left_out_of_the_mean_and_counts_as_zero_to_place() -> None:
    """A NaN counts as 0 in placing: the window at 0 sums 420, the one at 2 sums 210. The
    means leave the NaNs out: 210 every second."""
    found = measured((ftp("work", 4),), [210.0, NAN, 210.0, NAN, NAN, NAN])
    assert (found.starts, counts(found)) == ((0,), (4, 4, 4, 0, 0))


def test_a_window_with_no_power_has_no_reading() -> None:
    found = measured((ftp("work", 4),), [NAN] * 4)
    assert (found.starts, counts(found)) == ((0,), (4, 4, 0, 0, 0))


def speed_of(pace_seconds: float) -> float:
    return 1000 / pace_seconds


def test_pace_at_both_ends_of_the_range_and_a_speed_of_zero() -> None:
    """Paces 300 and 338 are in (both ends); 299 is above (faster), 339 below (slower); a
    speed of 0 is below; a missing sample is no reading. The recording is the window."""
    effort = [
        speed_of(300),
        speed_of(338),
        speed_of(299),
        speed_of(339),
        0.0,
        NAN,
        # 1000 / 2.9585 = 338.0 -> 338, in.
        2.9585,
    ]
    found = measured((pace("work", 7),), effort)
    assert (found.starts, counts(found)) == ((0,), (7, 7, 3, 2, 1))


def test_heart_rate_targets() -> None:
    """149 below, 150 and 160 in, 161 above, a missing sample no reading."""
    found = measured((lthr("work", 5),), [149.0, 150.0, 160.0, 161.0, NAN])
    assert found.channel == "heart_rate"
    assert (found.starts, counts(found)) == ((0,), (5, 5, 2, 1, 1))


# --- the ceiling ---------------------------------------------------------------------------------


def ceiling_ride(above: int) -> tuple[list[float], list[float]]:
    """2 x 20 s of work at 210 W with 3 s easy between; the heart rate 150, but 160 for
    `above` seconds at the start of the second repeat."""
    power = [210.0] * 20 + [100.0] * 3 + [210.0] * 20
    heart = [150.0] * 23 + [160.0] * above + [150.0] * (20 - above)
    return power, heart


def test_the_ceiling_just_at_five_percent_is_held() -> None:
    """40 s of work with a ceiling of 155; 2 s above is 5%: not more, held."""
    power, heart = ceiling_ride(2)
    items = (repeat(2, ftp("work", 20, ceiling=155), ftp("recovery", 3, 100, 150)),)
    found = measured(items, power, heart_rate=heart)
    assert found.ceiling is not None
    assert (found.ceiling.beats, found.ceiling.seconds, found.ceiling.above) == (155, 40, 2)
    assert found.ceiling.over is False
    assert Fraction("0.05") == CEILING_OVER_SHARE


def test_the_ceiling_just_above_five_percent_is_over() -> None:
    power, heart = ceiling_ride(3)
    items = (repeat(2, ftp("work", 20, ceiling=155), ftp("recovery", 3, 100, 150)),)
    found = measured(items, power, heart_rate=heart)
    assert found.ceiling is not None
    assert (found.ceiling.seconds, found.ceiling.above, found.ceiling.over) == (40, 3, True)


def test_at_the_ceiling_is_not_above_and_missing_is_not_above() -> None:
    items = (ftp("work", 4, ceiling=155),)
    found = measured(items, [210.0] * 4, heart_rate=[155.0, NAN, 156.0, 154.0])
    assert found.ceiling is not None
    assert (found.ceiling.seconds, found.ceiling.above) == (4, 1)


def test_steps_with_different_ceilings() -> None:
    """A step of 4 s under 150, one of 4 s under 160, one of 4 s with none; heart rate 155
    throughout: the first's 4 s are above, the second's none, the third is not counted."""
    items = (
        ftp("work", 4, ceiling=150),
        ftp("recovery", 2, 100, 150),
        ftp("work", 4, ceiling=160),
        ftp("recovery", 2, 100, 150),
        ftp("work", 4),
    )
    power = [210.0] * 4 + [100.0] * 2 + [210.0] * 4 + [100.0] * 2 + [210.0] * 4
    found = measured(items, power, heart_rate=[155.0] * 16)
    assert found.ceiling is not None
    assert (found.ceiling.beats, found.ceiling.seconds, found.ceiling.above) == (None, 8, 4)
    assert found.ceiling.over is True


def test_a_step_left_out_has_no_ceiling_seconds() -> None:
    items = (repeat(2, ftp("work", 4, ceiling=155)),)
    found = measured(items, [210.0] * 6, heart_rate=[150.0] * 6)
    assert found.ceiling is not None
    assert (found.starts, found.ceiling.seconds, found.ceiling.over) == ((0, None), 4, False)


def test_no_ceiling_without_the_heart_rate_or_without_a_step_that_has_one() -> None:
    assert measured((ftp("work", 4, ceiling=155),), [210.0] * 4).ceiling is None
    assert measured((ftp("work", 4),), [210.0] * 4, heart_rate=[200.0] * 4).ceiling is None


# --- refusals -------------------------------------------------------------------------------------


def test_what_cannot_be_measured_is_refused() -> None:
    with pytest.raises(ValueError, match="more than one anchor"):
        measured((ftp("work", 2), lthr("work", 2)), [210.0] * 4)
    with pytest.raises(ValueError, match="swim"):
        measured((css("work", 2),), [1.0] * 4)
    with pytest.raises(ValueError, match="no work step"):
        measured((ftp("warmup", 2),), [210.0] * 4)
    with pytest.raises(ValueError, match="as long as its time channel"):
        measure((ftp("work", 2),), time=every_second(4), effort=[210.0] * 3)
    with pytest.raises(ValueError, match="as long as its time channel"):
        measure(
            (ftp("work", 2, ceiling=155),),
            time=every_second(4),
            effort=[210.0] * 4,
            heart_rate=[150.0] * 5,
        )


# --- the cost ------------------------------------------------------------------------------------


def test_a_four_hour_ride_with_ten_work_steps_is_measured_in_time() -> None:
    """A made-up ride of four hours sampled once a second, with ten work steps of 4 min
    and a ceiling, heart rate given. The brief's bound is 250 ms on the writer's machine;
    the test allows twice that, for a slower machine in CI."""
    seconds = 4 * 3600
    power = [150.0 + (one * 37 % 120) for one in range(seconds)]
    heart = [140.0 + (one * 13 % 30) for one in range(seconds)]
    items = (repeat(10, ftp("work", 240, ceiling=165), ftp("recovery", 180, 100, 150)),)
    started = clock.perf_counter()
    found = measure(items, time=every_second(seconds), effort=power, heart_rate=heart)
    took = clock.perf_counter() - started
    assert found.found == 2400
    assert took < 0.5, took
