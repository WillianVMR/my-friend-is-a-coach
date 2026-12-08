"""The plan: what Generate would make now, generating it, the weeks generated and one planned
session (spec 4.2, 16).

What Generate reads, makes and stores is `app.planner.store`'s; here it
becomes answers. Every number is one the planner stored or one a sum of
stored numbers gives, so the frontend formats and computes nothing
(decisions D1 and D2). The reads write nothing.

The athlete decided on 2026-12-04 the points said to be decided here; a point
marked "a ruling" is the planner's of step 11 of stage 2, not the athlete's,
unless it says step 12. A planned session as a list shows it is
`app.api.planned`'s, which the Calendar reads too.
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
from app.api.planned import PlanSession, plan_session, session_fields
from app.athlete import thresholds as stored_thresholds
from app.athlete.bricks import BrickKind
from app.athlete.inputs import Refused, the_athlete
from app.athlete.week import week_of, weeks_touching
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.models import Plan as PlanRow
from app.db.models import PlannedSession as PlannedSessionRow
from app.db.models import PlanPhase as PlanPhaseRow
from app.db.models import PlanWeek as PlanWeekRow
from app.db.session import get_session
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PhaseName, Sport
from app.planner import bricks, store
from app.planner.model import Anchor, Item, PlannedRepeat, PlannedStep, StepKind
from app.planner.outline import SetBy, WeekKind
from app.planner.plan import empty_phase_text
from app.planner.ready import MISSING, MissingCase
from app.planner.stored import bricks_planned, sports_planned
from app.planner.week import LimitedBy, limited_by_sentence
from app.publishing.text import percents, workout_text

router = APIRouter(prefix="/api/v1", tags=["plan"], dependencies=[Depends(require_session)])

# The fixed sentence for a planned session that is not found. For a session
# whose week was generated again since, the athlete decided it on 2026-12-04;
# the same sentence for an id no row has, and before there is an athlete, is a
# ruling of step 12.
NO_SUCH_SESSION = "There is no such planned session"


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

    # The bike's FTP and LTHR, null in a plan without the bike; the run's
    # threshold pace in seconds per kilometre and the swim's CSS in seconds per
    # 100 m, each null unless the plan's snapshot holds it.
    ftp: float | None
    lthr: float | None
    threshold_pace: float | None
    css: float | None
    reference_load: float
    fitness: float
    series_last_day: date | None
    # On some day of the plan's generated week, a threshold the plan is made
    # with, as the thresholds stand now, is not the one the plan was made with:
    # the bike's FTP and LTHR when the bike is planned, the run's threshold pace
    # when the run is, the swim's CSS when the swim is.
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
    """What stopped the easy training from being longer, with its fixed sentence, said of
    the plan's sports."""

    case: LimitedBy
    sentence: str


class SportShare(BaseModel):
    """What one of the plan's sports adds up to in a generated week."""

    sport: Sport
    # The sum of its sessions' seconds and of their planned loads, of those that stand.
    seconds: int
    load: float
    # Its seconds over the week's, a fraction; 0.0 when the week has no seconds.
    share: float


class LeftOut(BaseModel):
    """A brick asked of a week that the week does not hold, with its fixed sentence."""

    day: date
    kind: BrickKind
    sentence: str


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
    # The sum of its sessions' planned loads, and of their seconds, of those that
    # stand: a skipped session adds nothing (step 11 of stage 3).
    load: float
    seconds: int
    # Each of the plan's sports in the order bike, run, swim, one with no session
    # in the week with zeros (decided by the athlete on 2026-12-07, step 10 of
    # stage 3).
    by_sport: list[SportShare]
    limited_by: WeekLimitedBy
    above_target: bool
    # The listed sessions by day, then start, a skipped one marked and no deleted one.
    sessions: list[PlanSession]
    # The bricks asked of the week that it does not hold, by day; empty when
    # none was left out. Worked out when read (the brick step of stage 3).
    left_out: list[LeftOut]


class PlanWeeks(BaseModel):
    # Oldest first; a week nobody generated is not listed.
    weeks: list[PlannedWeek]


class SessionStep(BaseModel):
    """A stretch of a planned session at one target."""

    kind: StepKind
    seconds: int
    anchor: Anchor
    # The numbers stored when the session was planned, whole as `resolve` gives
    # them (`app.planner.targets`, a half going up): watts against FTP and beats
    # per minute against LTHR, low end first; seconds per kilometre against
    # threshold pace and seconds per 100 m against CSS, the faster end (the
    # smaller number) first.
    target: tuple[int, int]
    # The same ends as whole percentages of the anchor, rounded as the workout
    # text rounds them (`app.publishing.text.percents`); against threshold pace
    # of threshold speed. Null against CSS, whose range is an offset in seconds
    # per 100 m and no percentage.
    percent: tuple[int, int] | None
    # The distance of a swim step measured by distance, in metres; else null.
    metres: int | None


class SessionRepeat(BaseModel):
    """Steps done `count` times over."""

    count: int
    steps: list[SessionStep]


