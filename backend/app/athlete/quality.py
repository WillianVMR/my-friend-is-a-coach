"""Checks on the streams of one recording (spec 7.4).

A device can record what did not happen: a power far beyond any rider, a
heart rate of nothing while the heart was beating, no samples at all while the
athlete moved on. Each check finds the stretches where a channel cannot be
trusted and flags them. What is flagged is marked on the screens, and a
number of ours is kept clear of it where it would be raised by it.

In stage 2 only one flag changes a number: a power spike counts as no power
in the power curve (spec 8.2). The other two mark, and wait for the models
that will read heart rate and distance.

Pure functions of the samples. A channel is a list as long as `time`, with
NaN where the device missed a sample (`app.ingestion.encoding`). Every limit
is a default (spec 8); where the spec left the number open, the count that
settled it stands next to it, taken on a year of real recordings on
2026-12-01.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from statistics import median
from typing import Literal

FlagKind = Literal["power_spike", "hr_dropout", "gap"]
# The kinds in the order they are listed wherever several stand together.
KINDS: tuple[FlagKind, ...] = ("power_spike", "hr_dropout", "gap")

# Power above this was not produced by a rider. No ride of 134 has a sample
# above 1,500 W, so the ceiling flags nothing today and cuts no real sprint.
POWER_CEILING_WATTS = 2000.0

# A heart rate below this is no reading. Two activities of 267 have one inside.
HEART_RATE_FLOOR = 30.0
# How long a heart rate has to be missing to count as a dropout. The count is
# the same from one second to ten: five stretches in those two activities.
DROPOUT_SECONDS = 10.0

# A step in `time` is a jump when it is longer than this and longer than a few
# of the recording's usual steps: a watch may record every six seconds.
JUMP_SECONDS = 10.0
JUMP_USUAL_STEPS = 3

# A jump is a gap when the distance went on across it, by at least this much
# and at least this fast. Of 344 jumps with a distance on both sides, 331 moved
# under a metre, which is a pause, and 12 moved under ten metres, which is
# rolling to a stop. One moved further. The speed keeps out the drift of a
# position while a watch lies still through a long pause.
GAP_METRES = 20.0
GAP_METRES_PER_SECOND = 0.5

# What each kind of flag is left out of. Nothing of ours reads heart rate or
# distance before stage 3, so those two only mark.
LEFT_OUT_OF: dict[FlagKind, tuple[Literal["power_curve"], ...]] = {
    "power_spike": ("power_curve",),
    "hr_dropout": (),
    "gap": (),
}

_ORDER: dict[FlagKind, int] = {kind: place for place, kind in enumerate(KINDS)}


@dataclass(frozen=True)
class Flag:
    """A stretch of a recording that one check does not trust."""

    kind: FlagKind
    # Where it starts and ends, in seconds from the start of the recording, as
    # the `time` channel counts them. A spike and a dropout run from their
    # first sample to their last; a gap from the last sample before it to the
    # first one after.
    start: float
    end: float


def flags_of(
    time: Sequence[float],
    *,
    power: Sequence[float] | None = None,
    heart_rate: Sequence[float] | None = None,
    distance: Sequence[float] | None = None,
) -> list[Flag]:
    """Every flag of one recording, in the order of the recording.

    Only the channels that are given are checked. The caller decides which
    are worth it: power only where it was measured (decision D3).
    """
    flags: list[Flag] = []
    if power is not None:
        flags += power_spikes(time, power)
    if heart_rate is not None:
        flags += heart_rate_dropouts(time, heart_rate)
    if distance is not None:
        flags += gaps(time, distance)
    return sorted(flags, key=lambda flag: (flag.start, _ORDER[flag.kind]))


def jumps(time: Sequence[float]) -> list[int]:
    """Where the clock jumps: the index of the sample before each jump.

    A pause shows as a jump in `time`, not as empty samples (spec 7.1), and so
    does a hole in the recording. This tells neither from the other.
    """
    steps = [later - earlier for earlier, later in pairwise(time)]
    if not steps:
        return []
    limit = max(JUMP_SECONDS, JUMP_USUAL_STEPS * median(steps))
    return [index for index, step in enumerate(steps) if step > limit]


def is_spike(sample: float) -> bool:
    """Whether a power sample is above the ceiling. A missing sample is not a spike."""
    return not math.isnan(sample) and sample > POWER_CEILING_WATTS


def power_spikes(time: Sequence[float], power: Sequence[float]) -> list[Flag]:
    """Every run of samples above the ceiling, from its first sample to its last."""
    return [
        Flag("power_spike", time[first], time[last])
        for first, last in _runs([is_spike(sample) for sample in power])
    ]


def without_spikes(power: Sequence[float]) -> list[float]:
    """The power with every sample above the ceiling counted as no power.

    This is how a spike leaves the power curve. As a pause does there, it
    lowers whatever effort holds it and can raise none.
    """
    return [0.0 if is_spike(sample) else sample for sample in power]


def heart_rate_dropouts(time: Sequence[float], heart_rate: Sequence[float]) -> list[Flag]:
    """Every stretch without a reading that lasts, between the first reading and the last.

    Before the first reading the sensor was not on yet, and after the last it
    was taken off: neither is a dropout. A stretch is measured in seconds of
    recording, so a pause inside it does not make it longer.

    A heart rate that stays on one value is not looked for. 118 activities of
    267 hold one value for a minute or more, so on this data a stuck sensor
    cannot be told from a steady heart.
    """
    read = [not math.isnan(sample) and sample >= HEART_RATE_FLOOR for sample in heart_rate]
    if True not in read:
        return []
    first_reading = read.index(True)
    last_reading = len(read) - 1 - read[::-1].index(True)
    paused = set(jumps(time))

    dropouts = []
    for first, last in _runs([not one for one in read]):
        if first < first_reading or last > last_reading:
            continue
        # Each sample stands for the time until the next one, unless the
        # recording stops there for a pause.
        lasted = sum(
            time[index + 1] - time[index] for index in range(first, last + 1) if index not in paused
        )
        if lasted >= DROPOUT_SECONDS:
            dropouts.append(Flag("hr_dropout", time[first], time[last]))
    return dropouts


def gaps(time: Sequence[float], distance: Sequence[float]) -> list[Flag]:
    """Every jump in time across which the distance went on.

    Where the distance stood still, the athlete had stopped and the device
    paused. Where it went on, the athlete moved and nothing was recorded. A
    jump with no distance on one of its sides cannot be called either.
    """
    found = []
    for index in jumps(time):
        before, after = distance[index], distance[index + 1]
        if math.isnan(before) or math.isnan(after):
            continue
        moved = after - before
        lasted = time[index + 1] - time[index]
        if moved >= GAP_METRES and moved / lasted >= GAP_METRES_PER_SECOND:
            found.append(Flag("gap", time[index], time[index + 1]))
    return found


def _runs(marked: Sequence[bool]) -> list[tuple[int, int]]:
    """The first and last index of every run of marked samples."""
    runs = []
    start: int | None = None
    for index, mark in enumerate(marked):
        if mark and start is None:
            start = index
        elif not mark and start is not None:
            runs.append((start, index - 1))
            start = None
    if start is not None:
        runs.append((start, len(marked) - 1))
    return runs
