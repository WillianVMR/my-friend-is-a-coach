"""The planned load of a session, from its steps (spec 8.5), by its sport.

A ride gets the normalized power of spec 8.2 worked out over its planned
steps, so that planned and completed load share one formula. Each second of
the ride holds the middle of its step's range as a fraction of FTP: the step's
own range for a step at FTP, its `power_equivalent` for a step at LTHR, the
power the step stands for (spec 8.5). The load is worked out from the ride's
shape alone, its (seconds, middle) pairs, and remembered by shape
(`load_of_shape`).

A run counts each step's seconds at the middle of its range, a fraction of
threshold speed: hours x mean^2 x 100, the mean weighted by seconds. A swim
counts its average speed over the CSS speed: hours x ratio^3 x 100. Neither has
the 30-second rule of the normalized power.

The resolved numbers are never read. The bike's and the run's load read no
threshold either, so the same ride or run has the same planned load for any
athlete. The swim's reads the CSS, because an offset in seconds per 100 m is a
different share of a fast and of a slow CSS, and the length a step by time
covers follows from its pace.
"""

import functools
import math
from collections.abc import Iterable, Sequence

from app.athlete.power import load, normalized_power
from app.methodology.schema import Sport
from app.planner.model import Item, PlannedStep, Snapshot, flat_steps

SECONDS_IN_AN_HOUR = 3_600
METRES_IN_A_PACE = 100
PERCENT = 100


def _middle(step: PlannedStep) -> float:
    # A step at LTHR always has its power equivalent: the model refuses one without.
    low, high = step.power_equivalent if step.power_equivalent is not None else step.range
    return (low + high) / 2


def _range_middle(step: PlannedStep) -> float:
    low, high = step.range
    return (low + high) / 2


# A session's shape: one (seconds, middle) pair a step, in the order ridden,
# repeats unrolled.
Shape = tuple[tuple[int, float], ...]


# Remembered because the week builder builds the same rides many times over while
# it looks for the longest easy riding a week can hold, and a five-hour ride is
# 18,000 seconds through the rolling average each time. The function is pure, so
# a remembered value is the value; the bound keeps the memory small.
@functools.lru_cache(maxsize=4_096)
def load_of_shape(shape: Shape) -> float:
    """The load of a session of this shape: hours x normalized^2 x 100.

    Each second holds its step's middle, a fraction of FTP. That series goes
    through the load of a completed ride, `app.athlete.power.load`, with an FTP
    of 1; the hours are the session's planned time. Under 30 seconds there is
    no normalized power (spec 8.2), and the load is 0.0.
    """
    seconds: list[float] = []
    for length, middle in shape:
        seconds.extend([middle] * length)
    normalized = normalized_power(seconds)
    if normalized is None:
        return 0.0
    planned = load(len(seconds), normalized, 1)
    if planned is None:
        # Cannot happen: the session has seconds and a normalized power, and the FTP is 1.
        raise RuntimeError("a session with a normalized power has a load")
    return planned


def _run_load(steps: Sequence[PlannedStep]) -> float:
    total = sum(step.seconds for step in steps)
    if total == 0:
        return 0.0
    mean = math.fsum(step.seconds * _range_middle(step) for step in steps) / total
    return total / SECONDS_IN_AN_HOUR * mean**2 * PERCENT


def _swim_load(steps: Sequence[PlannedStep], css: float | None) -> float:
    if css is None:
        raise ValueError("a swim's planned load reads the CSS, and the snapshot holds none")
    total = sum(step.seconds for step in steps)
    if total == 0:
        return 0.0
    metres: list[float] = []
    for step in steps:
        if step.metres is not None:
            metres.append(step.metres)
            continue
        pace = css + _range_middle(step)
        if not pace > 0:
            raise ValueError(
                "a swim step by time needs a pace above zero at the middle of its range"
            )
        metres.append(METRES_IN_A_PACE * step.seconds / pace)
    speed = math.fsum(metres) / total
    ratio = speed * css / METRES_IN_A_PACE
    return total / SECONDS_IN_AN_HOUR * ratio**3 * PERCENT


def planned_load(sport: Sport, items: Iterable[Item], snapshot: Snapshot) -> float:
    """The planned load of a session of `sport` from its steps, each repeat unrolled.

    - `bike`: hours x normalized^2 x 100, an hour at FTP scoring 100. One number
      a second, in the order ridden: the middle of the step's range as a
      fraction of FTP (of its power equivalent at LTHR). A ride of fewer than
      30 seconds has no normalized power (spec 8.2), so its planned load is
      0.0. The snapshot is not read.
    - `run`: hours x mean^2 x 100, the mean being the middle of each step's
      range, a fraction of threshold speed, weighted by its seconds; an hour at
      threshold speed scores 100. The snapshot is not read.
    - `swim`: hours x ratio^3 x 100, the ratio being the average speed over the
      CSS speed (100 / CSS metres a second). A step covers its `metres`, or,
      by time, 100 x seconds / (CSS + the middle of its offsets). An hour at
      CSS scores 100. Raises ValueError when the snapshot holds no CSS, and
      when a step by time has no pace above zero at the middle of its range;
      `app.planner.sessions` never asks so (`can_resolve`).

    No steps at all is no load, 0.0, for every sport.
    """
    steps = flat_steps(items)
    if sport == "run":
        return _run_load(steps)
    if sport == "swim":
        return _swim_load(steps, snapshot.css)
    return load_of_shape(tuple((step.seconds, _middle(step)) for step in steps))