class SessionSnapshot(BaseModel):
    """The thresholds a session's targets were worked out from; null for one there was none of."""

    ftp: float | None
    lthr: float | None
    # Seconds per kilometre and seconds per 100 m.
    threshold_pace: float | None
    css: float | None


class PlannedSessionDetail(PlanSession):
    """One planned session, as its own page shows it."""

    # The Monday of its week.
    week_start: date
    snapshot: SessionSnapshot
    # In the order they are done, a repeat once with its count.
    steps: list[SessionStep | SessionRepeat]
    # Intervals.icu's plain-text workout (spec 14.3), null for a session whose
    # steps have both target kinds, which the text refuses.
    text: str | None
    # Whether the session is published to Intervals.icu: it holds the id of an
    # event there (spec 14.2).
    published: bool
    # When it was last sent; null when it is not published.
    published_at: datetime | None
    # The length in seconds Intervals.icu answered for its event, or null.
    remote_seconds: int | None
    # Whether that length is the session's own `seconds`; null when the session
    # is not published or Intervals.icu gave no length. The verdict is the
    # server's (decided by the athlete on 2026-12-04, step 13 of stage 2).
    length_agrees: bool | None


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
            planned_week(one)
            for one in store.generated_weeks(
                session, athlete.id, weeks[0].first_day, weeks[-1].first_day
            )
        ]
    )


@router.get("/plan/sessions/{session_id}", responses={404: {"description": NO_SUCH_SESSION}})
def get_planned_session(
    session_id: uuid.UUID,
    session: Session = Depends(get_session),  # noqa: B008
) -> PlannedSessionDetail:
    """One planned session with its steps, their targets and its workout text. Writes nothing.

    Reads the stored columns alone. A session is found only in the newest plan
    of its week: one of a week generated again since is not (decision 9 of
    step 12), like an id no row has (a ruling of step 12). What was published
    of it is what the publisher stored (`app.publishing.publish`).
    """
    try:
        return read_planned_session(session, session_id)
    except NoSuchSession:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_SESSION) from None


class NoSuchSession(Exception):
    """The planned session is not found: `NO_SUCH_SESSION`."""

    sentence = NO_SUCH_SESSION


def read_planned_session(session: Session, session_id: uuid.UUID) -> PlannedSessionDetail:
    """One planned session as `GET /plan/sessions/{id}` answers it; the coach's tools read
    it too. Raises NoSuchSession when it is not found."""
    athlete = the_athlete(session)
    if athlete is None:
        raise NoSuchSession
    found = session.execute(
        select(PlannedSessionRow, PlanRow)
        .join(PlanWeekRow, PlanWeekRow.id == PlannedSessionRow.plan_week_id)
        .join(PlanRow, PlanRow.id == PlanWeekRow.plan_id)
        .where(PlannedSessionRow.id == session_id, PlanRow.athlete_id == athlete.id)
    ).first()
    if found is None:
        raise NoSuchSession
    row, plan = found
    newest = store.newest_plan_of_week(session, athlete.id, plan.week_start)
    if newest is None or newest.id != plan.id:
        raise NoSuchSession
    # A deleted session is shown nowhere: not found, like an id no row has; a
    # skipped one is answered (step 11 of stage 3).
    if not row.listed:
        raise NoSuchSession
    # The other listed legs of its day, which say the kind of its brick.
    day_legs = (
        ()
        if row.brick_leg is None
        else tuple(
            session.scalars(
                select(PlannedSessionRow).where(
                    PlannedSessionRow.plan_week_id == row.plan_week_id,
                    PlannedSessionRow.local_date == row.local_date,
                    PlannedSessionRow.brick_leg.is_not(None),
                    PlannedSessionRow.listed,
                )
            )
        )
    )
    (value,) = store.session_values([row])
    try:
        text: str | None = workout_text(value)
    except ValueError:
        # A ruling of step 12: the methodology loader now refuses a template
        # whose steps have both target kinds (spec R46), but a session stored
        # before it did could still have one.
        text = None
    published = row.remote_event_id is not None
    return PlannedSessionDetail.model_validate(
        {
            **session_fields(row, day_legs),
            "week_start": plan.week_start,
            "snapshot": SessionSnapshot(
                ftp=value.snapshot.ftp,
                lthr=value.snapshot.lthr,
                threshold_pace=value.snapshot.threshold_pace,
                css=value.snapshot.css,
            ),
            "steps": [_session_item(item) for item in value.steps],
            "text": text,
            "published": published,
            "published_at": row.published_at,
            "remote_seconds": row.remote_seconds,
            "length_agrees": None
            if not published or row.remote_seconds is None
            else row.remote_seconds == row.seconds,
        }
    )


# --- GET /plan ----------------------------------------------------------------------------


