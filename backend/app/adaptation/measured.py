"""The work of a key session measured on the recording that carried it out (spec 13.1;
step 3 of stage 4).

A pure function: no database and no clock. `measure` takes the session's steps and the
decoded channels of its activity, finds where the work steps were done and reads each
second of that work against its step's range, and the heart rate against its step's
ceiling. The rules, as decided by the athlete with the step's plan on 2026-12-16 and
the checker's rulings approved with it:

1. **The recording on seconds.** A sample stands for the seconds until the next one
   when that step is at most `PAUSE_OVER` seconds, and for one second when it is
   longer (a pause, which is no time at all); the last sample stands for one second.
   Counted on the local copy on 2026-12-16 (counts only): every step of the time
   channel is a whole second; on runs 69% of the clock time lies in steps of 2 to
   10 s, and steps of 11 to 30 s hold 0.3% of it or less in every sport. Every
   channel is laid the same way as the time channel.
2. **The work steps** are the session's steps of kind `work` in the order they are
   done, a repeat unrolled.
3. **The effort** that places the windows is the channel of the work steps' anchor:
   power in watts against FTP, speed in metres per second against threshold pace,
   heart rate against LTHR. A missing sample counts as 0 there, and the effort is
   counted in thousandths (`_EFFORT_UNITS`), so every sum is exact and two equal
   stretches tie.
4. **Placing** (pick 1a). Each work step is a window of its own seconds, whole inside
   the recording; the windows keep the plan's order and do not overlap, and a step may
   be left out. Of all such placements the one whose effort inside the windows sums
   greatest; of equal sums, the one that leaves out fewer steps; then the one whose
   windows start earliest, compared in the steps' order, a step left out counting as
   later than any start. Dynamic programming over (step, second) with prefix sums.
5. **A second of found work** is read against its step's range, both ends inside:
   power as the mean of the window's own seconds from `NORMALIZED_POWER_WINDOW` - 1
   before it to it, never reaching before the window's start, missing samples left out
   (none when all are), to a whole watt; pace as 1000 / speed, to a whole second per
   kilometre, a speed of 0 below, the faster end the smaller number; heart rate as the
   second's own beats. A second with no reading is in none of the three.
6. **The ceiling** (pick 2a). In the windows of the steps that have one, the seconds
   whose heart rate is above the step's beats (a missing sample is not above). Over
   when those seconds are more than `CEILING_OVER_SHARE` of those windows' seconds.

What it returns are whole seconds; the shares are worked out where the answer is made
(`app.api.matched`).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from app.athlete.power import NORMALIZED_POWER_WINDOW
from app.planner.model import Anchor, Item, PlannedRepeat, flat_steps
from app.planner.targets import nearest_whole

# A step of the time channel longer than this many seconds is a pause: its sample
# stands for one second (rule 1).
PAUSE_OVER = 10

# Over the ceiling: heart rate above it for more than this share of the work's
# seconds (pick 2a, decided by the athlete on 2026-12-16; it rests on no source).
# A fraction, so that exactly 5% is never read as more by a float's rounding.
CEILING_OVER_SHARE = Fraction(5, 100)

# Metres per kilometre: a speed in metres per second is a pace of this over it.
METRES_PER_KILOMETRE = 1000

# The effort is counted in thousandths of its unit, as whole numbers (rule 3).
_EFFORT_UNITS = 1000

# The choices of `place` at a window and a second.
_START, _FREE, _LEAVE = 0, 1, 2

Channel = Literal["power", "pace", "heart_rate"]

# Why a key session's work is not measured, in the order the cases are tried
# (`app.adaptation.reads.key_work`); the page gives each its fixed sentence
# (`app.api.matched`).
WorkUnmeasuredCase = Literal[
    "swim", "two_anchors", "not_fetched", "no_power", "no_speed", "no_heart_rate"
]
# Why a session whose work steps hold a ceiling has it unchecked, in the same way.
CeilingUncheckedCase = Literal["no_lthr", "work_not_found", "no_heart_rate"]
# By which pace a run's work against a pace range was read (step A1 of stage 5): by
# grade-adjusted pace for a run outdoors with altitude, as recorded otherwise.
PaceReadCase = Literal["recorded", "grade_adjusted"]

# The channel a work step's anchor is read against.
CHANNEL_OF: dict[Anchor, Channel] = {
    "ftp": "power",
    "threshold_pace": "pace",
    "lthr": "heart_rate",
}


@dataclass(frozen=True)
class WorkStep:
    """A work step as it is measured: its seconds, the two ends of its resolved target
    (the smaller first) and its heart rate ceiling in beats, or None."""

    seconds: int
    low: int
    high: int
    ceiling: int | None


@dataclass(frozen=True)
class WorkPlace:
    """Where a work step stands in the session's plan. Everything is None for a work step
    outside a repeat."""

    # Its repeat, counted from 1 among the session's repeats that hold a work step.
    block: int | None
    # Its number among the block's work steps, the repeat unrolled, from 1, and how many
    # they are.
    number: int | None
    of: int | None
    # Its place among the work steps of one iteration of the block, from 1.
    part: int | None


@dataclass(frozen=True)
class Ceiling:
    """The heart rate ceiling checked over the found work of the steps that have one."""

    # The ceiling when every step that has one has the same; None when they differ.
    beats: int | None
    # The found work seconds of the steps that have a ceiling.
    seconds: int
    # Of them, the seconds with heart rate above the step's ceiling.
    above: int
    over: bool


@dataclass(frozen=True)
class Measured:
    """The planned work time against its target range, in whole seconds."""

    channel: Channel
    # The planned work time, every work step counted, a repeat as many times as its count.
    seconds: int
    # Of them, the seconds laid on the recording.
    found: int
    in_range: int
    below: int
    above: int
    # Where each work step's window starts on the recording's seconds, None for one left
    # out; in the steps' order.
    starts: tuple[int | None, ...]
    # None when no work step has a ceiling or no heart rate was given.
    ceiling: Ceiling | None


def work_steps(items: Sequence[Item]) -> tuple[tuple[Anchor, WorkStep], ...]:
    """The session's work steps in the order they are done, a repeat unrolled, each with
    its anchor (rule 2)."""
    return tuple(
        (
            step.anchor,
            WorkStep(
                seconds=step.seconds,
                low=step.resolved[0],
                high=step.resolved[1],
                ceiling=None if step.hr_ceiling is None else step.hr_ceiling.beats,
            ),
        )
        for step in flat_steps(items)
        if step.kind == "work"
    )


def work_places(items: Sequence[Item]) -> tuple[WorkPlace, ...]:
    """Where each work step stands in the plan, in the order of `work_steps`."""
    places: list[WorkPlace] = []
    block = 0
    for item in items:
        if not isinstance(item, PlannedRepeat):
            if item.kind == "work":
                places.append(WorkPlace(block=None, number=None, of=None, part=None))
            continue
        parts = sum(1 for step in item.steps if step.kind == "work")
        if not parts:
            continue
        block += 1
        of = item.count * parts
        places.extend(
            WorkPlace(block=block, number=index + 1, of=of, part=index % parts + 1)
            for index in range(of)
        )
    return tuple(places)


def measurable(items: Sequence[Item]) -> tuple[Channel, tuple[WorkStep, ...]]:
    """The session's work steps, with the channel their one anchor is read against.

    Raises a ValueError for a session whose work cannot be measured: no work step, or
    work steps on more than one anchor or against CSS.
    """
    found_steps = work_steps(items)
    if not found_steps:
        raise ValueError("a session with no work step is not measured")
    anchors = {anchor for anchor, _ in found_steps}
    if len(anchors) > 1:
        raise ValueError("work on more than one anchor is not measured")
    (anchor,) = anchors
    if anchor not in CHANNEL_OF:
        raise ValueError("a swim's work is not measured")
    return CHANNEL_OF[anchor], tuple(step for _, step in found_steps)


def anchors_of(items: Sequence[Item]) -> frozenset[Anchor]:
    """The anchors of the session's work steps."""
    return frozenset(anchor for anchor, _ in work_steps(items))


