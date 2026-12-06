"""A target against the thresholds of its day, in whole numbers (spec 10.2 step 7).

By its anchor:

- FTP and LTHR: each end is the threshold times its fraction, in watts or in
  beats per minute.
- Threshold pace: a fraction of threshold speed, so each end is the threshold
  pace, in seconds per kilometre, divided by its fraction. The high fraction
  is the faster pace, so it gives the smaller number, which comes first:
  (T / high, T / low).
- CSS: an offset in seconds per 100 m from the CSS pace, so each end is the
  CSS plus its offset: (C + low, C + high), the faster end first.

Each end goes to the nearest whole number, a half going up. One function does
it, so the week builder that resolves a target (step 10) and the validator that
checks it (`S-TARGET`, spec 11.1) cannot disagree.

Decided on 2026-12-03, step 9 of stage 2: a half goes up, as a coach reads
252.5 W, and not to the even number, as Python's `round` would. A product of
floats can miss the half it is on paper (300 x 0.205 is 61.49999999999999), so
a value within `HALF_TOLERANCE` of a half counts as the half.

The time a swim step measured by distance takes is worked out here too
(`seconds_by_distance`), the one place it is.
"""

import math

from app.planner.model import Anchor, Resolved, Snapshot, TargetRange

# How close to a half a value may be and still be the half. Far above the
# error of one multiplication or division of floats, far below anything a
# target means.
HALF_TOLERANCE = 1e-6

METRES_IN_A_PACE = 100


def nearest_whole(value: float) -> int:
    """The nearest whole number to a finite value, a half (within the tolerance) going up.

    Up is towards the larger number for any sign: 2.5 gives 3 and -2.5 gives -2.
    """
    whole = math.floor(value)
    return whole + 1 if value - whole >= 0.5 - HALF_TOLERANCE else whole


def resolve(anchor: Anchor, range: TargetRange, snapshot: Snapshot) -> Resolved | None:
    """The target's ends against its anchor's threshold in the snapshot, the smaller first.

    Whole watts against FTP, beats per minute against LTHR, seconds per
    kilometre against threshold pace and seconds per 100 m against CSS.

    None when the snapshot has no threshold for the anchor: a target cannot be
    resolved without it, and what to do then is the caller's (the validator
    reports it under `S-TARGET`).
    """
    low, high = range
    if anchor == "threshold_pace":
        pace = snapshot.threshold_pace
        if pace is None:
            return None
        return nearest_whole(pace / high), nearest_whole(pace / low)
    if anchor == "css":
        css = snapshot.css
        if css is None:
            return None
        return nearest_whole(css + low), nearest_whole(css + high)
    threshold = snapshot.ftp if anchor == "ftp" else snapshot.lthr
    if threshold is None:
        return None
    return nearest_whole(threshold * low), nearest_whole(threshold * high)


def seconds_by_distance(metres: int, range: TargetRange, css: float) -> int:
    """The whole seconds a swim step of `metres` takes at the middle of its CSS offset range.

    The pace is the CSS plus the middle of the offsets, in seconds per 100 m;
    the time is the metres at that pace, to the nearest whole second, a half
    going up. Whether the pace is above zero and the time at least one second
    is the caller's (`app.planner.sessions.can_resolve`).
    """
    low, high = range
    return nearest_whole(metres * (css + (low + high) / 2) / METRES_IN_A_PACE)
