"""A change to a generated week, read from the tables, previewed and stored (spec 12.2; step 11
of stage 3).

This module is the only code that changes a stored `planned_session` after
Generate stored it, the only code that adds a session to a stored week, and the
only writer of `plan_change`. It never touches the five columns of what was
published of a session, which stay the publisher's (`app.publishing.publish`),
and never deletes a row.

The rules are pure functions elsewhere: the commands (`app.editing.commands`),
the preview and its token (`app.editing.preview`), the stored shapes of a change
(`app.editing.stored`) and what Generate reads (`app.planner.store`, whose
functions read the fitness, the week before and the closed day here exactly as
Generate reads them). This module reads their inputs and writes what they
answer, and writes none of their rules again.

The athlete decided on 2026-12-07: a command changes the rows of the newest plan
of its week in place and a session keeps its id; a broken rule warns and never
blocks; an edit sends nothing to Intervals.icu. There is no gate on what
Generate still misses (`app.planner.ready`): a sync too old, or an input removed
since, does not stop an edit.
"""

import dataclasses
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.reads import matches
from app.athlete import benchmark_series
from app.athlete.availability import overrides_between, stored_limits, stored_week
from app.athlete.inputs import Refused, lock_athlete
from app.athlete.preferences import Preferences, stored_preferences
from app.athlete.thresholds import today_of
from app.athlete.week import Week, week_of
from app.db.models import Athlete, Plan, PlanChange, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing import history
from app.editing.commands import (
    Change,
    Command,
    Editing,
    Held,
    Origin,
    Refusal,
    RefusalCase,
    Status,
    WriteSessions,
    apply,
    change_of,
    names_trained,
)
from app.editing.preview import Checked, Preview, preview, reading_of, token
from app.editing.stored import (
    change_from_json,
    command_from_json,
    command_to_json,
    held_to_json,
    violation_to_json,
)
from app.methodology.benchmark_rides import Benchmark, LoadedBenchmarks, sha256_of
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PhaseName, Sport
from app.methodology.threshold_tests import LoadedThresholdTests, ThresholdTest
from app.planner import benchmarks as benchmark_rules
from app.planner import store
from app.planner.brief import WeekBrief, shares
from app.planner.doubles import wished
from app.planner.model import EventDay, PlannedSession, Snapshot
from app.planner.outline import OutlineWeek, SetBy, WeekKind
from app.planner.reads import week_span, week_windows
from app.planner.stored import (
    FocusRead,
    benchmark_planned,
    bricks_asked,
    brief_planned,
    distance_planned,
    doubles_planned,
    focus_read,
    load_as_typed_planned,
    marker_planned,
    snapshot_from_json,
    split_planned,
    sports_planned,
)
from app.planner.week import WeekInputs
from app.planner.written import WrittenSession
from app.validation.week import WeekContext

# The fixed sentence of a change to a week no plan generated, or to a day that is no Monday.
NOT_GENERATED = "That week has not been generated."

# The fixed sentence of a change to a week whose methodology file is gone or has another hash.
FILE_CHANGED = (
    "This week was made with a methodology file that is no longer installed. It cannot be edited."
)

# The fixed sentence of an apply whose token is not the one the week gives now.
NOT_AS_PREVIEWED = "The week is no longer as it was previewed. Preview the change again."

# Who a change is made by. The table takes only the athlete for now (spec 6).
ATHLETE = "athlete"

# Who drafted a change the athlete accepted: the coach (step C4 of the coach), or the
# engine, the rules that adapt the week under way (step 8 of stage 4).
COACH = "coach"
ENGINE = "engine"

# The fixed sentence of a coach's draft used on a week whose sessions are no longer as
# the draft read them (step C4 of the coach).
WEEK_CHANGED = "The week changed since this draft. Ask the coach for a new one."

# The fixed sentence of a change the coach drafts through the editor's commands that names a
# session already trained (step 9 of stage 4, ruling 4; `names_trained`).
TRAINED = "A session already trained is not changed by the coach."


class CommandsRefused(Exception):
    """A list of commands that cannot be applied: `refusal` says at which command and why
    (`app.editing.commands.SENTENCES`)."""

    def __init__(self, refusal: Refusal) -> None:
        super().__init__(refusal.case)
        self.refusal = refusal


@dataclass(frozen=True)
class WeekToEdit:
    """A generated week as an edit reads it.

    `plan` is the newest plan of the week and `week` its generated week's row;
    `rows` every `planned_session` row of that week, deleted ones included, by
    day, start and id, and `held` the same sessions as editing holds them, in
    the same order. `editing` is what the commands are applied in, `checked`
    what the week is judged against, as stored now, and `last_change` the id of
    the plan's newest change, or None.
    """

    plan: Plan
    week: PlanWeek
    rows: tuple[PlannedSessionRow, ...]
    held: tuple[Held, ...]
    editing: Editing
    checked: Checked
    last_change: uuid.UUID | None


@dataclass(frozen=True)
class Previewed:
    """A change previewed: the week read, the sessions after the commands (every one read,
    in its order, then the added ones), the preview and its token."""

    read: WeekToEdit
    after: tuple[Held, ...]
    preview: Preview
    token: str


def _plan_of(session: Session, athlete: Athlete, week_start: date) -> Plan:
    """The newest plan of the week from `week_start`; `NOT_GENERATED` when there is none,
    `week_start` being no Monday included."""
    plan = (
        store.newest_plan_of_week(session, athlete.id, week_start)
        if week_of(week_start).first_day == week_start
        else None
    )
    if plan is None:
        raise Refused(NOT_GENERATED)
    return plan


