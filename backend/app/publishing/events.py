"""What an event says for a planned session, and the hash of what is sent (spec 14.2).

Pure functions: no database, no client. What an event says was decided by the
athlete on 2026-12-04 (step 13 of stage 2): `category` WORKOUT, `type` Ride,
`indoor` true on the trainer and false outdoors, `name` the session's title (in the
language of the athlete's account, step 13 of the languages),
`description` its workout text (spec 14.3), `start_date_local` its day and
start on the athlete's clock, and `external_id` the session's id. No `uid` is
sent.

A session whose steps have both target kinds has no workout text, and so no
event: nothing is sent for it (decided by the athlete on 2026-12-04, step 13 of
stage 2; spec R46). Nor has a session with a pace not above zero.

A run's and a swim's event is a ride's but for two fields: `type` is `Run` on
the road or on the treadmill, `Swim` in the pool and `OpenWaterSwim` in open
water; `indoor` is true on the trainer and on the treadmill, and false
outdoors, in the pool and in open water. That is a ruling of step 6 of stage 3
that the athlete approved with the step's plan on 2026-12-06, and it stays to
verify until the athlete walks the destinations after the step that stores a
run and a swim (spec 14.5, R4). A ride's event is unchanged.
"""

import hashlib
import json
import uuid
from datetime import datetime

from app.ingestion.schemas import EventToSend
from app.methodology.schema import Environment, Sport
from app.planner.model import PlannedSession
from app.publishing.text import workout_text

# Intervals.icu's name for a ride is Ride, on the trainer or outdoors: `indoor`
# tells the two apart. A run is Run on the road or on the treadmill; a swim is
# Swim in the pool and OpenWaterSwim in open water (a ruling of step 6 of stage
# 3, to verify: spec 14.5, R4).
RIDE = "Ride"
RUN = "Run"
SWIM = "Swim"
OPEN_WATER_SWIM = "OpenWaterSwim"
TYPES: dict[tuple[Sport, Environment], str] = {
    ("bike", "trainer"): RIDE,
    ("bike", "outdoor"): RIDE,
    ("run", "outdoor"): RUN,
    ("run", "treadmill"): RUN,
    ("swim", "pool"): SWIM,
    ("swim", "open_water"): OPEN_WATER_SWIM,
}
# The environments indoors: the trainer and the treadmill. The pool is not one.
INDOORS: frozenset[Environment] = frozenset({"trainer", "treadmill"})


def event_for(session_id: uuid.UUID, name: str, session: PlannedSession) -> EventToSend | None:
    """The event that publishes the planned session `session_id`, or None when it has no text.

    `name` is what the event is called: the session's title, which the planner's
    value does not carry, as `app.publishing.decide.StoredSession` names it.
    """
    try:
        text = workout_text(session)
    except ValueError:
        return None
    return EventToSend(
        category="WORKOUT",
        start_date_local=datetime.combine(session.day, session.start),
        type=TYPES[(session.sport, session.environment)],
        name=name,
        description=text,
        indoor=session.environment in INDOORS,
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