def on_seconds(time: Sequence[float]) -> list[int]:
    """How many seconds each sample stands for (rule 1)."""
    spans = []
    for index, moment in enumerate(time):
        if index + 1 == len(time):
            spans.append(1)
            continue
        step = time[index + 1] - moment
        # A step that is not a whole second from 1 to `PAUSE_OVER` (a pause, or none
        # at all) stands for one second.
        spans.append(nearest_whole(step) if 1 <= step <= PAUSE_OVER else 1)
    return spans


def laid(samples: Sequence[float], spans: Sequence[int]) -> list[float]:
    """A channel on the recording's seconds: each sample repeated for its span."""
    seconds: list[float] = []
    for sample, span in zip(samples, spans, strict=True):
        seconds.extend([sample] * span)
    return seconds


def measure(
    items: Sequence[Item],
    *,
    time: Sequence[float],
    effort: Sequence[float],
    heart_rate: Sequence[float] | None = None,
) -> Measured:
    """The session's work found on the recording and read against its targets.

    `effort` is the channel of the work steps' anchor: power against FTP, speed against
    threshold pace, heart rate against LTHR. `heart_rate`, when given, is read against
    the steps' ceilings. Missing samples are NaN, as `decode_samples` gives them.

    Raises a ValueError for what cannot be measured: no work step, work steps on more
    than one anchor or against CSS, or channels of different lengths.
    """
    channel, steps = measurable(items)
    if len(effort) != len(time) or (heart_rate is not None and len(heart_rate) != len(time)):
        raise ValueError("every channel of an activity is as long as its time channel")

    spans = on_seconds(time)
    effort_seconds = laid(effort, spans)
    starts = place(
        [0 if math.isnan(one) else round(one * _EFFORT_UNITS) for one in effort_seconds],
        [step.seconds for step in steps],
    )

    in_range = below = above = 0
    for step, start in zip(steps, starts, strict=True):
        if start is None:
            continue
        for reading in _readings(channel, effort_seconds, start, step.seconds):
            if reading is None:
                continue
            if channel == "pace":
                # The faster end is the smaller number: a slower pace is less effort.
                if reading > step.high:
                    below += 1
                elif reading < step.low:
                    above += 1
                else:
                    in_range += 1
            elif reading < step.low:
                below += 1
            elif reading > step.high:
                above += 1
            else:
                in_range += 1

    return Measured(
        channel=channel,
        seconds=sum(step.seconds for step in steps),
        found=sum(
            step.seconds for step, start in zip(steps, starts, strict=True) if start is not None
        ),
        in_range=in_range,
        below=below,
        above=above,
        starts=starts,
        ceiling=None if heart_rate is None else _ceiling(steps, starts, laid(heart_rate, spans)),
    )


