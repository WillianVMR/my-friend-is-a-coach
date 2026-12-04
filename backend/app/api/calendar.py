"""What the Calendar reads (spec 4.1 and 16).

Reads only. In stage 1 the Calendar holds completed activities and nothing
planned. A period is answered in whole weeks, each with its days, the
activities of every day and what the week adds up to. So where a week starts
is decided here (`app.athlete.week`), and the frontend never adds anything up
(decisions D1 and D2).

A week's time and load are added up from the activities this same answer
lists, with the load the daily series counts (`app.athlete.load`). Fitness,
fatigue and form are read from the stored series (spec 8.9).
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.athlete.fitness import ALL_SPORTS
from app.athlete.load import Brought, Source, load_brought
from app.athlete.quality import KINDS, FlagKind
from app.athlete.week import Done, Standing, Week, duration, summarize, weeks_touching
from app.auth.session import require_session
from app.db.models import Activity, ActivityFlag, Athlete, DailyLoad
from app.db.session import get_session
from app.ingestion.sport import Sport

router = APIRouter(
    prefix="/api/v1/calendar", tags=["calendar"], dependencies=[Depends(require_session)]
)

# The longest period one request may ask for: a quarter, three times what the
# month grid needs.
MAX_PERIOD_DAYS = 92

# The fixed sentence for a period whose `to` is before its `from`.
PERIOD_ENDS_BEFORE_IT_STARTS = "The period ends before it starts"

# The fixed sentence for a period of `MAX_PERIOD_DAYS` days or more from its
# `from` to its `to`.
PERIOD_TOO_LONG = f"The period is longer than {MAX_PERIOD_DAYS} days"


class CalendarActivity(BaseModel):
    """One completed activity, as a card shows it."""

    # Ours. It is what a later choice about copies will name (spec 7.3).
    id: uuid.UUID
    # The activity's id at Intervals.icu, to find it there.
    intervals_id: str
    start_time: datetime
    sport: Sport
    # Intervals.icu's finer name: VirtualRide, OpenWaterSwim, WeightTraining, ...
    type: str
    name: str | None
    # Moving time; the time from start to finish where the device gave none.
    seconds: int | None
    distance_m: float | None
    # The load the daily series counts for this activity, and whose number it
    # is: ours, or Intervals.icu's until the sport has a model (spec 8.9).
    load: float | None
    load_source: Source | None
    # False for a copy that is set aside because another one counts (spec 7.3).
    # It is shown, and left out of everything the week adds up to.
    counts: bool
    # Shared by the copies of one workout; null for an activity with no copy.
    duplicate_group: uuid.UUID | None
    # The kinds of stretch a stream check flagged in its recording (spec 7.4),
    # each once. Which stretches they are is on the activity's own page.
    flags: list[FlagKind]


class WeekLoadSources(BaseModel):
    """Of the week's activities that bring a load, how many bring ours."""

    ours: int
    total: int


class WeekSummary(BaseModel):
    """What a week adds up to, from its activities that count."""

    activities: int
    seconds: int
    load: float
    load_sources: WeekLoadSources
    # Of all sports together on `as_of`: the week's last day, or the last day
    # of it the daily series reaches, which ends on the day of the last sync.
    # All four are null when the series has no day in the week.
    fitness: float | None
    fatigue: float | None
    form: float | None
    as_of: date | None


class CalendarDay(BaseModel):
    day: date
    # In the order they started, a copy set aside right after the one that counts.
    activities: list[CalendarActivity]


class CalendarWeek(BaseModel):
    first_day: date
    last_day: date
    summary: WeekSummary
    # All seven, the first day of the week first.
    days: list[CalendarDay]


class Calendar(BaseModel):
    # The athlete's time zone, to write start times in. Null before the first sync.
    timezone: str | None
    # Today on the athlete's calendar. Null before the first sync.
    today: date | None
    # The last day of the daily series: the day of the last sync.
    series_last_day: date | None
    # Every week that shares a day with the period asked for, oldest first.
    weeks: list[CalendarWeek]


