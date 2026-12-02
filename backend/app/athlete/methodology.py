"""The methodology the athlete chose (spec 3.4 and 9).

The athlete picks one of the installed methodology files by its id. The id is
kept on the `planning_setting` row beside the limits and the preferences, and
the write here changes only that column. Choosing makes the row when there is
none, since a choice is never a default.

The files are not in the database, so a stored id can name a file that is no
longer installed. That counts as none chosen, and whoever reads the choice is
told which id it was (`standing`). Nothing here clears a choice: the athlete
replaces it by choosing another.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.athlete.inputs import lock_athlete, planning_setting, set_planning
from app.db.models import Athlete


@dataclass(frozen=True)
class Standing:
    """What the stored choice amounts to, given what is installed.

    `chosen` is an installed id, or None. `gone` is the stored id when it is
    no longer installed; `chosen` is then None.
    """

    chosen: str | None
    gone: str | None


def standing(stored: str | None, installed: Collection[str]) -> Standing:
    """The choice that holds: the stored id if it is installed, otherwise none, and why."""
    if stored is None:
        return Standing(chosen=None, gone=None)
    if stored in installed:
        return Standing(chosen=stored, gone=None)
    return Standing(chosen=None, gone=stored)


def stored_choice(session: Session, athlete_id: uuid.UUID) -> str | None:
    """The id the athlete chose, installed or not, or None before any choice."""
    row = planning_setting(session, athlete_id)
    return None if row is None else row.methodology_id


def choose(session: Session, athlete: Athlete, methodology_id: str) -> bool:
    """Store the athlete's choice. False when it was already the one stored.

    Whether the id is installed is the caller's to know: the installed files
    are read as the application starts. Only the choice's column is written,
    and only when it differs; the limits and the preferences stay as they were.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    return set_planning(session, athlete.id, {"methodology_id": methodology_id})
