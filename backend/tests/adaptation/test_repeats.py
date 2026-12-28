"""The work steps of a key session one by one (`app.adaptation.repeats`; the activity's
page, part 2).

Every session and recording is made up, and each expected number is worked out by hand
from the rules in the module's docstring. Where a test does not say so, a recording is
sampled once a second from 0, so a second's moment is its index.
"""

import math
from collections.abc import Sequence

import pytest

from app.adaptation.measured import laid, measure, on_seconds
from app.adaptation.repeats import HR_END_SECONDS, HR_RISE_MIN_SECONDS, Repeat, repeats
from app.adaptation.thinned import moments
from app.athlete.quality import HEART_RATE_FLOOR
from app.planner.model import Item, PlannedRepeat, PlannedStep, StepKind

NAN = math.nan


def ftp(kind: StepKind, seconds: int, low: int = 200, high: int = 220) -> PlannedStep:
    """A step against FTP of 250 W: 0.8 to 0.88 is 200 to 220 W."""
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor="ftp",
        range=(0.8, 0.88),
        power_equivalent=None,
        resolved=(low, high),
    )


def pace(seconds: int) -> PlannedStep:
    """Work against a threshold pace of 270 s/km: 0.8 to 0.9 of its speed is 300 to 338
    s/km, the faster end first."""
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="threshold_pace",
        range=(0.8, 0.9),
        power_equivalent=None,
        resolved=(300, 338),
    )


def lthr(seconds: int) -> PlannedStep:
    """Work against an LTHR of 160: 0.9375 to 1.0 is 150 to 160 bpm."""
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="lthr",
        range=(0.9375, 1.0),
        power_equivalent=(0.85, 0.95),
        resolved=(150, 160),
    )


def css(seconds: int) -> PlannedStep:
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="css",
        range=(4.0, 8.0),
        power_equivalent=None,
        resolved=(104, 108),
    )


def repeat(count: int, *steps: PlannedStep) -> PlannedRepeat:
    return PlannedRepeat(count=count, steps=steps)


def rows(
    items: Sequence[Item],
    effort: Sequence[float],
    heart_rate: Sequence[float] | None = None,
    *,
    starts: Sequence[int | None] | None = None,
    time: Sequence[float] | None = None,
) -> tuple[Repeat, ...]:
    """The rows of a recording, placed by `measure` unless the starts are given."""
    if time is None:
        time = [float(one) for one in range(len(effort))]
    if starts is None:
        starts = measure(items, time=time, effort=effort).starts
    spans = on_seconds(time)
    return repeats(
        items,
        starts=starts,
        moments=moments(time),
        effort=laid(effort, spans),
        heart_rate=None if heart_rate is None else laid(heart_rate, spans),
    )


def places(found: Sequence[Repeat]) -> list[tuple[int | None, int | None, int | None]]:
    return [(one.block, one.number, one.of) for one in found]


def clock(found: Sequence[Repeat]) -> list[tuple[int | None, int | None]]:
    return [(one.starts_at, one.ends_at) for one in found]


def beats(found: Sequence[Repeat]) -> list[tuple[int | None, int | None]]:
    """The heart rate at the end and its rise."""
    return [(one.hr_end, one.hr_rise) for one in found]


def held(found: Sequence[Repeat]) -> list[tuple[int | None, str | None]]:
    return [(one.held, one.verdict) for one in found]


# --- the sessions --------------------------------------------------------------------------------


