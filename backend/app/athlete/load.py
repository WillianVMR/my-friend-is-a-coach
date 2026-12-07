"""Choices about load: which one an activity brings, and which threshold a load of ours uses.

An activity can hold two loads: ours and Intervals.icu's own. The daily
series and the Calendar must pick the same one, or a week's total would not be
the days behind its fitness (spec 8.9).

A load of ours is worked out with a threshold: a ride's with an FTP, a run's
with a threshold pace and a swim's with a CSS. The athlete's own, as it holds
on the activity's day, and the one Intervals.icu recorded on the activity on a
day where none of the athlete's holds (spec 8.5). Whatever works out a load
must take the same one.

So these choices are made here and nowhere else.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.athlete import thresholds
from app.athlete.compute import MODEL_VERSION

Source = Literal["ours", "intervals"]


@dataclass(frozen=True)
class Brought:
    load: float
    # Whose number it is: ours, or Intervals.icu's until the sport has a model.
    source: Source


# The sports whose load of ours follows from stored numbers alone, with no
# stream read (`app.athlete.paced`).
PACED: tuple[str, ...] = ("run", "swim")


def load_brought(
    *, sport: str, ours: float | None, model_version: int | None, intervals: float | None
) -> Brought | None:
    """Ours where there is one that holds, Intervals.icu's otherwise.

    A ride's load of ours holds next to the current formulas only: one from
    older formulas is waiting for its streams to be computed again, and is not
    used meanwhile. A run's or a swim's needs no streams, so it holds whatever
    `model_version` says. None when the activity has no load from either side.
    """
    current = sport in PACED or model_version == MODEL_VERSION
    if ours is not None and current:
        return Brought(load=ours, source="ours")
    if intervals is not None:
        return Brought(load=float(intervals), source="intervals")
    return None


@dataclass(frozen=True)
class LoadFtp:
    # In whole watts.
    ftp: int
    # Whose FTP it is: the athlete's, confirmed here, or the one Intervals.icu
    # recorded on the ride.
    source: Source


def load_ftp(
    confirmed: Iterable[thresholds.Confirmed], day: date, *, intervals: int | None
) -> LoadFtp | None:
    """The FTP a ride's load is worked out with, and whose it is.

    `confirmed` holds the athlete's FTPs in the order they were confirmed, and
    `day` is the ride's, on the athlete's calendar. The athlete's FTP in force
    on that day (`thresholds.in_force`) where there is one, so a value
    confirmed later to hold from an earlier day reaches the rides from that
    day on. Otherwise the FTP Intervals.icu recorded on the ride, where it
    recorded one: it sends zero for none, and a value below zero is none
    either. None when neither side has one, and then the ride has no load of
    ours.
    """
    held = thresholds.in_force(confirmed, day)
    if held is not None:
        # A confirmed FTP is always whole watts (`thresholds.check`).
        return LoadFtp(ftp=int(held.value), source="ours")
    if intervals is not None and intervals > 0:
        return LoadFtp(ftp=intervals, source="intervals")
    return None


@dataclass(frozen=True)
class LoadPace:
    # Seconds per kilometre for a run, per 100 m for a swim.
    pace: float
    # Whose it is: the athlete's, confirmed here, or the one Intervals.icu
    # recorded on the activity.
    source: Source


# The metres a sport's threshold pace is per.
_PACE_METRES: dict[str, int] = {"run": 1000, "swim": 100}


def load_pace(
    sport: str,
    confirmed: Iterable[thresholds.Confirmed],
    day: date,
    *,
    intervals: float | None,
) -> LoadPace | None:
    """The threshold pace a run's or a swim's load is worked out with, and whose it is.

    `confirmed` holds the athlete's values of the sport's threshold, the
    run's threshold pace or the swim's CSS, in the order they were confirmed,
    and `day` is the activity's, on the athlete's calendar. The athlete's value
    in force on that day (`thresholds.in_force`) where there is one. Otherwise
    the threshold Intervals.icu recorded on the activity, a speed in metres per
    second, as a pace: 1000 / speed seconds per kilometre for a run, 100 /
    speed per 100 m for a swim, unrounded. A speed missing, zero or below is
    none. None when neither side has one, or for a sport other than the two,
    and then the activity has no load of ours.
    """
    metres = _PACE_METRES.get(sport)
    if metres is None:
        return None
    held = thresholds.in_force(confirmed, day)
    if held is not None:
        return LoadPace(pace=held.value, source="ours")
    if intervals is not None and math.isfinite(intervals) and intervals > 0:
        return LoadPace(pace=metres / intervals, source="intervals")
    return None
