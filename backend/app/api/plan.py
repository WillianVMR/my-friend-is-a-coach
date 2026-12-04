"""The plan: what Generate would make now, generating it, and the weeks generated (spec 4.2, 16).

What Generate reads, makes and stores is `app.planner.store`'s; here it
becomes answers. Every number is one the planner stored or one a sum of
stored numbers gives, so the frontend formats and computes nothing
(decisions D1 and D2). The reads write nothing.

The athlete decided on 2026-12-04 the points said to be decided here; a point
marked "a ruling" is the planner's of step 11 of stage 2, not the athlete's.
"""

import math
import uuid
from collections.abc import Mapping
from datetime import date, datetime
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.calendar import MAX_PERIOD_DAYS, PERIOD_ENDS_BEFORE_IT_STARTS, PERIOD_TOO_LONG
from app.athlete import thresholds as stored_thresholds
from app.athlete.availability import clock_text
from app.athlete.inputs import Refused, the_athlete
from app.athlete.week import week_of, weeks_touching
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.models import Plan as PlanRow
from app.db.models import PlanPhase as PlanPhaseRow
from app.db.models import PlanWeek as PlanWeekRow
from app.db.session import get_session
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import Environment, PhaseName, Sport
from app.planner import store
from app.planner.model import REASONS, Reason
from app.planner.outline import SetBy, WeekKind
from app.planner.plan import empty_phase_text
from app.planner.ready import MISSING, MissingCase
from app.planner.week import LIMITED_BY, LimitedBy

router = APIRouter(prefix="/api/v1", tags=["plan"], dependencies=[Depends(require_session)])


class NextWeek(BaseModel):
    """The week Generate would make now."""

    week_start: date
    week_end: date
    # It already has a generated week: Generate would replace it.
    planned: bool


class Missing(BaseModel):
    """What still stands in the way of Generate, with its fixed sentence."""

    case: MissingCase
    sentence: str


class PlanMethodology(BaseModel):
    """The methodology file a plan was made with."""

    id: str
    # Null when the file is no longer installed.
    name: str | None
    installed: bool
    # The installed file's SHA-256 is not the one the plan was made with.
    changed: bool


class PlanEvent(BaseModel):
    """The A event the plan's outline counts back from."""

    name: str
    day: date


class PlanPhase(BaseModel):
    name: PhaseName
    # Both included.
    first_day: date
    last_day: date
    # The fixed sentence of a phase in which no week can be built; else null.
    no_week: str | None


class PlanWeek(BaseModel):
    """A week of the plan's outline."""

    week_start: date
    week_end: date
    phase: PhaseName
    kind: WeekKind
    planned_days: int
    target_load: float
    set_by: SetBy
    # The week this plan generated: its first.
    generated: bool


class MadeFrom(BaseModel):
    """What the plan was made from, as its copy of the inputs holds it."""

    ftp: float
    lthr: float | None
    reference_load: float
    fitness: float
    series_last_day: date | None
    # On some day of the plan's generated week, the FTP or the LTHR that holds,
    # as the thresholds stand now, is not the one the plan was made with.
    thresholds_changed: bool


class StoredPlan(BaseModel):
    """The athlete's newest plan."""

    # The athlete's day it was made.
    made_on: date
    # The Monday of the week it generated.
    week_start: date
    # Its week is the one Generate would make now, so generating again
    # replaces it; false once that week has begun.
    is_next: bool
    methodology: PlanMethodology
    event: PlanEvent | None
    # In order of their first day.
    phases: list[PlanPhase]
    # Oldest first; the first is the week generated.
    weeks: list[PlanWeek]
    made_from: MadeFrom


class Plan(BaseModel):
    # False before the first sync made an athlete; all below is then null or empty.
    athlete: bool
    # On the athlete's calendar.
    today: date | None
    next: NextWeek | None
    # In the order the planner checks them.
    missing: list[Missing]
    # Null while no plan has been generated.
    plan: StoredPlan | None


class GenerateSent(BaseModel):
    # The Monday of the week meant: `next.week_start` of GET /plan. Generate makes
    # that week or refuses (a ruling of step 11).
    week_start: date
    # Replace the week when it is already planned and has not begun.
    replace: bool = False


class WeekLimitedBy(BaseModel):
    """What stopped the easy riding from being longer, with its fixed sentence."""

    case: LimitedBy
    sentence: str


class SessionReason(BaseModel):
    """Why a session is in its week, with its fixed sentence."""

    case: Reason
    sentence: str