def newest_change(session: Session, plan: Plan) -> PlanChange | None:
    """The plan's newest change: the latest `made_at`, then the greater id; or None. The
    coach's conversation reads it to tell a draft of sessions used (step C4 of the coach)."""
    return session.scalars(
        select(PlanChange)
        .where(PlanChange.plan_id == plan.id)
        .order_by(PlanChange.made_at.desc(), PlanChange.id.desc())
        .limit(1)
    ).first()


def _changes_of(
    session: Session, plan_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[PlanChange]]:
    """The changes of each of the plans, by plan id, oldest first: the earliest `made_at`,
    then the smaller id, so the last is the newest as `newest_change` reads it. A plan
    with no change is not named. One query, whatever the number of plans.

    A plan has one generated week, so a plan's changes are that week's.
    """
    found: dict[uuid.UUID, list[PlanChange]] = {}
    if not plan_ids:
        return found
    for change in session.scalars(
        select(PlanChange)
        .where(PlanChange.plan_id.in_(plan_ids))
        .order_by(PlanChange.plan_id, PlanChange.made_at, PlanChange.id)
    ):
        found.setdefault(change.plan_id, []).append(change)
    return found


def _stored_changes(changes: Sequence[PlanChange]) -> dict[uuid.UUID, Change]:
    """The stored changes as the commands read them, by id. A change that does not read
    back is a fault of the code that stored it, not of the athlete, and raises."""
    return {one.id: change_from_json(one.before, one.after) for one in changes}


def _rows_of(session: Session, week_row: PlanWeek) -> tuple[PlannedSessionRow, ...]:
    """Every `planned_session` row of the generated week, deleted ones included, by day,
    start and id."""
    return tuple(
        session.scalars(
            select(PlannedSessionRow)
            .where(PlannedSessionRow.plan_week_id == week_row.id)
            # Ids are UUIDv7, which follow the order the sessions were stored in.
            .order_by(
                PlannedSessionRow.local_date, PlannedSessionRow.start_time, PlannedSessionRow.id
            )
        )
    )


def _held_of(rows: Sequence[PlannedSessionRow]) -> tuple[Held, ...]:
    """The rows as editing holds them, in the same order. Needs no methodology file."""
    return tuple(
        _held(row, value) for row, value in zip(rows, store.session_values(rows), strict=True)
    )


def _stored_history(
    changes: Sequence[PlanChange],
) -> list[tuple[uuid.UUID, tuple[Command, ...], Change]]:
    """The plan's changes, given oldest first, as `history` reads them: each with its id,
    its commands and its `Change`."""
    return [
        (
            one.id,
            tuple(command_from_json(command) for command in one.commands),
            change_from_json(one.before, one.after),
        )
        for one in changes
    ]


def _week_thresholds(plan: Plan, changes: Sequence[PlanChange]) -> Snapshot:
    """The week's thresholds of the plan, its changes given oldest first: the thresholds of
    the newest applied change that is not reverted, else those of the plan's copy (R12, a
    ruling approved with the plan, step 14 of stage 3; `history.week_thresholds`).
    Worked out from the stored changes: nothing is stored for it."""
    return history.week_thresholds(
        snapshot_from_json(plan.parameters["snapshot"]), _stored_history(changes)
    )


@dataclass(frozen=True)
class WeekThresholds:
    """The week's thresholds of a stored plan's generated week (`snapshot`), and whether
    they are those of an "Apply thresholds" that stands (`applied`) rather than the
    plan's own (a ruling of the follow-up of step 14 of stage 3)."""

    snapshot: Snapshot
    applied: bool


def week_thresholds_read(session: Session, plan: Plan) -> WeekThresholds:
    """The week's thresholds of a stored plan's generated week and whether an apply that
    stands gave them, read from its copy of the inputs and its changes: one query. Both
    are the history's (`history.week_thresholds`, `history.applied_thresholds`), so
    neither compares a value. "Made from" answers them, and the plan's routes compare
    the snapshot with the thresholds in force (`thresholds_changed`, R13)."""
    changes = _stored_history(_changes_of(session, [plan.id]).get(plan.id, []))
    return WeekThresholds(
        snapshot=history.week_thresholds(snapshot_from_json(plan.parameters["snapshot"]), changes),
        applied=history.applied_thresholds(changes) is not None,
    )


def week_thresholds_of(session: Session, plan: Plan) -> Snapshot:
    """The week's thresholds of a stored plan's generated week (`week_thresholds_read`)."""
    return week_thresholds_read(session, plan).snapshot


def _editing(
    plan: Plan,
    week_row: PlanWeek,
    methodology: LoadedMethodology,
    today: date,
    changes: Sequence[PlanChange],
    *,
    rebuild: WeekInputs | None = None,
    thresholds: Snapshot | None = None,
    tests: LoadedThresholdTests | None = None,
    trained: frozenset[uuid.UUID] = frozenset(),
    benchmark: tuple[Benchmark, int] | None = None,
) -> Editing:
    """What the commands are applied in, for the plan's generated week, its changes given
    oldest first: their snapshot is the week's thresholds (`_week_thresholds`), a test a
    command makes is titled from `tests` (step 16 of stage 3, part 2), and their distance
    is the plan's as made (`distance_planned`; long distance, stage 3)."""
    return Editing(
        week=week_of(week_row.week_start),
        today=today,
        methodology=methodology,
        # The table takes only the phases the planner names.
        phase=cast(PhaseName, week_row.phase),
        snapshot=_week_thresholds(plan, changes),
        sports=sports_planned(plan.parameters),
        changes=_stored_changes(changes),
        rebuild=rebuild,
        thresholds=thresholds,
        tests=tests,
        distance=distance_planned(plan.parameters),
        trained=trained,
        benchmark=benchmark,
    )