def read_plan(
    session: Session,
    athlete: Athlete | None,
    installed: Mapping[str, LoadedMethodology],
    now: datetime,
) -> Plan:
    """What `GET /plan` answers (`_plan`), for the coach's tools."""
    return _plan(session, athlete, installed, now)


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
    a threshold in force by what is confirmed now is not the one in the plan's
    snapshot; one that appears where the snapshot had none, or the reverse,
    counts. Nothing changes the week by itself. The thresholds compared are
    those the plan is made with, by its sports (`_MADE_WITH`, decided by the
    athlete on 2026-12-07, step 10 of stage 3): another sport's are not read.
    """
    snapshot = copy["snapshot"]
    days = week_of(plan.week_start).days
    changed = False
    for sport in sports_planned(copy):
        held = stored_thresholds.confirmed(session, plan.athlete_id, sport)
        for kind in _MADE_WITH[sport]:
            for day in days:
                one = stored_thresholds.in_force(held.get(kind, []), day)
                # A threshold pace or a CSS is in the snapshot only when held.
                if (None if one is None else one.value) != snapshot.get(kind):
                    changed = True
    series_last_day = copy["series_last_day"]
    return MadeFrom(
        ftp=snapshot["ftp"],
        lthr=snapshot["lthr"],
        threshold_pace=snapshot.get("threshold_pace"),
        css=snapshot.get("css"),
        reference_load=copy["reference_load"],
        fitness=copy["fitness"],
        series_last_day=None if series_last_day is None else date.fromisoformat(series_last_day),
        thresholds_changed=changed,
    )


# The thresholds a plan is made with, by its sports: what `store` reads into a
# plan's snapshot for each sport planned (`store._snapshot`). The run's heart
# rates are not among them: no plan reads them.
_MADE_WITH: dict[Sport, tuple[stored_thresholds.Kind, ...]] = {
    "bike": ("ftp", "lthr"),
    "run": ("threshold_pace",),
    "swim": ("css",),
}


# --- GET /plan/weeks ----------------------------------------------------------------------


def planned_week(generated: store.GeneratedWeek) -> PlannedWeek:
    """A generated week as `GET /plan/weeks` answers it; the answer of an applied change
    (`app.api.commands`) is built by it too, so the two cannot differ."""
    week = generated.week
    # The listed sessions are shown, a skipped one marked; only those that
    # stand add up (step 11 of stage 3).
    rows = generated.rows
    standing = generated.standing
    sports = sports_planned(generated.plan.parameters)
    seconds = sum(row.seconds for row in standing)
    return PlannedWeek(
        week_start=week.week_start,
        week_end=week_of(week.week_start).last_day,
        made_on=date.fromisoformat(generated.plan.parameters["today"]),
        phase=cast(PhaseName, week.phase),
        kind=cast(WeekKind, week.kind),
        planned_days=week.planned_days,
        target_load=week.target_load,
        load=math.fsum(row.planned_load for row in standing),
        seconds=seconds,
        by_sport=[_sport_share(sport, standing, seconds) for sport in sports],
        # The generated week of a plan always says what limited it.
        limited_by=_limited_by(cast(LimitedBy, week.limited_by), sports),
        above_target=bool(week.above_target),
        sessions=[plan_session(row, rows) for row in rows],
        left_out=_left_out(generated),
    )


def _left_out(generated: store.GeneratedWeek) -> list[LeftOut]:
    """The bricks the plan's copy asks of the week that its stored sessions do not hold, by
    the planner's own rule (`app.planner.bricks.left_out`), each with its fixed sentence.

    A week that was edited says none: once a session was changed by hand, skipped
    or deleted, the week is the athlete's (step 11 of stage 3).
    """
    copy = generated.plan.parameters
    asked = bricks_planned(copy)
    if not asked or generated.edited:
        return []
    found = bricks.left_out(
        asked,
        week_of(generated.week.week_start),
        generated.week.planned_days,
        copy["preferences"]["rest_day"],
        sports_planned(copy),
        store.session_values(generated.rows),
    )
    return [LeftOut(day=day, kind=kind, sentence=bricks.LEFT_OUT) for day, kind in found]


def _sport_share(
    sport: Sport, rows: tuple[PlannedSessionRow, ...], week_seconds: int
) -> SportShare:
    """What the sessions of `sport` add up to in a week of `week_seconds` seconds."""
    own = [row for row in rows if row.sport == sport]
    seconds = sum(row.seconds for row in own)
    return SportShare(
        sport=sport,
        seconds=seconds,
        load=math.fsum(row.planned_load for row in own),
        share=0.0 if week_seconds == 0 else seconds / week_seconds,
    )


def _limited_by(case: LimitedBy, sports: tuple[Sport, ...]) -> WeekLimitedBy:
    # A plan of the bike alone says `LIMITED_BY`'s sentence, as before.
    return WeekLimitedBy(case=case, sentence=limited_by_sentence(case, sports))


# --- GET /plan/sessions/{id} --------------------------------------------------------------


def _session_step(step: PlannedStep) -> SessionStep:
    """A step as the page shows it, against any anchor."""
    return SessionStep(
        kind=step.kind,
        seconds=step.seconds,
        anchor=step.anchor,
        target=step.resolved,
        # `percents` refuses a step against CSS, which has no percentage.
        percent=None if step.anchor == "css" else percents(step),
        metres=step.metres,
    )


def _session_item(item: Item) -> SessionStep | SessionRepeat:
    if isinstance(item, PlannedRepeat):
        return SessionRepeat(count=item.count, steps=[_session_step(one) for one in item.steps])
    return _session_step(item)
