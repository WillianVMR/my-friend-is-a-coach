"""What the rules that adapt the week under way read (spec 13.2; step 8 of stage 4).

The rules are pure (`app.adaptation.inweek`); this gathers their inputs from the week as
an edit reads it (`app.editing.store.read_week`) and one query of the plan's changes,
and hands them the editor as their judge (ruling 5). It writes nothing.
"""

import dataclasses
from collections.abc import Sequence
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.inweek import Adaptation, Judge, WeekNow, adapt, is_made_up
from app.athlete.preferences import stored_preferences
from app.db.models import Athlete, PlanChange
from app.editing.commands import Command, Refusal, apply
from app.editing.history import reverted
from app.editing.preview import preview
from app.editing.store import ENGINE, Proposed, WeekToEdit
from app.editing.stored import command_from_json


def adapting(read: WeekToEdit) -> WeekToEdit:
    """The week read, its editing holding the week's standing sessions of days before today
    that no activity carried out (`Editing.not_done`): the sessions the rules may mark
    skipped as they make a key session up. Only this read fills it."""
    editing = read.editing
    not_done = frozenset(
        one.id
        for one in read.held
        if one.id is not None
        and one.status == "planned"
        and one.session.day < editing.today
        and one.id not in editing.trained
    )
    return dataclasses.replace(read, editing=dataclasses.replace(editing, not_done=not_done))


def judge(read: WeekToEdit) -> Judge:
    """Whether commands pass on the week read: the editor applies them without a refusal and
    its preview of them marks no violation new (ruling 5), as `POST /commands/preview`
    would show them."""

    def passes(commands: Sequence[Command]) -> bool:
        after = apply(read.held, commands, read.editing)
        if isinstance(after, Refusal):
            return False
        return not any(preview(read.held, after, read.checked).new)

    return passes


def made_up(session: Session, read: WeekToEdit) -> bool:
    """Whether the week's plan holds a change the engine drafted that made a key session up
    (`is_made_up`) and is not reverted (`app.editing.history.reverted`): one query."""
    changes = list(
        session.scalars(
            select(PlanChange)
            .where(PlanChange.plan_id == read.plan.id)
            .order_by(PlanChange.made_at, PlanChange.id)
        )
    )
    commands = [
        (one.id, tuple(command_from_json(command) for command in one.commands)) for one in changes
    ]
    gone = reverted(commands)
    editing = read.editing
    keys = [one.id for one in editing.methodology.phase(editing.phase).key_sessions.templates]
    return any(
        one.drafted_by == ENGINE and one.id not in gone and is_made_up(stated, keys)
        for one, (_, stated) in zip(changes, commands, strict=True)
    )


def week_now(
    session: Session, athlete: Athlete, read: WeekToEdit, now: datetime, *, red: bool
) -> WeekNow:
    """The week under way as the rules read it, from the week read, the time on the
    athlete's clock and whether readiness is red (the Calendar's reading, the caller's)."""
    rebuild = read.editing.rebuild
    return WeekNow(
        held=read.held,
        editing=read.editing,
        windows=read.checked.context.windows,
        now=now.astimezone(ZoneInfo(athlete.timezone)).time().replace(tzinfo=None),
        red=red,
        # The week to make again holds the preferences as stored now (`read_week`).
        preferences=stored_preferences(session, athlete.id)
        if rebuild is None
        else rebuild.preferences,
        made_up=made_up(session, read),
    )


def adapted(
    session: Session, athlete: Athlete, read: WeekToEdit, now: datetime, *, red: bool
) -> Adaptation:
    """The rules on the week read (`adapting`). Writes nothing."""
    week = adapting(read)
    return adapt(week_now(session, athlete, week, now, red=red), judge(week))


def proposed(
    session: Session, athlete: Athlete, read: WeekToEdit, now: datetime, *, red: bool
) -> Proposed:
    """The change the rules propose on the week read, with the sentence it is stored with as
    its reason, or None: what the apply works out again (`app.editing.store.use_engine`)."""
    found = adapted(session, athlete, read, now, red=red).proposal
    return None if found is None else (adapting(read), found.commands, found.sentence)
