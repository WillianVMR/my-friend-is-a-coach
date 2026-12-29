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
   gone. What the check for outside edits found of them is dropped with them.
   That is committed.
4. What is new or changed is sent in one upsert, with what the athlete asked
   to overwrite over an event edited outside. Each event of the answer whose
   `external_id` is one that was sent stores, on its session, the event's id,
   the hash sent, when, and the length and load answered, and drops what the
   check for outside edits found of it: the upsert matched on `external_id`
   puts a changed event back, and creates anew one deleted there, whose new
   id is the one stored (spec 14.4, step 21 of stage 3). That is committed.

5. Then the legs of race days (step B2 of stage 5, part 2; the athlete's pick
   1a of 2026-12-21), as `app.publishing.decide_race` worked them out with the
   sessions: the events of legs no longer sent are deleted by id, in one call,
   and their rows of `race_leg_published` deleted, whatever count the server
   answered; that is committed. Then what is new or changed is sent in one
   upsert matched on `external_id`, and each event of the answer whose
   `external_id` is one sent adds or changes its leg's row: the event's id,
   what was sent of it and its hash, and when. That is committed.

A failure of a call ends the run where it is; what an earlier call of the
same run stored stays stored. A write whose outcome is unknown stores
nothing, and the next run sends it again, which the upsert makes harmless.
A failure on a leg is the same as one on a session.
"""

import uuid
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.athlete.thresholds import today_of
from app.db.models import Athlete, Plan, PlannedSessionDrift, PlanWeek, RaceLegPublished
from app.db.models import PlannedSession as PlannedSessionRow
from app.ingestion.intervals import IntervalsClient, IntervalsUnexpectedResponse
from app.ingestion.schemas import Event
from app.publishing.decide import (
    WINDOW_DAYS,
    Naming,
    Publish,
    StoredSession,
    ToSend,
    as_stored,
    what_to_publish,
)
from app.publishing.decide_race import LegAction, RacePublish, what_to_publish_legs
from app.publishing.legs import races_to_publish, stored_legs

# The lock and the read of the stored sessions are shared with the check for
# outside edits (`app.publishing.check`), which takes the same lock (step 21 of
# stage 3). PublishAlreadyRunning is still answered here, where the routes
# import it.
from app.publishing.runs import PublishAlreadyRunning as PublishAlreadyRunning
from app.publishing.runs import one_at_a_time, stored_sessions

# The most a 4-byte integer column holds: a length or a load answered above it,
# or below 0, cannot be stored, and is stored as none (a ruling of step 13).
_MOST_STORED = 2**31 - 1


@dataclass(frozen=True)
class Published:
    """What a publish did: sessions created, updated, removed, unchanged and that cannot be
    sent, then the same of race legs."""

    created: int = 0
    updated: int = 0
    removed: int = 0
    unchanged: int = 0
    cannot: int = 0
    race_legs_created: int = 0
    race_legs_updated: int = 0
    race_legs_removed: int = 0
    race_legs_unchanged: int = 0
    race_legs_cannot: int = 0


@dataclass(frozen=True)
class WhatNow:
    """What a publish would do on the athlete's `today`: the window is `today` to `last_day`.

    `sessions` are the stored sessions it was worked out from, which the status
    reads for the sessions edited outside (step 21 of stage 3). `race` is what it
    would do with the legs of race days (step B2 of stage 5, part 2).
    """

    today: date
    last_day: date
    publish: Publish
    sessions: tuple[StoredSession, ...]
    race: RacePublish


def what_now(session: Session, athlete: Athlete, now: datetime, naming: Naming) -> WhatNow:
    """What a publish would do at `now`, from the database alone.

    Today is the athlete's own, as the plan's routes take it (`today_of`). `naming`
    gives each session the name it is sent under; a race leg's name takes no part in it.
    """
    today = today_of(athlete, now)
    sessions = tuple(stored_sessions(session, athlete.id, naming))
    return WhatNow(
        today=today,
        last_day=today + timedelta(days=WINDOW_DAYS - 1),
        publish=what_to_publish(today, sessions),
        sessions=sessions,
        race=what_to_publish_legs(
            today,
            races_to_publish(session, athlete.id, today),
            stored_legs(session, athlete.id),
        ),
    )


def last_published_at(session: Session, athlete_id: uuid.UUID) -> datetime | None:
    """The latest time any of the athlete's sessions was sent, or None. Race legs are not
    read: the status's words are of sessions."""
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
    athlete_id: uuid.UUID | None,
    *,
    now: datetime,
    naming: Naming = as_stored,
) -> Published:
    """Do what a publish of the athlete's would do now, one at a time; answer what it did.

    None, before the first sync made an athlete, has nothing to publish.
    `naming` gives each session the name it is sent under.
    `connect` gives the client, open for the length of its block; it is asked
    for only when there is something to remove or to send. Raises
    PublishAlreadyRunning, having done nothing, when another publish holds the
    lock. Whatever the client raises ends the run where it is, and so does
    IntervalsUnexpectedResponse for an answer that lacks an event sent, raised
    once the others are stored (a ruling of step 13). Raised inside the block
    `connect` gives, both reach the caller as that block turns them.
    """
    if athlete_id is None:
        return Published()
    with one_at_a_time(engine, athlete_id):
        with Session(engine) as session:
            found = what_now(session, session.get_one(Athlete, athlete_id), now, naming)
        work = found.publish
        legs = found.race
        to_send = work.create + work.update
        legs_to_send = legs.create + legs.update
        if work.remove or to_send or legs.remove or legs_to_send:
            with connect() as client:
                if work.remove:
                    _remove(engine, client, work.remove)
                if to_send:
                    _send(engine, client, to_send, now)
                if legs.remove:
                    _remove_legs(engine, client, legs.remove)
                if legs_to_send:
                    _send_legs(engine, client, athlete_id, legs_to_send, now)
    return Published(
        created=len(work.create),
        updated=len(work.update),
        removed=len(work.remove),
        unchanged=len(work.unchanged),
        cannot=len(work.cannot),
        race_legs_created=len(legs.create),
        race_legs_updated=len(legs.update),
        race_legs_removed=len(legs.remove),
        race_legs_unchanged=len(legs.unchanged),
        race_legs_cannot=len(legs.cannot),
    )


