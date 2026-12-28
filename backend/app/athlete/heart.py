"""The heart-rate load of an activity, from the time spent at each heart rate (spec 8.5).

Pure functions. Each second is weighted by an exponential function of its
heart-rate reserve fraction, summed, and scaled so that one hour at LTHR
scores 100:

    x(hr)  = max(0, (hr - rest) / (max - rest))
    TRIMP  = sum of dt x x(hr) x 0.64 x exp(k x x(hr)) over the samples that count
    load   = 100 x TRIMP / (3600 x xL x 0.64 x exp(k x xL)),  xL = x(LTHR)

The work is split in two. `time_at_heart_rate` reads an activity's streams
once and gives the seconds spent at each whole heart rate; that is what is
stored (`activity.hr_time`). `hr_load` works the load out from it with the
heart rates and the weighting of the day, so a new LTHR, maximum or resting
heart rate, or another weighting, needs no stream read again.

Where the spec left a choice open, it was made by measuring which variant
gives what Intervals.icu gives for the same activities (spec 8.8). Measured on
2026-12-07 on a year of recordings: with each sample standing for the time to
the next one, capped at 10 seconds, worked out before any sample is left out,
and only the samples where the distance rose counting when a distance stream
is stored, our load agreed with Intervals.icu's heart-rate load within the
data check's tolerance on 258 of 266 activities. Counting every sample as one
second, or not capping the step, or leaving no stationary sample out, agreed
on fewer.
"""

import math
from collections.abc import Sequence
from itertools import pairwise

# The two published weighting constants. The athlete chooses one in the
# profile; neither is a default.
WEIGHTINGS = (1.67, 1.92)

# The longest time one sample stands for, in seconds. A longer step is a pause
# in the recording, and only its first 10 seconds count (measured, above).
MAX_STEP_SECONDS = 10.0

# A heart rate below this is a dropout of the sensor, not a heart rate.
MIN_HEART_RATE = 30.0

_SCALE = 0.64


def counted_seconds(
    times: Sequence[float], distance: Sequence[float] | None, n: int
) -> list[float]:
    """The seconds each of the first `n` samples stands for: its step, 0 where it does not count.

    The one rule of which seconds of a recording count, read by the time at each heart
    rate, at each power and at each speed (`zone_time.py`), so they cover the same
    seconds. `n` is at most the number of times.

    - A sample's step is the time to the next of these samples with a time, at most
      `MAX_STEP_SECONDS`; the last one, one without a time, and one followed by a step
      back have none.
    - With a distance, a sample that did not move counts nothing: only the first sample
      and one whose distance rose above the last distance seen before it do.
    """
    steps = _steps(times[:n])
    if distance is None:
        return steps
    moving = _moving(distance, len(steps))
    return [step if moved else 0.0 for step, moved in zip(steps, moving, strict=True)]


def time_at_heart_rate(
    times: Sequence[float], heart: Sequence[float], distance: Sequence[float] | None
) -> list[float]:
    """The seconds spent at each whole heart rate: item `b` is the time at `b` beats a minute.

    The list runs from 0 to the highest heart rate with time, so it is empty
    when no sample counts. `hr_load` takes it, and `activity.hr_time` stores
    it.

    The streams are the stored `time`, `heart_rate` and, when stored,
    `distance` channels, NaN where a sample is missing. They are read to the
    shorter of `time` and `heart_rate`; a distance stream shorter than that is
    NaN past its end.

    - A sample stands for the time to the next sample with a time, at most 10
      seconds; the last one, and one followed by a step back, for none. This is
      worked out over every sample with a time, before any is left out: a
      sample left out does not lengthen the others.
    - A sample whose heart rate is NaN or below 30 counts nothing.
    - With a distance stream, only a sample whose distance rose above the last
      distance seen before it counts, and the first sample. Without one, every
      sample counts.
    - A heart rate is put at its nearest whole beat, a half going up.
    """
    n = min(len(times), len(heart))
    counted = counted_seconds(times, distance, n)

    seconds: list[float] = []
    for i in range(n):
        rate = heart[i]
        if counted[i] <= 0:
            continue
        if not math.isfinite(rate) or rate < MIN_HEART_RATE:
            continue
        beat = math.floor(rate + 0.5)
        if beat >= len(seconds):
            seconds.extend([0.0] * (beat + 1 - len(seconds)))
        seconds[beat] += counted[i]
    return seconds


def hr_load(
    time_at: Sequence[float],
    *,
    lthr: float | None,
    max_hr: float | None,
    rest: float | None,
    k: float | None,
) -> float | None:
    """The heart-rate load from the seconds at each whole heart rate (`time_at_heart_rate`).

    None when a heart rate is missing, not finite or not above zero, when the
    resting heart rate is not below LTHR, when LTHR is not below the maximum,
    or when `k` is not one of the two published constants. No time scores 0.
    """
    if lthr is None or max_hr is None or rest is None:
        return None
    if not all(_positive(value) for value in (lthr, max_hr, rest)):
        return None
    if not rest < lthr < max_hr:
        return None
    if k not in WEIGHTINGS:
        return None
    span = max_hr - rest
    threshold = (lthr - rest) / span
    norm = 3600.0 * _weight(threshold, k)
    trimp = 0.0
    for beat, seconds in enumerate(time_at):
        if seconds > 0:
            trimp += seconds * _weight(max(0.0, (beat - rest) / span), k)
    return 100.0 * trimp / norm


def _weight(x: float, k: float) -> float:
    return x * _SCALE * math.exp(k * x)


def _positive(value: float) -> bool:
    return math.isfinite(value) and value > 0


def _steps(times: Sequence[float]) -> list[float]:
    """Each sample's time to the next sample with a time, at most 10 s; 0 without a time."""
    steps = [0.0] * len(times)
    timed = [i for i, value in enumerate(times) if math.isfinite(value)]
    for here, there in pairwise(timed):
        steps[here] = min(max(0.0, times[there] - times[here]), MAX_STEP_SECONDS)
    return steps


def _moving(distance: Sequence[float], n: int) -> list[bool]:
    """Whether each sample's distance rose above the last one seen before it; the first counts."""
    keep = [False] * n
    last: float | None = None
    for i in range(n):
        value = distance[i] if i < len(distance) else math.nan
        if i == 0 or (math.isfinite(value) and last is not None and value > last):
            keep[i] = True
        if math.isfinite(value):
            last = value
    return keep
