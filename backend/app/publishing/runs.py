"""What a publish and the check for outside edits share: the publisher's lock and the sessions read.

Both runs live beside it, `app.publishing.publish` and `app.publishing.check`
(spec 14.2, 14.4). They take the same lock, so a check and a publish never
interleave (a ruling approved with the plan of step 21 of stage 3), and they
read the stored sessions the same way. The two are here, and not in
`publish.py`, so that the check does not import the publish run, which only
`app.api.publish` imports (a ruling of step 21 of stage 3).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.locks import try_lock
from app.db.models import PlannedSessionDrift
from app.planner import store
from app.publishing.decide import Naming, StoredSession
from app.publishing.drift import OVERWRITE

LOCK_NAME = "intervals-publish"


class PublishAlreadyRunning(Exception):
    """Another publish or check for outside edits, for the same athlete, holds the lock."""


@contextmanager
def one_at_a_time(engine: Engine, athlete_id: uuid.UUID) -> Iterator[None]:
    """Hold the athlete's publisher's lock for the block, or raise PublishAlreadyRunning.

    A transaction of its own holds it, as the sync's and the streams' locks
    are held, so PostgreSQL releases it if the process dies. That transaction
    writes nothing: the reads and the writes of the run each have a short
    session of their own, so during a call to Intervals.icu the run holds the
    lock's connection and no other.
    """
    with Session(engine) as lock, lock.begin():
        if not try_lock(lock, LOCK_NAME, athlete_id):
            raise PublishAlreadyRunning
        yield


def stored_sessions(session: Session, athlete_id: uuid.UUID, naming: Naming) -> list[StoredSession]:
    """The stored sessions a publish looks at, as `what_to_publish` takes them.

    Whether the athlete asked for an overwrite of a session edited outside is
    read from `planned_session_drift` in one query more (step 21 of stage 3).

    `naming` gives each the name it is sent under. The status, the run and the check
    all read the sessions here, and must be handed the same naming: one that names them
    otherwise finds every hash changed.
    """
    found = store.sessions_to_publish(session, athlete_id)
    values = store.session_values(row for row, _ in found)
    overwrite = (
        set(
            session.scalars(
                select(PlannedSessionDrift.planned_session_id).where(
                    PlannedSessionDrift.planned_session_id.in_([row.id for row, _ in found]),
                    PlannedSessionDrift.answer == OVERWRITE,
                )
            )
        )
        if found
        else set()
    )
    return [
        StoredSession(
            id=row.id,
            title=row.title,
            name=naming(row.title),
            session=value,
            newest=newest,
            stands=row.stands,
            remote_event_id=row.remote_event_id,
            published_hash=row.published_hash,
            overwrite=row.id in overwrite,
        )
        for (row, newest), value in zip(found, values, strict=True)
    ]
