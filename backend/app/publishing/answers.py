"""The athlete's answer to a session edited outside (spec 14.4, step 21 of stage 3).

`POST /publish/outside/{session_id}` stores it through `give`, the one writer
of `answer` and `answered_at` of `planned_session_drift`. An answer is
`acknowledged` (the mark stays, the warning stops) or `overwrite` (the next
publish sends our version again, `what_to_publish` listing the session to
update; that publish removes the row). Each can replace the other while the
row stands.

`give` takes the athlete's row first, like every write of the athlete's
inputs, and neither the sync lock nor the publisher's: the check keeps an
answer it finds standing (`drift.answer_kept`), and a publish drops the row
with the answer.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.inputs import lock_athlete
from app.athlete.thresholds import today_of
from app.db.models import Athlete, Plan, PlannedSessionDrift, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.planner import store
from app.publishing.decide import sent_by_a_publish
from app.publishing.drift import Answer

# The fixed sentences of the refusals, in the order they are checked. The first,
# no such session, is the sentence `GET /plan/sessions/{id}` answers for 404
# (`app.api.plan.NO_SUCH_SESSION`): the route answers it, so it is not written
# here a second time (a ruling of step 21 of stage 3).
NOT_EDITED_OUTSIDE = "That session is not marked as edited outside"
NOT_SENT_FROM_HERE = "A publish no longer sends that session, so it takes no answer"


class NoSuchSession(Exception):
    """No session of the athlete's has that id, or the one that has it is deleted."""


class NotEditedOutside(Exception):
    """The session has no row of `planned_session_drift`: `NOT_EDITED_OUTSIDE`."""

    sentence = NOT_EDITED_OUTSIDE


class NotSentFromHere(Exception):
    """An answer to a session a publish would not send: `NOT_SENT_FROM_HERE`."""

    sentence = NOT_SENT_FROM_HERE


@dataclass(frozen=True)
class Given:
    """The session's row as it stands after the answer, and whether an answer is
    taken now (`takes_answer`)."""

    kind: str
    fields: tuple[str, ...]
    answer: str | None
    takes_answer: bool


def give(
    session: Session, athlete: Athlete, session_id: uuid.UUID, answer: Answer, *, now: datetime
) -> Given:
    """Store the athlete's `answer` to the session `session_id` edited outside.

    Refused, having written nothing, in this order: NoSuchSession for an id no
    session of the athlete's has or a deleted session; NotEditedOutside for a
    session with no row; NotSentFromHere for either answer to a session a
    publish would not send (not standing, not of the newest plan of its week,
    or on a day outside the window): such a session is not looked at, its mark
    stays as found and it takes no answer (the plan approved by the athlete).
    Writes `answer` and `answered_at` only where the answer
    differs, so the same answer twice writes nothing. The caller commits.
    """
    lock_athlete(session, athlete)
    found = session.execute(
        select(PlannedSessionRow, Plan.week_start, Plan.id)
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        .join(Plan, Plan.id == PlanWeek.plan_id)
        .where(PlannedSessionRow.id == session_id, Plan.athlete_id == athlete.id)
    ).first()
    if found is None or not found[0].listed:
        raise NoSuchSession
    row, week_start, plan_id = found
    drift = session.get(PlannedSessionDrift, session_id)
    if drift is None:
        raise NotEditedOutside
    newest = store.newest_plan_of_week(session, athlete.id, week_start)
    takes = takes_answer(
        row, newest=newest is not None and newest.id == plan_id, today=today_of(athlete, now)
    )
    if not takes:
        raise NotSentFromHere
    if drift.answer != answer:
        drift.answer = answer
        drift.answered_at = now
    return Given(
        kind=drift.kind,
        fields=tuple(drift.fields),
        answer=drift.answer,
        takes_answer=takes,
    )


def takes_answer(row: PlannedSessionRow, *, newest: bool, today: date) -> bool:
    """Whether an answer to the stored session `row` is taken on the athlete's `today`:
    whether a publish would send it (`decide.sent_by_a_publish`)."""
    return sent_by_a_publish(today, newest=newest, stands=row.stands, day=row.local_date)
