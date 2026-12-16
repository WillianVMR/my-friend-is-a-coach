"""The matching of a period, read from the tables (spec 13.1; step 1 of stage 4).

Reads a few columns in three queries, whatever the period's length, and writes
nothing. No clock is read here: `today` is the caller's.

- The sessions are the standing ones of the generated weeks, each week from
  its newest plan (`app.planner.store.newest_plans`). A session skipped or
  deleted is not read, so it is never paired and never missed (a ruling of the
  checker approved with the plan).
- The activities are those that count, of bike, run and swim. One of another
  sport is never read here (a ruling). The load each brings is chosen by
  `app.athlete.load.load_brought`, with the columns the Calendar hands it.
- A match depends on nothing farther than `REACH_DAYS` days away, three
  (`app.adaptation.matching`), so the period is read that much wider on each
  side, matched whole, and only what lies in the period is answered. A week
  read alone and the same week cut out of a month agree.

`channels` reads one activity's stored channels, for the page of a key session
whose work is measured (step 3 of stage 4): one query more, there alone.
"""

import uuid
from collections.abc import Collection
from datetime import date, datetime, timedelta
from typing import cast
from zoneinfo import ZoneInfo

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.adaptation.matching import REACH_DAYS, Done, Matching, Planned, match
from app.athlete.load import Source, load_brought
from app.athlete.week import DAYS_IN_A_WEEK, duration, week_of
from app.db.models import Activity, ActivityStream, Athlete, Plan, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.ingestion.encoding import decode_samples
from app.planner.store import newest_plans

# The sports a session can be of, and so the only activities read.
SPORTS = ("bike", "run", "swim")

# How far a match can reach from a day (`app.adaptation.matching`, rule 2).
REACH = timedelta(days=REACH_DAYS)


def matches(
    session: Session, athlete: Athlete, first_day: date, last_day: date, *, today: date
) -> Matching:
    """The matching of the period from `first_day` to `last_day`, both included."""
    lo, hi = first_day - REACH, last_day + REACH
    plans = newest_plans(session, athlete.id, week_of(lo).first_day, week_of(hi).first_day)
    generated_days = {
        monday + timedelta(days=offset) for monday in plans for offset in range(DAYS_IN_A_WEEK)
    }
    planned = _planned(session, [plan.id for plan in plans.values()], lo, hi)
    done = _done(session, athlete, lo, hi)
    found = match(planned, done, today=today, generated_days=generated_days)
    return found.within(first_day, last_day)


def channels(
    session: Session, activity_id: uuid.UUID, names: Collection[str]
) -> dict[str, list[float]]:
    """The activity's stored channels named, decoded (`decode_samples`, NaN for a missing
    sample), in one query; a channel the activity does not have is not in the answer.
    What `app.adaptation.measured` measures a key session's work on (step 3 of stage 4)."""
    return {
        row.channel: decode_samples(row.data)
        for row in session.execute(
            select(ActivityStream.channel, ActivityStream.data).where(
                ActivityStream.activity_id == activity_id,
                ActivityStream.channel.in_(sorted(names)),
            )
        )
    }


def _planned(session: Session, plan_ids: list[uuid.UUID], lo: date, hi: date) -> list[Planned]:
    """The standing sessions of the weeks the plans generated, from `lo` to `hi`."""
    if not plan_ids:
        return []
    rows = session.execute(
        select(
            PlannedSessionRow.id,
            PlannedSessionRow.sport,
            PlannedSessionRow.local_date,
            PlannedSessionRow.start_time,
            PlannedSessionRow.seconds,
            PlannedSessionRow.planned_load,
            PlannedSessionRow.is_key,
        )
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        # The week a plan generated is its week of the plan's Monday, as
        # `app.planner.store.generated_week` reads it.
        .join(Plan, and_(Plan.id == PlanWeek.plan_id, Plan.week_start == PlanWeek.week_start))
        .where(
            Plan.id.in_(plan_ids),
            PlannedSessionRow.stands,
            PlannedSessionRow.local_date.between(lo, hi),
        )
    )
    return [
        Planned(
            id=row.id,
            sport=row.sport,
            day=row.local_date,
            start=row.start_time,
            seconds=row.seconds,
            load=row.planned_load,
            key=row.is_key,
        )
        for row in rows
    ]


def _done(session: Session, athlete: Athlete, lo: date, hi: date) -> list[Done]:
    """The activities that count, of bike, run and swim, from `lo` to `hi`."""
    zone = ZoneInfo(athlete.timezone)
    rows = session.execute(
        select(
            Activity.id,
            Activity.sport,
            Activity.local_date,
            Activity.start_time,
            Activity.moving_seconds,
            Activity.elapsed_seconds,
            Activity.load,
            Activity.model_version,
            Activity.intervals_load,
            Activity.load_pace_source,
            Activity.load_hr_source,
        ).where(
            Activity.athlete_id == athlete.id,
            Activity.counts,
            Activity.sport.in_(SPORTS),
            Activity.local_date.between(lo, hi),
        )
    )
    found = []
    for row in rows:
        brought = load_brought(
            sport=row.sport,
            ours=row.load,
            model_version=row.model_version,
            intervals=row.intervals_load,
            # The table takes only the two words.
            pace_source=cast(Source | None, row.load_pace_source),
            hr_source=cast(Source | None, row.load_hr_source),
        )
        start: datetime = row.start_time
        found.append(
            Done(
                id=row.id,
                sport=row.sport,
                day=row.local_date,
                start=start.astimezone(zone).time().replace(tzinfo=None),
                seconds=duration(
                    moving_seconds=row.moving_seconds, elapsed_seconds=row.elapsed_seconds
                ),
                load=None if brought is None else brought.load,
            )
        )
    return found
