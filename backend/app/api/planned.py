"""A planned session as the routes describe it in a list (spec 4.1, 4.2 and 16).

`GET /plan/weeks` lists a generated week's sessions and `GET /calendar` the
sessions of each day, both in these words. It is a module of its own because
the plan's routes read the Calendar's period rules (`app.api.calendar`), so
the Calendar cannot read the plan's module back (a ruling of step 12).
"""

import uuid
from datetime import date
from typing import cast

from pydantic import BaseModel

from app.athlete.availability import clock_text
from app.db.models import PlannedSession as PlannedSessionRow
from app.methodology.schema import Environment, Sport
from app.planner.model import Reason, reason_sentence


class SessionReason(BaseModel):
    """Why a session is in its week, with its fixed sentence, said of its sport."""

    case: Reason
    sentence: str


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


def session_fields(row: PlannedSessionRow) -> dict[str, object]:
    """The stored columns of a session as `PlanSession`'s fields, for it and what extends it."""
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
    }


def plan_session(row: PlannedSessionRow) -> PlanSession:
    """A stored session as a list describes it."""
    return PlanSession.model_validate(session_fields(row))
