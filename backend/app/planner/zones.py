"""The zone of a target, and the time a plan spends in each zone (spec 8.1).

A week's shares count time by intensity: each planned step's seconds go to the
zone of its target, so the warm-up and the recoveries of an interval session are
low time and only its work above the second boundary is high (spec 8.1, 11.1).

A target is a range, and a range may straddle a boundary. Its zone is that of
its middle, (low + high) / 2, against its own anchor's boundaries (decided on
2026-12-03, step 9 of stage 2): one rule for every step, with no share of a
step split between two zones. An LTHR step is zoned by its heart rate, not by
the power it stands for.

A run's range is fractions of threshold speed, read like FTP's. A swim's is an
offset in seconds per 100 m from the CSS pace, where a larger number is slower:
its middle is low above CSS + 6 s, moderate from CSS + 6 s down to CSS, both
included, and high when faster than CSS.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from app.planner.model import Anchor, Item, TargetRange, flat_steps

Zone = Literal["low", "moderate", "high"]
ZONES: tuple[Zone, ...] = ("low", "moderate", "high")

# The boundaries of spec 8.1, as fractions of the anchor. They are its defaults,
# not yet reviewed by the athlete (R9).
#
# FTP: low up to 75% included, moderate up to 100% included, high above.
FTP_LOW_UP_TO = 0.75
FTP_MODERATE_UP_TO = 1.00
# LTHR: low under 90%, moderate under 100%, high from 100%.
LTHR_LOW_UNDER = 0.90
LTHR_MODERATE_UNDER = 1.00
# Threshold pace, as fractions of threshold speed: low up to 88% included,
# moderate up to 100% included, high above.
PACE_LOW_UP_TO = 0.88
PACE_MODERATE_UP_TO = 1.00
# CSS, as an offset in seconds per 100 m from the CSS pace: low when slower than
# CSS + 6 s, moderate from CSS + 6 s to CSS, both included, high when faster.
CSS_LOW_ABOVE = 6.0
CSS_HIGH_UNDER = 0.0

# A middle this close to a boundary is on it, so that a range whose middle is
# on the boundary on paper is on it in floating point too: (0.85 + 0.95) / 2 is
# 0.8999999999999999.
ON_THE_BOUNDARY = 1e-9


def _up_to(middle: float, low_up_to: float, moderate_up_to: float) -> Zone:
    if middle <= low_up_to + ON_THE_BOUNDARY:
        return "low"
    if middle <= moderate_up_to + ON_THE_BOUNDARY:
        return "moderate"
    return "high"


def zone_of(anchor: Anchor, range: TargetRange) -> Zone:
    """The zone of a target: that of the middle of its range, against its anchor's boundaries."""
    low, high = range
    middle = (low + high) / 2
    if anchor == "ftp":
        return _up_to(middle, FTP_LOW_UP_TO, FTP_MODERATE_UP_TO)
    if anchor == "threshold_pace":
        return _up_to(middle, PACE_LOW_UP_TO, PACE_MODERATE_UP_TO)
    if anchor == "css":
        if middle > CSS_LOW_ABOVE + ON_THE_BOUNDARY:
            return "low"
        if middle < CSS_HIGH_UNDER - ON_THE_BOUNDARY:
            return "high"
        return "moderate"
    if middle < LTHR_LOW_UNDER - ON_THE_BOUNDARY:
        return "low"
    if middle < LTHR_MODERATE_UNDER - ON_THE_BOUNDARY:
        return "moderate"
    return "high"


@dataclass(frozen=True)
class TimeInZones:
    """Seconds in each of the three zones."""

    low: int
    moderate: int
    high: int

    @property
    def total(self) -> int:
        return self.low + self.moderate + self.high

    def seconds(self, zone: Zone) -> int:
        return {"low": self.low, "moderate": self.moderate, "high": self.high}[zone]


def time_in_zones(items: Iterable[Item]) -> TimeInZones:
    """The seconds of the steps in each zone, each repeat unrolled."""
    seconds: dict[Zone, int] = dict.fromkeys(ZONES, 0)
    for step in flat_steps(items):
        seconds[zone_of(step.anchor, step.range)] += step.seconds
    return TimeInZones(low=seconds["low"], moderate=seconds["moderate"], high=seconds["high"])
