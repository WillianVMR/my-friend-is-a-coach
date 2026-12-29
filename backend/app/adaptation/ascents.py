"""The climbs of an outdoor ride or run, found on its recording: the rows of the climbs on
the page of an activity (the activity's page, part 3).

A pure function: no database and no clock. `ascents` takes the decoded channels of an
activity and gives each climb with what it held. (`app.adaptation.weekly` has a `Climb` of
its own, a template's levels, so a climb of the road is an `Ascent` here.) The rules:

1. **The profile** is the grade factor's (`app.athlete.grade`), its own functions called
   here: the altitude along the distance, a straight line between samples. Without one (no
   altitude, no distance gained, or a road shorter than `WINDOW_M`) the climbs were not
   looked for, and the answer is None. A road with no climb answers none, an empty tuple.
2. **The grid.** The road is read at a point every `GRID_M` metres from the profile's first
   distance, a last partial step dropped. A point has two heights: the recorded one, the
   profile's altitude there, and a smoothed one, the mean of the profile's altitude at the
   points from `WINDOW_M` / 2 before it to `WINDOW_M` / 2 after it, `GRID_M` apart, each held
   inside the profile's two ends. The walk alone reads the smoothed heights; every other
   rule, and every number of a climb, reads the recorded ones.
3. **The walk** says roughly where a climb is: over the smoothed heights one noisy sample
   neither starts nor ends one. It keeps a start, the lowest point while nothing was gained,
   and a top, the highest point since. At a point that is no new high the climb ends when
   the road has dropped more than `DIP_SHARE` of what was gained from the start to the top,
   or has gone on from the top for more than `FLAT_SHARE` of the distance from the start to
   it. The end of the road ends it too. The walk goes on from the top, so the whole road is
   walked.
4. **Its two ends are set on the road as recorded.** The start is the lowest recorded point
   within `WINDOW_M` / 2 either side of the walk's start, the last of them when several are
   as low, and never before the top of the climb kept just before it: no two climbs share
   road. The top is the highest recorded point within `WINDOW_M` / 2 either side of the
   walk's top, the first of them when several are as high. A top that is not after its start
   is no climb.
5. **The flat ends are cut off.** While the first `WINDOW_M` metres rise less than
   `TRIM_GRADIENT`, the start moves one point on; then the same at the end, the top moving
   back. What gets shorter than `WINDOW_M` is no climb. It is **kept** when it is at least
   `MIN_LENGTH_M` long and its gain over its length is at least `MIN_GRADIENT`.
6. **On the clock**, the recording's own (`app.adaptation.thinned`, rule 2). A stop on the
   way up is counted; a stop at the foot or at the summit is not. An end is known only to
   `GRID_M`, so a stop that near to it, on the climb's side, is at the end too. The road's
   distances are taken in order, each farther than the one before, with the moment it was
   first reached. A **stand** is a step from one to the next that takes more than
   `PAUSE_OVER` seconds (`app.adaptation.measured`), whether the time jumps or the samples
   go on at one distance.
   - The climb **ends** when the first distance at or beyond its top was reached. With a
     stand among the steps before that one, it ends when the earliest stand began, at the
     moment that step's first distance was reached. The steps looked at begin no more than
     `GRID_M` before the top; the step across the top is looked at however long it is.
   - The climb **starts** at the last moment recorded before the road went beyond its start.
     With a stand among the steps after that, it starts when the latest stand was over, at
     the moment that step's second distance was reached. The steps looked at end no more
     than `GRID_M` after the start; the step that leaves it is looked at however long it is.

   The start is to the whole second before and the end to the whole second after: a moment
   that is a whole second is itself. A climb never starts before the one before it ended.
   Its seconds are its end less its start. One that does not end after it starts, as when
   the whole climb lies between two samples or the time goes backwards, has no place on the
   clock and is left out.
7. **What it held** is read as a repeat's window is (`app.adaptation.repeats`, rule 3, by
   its own function), over the recording's seconds whose moment is from its start up to but
   not including its end. A channel that is not as long as the time channel is none.

Nothing is rounded but the two ends on the clock, and nothing is judged.
"""

import bisect
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from app.adaptation.measured import PAUSE_OVER, Channel, laid, on_seconds
from app.adaptation.repeats import held_in
from app.adaptation.thinned import moments
from app.athlete import grade
from app.validation.violation import ON_THE_BOUND

# A climb is at least 500 m long at an average of 3% or steeper: the rule Garmin publishes
# for its bike computers. It is a product's rule, not a study's, and written for cycling;
# the athlete accepted it for a run too, with the plan of the activity's page (picks 8.1
# and 8.4).
MIN_LENGTH_M = 500
MIN_GRADIENT = 0.03

# Where a climb ends and what is cut off its ends (pick 8.2). Ours: no source gives any of
# the three. They are defaults until the athlete has run `app.athlete.climbs_check` and
# accepted them.
#
# A climb goes on through a dip that gives back no more than this share of its gain,
DIP_SHARE = 0.2
# and through a stretch with no new high no longer than this share of its length so far.
FLAT_SHARE = 1 / 3
# Its two ends rise at least this much, over `WINDOW_M` metres.
TRIM_GRADIENT = 0.02

