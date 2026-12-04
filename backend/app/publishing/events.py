"""What an event says for a planned session, and the hash of what is sent (spec 14.2).

Pure functions: no database, no client. What an event says was decided by the
athlete on 2026-12-04 (step 13 of stage 2): `category` WORKOUT, `type` Ride,
`indoor` true on the trainer and false outdoors, `name` the session's title,
`description` its workout text (spec 14.3), `start_date_local` its day and
start on the athlete's clock, and `external_id` the session's id. No `uid` is
sent.

A session whose steps have both target kinds has no workout text, and so no
event: nothing is sent for it (decided by the athlete on 2026-12-04, step 13 of
stage 2; spec R46).
"""

import hashlib
import json
import uuid
from datetime import datetime

from app.ingestion.schemas import EventToSend
from app.planner.model import PlannedSession
from app.publishing.text import workout_text

# The only sport a plan holds so far is the bike, and Intervals.icu's name for a
# ride is Ride, on the trainer or outdoors: `indoor` tells the two apart.
RIDE = "Ride"


def event_for(session_id: uuid.UUID, title: str, session: PlannedSession) -> EventToSend | None:
    """The event that publishes the planned session `session_id`, or None when it has no text.

    `title` is the session's title as stored (the template's name), which the
    planner's value does not carry.
    """
    try:
        text = workout_text(session)
    except ValueError:
        return None
    return EventToSend(
        category="WORKOUT",
        start_date_local=datetime.combine(session.day, session.start),
        type=RIDE,
        name=title,
        description=text,
        indoor=session.environment == "trainer",
        external_id=str(session_id),
    )


def sent_hash(event: EventToSend) -> str:
    """The SHA-256, in lowercase hex, of the event's payload as JSON.

    The JSON has its keys sorted, no spare whitespace, and characters outside
    ASCII written as they are, in UTF-8; so the same event gives the same hash
    on any machine, and a change to any field changes it (a ruling of step 13).
    """
    written = json.dumps(
        event.to_payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(written.encode("utf-8")).hexdigest()
