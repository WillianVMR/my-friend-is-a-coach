"""Adapt the rest of this week: its preview and its apply (spec 13.2, 16; step 8 of stage 4).

- `POST /adaptation/week/preview`: what the rules of `app.adaptation.inweek` found in
  the week under way, the one change they propose with the editor's own preview of
  it, what is left for another press, and readiness. Writes nothing.
- `POST /adaptation/week/apply`: the proposal worked out again and stored as the
  editor stores a change, by the athlete, drafted by the engine, with the rule's
  sentence as its reason; refused with the editor's sentence when the week is no
  longer as previewed.

Only the week under way is adapted. Nothing is sent to Intervals.icu. Readiness is
decision support: its label goes with it (R16).
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from app.adaptation.inweek import AGAIN, NOTHING, Change, Found, Note, Rule
from app.adaptation.inweek_reads import adapted, adapting, proposed
from app.api.athlete import NO_ATHLETE
from app.api.calendar import Readiness, readiness_on
from app.api.commands import (
    AddSent,
    CommandsApplied,
    CommandSent,
    CommandsPreview,
    MoveSent,
    RegenerateSent,
    ReplaceSent,
    SkipSent,
    editor_refusals,
    preview_sides,
)
from app.api.intervals import athlete_id_of
from app.api.plan import planned_week
from app.api.planned import change_violations
from app.athlete.availability import clock_text
from app.athlete.thresholds import today_of
from app.athlete.week import week_of
from app.auth.session import require_session
from app.db.models import Athlete, Plan
from app.editing.commands import (
    AddSession,
    Command,
    MoveSession,
    RegenerateWeek,
    ReplaceSession,
    SkipSession,
)
from app.editing.store import Previewed, WeekToEdit, previewed, read_week, use_engine
from app.planner import store as planner_store
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/adaptation/week",
    tags=["adaptation"],
    dependencies=[Depends(require_session)],
)

# The fixed sentence of a week that is not the week under way.
NOT_THIS_WEEK = "Only the week under way can be adapted"


# --- what is sent ---------------------------------------------------------------------------


class AdaptSent(BaseModel):
    # The Monday of the week under way.
    week_start: date


class AdaptApplySent(AdaptSent):
    # The token of the preview the athlete saw.
    token: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


# --- what is answered -----------------------------------------------------------------------


class WeekFound(BaseModel):
    """What a rule found, with its note's fixed sentence."""

    rule: Rule
    case: Note
    sentence: Sentence
    # The session it speaks of, its day and its title; all three null for a note of
    # no session (`red_no_key`).
    session: uuid.UUID | None
    day: date | None
    title: Sentence | None


class WeekProposal(BaseModel):
    """The one change proposed, as the editor's commands and the editor's own preview."""

    rule: Rule
    case: Change
    # The change's fixed sentence, stored as its reason when it is applied.
    sentence: Sentence
    # As `POST /commands/preview` takes them; at least one.
    commands: Annotated[list[CommandSent], Field(min_length=1)]
    # As `POST /commands/preview` answers them; its token is the one the apply sends.
    preview: CommandsPreview


class WeekAdaptation(BaseModel):
    """What adapting the week under way would do now (POST /adaptation/week/preview)."""

    week_start: date
    week_end: date
    # Today on the athlete's calendar, a day of the week.
    today: date
    # As the Calendar answers it, its label included (R16).
    readiness: Readiness
    # Every rule's findings, in the order of the rules, then of the week.
    found: list[WeekFound]
    # The first change a rule proposes, in the order of the rules; null when none does.
    proposal: WeekProposal | None
    # The fixed sentence said when there is no proposal; null when there is one.
    nothing: Sentence | None
    # The rules after the proposal's that would propose a change too, in their order;
    # empty with no proposal.
    waiting: list[Rule]
    # The fixed sentence that says to adapt again; null when `waiting` is empty.
    again: Sentence | None


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet, the week is not the week under way, it has not been"
            " generated, its methodology file is no longer installed as it was, or, for an"
            " apply, the week is no longer as it was previewed; the sentence says which"
        )
    },
    422: {
        "description": (
            "The change proposed cannot be applied, or a week made again cannot be built;"
            " the sentence says why"
        )
    },
}