def _methodology(
    plan: Plan, installed: Mapping[str, LoadedMethodology], tests: LoadedThresholdTests
) -> LoadedMethodology:
    """The installed methodology the plan was made with; `FILE_CHANGED` when none is
    installed under its id or the installed one has another hash.

    The threshold tests' file is held the same way (step 16 of stage 3, part 2; ruling 8
    approved by the athlete on 2026-12-10): `FILE_CHANGED` too for a plan that read a
    marker goal (`marker_planned`) whose copy's tests' hash is not the installed tests'.
    A plan that read none never looks at the tests' hash."""
    loaded = installed.get(plan.methodology_id)
    if loaded is None or loaded.sha256 != plan.methodology_hash:
        raise Refused(FILE_CHANGED)
    planned = marker_planned(plan.parameters)
    if planned is not None and planned.tests_sha256 != tests.sha256:
        raise Refused(FILE_CHANGED)
    return loaded


def _held(row: PlannedSessionRow, value: PlannedSession) -> Held:
    return Held(
        id=row.id,
        session=value,
        title=row.title,
        # The table takes only the two origins and the three statuses.
        origin=cast(Origin, row.origin),
        locked=row.locked,
        status=cast(Status, row.status),
    )


def checked_of(
    session: Session,
    athlete: Athlete,
    today: date,
    week_row: PlanWeek,
    methodology: LoadedMethodology,
    sports: tuple[Sport, ...],
) -> Checked:
    """What the week is judged against, as stored now and as Generate reads it for this
    week today, not as the plan's copy holds it. `week_row` gives only the week's Monday,
    phase and planned days: the coach's draft of a week not planned yet passes a row
    built in memory and never added (step C4 of the coach).

    Each day's windows by `week_windows`, from the weekly template, the single days
    stored for the week's seven days (those that have passed included,
    `overrides_between`) and the days a B or C event closes (`event_and_closed`); the events
    whose day is from the Monday before the week to the Sunday after it, of any
    priority and whether or not their day has passed (`week_span`,
    `store.events_near`; step 15 of stage 3, part 2), which W-KEYS, W-HARDROW and
    W-EVENT read; the limits as stored; the fitness and the fatigue of the day
    before the week (`fitness_before`, `fatigue_before`) of the plan's sports up to
    the series' last day; the sessions that stand of the week before
    (`week_before`); and the planned days of the week's row.
    """
    athlete_id = athlete.id
    week = week_of(week_row.week_start)
    overrides = {
        one.day: one.windows
        for one in overrides_between(session, athlete_id, week.first_day, week.last_day)
    }
    _, closed = store.event_and_closed(session, athlete_id, today, week)
    events = store.events_near(session, athlete_id, *week_span(week))
    last_day = store.series_last_day(session, athlete_id)
    before = store.week_before(session, athlete_id, week)
    return Checked(
        context=WeekContext(
            methodology=methodology,
            windows=week_windows(
                week, template=stored_week(session, athlete_id), overrides=overrides, closed=closed
            ),
            limits=stored_limits(session, athlete_id),
            fitness_before=store.fitness_before(session, athlete_id, week, sports, last_day),
            before=() if before is None else before.sessions,
            planned_days=week_row.planned_days,
            events=events,
        ),
        week=week,
        # The table takes only the phases the planner names.
        phase=cast(PhaseName, week_row.phase),
        fatigue_before=store.fatigue_before(session, athlete_id, week, sports, last_day),
        sports=sports,
    )


def _rebuild_brief(copy: Mapping[str, Any], preferences: Preferences) -> WeekBrief | None:
    """The brief a week made again is built with: the brief of the plan's copy
    (`brief_planned`), its bricks set to the bricks the week was asked (`bricks_asked`), so
    that the cadence of the bricks is not decided again (decided by the athlete on
    2026-12-09, step 14 of stage 3: the week's own brief binds the rebuild).

    A copy with no brief and no brick asked gives no brief when the preferences now
    hold no brick, which the builder reads as a brief that asks no brick. When they
    hold one, the brief asks no brick, so that a brick added to the preferences after
    the plan was made is not asked of this week by the builder, which reads the
    preferences' bricks when the brief sets none (a ruling of step 14 of stage 3).
    """
    brief = brief_planned(copy)
    asked = bricks_asked(copy)
    if brief is None:
        if not asked and not preferences.bricks:
            return None
        return WeekBrief(bricks=asked)
    return dataclasses.replace(brief, bricks=asked)


