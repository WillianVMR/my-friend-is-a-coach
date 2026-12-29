"""How much harder a run was for its hills: the grade factor (spec 8.3).

Pure functions. The cost of running on a slope is the fifth-degree polynomial of
Minetti et al. 2002 (J Appl Physiol 93:1039-1046, Fig. 1B), in J/kg/m for a
gradient i as a fraction, fitted from -0.45 to +0.45:

    Cr(i) = 155.4 i^5 - 30.4 i^4 - 43.3 i^3 + 46.3 i^2 + 19.5 i + 3.6

Read in the paper itself on 2026-12-18, and the same in a reproduction of it. Its
ratio to the flat, Cr(i) / 3.6, is what a metre on that slope is worth in metres
on the flat. A gradient beyond the fitted range is held to its end.

The grade factor of a run is the distance it would have covered on the flat for
the same cost, over the distance it covered: above 1 for a hilly run. Its
grade-adjusted speed is its speed times the factor.

How a descent counts, and over how many metres a slope is read, are measured
choices (`DESCENTS`, `WINDOW_M`), settled by the measurement of step A1 of stage 5
(`app.athlete.grade_check`) and accepted by the athlete; the counts are next to
them.

`cost_ratios` gives the ratio at each sample of a recording, for reading a key run's
work by grade-adjusted pace (`app.adaptation.reads`): a sample's speed times its
ratio is the speed on the flat for the same cost.

How the recording is read:

- The profile is the altitude along the distance, from the samples whose distance
  rose above every distance before it and whose altitude is known; between two of
  them the altitude is a straight line. Standing still, or a step back of the
  distance, adds nothing to it.
- The slope at a point of the run is the rise of the profile over a window of
  `window_m` metres centred on it, held inside the run at its two ends.
- A step is the distance gained from one sample to the next whose distance rose. It
  counts at the slope of its middle, so a run sampled unevenly gives what the same
  run sampled each second gives, up to how the profile bends between samples. A
  step that ends or starts at a sample without an altitude counts as flat.
- How long a step took does not matter: the factor weighs distance, not time. A
  step across a pause (longer than `measured.PAUSE_OVER` seconds) counts its
  distance once, at its slope, like any other: the distance is road covered, and
  the altitude at both ends was measured. Counted as flat it would hide a climb
  made with the watch paused; left out, it would lose road the pace counts.
"""

import bisect
import math
from collections.abc import Sequence
from itertools import pairwise
from typing import Literal

# The polynomial's coefficients, highest power first, and its value on the flat.
MINETTI_RUNNING = (155.4, -30.4, -43.3, 46.3, 19.5, 3.6)
FLAT_COST = 3.6

# The gradients the polynomial was fitted over (Minetti et al. 2002).
MIN_GRADIENT = -0.45
MAX_GRADIENT = 0.45

Descents = Literal["curve", "flat", "half"]
# How a descent counts: as the curve gives it; as the flat (ratio 1); or midway.
DESCENT_WAYS: tuple[Descents, ...] = ("curve", "flat", "half")

# The windows the measurement compares, in metres.
WINDOWS_M = (20, 50, 100)

# Settled by the measurement of step A1 of stage 5, accepted by the athlete on
# 2026-12-18 ("Accept the curve"): Minetti's curve as published, descents as the
# curve gives them, over a window of 100 m. Measured that day on the local copy
# (`app.athlete.grade_check`, counts only): 4 outdoor runs, every one with altitude
# and Intervals.icu's `gap`, which lay where a speed in metres per second would on
# 4 of 4. Our grade-adjusted pace by the curve agreed with Intervals.icu's within 2%
# on 2 of 4 and within 5% on 3 of 4, the median of ours over theirs 1.007 at 100 m;
# descents counted as the flat agreed within 2% on 1 of 4, half on 2 of 4. No run
# carried Intervals.icu's load from pace. Four runs do not settle a variant: the
# curve is taken as published. The window is the checker's ruling from the noise
# test (`tests/athlete/test_grade.py`): over 100 m a noisy flat road reads within
# 0.002 of 1 by the curve, over 50 m within 0.005.
DESCENTS: Descents = "curve"
WINDOW_M = 100


def running_cost(gradient: float) -> float:
    """The cost of running at `gradient` (a fraction), in J/kg/m, held to the fitted range."""
    i = min(MAX_GRADIENT, max(MIN_GRADIENT, gradient))
    cost = 0.0
    for coefficient in MINETTI_RUNNING:
        cost = cost * i + coefficient
    return cost


