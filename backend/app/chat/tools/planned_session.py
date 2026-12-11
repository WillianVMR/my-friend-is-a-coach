"""The tool `get_planned_session`: one session as its page shows it (spec 15; step C1 of the
coach).

Read from the page's own read (`app.api.plan.read_planned_session`). A target
is put in the field of its unit, as the session stored it: watts against FTP,
beats per minute against LTHR, seconds per kilometre against threshold pace
and seconds per 100 m against CSS.
"""

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.api.plan import NO_SUCH_SESSION, NoSuchSession, SessionRepeat, SessionStep
from app.api.plan import read_planned_session as read_session
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import DoublePlace, by_unit, double_place, the_athlete


class SessionArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: uuid.UUID = Field(
        description="The id of a planned session, as `get_week` gives it."
    )


class Step(BaseModel):
    """A stretch at one target. The two ends are in the field of the anchor's unit, low
    end first for watts and beats per minute, the faster end (the smaller number) first
    for a pace; the other three fields are null."""

    # warmup, work, recovery or cooldown.
    kind: str
    seconds: int
    # ftp, lthr, threshold_pace or css: what the target is set against.
    anchor: str
    target_watts: list[int] | None
    target_bpm: list[int] | None
    target_s_per_km: list[int] | None
    target_s_per_100m: list[int] | None
    # The same ends as whole percentages of the anchor; null against CSS.
    percent_of_anchor: list[int] | None
    # The distance of a swim step measured by distance; else null.
    distance_m: int | None
    # The heart rate the step stays at or below, in beats per minute, worked out from the
    # LTHR of the session's sport in `made_with`; null for a step without a ceiling, or
    # when that LTHR was not confirmed.
    hr_ceiling_bpm: int | None
    # The same ceiling as beats below that LTHR, as the methodology says it; null for a
    # step without a ceiling.
    hr_ceiling_beats_below_lthr: int | None


class Repeat(BaseModel):
    """Steps done `times` over."""

    times: int
    steps: list[Step]


class MadeWith(BaseModel):
    """The thresholds the session's targets were worked out from; null for one there was
    none of."""

    ftp_watts: float | None
    lthr_bpm: float | None
    threshold_pace_s_per_km: float | None
    css_s_per_100m: float | None
    # The run's LTHR, which only a run's heart rate ceiling reads; `lthr_bpm` is the
    # bike's.
    run_lthr_bpm: float | None


class PlannedSessionResult(BaseModel):
    day: date
    # The Monday of its week.
    week_start: date
    # "HH:MM" on the athlete's own clock.
    start: str
    seconds: int
    title: str
    sport: str
    environment: str
    key: bool
    # The index of its template's level, from 0; null for a template without levels.
    level: int | None
    load: float
    # Why it is in its week.
    reason: str
    brick_kind: str | None
    brick_leg: int | None
    brick_legs: int | None
    # Its place among a double threshold day's two sessions; null for none.
    double: DoublePlace | None
    # engine (Generate made it), manual (the athlete changed it) or coach (you wrote it
    # and the athlete used your draft).
    origin: str
    locked: bool
    skipped: bool
    # You wrote it: it has no template and no level.
    written: bool
    # Why this session, as you wrote it; null unless written.
    purpose: str | None
    made_with: MadeWith
    # In the order they are done, a repeat once with how many times.
    steps: list[Step | Repeat]
    # Whether it is published to Intervals.icu.
    published: bool


def get_planned_session(context: ToolContext, arguments: SessionArguments) -> PlannedSessionResult:
    the_athlete(context)
    try:
        # The application's methodologies, so its double threshold day is the page's.
        detail = read_session(context.session, arguments.session_id, context.methodologies)
    except NoSuchSession:
        raise ToolRefusal(NO_SUCH_SESSION) from None
    snapshot = detail.snapshot
    return PlannedSessionResult(
        day=detail.day,
        week_start=detail.week_start,
        start=detail.start,
        seconds=detail.seconds,
        title=detail.title,
        sport=detail.sport,
        environment=detail.environment,
        key=detail.key,
        level=detail.level,
        load=detail.load,
        reason=detail.reason.sentence,
        brick_kind=None if detail.brick is None else detail.brick.kind,
        brick_leg=None if detail.brick is None else detail.brick.leg,
        brick_legs=None if detail.brick is None else detail.brick.legs,
        double=double_place(detail.double),
        origin=detail.origin,
        locked=detail.locked,
        skipped=detail.skipped,
        written=detail.written,
        purpose=detail.purpose,
        made_with=MadeWith(
            ftp_watts=snapshot.ftp,
            lthr_bpm=snapshot.lthr,
            threshold_pace_s_per_km=snapshot.threshold_pace,
            css_s_per_100m=snapshot.css,
            run_lthr_bpm=snapshot.run_lthr,
        ),
        steps=[_item(one) for one in detail.steps],
        published=detail.published,
    )


def _item(item: SessionStep | SessionRepeat) -> Step | Repeat:
    if isinstance(item, SessionRepeat):
        return Repeat(times=item.count, steps=[_step(one) for one in item.steps])
    return _step(item)


def _step(step: SessionStep) -> Step:
    return Step.model_validate(
        {
            "kind": step.kind,
            "seconds": step.seconds,
            "anchor": step.anchor,
            **by_unit(step.anchor, list(step.target), "target"),
            "percent_of_anchor": None if step.percent is None else list(step.percent),
            "distance_m": step.metres,
            "hr_ceiling_bpm": None if step.hr_ceiling is None else step.hr_ceiling.beats,
            "hr_ceiling_beats_below_lthr": None
            if step.hr_ceiling is None
            else step.hr_ceiling.below_lthr,
        }
    )


GET_PLANNED_SESSION = Tool(
    name="get_planned_session",
    description=(
        "One planned session as its page shows it: its day, start, length, title, sport,"
        " whether it is a key session and its level, its planned load, why it is in its week,"
        " whether it is a leg of a brick, its place in a double threshold day (`double`, null"
        " for none), whether it is locked, skipped or published, the"
        " thresholds its targets were worked out from, and its steps in order, each with its"
        " length and its target (in the field of its unit: watts, beats per minute, seconds"
        " per kilometre or seconds per 100 m), that target as percentages of the threshold,"
        " and the heart rate a work step stays at or below when its template sets one. Call"
        " it when the athlete asks what a session holds or why it is as it is. The argument"
        " `session_id` is a planned session's id from `get_week`."
    ),
    arguments=SessionArguments,
    label="Reading a planned session",
    run=get_planned_session,
)
