"""The sentences of step 8 of the languages: the second half of Settings. The goal, that is
its events, their legs, the marker goals and the notes under a goal in force.

Built from the application's own constants. The eight refusals of a marker goal's target are
the thresholds' (`tests/words/settings_one.py`).
"""

from app.athlete import goals
from app.planner import store

EVENTS = (
    goals.NEEDS_A_NAME,
    goals.NAME_TOO_LONG,
    goals.DAY_HAS_PASSED,
    goals.TOO_FAR_AHEAD,
    goals.NEEDS_A_SIZE,
    goals.SWIM_DISTANCE_OUT_OF_BOUNDS,
    goals.DISTANCE_OUT_OF_BOUNDS,
    goals.DURATION_NOT_WRITTEN,
    goals.DURATION_OUT_OF_BOUNDS,
    goals.LIGHT_DAYS_OUT_OF_BOUNDS,
    goals.ALREADY_AN_EVENT_THAT_DAY,
    goals.NO_SUCH_GOAL,
    goals.THE_DAY_HAS_PASSED,
)

LEGS = (
    goals.NEEDS_A_FORMAT,
    goals.NEEDS_EACH_LEG,
    goals.SWIM_OUT_OF_BOUNDS,
    goals.RIDE_OUT_OF_BOUNDS,
    goals.RUN_OUT_OF_BOUNDS,
)

MARKER_GOALS = (
    goals.MARKER_DAY_HAS_PASSED,
    goals.MARKER_TOO_FAR_AHEAD,
    goals.FOCUS_WEEKS_OUT_OF_BOUNDS,
    goals.THE_TEST_DAY_HAS_PASSED,
)

NOTES = (
    store.WAITS_FOR_AN_A_EVENT,
    store.WAITS_FOR_A_MARKER_GOAL,
    store.TEST_WEEK_IN_LAST_WEEKS,
    store.TEST_WEEK_NOT_RECOVERY,
)

GOALS = (*EVENTS, *LEGS, *MARKER_GOALS, *NOTES)

SENTENCES = GOALS