def _rebuild(
    session: Session,
    athlete: Athlete,
    plan: Plan,
    week_row: PlanWeek,
    methodology: LoadedMethodology,
    checked: Checked,
    snapshot: Snapshot,
    tests: LoadedThresholdTests,
    rows: Sequence[PlannedSessionRow],
    benchmarks: LoadedBenchmarks,
) -> WeekInputs:
    """The week as the week builder takes it to make it again (`Editing.rebuild`, R4, a
    ruling approved with the plan, step 14 of stage 3), with nothing kept: the commands
    fill that in.

    From the plan as stored: its methodology file, the outline's week from the plan's
    generated week's row (week, phase, kind, planned days, target load, set by), the
    plan's sports, the levels of its copy, the week's thresholds (`snapshot`), the
    brief the week was made with (`_rebuild_brief`) and the athlete's own split the plan
    was made with (`split_planned`, as the week builder's `shares`, None for a plan made
    with none: events, stage 3), which binds the rebuild as the brief's split does (a
    ruling of step 14 of stage 3, after pick 2), and the double threshold days the plan
    read (`doubles_planned`) as the week's stored kind wishes them (`wished`: none for
    a recovery or a taper week), which bind it as the split does (a ruling of the
    checker after R130; double-threshold days, stage 3), and the distance the plan was
    made with (`distance_planned`, never the event as it is now; long distance, stage
    3), and whether the week's load is its brief's as typed above the most
    (`load_as_typed_planned`; decided by the athlete on 2026-12-11), which keeps
    W-RAMP a warning in the week made again, as it was in the week made. As stored
    now: each day's windows, the limits, the fitness before the week and the week
    before's sessions exactly as the week is judged against (`checked`, read once
    for both), and the preferences.

    The events are those the week is judged against, read now (`checked.context.events`,
    step 15 of stage 3, part 2; ruling 19 of the merge of main): the windows are read
    now and closed by those same events, so an event added after the plan was made is
    read by the rebuild. The outline's week keeps its stored target, already weighed by
    the events the plan read, which binds the rebuild as the brief does.

    The marker goal the plan read binds it too (step 16 of stage 3, part 2; ruling 8
    approved by the athlete on 2026-12-10): the week's focus from the copy's `"marker"`
    (`marker_planned`) in every case, and the test as `_test_rebuilt` says from the
    week's stored sessions (`rows`). Both are `focus_read`'s, with the week's stored
    phase and the copy's A event (step 17 of stage 3, part 2, ruling 13): beside an A
    event the focus holds only in a base or a build week, and the test only where it
    was asked. The tests' file is the one the plan
    read: `read_week` refuses a changed one first (`_methodology`).

    The benchmark ride the plan's week was asked for binds it as the test does (step B4,
    part 2; the athlete's approval of 2026-12-30): `_benchmark_rebuilt` says it from the
    copy's `"benchmark"`, the installed benchmark rides (`benchmarks`), the week's stored
    sessions and the events read now.

    The copy `parameters` writes always holds `"levels"`; a copy without it, as a plan
    stored by hand in a test may be, reads as no level raised (`bricks_planned` reads a
    copy without `"preferences"` the same way). A value the constructor of `WeekInputs`
    refuses is a fault of the stored plan, not of the athlete, and raises.
    """
    copy = plan.parameters
    context = checked.context
    preferences = stored_preferences(session, athlete.id)
    split = split_planned(copy)
    # The table takes only the names the planner gives.
    kind = cast(WeekKind, week_row.kind)
    week = week_of(week_row.week_start)
    # The table takes only the names the planner gives.
    read = focus_read(copy, week, cast(PhaseName, week_row.phase))
    return WeekInputs(
        methodology=methodology,
        week=OutlineWeek(
            week=week_of(week_row.week_start),
            # The table takes only the names the planner gives.
            phase=cast(PhaseName, week_row.phase),
            kind=kind,
            planned_days=week_row.planned_days,
            target_load=week_row.target_load,
            set_by=cast(SetBy, week_row.set_by),
        ),
        windows=context.windows,
        limits=context.limits,
        preferences=preferences,
        snapshot=snapshot,
        levels=dict(copy.get("levels", {})),
        fitness_before=context.fitness_before,
        before=tuple(context.before),
        sports=sports_planned(copy),
        brief=_rebuild_brief(copy, preferences),
        shares=None if split is None else shares(dict(split)),
        events=context.events,
        doubles=wished(doubles_planned(copy), kind),
        focus=None if read is None else read.focus,
        test=None if read is None else _test_rebuilt(read, tests, rows),
        distance=distance_planned(copy),
        load_as_typed=load_as_typed_planned(copy),
        benchmark=_benchmark_rebuilt(
            copy,
            benchmarks,
            rows,
            kind=kind,
            # The table takes only the names the planner gives.
            phase=cast(PhaseName, week_row.phase),
            week=week,
            events=context.events,
        ),
    )


def _benchmark_rebuilt(
    copy: Mapping[str, Any],
    benchmarks: LoadedBenchmarks,
    rows: Sequence[PlannedSessionRow],
    *,
    kind: WeekKind,
    phase: PhaseName,
    week: Week,
    events: Sequence[EventDay],
) -> benchmark_rules.Asked | None:
    """The benchmark ride a week made again is built with, and the FTP of its series (step
    B4, part 2; the athlete's approval of 2026-12-30), by the threshold test's rule
    (`_test_rebuilt`), the one place that decides it: None for a plan whose week was
    asked for none (`benchmark_planned`); else what the plan as made was asked for, the
    installed ride of the copy's id on the copy's FTP, unless one of these holds.

    - A session of the week, on any day, is a benchmark ride and skipped: None. The
      athlete said the ride is not done this week, so it is not planned again in
      another window; its window from today on stays away from the builder by the rule
      for every skipped session (`RegenerateWeek`).
    - The installed benchmarks hold no ride of the copy's id, or that ride is no longer
      the one the week was asked for (its hash, `sha256_of`, is not the copy's): None.
      A ride of other numbers is not a ride of the series the plan read.
    - An event, of any priority, is on one of the week's days as read now, or the week
      now comes after an A event: None, by the plan's own rule
      (`app.planner.benchmarks.wished`), since the rebuild reads the events as they are
      now and the ride is never planned in such a week. Everything else `wished` asks
      (a recovery week outside the taper, the bike planned, not the goal's test week)
      was so when the plan was made and is stored unchanged, so the goal is not read
      again here.

    A deleted ride is nothing special: a deleted session is not kept and its window is
    handed over, so the builder plans the ride again where its rules put it, and the
    same for one replaced by hand. A ride that stands, locked or not, on any day, is
    kept by `RegenerateWeek` itself (step B2), and the builder gives a week that keeps
    one no second (its own rule, step B4, part 1).

    The series is not read again: the copy binds the rebuild as the brief does, so a
    series ended or started anew on another FTP since the plan was made changes
    nothing here.
    """
    planned = benchmark_planned(copy)
    if planned is None:
        return None
    if any(row.template_id == planned.id and row.status == "skipped" for row in rows):
        return None
    for ride in benchmarks.file.benchmarks:
        if ride.id == planned.id and sha256_of(ride) == planned.ride_sha256:
            return benchmark_rules.wished(
                (ride, planned.ftp),
                kind=kind,
                phase=phase,
                week=week,
                sports=sports_planned(copy),
                events=events,
                goal=None,
            )
    return None