def test_two_blocks_in_one_session_each_with_its_own_reference() -> None:
    """2 x (240 s, 10 s easy), then 2 x (300 s, 10 s easy): the work starts at 0, 250, 500
    and 810. The heart rate is steady in each repeat: 150, 156, 160, 158. The rises are
    156 - 150 = 6 in the first block and 158 - 160 = -2 in the second."""
    easy = ftp("recovery", 10, 100, 150)
    items = (repeat(2, ftp("work", 240), easy), repeat(2, ftp("work", 300), easy))
    effort = (
        ([210.0] * 240 + [100.0] * 10)
        + ([230.0] * 240 + [100.0] * 10)
        + ([190.0] * 300 + [100.0] * 10)
        + ([200.0] * 300 + [100.0] * 10)
    )
    heart = [150.0] * 250 + [156.0] * 250 + [160.0] * 310 + [158.0] * 310
    found = rows(items, effort, heart)
    assert places(found) == [(1, 1, 2), (1, 2, 2), (2, 1, 2), (2, 2, 2)]
    assert [(one.seconds, one.low, one.high) for one in found] == [
        (240, 200, 220),
        (240, 200, 220),
        (300, 200, 220),
        (300, 200, 220),
    ]
    assert clock(found) == [(0, 240), (250, 490), (500, 800), (810, 1110)]
    assert held(found) == [(210, "in"), (230, "above"), (190, "below"), (200, "in")]
    assert beats(found) == [(150, None), (156, 6), (160, None), (158, -2)]


def test_a_step_with_no_room_on_the_recording_is_not_found() -> None:
    """3 x 4 s on 10 s of recording: the third is left out."""
    found = rows(
        (repeat(3, ftp("work", 4)),), [210.0] * 4 + [100.0] * 2 + [210.0] * 4, [150.0] * 10
    )
    assert [one.found for one in found] == [True, True, False]
    assert found[2] == Repeat(
        block=1,
        number=3,
        of=3,
        seconds=4,
        low=200,
        high=220,
        found=False,
        starts_at=None,
        ends_at=None,
        held=None,
        verdict=None,
        hr_end=None,
        hr_rise=None,
    )


def test_the_first_iteration_not_found_makes_the_second_the_reference() -> None:
    items = (repeat(3, ftp("work", HR_RISE_MIN_SECONDS)),)
    heart = [150.0] * HR_RISE_MIN_SECONDS + [157.0] * HR_RISE_MIN_SECONDS
    found = rows(items, [210.0] * len(heart), heart, starts=(None, 0, HR_RISE_MIN_SECONDS))
    assert beats(found) == [(None, None), (150, None), (157, 7)]


def test_a_block_with_two_work_steps_an_iteration_has_a_reference_for_each_part() -> None:
    """2 x (240 s A, 300 s B), steady at 150, 165, 153 and 170: A rises 3 and B 5."""
    items = (repeat(2, ftp("work", 240), ftp("work", 300)),)
    heart = [150.0] * 240 + [165.0] * 300 + [153.0] * 240 + [170.0] * 300
    found = rows(items, [210.0] * 1080, heart)
    assert places(found) == [(1, 1, 4), (1, 2, 4), (1, 3, 4), (1, 4, 4)]
    assert beats(found) == [(150, None), (165, None), (153, 3), (170, 5)]


def test_a_block_of_one_has_no_rise() -> None:
    found = rows((repeat(1, ftp("work", 300)),), [210.0] * 300, [150.0] * 300)
    assert (places(found), beats(found)) == ([(1, 1, 1)], [(150, None)])


def test_a_lone_work_step_has_no_place_and_no_rise() -> None:
    """Two lone steps of 300 s, the second with a higher heart rate: no block, no rise."""
    found = rows((ftp("work", 300), ftp("work", 300)), [210.0] * 600, [150.0] * 300 + [160.0] * 300)
    assert places(found) == [(None, None, None)] * 2
    assert beats(found) == [(150, None), (160, None)]


def test_the_rise_starts_at_four_minutes() -> None:
    """Repeats of 3 minutes, and of a second under the least, give the heart rate at the
    end and no rise; at the least they give both."""
    for seconds, rise in ((180, None), (HR_RISE_MIN_SECONDS - 1, None), (HR_RISE_MIN_SECONDS, 9)):
        heart = [150.0] * seconds + [159.0] * seconds
        found = rows((repeat(2, ftp("work", seconds)),), [210.0] * len(heart), heart)
        assert beats(found) == [(150, None), (159, rise)]


# --- the heart rate at the end -------------------------------------------------------------------


