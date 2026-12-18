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

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints

from app.adaptation.inweek import Change, Note, Rule
from app.api.calendar import Readiness
from app.api.commands import CommandsApplied, CommandSent, CommandsPreview
from app.auth.session import require_session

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
    sentence: str
    # The session it speaks of, its day and its title; all three null for a note of
    # no session (`red_no_key`).
    session: uuid.UUID | None
    day: date | None
    title: str | None


class WeekProposal(BaseModel):
    """The one change proposed, as the editor's commands and the editor's own preview."""

    rule: Rule
    case: Change
    # The change's fixed sentence, stored as its reason when it is applied.
    sentence: str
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
    nothing: str | None
    # The rules after the proposal's that would propose a change too, in their order;
    # empty with no proposal.
    waiting: list[Rule]
    # The fixed sentence that says to adapt again; null when `waiting` is empty.
    again: str | None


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
def preview_adaptation(said: AdaptSent) -> WeekAdaptation:
    """What the rules find in the week under way and the one change they propose, with the
    editor's preview of it. Writes nothing."""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Not built yet")


@router.post("/apply", responses=_REFUSALS)
def apply_adaptation(said: AdaptApplySent) -> CommandsApplied:
    """The change proposed, worked out again and stored as the editor stores a change, drafted
    by the engine with its sentence as its reason."""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "Not built yet")