def cost_ratio(gradient: float, descents: Descents) -> float:
    """What a metre at `gradient` is worth on the flat, a descent counted as `descents` says."""
    curve = running_cost(gradient) / FLAT_COST
    if gradient >= 0 or descents == "curve":
        return curve
    if descents == "flat":
        return 1.0
    return (curve + 1.0) / 2


def grade_factor(
    time: Sequence[float],
    distance: Sequence[float],
    altitude: Sequence[float],
    *,
    descents: Descents,
    window_m: float,
) -> float | None:
    """Flat-equivalent distance over distance, summed over the steps where the distance rose.

    The streams are the stored `time`, `distance` (metres) and `altitude` (metres)
    channels, NaN where a sample is missing, read to the shortest of the three; a
    sample without a time is left out. None when no altitude is known, when no
    distance was gained, or when the profile spans less than one window.
    """
    rises = rises_of(time, distance, altitude)
    profile = profile_of(rises, window_m)
    if profile is None:
        return None
    profile_at, profile_height = profile

    gained = 0.0
    flat_equivalent = 0.0
    for (start, start_height), (end, end_height) in pairwise(rises):
        step = end - start
        gained += step
        if not (math.isfinite(start_height) and math.isfinite(end_height)):
            flat_equivalent += step
            continue
        slope = slope_at(profile_at, profile_height, (start + end) / 2, window_m)
        flat_equivalent += step * cost_ratio(slope, descents)
    if gained <= 0:
        return None
    return flat_equivalent / gained


def cost_ratios(
    time: Sequence[float],
    distance: Sequence[float],
    altitude: Sequence[float],
    *,
    descents: Descents,
    window_m: float,
) -> list[float] | None:
    """The cost ratio at each sample, read as `grade_factor` reads the recording.

    One item a sample of `time`: the ratio at the slope of the profile at the sample's
    distance, and 1 where it cannot be told (no time, distance or altitude at the
    sample, or past the end of a shorter channel). None where `grade_factor` is.
    """
    profile = profile_of(rises_of(time, distance, altitude), window_m)
    if profile is None:
        return None
    at, height = profile
    n = min(len(time), len(distance), len(altitude))
    ratios = [1.0] * len(time)
    for k in range(n):
        if all(math.isfinite(value) for value in (time[k], distance[k], altitude[k])):
            ratios[k] = cost_ratio(slope_at(at, height, distance[k], window_m), descents)
    return ratios


def rises_of(
    time: Sequence[float], distance: Sequence[float], altitude: Sequence[float]
) -> list[tuple[float, float]]:
    """The samples whose distance rose above every one before it: (distance, altitude or NaN).

    Read to the shortest of the three channels; a sample without a time is left out.
    """
    rises: list[tuple[float, float]] = []
    furthest = -math.inf
    for k in range(min(len(time), len(distance), len(altitude))):
        if not math.isfinite(time[k]):
            continue
        at = distance[k]
        if not math.isfinite(at) or at <= furthest:
            continue
        furthest = at
        rises.append((at, altitude[k]))
    return rises


def profile_of(
    rises: Sequence[tuple[float, float]], window_m: float
) -> tuple[list[float], list[float]] | None:
    """The distances and altitudes of the profile; None when it spans less than a window."""
    if window_m <= 0:
        raise ValueError("the window must be longer than nothing")
    at = [one for one, height in rises if math.isfinite(height)]
    height = [one for _, one in rises if math.isfinite(one)]
    if len(at) < 2 or at[-1] - at[0] < window_m:
        return None
    return at, height


def slope_at(at: Sequence[float], height: Sequence[float], middle: float, window_m: float) -> float:
    """The rise of the profile over `window_m` metres centred on `middle`, held inside it."""
    low = middle - window_m / 2
    low = min(max(low, at[0]), at[-1] - window_m)
    return (height_at(at, height, low + window_m) - height_at(at, height, low)) / window_m


def height_at(at: Sequence[float], height: Sequence[float], point: float) -> float:
    """The profile's altitude at `point`, a straight line between its samples."""
    right = bisect.bisect_left(at, point)
    if right <= 0:
        return height[0]
    if right >= len(at):
        return height[-1]
    left = right - 1
    share = (point - at[left]) / (at[right] - at[left])
    return height[left] + share * (height[right] - height[left])