def test_the_end_is_the_last_thirty_seconds() -> None:
    """40 s of work: 10 s at 100, then 15 at 150 and 15 at 161. The last 30 hold
    (15 x 150 + 15 x 161) / 30 = 155.5, a half going up: 156."""
    heart = [100.0] * 10 + [150.0] * 15 + [161.0] * 15
    assert len(heart) - 10 == HR_END_SECONDS
    found = rows((ftp("work", 40),), [210.0] * 40, heart)
    assert beats(found) == [(156, None)]


def test_a_window_shorter_than_thirty_seconds_is_read_whole_and_nothing_before_it() -> None:
    """10 s of work after 5 s easy at 90: 5 at 140 and 5 at 150 are 145."""
    items = (ftp("warmup", 5, 100, 150), ftp("work", 10))
    heart = [90.0] * 5 + [140.0] * 5 + [150.0] * 5
    found = rows(items, [100.0] * 5 + [210.0] * 10, heart)
    assert (clock(found), beats(found)) == ([(5, 15)], [(145, None)])


def test_a_missing_reading_and_one_below_the_floor_are_left_out() -> None:
    """Readings 0, 29, missing, 30 and 151: only the last two count, 90.5 -> 91."""
    heart = [0.0, HEART_RATE_FLOOR - 1, NAN, HEART_RATE_FLOOR, 151.0]
    assert beats(rows((ftp("work", 5),), [210.0] * 5, heart)) == [(91, None)]


def test_a_heart_rate_that_is_not_finite_is_no_reading() -> None:
    """An infinite one either way beside 150 and 153: 151.5 -> 152; alone, nothing."""
    work = (ftp("work", 4),)
    found = rows(work, [210.0] * 4, [math.inf, 150.0, -math.inf, 153.0])
    assert beats(found) == [(152, None)]
    assert beats(rows(work, [210.0] * 4, [math.inf] * 4)) == [(None, None)]


def test_no_heart_rate_at_all() -> None:
    found = rows((repeat(2, ftp("work", 240)),), [210.0] * 480)
    assert beats(found) == [(None, None)] * 2
    assert held(found) == [(210, "in")] * 2


def test_a_reference_with_no_reading_gives_no_rise_to_any_repeat() -> None:
    """3 x 240 s: the first has only missing and too low readings, and stays the
    reference, so the third is not held against the second."""
    heart = [NAN] * 120 + [HEART_RATE_FLOOR - 1] * 120 + [150.0] * 240 + [158.0] * 240
    found = rows((repeat(3, ftp("work", 240)),), [210.0] * 720, heart)
    assert beats(found) == [(None, None), (150, None), (158, None)]


def test_a_later_repeat_with_no_reading_has_no_rise_and_the_next_one_has() -> None:
    heart = [150.0] * 240 + [NAN] * 240 + [158.0] * 240
    found = rows((repeat(3, ftp("work", 240)),), [210.0] * 720, heart)
    assert beats(found) == [(150, None), (None, None), (158, 8)]


# --- what was held -------------------------------------------------------------------------------


def test_power_is_the_mean_of_the_window_without_its_missing_seconds() -> None:
    """(199 + 200) / 2 = 199.5 -> 200, in; both ends are inside, and one watt over or
    under them is not; nothing recorded, nothing held."""
    work = (ftp("work", 3),)
    assert held(rows(work, [199.0, NAN, 200.0])) == [(200, "in")]
    assert held(rows(work, [220.0] * 3)) == [(220, "in")]
    assert held(rows(work, [221.0] * 3)) == [(221, "above")]
    assert held(rows(work, [199.0] * 3)) == [(199, "below")]
    assert held(rows(work, [0.0] * 3)) == [(0, "below")]
    assert held(rows(work, [NAN] * 3)) == [(None, None)]


def test_a_pace_is_of_the_mean_speed_and_slower_is_below() -> None:
    """Range 300 to 338 s/km. 4 m/s is 250, faster: above. 3.2 is 312.5 -> 313, in. 2.5 is
    400, slower: below."""
    work = (pace(4),)
    assert held(rows(work, [4.0] * 4)) == [(250, "above")]
    assert held(rows(work, [3.2] * 4)) == [(313, "in")]
    assert held(rows(work, [2.5] * 4)) == [(400, "below")]
    # Both ends are inside.
    assert held(rows(work, [1000 / 300] * 4)) == [(300, "in")]
    assert held(rows(work, [1000 / 338] * 4)) == [(338, "in")]


