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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.availability import overrides_between, stored_limits, stored_week
from app.athlete.inputs import Refused, lock_athlete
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
    apply,
    change_of,
)
from app.editing.preview import Checked, Preview, preview, token
from app.editing.stored import (
    change_from_json,
    command_from_json,
    command_to_json,
    held_to_json,
    violation_to_json,
)
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PhaseName, Sport
from app.planner import store
from app.planner.model import PlannedSession
from app.planner.reads import week_span, week_windows
from app.planner.stored import snapshot_from_json, sports_planned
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


def _newest_change(session: Session, plan: Plan) -> PlanChange | None:
    """The plan's newest change: the latest `made_at`, then the greater id; or None."""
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
    then the smaller id, so the last is the newest as `_newest_change` reads it. A plan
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


def _editing(
    plan: Plan,
    week_row: PlanWeek,
    methodology: LoadedMethodology,
    today: date,
    changes: Mapping[uuid.UUID, Change],
) -> Editing:
    """What the commands are applied in, for the plan's generated week."""
    copy = plan.parameters
    return Editing(
        week=week_of(week_row.week_start),
        today=today,
        methodology=methodology,
        # The table takes only the phases the planner names.
        phase=cast(PhaseName, week_row.phase),
        snapshot=snapshot_from_json(copy["snapshot"]),
        sports=sports_planned(copy),
        changes=changes,
    )


def _methodology(plan: Plan, installed: Mapping[str, LoadedMethodology]) -> LoadedMethodology:
    """The installed methodology the plan was made with; `FILE_CHANGED` when none is
    installed under its id or the installed one has another hash."""
    loaded = installed.get(plan.methodology_id)
    if loaded is None or loaded.sha256 != plan.methodology_hash:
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


def _checked(
    session: Session,
    athlete: Athlete,
    today: date,
    week_row: PlanWeek,
    methodology: LoadedMethodology,
    sports: tuple[Sport, ...],
) -> Checked:
    """What the week is judged against, as stored now and as Generate reads it for this
    week today, not as the plan's copy holds it.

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


def read_week(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    now: datetime,
    week_start: date,
) -> WeekToEdit:
    """The week from `week_start` as an edit reads it (`WeekToEdit`).

    Raises `Refused` with `NOT_GENERATED` when no plan generated that week, and
    with `FILE_CHANGED` when the plan's methodology file is not installed as it
    was. `editing` holds the week, today on the athlete's calendar, the plan's
    methodology, the week's phase, the snapshot of the plan's copy of the inputs
    (the thresholds the week was made with, decided by the athlete) and the
    plan's sports, and `changes` every stored change of the plan by id, which a revert
    reads (step 13 of stage 3).
    """
    plan = _plan_of(session, athlete, week_start)
    methodology = _methodology(plan, installed)
    week_row = store.generated_week(session, plan).week
    rows = _rows_of(session, week_row)
    today = today_of(athlete, now)
    changes = _changes_of(session, [plan.id]).get(plan.id, [])
    editing = _editing(plan, week_row, methodology, today, _stored_changes(changes))
    return WeekToEdit(
        plan=plan,
        week=week_row,
        rows=rows,
        held=_held_of(rows),
        editing=editing,
        checked=_checked(session, athlete, today, week_row, methodology, editing.sports),
        # The newest is the last, as `_newest_change` reads it.
        last_change=changes[-1].id if changes else None,
    )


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
    now: datetime,
    week_start: date,
    commands: Sequence[Command],
) -> Previewed:
    """The preview of the commands on the week from `week_start`, and its token.

    Takes no lock and writes nothing. Raises `Refused` as `read_week` does, and
    `CommandsRefused` when the commands cannot be applied.
    """
    return _previewed(read_week(session, athlete, installed, now, week_start), commands)


def apply_change(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    now: datetime,
    week_start: date,
    commands: Sequence[Command],
    sent_token: str,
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
    newest = _newest_change(session, plan)
    if newest is not None and newest.token == sent_token and newest.commands == stored:
        return newest
    found = _previewed(read_week(session, athlete, installed, now, week_start), commands)
    if found.token != sent_token:
        raise Refused(NOT_AS_PREVIEWED)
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
    now: datetime,
    week_start: date,
) -> HistoryRead:
    """The history of the week from `week_start` (`HistoryRead`). Writes nothing and takes
    no lock.

    Raises `Refused` with `NOT_GENERATED` as `read_week` does. A week whose methodology
    file is no longer installed as it was still has its history read, since reading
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
        methodology: LoadedMethodology | None = _methodology(current, installed)
    except Refused:
        methodology = None
    editing = (
        None
        if methodology is None
        else _editing(current, weeks[current.id], methodology, today_of(athlete, now), stored)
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
