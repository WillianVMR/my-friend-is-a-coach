"""Which load an activity brings to whatever sums load (spec 8.9).

An activity can hold two loads: ours, from its streams, and Intervals.icu's
own. The daily series and the Calendar must pick the same one, or a week's
total would not be the days behind its fitness. So the choice is made here and
nowhere else.
"""

from dataclasses import dataclass
from typing import Literal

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