class PlanSession(BaseModel):
    """One planned session of a generated week. Its steps are not sent yet."""

    id: uuid.UUID
    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    seconds: int
    title: str
    sport: Sport
    environment: Environment
    key: bool
    # The index of its template's level from 0; null for a template without levels.
    level: int | None
    load: float
    reason: SessionReason


class PlannedWeek(BaseModel):
    """A generated week, as the newest plan that generated it stored it."""

    week_start: date
    week_end: date
    # The athlete's day that plan was made.
    made_on: date
    phase: PhaseName
    kind: WeekKind
    planned_days: int
    target_load: float
    # The sum of its sessions' planned loads, and of their seconds.
    load: float
    seconds: int
    limited_by: WeekLimitedBy
    above_target: bool
    # By day, then start.
    sessions: list[PlanSession]


class PlanWeeks(BaseModel):
    # Oldest first; a week nobody generated is not listed.
    weeks: list[PlannedWeek]


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet, the week named is not the one Generate makes now,"
            " something is missing, the week cannot be planned, it is planned and has"
            " begun, or it is already planned and replace was not asked; the sentence"
            " says which"
        )
    },
}


@router.get("/plan")
def get_plan(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
) -> Plan:
    """What Generate would make now, what stands in its way, and the newest plan. Writes nothing."""
    return _plan(
        session, the_athlete(session), request.app.state.methodologies, request.app.state.clock()
    )


@router.post("/plan/generate", responses=_REFUSALS)
def generate_plan(said: GenerateSent, request: Request) -> Plan:
    """Generate the week from `week_start` and store its plan. Answers what GET /plan
    would answer afterwards.

    The request names the week it means, and the week is made or refused (a
    ruling of step 11): a week that is not the one Generate makes now is
    refused (`store.NOT_THE_WEEK`), and so is a week planned that has begun,
    whatever `replace` says (`store.ALREADY_BEGUN`). The same request means the
    same week before and after it was carried out, and the same plan twice
    writes nothing (decided), so this is safe to send twice.
    """
    installed = request.app.state.methodologies
    now = request.app.state.clock()
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = the_athlete(session)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                store.generate(
                    session,
                    athlete,
                    installed,
                    now,
                    week_start=said.week_start,
                    replace=said.replace,
                )
            except Refused as refused:
                # A refusal's sentence goes without its last full stop: the
                # frontend adds it.
                raise HTTPException(
                    status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")
                ) from None
        return _plan(session, athlete, installed, now)


@router.get("/plan/weeks")
def get_plan_weeks(
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
    session: Session = Depends(get_session),  # noqa: B008
) -> PlanWeeks:
    """The generated weeks of a period, oldest first, each from the newest plan that
    generated it (decided). Writes nothing.

    `from` and `to` are days on the athlete's calendar, both included, taken as
    the Calendar takes them: a period that ends before it starts is refused,
    and so is one of `MAX_PERIOD_DAYS` days or more from `from` to `to`, each
    with the Calendar's sentence; the period is widened to whole weeks.
    """
    if start > end:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, PERIOD_ENDS_BEFORE_IT_STARTS)
    if (end - start).days >= MAX_PERIOD_DAYS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, PERIOD_TOO_LONG)
    athlete = the_athlete(session)
    if athlete is None:
        return PlanWeeks(weeks=[])
    weeks = weeks_touching(start, end)
    return PlanWeeks(
        weeks=[
            _planned_week(one)
            for one in store.generated_weeks(
                session, athlete.id, weeks[0].first_day, weeks[-1].first_day
            )
        ]
    )


# --- GET /plan ----------------------------------------------------------------------------


def _plan(
    session: Session,
    athlete: Athlete | None,
    installed: Mapping[str, LoadedMethodology],
    now: datetime,
) -> Plan:
    if athlete is None:
        return Plan(athlete=False, today=None, next=None, missing=[], plan=None)
    reading = store.what_generate_reads(session, athlete, installed, now)
    newest = store.newest_plan(session, athlete.id)
    return Plan(
        athlete=True,
        today=reading.today,
        next=NextWeek(
            week_start=reading.week.first_day,
            week_end=reading.week.last_day,
            planned=reading.planned,
        ),
        missing=[Missing(case=case, sentence=MISSING[case]) for case in reading.missing],
        plan=None
        if newest is None
        else _stored_plan(session, newest, installed, next_monday=reading.week.first_day),
    )