def _test_rebuilt(
    read: FocusRead,
    tests: LoadedThresholdTests,
    rows: Sequence[PlannedSessionRow],
) -> ThresholdTest | None:
    """The test a week made again is built with (the checker's ruling 15, step 16 of
    stage 3, part 2), the one place that decides it: None outside a week whose test was
    asked (`FocusRead.test_asked`: the goal's test week, and beside an A event one that
    has the focus, step 17 of stage 3, part 2); else the installed test of the copy's
    id, unless a session of the week, on any day, is that test and skipped.

    - A skipped test: None. The athlete said the test is not done this week, so it is
      not planned again in another window; its window from today on stays away from
      the builder by the rule for every skipped session (`RegenerateWeek`).
    - A deleted test: nothing special. A deleted session is not kept and its window is
      handed over, so the builder plans the test again where its rules put it.
    - A test that stands, locked or on a day gone by, is kept, and the builder adds no
      second (its own rule); one replaced by hand leaves no test standing and none
      skipped, so the builder plans it again.

    The copy's tests' hash is the installed tests' (`_methodology`), so its test is
    there; one that is not is a fault of the stored plan, and raises.
    """
    if not read.test_asked:
        return None
    planned = read.planned
    if any(row.template_id == planned.test and row.status == "skipped" for row in rows):
        return None
    for one in tests.file.tests:
        if one.id == planned.test:
            return one
    raise LookupError("a plan's marker goal names a test the installed tests do not hold")


def read_week(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    week_start: date,
    *,
    benchmarks: LoadedBenchmarks | None = None,
) -> WeekToEdit:
    """The week from `week_start` as an edit reads it (`WeekToEdit`).

    Raises `Refused` with `NOT_GENERATED` when no plan generated that week, and with
    `FILE_CHANGED` when the plan's methodology file is not installed as it was, or when
    the plan read a marker goal and the threshold tests' file is not installed as it was
    (`tests`; step 16 of stage 3, part 2). `editing` holds the week, today on the
    athlete's calendar, the plan's methodology, the week's phase, the week's thresholds
    (those of the newest applied change not reverted, else the snapshot of the plan's
    copy of the inputs, the thresholds the week was made with; R12, step 14 of stage 3)
    and the plan's sports, and `changes` every stored change of the plan by id, which a
    revert reads (step 13 of stage 3). Since step 14 of stage 3 it holds too the week to
    make again (`_rebuild`) and the thresholds in force today for the plan's sports,
    read by Generate's own reader (`store.snapshot_in_force`, R10) with the plan's own
    methodology file, so that a plan whose file reads the run's LTHR reads it as
    Generate does (the Norwegian step of stage 3), and so that the options, a preview
    and an apply all read them. Since step 2 of stage 4 it holds the ids of the week's
    sessions paired with an activity today (`trained_of`), read here once, so that a
    preview, an apply and the coach's `propose_sessions` all judge the coach's draft
    with them (R265).

    `benchmarks`, the installed benchmark rides, are given for an edit by hand alone: with
    them it holds the ride the athlete's open series takes and that series' FTP
    (`benchmark_series.ride_offered`), when the plan's sports hold its own (step B2).
    Without them, as the coach and the engine read the week, a replace and an add name no
    benchmark. A week that holds one is edited whatever that file is now: a stored
    benchmark needs it for nothing. The week to make again reads the installed rides
    whoever reads it (`_benchmark_rebuilt`; step B4, part 2): those handed, else the file
    that ships (`store.benchmarks_read`), since the engine too may make a week again.
    """
    plan = _plan_of(session, athlete, week_start)
    methodology = _methodology(plan, installed, tests)
    week_row = store.generated_week(session, plan).week
    rows = _rows_of(session, week_row)
    today = today_of(athlete, now)
    changes = _changes_of(session, [plan.id]).get(plan.id, [])
    sports = sports_planned(plan.parameters)
    checked = checked_of(session, athlete, today, week_row, methodology, sports)
    snapshot = _week_thresholds(plan, changes)
    editing = _editing(
        plan,
        week_row,
        methodology,
        today,
        changes,
        rebuild=_rebuild(
            session,
            athlete,
            plan,
            week_row,
            methodology,
            checked,
            snapshot,
            tests,
            rows,
            store.benchmarks_read(benchmarks),
        ),
        thresholds=store.snapshot_in_force(
            session, athlete.id, sports, today, methodology, distance_planned(plan.parameters)
        ),
        tests=tests,
        trained=trained_of(session, athlete, week_of(week_row.week_start), today),
        benchmark=None
        if benchmarks is None or benchmarks.ride.sport not in sports
        else benchmark_series.ride_offered(session, athlete.id, benchmarks),
    )
    return WeekToEdit(
        plan=plan,
        week=week_row,
        rows=rows,
        held=_held_of(rows),
        editing=editing,
        checked=checked,
        # The newest is the last, as `newest_change` reads it.
        last_change=changes[-1].id if changes else None,
    )


