"""Keep the stored daily series in step with the activities (spec 8.6 and 8.9).

`daily_load` holds nothing of its own: every row follows from the activities
that count. So it is not kept up piece by piece. Each time, the whole series is
worked out again from a few columns and compared with what is stored, and only
the rows that differ are written. A new activity, a changed load, a copy set
aside and a deletion all reach it this way, with nothing to track.

A year is a few hundred activities and under two thousand rows.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import cast
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.athlete.fitness import ALL_SPORTS, ActivityLoad, Day, daily_series
from app.athlete.load import Source, load_brought
from app.db.locks import try_lock, wait_for_lock
from app.db.models import Activity, Athlete, DailyLoad

_LOCK_NAME = "athlete-daily"

_VALUES = ("load", "fitness_load", "fitness", "fatigue", "form")


@dataclass(frozen=True)
class DailyResult:
    # Days in the athlete's series of all sports together.
    days: int = 0
    # Rows added, changed or removed by this rebuild.
    written: int = 0


def rebuild_daily_load(
    engine: Engine, athlete_id: uuid.UUID | None, *, now: datetime, wait: bool = False
) -> DailyResult:
    """Make the stored series of one athlete agree with their activities, up to today.

    When another rebuild of the same athlete's is running, this one returns at
    once having done nothing, unless told to `wait`: then it waits for that one
    to finish, and does its own work from what it left. None, before the first
    sync made an athlete, has no series.
    """
    if athlete_id is None:
        return DailyResult()
    with Session(engine) as session, session.begin():
        if wait:
            # A confirmed FTP rewrites the loads just before this. A rebuild
            # that was already running may have read them before they were
            # rewritten, and one that skipped would leave the series behind
            # until the next sync. So the loads are read once the lock is
            # held, never before.
            wait_for_lock(session, _LOCK_NAME, athlete_id)
        elif not try_lock(session, _LOCK_NAME, athlete_id):
            # Another rebuild is doing the same work from the same activities.
            return DailyResult()
        athlete = session.get_one(Athlete, athlete_id)
        today = now.astimezone(ZoneInfo(athlete.timezone)).date()
        series = daily_series(_loads(session, athlete), last_day=today)
        return DailyResult(
            days=sum(day.sport == ALL_SPORTS for day in series),
            written=_store(session, athlete, series),
        )


def count_days(session: Session, athlete_id: uuid.UUID | None) -> int:
    """How many days the athlete's stored series of all sports together covers."""
    return session.scalars(
        select(func.count())
        .select_from(DailyLoad)
        .where(DailyLoad.athlete_id == athlete_id, DailyLoad.sport == ALL_SPORTS)
    ).one()


def _loads(session: Session, athlete: Athlete) -> list[ActivityLoad]:
    """The load of every activity that counts: ours where we have one, Intervals.icu's otherwise.

    Rides with trainer power, runs and swims with a moving time, a distance
    and a threshold pace, and activities with a time at each heart rate, have
    a load of ours (spec 8.5); one from pace or heart rate is brought only on
    the athlete's own thresholds. Which of the two
    an activity brings is decided in `app.athlete.load`, for the Calendar as
    well.
    """
    activities = session.execute(
        select(
            Activity.local_date,
            Activity.sport,
            Activity.type,
            Activity.load,
            Activity.model_version,
            Activity.intervals_load,
            Activity.load_pace_source,
            Activity.load_hr_source,
        ).where(Activity.athlete_id == athlete.id, Activity.counts)
    )
    loads = []
    for day, sport, kind, ours, version, theirs, pace_source, hr_source in activities:
        brought = load_brought(
            sport=sport,
            ours=ours,
            model_version=version,
            intervals=theirs,
            # The table takes only the two words (`load_pace_source`,
            # `load_hr_source`).
            pace_source=cast(Source | None, pace_source),
            hr_source=cast(Source | None, hr_source),
        )
        if brought is not None:
            loads.append(ActivityLoad(day=day, sport=sport, type=kind, load=brought.load))
    return loads


def _store(session: Session, athlete: Athlete, series: list[Day]) -> int:
    """Write the rows of one athlete that differ from the series. How many were written."""
    stored = {
        (row.local_date, row.sport): row
        for row in session.scalars(select(DailyLoad).where(DailyLoad.athlete_id == athlete.id))
    }
    written = 0
    for day in series:
        row = stored.pop((day.day, day.sport), None)
        if row is None:
            session.add(
                DailyLoad(
                    athlete_id=athlete.id,
                    local_date=day.day,
                    sport=day.sport,
                    **{name: getattr(day, name) for name in _VALUES},
                )
            )
            written += 1
        elif any(getattr(row, name) != getattr(day, name) for name in _VALUES):
            for name in _VALUES:
                setattr(row, name, getattr(day, name))
            written += 1
    # Days and sports that are no longer part of the series.
    for row in stored.values():
        session.delete(row)
        written += 1
    return written