@router.post("/preview", responses=_REFUSALS)
def preview_adaptation(said: AdaptSent, request: Request) -> WeekAdaptation:
    """What the rules find in the week under way and the one change they propose, with the
    editor's preview of it. Writes nothing and takes no lock.

    Refused in this order: no athlete; a week that is not the week under way
    (`NOT_THIS_WEEK`); then as the editor refuses (`read_week`): a week not generated, a
    methodology file no longer installed as it was. A proposal the editor cannot apply,
    such as a week that cannot be made again, is the editor's own 422.
    """
    state = request.app.state
    athlete_id = athlete_id_of(request)
    with Session(state.engine) as session:
        athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
        if athlete is None:
            raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
        now = state.clock()
        today = today_of(athlete, now)
        _this_week(said.week_start, today)
        readiness = readiness_on(session, athlete.id, today)
        with editor_refusals():
            read = read_week(
                session, athlete, state.methodologies, state.threshold_tests, now, said.week_start
            )
            found = adapted(session, athlete, read, now, red=readiness.state == "red")
            proposal = found.proposal
            # Previewed on the week the rules read: a key session not done may be skipped.
            shown = None if proposal is None else previewed(adapting(read), proposal.commands)
        week = read.editing.week
        return WeekAdaptation(
            week_start=week.first_day,
            week_end=week.last_day,
            today=today,
            readiness=readiness,
            found=[_found(one) for one in found.found],
            proposal=None
            if proposal is None or shown is None
            else WeekProposal(
                rule=proposal.rule,
                case=proposal.case,
                sentence=proposal.sentence,
                commands=[sent_of(one) for one in proposal.commands],
                preview=_preview(read, shown),
            ),
            nothing=NOTHING if proposal is None else None,
            waiting=list(found.waiting),
            again=AGAIN if found.waiting else None,
        )


@router.post("/apply", responses=_REFUSALS)
def apply_adaptation(said: AdaptApplySent, request: Request) -> CommandsApplied:
    """The change proposed, worked out again and stored as the editor stores a change, by
    the athlete, drafted by the engine with its sentence as its reason. The same apply
    sent twice stores one change and answers it both times.

    Refused as the preview is, and with the editor's `NOT_AS_PREVIEWED` when the rules
    propose nothing now or a change whose token is not the one sent. A rule the week
    breaks after the change warns and never blocks, as for every change.
    """
    state = request.app.state
    athlete_id = athlete_id_of(request)
    with Session(state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            now = state.clock()
            today = today_of(athlete, now)
            _this_week(said.week_start, today)
            red = readiness_on(session, athlete.id, today).state == "red"
            known = athlete
            with editor_refusals():
                change = use_engine(
                    session,
                    athlete,
                    state.methodologies,
                    state.threshold_tests,
                    now,
                    said.week_start,
                    said.token,
                    lambda read: proposed(session, known, read, now, red=red),
                )
            plan = session.get_one(Plan, change.plan_id)
        return CommandsApplied(
            change=change.id,
            week=planned_week(
                planner_store.generated_week(session, plan), state.methodologies, today=today
            ),
            violations=change_violations(change),
        )


def _this_week(week_start: date, today: date) -> None:
    """Refuse a week that is not the one holding today on the athlete's calendar, a day
    that is no Monday included."""
    if week_start != week_of(today).first_day:
        raise HTTPException(status.HTTP_409_CONFLICT, NOT_THIS_WEEK)


def _found(one: Found) -> WeekFound:
    held = one.session
    return WeekFound(
        rule=one.rule,
        case=one.case,
        sentence=one.sentence,
        session=None if held is None else held.id,
        day=None if held is None else held.session.day,
        title=None if held is None else held.title,
    )


def _preview(read: WeekToEdit, shown: Previewed) -> CommandsPreview:
    """The proposal's preview as `POST /commands/preview` answers it (`preview_sides`)."""
    editing = read.editing
    before, after = preview_sides(
        shown.preview, read.week.id, editing.methodology.phase(editing.phase)
    )
    return CommandsPreview(token=shown.token, before=before, after=after, thresholds=None)


def sent_of(command: Command) -> CommandSent:
    """A command the rules propose as `POST /commands/preview` takes it: the inverse of
    `editor_command` for the five the rules propose."""
    match command:
        case MoveSession():
            return MoveSent(
                type="move_session",
                session=command.session,
                day=command.day,
                start=clock_text(command.start),
            )
        case ReplaceSession():
            return ReplaceSent(
                type="replace_session",
                session=command.session,
                template=command.template,
                level=command.level,
            )
        case AddSession():
            return AddSent(
                type="add_session",
                day=command.day,
                start=clock_text(command.start),
                template=command.template,
                level=command.level,
                seconds=command.seconds,
            )
        case SkipSession():
            return SkipSent(type="skip_session", session=command.session)
        case RegenerateWeek():
            return RegenerateSent(type="regenerate_week")
        case _:
            raise ValueError(
                "the rules propose a move, a replace, an add, a skip or a week made again"
            )
