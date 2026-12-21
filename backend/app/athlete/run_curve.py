"""A run's best efforts: the furthest it went in each of a set of durations (spec 8.3).

Pure functions, the run's counterpart of the power curve (`app.athlete.power`). For
each of `CURVE_DURATIONS`, from 3 to 30 minutes, the most metres covered in that many
seconds, in two forms:

- **as recorded**, from the distance channel;
- **flat-equivalent**, each step of distance times the cost ratio of its slope, by the
  curve of `app.athlete.grade` (`cost_ratio`, with its `DESCENTS` and `WINDOW_M`): the
  metres the same effort would have covered on the flat. A run with no altitude
  profile has no flat-equivalent form.

Both feed the proposal of a threshold pace from critical speed
(`app.athlete.critical_speed`), step A2 of stage 5.

How the recording is read:

- **The samples.** A sample counts where its time and its distance are known and its
  time is later than the sample before; any other is left out. A distance that falls
  by more than `FALL_TOLERANCE_M` below the furthest before it refuses the recording;
  a smaller fall is held at the furthest, so the distance never goes back.
- **On the clock.** The run is laid on whole seconds from its first sample to its last,
  and a pause is time that passes, as in the power curve: an effort across a stop is
  slower, never dropped.
- **Between two samples.** A step of the clock of at most `STEP_OVER` seconds is
  ordinary sampling: the distance is a straight line between them, so a run sampled
  unevenly gives what the same run sampled each second gives. A longer step is a pause
  when the distance stood still across it, by the rule of the stream checks
  (`app.athlete.quality.gaps`): the distance is held until the next sample. When the
  distance went on across it, it is a hole, a stretch the watch did not record while
  the athlete moved: up to `HOLE_LIMIT_SECONDS` the distance is a straight line across
  it, and a longer one refuses the recording.
- **Too few samples.** Fewer than two samples that count refuse the recording. A run
  shorter than a duration has no value there, like a ride.

The flat-equivalent distance is read as `app.athlete.grade.grade_factor` reads it, and
the two agree: its total over the recorded total is the run's grade factor. That
module offers the factor of a whole run and not the cost of each step, so the profile
and the slope are read here again in the same way (`_flat_equivalent`), with its
public `cost_ratio`, `DESCENTS` and `WINDOW_M`.
"""

import bisect
import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

from app.athlete.grade import DESCENTS, WINDOW_M, cost_ratio
from app.athlete.quality import GAP_METRES, GAP_METRES_PER_SECOND

# Durations, in seconds, at which a run's best efforts are kept: those of the power
# curve from 3 to 30 minutes (`app.athlete.power.CURVE_DURATIONS`).
CURVE_DURATIONS = (180, 240, 300, 360, 420, 480, 600, 720, 900, 1200, 1500, 1800)

# A step of the clock up to this many seconds is ordinary sampling. The same limit
# as the matching's pause (`app.adaptation.measured.PAUSE_OVER`) and the stream
# checks' jump (`app.athlete.quality.JUMP_SECONDS`).
STEP_OVER = 10.0

# The longest hole laid as a straight line; a longer one refuses the recording.
# Proposed, to be accepted by the athlete (step A2 of stage 5). A sixth of the
# shortest duration: a hole's distance is known and only how it was spread across
# the hole is guessed, so within half a minute the guess can move a 3-minute best by
# little. Across a longer one a jump of position could pass for running. Of 344
# jumps of the clock counted on 2026-12-01 (`app.athlete.quality`), one moved more
# than ten metres.
HOLE_LIMIT_SECONDS = 30.0

# A fall of the distance up to this many metres is the device's rounding and is held
# at the furthest; a larger one refuses the recording. Proposed, to be accepted by
# the athlete (step A2 of stage 5): a metre is 0.2% of the shortest effort at an easy
# pace.
FALL_TOLERANCE_M = 1.0

Refusal = Literal["too_few_samples", "distance_falls", "hole"]
# The reasons in the order they are printed.
REFUSALS: tuple[Refusal, ...] = ("too_few_samples", "distance_falls", "hole")


@dataclass(frozen=True)
class RunEfforts:
    """A run's best distances, in metres, by duration in seconds, shortest first."""

    recorded: dict[int, float]
    # None for a run with no altitude profile (`_flat_equivalent`).
    flat: dict[int, float] | None


@dataclass(frozen=True)
class Refused:
    """A recording the efforts are not read from, and why."""

    reason: Refusal


