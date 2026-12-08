"""The tool `get_plan`: the newest plan's outline (spec 15; step C1 of the coach).

Read from Planning's own read (`app.api.plan.read_plan`): the week Generate
would make now, what stands in its way, and the newest plan, with its phases,
its weeks and what it was made from.
"""

from datetime import date

from pydantic import BaseModel

from app.api.plan import StoredPlan, read_plan
from app.chat.tool import Tool, ToolContext
from app.chat.tools.common import NoArguments, the_athlete


class NextWeek(BaseModel):
    """The week Generate would make now."""

    week_start: date
    week_end: date
    # It already has a generated week: Generate would replace it.
    planned: bool


class Phase(BaseModel):
    # base, build, peak or taper.
    name: str
    first_day: date
    last_day: date
    # Why no week can be built in it; null when weeks can be.
    no_week: str | None


class OutlineWeek(BaseModel):
    week_start: date
    week_end: date
    phase: str
    # The kind of week: build, recovery, peak or taper.
    kind: str
    planned_days: int
    target_load: float
    # What set the target load.
    set_by: str
    # The week this plan generated: its first.
    generated: bool


class MadeFrom(BaseModel):
    """What the plan was made from, as its copy of the inputs holds it."""

    ftp_watts: float | None
    lthr_bpm: float | None
    threshold_pace_s_per_km: float | None
    css_s_per_100m: float | None
    reference_load: float
    fitness: float
    series_last_day: date | None
    # A threshold the plan is made with, as the thresholds stand now, is not the
    # one the plan was made with on some day of its generated week.
    thresholds_changed: bool


class PlanOutline(BaseModel):
    # The athlete's day it was made.
    made_on: date
    # The Monday of the week it generated.
    week_start: date
    # Its week is the one Generate would make now.
    is_next: bool
    # Null when the file is no longer installed.
    methodology_name: str | None
    methodology_installed: bool
    # The installed file is not the one the plan was made with.
    methodology_changed: bool
    # The event the outline counts back from; both null for a base.
    event_name: str | None
    event_day: date | None
    phases: list[Phase]
    # Oldest first; the first is the week generated.
    weeks: list[OutlineWeek]
    made_from: MadeFrom


class PlanResult(BaseModel):
    today: date | None
    next_week: NextWeek | None
    # What still stands in the way of Generate, each a fixed sentence.
    missing: list[str]
    # Null while no plan has been generated.
    plan: PlanOutline | None


def get_plan(context: ToolContext, arguments: NoArguments) -> PlanResult:
    athlete = the_athlete(context)
    plan = read_plan(context.session, athlete, context.methodologies, context.now)
    return PlanResult(
        today=plan.today,
        next_week=None
        if plan.next is None
        else NextWeek(
            week_start=plan.next.week_start,
            week_end=plan.next.week_end,
            planned=plan.next.planned,
        ),
        missing=[one.sentence for one in plan.missing],
        plan=None if plan.plan is None else _outline(plan.plan),
    )


def _outline(plan: StoredPlan) -> PlanOutline:
    made_from = plan.made_from
    return PlanOutline(
        made_on=plan.made_on,
        week_start=plan.week_start,
        is_next=plan.is_next,
        methodology_name=plan.methodology.name,
        methodology_installed=plan.methodology.installed,
        methodology_changed=plan.methodology.changed,
        event_name=None if plan.event is None else plan.event.name,
        event_day=None if plan.event is None else plan.event.day,
        phases=[
            Phase(
                name=one.name, first_day=one.first_day, last_day=one.last_day, no_week=one.no_week
            )
            for one in plan.phases
        ],
        weeks=[
            OutlineWeek(
                week_start=one.week_start,
                week_end=one.week_end,
                phase=one.phase,
                kind=one.kind,
                planned_days=one.planned_days,
                target_load=one.target_load,
                set_by=one.set_by,
                generated=one.generated,
            )
            for one in plan.weeks
        ],
        made_from=MadeFrom(
            ftp_watts=made_from.ftp,
            lthr_bpm=made_from.lthr,
            threshold_pace_s_per_km=made_from.threshold_pace,
            css_s_per_100m=made_from.css,
            reference_load=made_from.reference_load,
            fitness=made_from.fitness,
            series_last_day=made_from.series_last_day,
            thresholds_changed=made_from.thresholds_changed,
        ),
    )


GET_PLAN = Tool(
    name="get_plan",
    description=(
        "The newest plan's outline: its phases with their days, each week's phase, kind,"
        " planned days and target load, the event it counts back from, the methodology it was"
        " made with, and what it was made from (the thresholds, the reference load and"
        " fitness, and whether a threshold has changed since). Also the week Generate would"
        " make now and what still stands in its way. Call it when the athlete asks about the"
        " plan, its phases or a week's target load. Takes no arguments."
    ),
    arguments=NoArguments,
    label="Reading your plan",
    run=get_plan,
)
