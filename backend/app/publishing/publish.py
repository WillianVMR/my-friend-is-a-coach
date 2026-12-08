"""A publish: the planned sessions sent to the athlete's Intervals.icu calendar (spec 14.2).

What a publish does is `app.publishing.decide.what_to_publish`'s, worked out
from the stored sessions alone; here it is read from the tables, carried out
with the client, and what Intervals.icu answered is stored. `POST
/publish/run` and the scheduled publish job (step 14) do it through the same
function of `app.api.publish`, as the sync's route and job share `sync_once`.

How events are written follows what the probe of spec 14.2 answered on the
real service on 2026-12-04, by decision 2 of the athlete on 2026-12-04 (step
13 of stage 2): `external_id` matches with the personal key, so create and
update are one bulk upsert matched on it, which is harmless to send again;
Intervals.icu's own id of each event is stored from the answer, and deletes go
by that id. The calendar is never read before a write.

In order, one publish at a time:

1. The stored sessions are read and what to do is worked out, on the
   athlete's today.
2. Nothing to remove and nothing to send: no client, no call. This is what
   makes a second run send nothing.
3. The events of replaced weeks, and of sessions skipped or deleted, are
   deleted by id, in one call, and their sessions' five published columns go
   back to null, whatever count the server answered: an event already gone is
   gone. That is committed.
4. What is new or changed is sent in one upsert. Each event of the answer
   whose `external_id` is one that was sent stores, on its session, the
   event's id, the hash sent, when, and the length and load answered. That
   is committed.

A failure of a call ends the run where it is; what an earlier call of the
same run stored stays stored. A write whose outcome is unknown stores
nothing, and the next run sends it again, which the upsert makes harmless.
"""

import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.orm import Session

from app.athlete.inputs import the_athlete
from app.athlete.thresholds import today_of
from app.db.models import Athlete, Plan, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.ingestion.intervals import IntervalsClient, IntervalsUnexpectedResponse
from app.ingestion.schemas import Event
from app.planner import store
from app.publishing.decide import WINDOW_DAYS, Publish, StoredSession, ToSend, what_to_publish

_LOCK_NAME = "intervals-publish"

# The most a 4-byte integer column holds: a length or a load answered above it,
# or below 0, cannot be stored, and is stored as none (a ruling of step 13).
_MOST_STORED = 2**31 - 1


class PublishAlreadyRunning(Exception):
    """Another publish holds the lock."""


@dataclass(frozen=True)
class Published:
    """What a publish did: sessions created, updated, removed, unchanged and that cannot be sent."""

    created: int = 0
    updated: int = 0
    removed: int = 0
    unchanged: int = 0
    cannot: int = 0


@dataclass(frozen=True)
class WhatNow:
    """What a publish would do on the athlete's `today`: the window is `today` to `last_day`."""

    today: date
    last_day: date
    publish: Publish


def stored_sessions(session: Session, athlete_id: uuid.UUID) -> list[StoredSession]:
    """The stored sessions a publish looks at, as `what_to_publish` takes them."""
    found = store.sessions_to_publish(session, athlete_id)
    values = store.session_values(row for row, _ in found)
    return [
        StoredSession(
            id=row.id,
            title=row.title,
            session=value,
            newest=newest,
            stands=row.stands,
            remote_event_id=row.remote_event_id,
            published_hash=row.published_hash,
        )
        for (row, newest), value in zip(found, values, strict=True)
    ]


def what_now(session: Session, athlete: Athlete, now: datetime) -> WhatNow:
    """What a publish would do at `now`, from the database alone.

    Today is the athlete's own, as the plan's routes take it (`today_of`).
    """
    today = today_of(athlete, now)
    publish = what_to_publish(today, stored_sessions(session, athlete.id))
    return WhatNow(today=today, last_day=today + timedelta(days=WINDOW_DAYS - 1), publish=publish)


def last_published_at(session: Session, athlete_id: uuid.UUID) -> datetime | None:
    """The latest time any of the athlete's sessions was sent, or None."""
    latest: datetime | None = session.scalars(
        select(func.max(PlannedSessionRow.published_at))
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        .join(Plan, Plan.id == PlanWeek.plan_id)
        .where(Plan.athlete_id == athlete_id)
    ).one()
    return latest


