"""The work done one at a time for one athlete: a lock of the athlete's own.

A sync, a pass, a rebuild and a publish each run one at a time for an athlete, and
never refuse or wait for another athlete's. Each holds a PostgreSQL advisory lock
of two keys: the first from the name of the work, the second from the athlete's
id. It is held until the transaction ends, and released by PostgreSQL itself if
the process dies, so a crash cannot leave the work "running".
"""

import uuid

from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

# What stands for the athlete where there is none and no account to name instead: the
# sync that makes an athlete names its account's id (`app.ingestion.sync`).
_NO_ATHLETE_YET = "none"


def try_lock(session: Session | Connection, work: str, athlete_id: uuid.UUID | None) -> bool:
    """Take the athlete's lock of `work` without waiting. False when someone else holds it."""
    locked: bool = session.execute(
        text("select pg_try_advisory_xact_lock(hashtext(:work), hashtext(:athlete))"),
        _keys(work, athlete_id),
    ).scalar_one()
    return locked


def wait_for_lock(session: Session | Connection, work: str, athlete_id: uuid.UUID | None) -> None:
    """Take the athlete's lock of `work`, waiting for whoever holds it."""
    session.execute(
        text("select pg_advisory_xact_lock(hashtext(:work), hashtext(:athlete))"),
        _keys(work, athlete_id),
    )


def _keys(work: str, athlete_id: uuid.UUID | None) -> dict[str, str]:
    return {
        "work": work,
        "athlete": _NO_ATHLETE_YET if athlete_id is None else str(athlete_id),
    }