def place(effort: Sequence[int], lengths: Sequence[int]) -> tuple[int | None, ...]:
    """Where each window starts, None for one left out (rule 4).

    Of all placements of the windows in order, without overlap and whole inside
    `effort`, the one whose sum of `effort` inside the windows is greatest; of equal
    sums, the one that leaves out fewer; then the one whose starts are earliest,
    compared in the windows' order, a window left out later than any start.

    Worked backwards: `best[k][s]` is the best placement of windows `k` onwards in the
    seconds from `s`. Its options are to start window `k` at `s`, to leave second `s`
    free, or to leave window `k` out. Of equal sums and equal counts left out, starting
    at `s` is earliest; leaving `s` free is next when window `k` is still placed later;
    otherwise leaving `k` out wins, because the windows after it then have every second
    from `s` to choose from.
    """
    n, count = len(effort), len(lengths)
    prefix = [0] * (n + 1)
    for index, one in enumerate(effort):
        prefix[index + 1] = prefix[index] + one

    # For each window from the last: the sum, the number left out, whether window k is
    # placed, and the choice taken, at every second from 0 to n.
    sums_next = [0] * (n + 1)
    out_next = [0] * (n + 1)
    choices: list[list[int]] = [[]] * count
    for k in range(count - 1, -1, -1):
        length = lengths[k]
        sums = [0] * (n + 1)
        out = [0] * (n + 1)
        placed = [False] * (n + 1)
        choice = [_LEAVE] * (n + 1)
        # At the end of the recording only leaving out remains.
        sums[n] = sums_next[n]
        out[n] = out_next[n] + 1
        for s in range(n - 1, -1, -1):
            # Leave window k out: the windows after it from s.
            best_sum, best_out, best_placed, best_choice = (
                sums_next[s],
                out_next[s] + 1,
                False,
                _LEAVE,
            )
            # Leave second s free: better on (sum, out), or equal and k still placed.
            free_sum, free_out = sums[s + 1], out[s + 1]
            if (
                free_sum > best_sum
                or (free_sum == best_sum and free_out < best_out)
                or (free_sum == best_sum and free_out == best_out and placed[s + 1])
            ):
                best_sum, best_out, best_placed, best_choice = (
                    free_sum,
                    free_out,
                    placed[s + 1],
                    _FREE,
                )
            # Start window k at s: earliest of all on equal (sum, out).
            end = s + length
            if end <= n:
                here_sum = prefix[end] - prefix[s] + sums_next[end]
                here_out = out_next[end]
                if here_sum > best_sum or (here_sum == best_sum and here_out <= best_out):
                    best_sum, best_out, best_placed, best_choice = here_sum, here_out, True, _START
            sums[s], out[s], placed[s], choice[s] = best_sum, best_out, best_placed, best_choice
        choices[k] = choice
        sums_next, out_next = sums, out

    starts: list[int | None] = []
    s = 0
    k = 0
    while k < count:
        taken = choices[k][s]
        if taken == _START:
            starts.append(s)
            s += lengths[k]
            k += 1
        elif taken == _FREE:
            s += 1
        else:
            starts.append(None)
            k += 1
    return tuple(starts)


