"""The sentences of step 8 of the languages: the second half of Settings. The goal, that is
its events, their legs, the marker goals and the notes under a goal in force; availability,
that is the weekly hours, single days and windows; and preferences.

Built from the application's own constants and functions. Entries of earlier steps are not
listed again: the eight refusals of a marker goal's target are the thresholds'
(`tests/words/settings_one.py`), three of a brick and three of the split the brief's
(`tests/words/planning_week.py`).
"""

from app.athlete import availability, goals, preferences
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

DAYS = (
    availability.WEEKLY_HOURS_OUT_OF_BOUNDS,
    availability.OVERRIDE_DAY_HAS_PASSED,
    availability.OVERRIDE_TOO_FAR_AHEAD,
)

# The faults of a day's windows, as the code says them of a single day and of a weekday.
OF_A_SINGLE_DAY = tuple(availability.on_its_own(tail) for tail in availability.DAY_FAULTS)
OF_A_WEEKDAY = tuple(
    availability.on_day(day, tail)
    for tail in availability.DAY_FAULTS
    for day in availability.WEEKDAYS
)

AVAILABILITY = (*DAYS, *OF_A_SINGLE_DAY, *OF_A_WEEKDAY)

PREFERENCES = (
    preferences.SAME_DAY,
    preferences.LONG_RUN_ON_REST_DAY,
    preferences.LONG_RUN_ON_LONG_RIDE_DAY,
    preferences.LONG_RUN_AFTER_LONG_RIDE,
    preferences.DOUBLE_ON_REST_DAY,
    preferences.DOUBLE_ON_LONG_RIDE_DAY,
    preferences.DOUBLE_ON_LONG_RUN_DAY,
    preferences.DOUBLE_ON_BRICK_DAY,
)

SENTENCES = (*GOALS, *AVAILABILITY, *PREFERENCES)
