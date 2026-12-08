"""What a publish would do, from the stored sessions alone (spec 14.2, R41).

A pure function: no database, no client. `GET /publish/status` counts what it
answers and the run sends exactly that, so the two never disagree.

Decided by the athlete on 2026-12-04 (step 13 of stage 2):

- What is published: the sessions of generated weeks, each as the newest plan of
  its week has it, whose day is from the athlete's today to 13 days ahead, both
  included. Sessions on days gone by are not sent.
- A replaced week: the events of a week's earlier sessions are removed at the
  next publish, whatever their day.
- A session with no workout text is counted as one that cannot be sent, and
  nothing is sent for it.

Decided by the athlete on 2026-12-07 (step 11 of stage 3): an edit sends
nothing to Intervals.icu, and the next publish carries it out. An edited session
keeps its id, so its event is updated under the same `external_id`; an added one
is a session of the newest plan like any other, and is created. A session that
does not stand (skipped or deleted) is never sent: its event, when it has one,
is removed whatever its day, as a replaced week's is.

A ruling of step 13: a session that was published and has no event now cannot
be sent, and its event is not removed. A session of two target kinds can still
be stored from before the methodology loader refused such a template (R46).
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from app.ingestion.schemas import EventToSend
from app.planner.model import PlannedSession
from app.publishing.events import event_for, sent_hash

# Today and the 13 days after it (spec 14.2: the next 14 days).
WINDOW_DAYS = 14


@dataclass(frozen=True)
class StoredSession:
    """A stored planned session, as much of it as a publish reads.

    `newest` is whether it is in the newest plan of its week; `stands` whether
    it stands (the row's `stands`: neither skipped nor deleted); `remote_event_id`
    and `published_hash` are both None when it is not published.
    """

    id: uuid.UUID
    title: str
    session: PlannedSession
    newest: bool
    stands: bool
    remote_event_id: int | None
    published_hash: str | None

    @property
    def published(self) -> bool:
        return self.remote_event_id is not None


@dataclass(frozen=True)
class ToSend:
    """A session to send, with the event that is sent and its hash."""

    stored: StoredSession
    event: EventToSend
    hash: str


@dataclass(frozen=True)
class Publish:
    """What a publish would do. Each session is in one list at most, and each list is
    in the order of day, start and id."""

    # In the window, not published, with an event.
    create: tuple[ToSend, ...]
    # In the window, published, and its event's hash differs from the one stored.
    update: tuple[ToSend, ...]
    # In the window, published, with the same hash.
    unchanged: tuple[StoredSession, ...]
    # In the window, with no event: it has no workout text.
    cannot: tuple[StoredSession, ...]
    # Published, and not in the newest plan of its week or not standing (skipped or
    # deleted), whatever its day.
    remove: tuple[StoredSession, ...]


def _order(one: StoredSession) -> tuple[date, int, uuid.UUID]:
    return one.session.day, one.session.start_seconds, one.id


def what_to_publish(today: date, sessions: Iterable[StoredSession]) -> Publish:
    """What a publish on the athlete's `today` would do with the stored `sessions`.

    A session of an earlier plan of its week, or one that does not stand, is
    removed when it is published, whatever its day, and is in no list when it
    is not. Every other session is looked at only on a day of the window.
    """
    last_day = today + timedelta(days=WINDOW_DAYS - 1)
    create: list[ToSend] = []
    update: list[ToSend] = []
    unchanged: list[StoredSession] = []
    cannot: list[StoredSession] = []
    remove: list[StoredSession] = []
    for one in sorted(sessions, key=_order):
        if not one.newest or not one.stands:
            if one.published:
                remove.append(one)
            continue
        if not today <= one.session.day <= last_day:
            continue
        event = event_for(one.id, one.title, one.session)
        if event is None:
            cannot.append(one)
            continue
        digest = sent_hash(event)
        if not one.published:
            create.append(ToSend(stored=one, event=event, hash=digest))
        elif digest != one.published_hash:
            update.append(ToSend(stored=one, event=event, hash=digest))
        else:
            unchanged.append(one)
    return Publish(
        create=tuple(create),
        update=tuple(update),
        unchanged=tuple(unchanged),
        cannot=tuple(cannot),
        remove=tuple(remove),
    )
