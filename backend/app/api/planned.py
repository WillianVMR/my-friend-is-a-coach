"""A planned session as the routes describe it in a list (spec 4.1, 4.2 and 16).

`GET /plan/weeks` lists a generated week's sessions and `GET /calendar` the
sessions of each day, both in these words. It is a module of its own because
the plan's routes read the Calendar's period rules (`app.api.calendar`), so
the Calendar cannot read the plan's module back (a ruling of step 12).

A session that is a leg of a brick says so (`brick`), worked out from the legs
of its day in its plan week (`brick_of`), so every route that lists or shows a
session hands it the rows that hold its day (the brick step of stage 3).

A session says whose it is as it stands (`origin`), whether it is locked and
whether it is skipped (step 11 of stage 3). A deleted one is listed nowhere.
"""

import uuid
from collections.abc import Sequence
from datetime import date
from typing import Literal, cast

from pydantic import BaseModel

from app.athlete.availability import clock_text
from app.athlete.bricks import BrickKind, kind_of
from app.db.models import PlannedSession as PlannedSessionRow
from app.methodology.schema import Environment, Sport
from app.planner.model import Reason, reason_sentence


class SessionReason(BaseModel):
    """Why a session is in its week, with its fixed sentence, said of its sport."""

    case: Reason
    sentence: str


# Who made a session as it is: Generate, or the athlete by a command (spec 12.1).
Origin = Literal["engine", "manual"]


class SessionBrick(BaseModel):
    """A leg of a brick: the kind of its day's brick, its place from 1 and how many legs
    the brick has."""

    kind: BrickKind
    leg: int
    legs: int


class PlanSession(BaseModel):
    """One planned session of a generated week, as a list shows it; its steps are on its page."""

    id: uuid.UUID
    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    seconds: int
    title: str
    sport: Sport
    environment: Environment
    key: bool
    # The index of its template's level from 0; null for a template without levels.
    level: int | None
    load: float
    reason: SessionReason
    # Null for a session that is no leg of a brick.
    brick: SessionBrick | None
    origin: Origin
    locked: bool
    # True for a session kept and marked, which adds nothing to its week.
    skipped: bool


def brick_of(row: PlannedSessionRow, rows: Sequence[PlannedSessionRow]) -> SessionBrick | None:
    """The brick `row` is a leg of, from `rows`, which hold at least the sessions of its day
    in its plan week; None for a session that is no leg.

    The legs are the day's listed ones, a skipped leg included and a deleted one
    not. The kind is that of the day's legs in order of place (`kind_of`).
    Generate stores no day whose legs make no kind, or whose places are not 1 to
    their number, but an edit may leave one (a single leg, a gap in the places,
    a place twice), and such a day answers None rather than fail (step 11 of
    stage 3).
    """
    if row.brick_leg is None:
        return None
    legs = sorted(
        (
            one
            for one in rows
            if one.plan_week_id == row.plan_week_id
            and one.local_date == row.local_date
            and one.brick_leg is not None
            and one.listed
        ),
        key=lambda one: cast(int, one.brick_leg),
    )
    if [one.brick_leg for one in legs] != list(range(1, len(legs) + 1)):
        return None
    # The table takes only the sports the plan knows.
    kind = kind_of([cast(Sport, one.sport) for one in legs])
    if kind is None:
        return None
    return SessionBrick(kind=kind, leg=row.brick_leg, legs=len(legs))


def session_fields(row: PlannedSessionRow, rows: Sequence[PlannedSessionRow]) -> dict[str, object]:
    """The stored columns of a session as `PlanSession`'s fields, for it and what extends it;
    `rows` hold at least the sessions of its day in its plan week (`brick_of`)."""
    # The table takes only the sports, environments and reasons the plan knows.
    reason = cast(Reason, row.reason)
    sport = cast(Sport, row.sport)
    return {
        "id": row.id,
        "day": row.local_date,
        "start": clock_text(row.start_time),
        "seconds": row.seconds,
        "title": row.title,
        "sport": sport,
        "environment": cast(Environment, row.environment),
        "key": row.is_key,
        "level": row.level,
        "load": row.planned_load,
        # A ride's sentences are `REASONS`'s; a run's and a swim's say a long run
        # or swim and easy running or swimming (step 10 of stage 3).
        "reason": SessionReason(case=reason, sentence=reason_sentence(reason, sport)),
        "brick": brick_of(row, rows),
        # The table takes only the two origins.
        "origin": cast(Origin, row.origin),
        "locked": row.locked,
        # Skipped: listed and not standing.
        "skipped": row.listed and not row.stands,
    }


def plan_session(row: PlannedSessionRow, rows: Sequence[PlannedSessionRow]) -> PlanSession:
    """A stored session as a list describes it; `rows` as `session_fields` takes them."""
    return PlanSession.model_validate(session_fields(row, rows))