def _remove(engine: Engine, client: IntervalsClient, removed: Sequence[StoredSession]) -> None:
    """Delete the events by their ids, then clear their sessions' five published columns
    and drop what the check for outside edits found of them."""
    event_ids = [one.remote_event_id for one in removed if one.remote_event_id is not None]
    # How many the server says it deleted is not read: an event the athlete
    # deleted in Intervals.icu meanwhile is gone all the same.
    client.delete_events_by_id(event_ids)
    ids = [one.id for one in removed]
    with Session(engine) as session, session.begin():
        session.execute(
            delete(PlannedSessionDrift).where(PlannedSessionDrift.planned_session_id.in_(ids))
        )
        session.execute(
            update(PlannedSessionRow)
            .where(PlannedSessionRow.id.in_(ids))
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
            # Sent as we write it: what the check found of it no longer holds.
            session.execute(
                delete(PlannedSessionDrift).where(
                    PlannedSessionDrift.planned_session_id == one.stored.id
                )
            )
    if missing:
        # Raised after the commit, so the others stay stored. It names a count
        # and nothing of the athlete's.
        raise IntervalsUnexpectedResponse(
            f"POST events/bulk: the reply lacks {missing} of the events sent"
        )


def _remove_legs(engine: Engine, client: IntervalsClient, removed: Sequence[LegAction]) -> None:
    """Delete the legs' events by their ids, then their rows of `race_leg_published`."""
    rows = [one.stored for one in removed if one.stored is not None]
    # As for sessions, how many the server says it deleted is not read.
    client.delete_events_by_id([row.remote_event_id for row in rows])
    with Session(engine) as session, session.begin():
        session.execute(
            delete(RaceLegPublished).where(RaceLegPublished.id.in_([row.id for row in rows]))
        )


def _send_legs(
    engine: Engine,
    client: IntervalsClient,
    athlete_id: uuid.UUID,
    to_send: Sequence[LegAction],
    now: datetime,
) -> None:
    """Upsert the legs' events matched on external_id, and add or change each leg's row."""
    # A leg to send always has its event, its external_id and its hash (`decide_race`).
    sent = {
        leg_event.external_id: (one, leg_event, digest)
        for one in to_send
        if (leg_event := one.event) is not None
        and leg_event.external_id is not None
        and (digest := one.hash) is not None
    }
    answer = client.upsert_events([made for _, made, _ in sent.values()], match="external_id")
    answered: dict[str, Event] = {}
    for event in answer:
        if event.external_id is not None and event.external_id in sent and event.id > 0:
            answered.setdefault(event.external_id, event)
    missing = 0
    with Session(engine) as session, session.begin():
        for external_id, (one, _, digest) in sent.items():
            found = answered.get(external_id)
            if found is None:
                missing += 1
                continue
            values = {
                "remote_event_id": found.id,
                "external_id": external_id,
                "day": one.day,
                "sport": one.sport,
                "event_name": one.event_name,
                "name": one.name,
                "published_hash": digest,
                "published_at": now,
            }
            session.execute(
                insert(RaceLegPublished)
                .values(
                    id=uuid.uuid7(),
                    athlete_id=athlete_id,
                    goal_id=one.goal_id,
                    leg=one.leg,
                    **values,
                )
                .on_conflict_do_update(
                    index_elements=[RaceLegPublished.goal_id, RaceLegPublished.leg],
                    set_={**values, "athlete_id": athlete_id, "updated_at": func.now()},
                )
            )
    if missing:
        raise IntervalsUnexpectedResponse(
            f"POST events/bulk: the reply lacks {missing} of the events sent"
        )


def _storable(value: int | None) -> int | None:
    """A length or a load as it is stored: None when not given, or when outside 0 to 2^31 - 1."""
    if value is None or not 0 <= value <= _MOST_STORED:
        return None
    return value
