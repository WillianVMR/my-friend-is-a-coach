"""The commands that edit a generated week: their preview and their apply (spec 12.2, 16; step 11
of stage 3), and what an edit of a week may hold now (step 12 of stage 3).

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
from app.api.availability import ClockTime, Window
from app.api.calendar import PlannedIntensity, PlannedZone
from app.api.intervals import athlete_id_of
from app.api.plan import PlannedWeek, SessionSnapshot, SportShare, planned_week
from app.api.planned import (
    EditViolation,
    PlanSession,
    change_violations,
    edit_violation,
    held_row,
    session_fields,
)
from app.athlete.availability import by_start, clock_text, clock_time
from app.athlete.inputs import Refused
from app.athlete.thresholds import today_of
from app.athlete.week import week_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete, Plan
from app.db.session import get_session
from app.editing import commands as rules
from app.editing.commands import sentence_of
from app.editing.options import SessionCommand, WeekOptions, options
from app.editing.preview import Preview, Side, changed
from app.editing.store import FILE_CHANGED, CommandsRefused, apply_change, preview_change, read_week
from app.methodology.schema import Methodology, Sport
from app.planner import store
from app.planner.model import Snapshot
from app.validation.violation import Violation
from app.words.door import Sentence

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


class RevertSent(_Command):
    type: Literal["revert_change"]
    # The id of a stored change of the week's current plan; a revert is sent alone.
    change: uuid.UUID


class RegenerateSent(_Command):
    # "Make again": the week made again around what is kept; sent alone, with no other
    # field (step 14 of stage 3).
    type: Literal["regenerate_week"]


class ApplyThresholdSent(_Command):
    # "Apply thresholds": the week set on the thresholds in force, which the server reads;
    # sent alone, naming nothing (R10, a ruling approved with the plan, step 14 of stage 3).
    type: Literal["apply_threshold"]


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
    | AddSent
    | RevertSent
    | RegenerateSent
    | ApplyThresholdSent,
    Field(discriminator="type"),
]


# The ten commands that edit sessions, which the coach may draft (step 9 of stage 4, ruling
# 1): not a revert, a week made again or thresholds applied, which stay Planning's buttons.
# The same shapes as the route takes them.
SessionCommandSent = Annotated[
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


def editor_command(sent: CommandSent) -> rules.Command:
    """The editor's command of a command as sent: the one reading of it, for this route and
    the coach's drafts of a change (step 9 of stage 4)."""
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
        case RevertSent():
            return rules.RevertChange(change=sent.change)
        case RegenerateSent():
            return rules.RegenerateWeek()
        case ApplyThresholdSent():
            return rules.ApplyThreshold()


# --- what is answered -----------------------------------------------------------------------


class EditedSession(PlanSession):
    """A session as a preview shows it: the fields of `PlanSession`, its id null for a
    session the change adds."""

    id: uuid.UUID | None  # type: ignore[assignment]
    # Whether the change touches it, as `app.editing.preview.changed` says: before
    # the change, a session it moves, alters or takes away; after it, one it adds or
    # alters.
    changed: bool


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


class ThresholdsApplied(BaseModel):
    """The thresholds a preview of "Apply thresholds" sets the week from and to (R14, a
    ruling approved with the plan, step 14 of stage 3), each as a plan's snapshot holds
    them; the store's read, worked out by nothing here."""

    # The week's thresholds: those of the newest applied change not reverted, else
    # the plan's.
    before: SessionSnapshot
    # The thresholds in force today for the plan's sports.
    after: SessionSnapshot


class CommandsPreview(BaseModel):
    # Sent back with the same commands, it applies them while the week is as shown.
    token: str
    before: PreviewSide
    after: PreviewSide
    # For a list that is one `apply_threshold`, the thresholds before and after; null
    # for every other preview.
    thresholds: ThresholdsApplied | None


class CommandsApplied(BaseModel):
    # The id of the change stored.
    change: uuid.UUID
    # The week as GET /plan/weeks answers it now.
    week: PlannedWeek
    # The rules the week breaks after the change, as the change keeps them.
    violations: list[EditViolation]


class EditDay(BaseModel):
    """A day of the week: whether a session may still be put on it, and its windows as
    stored now, by start, as the availability routes answer a window."""

    date: date
    # Not before today on the athlete's calendar.
    open: bool
    windows: list[Window]


class EditSessionOptions(BaseModel):
    """A listed session and the commands it takes now."""

    id: uuid.UUID
    # The commands' own `type`s, in the order of spec 12.1's table.
    takes: list[SessionCommand]
    # The lengths in seconds it may be resized to, five minutes apart; null unless
    # it takes `resize_session`.
    lengths: list[int] | None
    # How many levels its template has; null unless it takes `change_level`.
    levels: int | None


