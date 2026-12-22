"""What the athlete's own inputs share: whose they are, and one write at a time (spec 3).

The goal, the weekly template with its limits, the preferences and the
methodology chosen are each written by a route of their own. Each finds the
athlete the same way and holds the athlete's row while it writes, so two
writes cannot each judge the rules on what the other is about to change.

The limits, the preferences and the methodology chosen share one
`planning_setting` row. It is made on the first save that says something
other than the defaults, and each save writes only its own columns.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Athlete, PlanningSetting

# What holds before the athlete says otherwise, column by column of
# `planning_setting`.
PLANNING_DEFAULTS: dict[str, Any] = {
    "max_sessions_per_day": 2,
    "weekly_minutes_max": None,
    "long_ride_day": None,
    "rest_day": None,
    "easy_rides": "trainer",
    "methodology_id": None,
    "long_run_day": None,
    "bricks": {},
    "split": None,
    "double_days": [],
}


class Refused(Exception):
    """What was sent cannot be stored. `sentence` says why, in words for a screen."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


def the_athlete(session: Session) -> Athlete | None:
    """The oldest athlete, or None before the first sync made one.

    For the routes alone, until each reads its session's athlete
    (`app.auth.accounts.session_athlete`, step D1 of stage 5). Nothing below the routes
    finds an athlete by itself: it is handed one. What has no session, a job or a
    command, works for `app.auth.accounts.owner_athlete`.
    """
    return session.scalars(select(Athlete).order_by(Athlete.id).limit(1)).first()


def lock_athlete(session: Session, athlete: Athlete) -> None:
    """Hold the athlete's row until the transaction ends: one write at a time judges the rules."""
    session.execute(select(Athlete.id).where(Athlete.id == athlete.id).with_for_update())


def planning_setting(session: Session, athlete_id: uuid.UUID) -> PlanningSetting | None:
    """The athlete's limits and preferences as stored, or None while no row was made.

    A save of the defaults makes no row (`set_planning`), so None means the
    defaults hold.
    """
    return session.scalars(
        select(PlanningSetting).where(PlanningSetting.athlete_id == athlete_id)
    ).first()


def set_planning(session: Session, athlete_id: uuid.UUID, wanted: dict[str, Any]) -> bool:
    """Write the columns in `wanted` of the athlete's planning row. False when nothing changed.

    Only the columns named are written, and only where they differ. The row is
    made when a column differs from its default; the columns not named then
    take their defaults. While everything named is its default and there is no
    row, none is made.

    The caller owns the transaction, and holds the athlete's row.
    """
    row = planning_setting(session, athlete_id)
    if row is None:
        if all(PLANNING_DEFAULTS[column] == value for column, value in wanted.items()):
            return False
        session.add(PlanningSetting(athlete_id=athlete_id, **(PLANNING_DEFAULTS | wanted)))
        return True
    changed = False
    for column, value in wanted.items():
        if getattr(row, column) != value:
            setattr(row, column, value)
            changed = True
    return changed
