"""What the Calendar reads (spec 4.1 and 16).

Reads only. A period is answered in whole weeks, each with its days, the
planned sessions and the completed activities of every day, and what the week
adds up to on either side. So where a week starts is decided here
(`app.athlete.week`), and the frontend never adds anything up (decisions D1
and D2).

A week's time and load done are added up from the activities this same answer
lists, with the load the daily series counts (`app.athlete.load`). Fitness,
fatigue and form are read from the stored series (spec 8.9).

Since step 12 of stage 2 the Calendar holds what is planned too, decided by
the athlete on 2026-12-04: only weeks that were generated, each as the newest
plan that generated it stored it (`app.planner.store.generated_weeks`), and
nothing for a week of the outline that never was. A generated week's planned
figures, its sessions, time and load, are worked out when read from the
sessions this answer lists, and its planned time in each zone is set beside
the target of its phase in the methodology file the plan was made with
(`app.planner.shares`, W-DIST's rule). When that file has changed or is gone,
the shares come alone with the reason.

Since step 2 of stage 4 the answer holds the match of its weeks beside them
(`matches`, `missed`, `unplanned`), as `app.api.matched` gives it: the shared
`PlanSession` and `CalendarActivity` do not change, and what a week adds up to
still counts only activities.

Since step 4 of stage 4 the answer holds readiness (`readiness`) when its weeks
hold the athlete's today: `app.athlete.recovery` works it out from the wellness
days the answer reads in one query, and nothing is stored.

Since step 10 of stage 4 the coach's tool `get_week` copies both from this answer:
each planned session's class and pair, each activity's session or that nothing
planned it, and readiness with no value of a signal (the athlete's pick 1a).

Each activity says whether the athlete has said how it went (`app.athlete.check_in`),
from one query a period, and never what was said. No tool of the coach copies it.
"""

import math
import uuid
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Annotated, Literal, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.matched import CalendarMatch, calendar_matching
from app.api.planned import (
    EditViolation,
    PlanSession,
    edited_outside,
    installed_phase,
    plan_session,
    stored_violations,
)
from app.athlete.check_in import Recording, answers_of, check_in_state
from app.athlete.fitness import ALL_SPORTS
from app.athlete.goals import EVENT, Discipline, Priority, state_of
from app.athlete.load import Brought, Source, load_brought
from app.athlete.quality import KINDS, FlagKind
from app.athlete.recovery import (
    Signal,
    SignalState,
    State,
    Wellness,
    first_day_needed,
    readiness,
)
from app.athlete.week import Done, Standing, Week, duration, summarize, weeks_touching
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, ActivityFlag, Athlete, DailyLoad, Goal, WellnessDay
from app.db.session import get_session
from app.ingestion.sport import Sport
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PhaseName
from app.planner import store
from app.planner.shares import Verdict, shares_against, shares_alone
from app.planner.stored import zones_from_json
from app.planner.zones import ZONES, TimeInZones, Zone
from app.words.door import Sentence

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

# Why a generated week's target is not shown: the methodology file it was
# planned with has another hash now, or is no longer installed. The cases and
# their sentences are a ruling of step 12.
NoTargetCase = Literal["changed", "gone"]
NO_TARGET: dict[NoTargetCase, str] = {
    "changed": (
        "The methodology file has changed since this week was planned, so its target is not shown."
    ),
    "gone": (
        "The methodology this week was planned with is no longer installed,"
        " so its target is not shown."
    ),
}


class CalendarActivity(BaseModel):
    """One completed activity, as a card shows it."""

    # Ours. It is what a later choice about copies will name (spec 7.3).
    id: uuid.UUID
    # The activity's id at Intervals.icu, to find it there. Null for an upload.
    intervals_id: str | None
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
    # Whether the athlete has said how it went (`app.athlete.check_in`): asked for a recent
    # workout with no answer, given, or null (a copy set aside, an older one or another sport
    # with no answer).
    check_in: Literal["asked", "given"] | None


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


class PlannedZone(BaseModel):
    """One zone's planned time in a generated week, beside the target of the week's phase."""

    zone: Zone
    seconds: int
    # Of the week's planned time.
    share: float
    # The phase's target, min and max in the methodology file the plan was made
    # with, and whether the zone is within by W-DIST's rule (spec 11.1), the
    # short week's tolerance included, or which bound it misses: below its min
    # or above its max. All four null when the target is not shown.
    target: float | None
    min: float | None
    max: float | None
    verdict: Verdict | None


class NoTarget(BaseModel):
    """Why a week's target is not shown, with its fixed sentence."""

    case: NoTargetCase
    sentence: Sentence


