"""Normalized power, load and the power curve of one ride (spec 8.2 and 8.5).

Pure functions. Normalized power and the curve take the samples of a trainer
ride, which carry one sample per recorded second (spec 7.1); the load takes
numbers already stored, normalized power among them, and the FTP of the
ride's day (`app.athlete.activity_load`).

Where the spec left a choice open, it was made by measuring which variant
gives what Intervals.icu gives for the same rides (spec 8.8); each choice is
marked here, next to the formula. The measurements did not all point the same
way: normalized power skips pauses, and the power curve counts them as zero.
"""

import math
from collections.abc import Sequence
from itertools import pairwise
from statistics import median

# The rolling average behind normalized power, in samples.
NORMALIZED_POWER_WINDOW = 30

# Durations, in seconds, at which a power curve is kept: 5 seconds to 4 hours,
# closer together where the curve bends most.
CURVE_DURATIONS = (
    *(5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 75, 90),
    *(120, 150, 180, 240, 300, 360, 420, 480, 600, 720, 900),
    *(1200, 1500, 1800, 2400, 3000, 3600, 4500, 5400, 7200, 9000, 10800, 12600, 14400),
)


def normalized_power(power: Sequence[float]) -> float | None:
    """Average power weighted toward hard efforts, or None for under 30 samples.

    A 30-sample rolling average, each value raised to the fourth power, the
    mean of those, and its fourth root.

    Matched to Intervals.icu:
    - The samples are taken in a row. A paused recording has no samples for the
      pause (spec 7.1), and none are made up: the pause is skipped, not counted
      as zero watts.
    - Averages start at the 30th sample. The first 29 get no shorter window.
    """
    window = NORMALIZED_POWER_WINDOW
    watts = _watts(power)
    if len(watts) < window:
        return None
    rolling = sum(watts[:window])
    fourth_powers = (rolling / window) ** 4
    for index in range(window, len(watts)):
        rolling += watts[index] - watts[index - window]
        fourth_powers += (rolling / window) ** 4
    return float((fourth_powers / (len(watts) - window + 1)) ** 0.25)


def load(
    moving_seconds: int | None, normalized_watts: float | None, ftp: int | None
) -> float | None:
    """One number for a ride: an hour at threshold scores 100 (spec 8.5).

    hours x (normalized power / FTP)^2 x 100. Matched to Intervals.icu: the
    hours are moving time, not the time from start to finish.
    """
    if not moving_seconds or normalized_watts is None or not ftp:
        return None
    return moving_seconds / 3600 * (normalized_watts / ftp) ** 2 * 100


def power_curve(time: Sequence[float], power: Sequence[float]) -> dict[int, float]:
    """The best average power for each of CURVE_DURATIONS the ride is long enough for.

    Matched to Intervals.icu: unlike normalized power, the curve runs on the
    clock. A pause counts as zero watts, so a rest in the middle of an effort
    is part of the effort, and a ride is as long as the time from its first
    sample to its last. With pauses skipped, as in normalized power, the
    20-minute value agreed on 69 of 131 rides and the 60-minute one on 11 of
    50; on the clock, on 130 and 49.
    """
    watts = _on_the_clock(time, power)
    sums = [0.0]
    for sample in watts:
        sums.append(sums[-1] + sample)
    curve: dict[int, float] = {}
    for duration in CURVE_DURATIONS:
        if duration > len(watts):
            break
        best = max(sums[end] - sums[end - duration] for end in range(duration, len(sums)))
        curve[duration] = best / duration
    return curve


def sampled_once_a_second(time: Sequence[float]) -> bool:
    """Whether a recording has one sample per second, pauses aside.

    The functions above count samples as seconds. That holds for trainer
    rides; the watch records some activities at uneven steps (spec 7.1), and
    nothing may assume a rate without reading the time channel.
    """
    if len(time) < 2:
        return False
    return median(later - earlier for earlier, later in pairwise(time)) == 1


def _on_the_clock(time: Sequence[float], power: Sequence[float]) -> list[float]:
    """A value for every second from the first sample to the last; zero where none was recorded."""
    if not time:
        return []
    first = int(time[0])
    seconds = [0.0] * (int(time[-1]) - first + 1)
    for offset, sample in zip(time, _watts(power), strict=True):
        seconds[int(offset) - first] = sample
    return seconds


def _watts(power: Sequence[float]) -> list[float]:
    # A sample the device missed counts as no power. Not seen in a real ride yet.
    return [0.0 if math.isnan(sample) else float(sample) for sample in power]
