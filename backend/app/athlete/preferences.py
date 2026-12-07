"""The athlete's preferences for planning: the long ride's day, the rest day, easy rides and
the long run's day (spec 3).

Each is a preference the plan leans on, not a limit: a day the athlete would
rather ride long, a day they would rather rest, whether easy rides go on the
trainer or outdoors, and a day they would rather run long. Until they say
otherwise there is no long-ride day, no rest day and no long-run day, and easy
rides go on the trainer.

They share the `planning_setting` row with the limits on the week. The write
here changes only the preferences' columns and leaves the limits alone.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.athlete.availability import WEEKDAYS, Weekday
from app.athlete.inputs import (
    PLANNING_DEFAULTS,
    Refused,
    lock_athlete,
    planning_setting,
    set_planning,
)
from app.db.models import Athlete

EasyRides = Literal["trainer", "outdoor"]


@dataclass(frozen=True)
class Preferences:
    """The athlete's preferences; a day is None when they have none.

    `long_run_day` is stored and answered. Of the planner, the placement of key
    sessions reads it, leaving the day free of them in a week planned with the
    run (`app.planner.schedule`), and so does where the long run goes
    (`app.planner.fill.slots_by_sport`); it is not in the copy of a plan's
    inputs (`app.planner.stored`) yet.
    """

    long_ride_day: Weekday | None
    rest_day: Weekday | None
    easy_rides: EasyRides
    long_run_day: Weekday | None = None


DEFAULTS = Preferences(
    long_ride_day=PLANNING_DEFAULTS["long_ride_day"],
    rest_day=PLANNING_DEFAULTS["rest_day"],
    easy_rides=PLANNING_DEFAULTS["easy_rides"],
    long_run_day=PLANNING_DEFAULTS["long_run_day"],
)


def _day_after(day: Weekday) -> Weekday:
    # Sunday's day after is Monday.
    return WEEKDAYS[(WEEKDAYS.index(day) + 1) % len(WEEKDAYS)]


# The fixed sentences for a screen, each beside its rule, in the order they are
# checked. No full stop: the frontend adds it.
SAME_DAY = "The long ride and the rest day cannot be the same day"
LONG_RUN_ON_REST_DAY = "The long run and the rest day cannot be the same day"
LONG_RUN_ON_LONG_RIDE_DAY = "The long run and the long ride cannot be the same day"
LONG_RUN_AFTER_LONG_RIDE = "The long run cannot be the day after the long ride"


def check(
    *,
    long_ride_day: Weekday | None,
    rest_day: Weekday | None,
    long_run_day: Weekday | None = None,
) -> None:
    """Refused, with the first sentence that applies, in this order: the long ride and
    the rest day are the same day; the long run and the rest day are; the long run
    and the long ride are; the long run is on the day after the long ride."""
    if long_ride_day is not None and long_ride_day == rest_day:
        raise Refused(SAME_DAY)
    if long_run_day is None:
        return
    if long_run_day == rest_day:
        raise Refused(LONG_RUN_ON_REST_DAY)
    if long_run_day == long_ride_day:
        raise Refused(LONG_RUN_ON_LONG_RIDE_DAY)
    if long_ride_day is not None and long_run_day == _day_after(long_ride_day):
        raise Refused(LONG_RUN_AFTER_LONG_RIDE)


# --- stored ---------------------------------------------------------------------------------


def stored_preferences(session: Session, athlete_id: uuid.UUID) -> Preferences:
    """The athlete's preferences, or the defaults before any were saved."""
    row = planning_setting(session, athlete_id)
    if row is None:
        return DEFAULTS
    # The table takes only weekdays, and only "trainer" and "outdoor".
    return Preferences(
        long_ride_day=row.long_ride_day,  # type: ignore[arg-type]
        rest_day=row.rest_day,  # type: ignore[arg-type]
        easy_rides=row.easy_rides,  # type: ignore[arg-type]
        long_run_day=row.long_run_day,  # type: ignore[arg-type]
    )


def save_preferences(session: Session, athlete: Athlete, said: Preferences) -> bool:
    """Store the athlete's preferences. False when nothing changed.

    Raises Refused, having written nothing, when `check` refuses the days. Only
    the preferences' columns are written, and only where they differ; the
    limits on the week stay as they were. While what is sent is the defaults
    and nothing was saved before, no row is made.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    check(
        long_ride_day=said.long_ride_day,
        rest_day=said.rest_day,
        long_run_day=said.long_run_day,
    )
    return set_planning(
        session,
        athlete.id,
        {
            "long_ride_day": said.long_ride_day,
            "rest_day": said.rest_day,
            "easy_rides": said.easy_rides,
            "long_run_day": said.long_run_day,
        },
    )
