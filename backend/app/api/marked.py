"""Which workouts are marked hot or at altitude, for the routes of Statistics (spec 4.3).

One read, so that the log and the sections that say how many of a week's sessions are marked
count the same workouts. It writes nothing.
"""

import uuid
from collections.abc import Sequence
from datetime import date
from typing import cast

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete import check_in, conditions
from app.athlete.conditions_log import Marked, Workout, added_up, marked_by_week
from app.athlete.volume import FOUR
from app.athlete.week import Week
from app.db.models import Activity, Athlete
from app.ingestion.sport import Sport


class MarkedSessions(BaseModel):
    """How many workouts are marked. One with both marks is in both counts."""

    hot: int
    at_altitude: int


def marked_workouts(
    session: Session, athlete: Athlete, first_day: date, last_day: date
) -> list[Workout]:
    """The workouts that count from `first_day` to `last_day` and are marked, newest first.

    Three queries whatever the period: a few columns of the activities, what the athlete said
    of their conditions, and their check-ins."""
    rows = session.execute(
        select(
            Activity.id,
            Activity.local_date,
            Activity.start_time,
            Activity.sport,
            Activity.type,
            Activity.name,
            Activity.indoor,
            Activity.dedup_group_id,
            Activity.average_temp,
            Activity.average_weather_temp,
            Activity.average_altitude,
        )
        .where(
            Activity.athlete_id == athlete.id,
            Activity.counts,
            Activity.local_date.between(first_day, last_day),
        )
        .order_by(Activity.start_time.desc(), Activity.id.desc())
    ).all()
    recordings = [
        check_in.Recording(
            id=row.id,
            # The table takes only the four.
            sport=cast(Sport, row.sport),
            day=row.local_date,
            counts=True,
            group=row.dedup_group_id,
        )
        for row in rows
    ]
    said = conditions.said_of(session, athlete.id, recordings)
    hot_by_check_in = _with_heat(session, athlete.id, recordings)
    lines = conditions.lines_of(athlete)
    workouts = [
        Workout(
            activity_id=row.id,
            day=row.local_date,
            start=row.start_time,
            sport=recording.sport,
            type=row.type,
            name=row.name,
            conditions=conditions.conditions_of(
                conditions.Stored(
                    average_temp=row.average_temp,
                    average_weather_temp=row.average_weather_temp,
                    average_altitude=row.average_altitude,
                    indoor=row.indoor,
                ),
                said.get(row.id, conditions.NOTHING),
                heat_in_check_in=row.id in hot_by_check_in,
                lines=lines,
                sport=recording.sport,
            ),
        )
        for row, recording in zip(rows, recordings, strict=True)
    ]
    return [one for one in workouts if one.marked]


def marked_weeks(session: Session, athlete: Athlete, weeks: Sequence[Week]) -> list[Marked]:
    """The marks of each of the weeks, which are given oldest first with none between them."""
    return marked_by_week(
        weeks, marked_workouts(session, athlete, weeks[0].first_day, weeks[-1].last_day)
    )


def four_marked(marked: Sequence[Marked], index: int) -> Marked:
    """The marks of the week at `index` and the three before it, added up."""
    return added_up(marked[index - FOUR + 1 : index + 1])


def as_answered(marked: Marked) -> MarkedSessions:
    return MarkedSessions(hot=marked.hot, at_altitude=marked.at_altitude)


def _with_heat(
    session: Session, athlete_id: uuid.UUID, recordings: Sequence[check_in.Recording]
) -> set[uuid.UUID]:
    """The recordings whose workout has heat among the reasons of its check-in."""
    answers = check_in.answers_of(session, athlete_id, recordings)
    return {id for id, answer in answers.items() if "heat" in answer.rating.reasons}
