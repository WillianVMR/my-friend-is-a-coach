"""The thresholds a marker goal may raise, and the sport of each (step 16 of stage 3).

They stand apart from `app.athlete.goals`, which reads and writes the
database's rows, so that what reads the pairs without the database's models
can: the threshold tests' loader (`app.methodology.threshold_tests`) and the
planner's reading of a marker goal (`app.planner.model.MarkerGoalRead`).
`app.athlete.goals` exports both under the same names.
"""

from typing import Literal

from app.methodology.schema import Sport

Marker = Literal["ftp", "threshold_pace", "css"]

# The thresholds a marker goal may raise and the sport each belongs to, in the
# order bike, run, swim: the same pairs as `app.athlete.thresholds.THRESHOLDS`
# (a test holds them so). A marker goal's sport follows from its marker.
MARKERS: dict[Marker, Sport] = {"ftp": "bike", "threshold_pace": "run", "css": "swim"}
