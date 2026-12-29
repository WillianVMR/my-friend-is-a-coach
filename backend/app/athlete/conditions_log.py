"""The log of workouts marked hot or at altitude (spec 4.3).

Pure functions: no database and no clock. Whether a workout is marked is decided by
`app.athlete.conditions.conditions_of` alone; here the marked ones are counted. A count is a
record and changes no number of the training.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.athlete.conditions import Conditions
from app.athlete.week import Week
from app.ingestion.sport import Sport

# The two periods counted, in days ending on the athlete's today, today included.
SHORT_DAYS = 14
LONG_DAYS = 28

# Said wherever the log is shown.
CONDITIONS_NOTE = (
    "A record of the conditions you trained in. It is not advice on training in heat or at"
    " altitude."
)

# Said beside the view by heart rate of a period that holds a marked workout.
HEART_RATE_IN_CONDITIONS = (
    "Heart rate reads higher in heat and at altitude, so this view counts the work as harder"
    " than it was."
)

# Said of a day of the recovery signals. The values of a day are of the night that ended on it
# (`app.athlete.recovery`), so the training behind that night is the day before's.
AFTER_ALTITUDE = "The day before held a session marked at altitude."


@dataclass(frozen=True)
class Workout:
    """A workout that counts, with its conditions as its own page shows them."""

    activity_id: uuid.UUID
    day: date
    start: datetime
    sport: Sport
    type: str
    name: str | None
    conditions: Conditions

    @property
    def marked(self) -> bool:
        return self.conditions.hot.marked or self.conditions.at_altitude.marked


@dataclass(frozen=True)
class Marked:
    """How many workouts are marked. One with both marks is in both counts."""

    hot: int
    at_altitude: int


def count(workouts: Iterable[Workout], first_day: date, last_day: date) -> Marked:
    """The marks of the workouts from `first_day` to `last_day`, both included."""
    within = [one.conditions for one in workouts if first_day <= one.day <= last_day]
    return Marked(
        hot=sum(one.hot.marked for one in within),
        at_altitude=sum(one.at_altitude.marked for one in within),
    )


def count_ending(workouts: Iterable[Workout], today: date, days: int) -> Marked:
    """The marks of the last `days` days, `today` the last of them."""
    return count(workouts, today - timedelta(days=days - 1), today)


def marked_by_week(weeks: Sequence[Week], workouts: Iterable[Workout]) -> list[Marked]:
    """The marks of each of the weeks, in the order given."""
    held = list(workouts)
    return [count(held, week.first_day, week.last_day) for week in weeks]


def added_up(marked: Iterable[Marked]) -> Marked:
    every = list(marked)
    return Marked(
        hot=sum(one.hot for one in every), at_altitude=sum(one.at_altitude for one in every)
    )
