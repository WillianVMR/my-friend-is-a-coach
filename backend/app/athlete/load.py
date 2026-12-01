"""Two choices about load: which one an activity brings, and which FTP a ride's uses.

An activity can hold two loads: ours, from its streams, and Intervals.icu's
own. The daily series and the Calendar must pick the same one, or a week's
total would not be the days behind its fitness (spec 8.9).

A load of ours is worked out with an FTP: the athlete's own, as it holds on
the ride's day, and Intervals.icu's on a day where none of the athlete's holds
(spec 8.5). Whatever works out a load must take the same one.

So both choices are made here and nowhere else.
"""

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


def load_brought(
    *, ours: float | None, model_version: int | None, intervals: float | None
) -> Brought | None:
    """Ours when the current formulas produced one, Intervals.icu's otherwise.

    A load of ours from older formulas is waiting to be computed again, and is
    not used meanwhile. None when the activity has no load from either side.
    """
    if ours is not None and model_version == MODEL_VERSION:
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