def trained_of(session: Session, athlete: Athlete, week: Week, today: date) -> frozenset[uuid.UUID]:
    """The ids of the week's planned sessions paired with an activity today, from the
    matching of the week (`app.adaptation.reads.matches`, three queries): those the coach's
    draft keeps (step 2 of stage 4, R265)."""
    found = matches(session, athlete, week.first_day, week.last_day, today=today)
    return frozenset(one.planned.id for one in found.sessions if one.pair is not None)


def _previewed(read: WeekToEdit, commands: Sequence[Command]) -> Previewed:
    after = apply(read.held, commands, read.editing)
    if isinstance(after, Refusal):
        raise CommandsRefused(after)
    found = preview(read.held, after, read.checked)
    return Previewed(
        read=read,
        after=after,
        preview=found,
        token=token(read.plan.id, read.last_change, after, found.after.violations),
    )


def preview_change(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    week_start: date,
    commands: Sequence[Command],
    *,
    benchmarks: LoadedBenchmarks | None = None,
) -> Previewed:
    """The preview of the commands on the week from `week_start`, and its token.

    Takes no lock and writes nothing. Raises `Refused` as `read_week` does, and
    `CommandsRefused` when the commands cannot be applied.
    """
    week = read_week(session, athlete, installed, tests, now, week_start, benchmarks=benchmarks)
    return _previewed(week, commands)


def apply_change(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    week_start: date,
    commands: Sequence[Command],
    sent_token: str,
    *,
    benchmarks: LoadedBenchmarks | None = None,
) -> PlanChange:
    """Apply the commands to the week from `week_start` and store the change; the change.

    The caller opens the transaction; this works inside it. The athlete's row is
    held first, as Generate holds it. When the plan's newest change has the token
    sent and the same commands, that change is the answer and nothing is written:
    the same apply sent twice stores one change. Otherwise the change is worked
    out again as its preview was, and refused, having written nothing, with
    `NOT_GENERATED` or `FILE_CHANGED` (`read_week`), `CommandsRefused`, or
    `NOT_AS_PREVIEWED` when its token is not the one sent.

    Written, in the one transaction: every stored session the commands changed,
    in place, with its id and its five published columns untouched (only the rows
    that differ are written); every session added as a new row of the plan's
    generated week with a new UUIDv7, in the order added; and one `plan_change`
    row with the athlete, the plan, `now`, the commands, every touched session
    before and after, the violations after and the token.
    """
    lock_athlete(session, athlete)
    plan = _plan_of(session, athlete, week_start)
    stored = [command_to_json(one) for one in commands]
    newest = newest_change(session, plan)
    if newest is not None and newest.token == sent_token and newest.commands == stored:
        return newest
    week = read_week(session, athlete, installed, tests, now, week_start, benchmarks=benchmarks)
    found = _previewed(week, commands)
    if found.token != sent_token:
        raise Refused(NOT_AS_PREVIEWED)
    return _stored(session, athlete, plan, now, found, stored, drafted_by=None, why=None)


def use_written(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    week_start: date,
    *,
    remove: Sequence[uuid.UUID],
    add: Sequence[WrittenSession],
    remove_all: bool,
    read: str,
    why: str,
) -> PlanChange:
    """Write the coach's draft into the week from `week_start`, as the athlete accepted it,
    and store the change; the change (step C4 of the coach, contract section 5).

    The caller opens the transaction; this works inside it, previewing and applying in
    one go under the lock an apply takes (the athlete's row). `read` is what the draft
    read of the week (`app.editing.preview.reading_of` of its sessions when it was made):
    when the week's sessions now read otherwise, it is refused with `WEEK_CHANGED`, and
    nothing is written. The same draft used twice stores one change: when the plan's
    newest change is the coach's with the same command, it is the answer.

    Refused, having written nothing, with `NOT_GENERATED` or `FILE_CHANGED`
    (`read_week`; a week not yet made is the caller's to generate first), `WEEK_CHANGED`,
    or `CommandsRefused` carrying the written refusal (`draft_not_written`). Written as
    an apply writes (`apply_change`): the sessions removed set `deleted` in place, the
    sessions added as new rows, the coach's, and one `plan_change` whose actor is the
    athlete, `drafted_by` the coach, `why` the draft's reason (step 8 of stage 4), with
    the violations after it, the week's warnings.
    """
    lock_athlete(session, athlete)
    plan = _plan_of(session, athlete, week_start)
    commands: list[Command] = [
        WriteSessions(remove=tuple(remove), add=tuple(add), remove_all=remove_all)
    ]
    stored = [command_to_json(one) for one in commands]
    newest = newest_change(session, plan)
    if newest is not None and newest.drafted_by == COACH and newest.commands == stored:
        return newest
    week = read_week(session, athlete, installed, tests, now, week_start)
    if reading_of(week.held) != read:
        raise Refused(WEEK_CHANGED)
    return _stored(
        session,
        athlete,
        plan,
        now,
        _previewed(week, commands),
        stored,
        drafted_by=COACH,
        why=why,
    )