# The metres the walk averages a height over, and how far around each end it finds, half of
# them on either side, the road's own end is looked for; the flat ends are read over as many.
# It is the window the grade factor reads a slope over, settled there on made-up noisy runs.
# Nothing was measured on a bike.
WINDOW_M = grade.WINDOW_M
# How finely the road is walked, in metres. A technical step, chosen by the checker; no
# source gives it. `WINDOW_M` / 2 is a whole number of these.
GRID_M = 10

# The grid points in half a window, and in a whole one.
_HALF_WINDOW = WINDOW_M // 2 // GRID_M
_WINDOW = 2 * _HALF_WINDOW

SECONDS_PER_HOUR = 3600


@dataclass(frozen=True)
class Ascent:
    """One climb. Metres, and nothing rounded but the two whole seconds."""

    # Along the recording's distance.
    start_m: float
    end_m: float
    # The recorded heights at its start and at its top.
    start_height: float
    top_height: float
    # Whole seconds on the recording's own clock, pauses included.
    starts_at: int
    ends_at: int
    # Over its span; None without a reading, or without the channel.
    heart_rate: float | None
    power: float | None
    # Seconds per kilometre.
    pace: float | None

    @property
    def length(self) -> float:
        return self.end_m - self.start_m

    @property
    def gain(self) -> float:
        return self.top_height - self.start_height

    @property
    def gradient(self) -> float:
        """Its gain over its length, a fraction."""
        return self.gain / self.length

    @property
    def seconds(self) -> int:
        """How long it took on the clock, a pause counted."""
        return self.ends_at - self.starts_at


def climb_rate(gain: float, seconds: int) -> float:
    """The metres climbed per hour of the clock."""
    return gain * SECONDS_PER_HOUR / seconds


def ascents(
    time: Sequence[float],
    distance: Sequence[float],
    altitude: Sequence[float],
    *,
    heart_rate: Sequence[float] | None = None,
    power: Sequence[float] | None = None,
    speed: Sequence[float] | None = None,
    min_length_m: float = MIN_LENGTH_M,
    min_gradient: float = MIN_GRADIENT,
    dip_share: float = DIP_SHARE,
    flat_share: float = FLAT_SHARE,
    trim_gradient: float = TRIM_GRADIENT,
) -> tuple[Ascent, ...] | None:
    """The climbs of the road in order; None when there is no profile to look for them on.

    The channels are the stored ones, NaN where a sample is missing; `distance` and
    `altitude` in metres, `speed` in metres per second, read for the pace.
    """
    profile = grade.profile_of(grade.rises_of(time, distance, altitude), WINDOW_M)
    if profile is None:
        return None
    at, _ = profile
    heights, smoothed = _grid(*profile)

    found: list[tuple[int, int]] = []
    for walked in _walked(smoothed, dip_share=dip_share, flat_share=flat_share):
        start, top = _on_the_road(heights, *walked, after=found[-1][1] if found else 0)
        ends = _trimmed(heights, start, top, trim_gradient)
        if ends is None:
            continue
        start, top = ends
        length = (top - start) * GRID_M
        gain = heights[top] - heights[start]
        if length >= min_length_m - ON_THE_BOUND and gain / length >= min_gradient - ON_THE_BOUND:
            found.append((start, top))
    if not found:
        return ()

    reached = _reached(time, distance)
    spans = on_seconds(time)
    clock = moments(time)
    given: Mapping[Channel, Sequence[float] | None] = {
        "heart_rate": heart_rate,
        "power": power,
        "pace": speed,
    }
    seconds = {
        channel: laid(samples, spans)
        for channel, samples in given.items()
        if samples is not None and len(samples) == len(time)
    }

    climbs: list[Ascent] = []
    for start, top in found:
        start_m, end_m = at[0] + start * GRID_M, at[0] + top * GRID_M
        starts_at = math.floor(_set_off(reached, start_m))
        if climbs:
            starts_at = max(starts_at, climbs[-1].ends_at)
        ends_at = math.ceil(_arrived(reached, end_m))
        if ends_at <= starts_at:
            continue
        inside = [index for index, one in enumerate(clock) if starts_at <= one < ends_at]
        held = {
            channel: held_in(channel, [readings[index] for index in inside])
            for channel, readings in seconds.items()
        }
        climbs.append(
            Ascent(
                start_m=start_m,
                end_m=end_m,
                start_height=heights[start],
                top_height=heights[top],
                starts_at=starts_at,
                ends_at=ends_at,
                heart_rate=held.get("heart_rate"),
                power=held.get("power"),
                pace=held.get("pace"),
            )
        )
    return tuple(climbs)


@dataclass(frozen=True)
class _Reached:
    """A distance the recording reached, farther than any before it."""

    metres: float
    # When it was first recorded, and when the last sample before a farther one was.
    first: float
    last: float