def run_efforts(
    time: Sequence[float],
    distance: Sequence[float],
    altitude: Sequence[float] | None = None,
) -> RunEfforts | Refused:
    """The run's best efforts as recorded and flat-equivalent, or why it is refused.

    The streams are the stored `time` (seconds), `distance` (metres) and `altitude`
    (metres) channels, NaN where a sample is missing; the first two are read to the
    shorter of them, and an altitude sample beyond its channel's end counts as missing.
    """
    kept: list[int] = []
    held: list[float] = []
    furthest = -math.inf
    for k in range(min(len(time), len(distance))):
        if not (math.isfinite(time[k]) and math.isfinite(distance[k])):
            continue
        if kept and time[k] <= time[kept[-1]]:
            continue
        if distance[k] < furthest - FALL_TOLERANCE_M:
            return Refused("distance_falls")
        furthest = max(furthest, distance[k])
        kept.append(k)
        held.append(furthest)
    if len(kept) < 2:
        return Refused("too_few_samples")

    clock = [float(time[k]) for k in kept]
    lines: list[bool] = []
    for (start, end), (gone, reached) in zip(pairwise(clock), pairwise(held), strict=True):
        lasted, moved = end - start, reached - gone
        if lasted <= STEP_OVER:
            lines.append(True)
        elif moved >= GAP_METRES and moved / lasted >= GAP_METRES_PER_SECOND:
            if lasted > HOLE_LIMIT_SECONDS:
                return Refused("hole")
            lines.append(True)
        else:
            lines.append(False)

    recorded = _best(_on_the_clock(clock, held, lines))
    heights = None
    if altitude is not None:
        heights = [altitude[k] if k < len(altitude) else math.nan for k in kept]
    flat_distance = None if heights is None else _flat_equivalent(held, heights)
    flat = None if flat_distance is None else _best(_on_the_clock(clock, flat_distance, lines))
    return RunEfforts(recorded=recorded, flat=flat)


def _on_the_clock(
    clock: Sequence[float], reached: Sequence[float], lines: Sequence[bool]
) -> list[float]:
    """The distance reached at each whole second from the first sample to the last.

    Between two samples a straight line where `lines` says so, and otherwise the
    first sample's distance held until the second.
    """
    first = clock[0]
    seconds = math.floor(clock[-1] - first)
    out: list[float] = []
    segment = 0
    for second in range(seconds + 1):
        at = first + second
        while segment < len(lines) - 1 and at >= clock[segment + 1]:
            segment += 1
        start, end = clock[segment], clock[segment + 1]
        gone, next_reached = reached[segment], reached[segment + 1]
        if at >= end:
            out.append(next_reached)
        elif lines[segment]:
            out.append(gone + (next_reached - gone) * (at - start) / (end - start))
        else:
            out.append(gone)
    return out


def _best(reached: Sequence[float]) -> dict[int, float]:
    """The most distance gained in each of `CURVE_DURATIONS` the run is long enough for."""
    best: dict[int, float] = {}
    for duration in CURVE_DURATIONS:
        if duration >= len(reached):
            break
        best[duration] = max(
            reached[end] - reached[end - duration] for end in range(duration, len(reached))
        )
    return best


def _flat_equivalent(reached: Sequence[float], heights: Sequence[float]) -> list[float] | None:
    """The flat-equivalent distance reached at each sample, or None without a profile.

    As `app.athlete.grade.grade_factor` reads it: the profile is the altitude along the
    distance at the samples whose distance rose and whose altitude is known; a step of
    distance counts at the slope of its middle, over `WINDOW_M` metres held inside the
    profile, and as flat where either end has no altitude. None when the profile has
    fewer than two points or spans less than one window.
    """
    rises = [k for k in range(len(reached)) if k == 0 or reached[k] > reached[k - 1]]
    profile_at = [reached[k] for k in rises if math.isfinite(heights[k])]
    profile_height = [heights[k] for k in rises if math.isfinite(heights[k])]
    if len(profile_at) < 2 or profile_at[-1] - profile_at[0] < WINDOW_M:
        return None

    flat = [0.0]
    for k in range(1, len(reached)):
        step = reached[k] - reached[k - 1]
        if step <= 0:
            flat.append(flat[-1])
            continue
        # The step's start is the last sample whose distance rose, as the distance is
        # held: the sample before, whose distance is that one's.
        start_height = heights[_last_rise(reached, k - 1)]
        if not (math.isfinite(start_height) and math.isfinite(heights[k])):
            flat.append(flat[-1] + step)
            continue
        middle = (reached[k - 1] + reached[k]) / 2
        slope = _slope(profile_at, profile_height, middle)
        flat.append(flat[-1] + step * cost_ratio(slope, DESCENTS))
    return flat


def _last_rise(reached: Sequence[float], k: int) -> int:
    """The first sample that reached the distance sample `k` holds."""
    while k > 0 and reached[k - 1] == reached[k]:
        k -= 1
    return k


def _slope(at: Sequence[float], height: Sequence[float], middle: float) -> float:
    """The rise of the profile over `WINDOW_M` metres centred on `middle`, held inside it."""
    low = min(max(middle - WINDOW_M / 2, at[0]), at[-1] - WINDOW_M)
    return (_height(at, height, low + WINDOW_M) - _height(at, height, low)) / WINDOW_M


def _height(at: Sequence[float], height: Sequence[float], point: float) -> float:
    """The profile's altitude at `point`, a straight line between its samples."""
    right = bisect.bisect_left(at, point)
    if right <= 0:
        return height[0]
    if right >= len(at):
        return height[-1]
    left = right - 1
    share = (point - at[left]) / (at[right] - at[left])
    return height[left] + share * (height[right] - height[left])
