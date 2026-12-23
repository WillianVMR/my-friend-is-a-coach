"""Where an activity came from: Intervals.icu, or a file the athlete uploaded (`Activity.origin`).

Whatever asks Intervals.icu about activities, or marks them as gone from it, takes only
those whose origin is `INTERVALS`.
"""

from typing import Final, Literal

type Origin = Literal["intervals", "file"]

INTERVALS: Final = "intervals"
FILE: Final = "file"