class PlannedIntensity(BaseModel):
    # Low, moderate, high.
    zones: list[PlannedZone]
    # Null when the target is shown.
    no_target: NoTarget | None


class WeekPlanned(BaseModel):
    """What a generated week's planned sessions that stand add up to, worked out when read."""

    sessions: int
    seconds: int
    load: float
    # Null when the week has no planned time.
    intensity: PlannedIntensity | None
    # As GET /plan/weeks says them of the same week (step 12 of stage 3): whether a
    # session of it was changed by a command, skipped or deleted, and the rules it
    # broke after its newest change, as that change stored them, or with no change
    # those stored with it when it was made (a load taken as typed, 2026-12-11).
    edited: bool
    warnings: list[EditViolation]


class CalendarEvent(BaseModel):
    """An event on its day, enough to show it and lead to its race day (step B2 of stage 5)."""

    # The goal's id, which `GET /goals/{id}/race-day` takes.
    id: uuid.UUID
    name: str
    priority: Priority
    discipline: Discipline
    # In force: its race day answers. Past: its day is over, and it has none. A
    # set-aside event is not listed.
    state: Literal["in_force", "past"]


# Where a day stands against the athlete's today.
When = Literal["past", "today", "to_come"]


class CalendarDay(BaseModel):
    day: date
    # The day against `today` in the athlete's time zone, so the frontend compares no
    # dates.
    when: When
    # The events of the day that are not set aside, in force or past, by priority, A
    # first, then name. Empty on most days.
    events: list[CalendarEvent]
    # The day's listed planned sessions by start, a skipped one marked, from the
    # generated week of its Monday as the newest plan that generated it stored it.
    planned: list[PlanSession]
    # In the order they started, a copy set aside right after the one that counts.
    activities: list[CalendarActivity]


class CalendarWeek(BaseModel):
    first_day: date
    last_day: date
    summary: WeekSummary
    # Null for a week no plan generated.
    planned: WeekPlanned | None
    # All seven, the first day of the week first.
    days: list[CalendarDay]


class ReadinessSignal(BaseModel):
    signal: Signal
    state: SignalState


class Readiness(BaseModel):
    """Readiness on the athlete's today, as `app.athlete.recovery` works it out (spec 8.7)."""

    state: State
    # The day judged: today, or yesterday without today's data. Null only when
    # `state` is `no_recent_data`.
    day: date | None
    # True when `day` is today.
    of_today: bool
    # Always the three, HRV, resting heart rate and sleep, in that order.
    signals: list[ReadinessSignal]
    # The server's, fixed by the state and the flags.
    sentence: Sentence
    # Always the same (R16).
    label: Sentence


class Calendar(BaseModel):
    # The athlete's time zone, to write start times in. Null before the first sync.
    timezone: str | None
    # Today on the athlete's calendar. Null before the first sync.
    today: date | None
    # The last day of the daily series: the day of the last sync.
    series_last_day: date | None
    # Every week that shares a day with the period asked for, oldest first.
    weeks: list[CalendarWeek]
    # Every pair of which the session or the activity is on a day of the weeks, by the
    # session's day, start and id (step 2 of stage 4).
    matches: list[CalendarMatch]
    # The planned sessions of the weeks whose class is missed.
    missed: list[uuid.UUID]
    # The activities of the weeks that are unplanned.
    unplanned: list[uuid.UUID]
    # Null when the weeks do not hold the athlete's today, and before the first sync
    # (step 4 of stage 4).
    readiness: Readiness | None


@router.get("")
def get_calendar(
    request: Request,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Calendar:
    """What was planned and what was done in a period, by week and day, with what each week
    adds up to on either side.

    `from` and `to` are days on the athlete's calendar, both included. The
    answer is always whole weeks: a single day is answered with its week, a
    month with every week that shares a day with it. A week's planned side is
    its generated week as the newest plan that generated it stored it, the
    rule of GET /plan/weeks; a week no plan generated has none. Writes nothing.
    """
    try:
        return read_calendar(
            session,
            athlete,
            start,
            end,
            now=request.app.state.clock(),
            installed=request.app.state.methodologies,
        )
    except PeriodRefused as refused:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence) from None


