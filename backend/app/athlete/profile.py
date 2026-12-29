"""The athlete's profile: the sports practiced (spec 3.1).

The sports practiced are any of bike, run and swim, at least one, and start as
the bike alone. A save takes effect at once and is just the new set: no history
is kept (decided by the athlete on 2026-12-05, step 1 of stage 3). Generate
plans these sports, and the base goal names them (decided by the athlete on
2026-12-07, step 10 of stage 3).

The time zone is part of the profile too, but it is not set here: the sync
copies it from Intervals.icu's profile at each sync, and the athlete changes
it there (decided by the athlete on 2026-12-05, step 1 of stage 3). Units are
metric and are not collected.

The weighting of the heart-rate load (`hr_weighting`) is part of the profile
too: one of the two published constants (`app.athlete.heart.WEIGHTINGS`), or
none, which it starts as (decided by the athlete on 2026-12-07, step 4 of
stage 3). Until it is set no heart-rate load of ours is worked out (spec 8.5).

So are the two numbers a session counts as hot and as at altitude from
(`app.athlete.conditions`), both empty to start. They only mark a session: no
number of the training reads them.
"""

from collections.abc import Collection

from sqlalchemy.orm import Session

from app.athlete.availability import SPORTS, Sport
from app.athlete.conditions import check_lines, lines_of
from app.athlete.heart import WEIGHTINGS
from app.athlete.inputs import lock_athlete
from app.db.models import Athlete


def in_order(sports: Collection[str]) -> list[Sport]:
    """The sports named, each once, in the order bike, run, swim."""
    return [sport for sport in SPORTS if sport in sports]


def sports_of(athlete: Athlete) -> list[Sport]:
    """The sports the athlete practices, in the order bike, run, swim.

    The table holds only bike, run and swim, each once (`ck_athlete_sports_*`).
    """
    return in_order(athlete.sports)


def save_sports(session: Session, athlete: Athlete, sports: Collection[Sport]) -> bool:
    """Store the sports practiced, in the order bike, run, swim. False when nothing changed.

    Written only where it differs, so the same set twice, in any order, writes
    nothing and leaves `updated_at` as it was. The caller has checked that the
    set holds at least one sport, and owns the transaction.
    """
    lock_athlete(session, athlete)
    # Read again under the lock: the row may have changed since it was loaded.
    session.refresh(athlete, ["sports"])
    wanted = in_order(sports)
    if list(athlete.sports) == wanted:
        return False
    athlete.sports = list(wanted)
    return True


def save_hr_weighting(session: Session, athlete: Athlete, weighting: float | None) -> bool:
    """Store the weighting of the heart-rate load, or none. False when nothing changed.

    Written only where it differs, so the same weighting twice writes nothing
    and leaves `updated_at` as it was. Raises ValueError, having written
    nothing, for a weighting that is not one of `WEIGHTINGS`; the request
    model refuses one before this is called. The caller owns the transaction.
    """
    if weighting is not None and weighting not in WEIGHTINGS:
        raise ValueError("not one of the two published weightings")
    lock_athlete(session, athlete)
    # Read again under the lock: the row may have changed since it was loaded.
    session.refresh(athlete, ["hr_weighting"])
    if athlete.hr_weighting == weighting:
        return False
    athlete.hr_weighting = weighting
    return True


def save_conditions_lines(
    session: Session, athlete: Athlete, hot_from_c: float | None, altitude_from_m: float | None
) -> bool:
    """Store the two numbers that mark a session, or none. False when nothing changed.

    Written only where they differ, so the same numbers twice write nothing and
    leave `updated_at` as it was. Raises Refused (`app.athlete.check_in`), having
    written nothing, for one that is not whole or is out of its bounds. The
    caller owns the transaction.
    """
    wanted = check_lines(hot_from_c, altitude_from_m)
    lock_athlete(session, athlete)
    # Read again under the lock: the row may have changed since it was loaded.
    session.refresh(athlete, ["hot_from_c", "altitude_from_m"])
    if lines_of(athlete) == wanted:
        return False
    athlete.hot_from_c = wanted.hot_from_c
    athlete.altitude_from_m = wanted.altitude_from_m
    return True