def _stored_plan(
    session: Session,
    plan: PlanRow,
    installed: Mapping[str, LoadedMethodology],
    *,
    next_monday: date,
) -> StoredPlan:
    copy = plan.parameters
    event = copy["event"]
    loaded = installed.get(plan.methodology_id)
    phases = session.scalars(
        select(PlanPhaseRow).where(PlanPhaseRow.plan_id == plan.id).order_by(PlanPhaseRow.first_day)
    )
    weeks = session.scalars(
        select(PlanWeekRow).where(PlanWeekRow.plan_id == plan.id).order_by(PlanWeekRow.week_start)
    )
    return StoredPlan(
        made_on=date.fromisoformat(copy["today"]),
        week_start=plan.week_start,
        is_next=plan.week_start == next_monday,
        methodology=PlanMethodology(
            id=plan.methodology_id,
            name=None if loaded is None else loaded.methodology.name,
            installed=loaded is not None,
            # A ruling: a file no longer installed is not a changed one; that it
            # is gone is said by `installed`.
            changed=loaded is not None and loaded.sha256 != plan.methodology_hash,
        ),
        event=None
        if event is None
        else PlanEvent(name=event["name"], day=date.fromisoformat(event["day"])),
        phases=[
            PlanPhase(
                # The table takes only the phases the planner names.
                name=cast(PhaseName, one.name),
                first_day=one.first_day,
                last_day=one.last_day,
                no_week=None
                if one.no_week_case is None
                else empty_phase_text(one.no_week_case, one.no_week_broken or []),
            )
            for one in phases
        ],
        weeks=[
            PlanWeek(
                week_start=one.week_start,
                week_end=week_of(one.week_start).last_day,
                # The table takes only the planner's names.
                phase=cast(PhaseName, one.phase),
                kind=cast(WeekKind, one.kind),
                planned_days=one.planned_days,
                target_load=one.target_load,
                set_by=cast(SetBy, one.set_by),
                generated=one.week_start == plan.week_start,
            )
            for one in weeks
        ],
        made_from=_made_from(session, plan, copy),
    )


def _made_from(session: Session, plan: PlanRow, copy: Mapping[str, Any]) -> MadeFrom:
    """What the plan was made from, and whether its thresholds have changed since.

    Decided (spec 12.1): a value confirmed later leaves the week's targets as
    they were, and Planning says so. A ruling of step 11: the thresholds
    changed when, on any day of the plan's generated week, Monday to Sunday,
    the FTP or the LTHR in force by what is confirmed now is not the one in the
    plan's snapshot; one that appears where the snapshot had none, or the
    reverse, counts. Nothing changes the week by itself.
    """
    snapshot = copy["snapshot"]
    held = stored_thresholds.confirmed(session, plan.athlete_id)
    now_held = [
        (kind, stored_thresholds.in_force(held.get(kind, []), day))
        for day in week_of(plan.week_start).days
        for kind in ("ftp", "lthr")
    ]
    series_last_day = copy["series_last_day"]
    return MadeFrom(
        ftp=snapshot["ftp"],
        lthr=snapshot["lthr"],
        reference_load=copy["reference_load"],
        fitness=copy["fitness"],
        series_last_day=None if series_last_day is None else date.fromisoformat(series_last_day),
        thresholds_changed=any(
            (None if one is None else one.value) != snapshot[kind] for kind, one in now_held
        ),
    )


# --- GET /plan/weeks ----------------------------------------------------------------------


def _planned_week(generated: store.GeneratedWeek) -> PlannedWeek:
    week = generated.week
    rows = generated.rows
    return PlannedWeek(
        week_start=week.week_start,
        week_end=week_of(week.week_start).last_day,
        made_on=date.fromisoformat(generated.plan.parameters["today"]),
        phase=cast(PhaseName, week.phase),
        kind=cast(WeekKind, week.kind),
        planned_days=week.planned_days,
        target_load=week.target_load,
        load=math.fsum(row.planned_load for row in rows),
        seconds=sum(row.seconds for row in rows),
        # The generated week of a plan always says what limited it.
        limited_by=_limited_by(cast(LimitedBy, week.limited_by)),
        above_target=bool(week.above_target),
        sessions=[
            PlanSession(
                id=row.id,
                day=row.local_date,
                start=clock_text(row.start_time),
                seconds=row.seconds,
                title=row.title,
                sport=cast(Sport, row.sport),
                environment=cast(Environment, row.environment),
                key=row.is_key,
                level=row.level,
                load=row.planned_load,
                reason=SessionReason(
                    case=cast(Reason, row.reason), sentence=REASONS[cast(Reason, row.reason)]
                ),
            )
            for row in rows
        ],
    )


def _limited_by(case: LimitedBy) -> WeekLimitedBy:
    return WeekLimitedBy(case=case, sentence=LIMITED_BY[case])
