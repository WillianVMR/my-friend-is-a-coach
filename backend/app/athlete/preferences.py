"""The athlete's preferences for planning: the long ride's day, the rest day, easy rides (spec 3).

Each is a preference the plan leans on, not a limit: a day the athlete would
rather ride long, a day they would rather rest, and whether easy rides go on
the trainer or outdoors. Until they say otherwise there is no long-ride day
and no rest day, and easy rides go on the trainer.

They share the `planning_setting` row with the limits on the week. The write
here changes only the preferences' columns and leaves the limits alone.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.athlete.availability import Weekday
from app.athlete.inputs import (
    PLANNING_DEFAULTS,
    Refused,
    lock_athlete,
    planning_setting,
    set_planning,
)
from app.db.models import Athlete

EasyRides = Literal["trainer", "outdoor"]

# The fixed sentence for a screen. No full stop: the frontend adds it.
SAME_DAY = "The long ride and the rest day cannot be the same day"


@dataclass(frozen=True)
class Preferences:
    """The athlete's preferences; a day is None when they have none."""

    long_ride_day: Weekday | None
    rest_day: Weekday | None
    easy_rides: EasyRides


DEFAULTS = Preferences(
    long_ride_day=PLANNING_DEFAULTS["long_ride_day"],
    rest_day=PLANNING_DEFAULTS["rest_day"],
    easy_rides=PLANNING_DEFAULTS["easy_rides"],
)


def check(*, long_ride_day: Weekday | None, rest_day: Weekday | None) -> None:
    """Refused when the long ride and the rest day are the same day."""
    if long_ride_day is not None and long_ride_day == rest_day:
        raise Refused(SAME_DAY)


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
    )


def save_preferences(session: Session, athlete: Athlete, said: Preferences) -> bool:
    """Store the athlete's preferences. False when nothing changed.

    Raises Refused, having written nothing, when the long ride and the rest
    day are the same day. Only the preferences' columns are written, and only
    where they differ; the limits on the week stay as they were. While what is
    sent is the defaults and nothing was saved before, no row is made.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    check(long_ride_day=said.long_ride_day, rest_day=said.rest_day)
    return set_planning(
        session,
        athlete.id,
        {
            "long_ride_day": said.long_ride_day,
            "rest_day": said.rest_day,
            "easy_rides": said.easy_rides,
        },
    )
