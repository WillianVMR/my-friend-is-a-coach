"""The history of a generated week: its changes, and which of them can be reverted now
(spec 12.4, 16; step 13 of stage 3).

What the history reads and works out is `app.editing.store.read_history`'s, and each
verdict in it is a pure function of `app.editing.history`; here it becomes answers.
The route writes nothing, takes no lock and works out nothing: every field is the
store's read, a stored value or a fixed sentence. A revert itself goes through the
commands' preview and apply (`app.api.commands`), as the eleventh command, never
through a route of its own (a ruling approved with the plan).
"""

import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.planned import (
    EditViolation,
    PlanSession,
    change_violations,
    held_row,
    session_fields,
)
from app.athlete.inputs import Refused
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session
from app.editing.commands import SENTENCES, Held
from app.editing.store import FILE_CHANGED, ChangeRead, PlanRead, read_history
from app.planner.plan import BriefBy
from app.planner.stored import brief_filled
from app.words.door import Sentence

router = APIRouter(prefix="/api/v1", tags=["changes"], dependencies=[Depends(require_session)])


class HistorySession(PlanSession):
    """A session as a change left it or found it: the fields of `PlanSession`, and whether
    it is deleted.

    A ruling of step 13 of stage 3: it is described by `session_fields` like a stored
    session, from a row built in memory from the stored change and never added to the
    database session. It is given no other session of its day and no warning's place,
    so its `brick` and its `double` are null and `warned` false (the double days of
    stage 3 follow the bricks): an entry shows a session on its own, and
    the rules broken after the change are the entry's `violations`. The plan as approved
    said "as the impact panel shows a session", which shows a brick's place and the mark
    of a broken rule; this shows neither.
    """

    # A session of the history may be deleted, which no listed session is.
    deleted: bool


class ChangedSession(BaseModel):
    """A session a change touched or added: as it was before, null for one it added, and
    as the change left it."""

    before: HistorySession | None
    after: HistorySession


class RevertedChange(BaseModel):
    """The change a revert reverts."""

    id: uuid.UUID
    # As stored, an instant, as every other instant of the API goes out, and the screen
    # writes it in the viewer's own time zone; the plan as approved said "on the
    # athlete's clock" (a ruling of step 13 of stage 3).
    made_at: datetime


class ChangeEntry(BaseModel):
    """A stored change of the week."""

    id: uuid.UUID
    # As stored, an instant.
    made_at: datetime
    # Who made it, as stored; only the athlete yet.
    actor: str
    # Who drafted the change the athlete confirmed: the coach, the engine (the rules
    # that adapt the week under way, step 8 of stage 4), or null for the athlete's own.
    drafted_by: Literal["coach", "engine"] | None
    # Why, as stored with it: the coach's reason for its draft, or the engine's rule's
    # fixed sentence; null for the athlete's own change and for a change stored before
    # reasons were (step 8 of stage 4).
    why: Sentence | None
    # The commands' own `type`s, in the order they were sent.
    kinds: list[str]
    # For a revert, the change it reverts; null for any other change.
    reverts: RevertedChange | None
    # A revert of it stands that was not itself reverted.
    reverted: bool
    # A later change also changed one of its sessions, so a revert of it undoes that
    # work too; false for a change of an earlier plan.
    changed_later: bool
    # The newest change of the current plan: its revert is the undo.
    newest: bool
    # It can be reverted now; false for a change of an earlier plan.
    takes_revert: bool
    # The command's fixed sentence when a change of the current plan takes no revert;
    # null when it takes one, for a change of an earlier plan, and when the week's
    # `refused` is set.
    refused: Sentence | None
    # The sessions it touched in their stored order, then those it added.
    sessions: list[ChangedSession]
    # The rules the week broke after it, as it stored them.
    violations: list[EditViolation]