def use_commands(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    week_start: date,
    commands: Sequence[Command],
    *,
    read: str,
    why: str,
) -> PlanChange:
    """Apply the editor's commands the coach drafted to the week from `week_start`, as the
    athlete accepted them, and store the change; the change (step 9 of stage 4).

    The caller opens the transaction; this works inside it, under the lock an apply takes
    (the athlete's row). The same draft used twice stores one change: when the plan's
    newest change is the coach's with the same commands, it is the answer. Otherwise the
    week is read as an edit reads it, and refused, having written nothing, with
    `NOT_GENERATED` or `FILE_CHANGED` (`read_week`); `WEEK_CHANGED` when its sessions no
    longer read as the draft read them (`read`, `reading_of` when it was made); `TRAINED`
    when a command names a session paired with an activity today (`names_trained`); and
    `CommandsRefused` when the editor refuses a command now. Written by the one path of a
    change (`_stored`), as an apply writes, with `drafted_by` the coach and `why` the
    draft's reason (step 8 of stage 4).
    """
    lock_athlete(session, athlete)
    plan = _plan_of(session, athlete, week_start)
    stored = [command_to_json(one) for one in commands]
    newest = newest_change(session, plan)
    if newest is not None and newest.drafted_by == COACH and newest.commands == stored:
        return newest
    week = read_week(session, athlete, installed, tests, now, week_start)
    if reading_of(week.held) != read:
        raise Refused(WEEK_CHANGED)
    if names_trained(commands, week.editing.trained):
        raise Refused(TRAINED)
    return _stored(
        session,
        athlete,
        plan,
        now,
        _previewed(week, commands),
        stored,
        drafted_by=COACH,
        why=why,
    )


# What the engine proposes of a week read: the week as its commands are applied to (the
# week read, its editing holding the sessions not done, `Editing.not_done`), its commands
# and the reason they are stored with; or None when it proposes nothing
# (`app.adaptation.inweek_reads`).
Proposed = tuple[WeekToEdit, Sequence[Command], str] | None


def use_engine(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    week_start: date,
    sent_token: str,
    propose: Callable[[WeekToEdit], Proposed],
) -> PlanChange:
    """Apply the change the engine proposes for the week from `week_start`, as the athlete
    confirmed it, and store it; the change (step 8 of stage 4, ruling 8).

    The caller opens the transaction; this works inside it, under the lock an apply
    takes (the athlete's row). The same apply sent twice stores one change: when the
    plan's newest change is the engine's with the token sent, it is the answer. Otherwise
    the week is read as an edit reads it, `propose` works the proposal out again from
    it, and it is refused, having written nothing, with `NOT_GENERATED` or
    `FILE_CHANGED` (`read_week`), `CommandsRefused` when the editor refuses it now, and
    `NOT_AS_PREVIEWED` when nothing is proposed now or its token is not the one sent.
    Written by the one path of a change (`_stored`), with `drafted_by` the engine and
    `why` the reason proposed.
    """
    lock_athlete(session, athlete)
    plan = _plan_of(session, athlete, week_start)
    newest = newest_change(session, plan)
    if newest is not None and newest.drafted_by == ENGINE and newest.token == sent_token:
        return newest
    week = read_week(session, athlete, installed, tests, now, week_start)
    proposed = propose(week)
    if proposed is None:
        raise Refused(NOT_AS_PREVIEWED)
    adapting, commands, why = proposed
    found = _previewed(adapting, commands)
    if found.token != sent_token:
        raise Refused(NOT_AS_PREVIEWED)
    stored = [command_to_json(one) for one in commands]
    return _stored(session, athlete, plan, now, found, stored, drafted_by=ENGINE, why=why)


def previewed(read: WeekToEdit, commands: Sequence[Command]) -> Previewed:
    """The preview of the commands on the week read, and its token, as `preview_change`
    answers it: for the engine's proposal, whose week is read once for the rules and the
    preview (step 8 of stage 4). Raises `CommandsRefused` when the commands cannot be
    applied."""
    return _previewed(read, commands)


def _stored(
    session: Session,
    athlete: Athlete,
    plan: Plan,
    now: datetime,
    found: Previewed,
    stored: list[dict[str, Any]],
    *,
    drafted_by: str | None,
    why: str | None,
) -> PlanChange:
    """Write the change previewed: every session changed in place, every one added as a
    new row, and its `plan_change` with who drafted it and why; the one writer of
    `apply_change`, `use_written`, `use_commands` and `use_engine`."""
    read = found.read
    given = len(read.held)
    added: list[Held] = []
    for one in found.after[given:]:
        row = PlannedSessionRow(id=uuid.uuid7(), plan_week_id=read.week.id)
        _write(row, one)
        session.add(row)
        added.append(dataclasses.replace(one, id=row.id))
    # What the change touched, by the commands' own `change_of`, so this store and the
    # revert read one meaning of "touched" (step 13 of stage 3). A revert is stored by
    # this same path: the rows it sets back are written in place below, by `_write`.
    stored_change = change_of(read.held, (*found.after[:given], *added))
    # Every session of a stored change has its id (`Change`).
    rows: dict[uuid.UUID | None, PlannedSessionRow] = {one.id: one for one in read.rows}
    for one in stored_change.after[: len(stored_change.before)]:
        _write(rows[one.id], one)
    change = PlanChange(
        athlete_id=athlete.id,
        plan_id=plan.id,
        made_at=now,
        actor=ATHLETE,
        commands=stored,
        before=[held_to_json(one) for one in stored_change.before],
        after=[held_to_json(one) for one in stored_change.after],
        violations=[
            violation_to_json(one, new)
            for one, new in zip(found.preview.after.violations, found.preview.new, strict=True)
        ],
        token=found.token,
        drafted_by=drafted_by,
        why=why,
    )
    session.add(change)
    session.flush()
    return change


