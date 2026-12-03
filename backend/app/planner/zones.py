"""The zone of a target, and the time a plan spends in each zone (spec 8.1).

A week's shares count time by intensity: each planned step's seconds go to the
zone of its target, so the warm-up and the recoveries of an interval session are
low time and only its work above the second boundary is high (spec 8.1, 11.1).

A target is a range, and a range may straddle a boundary. Its zone is that of
its middle, (low + high) / 2, against its own anchor's boundaries (decided on
2026-12-03, step 9 of stage 2): one rule for every step, with no share of a
step split between two zones. An LTHR step is zoned by its heart rate, not by
the power it stands for.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from app.planner.model import Anchor, Fractions, Item, flat_steps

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

# A middle this close to a boundary is on it, so that a range whose middle is
# on the boundary on paper is on it in floating point too: (0.85 + 0.95) / 2 is
# 0.8999999999999999.
ON_THE_BOUNDARY = 1e-9


def zone_of(anchor: Anchor, fraction: Fractions) -> Zone:
    """The zone of a target: that of the middle of its range."""
    low, high = fraction
    middle = (low + high) / 2
    if anchor == "ftp":
        if middle <= FTP_LOW_UP_TO + ON_THE_BOUNDARY:
            return "low"
        if middle <= FTP_MODERATE_UP_TO + ON_THE_BOUNDARY:
            return "moderate"
        return "high"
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
        seconds[zone_of(step.anchor, step.fraction)] += step.seconds
    return TimeInZones(low=seconds["low"], moderate=seconds["moderate"], high=seconds["high"])