class EditTemplate(BaseModel):
    """A template a replace or an add may name."""

    id: str
    name: Sentence
    sport: Sport
    key: bool
    # How many levels it has; null for a key template without levels, for an easy one
    # and for the benchmark ride.
    levels: int | None
    # An easy template's lengths in seconds, five minutes apart; null for a key one,
    # whose level sets its length, and for the benchmark ride, which is always the same
    # session: not key, with neither levels nor lengths (step B2).
    lengths: list[int] | None


class EditOptions(BaseModel):
    """What an edit of a generated week may hold now. The screen offers only what is listed
    and decides nothing by a date, a status or a key flag itself (a ruling approved with
    the plan of step 12 of stage 3)."""

    week_start: date
    week_end: date
    # Why the week takes no edit, its fixed sentence; null when it takes one. When
    # it is set, the lists below are empty and `adds` is false.
    refused: Sentence | None
    # The week's seven days, Monday first.
    days: list[EditDay]
    # The listed sessions, a skipped one included, in the order GET /plan/weeks
    # lists them.
    sessions: list[EditSessionOptions]
    # Keys first, then easy ones, each in the methodology file's order.
    templates: list[EditTemplate]
    # A session can be added: a day is open and there is a template.
    adds: bool
    # The week can be made again ("Make again", `regenerate_week`), and its sessions
    # set on the thresholds in force ("Apply thresholds", `apply_threshold`), as the
    # commands themselves say (step 14 of stage 3); both false when `refused` is set.
    regenerates: bool
    applies_thresholds: bool
    # The week can be adapted ("Adapt the rest of this week", step 8 of stage 4): it is
    # generated and holds today on the athlete's calendar; false when `refused` is set.
    adapts: bool


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet, the week has not been generated, its methodology file"
            " is no longer installed as it was, or, for an apply, the week is no longer as"
            " it was previewed; the sentence says which"
        )
    },
    422: {
        "description": (
            "A command cannot be applied, or a week made again cannot be built; the sentence"
            " says why"
        )
    },
}


@router.post("/commands/preview", responses=_REFUSALS)
def preview_commands(said: PreviewSent, request: Request) -> CommandsPreview:
    """The week before and after the commands, applied in order, and the token that applies
    them. Writes nothing."""
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
        if athlete is None:
            raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
        with editor_refusals():
            found = preview_change(
                session,
                athlete,
                request.app.state.methodologies,
                request.app.state.threshold_tests,
                request.app.state.clock(),
                said.week_start,
                [editor_command(one) for one in said.commands],
                benchmarks=request.app.state.benchmarks,
            )
        week_id = found.read.week.id
        editing = found.read.editing
        # The plan's file is installed as it was, or the store refused: a session says
        # its double threshold day (double-threshold days, stage 3).
        phase = editing.methodology.phase(editing.phase)
        applies = len(said.commands) == 1 and isinstance(said.commands[0], ApplyThresholdSent)
        sides = preview_sides(found.preview, week_id, phase)
        return CommandsPreview(
            token=found.token,
            before=sides[0],
            after=sides[1],
            # The store read the thresholds in force for every week it read.
            thresholds=ThresholdsApplied(
                before=_snapshot(editing.snapshot), after=_snapshot(editing.thresholds)
            )
            if applies and editing.thresholds is not None
            else None,
        )


@router.post("/commands/apply", responses=_REFUSALS)
def apply_commands(said: ApplySent, request: Request) -> CommandsApplied:
    """Apply the commands to the week and store the change. The same apply sent twice
    stores one change and answers it both times.

    A rule the week breaks warns and never blocks (decided by the athlete on
    2026-12-07): the change is stored with the violations after it.
    """
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            now = request.app.state.clock()
            with editor_refusals():
                change = apply_change(
                    session,
                    athlete,
                    request.app.state.methodologies,
                    request.app.state.threshold_tests,
                    now,
                    said.week_start,
                    [editor_command(one) for one in said.commands],
                    said.token,
                    benchmarks=request.app.state.benchmarks,
                )
            plan = session.get_one(Plan, change.plan_id)
            today = today_of(athlete, now)
        return CommandsApplied(
            change=change.id,
            week=planned_week(
                store.generated_week(session, plan),
                request.app.state.methodologies,
                today=today,
            ),
            violations=change_violations(change),
        )


_OPTIONS_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet or the week has not been generated; the sentence says which"
        )
    },
}


