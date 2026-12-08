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
from app.athlete.week import week_of
from app.db.models import Athlete, Plan, PlanChange, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import Command, Editing, Held, Origin, Refusal, Status, apply
from app.editing.preview import Checked, Preview, preview, token
from app.editing.stored import command_to_json, held_to_json, violation_to_json
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PhaseName, Sport
from app.planner import store
from app.planner.model import PlannedSession
from app.planner.reads import week_windows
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
    `overrides_between`) and the day a B or C event closes (`event_and_closed`);
    the limits as stored; the fitness and the fatigue of the day before the week
    (`fitness_before`, `fatigue_before`) of the plan's sports up to the series'
    last day; the sessions that stand of the week before (`week_before`); and the
    planned days of the week's row.
    """
    athlete_id = athlete.id
    week = week_of(week_row.week_start)
    overrides = {
        one.day: one.windows
        for one in overrides_between(session, athlete_id, week.first_day, week.last_day)
    }
    _, closed = store.event_and_closed(session, athlete_id, today, week)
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
    plan's sports.
    """
    plan = _plan_of(session, athlete, week_start)
    methodology = _methodology(plan, installed)
    week_row = store.generated_week(session, plan).week
    rows = tuple(
        session.scalars(
            select(PlannedSessionRow)
            .where(PlannedSessionRow.plan_week_id == week_row.id)
            # Ids are UUIDv7, which follow the order the sessions were stored in.
            .order_by(
                PlannedSessionRow.local_date, PlannedSessionRow.start_time, PlannedSessionRow.id
            )
        )
    )
    copy = plan.parameters
    sports = sports_planned(copy)
    today = today_of(athlete, now)
    change = _newest_change(session, plan)
    return WeekToEdit(
        plan=plan,
        week=week_row,
        rows=rows,
        held=tuple(
            _held(row, value) for row, value in zip(rows, store.session_values(rows), strict=True)
        ),
        editing=Editing(
            week=week_of(week_row.week_start),
            today=today,
            methodology=methodology,
            # The table takes only the phases the planner names.
            phase=cast(PhaseName, week_row.phase),
            snapshot=snapshot_from_json(copy["snapshot"]),
            sports=sports,
        ),
        checked=_checked(session, athlete, today, week_row, methodology, sports),
        last_change=None if change is None else change.id,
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
    touched = [at for at in range(given) if found.after[at] != read.held[at]]
    for at in touched:
        _write(read.rows[at], found.after[at])
    added: list[Held] = []
    for one in found.after[given:]:
        row = PlannedSessionRow(id=uuid.uuid7(), plan_week_id=read.week.id)
        _write(row, one)
        session.add(row)
        added.append(dataclasses.replace(one, id=row.id))
    change = PlanChange(
        athlete_id=athlete.id,
        plan_id=plan.id,
        made_at=now,
        actor=ATHLETE,
        commands=stored,
        before=[held_to_json(read.held[at]) for at in touched],
        after=[held_to_json(found.after[at]) for at in touched]
        + [held_to_json(one) for one in added],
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
