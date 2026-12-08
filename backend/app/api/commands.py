"""The commands that edit a generated week: their preview and their apply (spec 12.2, 16; step 11
of stage 3).

What a change reads, works out and stores is `app.editing.store`'s; here it
becomes answers. A session goes out with the fields of `PlanSession`, through
`session_fields`, so it looks the same on every route; a week applied goes out
as `GET /plan/weeks` answers one (`planned_week`). Every number is one the
planner or the store worked out, so the frontend formats and computes nothing
(decisions D1 and D2). An edit sends nothing to Intervals.icu.
"""

import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.availability import ClockTime
from app.api.calendar import PlannedIntensity, PlannedZone
from app.api.plan import PlannedWeek, SportShare, planned_week
from app.api.planned import PlanSession, session_fields
from app.athlete.availability import clock_text, clock_time
from app.athlete.inputs import Refused, the_athlete
from app.auth.session import require_session
from app.db.models import Plan, PlanChange
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing import commands as rules
from app.editing.commands import SENTENCES, Held
from app.editing.preview import Side
from app.editing.store import CommandsRefused, apply_change, preview_change
from app.editing.stored import violation_from_json
from app.planner import store
from app.planner.store import row_values
from app.validation.violation import Violation, Where

router = APIRouter(prefix="/api/v1", tags=["commands"], dependencies=[Depends(require_session)])


# --- what is sent ---------------------------------------------------------------------------


class _Command(BaseModel):
    # A field the command does not have is refused, not ignored.
    model_config = ConfigDict(extra="forbid")


class MoveSent(_Command):
    type: Literal["move_session"]
    session: uuid.UUID
    day: date
    # "HH:MM" on the athlete's own clock, read as a window's start is.
    start: ClockTime


class SwapSent(_Command):
    type: Literal["swap_sessions"]
    one: uuid.UUID
    other: uuid.UUID


class ReplaceSent(_Command):
    type: Literal["replace_session"]
    session: uuid.UUID
    template: str
    # The index of one of the template's levels; none for its first, or for a
    # template without levels.
    level: int | None = None


class ResizeSent(_Command):
    type: Literal["resize_session"]
    session: uuid.UUID
    seconds: int


class ChangeLevelSent(_Command):
    type: Literal["change_level"]
    session: uuid.UUID
    level: int


class SkipSent(_Command):
    type: Literal["skip_session"]
    session: uuid.UUID


class DeleteSent(_Command):
    type: Literal["delete_session"]
    session: uuid.UUID


class LockSent(_Command):
    type: Literal["lock_session"]
    session: uuid.UUID


class UnlockSent(_Command):
    type: Literal["unlock_session"]
    session: uuid.UUID


class AddSent(_Command):
    type: Literal["add_session"]
    day: date
    start: ClockTime
    template: str
    level: int | None = None
    # The length of an easy session; none for a key session, whose level sets it.
    seconds: int | None = None


CommandSent = Annotated[
    MoveSent
    | SwapSent
    | ReplaceSent
    | ResizeSent
    | ChangeLevelSent
    | SkipSent
    | DeleteSent
    | LockSent
    | UnlockSent
    | AddSent,
    Field(discriminator="type"),
]


class PreviewSent(BaseModel):
    # The Monday of the week generated.
    week_start: date
    # Applied in order; at least one.
    commands: Annotated[list[CommandSent], Field(min_length=1)]


class ApplySent(PreviewSent):
    # The token of the preview the athlete saw.
    token: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def _command(sent: CommandSent) -> rules.Command:
    match sent:
        case MoveSent():
            return rules.MoveSession(
                session=sent.session, day=sent.day, start=clock_time(sent.start)
            )
        case SwapSent():
            return rules.SwapSessions(one=sent.one, other=sent.other)
        case ReplaceSent():
            return rules.ReplaceSession(
                session=sent.session, template=sent.template, level=sent.level
            )
        case ResizeSent():
            return rules.ResizeSession(session=sent.session, seconds=sent.seconds)
        case ChangeLevelSent():
            return rules.ChangeLevel(session=sent.session, level=sent.level)
        case SkipSent():
            return rules.SkipSession(session=sent.session)
        case DeleteSent():
            return rules.DeleteSession(session=sent.session)
        case LockSent():
            return rules.LockSession(session=sent.session)
        case UnlockSent():
            return rules.UnlockSession(session=sent.session)
        case AddSent():
            return rules.AddSession(
                day=sent.day,
                start=clock_time(sent.start),
                template=sent.template,
                level=sent.level,
                seconds=sent.seconds,
            )


# --- what is answered -----------------------------------------------------------------------


class EditedSession(PlanSession):
    """A session as a preview shows it: the fields of `PlanSession`, its id null for a
    session the change adds."""

    id: uuid.UUID | None  # type: ignore[assignment]


class EditViolation(BaseModel):
    """A rule the week breaks, with its case's fixed sentence."""

    invariant: str
    case: str
    sentence: str
    # Where it is: a day and a session's start ("HH:MM"), each null for a
    # violation of the whole week or of the day.
    day: date | None
    start: str | None
    # Not broken before the change at the same place; always false before it.
    new: bool


