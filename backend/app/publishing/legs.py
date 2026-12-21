"""The reads behind a publish of race legs (spec 10.6, 14.2; step B2 of stage 5, part 2).

What `app.publishing.decide_race` takes, read from the tables: the events in force whose
day is in the publisher's window, each with its race day worked out as the race-day route
works it out (`app.planner.race.race_day` against `thresholds_today`), and the rows of
`race_leg_published`. The publish run, its status and the race-day page read them here,
so the three cannot disagree. Nothing here writes.
"""

import uuid
from collections.abc import Sequence
from datetime import date
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete import goals as rules
from app.athlete.race_thresholds import thresholds_today
from app.db.models import RaceLegPublished
from app.methodology.schema import Sport
from app.planner import race
from app.publishing.decide import in_the_window
from app.publishing.decide_race import RaceToPublish, StoredLeg


def stored_legs(
    session: Session, athlete_id: uuid.UUID, goal_id: uuid.UUID | None = None
) -> list[StoredLeg]:
    """The athlete's rows of `race_leg_published`, of one goal when `goal_id` is given."""
    query = select(RaceLegPublished).where(RaceLegPublished.athlete_id == athlete_id)
    if goal_id is not None:
        query = query.where(RaceLegPublished.goal_id == goal_id)
    return [
        StoredLeg(
            id=row.id,
            goal_id=row.goal_id,
            leg=row.leg,
            remote_event_id=row.remote_event_id,
            external_id=row.external_id,
            day=row.day,
            # The table takes only the three sports.
            sport=cast(Sport, row.sport),
            event_name=row.event_name,
            name=row.name,
            published_hash=row.published_hash,
            published_at=row.published_at,
        )
        for row in session.scalars(query.order_by(RaceLegPublished.id))
    ]


def races_to_publish(
    session: Session, athlete_id: uuid.UUID, today: date
) -> Sequence[RaceToPublish]:
    """The athlete's events in force whose day is in the window of a publish on `today`,
    each with its legs worked out against the thresholds in force today. The thresholds are
    read only when there is such an event."""
    events = [
        one
        for one in rules.all_in_force(rules.events(session, athlete_id), today)
        if one.type == rules.EVENT
        and one.event_date is not None
        and in_the_window(today, one.event_date)
    ]
    if not events:
        return ()
    snapshot = thresholds_today(session, athlete_id, today)
    found = []
    for one in events:
        day = race.race_day(one, snapshot)
        found.append(
            RaceToPublish(
                goal_id=one.id,
                event_name=one.name,
                day=cast(date, one.event_date),
                discipline=day.discipline,
                legs=day.legs,
            )
        )
    return tuple(found)
