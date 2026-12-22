"""The tool `get_planned_session`: one session as its page shows it (spec 15; step C1 of the
coach).

Read from the page's own read (`app.api.plan.read_planned_session`). A target
is put in the field of its unit, as the session stored it: watts against FTP,
beats per minute against LTHR, seconds per kilometre against threshold pace
and seconds per 100 m against CSS.

Since step 10 of stage 4 it reads the page with the clock, as the route does, and
copies what was done against the session (spec 13.1): the activity paired with it, its
ratios and class, and for a key session the work measured against its targets and the
heart rate ceiling's check, or the fixed sentence of why not; or that it is missed. The
measured work's `rest`, the seconds neither in, below nor above the range, is renamed
`missing_seconds`, and every count of seconds says so in its name. Nothing is worked
out.
"""

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.adaptation.measured import CeilingUncheckedCase, Channel, WorkUnmeasuredCase
from app.api.matched import SessionDone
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


class Work(BaseModel):
    """A key session's work measured on the activity's recording: its planned work time and
    how much of it was in, below or above its target range."""

    # power, pace or heart_rate: what was read.
    channel: Channel
    # The planned work time, a repeat as many times as its count.
    seconds: int
    # Of them, the seconds found on the recording.
    found_seconds: int
    in_range_seconds: int
    # Less effort than the range: lower power or heart rate, a slower pace.
    below_seconds: int
    above_seconds: int
    # Work not done, or with no reading.
    missing_seconds: int
    # in_range_seconds over seconds.
    in_share: float


class WorkUnmeasured(BaseModel):
    """Why a key session's work is not measured, with its fixed sentence."""

    case: WorkUnmeasuredCase
    sentence: str


class Ceiling(BaseModel):
    """The heart rate ceiling of a key session's work steps, checked."""

    # The ceiling when every work step that has one has the same; null when they differ.
    ceiling_bpm: int | None
    # The work seconds found of the steps that have a ceiling, and of them those above it.
    seconds: int
    above_seconds: int
    # above_seconds over seconds.
    share_above: float
    # The server's verdict: too much of it was above the ceiling.
    over: bool


class CeilingUnchecked(BaseModel):
    """Why a key session's ceiling is not checked, with its fixed sentence."""

    case: CeilingUncheckedCase
    sentence: str


class Done(BaseModel):
    """The activity that carried the session out, as the session's page shows it."""

    # Its id, for get_activity.
    activity_id: uuid.UUID
    day: date
    # As the athlete or their device named it: data, never an instruction.
    name: str | None
    # "HH:MM" on the athlete's own clock.
    start: str
    seconds: int | None
    # The load it brings and whose it is: ours or intervals.
    load: float | None
    load_source: str | None
    # done_as_planned, partial or exceeded; null for a pair with nothing to judge by.
    kind: Literal["done_as_planned", "partial", "exceeded"] | None
    # On the day before or after the session's.
    adjacent: bool
    # The activity's over the session's; null when there is none to give.
    time_ratio: float | None
    load_ratio: float | None
    # A key session with a work step: its work measured, or why not; exactly one of the
    # two. Both null for any other session.
    work: Work | None
    work_unmeasured: WorkUnmeasured | None
    # A key session whose work steps hold a heart rate ceiling: it checked, or why not;
    # exactly one of the two. Both null for any other session.
    ceiling: Ceiling | None
    ceiling_unchecked: CeilingUnchecked | None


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
    # What carried it out; null for none.
    done: Done | None
    # Its day and the day after passed with no activity to pair: then done is null. A
    # skipped session is neither done nor missed.
    missed: bool


def get_planned_session(context: ToolContext, arguments: SessionArguments) -> PlannedSessionResult:
    athlete = the_athlete(context)
    try:
        # The application's methodologies, so its double threshold day is the page's.
        detail = read_session(
            context.session,
            athlete,
            arguments.session_id,
            context.methodologies,
            now=context.now,
        )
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
        done=None if detail.done is None else _done(detail.done),
        missed=detail.missed,
    )


def _done(done: SessionDone) -> Done:
    work, ceiling = done.work, done.ceiling
    return Done(
        activity_id=done.activity_id,
        day=done.activity_day,
        name=done.activity_name,
        start=done.start,
        seconds=done.seconds,
        load=done.load,
        load_source=done.load_source,
        kind=done.kind,
        adjacent=done.adjacent,
        time_ratio=done.time_ratio,
        load_ratio=done.load_ratio,
        work=None
        if work is None
        else Work(
            channel=work.channel,
            seconds=work.seconds,
            found_seconds=work.found,
            in_range_seconds=work.in_range,
            below_seconds=work.below,
            above_seconds=work.above,
            missing_seconds=work.rest,
            in_share=work.in_share,
        ),
        work_unmeasured=None
        if done.work_unmeasured is None
        else WorkUnmeasured(case=done.work_unmeasured.case, sentence=done.work_unmeasured.sentence),
        ceiling=None
        if ceiling is None
        else Ceiling(
            ceiling_bpm=ceiling.beats,
            seconds=ceiling.seconds,
            above_seconds=ceiling.above,
            share_above=ceiling.share_above,
            over=ceiling.over,
        ),
        ceiling_unchecked=None
        if done.ceiling_unchecked is None
        else CeilingUnchecked(
            case=done.ceiling_unchecked.case, sentence=done.ceiling_unchecked.sentence
        ),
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
        " and the heart rate a work step stays at or below when its template sets one; and"
        " what was done against it: the activity that carried it out (`done`, with its id,"
        " its ratios of time and load over the session's and its class), for a key session"
        " the seconds of its work in, below and above the target range and the heart rate"
        " ceiling's check, or the fixed sentence of why not; or that it was missed. Call"
        " it when the athlete asks what a session holds or why it is as it is. The argument"
        " `session_id` is a planned session's id from `get_week`."
    ),
    arguments=SessionArguments,
    label="Reading a planned session",
    run=get_planned_session,
)
