"""One activity's recording thinned so that a chart can draw it.

A pure function: no database and no clock. `thin` takes the decoded channels of an
activity and gives at most `POINTS` points, each standing for a whole number of
seconds on the recording's own clock, with the mean, the highest and the last value
of each channel. The rules:

1. **The recording on seconds** is `app.adaptation.measured`'s first rule, its own
   functions called here (`on_seconds`, `laid`): a sample stands for the seconds until
   the next one, or for one second before a pause and at the end.
2. **The clock** is the time channel's own values, pauses included, as the flags of the
   stream checks use it: the k-th second, from 0, that a sample stands for is at the
   sample's time plus k (`moments`).
3. **The point's length.** With `end` the floor of the greatest moment plus 1, a point
   stands for the smallest whole number of seconds p, from 1, with which the points,
   `ceil(end / p)` of them, are no more than asked. Point j covers the clock from j * p
   up to but not including (j + 1) * p.
4. **A second falls** in the point its moment is in. One whose moment is no finite
   number, or is below 0, is in none; a time channel that goes backwards is read as it
   is, each second where its moment says.
5. **A point's values** are over its seconds that have a reading (a missing sample is
   NaN and is none): their mean, the greatest, and the one at the greatest moment, of
   equal moments the later in the recording. A point with no reading of a channel has
   None in all three, which is how a pause shows.
6. **Nothing has a meaning here**: no channel is known from another, and nothing is
   rounded, cut off or taken for a spike.
7. An empty recording has no points, and its point is one second long.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.adaptation.measured import laid, on_seconds

# The most points a chart is given.
POINTS = 600


@dataclass(frozen=True)
class ThinnedChannel:
    """A channel's values, one a point, None where the point has no reading."""

    # The mean of the point's seconds that have a reading.
    mean: tuple[float | None, ...]
    # The highest reading among them.
    highest: tuple[float | None, ...]
    # The reading of the point's latest second that has one.
    last: tuple[float | None, ...]


@dataclass(frozen=True)
class Thinned:
    """A recording as at most so many points of equal length."""

    # What one point stands for, a whole number from 1.
    point_seconds: int
    # Where each point starts on the recording's clock.
    seconds: tuple[int, ...]
    # Every channel given, in the order given.
    channels: Mapping[str, ThinnedChannel]


def moments(time: Sequence[float]) -> list[float]:
    """Where each of the recording's seconds is on its own clock (rule 2)."""
    return [
        moment + second
        for moment, span in zip(time, on_seconds(time), strict=True)
        for second in range(span)
    ]


def thin(
    time: Sequence[float], channels: Mapping[str, Sequence[float]], *, points: int = POINTS
) -> Thinned:
    """The recording as at most `points` points. Missing samples are NaN, as
    `decode_samples` gives them.

    Raises a ValueError for a channel that is not as long as the time channel, and for
    fewer points than one.
    """
    if points < 1:
        raise ValueError("a recording is thinned to at least one point")
    if any(len(samples) != len(time) for samples in channels.values()):
        raise ValueError("every channel of an activity is as long as its time channel")

    spans = on_seconds(time)
    clock = moments(time)
    end = max((math.floor(one) + 1 for one in clock if _on_the_clock(one)), default=0)
    # Whole numbers divided and rounded up, with no float between.
    point_seconds = max(1, -(-end // points))
    count = -(-end // point_seconds)
    point_of = [math.floor(one) // point_seconds if _on_the_clock(one) else None for one in clock]
    return Thinned(
        point_seconds=point_seconds,
        seconds=tuple(index * point_seconds for index in range(count)),
        channels={
            name: _thinned(laid(samples, spans), clock, point_of, count)
            for name, samples in channels.items()
        },
    )


def _on_the_clock(moment: float) -> bool:
    """Whether a second at this moment falls in a point (rule 4)."""
    return math.isfinite(moment) and moment >= 0


def _thinned(
    readings: Sequence[float],
    clock: Sequence[float],
    point_of: Sequence[int | None],
    count: int,
) -> ThinnedChannel:
    """One channel's values at each of `count` points (rule 5)."""
    totals = [0.0] * count
    present = [0] * count
    highest: list[float | None] = [None] * count
    last: list[float | None] = [None] * count
    # The moment of each point's last reading so far.
    latest = [-math.inf] * count
    for reading, moment, point in zip(readings, clock, point_of, strict=True):
        if point is None or math.isnan(reading):
            continue
        totals[point] += reading
        present[point] += 1
        most = highest[point]
        if most is None or reading > most:
            highest[point] = reading
        if moment >= latest[point]:
            latest[point] = moment
            last[point] = reading
    return ThinnedChannel(
        mean=tuple(
            None if seconds == 0 else total / seconds
            for total, seconds in zip(totals, present, strict=True)
        ),
        highest=tuple(highest),
        last=tuple(last),
    )
