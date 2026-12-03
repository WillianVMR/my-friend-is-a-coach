"""A target against the thresholds of its day, in whole watts or beats (spec 10.2 step 7).

Each end of a target is the threshold times its fraction, to the nearest whole
number, a half going up. One function does it, so the week builder that
resolves a target (step 10) and the validator that checks it (`S-TARGET`, spec
11.1) cannot disagree.

Decided on 2026-12-03, step 9 of stage 2: a half goes up, as a coach reads
252.5 W, and not to the even number, as Python's `round` would. A product of
floats can miss the half it is on paper (300 x 0.205 is 61.49999999999999), so
a product within `HALF_TOLERANCE` of a half counts as the half.
"""

import math

from app.planner.model import Anchor, Fractions, Resolved, Snapshot

# How close to a half a product may be and still be the half. Far above the
# error of one multiplication of floats, far below anything a target means.
HALF_TOLERANCE = 1e-6


def nearest_whole(product: float) -> int:
    """The nearest whole number to a positive product, a half (within the tolerance) going up."""
    whole = math.floor(product)
    return whole + 1 if product - whole >= 0.5 - HALF_TOLERANCE else whole


def resolve(anchor: Anchor, fraction: Fractions, snapshot: Snapshot) -> Resolved | None:
    """The target's ends against its anchor's threshold in the snapshot.

    None when the snapshot has no threshold for the anchor: a target cannot be
    resolved without it, and what to do then is the caller's (the validator
    reports it under `S-TARGET`).
    """
    threshold = snapshot.ftp if anchor == "ftp" else snapshot.lthr
    if threshold is None:
        return None
    low, high = fraction
    return nearest_whole(threshold * low), nearest_whole(threshold * high)