def _readings(
    channel: Channel, seconds: Sequence[float], start: int, length: int
) -> list[float | int | None]:
    """The reading of each second of a window, None where there is none (rule 5)."""
    window = seconds[start : start + length]
    if channel == "heart_rate":
        return [None if math.isnan(one) else one for one in window]
    if channel == "pace":
        return [
            None
            if math.isnan(one)
            # A speed of 0 is slower than any pace.
            else math.inf
            if one <= 0
            else nearest_whole(METRES_PER_KILOMETRE / one)
            for one in window
        ]
    # Power: the mean of the window's own seconds up to this one, missing ones left out.
    readings: list[float | int | None] = []
    total = 0.0
    present = 0
    for index, one in enumerate(window):
        if not math.isnan(one):
            total += one
            present += 1
        leaving = index - NORMALIZED_POWER_WINDOW
        if leaving >= 0 and not math.isnan(window[leaving]):
            total -= window[leaving]
            present -= 1
        readings.append(None if present == 0 else nearest_whole(total / present))
    return readings


def _ceiling(
    steps: Sequence[WorkStep], starts: Sequence[int | None], heart_rate: Sequence[float]
) -> Ceiling | None:
    """The ceiling checked in the windows of the steps that have one (rule 6); None when
    no step has one."""
    with_ceiling = [step.ceiling for step in steps if step.ceiling is not None]
    if not with_ceiling:
        return None
    seconds = above = 0
    for step, start in zip(steps, starts, strict=True):
        if step.ceiling is None or start is None:
            continue
        seconds += step.seconds
        above += sum(
            1
            for one in heart_rate[start : start + step.seconds]
            # A missing sample (NaN) is never above.
            if one > step.ceiling
        )
    return Ceiling(
        beats=with_ceiling[0] if len(set(with_ceiling)) == 1 else None,
        seconds=seconds,
        above=above,
        over=seconds > 0 and Fraction(above, seconds) > CEILING_OVER_SHARE,
    )
