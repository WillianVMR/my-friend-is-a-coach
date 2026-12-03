"""The planned load of a session, from its steps (spec 8.5).

A planned session gets the normalized power of spec 8.2 worked out over its
planned steps, so that planned and completed load share one formula. Each
second of the session holds the middle of its step's range as a fraction of
FTP: the step's own fraction for a step at FTP, its `power_equivalent` for a
step at LTHR, the power the step stands for (spec 8.5). The resolved watts or
beats are never read, so the load does not depend on the athlete's thresholds.
"""

from collections.abc import Iterable

from app.athlete.power import load, normalized_power
from app.planner.model import Item, PlannedStep, flat_steps


def _middle(step: PlannedStep) -> float:
    # A step at LTHR always has its power equivalent: the model refuses one without.
    low, high = step.power_equivalent if step.power_equivalent is not None else step.fraction
    return (low + high) / 2


def planned_load(items: Iterable[Item]) -> float:
    """The load of a session's steps: hours x normalized^2 x 100, an hour at FTP scoring 100.

    The steps are taken in the order ridden, each repeat unrolled, one number a
    second. That series is in fractions of FTP, so it goes through the load of a
    completed ride, `app.athlete.power.load`, with an FTP of 1; the hours are the
    session's planned time.

    A session of fewer than 30 seconds has no normalized power (spec 8.2), so its
    planned load is 0.0.
    """
    seconds: list[float] = []
    for step in flat_steps(items):
        seconds.extend([_middle(step)] * step.seconds)
    normalized = normalized_power(seconds)
    if normalized is None:
        return 0.0
    planned = load(len(seconds), normalized, 1)
    if planned is None:
        # Cannot happen: the session has seconds and a normalized power, and the FTP is 1.
        raise RuntimeError("a session with a normalized power has a load")
    return planned