def _reached(time: Sequence[float], distance: Sequence[float]) -> list[_Reached]:
    """The distances reached, each farther than the one before."""
    reached: list[_Reached] = []
    for moment, metres in zip(time, distance, strict=False):
        if not (math.isfinite(moment) and math.isfinite(metres)):
            continue
        if not reached or metres > reached[-1].metres:
            reached.append(_Reached(metres, first=moment, last=moment))
        else:
            reached[-1] = replace(reached[-1], last=moment)
    return reached


def _stands(reached: Sequence[_Reached], step: int) -> bool:
    """Whether the step from this distance to the next is a stand (rule 6)."""
    return reached[step + 1].first - reached[step].first > PAUSE_OVER


def _set_off(reached: Sequence[_Reached], start: float) -> float:
    """The moment a climb that starts at this distance starts (rule 6)."""
    beyond = bisect.bisect_right(reached, start + ON_THE_BOUND, key=lambda one: one.metres)
    here = max(beyond - 1, 0)
    moment = reached[here].last
    for step in range(here, len(reached) - 1):
        if step > here and reached[step + 1].metres > start + GRID_M + ON_THE_BOUND:
            break
        if _stands(reached, step):
            moment = reached[step + 1].first
    return moment


def _arrived(reached: Sequence[_Reached], top: float) -> float:
    """The moment a climb whose top is at this distance ends (rule 6)."""
    there = bisect.bisect_left(reached, top - ON_THE_BOUND, key=lambda one: one.metres)
    there = min(there, len(reached) - 1)
    moment = reached[there].first
    # A sample on the top itself, to a hair, has no step across it.
    across = there - 1 if reached[there].metres > top + ON_THE_BOUND else None
    for step in range(there - 1, -1, -1):
        if step != across and reached[step].metres < top - GRID_M - ON_THE_BOUND:
            break
        if _stands(reached, step):
            moment = reached[step].first
    return moment


def _grid(at: Sequence[float], height: Sequence[float]) -> tuple[list[float], list[float]]:
    """The recorded and the smoothed height at each point of the grid (rule 2)."""
    # A road that is a whole number of steps on paper is one here too.
    steps = math.floor((at[-1] - at[0]) / GRID_M + ON_THE_BOUND)
    # The points a mean reads are the grid's own, and those past the two ends, where
    # `height_at` holds the profile's first and last altitudes.
    read = [
        grade.height_at(at, height, at[0] + point * GRID_M)
        for point in range(-_HALF_WINDOW, steps + _HALF_WINDOW + 1)
    ]
    readings = _WINDOW + 1
    return (
        read[_HALF_WINDOW : _HALF_WINDOW + steps + 1],
        [sum(read[point : point + readings]) / readings for point in range(steps + 1)],
    )


def _on_the_road(heights: Sequence[float], start: int, top: int, *, after: int) -> tuple[int, int]:
    """The two ends of the walk set on the recorded heights, the start at or beyond the point
    `after` (rule 4)."""
    starts = range(
        max(start - _HALF_WINDOW, after), min(start + _HALF_WINDOW, len(heights) - 1) + 1
    )
    tops = range(max(top - _HALF_WINDOW, 0), min(top + _HALF_WINDOW, len(heights) - 1) + 1)
    return (
        min(starts, key=lambda point: (heights[point], -point)),
        max(tops, key=lambda point: (heights[point], -point)),
    )


def _walked(
    heights: Sequence[float], *, dip_share: float, flat_share: float
) -> list[tuple[int, int]]:
    """Each start and top the walk closes over the smoothed heights, as points of the grid
    (rule 3)."""
    closed = []
    start = top = 0
    here = 1
    while here < len(heights):
        if heights[here] > heights[top]:
            top = here
        elif top == start:
            # Nothing gained yet: a lower point is the start, and so is one as high, which
            # is the walk going one step on.
            start = top = here
        elif (
            heights[top] - heights[here]
            > dip_share * (heights[top] - heights[start]) + ON_THE_BOUND
            or here - top > flat_share * (top - start) + ON_THE_BOUND
        ):
            closed.append((start, top))
            start = here = top
        here += 1
    if top > start:
        closed.append((start, top))
        # What follows the top is short, but it is road: it is walked like the rest.
        rest = _walked(heights[top:], dip_share=dip_share, flat_share=flat_share)
        closed.extend((top + one, top + other) for one, other in rest)
    return closed


def _trimmed(
    heights: Sequence[float], start: int, top: int, trim_gradient: float
) -> tuple[int, int] | None:
    """The climb without its flat ends, None when less than a window is left (rule 5)."""
    least = trim_gradient * WINDOW_M - ON_THE_BOUND
    while top - start >= _WINDOW and heights[start + _WINDOW] - heights[start] < least:
        start += 1
    while top - start >= _WINDOW and heights[top] - heights[top - _WINDOW] < least:
        top -= 1
    return (start, top) if top - start >= _WINDOW else None
