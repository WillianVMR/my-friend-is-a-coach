"""A planned week's shares of time in the three zones, alone or against a methodology's.

Pure functions of the seconds of planned time in each zone (spec 8.1: a week's
shares count time by intensity, step by step) and, for the second, of the
`intensity_distribution` of the week's phase (spec 9.2).

Whether a zone is within its bounds is W-DIST's rule (spec 11.1), and this is
where it is written: the validator's W-DIST (`app.validation.week`) asks
`shares_against`, and so do the screens, so the two cannot disagree (a ruling
of step 12). A week strictly under `short_week.under` of planned time is short,
and a zone may then miss its min or its max by `short_week.tolerance` of time;
a comparison allows `ON_THE_BOUND`, so a zone on a bound on paper is on it.

A week with no planned time has no shares: both functions answer None, as
W-DIST has nothing to check in it.

The shares alone, with no bounds, are for a week whose methodology file has
changed or is gone since its plan was made (decision 5 of step 12). They are a
function of their own, rather than `shares_against` with no distribution, so
that a record with bounds always has them (a ruling of step 12).
"""

from dataclasses import dataclass
from typing import Literal

from app.methodology.schema import Distribution
from app.planner.zones import ZONES, TimeInZones, Zone
from app.validation.violation import ON_THE_BOUND

# Whether a zone is within its bounds by W-DIST's rule, and if not, which it misses.
Verdict = Literal["within", "below_min", "above_max"]


@dataclass(frozen=True)
class ZoneShare:
    """One zone's planned seconds and their share of the week's planned time."""

    zone: Zone
    seconds: int
    share: float


@dataclass(frozen=True)
class ZoneAgainst:
    """One zone's planned seconds and share, beside the target, min and max of the phase.

    `below_min` and `above_max` say which bound the zone misses, by W-DIST's
    rule; it is within when it misses neither. A zone never misses both: its
    least is never above its most. `verdict` says the same as one value, for
    a screen to put in words without comparing a number (a ruling of step 12).
    """

    zone: Zone
    seconds: int
    share: float
    target: float
    min: float
    max: float
    below_min: bool
    above_max: bool

    @property
    def within(self) -> bool:
        return not (self.below_min or self.above_max)

    @property
    def verdict(self) -> Verdict:
        if self.below_min:
            return "below_min"
        if self.above_max:
            return "above_max"
        return "within"


def shares_alone(seconds: TimeInZones) -> tuple[ZoneShare, ...] | None:
    """Each zone's seconds and share, low, moderate then high; None with no planned time."""
    total = seconds.total
    if total == 0:
        return None
    return tuple(
        ZoneShare(zone=zone, seconds=seconds.seconds(zone), share=seconds.seconds(zone) / total)
        for zone in ZONES
    )


def shares_against(
    seconds: TimeInZones, distribution: Distribution
) -> tuple[ZoneAgainst, ...] | None:
    """Each zone's seconds and share against the distribution's bounds, by W-DIST's rule.

    Low, moderate then high; None with no planned time. A zone's seconds lie
    within min x total - tolerance and max x total + tolerance, the tolerance
    being `short_week.tolerance` in a week strictly under `short_week.under`
    and 0 otherwise.
    """
    alone = shares_alone(seconds)
    if alone is None:
        return None
    total = seconds.total
    short = distribution.short_week
    tolerance = short.tolerance if total < short.under else 0
    against: list[ZoneAgainst] = []
    for one in alone:
        bounds = getattr(distribution.zones, one.zone)
        against.append(
            ZoneAgainst(
                zone=one.zone,
                seconds=one.seconds,
                share=one.share,
                target=bounds.target,
                min=bounds.min,
                max=bounds.max,
                below_min=one.seconds < bounds.min * total - tolerance - ON_THE_BOUND,
                above_max=one.seconds > bounds.max * total + tolerance + ON_THE_BOUND,
            )
        )
    return tuple(against)