class PlanHistory(BaseModel):
    """A plan that generated the week, with its changes."""

    plan: uuid.UUID
    # As stored, an instant.
    made_at: datetime
    # The newest plan of the week: only its changes may be reverted (decided by the
    # athlete on 2026-12-08, step 13 of stage 3).
    current: bool
    # Who filled the brief the plan was made with, and why, as its copy of the inputs
    # holds them; both null for a plan made with no brief, and `brief_why` null for a
    # brief the athlete filled (step 8 of stage 4).
    brief_by: BriefBy | None
    brief_why: str | None
    # Newest first; empty for a plan nobody changed.
    changes: list[ChangeEntry]


class WeekHistory(BaseModel):
    """The history of a generated week (GET /changes)."""

    week_start: date
    week_end: date
    # The fixed sentence of a week whose methodology file is no longer installed as it
    # was, which takes no edit; then no change takes a revert. Null otherwise.
    refused: Sentence | None
    # Every plan that generated the week, newest first; at least one.
    plans: list[PlanHistory]


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet or the week has not been generated; the sentence says which"
        )
    },
}


@router.get("/changes", responses=_REFUSALS)
def get_changes(
    week_start: date,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> WeekHistory:
    """The history of the week from `week_start`: every plan that generated it, newest
    first, each with its changes, newest first. Writes nothing and takes no lock.

    A week no plan generated is the commands' 409, and so is no athlete. A week whose
    methodology file is not installed as it was answers its history with that sentence
    in `refused`, once for the week, and no change taking a revert, as
    `GET /commands/options` answers it.
    """
    if athlete is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
    try:
        found = read_history(
            session,
            athlete,
            request.app.state.methodologies,
            request.app.state.threshold_tests,
            request.app.state.clock(),
            week_start,
        )
    except Refused as refused:
        raise HTTPException(status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")) from None
    return WeekHistory(
        week_start=found.week.first_day,
        week_end=found.week.last_day,
        refused=FILE_CHANGED.removesuffix(".") if found.file_changed else None,
        plans=[_plan(one) for one in found.plans],
    )


def _plan(read: PlanRead) -> PlanHistory:
    filled = brief_filled(read.plan.parameters)
    return PlanHistory(
        plan=read.plan.id,
        made_at=read.plan.made_at,
        current=read.current,
        brief_by=None if filled is None else filled[0],
        brief_why=None if filled is None else filled[1],
        changes=[_entry(change, read.week.id) for change in read.changes],
    )


_DRAFTED_BY: dict[str | None, Literal["coach", "engine"] | None] = {
    None: None,
    "coach": "coach",
    "engine": "engine",
}


def _entry(read: ChangeRead, week_id: uuid.UUID) -> ChangeEntry:
    row = read.row
    change = read.change
    touched = len(change.before)
    return ChangeEntry(
        id=row.id,
        made_at=row.made_at,
        actor=row.actor,
        # Checked by the table: null, the coach or the engine.
        drafted_by=_DRAFTED_BY[row.drafted_by],
        # As stored: none for the athlete's own change and for one stored before
        # migration 0036.
        why=row.why,
        # Stored by `command_to_json`, which the store read back before this.
        kinds=[one["type"] for one in row.commands],
        reverts=None
        if read.reverts is None
        else RevertedChange(id=read.reverts.id, made_at=read.reverts.made_at),
        reverted=read.reverted,
        changed_later=read.changed_later,
        newest=read.newest,
        takes_revert=read.takes_revert,
        refused=None if read.refusal is None else SENTENCES[read.refusal],
        sessions=[
            ChangedSession(
                before=None if at >= touched else _session(change.before[at], week_id),
                after=_session(one, week_id),
            )
            for at, one in enumerate(change.after)
        ],
        violations=change_violations(row),
    )


def _session(held: Held, week_id: uuid.UUID) -> HistorySession:
    row = held_row(held, week_id)
    # Deleted: not listed, asked of the row as everywhere (`PlannedSession.listed`).
    return HistorySession.model_validate(
        {**session_fields(row, (), (), None), "deleted": not row.listed}
    )