class PeriodRefused(Exception):
    """A period the Calendar does not answer, with its fixed sentence."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


def read_calendar(
    session: Session,
    athlete: Athlete | None,
    start: date,
    end: date,
    *,
    now: datetime,
    installed: Mapping[str, LoadedMethodology],
) -> Calendar:
    """The athlete's period as `GET /calendar` answers it; the coach's tools read it too.

    Raises PeriodRefused, with its sentence, for a period that ends before it
    starts or is `MAX_PERIOD_DAYS` days or more from `start` to `end`.
    """
    if start > end:
        raise PeriodRefused(PERIOD_ENDS_BEFORE_IT_STARTS)
    if (end - start).days >= MAX_PERIOD_DAYS:
        raise PeriodRefused(PERIOD_TOO_LONG)
    if athlete is None:
        return Calendar(
            timezone=None,
            today=None,
            series_last_day=None,
            weeks=[],
            matches=[],
            missed=[],
            unplanned=[],
            readiness=None,
        )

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
    rows = session.execute(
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
            Activity.load_pace_source,
            Activity.load_hr_source,
            Activity.counts.label("counts"),
            Activity.dedup_group_id,
        ).where(*shown)
    ).all()
    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    recordings = [
        Recording(
            id=row.id,
            # The table takes only the four.
            sport=cast(Sport, row.sport),
            day=row.local_date,
            counts=row.counts,
            group=row.dedup_group_id,
        )
        for row in rows
    ]
    answers = answers_of(session, athlete.id, recordings)
    stored = [
        _stored(
            **row._asdict(),
            flags=[kind for kind in KINDS if kind in flagged[row.id]],
            check_in=_check_in(recording, answered=recording.id in answers, today=today),
        )
        for row, recording in zip(rows, recordings, strict=True)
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
    generated = {
        one.week.week_start: one
        for one in store.generated_weeks(session, athlete.id, first_day, weeks[-1].first_day)
    }

    events = events_by_day(session, athlete.id, first_day, last_day, today)
    matched = calendar_matching(
        session,
        athlete,
        first_day,
        last_day,
        today=today,
        titles={row.id: row.title for one in generated.values() for row in one.rows},
        names={one.card.id: one.card.name for one in stored},
    )
    return Calendar(
        timezone=athlete.timezone,
        today=today,
        series_last_day=series_last_day,
        weeks=[
            _week(
                week,
                events,
                stored,
                series,
                generated.get(week.first_day),
                installed,
                today,
            )
            for week in weeks
        ],
        matches=matched.matches,
        missed=matched.missed,
        unplanned=matched.unplanned,
        readiness=(
            readiness_on(session, athlete.id, today) if first_day <= today <= last_day else None
        ),
    )


def events_by_day(
    session: Session, athlete_id: uuid.UUID, first_day: date, last_day: date, today: date
) -> dict[date, list[CalendarEvent]]:
    """The athlete's events from `first_day` to `last_day` that are not set aside, by day,
    each day's by priority, A first, then name (step B2 of stage 5). A few columns, one
    query; a marker goal is no event and is not listed."""
    by_day: dict[date, list[CalendarEvent]] = defaultdict(list)
    for row in session.execute(
        select(Goal.id, Goal.name, Goal.priority, Goal.discipline, Goal.event_date, Goal.status)
        .where(
            Goal.athlete_id == athlete_id,
            Goal.type == EVENT,
            Goal.status != "set_aside",
            Goal.event_date.between(first_day, last_day),
        )
        .order_by(Goal.event_date, Goal.priority, Goal.name, Goal.id)
    ):
        day = cast(date, row.event_date)
        by_day[day].append(
            CalendarEvent(
                id=row.id,
                name=row.name,
                # The table takes only A, B and C, and the four disciplines.
                priority=cast(Priority, row.priority),
                discipline=cast(Discipline, row.discipline),
                # Not set aside, so in force or past, by the goals' one rule.
                state=cast(Literal["in_force", "past"], state_of(row.status, day, today=today)),
            )
        )
    return by_day


def wellness_between(
    session: Session, athlete_id: uuid.UUID, first_day: date, last_day: date
) -> Iterator[Wellness]:
    """The athlete's wellness days of a period, as the recovery signals read them: one query."""
    for row in session.execute(
        select(
            WellnessDay.local_date,
            WellnessDay.hrv,
            WellnessDay.resting_hr,
            WellnessDay.sleep_seconds,
        ).where(
            WellnessDay.athlete_id == athlete_id,
            WellnessDay.local_date.between(first_day, last_day),
        )
    ):
        yield Wellness(
            day=row.local_date,
            hrv=row.hrv,
            resting_hr=row.resting_hr,
            sleep_seconds=row.sleep_seconds,
        )