def test_a_speed_of_zero_counts_and_a_missing_one_does_not() -> None:
    """4, 4, 4, 0 m/s: the mean 3 is 333.3 -> 333. With the 0 missing, 4 is 250. The mean
    of 2 and 4 m/s is 3 too, not the 375 their paces' mean would be."""
    assert held(rows((pace(4),), [4.0, 4.0, 4.0, 0.0])) == [(333, "in")]
    assert held(rows((pace(4),), [4.0, 4.0, 4.0, NAN])) == [(250, "above")]
    assert held(rows((pace(2),), [2.0, 4.0])) == [(333, "in")]
    assert held(rows((pace(2),), [0.0, 0.0])) == [(None, None)]
    assert held(rows((pace(2),), [NAN, NAN])) == [(None, None)]


def test_work_by_heart_rate() -> None:
    """2 x 240 s against 150 to 160 bpm. The first: 120 s at 140, 120 at 150: 145 held,
    below, and 150 at its end. The second: a second of 20 bpm is no reading, the rest
    161: above, and 11 more than the first."""
    heart = [140.0] * 120 + [150.0] * 120 + [20.0] + [161.0] * 239
    found = rows((repeat(2, lthr(240)),), heart, heart, starts=(0, 240))
    assert held(found) == [(145, "below"), (161, "above")]
    assert beats(found) == [(150, None), (161, 11)]


# --- the clock -----------------------------------------------------------------------------------


def test_a_window_across_a_pause_is_longer_on_the_clock_than_its_step() -> None:
    """6 s of work with a stop of 30 s after its third second: from 0 to 34 + 1."""
    found = rows((ftp("work", 6),), [210.0] * 6, time=[0.0, 1.0, 2.0, 32.0, 33.0, 34.0])
    assert clock(found) == [(0, 35)]
    assert found[0].seconds == 6


def test_the_clock_is_in_whole_seconds() -> None:
    """Samples from 0.6 on: the moments 0.6 to 3.6 are the whole seconds 0 to 3."""
    found = rows((ftp("work", 4),), [210.0] * 4, time=[0.6, 1.6, 2.6, 3.6])
    assert clock(found) == [(0, 4)]


def test_a_moment_that_is_no_number_has_no_place_on_the_clock() -> None:
    found = rows((ftp("work", 3),), [210.0] * 3, time=[0.0, 1.0, NAN])
    assert (clock(found), held(found)) == ([(None, None)], [(210, "in")])


# --- refusals ------------------------------------------------------------------------------------


def test_what_measure_refuses_is_refused() -> None:
    with pytest.raises(ValueError, match="no work step"):
        rows((ftp("warmup", 2),), [210.0] * 4, starts=())
    with pytest.raises(ValueError, match="more than one anchor"):
        rows((ftp("work", 2), lthr(2)), [210.0] * 4, starts=(0, 2))
    with pytest.raises(ValueError, match="swim"):
        rows((css(2),), [1.0] * 4, starts=(0,))


def test_lists_that_do_not_match_are_refused() -> None:
    items = (ftp("work", 2),)
    clock_of = [0.0, 1.0, 2.0]
    with pytest.raises(ValueError, match="its start"):
        repeats(items, starts=(), moments=clock_of, effort=[1.0] * 3, heart_rate=None)
    with pytest.raises(ValueError, match="as long as"):
        repeats(items, starts=(0,), moments=clock_of, effort=[1.0] * 2, heart_rate=None)
    with pytest.raises(ValueError, match="as long as"):
        repeats(items, starts=(0,), moments=clock_of, effort=[1.0] * 3, heart_rate=[1.0])


@pytest.mark.parametrize("start", [-1, 2])
def test_a_window_outside_the_recording_is_refused(start: int) -> None:
    with pytest.raises(ValueError, match="whole inside"):
        rows((ftp("work", 2),), [210.0] * 3, starts=(start,))