def publish(
    engine: Engine,
    connect: Callable[[], AbstractContextManager[IntervalsClient]],
    *,
    now: datetime,
) -> Published:
    """Do what a publish would do now, one publish at a time; answer what it did.

    `connect` gives the client, open for the length of its block; it is asked
    for only when there is something to remove or to send. Raises
    PublishAlreadyRunning, having done nothing, when another publish holds the
    lock. Whatever the client raises ends the run where it is, and so does
    IntervalsUnexpectedResponse for an answer that lacks an event sent, raised
    once the others are stored (a ruling of step 13). Raised inside the block
    `connect` gives, both reach the caller as that block turns them.
    """
    with _one_at_a_time(engine):
        with Session(engine) as session:
            athlete = the_athlete(session)
            if athlete is None:
                return Published()
            work = what_now(session, athlete, now).publish
        to_send = work.create + work.update
        if work.remove or to_send:
            with connect() as client:
                if work.remove:
                    _remove(engine, client, work.remove)
                if to_send:
                    _send(engine, client, to_send, now)
    return Published(
        created=len(work.create),
        updated=len(work.update),
        removed=len(work.remove),
        unchanged=len(work.unchanged),
        cannot=len(work.cannot),
    )


@contextmanager
def _one_at_a_time(engine: Engine) -> Iterator[None]:
    """Hold the publisher's lock for the block, or raise PublishAlreadyRunning.

    A transaction of its own holds it, as the sync's and the streams' locks
    are held, so PostgreSQL releases it if the process dies. That transaction
    writes nothing: the reads and the writes of the run each have a short
    session of their own, so during a call to Intervals.icu the run holds the
    lock's connection and no other.
    """
    with Session(engine) as lock, lock.begin():
        locked = lock.execute(
            text("select pg_try_advisory_xact_lock(hashtext(:name))"), {"name": _LOCK_NAME}
        ).scalar_one()
        if not locked:
            raise PublishAlreadyRunning
        yield


def _remove(engine: Engine, client: IntervalsClient, removed: Sequence[StoredSession]) -> None:
    """Delete the events by their ids, then clear their sessions' five published columns."""
    event_ids = [one.remote_event_id for one in removed if one.remote_event_id is not None]
    # How many the server says it deleted is not read: an event the athlete
    # deleted in Intervals.icu meanwhile is gone all the same.
    client.delete_events_by_id(event_ids)
    with Session(engine) as session, session.begin():
        session.execute(
            update(PlannedSessionRow)
            .where(PlannedSessionRow.id.in_([one.id for one in removed]))
            .values(
                remote_event_id=None,
                published_hash=None,
                published_at=None,
                remote_seconds=None,
                remote_load=None,
            )
        )


def _send(
    engine: Engine, client: IntervalsClient, to_send: Sequence[ToSend], now: datetime
) -> None:
    """Upsert the events matched on external_id, and store what the answer says of each."""
    answer = client.upsert_events([one.event for one in to_send], match="external_id")
    sent = {str(one.stored.id) for one in to_send}
    answered: dict[str, Event] = {}
    for event in answer:
        # An event the answer holds that was not sent, or that has no
        # external_id, is passed over; so is one whose id cannot be an event's.
        if event.external_id in sent and event.id > 0:
            answered.setdefault(event.external_id, event)
    missing = 0
    with Session(engine) as session, session.begin():
        for one in to_send:
            found = answered.get(str(one.stored.id))
            if found is None:
                # Its columns stay as they were; the run fails below.
                missing += 1
                continue
            session.execute(
                update(PlannedSessionRow)
                .where(PlannedSessionRow.id == one.stored.id)
                .values(
                    remote_event_id=found.id,
                    published_hash=one.hash,
                    published_at=now,
                    remote_seconds=_storable(found.moving_time),
                    remote_load=_storable(found.training_load),
                )
            )
    if missing:
        # Raised after the commit, so the others stay stored. It names a count
        # and nothing of the athlete's.
        raise IntervalsUnexpectedResponse(
            f"POST events/bulk: the reply lacks {missing} of the events sent"
        )


def _storable(value: int | None) -> int | None:
    """A length or a load as it is stored: None when not given, or when outside 0 to 2^31 - 1."""
    if value is None or not 0 <= value <= _MOST_STORED:
        return None
    return value
