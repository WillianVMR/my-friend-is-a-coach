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

Since the week brief (stage 3) Generate may be sent the week's brief, `GET
/plan/brief` says what a brief of the week may hold, and a generated week says
the brief it was made with; none of them works out a number of its own.
"""

import dataclasses
import math
import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date, datetime
from typing import Annotated, Any, Literal, Protocol, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.adaptation.benchmarks import steady_part
from app.api.athlete import NO_ATHLETE
from app.api.calendar import MAX_PERIOD_DAYS, PERIOD_ENDS_BEFORE_IT_STARTS, PERIOD_TOO_LONG
from app.api.intervals import athlete_id_of
from app.api.matched import SessionDone, session_done
from app.api.planned import (
    EditViolation,
    MadeSession,
    PlanSession,
    brick_of,
    edited_outside,
    installed_phase,
    made_session,
    plan_session,
    session_fields,
    stored_violations,
)
from app.athlete import thresholds as stored_thresholds
from app.athlete.availability import WEEKDAYS, Weekday, Window
from app.athlete.bricks import BrickKind
from app.athlete.inputs import Refused
from app.athlete.markers import Marker
from app.athlete.thresholds import today_of
from app.athlete.week import Week, week_of, weeks_touching
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.models import Plan as PlanRow
from app.db.models import PlannedSession as PlannedSessionRow
from app.db.models import PlanPhase as PlanPhaseRow
from app.db.models import PlanWeek as PlanWeekRow
from app.db.session import get_session
from app.editing.store import week_thresholds_read
from app.methodology.benchmark_rides import LoadedBenchmarks, is_benchmark
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import Category, NamedFormat, PhaseName, Sport
from app.methodology.threshold_tests import LoadedThresholdTests
from app.planner import benchmarks as benchmark_rules
from app.planner import bricks, doubles, focus, fuel, store
from app.planner.brief import (
    LEAST_PERCENT,
    STEP_PERCENT,
    AboveMost,
    KeyChoice,
    WeekBrief,
    above_most,
    keys_least,
    keys_most,
    kinds_allowed,
    long_bounds,
    long_lengths,
    long_planned,
    on_the_steps,
)
from app.planner.events import event_days, light_days
from app.planner.fill import SPORTS
from app.planner.model import (
    Anchor,
    EventDay,
    EventPriority,
    Item,
    MarkerGoalRead,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    StepKind,
)
from app.planner.outline import SetBy, WeekKind
from app.planner.plan import (
    BriefBy,
    BriefReading,
    Event,
    MadePlan,
    PlanInputs,
    SharesBy,
    brief_reading,
    empty_phase_text,
    events_of,
    refusal_text,
    template_name,
    title_of,
)
from app.planner.reads import next_week, week_span
from app.planner.ready import MISSING, MissingCase
from app.planner.stored import (
    adaptation_planned,
    benchmark_left_out,
    bricks_asked,
    brief_filled,
    brief_planned,
    distance_planned,
    doubles_left_out,
    events_built,
    events_planned,
    focus_read,
    marker_planned,
    parameters,
    reads_run_lthr,
    split_planned,
    sports_planned,
    test_left_out,
    test_sentence,
)
from app.planner.week import LimitedBy, Refusal, level_of, limited_by_sentence
from app.publishing.text import percents, workout_text
from app.validation.week import long_key_ids
from app.words.door import Sentence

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
    # It is planned and its generated week was changed by hand: a session of it was
    # changed by a command, skipped or deleted (step 12 of stage 3). False when it
    # is not planned.
    edited: bool


class Missing(BaseModel):
    """What still stands in the way of Generate, with its fixed sentence."""

    case: MissingCase
    sentence: Sentence


class PlanMethodology(BaseModel):
    """The methodology file a plan was made with."""

    id: str
    # Null when the file is no longer installed.
    name: Sentence | None
    installed: bool
    # The installed file's SHA-256 is not the one the plan was made with.
    changed: bool


class PlanEvent(BaseModel):
    """An A event by its name and day: the one the plan's outline counts back from, or one
    after it that the plan does not plan yet (`later_events`)."""

    name: str
    day: date


class PlanEventDay(BaseModel):
    """An event the plan read besides its own A event, as its copy holds it (step 15 of
    stage 3, part 2)."""

    day: date
    priority: EventPriority
    # How many days just before a B event's day are lighter days; 0 for a C event.
    light_days: int


class PlanPhase(BaseModel):
    name: PhaseName
    # Both included.
    first_day: date
    last_day: date
    # The fixed sentence of a phase in which no week can be built; else null.
    no_week: Sentence | None
    # The sport of the marker goal's focus block on this phase, only ever a base;
    # null for a phase with no focus (step 16 of stage 3, part 2).
    focus: Sport | None


class PlanMarkerGoal(BaseModel):
    """The marker goal a plan read, as its copy holds it, with the days its rules give
    (`app.planner.focus`; step 16 of stage 3, part 2). Nothing of a target: the plan does
    not read one."""

    marker: Marker
    sport: Sport
    # The Monday the focus block starts.
    block_first_day: date
    # The test week, both included.
    test_week_first_day: date
    test_week_last_day: date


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


class BriefPercent(BaseModel):
    """A sport's share of the week, in whole percents."""

    sport: Sport
    percent: int


class MadeFromReport(BaseModel):
    """The weekly report Generate was sent and confirmed (ruling 4 of the checker, step 7
    of stage 4), as the plan's copy holds it."""

    id: uuid.UUID
    # The Monday of the week the report judged; the plan's week is the week after it.
    week_start: date
    # When the report was written, an instant.
    made_at: datetime


class MadeFromBasis(BaseModel):
    """The raise held for the plan's first week, a build week no brief set a load for
    (ruling 5 of the checker, step 7 of stage 4)."""

    part: Literal["basis"]
    rule: Literal["raise_held"]
    # The rule's fixed sentence (`app.adaptation.weekly.BASIS_SENTENCES`).
    sentence: Sentence


class MadeFromTemplate(BaseModel):
    """A key template the rules moved to its next level, whose level no brief chose (ruling
    5 of the checker, step 7 of stage 4)."""

    part: Literal["template"]
    rule: Literal["advances"]
    # The rule's fixed sentence (`app.adaptation.weekly.LEVEL_SENTENCES`).
    sentence: Sentence
    template_id: str
    # The template's name in the plan's methodology file, as a session's title is
    # (`template_name`); null when that file, under the plan's hash, is not installed
    # any more or holds no such template.
    name: Sentence | None
    level: int
    after: int


RulesChanged = Annotated[MadeFromBasis | MadeFromTemplate, Field(discriminator="part")]


class MadeFromAdaptation(BaseModel):
    """What the weekly rules did to a plan (step 7 of stage 4)."""

    # The report Generate was sent and confirmed; null when it was sent none (generated
    # ahead, from the coach, or from no report shown).
    report: MadeFromReport | None
    # Only what acted, the basis first, then the templates by id; empty when nothing did.
    changes: list[RulesChanged]


class MadeFrom(BaseModel):
    """What the plan was made from, as its copy of the inputs holds it, with the
    thresholds as the week holds them (the week's thresholds, decided by the athlete
    on 2026-12-09, follow-up of step 14 of stage 3)."""

    # The week's thresholds: those of the newest "Apply thresholds" of the plan's
    # week that is not reverted, else the plan's own snapshot (R12). The bike's FTP
    # and LTHR, null in a plan without the bike; the run's threshold pace in seconds
    # per kilometre and the swim's CSS in seconds per 100 m, each null unless the
    # week's thresholds hold it.
    ftp: float | None
    lthr: float | None
    threshold_pace: float | None
    css: float | None
    # The run's LTHR in beats per minute, which only a run's heart rate ceiling
    # reads: null unless the week's thresholds hold it, so null for a plan that
    # read none or for which none was confirmed (the Norwegian step of stage 3).
    run_lthr: float | None
    # The five thresholds above are those of an "Apply thresholds" that stands,
    # not the plan's own: said from the week's stored changes, never by comparing
    # values (a ruling of the follow-up of step 14 of stage 3).
    thresholds_applied: bool
    reference_load: float
    fitness: float
    series_last_day: date | None
    # The athlete's own split the plan was made with, in the order bike, run,
    # swim; null when it was made with none (events, stage 3).
    own_split: list[BriefPercent] | None
    # On the last day of the plan's generated week, a threshold the plan is made
    # with, as the thresholds stand now, is not the one of the week's thresholds
    # (those of the newest "Apply thresholds" not reverted, else the plan's): the
    # bike's FTP and LTHR when the bike is planned, the run's threshold pace when
    # the run is, the swim's CSS when the swim is, and the run's LTHR for a plan
    # that read it (R13, step 14 of stage 3; the Norwegian step of stage 3).
    thresholds_changed: bool
    # The event the plan was made for (its name and day, or none) is not the
    # event Generate would read now for the plan's week; an event whose day has
    # passed is not a change (events, stage 3).
    event_changed: bool
    # The marker goal the plan read (its marker, day and block's weeks, or none) is
    # not the one Generate would read now for the plan's week; a goal whose test week
    # has passed is not a change (step 16 of stage 3, part 2).
    goal_changed: bool
    # The triathlon format the plan was made for, whose key templates it took, as its
    # copy holds it (`distance_planned`); null for a plan of no distance (long
    # distance, stage 3).
    distance: NamedFormat | None
    # What the weekly rules did to the plan; null for a plan stored before step 7 of
    # stage 4, whose copy holds none of it.
    adaptation: MadeFromAdaptation | None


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
    # Every event the plan read besides its own A event, in day order; empty when it
    # read none (step 15 of stage 3, part 2).
    events: list[PlanEventDay]
    # The marker goal the plan read; null when it read none (step 16 of stage 3, part 2).
    marker: PlanMarkerGoal | None
    # The athlete's A events not set aside after the plan's own A event whose day has
    # not passed, earliest first, which the plan does not plan yet; empty for a plan
    # with no A event of its own. Worked out when read (`store.later_events`; step 17
    # of stage 3, part 1).
    later_events: list[PlanEvent]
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
    # `store.NOT_MEANT_FOR_GOAL` when the methodology chosen is not meant for the goal
    # of the week Generate makes now (`store.not_meant_for_goal`, which Settings'
    # Methodology asks too); null when there is nothing to say. It refuses nothing
    # (long distance, stage 3).
    not_meant_for_goal: Sentence | None
    # Null while no plan has been generated.
    plan: StoredPlan | None


class _Sent(BaseModel):
    # A field the brief does not have is refused, not ignored.
    model_config = ConfigDict(extra="forbid")


class BrickSent(_Sent):
    """A brick a brief asks for: its weekday and its kind."""

    day: Weekday
    kind: BrickKind


class KeySent(_Sent):
    """A key session a brief asks for: its template's id and the index of its level, none
    for the level the engine would give it."""

    template: str
    level: int | None = None


class BriefSent(_Sent):
    """The week's brief, as the athlete filled it (the week brief, stage 3). Every field is
    optional: one left out is filled as the engine fills it."""

    # The load the week aims at.
    load: float | None = None
    # Each planned sport's share of the week, in whole percents. A share is taken as
    # typed, a number of any kind, so that one that is not whole is refused with a
    # fixed sentence (`brief_of`) and not with the framework's list.
    split: dict[Sport, float] | None = None
    # The bricks of this week, in any order; the empty list for no brick.
    bricks: list[BrickSent] | None = None
    # The sports wanted on a weekday, in any order.
    days: dict[Weekday, list[Sport]] | None = None
    # The week's key sessions; the empty list for none.
    keys: list[KeySent] | None = None
    # The seconds of the long session, by sport.
    long: dict[Sport, int] | None = None
    # Why the brief was filled as it was, stored with it and changing no number.
    why: str | None = None


class GenerateSent(BaseModel):
    # The Monday of the week meant: `next.week_start` of GET /plan. Generate makes
    # that week or refuses (a ruling of step 11).
    week_start: date
    # Replace the week when it is already planned and has not begun.
    replace: bool = False
    # The week's brief; none for the week as the methodology fills it.
    brief: BriefSent | None = None
    # The id of the weekly report Planning showed, which Generate confirms: refused
    # (`store.NOT_THE_REPORT`) unless it is this athlete's newest report of its week and
    # its next week is `week_start`. None holds Generate to nothing (step 7 of stage 4).
    report: uuid.UUID | None = None


class WeekLimitedBy(BaseModel):
    """What stopped the easy training from being longer, with its fixed sentence, said of
    the plan's sports."""

    case: LimitedBy
    sentence: Sentence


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
    sentence: Sentence


class DoubleLeftOut(BaseModel):
    """A double threshold day wished of a week that the week does not hold, with its fixed
    sentence (double-threshold days, stage 3)."""

    day: Weekday
    sentence: Sentence


class BriefSetBrick(BaseModel):
    day: Weekday
    kind: BrickKind


class BriefSetDay(BaseModel):
    day: Weekday
    # In the order bike, run, swim.
    sports: list[Sport]


class BriefSetKey(BaseModel):
    template: str
    # The template's name in the plan's own methodology file when it is installed
    # with the same hash, else its id.
    name: Sentence
    # The index of its level; null for the level the engine gave it.
    level: int | None


class BriefSetLong(BaseModel):
    sport: Sport
    seconds: int


class WeekBriefSet(BaseModel):
    """The brief a generated week was made with, as its plan's copy holds it (the week
    brief, stage 3). A field is null when the brief did not set it."""

    by: BriefBy
    why: str | None
    load: float | None
    # In the order bike, run, swim.
    split: list[BriefPercent] | None
    # In weekday order; the empty list when the brief asked for no brick.
    bricks: list[BriefSetBrick] | None
    # In weekday order.
    days: list[BriefSetDay] | None
    # As asked; the empty list when the brief asked for none.
    keys: list[BriefSetKey] | None
    # In the order bike, run, swim.
    long: list[BriefSetLong] | None


class WeekTest(BaseModel):
    """The test week of the marker goal a week's plan read (step 16 of stage 3, part 2)."""

    marker: Marker
    # A session of the week that stands is the test's.
    planned: bool
    # `focus.TEST_LEFT_OUT` when the builder left the test out; null otherwise, and
    # for an edited week or a plan's file not installed as it was.
    # `focus.TEST_IN_LAST_WEEKS` when the test was not asked, its week being in the
    # last weeks before the plan's A event, edited or not (step 17 of stage 3, part 2).
    sentence: Sentence | None


class WeekEvent(BaseModel):
    """An event in a generated week, or one that gives the week a lighter day (step 15 of
    stage 3, part 2)."""

    day: date
    priority: EventPriority
    # Its day is one of the week's seven.
    in_week: bool
    # The days of this week that are lighter days because of it, in day order: empty
    # for an A or a C event, and for a B event whose lighter days are all in another
    # week.
    light_days: list[date]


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
    # What gave the week its target load: `brief` when its brief set it.
    set_by: SetBy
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
    # The double threshold days wished of the week that it does not hold, in
    # weekday order; empty when none was left out, for an edited week and when the
    # plan's file is not installed as it was. Worked out when read
    # (double-threshold days, stage 3).
    doubles_left_out: list[DoubleLeftOut]
    # The fixed sentence of a recovery week that was asked for the benchmark ride of the
    # athlete's running series and holds none (`app.planner.benchmarks.LEFT_OUT`); null
    # for a week asked for none, one that holds the ride, and an edited week. Worked
    # out when read (step B4, part 2).
    benchmark_left_out: Sentence | None
    # The brief the week was made with; null when it was made with none.
    brief: WeekBriefSet | None
    # The athlete's own split its plan was made with, in the order bike, run, swim;
    # null when it was made with none (events, stage 3).
    own_split: list[BriefPercent] | None
    # The events its plan read that are in the week or give it a lighter day, in day
    # order; empty when there is none. Worked out when read from the plan's copy
    # (step 15 of stage 3, part 2).
    events: list[WeekEvent]
    # The sport of the focus block of the marker goal its plan read, when the week is
    # in that block; else null (step 16 of stage 3, part 2).
    focus: Sport | None
    # The week is the test week of the marker goal its plan read; else null.
    test: WeekTest | None
    # A session of it was changed by a command, skipped or deleted; a lock alone
    # is no edit (step 11 of stage 3).
    edited: bool
    # The rules the week broke after its newest change, as that change stored them,
    # in their stored order; with no change, those stored with the week when it was
    # made (W-RAMP of a load a brief asked above the most, decided by the athlete
    # on 2026-12-11), else empty. Not judged again when read (a ruling approved with
    # the plan of step 12 of stage 3).
    warnings: list[EditViolation]


class MadeWeek(BaseModel):
    """A week made and not stored, as the coach's draft shows it (step C3 of the coach):
    every field of `PlannedWeek` but the day it was made, whether it was edited and its
    warnings, which only a stored week has, and its sessions without ids."""

    week_start: date
    week_end: date
    phase: PhaseName
    kind: WeekKind
    planned_days: int
    target_load: float
    # What gave the week its target load: `brief` when its brief set it.
    set_by: SetBy
    # The sum of its sessions' planned loads, and of their seconds.
    load: float
    seconds: int
    # Each of the plan's sports in the order bike, run, swim, one with no session
    # in the week with zeros.
    by_sport: list[SportShare]
    limited_by: WeekLimitedBy
    above_target: bool
    # By day, then start.
    sessions: list[MadeSession]
    # The bricks asked of the week that it does not hold, by day.
    left_out: list[LeftOut]
    # The double threshold days wished of the week that it does not hold, in
    # weekday order.
    doubles_left_out: list[DoubleLeftOut]
    # The fixed sentence of a recovery week asked for the benchmark ride that holds
    # none; else null (step B4, part 2).
    benchmark_left_out: Sentence | None
    # The brief the week was made with; null when it was made with none.
    brief: WeekBriefSet | None
    # The athlete's own split its plan is made with, in the order bike, run, swim;
    # null when it is made with none (events, stage 3).
    own_split: list[BriefPercent] | None
    # The events it is made with that are in the week or give it a lighter day, in day
    # order; empty when there is none (step 15 of stage 3, part 2).
    events: list[WeekEvent]
    # The sport of the focus block of the marker goal it is made with, when the week is
    # in that block; else null (step 16 of stage 3, part 2).
    focus: Sport | None
    # The week is the test week of the marker goal it is made with; else null.
    test: WeekTest | None


class PlanWeeks(BaseModel):
    # Oldest first; a week nobody generated is not listed.
    weeks: list[PlannedWeek]


class BriefLoad(BaseModel):
    """The week's load: what the methodology aims at, the most it would ask, and what
    becomes of a load a brief asks above that most."""

    # The week's target with no brief, and what set it.
    methodology: float
    set_by: SetBy
    # The most the methodology would ask of the week; null for no bound.
    most: float | None
    # What becomes of a load a brief asks above `most`, the athlete's or since step C4
    # of the coach the coach's (`brief.above_most`):
    # `warned`, taken as typed and the week stored with W-RAMP a warning; `refused`, in
    # a week that aims at nothing, with the sentence of `load_above_most`; null when
    # `most` is null.
    above_most: AboveMost | None


class BriefShare(BaseModel):
    """A sport's share of the week, a fraction."""

    sport: Sport
    share: float


class BriefSplit(BaseModel):
    """What a split may be: each share a multiple of `step` percent and at least `least`."""

    step: int
    least: int
    # The shares the week aims at with no brief, for the plan's sports in order: the
    # athlete's own split when the plan reads one, else the default's.
    methodology: list[BriefShare]
    # The split on the steps nearest to them, which the form starts from.
    suggested: list[BriefPercent]
    # Whose those shares are: `athlete` or `default` (events, stage 3).
    source: SharesBy


class BriefBrickDay(BaseModel):
    """A brick day of the preferences that is a planned day of the week."""

    day: Weekday
    date: date
    # The kinds a brief may ask that day, in race order; empty for none.
    kinds: list[BrickKind]
    # The preferences' kind.
    preferred: BrickKind
    # The kind the week holds with no brief; null for no brick this week.
    methodology: BrickKind | None


class BriefDay(BaseModel):
    """A planned day of the week and the plan's sports its windows allow, in order."""

    day: Weekday
    date: date
    allowed: list[Sport]


class BriefSportMost(BaseModel):
    sport: Sport
    most: int


class BriefKeyTemplate(BaseModel):
    """A key template of the week's phase, of a planned sport."""

    id: str
    name: Sentence
    sport: Sport
    # It is its sport's long session in a week that takes it (`KeyTemplate.long`; long
    # distance, stage 3).
    long: bool
    # How many levels it has; null for a template without levels.
    levels: int | None
    # The index of the level it would be planned at now; null without levels.
    level: int | None


class BriefKeyLevel(BaseModel):
    template: str
    level: int | None


class BriefKeys(BaseModel):
    """How many key sessions a brief may ask, of which templates, and those of the week
    built with no brief."""

    least: int
    most: int
    # The most of each of the plan's sports, in order.
    per_sport: list[BriefSportMost]
    # In the file's order.
    templates: list[BriefKeyTemplate]
    # The week built with no brief's key sessions, by day and start; empty when it
    # is refused.
    methodology: list[BriefKeyLevel]


class BriefLong(BaseModel):
    """A sport's long session: the lengths a brief may ask, in seconds."""

    sport: Sport
    least: int
    most: int
    # Every length from the least to the most, one step apart.
    lengths: list[int]
    # The seconds of the session in the sport's first easy slot of the week built with
    # no brief, which is what a brief's long session sets, whether or not the week
    # calls it long (`brief.long_planned`); null when it has none or is refused.
    methodology: int | None


class WeekBriefOptions(BaseModel):
    """What a brief of the week Generate makes may hold, and what the methodology fills
    with none (the week brief, stage 3)."""

    week_start: date
    week_end: date
    phase: PhaseName
    kind: WeekKind
    planned_days: int
    # In the order bike, run, swim.
    sports: list[Sport]
    # The sentence of the week with no brief when it is refused; else null.
    refused: Sentence | None
    load: BriefLoad
    split: BriefSplit
    # In weekday order.
    bricks: list[BriefBrickDay]
    # Each planned day, in order.
    days: list[BriefDay]
    keys: BriefKeys
    # Each of the plan's sports that has a long session this week, in order.
    long: list[BriefLong]


class SessionHrCeiling(BaseModel):
    """A heart rate a work step stays at or below, as the session stored it (spec 9.5; the
    Norwegian step of stage 3)."""

    # How many beats below the LTHR of the session's sport, as its template says.
    below_lthr: int
    # The ceiling in beats per minute, worked out by the planner from the LTHR of
    # the session's sport in its snapshot; null when the snapshot held none.
    beats: int | None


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
    # The heart rate it stays at or below; null for a step without one.
    hr_ceiling: SessionHrCeiling | None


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
    # The run's LTHR, which only a run's heart rate ceiling reads.
    run_lthr: float | None


class SessionTest(BaseModel):
    """A planned session that is a marker goal's threshold test (step 16 of stage 3, part 2)."""

    marker: Marker
    # What to do once the test is done (`focus.AFTER_TEST`): nothing confirms itself.
    after: Sentence


# What the page says of a benchmark ride (step B2), fixed sentences.
BENCHMARK_ABOUT = (
    "A benchmark ride: the same watts each time, so your heart rate at that power can be"
    " compared over months."
)
BENCHMARK_FTP = (
    "Its watts come from the FTP its series was started with, which may not be your FTP today."
)


class SessionBenchmark(BaseModel):
    """A planned session that is a benchmark ride (step B2), as its row holds it: nothing of
    its series is read, and no number is worked out."""

    # The watts of its steady step.
    steady_w: int
    # The FTP in its own snapshot, its series'.
    ftp_w: int
    about: Sentence
    why_its_ftp: Sentence


class FuelSaid(BaseModel):
    """How much carbohydrate to take during a planned session (step F1), as
    `app.planner.fuel.target` works it out when the page is read; the page words it."""

    # `optional` is a small amount or a mouth rinse, with no number; `not_in_water` a
    # swim, which has no target.
    kind: fuel.FuelKind
    # Grams an hour. These two and the two below are null unless the kind is `range`.
    low_g_per_hour: int | None
    high_g_per_hour: int | None
    # The same ends over this session's own planned time, in whole grams.
    low_g: int | None
    high_g: int | None
    # Whether the lower end is enough: a range, and every leg's category is low.
    lower_end_enough: bool
    # The grams an hour above which a mix of glucose and fructose is needed; null when
    # the range does not reach above it.
    mix_above_g_per_hour: int | None
    # The grams an hour of such a mix that some athletes take with practice, above the
    # range and no part of it; null unless the file has it for this length, and always
    # where the lower end is enough.
    practised_up_to_g_per_hour: int | None
    # Whether all the legs of its brick chose it, together.
    by_brick: bool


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
    # The threshold test it is, when its template is a test's id among the installed
    # threshold tests; else null (step 16 of stage 3, part 2).
    test: SessionTest | None
    # The benchmark ride it is, when its template is a benchmark's id; else null (step B2).
    benchmark: SessionBenchmark | None
    # Why the session, as the coach wrote it; null unless `written` (step C4 of the coach).
    purpose: str | None
    # The activity that carried it out, with its class (`app.api.matched`); null for a
    # session with no pair (step 2 of stage 4).
    done: SessionDone | None
    # Its class is missed; then `done` is null. A skipped session is neither.
    missed: bool
    # How much carbohydrate to take during it (step F1).
    fuel: FuelSaid


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet, the week named is not the one Generate makes now,"
            " something is missing, the week cannot be planned, it is planned and has"
            " begun, or it is already planned and replace was not asked; the sentence"
            " says which"
        )
    },
    422: {
        "description": (
            "The brief is not one a week can take, its reason is too long, or the check of"
            " the brief refuses it; the sentence says why"
        )
    },
}

_BRIEF_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet, the week named is not the one Generate makes now, or"
            " something is missing; the sentence says which"
        )
    },
}

# The fixed sentences of a brief refused by its shape (the week brief, stage 3). A
# day with no sport is checked first, since the form can send one; then anything
# `WeekBrief` or `KeyChoice` refuses; then the reason's length.
DAY_WITHOUT_SPORT = "A day of the brief names at least one sport"
NOT_A_BRIEF = "That is not a brief a week can take"
WHY_TOO_LONG = "The reason given is too long"
# The most characters a brief's reason may have.
WHY_MOST = 500


@router.get("/plan")
def get_plan(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Plan:
    """What Generate would make now, what stands in its way, and the newest plan. Writes nothing."""
    return _plan(
        session,
        athlete,
        request.app.state.methodologies,
        request.app.state.threshold_tests,
        request.app.state.clock(),
        benchmarks=request.app.state.benchmarks,
    )


@router.post("/plan/generate", responses=_REFUSALS)
def generate_plan(said: GenerateSent, request: Request) -> Plan:
    """Generate the week from `week_start` and store its plan. Answers what GET /plan
    would answer afterwards.

    The request names the week it means, and the week is made or refused (a
    ruling of step 11): a week that is not the one Generate makes now is
    refused (`store.NOT_THE_WEEK`), and so is a week planned that has begun,
    whatever `replace` says (`store.ALREADY_BEGUN`).

    The week's brief, when sent, is part of the request (the week brief, stage
    3): one its shape refuses is a 422 with a fixed sentence (`brief_of`), and
    one the brief's check refuses a 422 with its case's sentence, both having
    written nothing. The same request means the same week and the same brief
    before and after it was carried out, and the same plan twice writes
    nothing (decided), so this is safe to send twice.
    """
    try:
        brief, why = brief_of(said.brief)
    except BriefShapeRefused as refused:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence) from None
    return generate_week(
        request.app.state.engine,
        athlete_id_of(request),
        request.app.state.methodologies,
        request.app.state.threshold_tests,
        request.app.state.clock(),
        week_start=said.week_start,
        replace=said.replace,
        brief=brief,
        why=why,
        by="athlete",
        report=said.report,
        benchmarks=request.app.state.benchmarks,
    )


def generate_week(
    engine: Engine,
    athlete_id: uuid.UUID | None,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    *,
    week_start: date,
    replace: bool,
    brief: WeekBrief | None,
    why: str | None,
    by: BriefBy,
    report: uuid.UUID | None = None,
    benchmarks: LoadedBenchmarks | None = None,
) -> Plan:
    """Generate the athlete's week from `week_start` with `brief`, filled by `by` for the
    reason `why`, confirming the weekly report `report` when one is named (`store.NOT_THE_REPORT`
    otherwise; step 7 of stage 4), and answer what GET /plan answers afterwards. `POST
    /plan/generate` calls it for the athlete's brief, and the coach's draft does for the
    coach's (step C3 of the coach), so the two cannot store or refuse apart.

    It holds the transaction: the athlete handed is read and `store.generate` runs
    inside it, and a refusal stores nothing. None, no athlete yet, is a 409 with
    `NO_ATHLETE`; a `Refused` a 409 with its sentence; a `store.BriefRefused` a 422
    with its case's sentence.

    `benchmarks` are the installed benchmark rides (`app.state.benchmarks`), which both
    routes hand, so the week holds the benchmark ride of a running series whoever
    filled its brief (step B4, part 2; `store.benchmarks_read`).
    """
    with Session(engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                store.generate(
                    session,
                    athlete,
                    installed,
                    tests,
                    now,
                    week_start=week_start,
                    replace=replace,
                    brief=brief,
                    why=why,
                    by=by,
                    report=report,
                    benchmarks=benchmarks,
                )
            except Refused as refused:
                # A refusal's sentence goes without its last full stop: the
                # frontend adds it.
                raise HTTPException(
                    status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")
                ) from None
            except store.BriefRefused as refused:
                # The brief's sentences have no full stop to drop.
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        return _plan(session, athlete, installed, tests, now, benchmarks=benchmarks)


@router.get("/plan/brief", responses=_BRIEF_REFUSALS)
def get_plan_brief(
    week_start: date,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> WeekBriefOptions:
    """What a brief of the week from `week_start` may hold, and what the methodology fills
    with none (the week brief, stage 3). Writes nothing and asks Intervals.icu nothing.

    It names its week as Generate does and refuses in Generate's own order, each a
    409 with Generate's sentence: no athlete, a week Generate does not make now
    (`store.NOT_THE_WEEK`), what is missing (`store.asked_reading`). Every figure
    is one the planner's reading of the week gives (`brief_reading`), one of its
    limits or its phase, or a constant or a rule of `app.planner.brief` or
    `app.planner.week` (`_brief_options`).
    """
    if athlete is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
    today = today_of(athlete, request.app.state.clock())
    try:
        return _options_of(
            session,
            athlete,
            request.app.state.methodologies,
            request.app.state.threshold_tests,
            today,
            week_start,
            benchmarks=request.app.state.benchmarks,
        )
    except Refused as refused:
        raise HTTPException(status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")) from None


def read_brief_options(
    session: Session,
    athlete: Athlete | None,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
) -> WeekBriefOptions:
    """What `GET /plan/brief` answers for the week Generate makes now (`next_week`, the
    week GET /plan names as next), for the coach's tools (step C3 of the coach).

    Raises `Refused` with Generate's own sentences, as the route refuses: `NO_ATHLETE`
    with no athlete, then what is missing (`store.asked_reading`), its last full stop
    kept. Writes nothing.
    """
    options, _ = read_brief_options_and_windows(session, athlete, installed, tests, now)
    return options


def read_brief_options_and_windows(
    session: Session,
    athlete: Athlete | None,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
) -> tuple[WeekBriefOptions, Mapping[date, Sequence[Window]]]:
    """`read_brief_options`, and beside it the windows of the week's days as the planner
    reads them (`PlanInputs.windows`: the athlete's template, a date's override in its
    place, an event's day closed), for the coach's `get_brief_options`, which gives each
    planned day's hours (step C4 of the coach). Refused as `read_brief_options` is.

    The coach's tools alone call it, and hand no benchmark rides: the week is read with
    the file that ships (`store.benchmarks_read`; step B4, part 2)."""
    if athlete is None:
        raise Refused(NO_ATHLETE)
    today = today_of(athlete, now)
    week = next_week(today, store.planned_mondays(session, athlete.id))
    _, inputs = store.asked_reading(session, athlete, installed, tests, today, week.first_day)
    return _brief_options(inputs, brief_reading(inputs)), inputs.windows


def _options_of(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    today: date,
    week_start: date,
    *,
    benchmarks: LoadedBenchmarks | None = None,
) -> WeekBriefOptions:
    """What a brief of the week from `week_start` may hold, or `Refused` as
    `store.asked_reading` refuses."""
    _, inputs = store.asked_reading(
        session, athlete, installed, tests, today, week_start, benchmarks=benchmarks
    )
    return _brief_options(inputs, brief_reading(inputs))


@router.get("/plan/weeks")
def get_plan_weeks(
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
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
    if athlete is None:
        return PlanWeeks(weeks=[])
    weeks = weeks_touching(start, end)
    today = today_of(athlete, request.app.state.clock())
    return PlanWeeks(
        weeks=[
            planned_week(one, request.app.state.methodologies, today=today)
            for one in store.generated_weeks(
                session, athlete.id, weeks[0].first_day, weeks[-1].first_day
            )
        ]
    )


@router.get("/plan/sessions/{session_id}", responses={404: {"description": NO_SUCH_SESSION}})
def get_planned_session(
    session_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> PlannedSessionDetail:
    """One planned session with its steps, their targets and its workout text. Writes nothing.

    Reads the stored columns alone. A session is found only in the newest plan
    of its week: one of a week generated again since is not (decision 9 of
    step 12), like an id no row has (a ruling of step 12). What was published
    of it is what the publisher stored (`app.publishing.publish`).
    """
    try:
        return read_planned_session(
            session,
            athlete,
            session_id,
            request.app.state.methodologies,
            now=request.app.state.clock(),
            tests=request.app.state.threshold_tests,
        )
    except NoSuchSession:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_SUCH_SESSION) from None


class NoSuchSession(Exception):
    """The planned session is not found: `NO_SUCH_SESSION`."""

    sentence = NO_SUCH_SESSION


def read_planned_session(
    session: Session,
    athlete: Athlete | None,
    session_id: uuid.UUID,
    installed: Mapping[str, LoadedMethodology] | None = None,
    *,
    now: datetime | None = None,
    tests: LoadedThresholdTests | None = None,
) -> PlannedSessionDetail:
    """One planned session of the athlete's as `GET /plan/sessions/{id}` answers it; the
    coach's tools read it too. Raises NoSuchSession when it is not found.

    `installed`, the application's methodologies, says whether the plan's file is
    installed as it was, for the session's place in a double threshold day
    (`double_of`); without it `double` is null. The route and the coach's tool both pass
    it, so the two say the same place (double-threshold days, stage 3).

    `now` is the route's clock, from which whether an overwrite is taken is worked
    out; without it `edited_outside` is null (step 21 of stage 3). The coach's tool
    passes its own clock and gives no `edited_outside`.

    `tests`, the installed threshold tests, says whether the session is a test (`test`);
    without them, as the coach's tools read, `test` is null (step 16 of stage 3, part
    2).

    `now` says too what carried the session out (`done`) and whether it is missed, from
    the matching of its day and the days beside it (`app.api.matched.session_done`);
    without it `done` is null and `missed` false (step 2 of stage 4). Since step 10 of
    stage 4 the coach's tool `get_planned_session` passes its clock and copies both."""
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
    day_legs = legs_of_the_day(session, row)
    # The week's phase of the plan's file as installed, and the other key sessions of
    # its day that stand, which say whether it is one of a double threshold day's two
    # (double-threshold days, stage 3).
    phase = (
        None
        if installed is None or not row.is_key or not row.stands
        else installed_phase(
            plan,
            # The table takes only the planner's names.
            cast(PhaseName, session.get_one(PlanWeekRow, row.plan_week_id).phase),
            installed,
        )
    )
    day_keys = (
        ()
        if phase is None
        else tuple(
            session.scalars(
                select(PlannedSessionRow).where(
                    PlannedSessionRow.plan_week_id == row.plan_week_id,
                    PlannedSessionRow.local_date == row.local_date,
                    PlannedSessionRow.is_key,
                    PlannedSessionRow.stands,
                )
            )
        )
    )
    (value,) = store.session_values([row])
    # Its week's warnings, which say whether it is named by one.
    warnings = store.warnings_of(session, [plan.id]).get(plan.id, ())
    # What the check for outside edits found of it; the plan is the newest of its week.
    outside = edited_outside(
        row,
        store.drifts_of(session, [plan.id]).get(plan.id, {}).get(row.id),
        newest=True,
        today=None if now is None else today_of(athlete, now),
    )
    try:
        text: str | None = workout_text(value)
    except ValueError:
        # A ruling of step 12: the methodology loader now refuses a template
        # whose steps have both target kinds (spec R46), but a session stored
        # before it did could still have one.
        text = None
    published = row.remote_event_id is not None
    done, missed = (
        (None, False)
        if now is None
        else session_done(
            session,
            athlete,
            row.id,
            row.local_date,
            today=today_of(athlete, now),
            key=row.is_key,
            sport=row.sport,
            steps=value.steps,
        )
    )
    fields = session_fields(
        row,
        # Each row once, though a leg may also be a key session after an edit.
        tuple({one.id: one for one in (*day_legs, *day_keys)}.values()),
        [one.where for one in warnings],
        phase,
        outside,
    )
    return PlannedSessionDetail.model_validate(
        {
            **fields,
            "week_start": plan.week_start,
            "snapshot": SessionSnapshot(
                ftp=value.snapshot.ftp,
                lthr=value.snapshot.lthr,
                threshold_pace=value.snapshot.threshold_pace,
                css=value.snapshot.css,
                run_lthr=value.snapshot.run_lthr,
            ),
            "steps": [_session_item(item) for item in value.steps],
            "text": text,
            "published": published,
            "published_at": row.published_at,
            "remote_seconds": row.remote_seconds,
            "length_agrees": None
            if not published or row.remote_seconds is None
            else row.remote_seconds == row.seconds,
            "test": _session_test(row.template_id, tests),
            "benchmark": _session_benchmark(value),
            # The coach's purpose of a session it wrote, null for any other (step C4 of
            # the coach); the table holds one exactly when it holds no template.
            "purpose": row.purpose,
            "done": done,
            "missed": missed,
            "fuel": fuel_said(row, day_legs),
        }
    )


def legs_of_the_day(session: Session, row: PlannedSessionRow) -> tuple[PlannedSessionRow, ...]:
    """The listed legs of the session's day in its plan week, itself included, which say the
    kind of its brick; none, and no query, for a session that is no leg."""
    if row.brick_leg is None:
        return ()
    return tuple(
        session.scalars(
            select(PlannedSessionRow).where(
                PlannedSessionRow.plan_week_id == row.plan_week_id,
                PlannedSessionRow.local_date == row.local_date,
                PlannedSessionRow.brick_leg.is_not(None),
                PlannedSessionRow.listed,
            )
        )
    )


def fuel_said(row: PlannedSessionRow, day_legs: Sequence[PlannedSessionRow]) -> FuelSaid:
    """What the session takes, by the file that ships; `day_legs` as `legs_of_the_day` gives
    them. A leg whose day makes no brick is read alone (step F1). The page of the session
    says it, and since step F2 the check-in of the workout that carried it out."""
    legs = None if brick_of(row, day_legs) is None else day_legs

    def leg(one: PlannedSessionRow) -> fuel.FuelLeg:
        # The table takes only the sports and categories the plan knows.
        return fuel.FuelLeg(cast(Sport, one.sport), one.seconds, cast(Category, one.category))

    own = leg(row)
    said = fuel.target(
        fuel.shipped().file,
        sport=own.sport,
        seconds=own.seconds,
        category=own.category,
        legs=None if legs is None else [leg(one) for one in legs],
    )
    return FuelSaid.model_validate(dataclasses.asdict(said))


def _session_test(
    template_id: str | None, tests: LoadedThresholdTests | None
) -> SessionTest | None:
    """The threshold test a session's template is, with what to do once it is done
    (`focus.AFTER_TEST`), or None when it is none of `tests` (step 16 of stage 3, part 2)."""
    if tests is None:
        return None
    for one in tests.file.tests:
        if one.id == template_id:
            return SessionTest(marker=one.marker, after=focus.AFTER_TEST[one.marker])
    return None


def _session_benchmark(value: PlannedSession) -> SessionBenchmark | None:
    """What the page says of a benchmark ride, or None for any other session (step B2)."""
    if not is_benchmark(value.template_id):
        return None
    steady = steady_part(value)
    return SessionBenchmark(
        steady_w=steady.watts,
        ftp_w=steady.ftp,
        about=BENCHMARK_ABOUT,
        why_its_ftp=BENCHMARK_FTP,
    )


# --- GET /plan ----------------------------------------------------------------------------


def read_plan(
    session: Session,
    athlete: Athlete | None,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    *,
    benchmarks: LoadedBenchmarks | None = None,
) -> Plan:
    """What `GET /plan` answers (`_plan`), for the coach's tools, which hand no benchmark
    rides, and for the coach's routes, which hand the installed ones
    (`store.benchmarks_read`; step B4, part 2)."""
    return _plan(session, athlete, installed, tests, now, benchmarks=benchmarks)


def read_generated_week(
    session: Session, athlete: Athlete, installed: Mapping[str, LoadedMethodology]
) -> PlannedWeek | None:
    """The week the newest plan generated, as `GET /plan/weeks` answers it (`planned_week`),
    for the coach's tools; None while no plan has been generated. The newest plan is the
    newest of its own week too, so this is that week's answer on Planning."""
    newest = store.newest_plan(session, athlete.id)
    if newest is None:
        return None
    return planned_week(store.generated_week(session, newest), installed)


def _plan(
    session: Session,
    athlete: Athlete | None,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    *,
    benchmarks: LoadedBenchmarks | None = None,
) -> Plan:
    if athlete is None:
        return Plan(
            athlete=False, today=None, next=None, missing=[], not_meant_for_goal=None, plan=None
        )
    reading = store.what_generate_reads(
        session, athlete, installed, tests, now, benchmarks=benchmarks
    )
    newest = store.newest_plan(session, athlete.id)
    holding = (
        store.newest_plan_of_week(session, athlete.id, reading.week.first_day)
        if reading.planned
        else None
    )
    return Plan(
        athlete=True,
        today=reading.today,
        next=NextWeek(
            week_start=reading.week.first_day,
            week_end=reading.week.last_day,
            planned=reading.planned,
            edited=holding is not None and store.generated_week(session, holding).edited,
        ),
        missing=[Missing(case=case, sentence=MISSING[case]) for case in reading.missing],
        not_meant_for_goal=store.not_meant_for_goal(session, athlete, installed, now),
        plan=None
        if newest is None
        else _stored_plan(
            session,
            newest,
            installed,
            tests,
            next_monday=reading.week.first_day,
            today=reading.today,
        ),
    )


def _stored_plan(
    session: Session,
    plan: PlanRow,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    *,
    next_monday: date,
    today: date,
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
        events=[
            PlanEventDay(day=one.day, priority=one.priority, light_days=one.light_days)
            # `events_planned` reads them in day order, refusing any other.
            for one in events_planned(copy)
        ],
        marker=_plan_marker(copy),
        later_events=[]
        if event is None
        else [
            PlanEvent(name=one.name, day=one.day)
            for one in store.later_events(
                session, plan.athlete_id, date.fromisoformat(event["day"]), today
            )
        ],
        phases=[
            PlanPhase(
                # The table takes only the phases the planner names.
                name=cast(PhaseName, one.name),
                first_day=one.first_day,
                last_day=one.last_day,
                no_week=None
                if one.no_week_case is None
                else empty_phase_text(one.no_week_case, one.no_week_broken or []),
                # The table takes only the planner's sports (`ck_plan_phase_focus`).
                focus=cast(Sport | None, one.focus),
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
        made_from=_made_from(session, plan, copy, today, tests, loaded),
    )


def _plan_marker(copy: Mapping[str, Any]) -> PlanMarkerGoal | None:
    """The marker goal a plan read, from its copy (`marker_planned`), with its block's first
    day and its test week by `app.planner.focus`'s rules; None when it read none (step 16
    of stage 3, part 2)."""
    planned = marker_planned(copy)
    if planned is None:
        return None
    goal = planned.goal
    test_week = focus.test_week(goal)
    return PlanMarkerGoal(
        marker=goal.marker,
        sport=goal.sport,
        block_first_day=focus.block_first_day(goal),
        test_week_first_day=test_week.first_day,
        test_week_last_day=test_week.last_day,
    )


def _made_from(
    session: Session,
    plan: PlanRow,
    copy: Mapping[str, Any],
    today: date,
    tests: LoadedThresholdTests,
    loaded: LoadedMethodology | None,
) -> MadeFrom:
    """What the plan was made from, with the week's thresholds, whether they are those of
    an apply, whether they are no longer those in force, and whether its event has
    changed since.

    Decided by the athlete on 2026-12-09 (follow-up of step 14 of stage 3): the five
    thresholds answered are the week's thresholds (`week_thresholds_read`: those of
    the newest "Apply thresholds" not reverted, else the plan's snapshot), and
    `thresholds_applied` says they are an apply's, from the same reading, never by
    comparing values. The rest of the block is the plan's copy as it was made.

    Decided (spec 12.1): a value confirmed later leaves the week's targets as
    they were, and Planning says so. The thresholds changed when, for some
    threshold the plan is made with, the value in force on the last day of the
    plan's generated week, by what is confirmed now, is not the one of the week's
    thresholds (`week_thresholds_of`: those of the newest change that applied
    thresholds and is not reverted, else the plan's snapshot); one that appears
    where the week's had none, or the reverse, counts (R13, a ruling approved with
    the plan, step 14 of stage 3). This replaces "on any day of the week, Monday to
    Sunday", a ruling of step 11 of stage 2, since after "Apply thresholds" an
    earlier day of the week would keep saying the thresholds changed. Nothing
    changes the week by itself. The thresholds compared are those the plan is made
    with, by its sports (`_MADE_WITH`, decided by the athlete on 2026-12-07, step
    10 of stage 3): another sport's are not read. The run's LTHR is compared the
    same way, on the same day, with the week's thresholds' `run_lthr`, only for a
    plan that read it (`reads_run_lthr`, the Norwegian step of stage 3).

    Decided by the athlete on 2026-12-08 (events, stage 3): when the event changes,
    nothing stored changes, and the week is marked. The event changed when the
    event the plan was made for, its name and day as the copy holds them, or none,
    is not the event Generate would read for the plan's week today
    (`store.event_and_closed`); one where the copy has none, or the reverse, counts.
    An event whose day has passed is not a change (`event_changed`, a ruling inside
    the athlete's pick). It changed too when the events near the plan's week, from
    the Monday before it to the Sunday after it (`week_span`), are not those the
    copy holds (`events_planned`) read now (`store.events_near`; step 15 of stage 3,
    part 2, a ruling of the checker). And it changed when the distance the plan was
    made with (`distance_planned`) is not the one a plan of its week reads now
    (`store.distance_read`) with the plan's own file as installed, `loaded`, the
    installed file of the plan's id (long distance, stage 3); with that file not
    installed under the same hash nothing can be read now, and the distance is taken
    as made (a ruling of piece 2).

    The marker goal changed when the goal the copy holds (`marker_planned`), or none,
    is not the one Generate would read now for the plan's week and sports
    (`store.goal_read`, with `tests`), by `goal_changed` (step 16 of stage 3, part 2).
    """
    read = week_thresholds_read(session, plan)
    week = read.snapshot
    last_day = week_of(plan.week_start).last_day
    changed = False
    for sport in sports_planned(copy):
        held = stored_thresholds.confirmed(session, plan.athlete_id, sport)
        for kind in _MADE_WITH[sport]:
            one = stored_thresholds.in_force(held.get(kind, []), last_day)
            # Each kind of `_MADE_WITH` is a field of a snapshot by the same name.
            if (None if one is None else one.value) != getattr(week, kind):
                changed = True
    if reads_run_lthr(copy):
        held = stored_thresholds.confirmed(session, plan.athlete_id, "run")
        one = stored_thresholds.in_force(held.get("lthr", []), last_day)
        if (None if one is None else one.value) != week.run_lthr:
            changed = True
    plan_week = week_of(plan.week_start)
    event, _ = store.event_and_closed(session, plan.athlete_id, today, plan_week)
    near = store.events_near(session, plan.athlete_id, *week_span(plan_week))
    made_with = distance_planned(copy)
    distance = (
        store.distance_read(session, plan.athlete_id, today, plan_week, loaded)
        if loaded is not None and loaded.sha256 == plan.methodology_hash
        else made_with
    )
    planned = marker_planned(copy)
    read_now = store.goal_read(
        session, plan.athlete_id, today, plan_week, sports_planned(copy), tests
    )
    series_last_day = copy["series_last_day"]
    return MadeFrom(
        ftp=week.ftp,
        lthr=week.lthr,
        threshold_pace=week.threshold_pace,
        css=week.css,
        run_lthr=week.run_lthr,
        thresholds_applied=read.applied,
        reference_load=copy["reference_load"],
        fitness=copy["fitness"],
        series_last_day=None if series_last_day is None else date.fromisoformat(series_last_day),
        own_split=_own_split(copy),
        thresholds_changed=changed,
        event_changed=event_changed(
            copy["event"],
            event,
            today,
            week=plan_week,
            planned=events_planned(copy),
            read=near,
            planned_distance=made_with,
            distance=distance,
        ),
        goal_changed=goal_changed(
            None if planned is None else planned.goal,
            None if read_now is None else read_now[0],
            today,
        ),
        distance=made_with,
        adaptation=_adaptation_of(
            copy, loaded if loaded is not None and loaded.sha256 == plan.methodology_hash else None
        ),
    )


def _adaptation_of(
    copy: Mapping[str, Any], loaded: LoadedMethodology | None
) -> MadeFromAdaptation | None:
    """What the weekly rules did to the plan, as its copy holds it (`adaptation_planned`;
    step 7 of stage 4, ruling 5 of the checker): None for a plan made before that step.
    A template's name is read from `loaded`, the plan's own file as installed under the
    plan's hash, or None, when answered; it is not stored."""
    planned = adaptation_planned(copy)
    if planned is None:
        return None
    report = planned.report
    return MadeFromAdaptation(
        report=None
        if report is None
        else MadeFromReport(id=report[0], week_start=report[1], made_at=report[2]),
        changes=[
            _RULES_CHANGED.validate_python(
                one
                if one["part"] != "template"
                else {**one, "name": template_name(loaded, one["template_id"])}
            )
            for one in planned.changes
        ],
    )


_RULES_CHANGED: TypeAdapter[MadeFromBasis | MadeFromTemplate] = TypeAdapter(RulesChanged)


def goal_changed(made_with: MarkerGoalRead | None, now: MarkerGoalRead | None, today: date) -> bool:
    """Whether the marker goal a plan was made with, as its copy holds it, or None for a
    plan that read none, is not `now`, the goal `store.goal_read` reads for the plan's
    week today (step 16 of stage 3, part 2), as `event_changed` says of an event.

    Two goals are the same when their marker, day and block's weeks are; one where the
    other is None counts. A goal whose test week has passed (its Sunday before `today`)
    is no change, on either side: a plan made with one has only had its test, whatever
    is read now, and a goal read now whose test week has passed asks nothing of the
    weeks still to come (a ruling inside the brief, as for an event whose day has
    passed).
    """

    def passed(goal: MarkerGoalRead | None) -> bool:
        return goal is not None and focus.test_week(goal).last_day < today

    def key(goal: MarkerGoalRead | None) -> tuple[str, date, int] | None:
        return None if goal is None else (goal.marker, goal.day, goal.focus_weeks)

    if passed(made_with) or passed(now):
        return False
    return key(made_with) != key(now)


def event_changed(
    made_for: Mapping[str, Any] | None,
    now: Event | None,
    today: date,
    *,
    week: Week,
    planned: Collection[EventDay] = (),
    read: Collection[EventDay] = (),
    planned_distance: NamedFormat | None = None,
    distance: NamedFormat | None = None,
) -> bool:
    """Whether the event a plan was made for, as its copy holds it (`{"name", "day"}`, or
    None for a base), is not `now`, the event Generate reads for the plan's week today
    (events, stage 3); or whether the events near the plan's `week` are not the same now
    as in its copy (step 15 of stage 3, part 2).

    First the plan's own event. A plan made for an event whose day is before `today`
    has not changed by it, whatever is in force now: no event is in force once its day
    has passed, and the plan's event only took place (a ruling inside the athlete's
    pick of 2026-12-08). Otherwise a name or a day that differs counts, and so does an
    event where the plan had none, or the reverse, and so does the distance the plan
    was made with, `planned_distance` (its copy's), that is not `distance`, the one a
    plan of its week reads now (long distance, stage 3).

    Then the events near the week (a ruling of the checker of 2026-12-09): `planned`,
    the events the copy holds (`events_planned`), and `read`, the events read now, each
    kept to the days from the Monday before `week` to the Sunday after it
    (`week_span`), with an A event on the day of the copy's own event left out of both,
    since the first comparison is its. They changed when they differ by day, priority
    or lighter days, whichever their order.
    """
    first, last = week_span(week)
    own = None if made_for is None else date.fromisoformat(made_for["day"])

    def compared(events: Collection[EventDay]) -> list[tuple[date, str, int]]:
        return sorted(
            (one.day, one.priority, one.light_days)
            for one in events
            if first <= one.day <= last and not (one.priority == "A" and one.day == own)
        )

    if own is None or own >= today:
        found = None if now is None else {"name": now.name, "day": now.day.isoformat()}
        if found != made_for or distance != planned_distance:
            return True
    return compared(planned) != compared(read)


def _own_split(copy: Mapping[str, Any]) -> list[BriefPercent] | None:
    """The athlete's own split a plan was made with, read from its copy (`split_planned`),
    in the order bike, run, swim; None when it was made with none (events, stage 3)."""
    split = split_planned(copy)
    return None if split is None else [BriefPercent(sport=sport, percent=n) for sport, n in split]


# The thresholds a plan is made with, by its sports: what `store` reads into a
# plan's snapshot for each sport planned (`store.snapshot_in_force`). The run's
# LTHR is not among them: a plan reads it only when a run key template of its
# file has a heart rate ceiling, which its copy says (`reads_run_lthr`), and
# `_made_from` compares it then. No plan reads a maximum heart rate.
_MADE_WITH: dict[Sport, tuple[stored_thresholds.Kind, ...]] = {
    "bike": ("ftp", "lthr"),
    "run": ("threshold_pace",),
    "swim": ("css",),
}


# --- the week's brief (the week brief, stage 3) -------------------------------------------


class BriefShapeRefused(Exception):
    """A brief whose shape cannot be (`brief_of`): `sentence` is its fixed sentence,
    `DAY_WITHOUT_SPORT`, `NOT_A_BRIEF` or `WHY_TOO_LONG`. Generate's route answers it
    with a 422 (step C3 of the coach)."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


def brief_of(sent: BriefSent | None) -> tuple[WeekBrief | None, str | None]:
    """The brief and its reason, as sent, or (None, None) for none. Generate's route
    asks it, and so will the coach's draft (step C3 of the coach), so the two judge a
    brief's shape alike.

    A brief whose every field is null is no brief, and its reason is dropped. The
    server puts the bricks in weekday order and each day's sports in the order
    bike, run, swim, as it orders the profile's sports, then the constructors
    judge the rest. Refused with `BriefShapeRefused` and a fixed sentence, in this
    order: a day with no sport (`DAY_WITHOUT_SPORT`), a share of the split that is
    not finite or not whole, anything `WeekBrief` or `KeyChoice` refuses, a weekday
    with two bricks or a day naming a sport twice among them (`NOT_A_BRIEF`), a
    reason of more than `WHY_MOST` characters (`WHY_TOO_LONG`). A whole share sent
    as a float (`50.0`) is taken as its whole number. A reason of only spaces is
    none.
    """
    if sent is None:
        return None, None
    fields = (sent.load, sent.split, sent.bricks, sent.days, sent.keys, sent.long)
    if all(one is None for one in fields):
        return None, None
    if sent.days is not None and any(not sports for sports in sent.days.values()):
        raise BriefShapeRefused(DAY_WITHOUT_SPORT)
    split: dict[Sport, int] | None = None
    if sent.split is not None:
        if any(not math.isfinite(one) or not one.is_integer() for one in sent.split.values()):
            raise BriefShapeRefused(NOT_A_BRIEF)
        split = {sport: int(one) for sport, one in sent.split.items()}
    try:
        brief = WeekBrief(
            load=sent.load,
            split=split,
            bricks=None
            if sent.bricks is None
            else tuple(
                (one.day, one.kind)
                # A stable sort keeps two bricks of one weekday side by side,
                # which `WeekBrief` refuses.
                for one in sorted(sent.bricks, key=lambda one: WEEKDAYS.index(one.day))
            ),
            days=None
            if sent.days is None
            else {
                # A sport named twice stays twice, which `WeekBrief` refuses.
                day: tuple(sorted(sports, key=SPORTS.index))
                for day, sports in sent.days.items()
            },
            keys=None
            if sent.keys is None
            else tuple(KeyChoice(one.template, one.level) for one in sent.keys),
            long=sent.long,
        )
    except ValueError:
        raise BriefShapeRefused(NOT_A_BRIEF) from None
    why = sent.why
    if why is not None and len(why) > WHY_MOST:
        raise BriefShapeRefused(WHY_TOO_LONG)
    if why is not None and not why.strip():
        why = None
    return brief, why


def _brief_options(inputs: PlanInputs, reading: BriefReading) -> WeekBriefOptions:
    """What `GET /plan/brief` answers, from the inputs of the week and the planner's reading
    of it. It works out no number and no rule: each figure is a field of the reading, of
    its limits or of the phase, or what a rule of `app.planner.brief` or `app.planner.week`
    answers. The split's shares and whose they are are the reading's (`shares`,
    `shares_by`)."""
    limits = reading.limits
    phase = limits.phase
    sports = inputs.sports
    built = reading.built
    sessions = () if isinstance(built, Refusal) else built.week.sessions
    shares = reading.shares
    asked = dict(reading.bricks)
    bounds = phase.key_sessions
    return WeekBriefOptions(
        week_start=inputs.week.first_day,
        week_end=inputs.week.last_day,
        phase=reading.outline.weeks[0].phase,
        kind=reading.first.kind,
        planned_days=reading.first.planned_days,
        sports=list(sports),
        refused=refusal_text(built).removesuffix(".") if isinstance(built, Refusal) else None,
        load=BriefLoad(
            methodology=reading.first.target,
            set_by=reading.first.set_by,
            most=reading.first.most,
            above_most=above_most(limits),
        ),
        split=BriefSplit(
            step=STEP_PERCENT,
            least=LEAST_PERCENT,
            methodology=[BriefShare(sport=sport, share=float(shares[sport])) for sport in shares],
            suggested=[
                BriefPercent(sport=sport, percent=percent)
                for sport, percent in on_the_steps(shares).items()
            ],
            source=reading.shares_by,
        ),
        bricks=[
            BriefBrickDay(
                day=day,
                date=inputs.week.days[WEEKDAYS.index(day)],
                kinds=list(kinds_allowed(day, limits)),
                preferred=kind,
                methodology=asked.get(day),
            )
            for day, kind in inputs.preferences.bricks
            if day in limits.days
        ],
        days=[
            BriefDay(day=day, date=inputs.week.days[WEEKDAYS.index(day)], allowed=list(allowed))
            for day, allowed in limits.days.items()
        ],
        keys=BriefKeys(
            least=keys_least(limits),
            most=keys_most(limits),
            per_sport=[
                BriefSportMost(sport=sport, most=bounds.per_sport_max.get(sport, 0))
                for sport in sports
            ],
            templates=[
                BriefKeyTemplate(
                    id=one.id,
                    name=one.name,
                    sport=one.sport,
                    long=one.long is True,
                    levels=None if one.levels is None else len(one.levels),
                    level=level_of(one, inputs.levels),
                )
                for one in bounds.templates
                if one.sport in sports
            ],
            methodology=[
                BriefKeyLevel(template=one.template_id, level=one.level)
                for one in sessions
                if one.key
            ],
        ),
        long=[
            BriefLong(
                sport=sport,
                least=found[0],
                most=found[1],
                lengths=list(long_lengths(sport, limits)),
                methodology=long_planned(sessions, sport, long_key_ids(phase)),
            )
            for sport in sports
            if (found := long_bounds(sport, limits)) is not None
        ],
    )


# --- GET /plan/weeks ----------------------------------------------------------------------


def planned_week(
    generated: store.GeneratedWeek,
    installed: Mapping[str, LoadedMethodology],
    *,
    today: date | None = None,
) -> PlannedWeek:
    """A generated week as `GET /plan/weeks` answers it; the answer of an applied change
    (`app.api.commands`) is built by it too, so the two cannot differ. `installed` names
    the key sessions of the week's brief (`_brief_set`). `today`, the athlete's, says
    whether an overwrite of a session edited outside is taken; without it, as the
    coach's tools read, every session's `edited_outside` is null (step 21 of stage 3)."""
    week = generated.week
    # The listed sessions are shown, a skipped one marked; only those that
    # stand add up (step 11 of stage 3).
    rows = generated.rows
    standing = generated.standing
    places = [one.where for one in generated.warnings]
    copy = generated.plan.parameters
    sports = sports_planned(copy)
    # The table takes only the planner's names.
    phase = installed_phase(generated.plan, cast(PhaseName, generated.phase.name), installed)
    seconds = sum(row.seconds for row in standing)
    counted = [(row.sport, row.seconds, row.planned_load) for row in standing]
    return PlannedWeek(
        week_start=week.week_start,
        week_end=week_of(week.week_start).last_day,
        made_on=date.fromisoformat(generated.plan.parameters["today"]),
        phase=cast(PhaseName, week.phase),
        kind=cast(WeekKind, week.kind),
        planned_days=week.planned_days,
        target_load=week.target_load,
        # The table takes only the outline's names.
        set_by=cast(SetBy, week.set_by),
        load=math.fsum(row.planned_load for row in standing),
        seconds=seconds,
        by_sport=[_sport_share(sport, counted, seconds) for sport in sports],
        # The generated week of a plan always says what limited it.
        limited_by=_limited_by(cast(LimitedBy, week.limited_by), sports),
        above_target=bool(week.above_target),
        # A generated week is of the newest plan of its week.
        sessions=[
            plan_session(
                row,
                rows,
                places,
                phase,
                edited_outside(row, generated.outside.get(row.id), newest=True, today=today),
            )
            for row in rows
        ],
        # A week that was edited says none: once a session was changed by hand,
        # skipped or deleted, the week is the athlete's (step 11 of stage 3).
        left_out=[]
        if generated.edited
        else _left_out(
            copy,
            week.week_start,
            week.planned_days,
            store.session_values(generated.rows),
            events_built(copy),
        ),
        doubles_left_out=_doubles_left_out(store.doubles_left_out_of(generated, installed)),
        benchmark_left_out=_benchmark_left_out(store.benchmark_left_out_of(generated)),
        brief=_brief_set(
            copy,
            generated.plan.methodology_id,
            generated.plan.methodology_hash,
            # The table takes only the planner's names.
            cast(PhaseName, generated.phase.name),
            installed,
        ),
        own_split=_own_split(generated.plan.parameters),
        events=week_events(events_built(generated.plan.parameters), week_of(week.week_start)),
        # The table takes only the outline's names.
        focus=_week_focus(copy, week_of(week.week_start), cast(PhaseName, week.phase)),
        test=_week_test(
            copy,
            week_of(week.week_start),
            # The table takes only the outline's names.
            cast(PhaseName, week.phase),
            standing,
            store.test_left_out_of(generated, installed),
        ),
        edited=generated.edited,
        warnings=stored_violations(generated.warnings),
    )


def week_events(events: Collection[EventDay], week: Week) -> list[WeekEvent]:
    """The events of `events` whose day is in `week` or that give it a lighter day, in day
    order, each with the days of the week that are lighter days because of it.

    An event's lighter days are the planner's `light_days` asked of that event alone,
    less every event's day, as `light_days` leaves them out over all the events, and
    kept to the week's days (step 15 of stage 3, part 2).
    """
    days = set(week.days)
    every_day = event_days(events)
    found: list[WeekEvent] = []
    for one in sorted(events, key=lambda one: (one.day, one.priority)):
        lighter = sorted((light_days((one,)) - every_day) & days)
        if one.day in days or lighter:
            found.append(
                WeekEvent(
                    day=one.day, priority=one.priority, in_week=one.day in days, light_days=lighter
                )
            )
    return found


def made_week(
    made: MadePlan, installed: Mapping[str, LoadedMethodology], tests: LoadedThresholdTests
) -> MadeWeek:
    """The first week of a plan made and not stored, as `planned_week` would answer it once
    Generate stored the plan, but for what only a stored week has (`MadeWeek`). The
    coach's draft shows it (step C3 of the coach).

    Each field is worked out by the functions the stored week is built with, from
    the values Generate stores (`app.planner.store._store`): the outline's first
    week, what the builder answered, the copy of the inputs (`parameters`) and the
    sessions built, by day and start in the order Generate stores them. A session is
    described by `made_session`. `installed` names the key sessions of the week's
    brief, as for a stored week. Its events and the sentences of its bricks left out
    are read from the events the week was built with, the inputs' (`events_of`), as a
    stored week's are from its copy (step 15 of stage 3, part 2).
    """
    first = made.outline.weeks[0]
    methodology = made.inputs.methodology
    copy = parameters(made)
    sports = sports_planned(copy)
    # A stable sort: two sessions of one day and start stay in the order built, as
    # their stored ids would keep them.
    sessions = sorted(made.built.week.sessions, key=lambda one: (one.day, one.start))
    phase = methodology.phase(first.phase)
    seconds = sum(one.seconds for one in sessions)
    counted = [(one.sport, one.seconds, one.load) for one in sessions]
    return MadeWeek(
        week_start=first.week.first_day,
        week_end=first.week.last_day,
        phase=first.phase,
        kind=first.kind,
        planned_days=first.planned_days,
        target_load=first.target_load,
        set_by=first.set_by,
        load=math.fsum(one.load for one in sessions),
        seconds=seconds,
        by_sport=[_sport_share(sport, counted, seconds) for sport in sports],
        limited_by=_limited_by(made.built.limited_by, sports),
        above_target=made.built.above_target,
        sessions=[
            made_session(one, title_of(methodology, one, tests), sessions, phase)
            for one in sessions
        ],
        left_out=_left_out(
            copy, first.week.first_day, first.planned_days, sessions, events_of(made.inputs)
        ),
        doubles_left_out=_doubles_left_out(doubles_left_out(copy, first.kind, sessions, phase)),
        # Every session of a week made stands, and it is not edited, so the copy alone
        # says the benchmark ride left out.
        benchmark_left_out=_benchmark_left_out(benchmark_left_out(copy, sessions)),
        brief=_brief_set(
            copy, methodology.methodology.id, methodology.sha256, first.phase, installed
        ),
        own_split=_own_split(copy),
        events=week_events(events_of(made.inputs), first.week),
        focus=_week_focus(copy, first.week, first.phase),
        # Every session of a week made stands, and it is neither edited nor of
        # another file, so the copy alone says the test left out.
        test=_week_test(
            copy,
            first.week,
            first.phase,
            sessions,
            test_left_out(copy, first.week.first_day, first.phase, sessions),
        ),
    )


class _Named(Protocol):
    """Anything that names its template, as a stored or a planned session does."""

    @property
    def template_id(self) -> str | None: ...


def _week_focus(copy: Mapping[str, Any], week: Week, phase: PhaseName) -> Sport | None:
    """The week's focus by the marker goal its plan's copy holds, or None when the copy
    holds none (step 16 of stage 3, part 2): `focus_read`'s, with the week's phase, so a
    plan with an A event has it only in a base or a build week (step 17 of stage 3, part
    2, ruling 2)."""
    read = focus_read(copy, week, phase)
    return None if read is None else read.focus


def _week_test(
    copy: Mapping[str, Any],
    week: Week,
    phase: PhaseName,
    standing: Iterable[_Named],
    left_out: bool,
) -> WeekTest | None:
    """The week's test, when it is the test week of the marker goal its plan's copy holds
    (`focus_read`'s `test_week`), else None (step 16 of stage 3, part 2). `standing` are
    the week's sessions that stand, `left_out` whether the planner says the test was left
    out (`store.test_left_out_of` for a stored week, `stored.test_left_out` for one
    made). The sentence is `test_sentence`'s: a test week whose test was not asked, in
    the last weeks before the plan's A event, says `focus.TEST_IN_LAST_WEEKS` whatever
    its sessions, edited or not (step 17 of stage 3, part 2, ruling 5); one that asked
    it says `focus.TEST_LEFT_OUT` only when `left_out`, as a brick or a double day left
    out is said."""
    read = focus_read(copy, week, phase)
    if read is None or not read.test_week:
        return None
    return WeekTest(
        marker=read.planned.goal.marker,
        planned=any(one.template_id == read.planned.test for one in standing),
        sentence=test_sentence(read, left_out),
    )


def _brief_set(
    copy: Mapping[str, Any],
    methodology_id: str,
    methodology_hash: str,
    phase: PhaseName,
    installed: Mapping[str, LoadedMethodology],
) -> WeekBriefSet | None:
    """The brief a week was made with, read from its plan's copy of the inputs alone
    (`brief_planned`, `brief_filled`), or None when it was made with none (the week
    brief, stage 3). A stored week gives its plan's copy, and a week made and not
    stored the copy Generate would store (step C3 of the coach).

    The copy is JSON stored in a column that keeps no order of keys, so the split and
    the long sessions are put in the order bike, run, swim and the days in weekday
    order here. A key session is named as its template is in the week's phase of
    the plan's own methodology file, `methodology_id` of `methodology_hash`, when
    that file is installed with the same hash, else by its id.
    """
    brief = brief_planned(copy)
    filled = brief_filled(copy)
    if brief is None or filled is None:
        return None
    by, why = filled
    loaded = installed.get(methodology_id)
    names = (
        {}
        if loaded is None or loaded.sha256 != methodology_hash
        else {one.id: one.name for one in loaded.phase(phase).key_sessions.templates}
    )
    split, long = brief.split, brief.long
    return WeekBriefSet(
        by=by,
        why=why,
        load=brief.load,
        split=None
        if split is None
        else [
            BriefPercent(sport=sport, percent=split[sport]) for sport in SPORTS if sport in split
        ],
        bricks=None
        if brief.bricks is None
        else [BriefSetBrick(day=day, kind=kind) for day, kind in brief.bricks],
        days=None
        if brief.days is None
        else [
            BriefSetDay(day=day, sports=list(brief.days[day]))
            for day in WEEKDAYS
            if day in brief.days
        ],
        keys=None
        if brief.keys is None
        else [
            BriefSetKey(
                template=one.template, name=names.get(one.template, one.template), level=one.level
            )
            for one in brief.keys
        ],
        long=None
        if long is None
        else [BriefSetLong(sport=sport, seconds=long[sport]) for sport in SPORTS if sport in long],
    )


def _left_out(
    copy: Mapping[str, Any],
    monday: date,
    planned_days: int,
    sessions: Sequence[PlannedSession],
    events: Collection[EventDay],
) -> list[LeftOut]:
    """The bricks a plan's copy asks of the week from `monday` that `sessions`, the week's
    listed sessions, do not hold, by the planner's own rule (`app.planner.bricks.left_out`),
    each with its fixed sentence: `LEFT_OUT_FOR_AN_EVENT` on an event's day or a lighter
    day of `events`, the events the week was built with, `LEFT_OUT` otherwise
    (`left_out_sentence`, step 15 of stage 3). A stored week and a week made and not
    stored both ask it (step C3 of the coach)."""
    asked = bricks_asked(copy)
    if not asked:
        return []
    found = bricks.left_out(
        asked,
        week_of(monday),
        planned_days,
        copy["preferences"]["rest_day"],
        sports_planned(copy),
        sessions,
    )
    return [
        LeftOut(
            day=day,
            kind=kind,
            sentence=bricks.left_out_sentence(day, events),
        )
        for day, kind in found
    ]


def _benchmark_left_out(left_out: bool) -> str | None:
    """What a week says of the benchmark ride it was asked for and does not hold
    (`app.planner.store.benchmark_left_out_of` for a stored week,
    `app.planner.stored.benchmark_left_out` for a week made and not stored): the
    planner's one sentence, `app.planner.benchmarks.LEFT_OUT`, or None (step B4, part
    2)."""
    return benchmark_rules.LEFT_OUT if left_out else None


def _doubles_left_out(days: Sequence[Weekday]) -> list[DoubleLeftOut]:
    """The double threshold days a week does not hold, as the planner read them
    (`app.planner.store.doubles_left_out_of` for a stored week,
    `app.planner.stored.doubles_left_out` for a week made and not stored), each with
    the planner's fixed sentence; nothing is worked out here (double-threshold days,
    stage 3)."""
    return [DoubleLeftOut(day=day, sentence=doubles.LEFT_OUT) for day in days]


def _sport_share(
    sport: Sport, counted: Sequence[tuple[str, int, float]], week_seconds: int
) -> SportShare:
    """What the sessions of `sport` add up to in a week of `week_seconds` seconds;
    `counted` holds the sport, the seconds and the planned load of each session the week
    adds up."""
    own = [(seconds, load) for one, seconds, load in counted if one == sport]
    seconds = sum(one for one, _ in own)
    return SportShare(
        sport=sport,
        seconds=seconds,
        load=math.fsum(load for _, load in own),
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
        hr_ceiling=None
        if step.hr_ceiling is None
        else SessionHrCeiling(below_lthr=step.hr_ceiling.below_lthr, beats=step.hr_ceiling.beats),
    )


def _session_item(item: Item) -> SessionStep | SessionRepeat:
    if isinstance(item, PlannedRepeat):
        return SessionRepeat(count=item.count, steps=[_session_step(one) for one in item.steps])
    return _session_step(item)


def session_items(items: Sequence[Item]) -> list[SessionStep | SessionRepeat]:
    """A session's steps as its page shows them, a repeat once with its count. The coach's
    draft of sessions shows each session's steps so (step C4 of the coach)."""
    return [_session_item(one) for one in items]