def readiness_on(session: Session, athlete_id: uuid.UUID, today: date) -> Readiness:
    """Readiness on `today`, from the athlete's wellness days it can read: one query."""
    found = readiness(wellness_between(session, athlete_id, first_day_needed(today), today), today)
    return Readiness(
        state=found.state,
        day=found.day,
        of_today=found.of_today,
        signals=[ReadinessSignal(signal=signal, state=state) for signal, state in found.signals],
        sentence=found.sentence,
        label=found.label,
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
    intervals_id: str | None,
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
    load_pace_source: Source | None,
    load_hr_source: Source | None,
    counts: bool,
    dedup_group_id: uuid.UUID | None,
    flags: list[FlagKind],
    check_in: Literal["asked", "given"] | None,
) -> _Stored:
    brought = load_brought(
        sport=sport,
        ours=load,
        model_version=model_version,
        intervals=intervals_load,
        pace_source=load_pace_source,
        hr_source=load_hr_source,
    )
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
            check_in=check_in,
        ),
    )


def _check_in(
    recording: Recording, *, answered: bool, today: date
) -> Literal["asked", "given"] | None:
    state = check_in_state(recording, answered=answered, today=today)
    return state if state == "asked" or state == "given" else None


def _when(day: date, today: date) -> When:
    if day == today:
        return "today"
    return "past" if day < today else "to_come"


def _week(
    week: Week,
    events: Mapping[date, list[CalendarEvent]],
    stored: list[_Stored],
    series: dict[date, Standing],
    generated: store.GeneratedWeek | None,
    installed: Mapping[str, LoadedMethodology],
    today: date,
) -> CalendarWeek:
    days = {day: [one for one in stored if one.day == day] for day in week.days}
    # The listed sessions, by day, then start, as the store reads them.
    rows = () if generated is None else generated.rows
    places = [] if generated is None else [one.where for one in generated.warnings]
    # The week's phase of the plan's file as installed, for a session's double day.
    phase = (
        None
        if generated is None
        # The table takes only the phases the planner names.
        else installed_phase(generated.plan, cast(PhaseName, generated.week.phase), installed)
    )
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
        planned=None if generated is None else _planned(generated, installed),
        days=[
            CalendarDay(
                day=day,
                when=_when(day, today),
                events=events.get(day, []),
                planned=[
                    plan_session(
                        row,
                        rows,
                        places,
                        phase,
                        # A generated week is of the newest plan of its week.
                        None
                        if generated is None
                        else edited_outside(
                            row, generated.outside.get(row.id), newest=True, today=today
                        ),
                    )
                    for row in rows
                    if row.local_date == day
                ],
                activities=_in_order([one.card for one in activities]),
            )
            for day, activities in days.items()
        ],
    )


def _planned(
    generated: store.GeneratedWeek, installed: Mapping[str, LoadedMethodology]
) -> WeekPlanned:
    """A generated week's sums, and its shares against its phase's target when they can be.

    The target is that of the week's phase in the methodology file the plan was
    made with, when that file is installed and has the same hash; otherwise the
    shares alone, with the reason (decision 5 of step 12).
    """
    # The sessions that stand: a skipped one is listed and adds nothing (step 11
    # of stage 3).
    rows = generated.standing
    # The seconds of the week's sessions in each zone, as each was stored.
    each = [zones_from_json(row.time_in_zones) for row in rows]
    summed = {zone: sum(one.seconds(zone) for one in each) for zone in ZONES}
    seconds = TimeInZones(low=summed["low"], moderate=summed["moderate"], high=summed["high"])
    plan = generated.plan
    loaded = installed.get(plan.methodology_id)
    intensity: PlannedIntensity | None
    if loaded is not None and loaded.sha256 == plan.methodology_hash:
        # The table takes only the phases the planner names.
        phase = cast(PhaseName, generated.week.phase)
        against = shares_against(seconds, loaded.phase(phase).intensity_distribution)
        intensity = (
            None
            if against is None
            else PlannedIntensity(
                zones=[
                    PlannedZone(
                        zone=one.zone,
                        seconds=one.seconds,
                        share=one.share,
                        target=one.target,
                        min=one.min,
                        max=one.max,
                        verdict=one.verdict,
                    )
                    for one in against
                ],
                no_target=None,
            )
        )
    else:
        case: NoTargetCase = "gone" if loaded is None else "changed"
        alone = shares_alone(seconds)
        intensity = (
            None
            if alone is None
            else PlannedIntensity(
                zones=[
                    PlannedZone(
                        zone=one.zone,
                        seconds=one.seconds,
                        share=one.share,
                        target=None,
                        min=None,
                        max=None,
                        verdict=None,
                    )
                    for one in alone
                ],
                no_target=NoTarget(case=case, sentence=NO_TARGET[case]),
            )
        )
    return WeekPlanned(
        sessions=len(rows),
        seconds=sum(row.seconds for row in rows),
        load=math.fsum(row.planned_load for row in rows),
        intensity=intensity,
        edited=generated.edited,
        warnings=stored_violations(generated.warnings),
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