def _write(row: PlannedSessionRow, held: Held) -> None:
    """Set the row's columns of a session to the held session's, by the columns and
    conversions Generate writes (`app.planner.store.row_values`), and its origin, lock
    and status. Its id, its week and the five columns of what was published are not
    set here."""
    for name, value in store.row_values(held.session, held.title).items():
        setattr(row, name, value)
    row.origin = held.origin
    row.locked = held.locked
    row.status = held.status


# --- the history of a week (spec 12.4, step 13 of stage 3) --------------------------------


@dataclass(frozen=True)
class ChangeRead:
    """A stored change as the history of its week reads it.

    `row` is the change as stored and `change` its `before` and `after` read back;
    `reverts` the change it reverts (a change of its own plan), or None; `reverted`
    whether a revert of it stands (`history.reverted` over its plan's changes);
    `newest` whether it is the newest change of the week's current plan. For a change
    of the current plan, `changed_later` says whether a later change also changed one
    of its sessions (`history.changed_later` against the week's sessions now) and
    `refusal` why it takes no revert now, as the command itself refuses it
    (`history.takes_revert`), None when it takes one or when the week's file is not
    installed as it was. A change of an earlier plan takes no revert and says nothing
    of a later change: its plan is read only (decided by the athlete on 2026-12-08,
    step 13 of stage 3).
    """

    row: PlanChange
    change: Change
    reverts: PlanChange | None
    reverted: bool
    changed_later: bool
    newest: bool
    takes_revert: bool
    refusal: RefusalCase | None


@dataclass(frozen=True)
class PlanRead:
    """A plan that generated the week, its generated week's row, whether it is the plan
    the week belongs to now (`current`), and its changes newest first."""

    plan: Plan
    week: PlanWeek
    current: bool
    changes: tuple[ChangeRead, ...]


@dataclass(frozen=True)
class HistoryRead:
    """The history of a generated week: every plan that generated it, newest first, at
    least one, and whether the current plan's methodology file is no longer installed as
    it was (`file_changed`), in which case no change takes a revert."""

    week: Week
    file_changed: bool
    plans: tuple[PlanRead, ...]


def read_history(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    week_start: date,
) -> HistoryRead:
    """The history of the week from `week_start` (`HistoryRead`). Writes nothing and takes
    no lock.

    Raises `Refused` with `NOT_GENERATED` as `read_week` does. A week whose methodology
    file, or for a plan that read a marker goal whose threshold tests' file (step 16
    of stage 3, part 2), is no longer installed as it was still has its history read, since reading
    stored sessions back needs no file; then no change takes a revert. Four queries,
    whatever the number of plans and changes: the plans, their generated weeks, their
    changes and the current week's sessions.

    Each change says what the pure functions of `app.editing.history` say of it, and
    nothing is worked out a second way: whether it takes a revert is asked of the
    command itself, on the week as the commands read it.
    """
    plans = (
        store.plans_of_week(session, athlete.id, week_start)
        if week_of(week_start).first_day == week_start
        else []
    )
    if not plans:
        raise Refused(NOT_GENERATED)
    current = plans[0]
    ids = [plan.id for plan in plans]
    weeks = {
        one.plan_id: one
        for one in session.scalars(
            select(PlanWeek).where(PlanWeek.plan_id.in_(ids), PlanWeek.week_start == week_start)
        )
    }
    changes = _changes_of(session, ids)
    held = _held_of(_rows_of(session, weeks[current.id]))
    current_changes = changes.get(current.id, [])
    stored = _stored_changes(current_changes)
    try:
        methodology: LoadedMethodology | None = _methodology(current, installed, tests)
    except Refused:
        methodology = None
    editing = (
        None
        if methodology is None
        else _editing(
            current,
            weeks[current.id],
            methodology,
            today_of(athlete, now),
            current_changes,
            tests=tests,
        )
    )
    return HistoryRead(
        week=week_of(week_start),
        file_changed=methodology is None,
        plans=tuple(
            PlanRead(
                plan=plan,
                week=weeks[plan.id],
                current=plan is current,
                changes=_changes_read(
                    changes.get(plan.id, []),
                    stored if plan is current else None,
                    held,
                    editing,
                ),
            )
            for plan in plans
        ),
    )


def _changes_read(
    rows: Sequence[PlanChange],
    stored: Mapping[uuid.UUID, Change] | None,
    held: Sequence[Held],
    editing: Editing | None,
) -> tuple[ChangeRead, ...]:
    """A plan's changes, given oldest first, as the history reads them, newest first.

    `stored` is the current plan's changes read back, None for an earlier plan's,
    which are read here and say nothing of the week now; `held` the current week's
    sessions and `editing` what the commands are applied in, None when the file is
    not installed as it was.
    """
    commands = [(one.id, tuple(command_from_json(c) for c in one.commands)) for one in rows]
    reverted = history.reverted(commands)
    by_id = {one.id: one for one in rows}
    found: list[ChangeRead] = []
    for at in range(len(rows) - 1, -1, -1):
        row = rows[at]
        target = history.reverts(commands[at][1])
        change = change_from_json(row.before, row.after) if stored is None else stored[row.id]
        refusal: RefusalCase | None = None
        takes = False
        later = False
        if stored is not None:
            later = history.changed_later(change, held)
            if editing is not None:
                refusal = history.takes_revert(row.id, held, editing)
                takes = refusal is None
        found.append(
            ChangeRead(
                row=row,
                change=change,
                # A revert names a change of its own plan, the only ones it reads.
                reverts=None if target is None else by_id[target],
                reverted=row.id in reverted,
                changed_later=later,
                newest=stored is not None and at == len(rows) - 1,
                takes_revert=takes,
                refusal=refusal,
            )
        )
    return tuple(found)
