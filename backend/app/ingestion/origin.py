"""Where an activity came from (`Activity.origin`): Intervals.icu, a file the athlete uploaded,
or Garmin.

Whatever asks Intervals.icu about activities, or marks them as gone from it, takes only
those whose origin is `INTERVALS`.
"""

from typing import Final, Literal

type Origin = Literal["intervals", "file", "garmin"]

INTERVALS: Final = "intervals"
FILE: Final = "file"
GARMIN: Final = "garmin"
