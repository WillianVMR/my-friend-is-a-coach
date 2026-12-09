"""Whether a published event is still as it was sent (spec 14.4, step 21 of stage 3).

Pure functions: no table, no client, no clock. The check for outside edits
(`app.publishing.check`) reads the events of the publish window and hands them
here with the stored sessions; what comes back is what it stores.

What counts as an edit is the seven fields we send, and nothing else of an
event: a note, a colour or Intervals.icu's own load is not one (decided by the
athlete on 2026-12-09, step 21 of stage 3, pick 1). An event is written back
as the payload we would send, from those seven fields, and hashed with
`sent_hash`: equal to the hash stored when it was sent, it is as sent.
Otherwise it differs, and the fields that are not those of our event are
named. A published session with no event in the days read is missing (pick 5).
"""

import hashlib
import json
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final, Literal

from pydantic import ValidationError

from app.ingestion.schemas import Event, EventToSend
from app.publishing.decide import StoredSession, what_to_publish
from app.publishing.events import event_for, sent_hash

Kind = Literal["differs", "missing"]
DIFFERS: Final = "differs"
MISSING: Final = "missing"

# The athlete's answers to a session edited outside (spec 14.4).
Answer = Literal["acknowledged", "overwrite"]
ACKNOWLEDGED: Final = "acknowledged"
OVERWRITE: Final = "overwrite"

# What can differ, in this order, each with the field of the payload it names.
# `external_id` is how an event is found, so it cannot differ.
FIELDS: Final = ("start", "sport", "title", "text", "indoor", "category")
_FIELD_OF: Final = {
    "start": "start_date_local",
    "sport": "type",
    "title": "name",
    "text": "description",
    "indoor": "indoor",
    "category": "category",
}
# The seven fields we send, every one of them always (`event_for`).
SENT: Final = (
    "category",
    "start_date_local",
    "type",
    "name",
    "description",
    "indoor",
    "external_id",
)


@dataclass(frozen=True)
class Found:
    """What the check found of a session's event when it is not as sent.

    `fields` are codes of `FIELDS`, in its order, and empty when the event is
    missing; `remote_hash` is the hash of the event as found, None when missing.
    """

    kind: Kind
    fields: tuple[str, ...]
    remote_hash: str | None


def as_sent(event: Event) -> EventToSend | None:
    """The event written as the payload we send, from its seven fields, as `event_for` builds one.

    None when one of them is missing or null, or holds what we never send (a
    category other than WORKOUT, a start with a zone): the event then differs.
    """
    values = {name: getattr(event, name) for name in SENT}
    if any(value is None for value in values.values()):
        return None
    try:
        return EventToSend(**values)
    except ValidationError:
        return None


def _raw_hash(event: Event) -> str:
    """The SHA-256 of the seven fields as the API gave them, for an event `as_sent` cannot write.

    Written as `sent_hash` writes a payload: keys sorted, no spare whitespace,
    characters outside ASCII as they are. A field the API left out is null.
    """
    raw = {name: event.raw.get(name) for name in SENT}
    written = json.dumps(
        raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
    )
    return hashlib.sha256(written.encode("utf-8")).hexdigest()


def compare(stored: StoredSession, ours: EventToSend, events: Sequence[Event]) -> Found | None:
    """What is found of the published session `stored`, whose event as we send it is `ours`.

    `events` are those whose `external_id` is the session's id, as the
    calendar listed them. None of them: missing. Of two or more, the one whose
    id is the stored one is judged, else the first; the others are not ours to
    judge (a ruling approved with the plan). None when it is as sent.

    The caller hands an `ours` whose hash is the stored one: a hash that
    differs with no field named cannot be, and raises ValueError.
    """
    if not events:
        return Found(kind=MISSING, fields=(), remote_hash=None)
    event = next((one for one in events if one.id == stored.remote_event_id), events[0])
    written = as_sent(event)
    if written is not None:
        remote_hash = sent_hash(written)
        if remote_hash == stored.published_hash:
            return None
    else:
        remote_hash = _raw_hash(event)
    fields = tuple(
        code for code in FIELDS if getattr(event, _FIELD_OF[code]) != getattr(ours, _FIELD_OF[code])
    )
    if not fields:
        raise ValueError("the event differs from the one sent, yet no field differs from ours")
    return Found(kind=DIFFERS, fields=fields, remote_hash=remote_hash)


def looked_at(today: date, sessions: Iterable[StoredSession]) -> tuple[StoredSession, ...]:
    """The sessions a check looks at on the athlete's `today`: `unchanged` of `what_to_publish`.

    Published, standing, of the newest plan of its week, on a day of the
    window, and as last sent. A session with a change of ours waiting is not
    looked at, since its next publish sends our version anyway (a ruling
    approved with the plan). So is a session whose overwrite the athlete
    asked: `what_to_publish` lists it to update, so it is left alone, its row
    and its answer as they are, until the publish that sends it removes the row.
    """
    return what_to_publish(today, sessions).unchanged


def what_differs(
    today: date, sessions: Iterable[StoredSession], events: Sequence[Event]
) -> dict[uuid.UUID, Found]:
    """What is found of each session looked at whose event is not as sent, by the session's id.

    `events` are those the calendar listed for the window, in its order.
    """
    by_external_id: defaultdict[str, list[Event]] = defaultdict(list)
    for event in events:
        if event.external_id is not None:
            by_external_id[event.external_id].append(event)
    found: dict[uuid.UUID, Found] = {}
    for one in looked_at(today, sessions):
        ours = event_for(one.id, one.title, one.session)
        if ours is None:
            # `what_to_publish` lists a session as unchanged only with an event.
            raise ValueError("a session looked at has no event")
        result = compare(one, ours, by_external_id.get(str(one.id), ()))
        if result is not None:
            found[one.id] = result
    return found


def answer_kept(
    before_kind: str, before_hash: str | None, before_answer: str | None, found: Found
) -> str | None:
    """The athlete's answer once the session is found as `found` again, or None.

    An overwrite stays until the publish that sends the session, which removes
    the row (a ruling of step 21 of stage 3). An acknowledgement stays only
    while the event is found as it was when acknowledged, the same kind and
    the same remote hash (decided by the athlete on 2026-12-09, step 21 of
    stage 3, pick 4); found otherwise, it is dropped and the session warns again.
    """
    if before_answer == OVERWRITE:
        return OVERWRITE
    if (
        before_answer == ACKNOWLEDGED
        and found.kind == before_kind
        and found.remote_hash == before_hash
    ):
        return ACKNOWLEDGED
    return None