@router.get("")
def get_calendar(
    request: Request,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
    session: Session = Depends(get_session),  # noqa: B008
) -> Calendar:
    """The completed activities of a period, by week and day, with what each week adds up to.

    `from` and `to` are days on the athlete's calendar, both included. The
    answer is always whole weeks: a single day is answered with its week, a
    month with every week that shares a day with it.
    """
    if start > end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, PERIOD_ENDS_BEFORE_IT_STARTS)
    if (end - start).days >= MAX_PERIOD_DAYS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, PERIOD_TOO_LONG)
    # Version 1 has one athlete (decision D5); it exists after the first sync.
    athlete = session.scalars(select(Athlete)).first()
    if athlete is None:
        return Calendar(timezone=None, today=None, series_last_day=None, weeks=[])

    weeks = weeks_touching(start, end)
    first_day, last_day = weeks[0].first_day, weeks[-1].last_day
    # A copy set aside is shown; an activity gone from Intervals.icu is not.
    shown = (
        Activity.athlete_id == athlete.id,
        Activity.deleted_at.is_(None),
        Activity.local_date.between(first_day, last_day),
    )
    flagged: dict[uuid.UUID, set[str]] = defaultdict(set)
    for activity_id, kind in session.execute(
        select(ActivityFlag.activity_id, ActivityFlag.kind)
        .join(Activity, Activity.id == ActivityFlag.activity_id)
        .where(*shown)
        .distinct()
    ):
        flagged[activity_id].add(kind)
    # A few columns, not the rows: an activity's stored payload is large.
    stored = [
        _stored(**row._asdict(), flags=[kind for kind in KINDS if kind in flagged[row.id]])
        for row in session.execute(
            select(
                Activity.local_date,
                Activity.id,
                Activity.intervals_id,
                Activity.start_time,
                Activity.sport,
                Activity.type,
                Activity.name,
                Activity.moving_seconds,
                Activity.elapsed_seconds,
                Activity.distance_m,
                Activity.load,
                Activity.model_version,
                Activity.intervals_load,
                Activity.counts.label("counts"),
                Activity.dedup_group_id,
            ).where(*shown)
        )
    ]
    series = {
        row.local_date: Standing(fitness=row.fitness, fatigue=row.fatigue, form=row.form)
        for row in session.scalars(
            select(DailyLoad).where(
                DailyLoad.athlete_id == athlete.id,
                DailyLoad.sport == ALL_SPORTS,
                DailyLoad.local_date.between(first_day, last_day),
            )
        )
    }
    series_last_day = session.scalars(
        select(func.max(DailyLoad.local_date)).where(
            DailyLoad.athlete_id == athlete.id, DailyLoad.sport == ALL_SPORTS
        )
    ).one()

    return Calendar(
        timezone=athlete.timezone,
        today=request.app.state.clock().astimezone(ZoneInfo(athlete.timezone)).date(),
        series_last_day=series_last_day,
        weeks=[_week(week, stored, series) for week in weeks],
    )


@dataclass(frozen=True)
class _Stored:
    """One stored activity: its day, the load it brings, and its card."""

    day: date
    brought: Brought | None
    card: CalendarActivity


def _stored(
    *,
    local_date: date,
    id: uuid.UUID,
    intervals_id: str,
    start_time: datetime,
    sport: str,
    type: str,
    name: str | None,
    moving_seconds: int | None,
    elapsed_seconds: int | None,
    distance_m: float | None,
    load: float | None,
    model_version: int | None,
    intervals_load: int | None,
    counts: bool,
    dedup_group_id: uuid.UUID | None,
    flags: list[FlagKind],
) -> _Stored:
    brought = load_brought(ours=load, model_version=model_version, intervals=intervals_load)
    return _Stored(
        day=local_date,
        brought=brought,
        card=CalendarActivity(
            id=id,
            intervals_id=intervals_id,
            # The same instant whatever time zone the database session answers in.
            start_time=start_time.astimezone(UTC),
            sport=cast(Sport, sport),
            type=type,
            name=name,
            seconds=duration(moving_seconds=moving_seconds, elapsed_seconds=elapsed_seconds),
            distance_m=distance_m,
            load=brought.load if brought else None,
            load_source=brought.source if brought else None,
            counts=counts,
            duplicate_group=dedup_group_id,
            flags=flags,
        ),
    )


def _week(week: Week, stored: list[_Stored], series: dict[date, Standing]) -> CalendarWeek:
    days = {day: [one for one in stored if one.day == day] for day in week.days}
    summary = summarize(
        week,
        [
            Done(seconds=one.card.seconds, brought=one.brought)
            for activities in days.values()
            for one in activities
            if one.card.counts
        ],
        series,
    )
    standing = summary.standing
    return CalendarWeek(
        first_day=week.first_day,
        last_day=week.last_day,
        summary=WeekSummary(
            activities=summary.activities,
            seconds=summary.seconds,
            load=summary.load,
            load_sources=WeekLoadSources(ours=summary.with_our_load, total=summary.with_load),
            fitness=standing.fitness if standing else None,
            fatigue=standing.fatigue if standing else None,
            form=standing.form if standing else None,
            as_of=summary.as_of,
        ),
        days=[
            CalendarDay(day=day, activities=_in_order([one.card for one in activities]))
            for day, activities in days.items()
        ],
    )


def _in_order(cards: list[CalendarActivity]) -> list[CalendarActivity]:
    """Oldest start first, with a copy set aside right after the copy that counts.

    Two recordings of one workout start within minutes of each other, in
    either order, and something else can start in between.
    """
    counted = {card.duplicate_group: card.start_time for card in cards if card.counts}

    def place(card: CalendarActivity) -> tuple[datetime, uuid.UUID, bool, datetime, uuid.UUID]:
        if card.duplicate_group is None:
            return (card.start_time, card.id, False, card.start_time, card.id)
        # The copy that counts may sit on the day before or after.
        lead = counted.get(card.duplicate_group, card.start_time)
        return (lead, card.duplicate_group, not card.counts, card.start_time, card.id)

    return sorted(cards, key=place)
