"""The seconds of training done in each of the three zones (spec 4.3, 8.1).

Pure functions. Each takes the seconds at each value that one recording gave, at each
watt or speed (`app.athlete.zone_time`) or at each heart rate
(`app.athlete.heart.time_at_heart_rate`), and the threshold to read them against.

Which zone a value is in is asked of `zone_of`, the function that zones a planned step:
the value, as a fraction of the threshold, is a target whose range is that one point. So
what is planned and what is done draw the line in one place, and no boundary is written
here. Which threshold holds on an activity's day is the caller's to say.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from app.athlete.zone_time import SPEED_STEP
from app.planner.model import Anchor
from app.planner.zones import ZONES, Zone, zone_of

_METRES_PER_KM = 1000.0


@dataclass(frozen=True)
class ZoneSeconds:
    """Seconds done in each of the three zones."""

    low: float
    moderate: float
    high: float

    @property
    def total(self) -> float:
        return self.low + self.moderate + self.high


def power_zone_seconds(time_at: Sequence[float], ftp: float) -> ZoneSeconds:
    """The zones of the seconds at each whole watt (`time_at_power`), against an FTP in watts."""
    return _zone_seconds("ftp", time_at, step=1.0, threshold=_held(ftp))


def speed_zone_seconds(time_at: Sequence[float], threshold_pace: float) -> ZoneSeconds:
    """The zones of the seconds at each speed (`time_at_speed`), against a pace in s per km."""
    threshold_speed = _METRES_PER_KM / _held(threshold_pace)
    return _zone_seconds("threshold_pace", time_at, step=SPEED_STEP, threshold=threshold_speed)


def heart_zone_seconds(time_at: Sequence[float], lthr: float) -> ZoneSeconds:
    """The zones of the seconds at each whole heart rate, against an LTHR in beats a minute."""
    return _zone_seconds("lthr", time_at, step=1.0, threshold=_held(lthr))


def _held(threshold: float) -> float:
    if not (math.isfinite(threshold) and threshold > 0):
        raise ValueError("A threshold must be a finite number above 0")
    return threshold


def _zone_seconds(
    anchor: Anchor, time_at: Sequence[float], *, step: float, threshold: float
) -> ZoneSeconds:
    """The seconds of each item in the zone of its value, `item * step`, over the threshold."""
    seconds: dict[Zone, float] = dict.fromkeys(ZONES, 0.0)
    for item, lasted in enumerate(time_at):
        if lasted > 0:
            fraction = item * step / threshold
            seconds[zone_of(anchor, (fraction, fraction))] += lasted
    return ZoneSeconds(low=seconds["low"], moderate=seconds["moderate"], high=seconds["high"])
