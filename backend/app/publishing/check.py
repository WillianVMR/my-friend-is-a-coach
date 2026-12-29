"""The check for outside edits: the events of the window read and held against what was sent.

Spec 14.4, step 21 of stage 3. What is compared is `app.publishing.drift`'s,
worked out from the stored sessions and the events read; here the calendar
is read once and what was found is stored in `planned_session_drift`.

In order, holding the publisher's lock, so a check and a publish never
interleave (a ruling approved with the plan):

1. The stored sessions are read, on the athlete's today, and those to look at
   are worked out (`drift.looked_at`).
2. None to look at: no client, no call, nothing written.
3. One read of the events from today to today + 13, both included, with no
   database connection held but the lock's. The run names no write: a client
   that may write is never asked of it.
4. In one transaction: a session found as sent loses its row; one found to
   differ or missing has its row added, or changed only where a column
   differs, its answer kept by `drift.answer_kept`. The rows of sessions not
   looked at stay as they are. When the calendar was read is stored.

A failure of the read ends the run with nothing written. The run writes none
of the five published columns and nothing else of a session.

A race day's leg (step B2 of stage 5, part 2) is ours too: its event carries the
leg's `external_id`, which no session has, so it is never judged as a session
edited outside, and nothing here reports an event as a stranger. Comparing what a
leg's event holds with what was sent is left out of that step (spec 14.4): a leg
alone, with no session to look at, makes no read.
"""

import uuid
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.athlete.thresholds import today_of
from app.db.models import Athlete, PlannedSessionDrift, PublishCheck
from app.ingestion.intervals import IntervalsClient
from app.publishing.decide import (
    WINDOW_DAYS,
    Naming,
    StoredSession,
    as_stored,
    sent_by_a_publish,
)
from app.publishing.drift import Found, answer_kept, looked_at, what_differs
from app.publishing.runs import one_at_a_time, stored_sessions


@dataclass(frozen=True)
class Checked:
    """What a check did.

    `looked` is whether the calendar was read; `sessions` how many sessions
    were looked at; `edited_outside` how many of them now have a row; `warning`
    how many of those have no answer.
    """

    looked: bool = False
    sessions: int = 0
    edited_outside: int = 0
    warning: int = 0


def check(
    engine: Engine,
    connect: Callable[[], AbstractContextManager[IntervalsClient]],
    athlete_id: uuid.UUID | None,
    *,
    now: datetime,
    naming: Naming = as_stored,
) -> Checked:
    """Read the athlete's calendar and store what differs from what was sent, one run at a time.

    None, before the first sync made an athlete, has nothing to look at.
    `naming` is the one the sessions were published with.
    `connect` gives the client, open for the length of its block; it is asked
    for only when there is a session to look at. Raises PublishAlreadyRunning,
    having done nothing, when a publish or another check holds the lock.
    Whatever the client raises ends the run with nothing written.
    """
    if athlete_id is None:
        return Checked()
    with one_at_a_time(engine, athlete_id):
        return check_holding_the_lock(engine, connect, athlete_id, now=now, naming=naming)


def check_holding_the_lock(
    engine: Engine,
    connect: Callable[[], AbstractContextManager[IntervalsClient]],
    athlete_id: uuid.UUID,
    *,
    now: datetime,
    naming: Naming,
) -> Checked:
    """The check itself, for a caller that already holds the athlete's publisher's lock.

    A publish that checks after its writes calls this inside its own lock,
    which a second `one_at_a_time` would find taken.
    """
    with Session(engine) as session:
        today = today_of(session.get_one(Athlete, athlete_id), now)
        sessions = stored_sessions(session, athlete_id, naming)
    looked = looked_at(today, sessions)
    if not looked:
        return Checked()
    with connect() as client:
        events = client.list_events(oldest=today, newest=today + timedelta(days=WINDOW_DAYS - 1))
    found = what_differs(today, sessions, events)
    edited_outside = 0
    warning = 0
    with Session(engine) as session, session.begin():
        ids = [one.id for one in looked]
        rows = {
            row.planned_session_id: row
            for row in session.scalars(
                select(PlannedSessionDrift).where(PlannedSessionDrift.planned_session_id.in_(ids))
            )
        }
        for session_id in ids:
            row = rows.get(session_id)
            now_found = found.get(session_id)
            if now_found is None:
                if row is not None:
                    session.delete(row)
                continue
            answer = _store(session, session_id, row, now_found, now)
            edited_outside += 1
            if answer is None:
                warning += 1
        session.execute(
            insert(PublishCheck)
            .values(athlete_id=athlete_id, checked_at=now)
            .on_conflict_do_update(
                index_elements=[PublishCheck.athlete_id], set_={"checked_at": now}
            )
        )
    return Checked(
        looked=True, sessions=len(looked), edited_outside=edited_outside, warning=warning
    )


def _store(
    session: Session,
    session_id: uuid.UUID,
    row: PlannedSessionDrift | None,
    found: Found,
    now: datetime,
) -> str | None:
    """Add the row of what was found, or change the stored one where a column differs.

    `found_at` moves only when the kind or the remote hash does. Answers the
    athlete's answer as it now stands.
    """
    if row is None:
        session.add(
            PlannedSessionDrift(
                planned_session_id=session_id,
                kind=found.kind,
                fields=list(found.fields),
                remote_hash=found.remote_hash,
                found_at=now,
                answer=None,
                answered_at=None,
            )
        )
        return None
    answer = answer_kept(row.kind, row.remote_hash, row.answer, found)
    if row.kind != found.kind or row.remote_hash != found.remote_hash:
        row.kind = found.kind
        row.remote_hash = found.remote_hash
        row.found_at = now
    if row.fields != list(found.fields):
        row.fields = list(found.fields)
    if row.answer != answer:
        row.answer = answer
        if answer is None:
            row.answered_at = None
    return answer


# --- what the status says (step 21 of stage 3) ---------------------------------------------


@dataclass(frozen=True)
class Marked:
    """A session edited outside that a publish looks at now, with its row as stored."""

    stored: StoredSession
    kind: str
    fields: tuple[str, ...]
    answer: str | None


def marked(session: Session, today: date, sessions: Sequence[StoredSession]) -> list[Marked]:
    """The sessions with a row of `planned_session_drift` that a publish on the athlete's
    `today` looks at: published, standing, of the newest plan of its week and on a day of
    the window (`decide.sent_by_a_publish`), by day, start and id. One query.

    `sessions` are the stored sessions, as `runs.stored_sessions` reads them. A row
    of a session a publish no longer looks at stays stored and is not listed.
    """
    looked = sorted(
        (
            one
            for one in sessions
            if one.published
            and sent_by_a_publish(today, newest=one.newest, stands=one.stands, day=one.session.day)
        ),
        key=lambda one: (one.session.day, one.session.start_seconds, one.id),
    )
    if not looked:
        return []
    rows = {
        row.planned_session_id: row
        for row in session.scalars(
            select(PlannedSessionDrift).where(
                PlannedSessionDrift.planned_session_id.in_([one.id for one in looked])
            )
        )
    }
    return [
        Marked(
            stored=one,
            kind=rows[one.id].kind,
            fields=tuple(rows[one.id].fields),
            answer=rows[one.id].answer,
        )
        for one in looked
        if one.id in rows
    ]


def checked_at(session: Session, athlete_id: uuid.UUID) -> datetime | None:
    """When the athlete's calendar was last read by a check, or None before the first."""
    found: datetime | None = session.scalars(
        select(PublishCheck.checked_at).where(PublishCheck.athlete_id == athlete_id)
    ).one_or_none()
    return found