@router.get("/commands/options", responses=_OPTIONS_REFUSALS)
def get_edit_options(
    week_start: date,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> EditOptions:
    """What an edit of the week from `week_start` may hold now. Writes nothing and takes no
    lock.

    The week is read as the commands read it (`read_week`), and the options are the
    commands' own checks (`app.editing.options`). A week no plan generated is the
    commands' 409, and so is no athlete. A week whose methodology file is not
    installed as it was answers with that sentence in `refused` and nothing to
    offer, so the screen says in place why the week takes no edit.
    """
    if athlete is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
    try:
        read = read_week(
            session,
            athlete,
            request.app.state.methodologies,
            request.app.state.threshold_tests,
            request.app.state.clock(),
            week_start,
            benchmarks=request.app.state.benchmarks,
        )
    except Refused as refused:
        if refused.sentence != FILE_CHANGED:
            raise HTTPException(
                status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")
            ) from None
        # The plan was found, so `week_start` is the Monday of a week generated.
        week = week_of(week_start)
        return EditOptions(
            week_start=week.first_day,
            week_end=week.last_day,
            refused=FILE_CHANGED.removesuffix("."),
            days=[],
            sessions=[],
            templates=[],
            adds=False,
            regenerates=False,
            applies_thresholds=False,
            adapts=False,
        )
    found = options(read.held, read.editing, read.checked.context.windows)
    first_day, last_day = read.editing.week.first_day, read.editing.week.last_day
    return _edit_options(
        first_day, last_day, found, adapts=first_day <= read.editing.today <= last_day
    )


def _edit_options(
    first_day: date, last_day: date, found: WeekOptions, *, adapts: bool
) -> EditOptions:
    return EditOptions(
        week_start=first_day,
        week_end=last_day,
        refused=None,
        days=[
            EditDay(
                date=one.day,
                open=one.open,
                windows=[
                    Window(
                        start=clock_text(window.start),
                        end=clock_text(window.end),
                        # Ordered bike, run, swim by `by_start`; null for any sport.
                        sports=None if window.sports is None else list(window.sports),
                    )
                    for window in by_start(one.windows)
                ],
            )
            for one in found.days
        ],
        sessions=[
            EditSessionOptions(
                id=one.id,
                takes=list(one.takes),
                lengths=None if one.lengths is None else list(one.lengths),
                levels=one.levels,
            )
            for one in found.sessions
        ],
        templates=[
            EditTemplate(
                id=one.id,
                name=one.name,
                sport=one.sport,
                key=one.key,
                levels=one.levels,
                lengths=None if one.lengths is None else list(one.lengths),
            )
            for one in found.templates
        ],
        adds=found.adds,
        regenerates=found.regenerates,
        applies_thresholds=found.applies_thresholds,
        adapts=adapts,
    )


def _snapshot(snapshot: Snapshot) -> SessionSnapshot:
    return SessionSnapshot(
        ftp=snapshot.ftp,
        lthr=snapshot.lthr,
        threshold_pace=snapshot.threshold_pace,
        css=snapshot.css,
        # Held only for a plan whose file reads it (the Norwegian step of stage 3).
        run_lthr=snapshot.run_lthr,
    )


# --- turning the store's answers into HTTP --------------------------------------------------


@contextmanager
def editor_refusals() -> Iterator[None]:
    """A refusal of the store as a 409 and one of the commands as a 422, each with its
    fixed sentence and no full stop at its end, as the other refusals of the
    application. A command's sentence is `sentence_of`'s, so a week made again that the
    week builder refused says the builder's own sentence (step 14 of stage 3)."""
    try:
        yield
    except Refused as refused:
        raise HTTPException(status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")) from None
    except CommandsRefused as refused:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, sentence_of(refused.refusal)
        ) from None


def _violations(violations: Sequence[Violation], new: Sequence[bool]) -> list[EditViolation]:
    return [
        edit_violation(one.where, one.invariant, one.case, one.sentence, is_new)
        for one, is_new in zip(violations, new, strict=True)
    ]


def preview_sides(
    found: Preview, week_id: uuid.UUID, phase: Methodology
) -> tuple[PreviewSide, PreviewSide]:
    """The week before a change and after it as `POST /commands/preview` answers them, of the
    week's row `week_id` and its phase of the plan's file: the one making of both, which the
    coach's drafts of a change ask too (step 9 of stage 4), so the two cannot differ."""
    before = found.before
    after = found.after
    return (
        # Nothing is new before the change.
        _side(
            before,
            week_id,
            (False,) * len(before.violations),
            changed(before.sessions, after.sessions),
            phase,
        ),
        _side(after, week_id, found.new, changed(after.sessions, before.sessions), phase),
    )


def _side(
    side: Side,
    week_id: uuid.UUID,
    new: Sequence[bool],
    touched: Sequence[bool],
    phase: Methodology,
) -> PreviewSide:
    rows = [held_row(one, week_id) for one in side.sessions]
    # A session of a side is warned by that side's own violations (a ruling of step 12
    # of stage 3): the week after the change is marked as it will be stored.
    places = [one.where for one in side.violations]
    return PreviewSide(
        sessions=[
            EditedSession.model_validate(
                {**session_fields(row, rows, places, phase), "changed": is_it}
            )
            for row, is_it in zip(rows, touched, strict=True)
        ],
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