class PreviewSide(BaseModel):
    """The week before the change or after it."""

    # The listed sessions by day and start, a skipped one marked.
    sessions: list[EditedSession]
    # The sessions that stand, added up as GET /plan/weeks adds them.
    load: float
    seconds: int
    by_sport: list[SportShare]
    # The zones with their shares against the week's phase, as the Calendar
    # gives a generated week's; null in a week of no planned time.
    intensity: PlannedIntensity | None
    # On the week's Sunday, projected from the day before the week over what
    # is planned.
    fitness: float
    fatigue: float
    form: float
    violations: list[EditViolation]


class CommandsPreview(BaseModel):
    # Sent back with the same commands, it applies them while the week is as shown.
    token: str
    before: PreviewSide
    after: PreviewSide


class CommandsApplied(BaseModel):
    # The id of the change stored.
    change: uuid.UUID
    # The week as GET /plan/weeks answers it now.
    week: PlannedWeek
    # The rules the week breaks after the change, as the change keeps them.
    violations: list[EditViolation]


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet, the week has not been generated, its methodology file"
            " is no longer installed as it was, or, for an apply, the week is no longer as"
            " it was previewed; the sentence says which"
        )
    },
    422: {"description": "A command cannot be applied; the sentence says why"},
}


@router.post("/commands/preview", responses=_REFUSALS)
def preview_commands(said: PreviewSent, request: Request) -> CommandsPreview:
    """The week before and after the commands, applied in order, and the token that applies
    them. Writes nothing."""
    with Session(request.app.state.engine) as session:
        athlete = the_athlete(session)
        if athlete is None:
            raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
        with _refusals():
            found = preview_change(
                session,
                athlete,
                request.app.state.methodologies,
                request.app.state.clock(),
                said.week_start,
                [_command(one) for one in said.commands],
            )
        week_id = found.read.week.id
        before = found.preview.before
        return CommandsPreview(
            token=found.token,
            # Nothing is new before the change.
            before=_side(before, week_id, (False,) * len(before.violations)),
            after=_side(found.preview.after, week_id, found.preview.new),
        )


@router.post("/commands/apply", responses=_REFUSALS)
def apply_commands(said: ApplySent, request: Request) -> CommandsApplied:
    """Apply the commands to the week and store the change. The same apply sent twice
    stores one change and answers it both times.

    A rule the week breaks warns and never blocks (decided by the athlete on
    2026-12-07): the change is stored with the violations after it.
    """
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = the_athlete(session)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            with _refusals():
                change = apply_change(
                    session,
                    athlete,
                    request.app.state.methodologies,
                    request.app.state.clock(),
                    said.week_start,
                    [_command(one) for one in said.commands],
                    said.token,
                )
            plan = session.get_one(Plan, change.plan_id)
        return CommandsApplied(
            change=change.id,
            week=planned_week(store.generated_week(session, plan), request.app.state.methodologies),
            violations=_stored_violations(change),
        )


# --- turning the store's answers into HTTP --------------------------------------------------


@contextmanager
def _refusals() -> Iterator[None]:
    """A refusal of the store as a 409 and one of the commands as a 422, each with its
    fixed sentence and no full stop at its end, as the other refusals of the
    application."""
    try:
        yield
    except Refused as refused:
        raise HTTPException(status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")) from None
    except CommandsRefused as refused:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, SENTENCES[refused.refusal.case]
        ) from None


def _row(held: Held, week_id: uuid.UUID) -> PlannedSessionRow:
    """A held session as a row built in memory and never added to the database session,
    so `session_fields` and `brick_of` describe it as they describe a stored one."""
    return PlannedSessionRow(
        id=held.id,
        plan_week_id=week_id,
        **row_values(held.session, held.title),
        origin=held.origin,
        locked=held.locked,
        status=held.status,
    )


def _where(where: Where, invariant: str, case: str, sentence: str, new: bool) -> EditViolation:
    return EditViolation(
        invariant=invariant,
        case=case,
        sentence=sentence,
        day=where.day,
        start=None if where.start is None else clock_text(where.start),
        new=new,
    )


def _violations(violations: Sequence[Violation], new: Sequence[bool]) -> list[EditViolation]:
    return [
        _where(one.where, one.invariant, one.case, one.sentence, is_new)
        for one, is_new in zip(violations, new, strict=True)
    ]


def _stored_violations(change: PlanChange) -> list[EditViolation]:
    found = [violation_from_json(one) for one in change.violations]
    return [_where(one.where, one.invariant, one.case, one.sentence, one.new) for one in found]


def _side(side: Side, week_id: uuid.UUID, new: Sequence[bool]) -> PreviewSide:
    rows = [_row(one, week_id) for one in side.sessions]
    return PreviewSide(
        sessions=[EditedSession.model_validate(session_fields(row, rows)) for row in rows],
        load=side.load,
        seconds=side.seconds,
        by_sport=[
            SportShare(sport=one.sport, seconds=one.seconds, load=one.load, share=one.share)
            for one in side.by_sport
        ],
        # The plan's methodology file is installed as it was, or the store refused:
        # the target is always shown.
        intensity=None
        if side.shares is None
        else PlannedIntensity(
            zones=[
                PlannedZone(
                    zone=one.zone,
                    seconds=one.seconds,
                    share=one.share,
                    target=one.target,
                    min=one.min,
                    max=one.max,
                    verdict=one.verdict,
                )
                for one in side.shares
            ],
            no_target=None,
        ),
        fitness=side.fitness,
        fatigue=side.fatigue,
        form=side.form,
        violations=_violations(side.violations, new),
    )
