"""The seconds of a recording at each power and at each speed (spec 4.3, 8.1).

Pure functions. They give the time at each whole watt and at each hundredth of a metre
per second, with no threshold in it, as `heart.time_at_heart_rate` gives the time at each
heart rate: the zones are worked out from it with the threshold of the day
(`app.adaptation.intensity`), so a new threshold needs no recording read again.

Which seconds count is `heart.counted_seconds`' to say, so the three cover the same time.

A sample's value is the sample as recorded or, with a window, the plain mean of the usable
samples of the last `window_seconds` of the clock, the sample's own included. The window is
of the clock, so it holds at any recording rate, and never reaches back over a pause:

- a step of the clock longer than `MAX_STEP_SECONDS` is a pause, and the window starts
  anew after it; so it does after a step back, before which nothing is the past;
- a sample without a time is in no window;
- a sample that is not usable is left out of the average, and is not a zero in it;
- a stopped sample counts no time, and what it recorded is in the averages that follow.

A sample with no value, itself not usable or with nothing usable in its window, is in no
item: its seconds are not in the list.

`python -m app.athlete.zones_check` measures the two windows. Its first run, on 2026-12-23,
kept power's and could not try speed's: the counts stand beside each.
"""

import math
from collections import deque
from collections.abc import Sequence

from app.athlete.heart import MAX_STEP_SECONDS, counted_seconds
from app.athlete.quality import is_spike

# The windows the stored times are worked out with, in seconds; None is as recorded.
#
# Power's is the length of normalized power's window and of a key session's work. Kept after
# measuring on 2026-12-23, on the athlete's copy, 134 rides with measured power in 46 weeks,
# on the FTP Intervals.icu recorded on each. By how many points a week's shares moved against
# power as recorded, in weeks:
#
#   share, average   under 1   1 to 2   2 to 5   5 to 10   10 or more   median
#   high, 30 s            32        8        6         0            0     -0.3
#   low, 30 s             25        8       11         2            0     +0.8
#   high, 10 s            39        5        2         0            0     -0.2
#   low, 10 s             29       10        7         0            0     +0.6
#
# All 134 were recorded once a second (`power.sampled_once_a_second`) and none held a spike,
# so the rules for uneven steps and for spikes met nothing there; 111 held a pause.
POWER_WINDOW_SECONDS: float | None = 30.0
# Speed's is not measured: none of the 7 runs of that copy carries a threshold pace of
# Intervals.icu's, so no run could be compared.
SPEED_WINDOW_SECONDS: float | None = None

# Metres per second: item `b` of a time at each speed is the time at `b * SPEED_STEP`.
SPEED_STEP = 0.01

# Metres per second. A faster sample is not a run's speed. Unsourced; about 1:20 per km.
SPEED_CEILING = 12.5


def time_at_power(
    times: Sequence[float],
    power: Sequence[float],
    distance: Sequence[float] | None,
    *,
    window_seconds: float | None,
) -> list[float]:
    """The seconds at each whole watt: item `w` is the time at `w` watts.

    The list runs from 0 to the highest watt with time, so it is empty when nothing counts.
    The streams are the stored channels, NaN where a sample is missing, read to the shorter
    of `times` and `power`. A usable sample is finite, not below 0 and not a spike
    (`quality.is_spike`); 0 W is usable. A power is put at its nearest whole watt, a half
    going up.
    """
    n = min(len(times), len(power))
    usable = [
        watts if math.isfinite(watts) and watts >= 0 and not is_spike(watts) else math.nan
        for watts in power[:n]
    ]
    return _time_at(times, usable, distance, step=1.0, window_seconds=window_seconds)


def time_at_speed(
    times: Sequence[float],
    speed: Sequence[float],
    distance: Sequence[float] | None,
    *,
    ratios: Sequence[float] | None,
    window_seconds: float | None,
) -> list[float]:
    """The seconds at each speed: item `b` is the time at `b * SPEED_STEP` metres per second.

    Read as `time_at_power` reads a power. With `ratios`, what the slope costs at each
    sample (`grade.cost_ratios`), each speed is first multiplied by its own, 1 past their
    end. A usable speed is then finite, not below 0 and at most `SPEED_CEILING`.
    A speed is put at its nearest item. One on a half goes where dividing by `SPEED_STEP`
    in floating point leaves it, up or one item below that: 0.145 goes to item 14.
    """
    n = min(len(times), len(speed))
    flat = list(speed[:n])
    if ratios is not None:
        for i in range(min(n, len(ratios))):
            flat[i] *= ratios[i]
    usable = [
        metres if math.isfinite(metres) and 0 <= metres <= SPEED_CEILING else math.nan
        for metres in flat
    ]
    return _time_at(times, usable, distance, step=SPEED_STEP, window_seconds=window_seconds)


def _time_at(
    times: Sequence[float],
    usable: Sequence[float],
    distance: Sequence[float] | None,
    *,
    step: float,
    window_seconds: float | None,
) -> list[float]:
    """The counted seconds at each `step` of the samples' values; `usable` is NaN where not."""
    counted = counted_seconds(times, distance, len(usable))
    values = usable if window_seconds is None else _averages(times, usable, window_seconds)

    seconds: list[float] = []
    for value, lasted in zip(values, counted, strict=True):
        if lasted <= 0 or math.isnan(value):
            continue
        item = math.floor(value / step + 0.5)
        if item >= len(seconds):
            seconds.extend([0.0] * (item + 1 - len(seconds)))
        seconds[item] += lasted
    return seconds


def _averages(times: Sequence[float], usable: Sequence[float], window: float) -> list[float]:
    """The mean of the usable samples in the window that ends at each; NaN where there is none.

    One pass: a sample enters the running total once and leaves it once.
    """
    if not window > 0:
        raise ValueError("The window must be longer than 0 seconds")
    averages = [math.nan] * len(usable)
    held: deque[tuple[float, float]] = deque()
    total = 0.0
    last: float | None = None
    for i, value in enumerate(usable):
        now = times[i]
        if not math.isfinite(now):
            continue
        if last is not None and not 0 <= now - last <= MAX_STEP_SECONDS:
            held.clear()
        last = now
        while held and held[0][0] <= now - window:
            total -= held.popleft()[1]
        if not held:
            # What the subtractions left by rounding goes with the samples.
            total = 0.0
        if not math.isnan(value):
            held.append((now, value))
            total += value
        if held:
            averages[i] = total / len(held)
    return averages
