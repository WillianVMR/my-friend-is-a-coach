"""How a completed workout went and what was taken during it, in the athlete's own words
(spec 4.1 and 16).

- `GET /activities/{id}/check-in`: what the form offers, and the answer if there is one.
- `PUT /activities/{id}/check-in`: keep an answer. Safe to send twice.
- `DELETE /activities/{id}/check-in`: remove it. Safe to send twice.

The rules are `app.athlete.check_in`'s. The three stand apart from the detail of an activity
(`app.api.activities`). Of an answer, the coach's provider is sent the effort, the feel and the
reasons of one workout, by the tool `get_activity`, and learns from a weekly report that a
session was rated 9 or 10; what was taken is never sent. An answer is health data, so no
refusal shows one, FastAPI's own 422 of a body that is not one included.

What was taken is said beside the target of the planned session the workout carried out (spec
10.7), and nothing judges one by the other.
"""

import uuid
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy.orm import Session

from app.adaptation.reads import effort_holds_a_level
from app.adaptation.weekly import EFFORT_SENTENCE
from app.api.activities import NOT_FOUND
from app.api.intervals import athlete_id_of
from app.api.matched import activity_planned
from app.api.plan import FuelSaid, fuel_said, legs_of_the_day
from app.athlete import check_in as rules
from app.athlete.check_in import Feel, FuelTyped, Rating, Reason
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete, PlannedSession
from app.db.session import get_session
from app.methodology.loader import Installed
from app.planner.fuel import taken_an_hour
from app.words.door import Sentence


class _ShowsNoAnswer(APIRoute):
    """A route whose own 422 says where a body is wrong and never what was sent."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def without_what_was_sent(request: Request) -> Response:
            try:
                return await handle(request)
            except RequestValidationError as error:
                raise RequestValidationError(
                    [{name: one[name] for name in ("type", "loc", "msg")} for one in error.errors()]
                ) from None

        return without_what_was_sent


router = APIRouter(
    prefix="/api/v1/activities",
    tags=["activities"],
    dependencies=[Depends(require_session)],
    route_class=_ShowsNoAnswer,
)


class RatingAnswer(BaseModel):
    effort: int | None
    feel: Feel | None
    # In the order the form offers them.
    reasons: list[Reason]


class RatingGroup(BaseModel):
    """The group "rating": what the form offers, and the answer."""

    effort_min: int
    effort_max: int
    feels: list[Feel]
    reasons: list[Reason]
    # The feels after which the form asks why.
    reason_after: list[Feel]
    # The session was done in part (the matching's class of this activity is `partial`), so
    # the form asks why at once.
    reason_at_once: bool
    # Null while there is none, and for a copy set aside.
    answer: RatingAnswer | None


class FuelAnswer(BaseModel):
    # Grams over the whole workout.
    carbs_g: int | None
    gut: int | None


class FuelGroup(BaseModel):
    """The group "fuel" (step F2): what was taken during the workout and how the gut felt,
    beside what was planned. Nothing is judged."""

    carbs_min: int
    carbs_max: int
    gut_min: int
    gut_max: int
    # Null while neither is stored, and for a copy set aside.
    answer: FuelAnswer | None
    # The carbohydrate over the activity's moving time, in whole grams an hour. Null without
    # either.
    taken_g_per_hour: int | None
    # What the planned session it carried out takes, as that session's page says it. Null
    # when it carried out none.
    target: FuelSaid | None


class CheckIn(BaseModel):
    """What the athlete said of one completed workout, and what may be said."""

    # Whether the athlete said how it went; what was taken alone does not say it. asked: a
    # recent workout with no answer. given: it has one. none: it has none and is not asked
    # about, and takes one all the same. set_aside: a copy, which takes none.
    state: Literal["asked", "given", "none", "set_aside"]
    # Why it takes no answer. Null unless `set_aside`.
    not_asked: Sentence | None
    # The groups the form draws, in order.
    groups: list[Literal["rating", "fuel"]]
    rating: RatingGroup
    fuel: FuelGroup
    # When the check-in that says how it went was last changed, in UTC. Null unless `given`.
    answered_at: datetime | None
    # What the answer changes: nothing, or that its effort keeps the session it carried out
    # from counting towards the next level. Null unless `given`.
    changes: Sentence | None


class RatingSent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effort: StrictInt | None = None
    feel: Feel | None = None
    # A reason sent twice is that reason once. With neither an effort nor a feel they are
    # dropped: a reason belongs to a rating.
    reasons: list[Reason] = []


class FuelSent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A number that is not whole is the rules' to refuse, in their sentence.
    carbs_g: float | None = Field(default=None, strict=True)
    gut: StrictInt | None = None


class CheckInSent(BaseModel):
    """The whole check-in. A group not sent, or null, is none."""

    model_config = ConfigDict(extra="forbid")

    rating: RatingSent | None = None
    fuel: FuelSent | None = None


_NOT_STORED: dict[int | str, dict[str, object]] = {
    404: {"description": "No such activity is stored"}
}
_SET_ASIDE: dict[int | str, dict[str, object]] = {
    409: {"description": "The recording is a copy set aside; the one that counts takes the answer"}
}


@router.get("/{activity_id}/check-in", responses=_NOT_STORED)
def get_check_in(
    activity_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> CheckIn:
    """How the athlete said a workout went and what they took, or what may be said of it.
    Writes nothing."""
    state = request.app.state
    return _check_in(session, athlete, activity_id, state.methodologies, now=state.clock())


@router.put(
    "/{activity_id}/check-in",
    responses={
        **_NOT_STORED,
        **_SET_ASIDE,
        422: {"description": "A number is out of its bounds, or nothing was answered"},
    },
)
def save_check_in(activity_id: uuid.UUID, said: CheckInSent, request: Request) -> CheckIn:
    """Keep how a workout went and what was taken. Answers with the check-in as it then stands.

    Only what differs is written, so the same answer twice writes nothing. Nothing is
    rebuilt: the weekly rules read the effort when they are worked out.
    """
    sent = said.rating or RatingSent()
    rating = Rating(
        effort=sent.effort, feel=sent.feel, reasons=rules.reasons_in_order(sent.reasons)
    )
    taken = said.fuel or FuelSent()
    fuel = FuelTyped(carbs_g=taken.carbs_g, gut=taken.gut)
    now = request.app.state.clock()
    return _written(
        request,
        activity_id,
        lambda session, athlete: rules.save(session, athlete, activity_id, rating, fuel, now=now),
        now=now,
    )


@router.delete("/{activity_id}/check-in", responses={**_NOT_STORED, **_SET_ASIDE})
def remove_check_in(activity_id: uuid.UUID, request: Request) -> CheckIn:
    """Remove what was said of a workout. Answers with the check-in as it then stands.

    With no answer there it writes nothing and answers the same.
    """
    return _written(
        request,
        activity_id,
        lambda session, athlete: rules.remove(session, athlete, activity_id),
        now=request.app.state.clock(),
    )


def _written(
    request: Request,
    activity_id: uuid.UUID,
    write: Callable[[Session, Athlete], None],
    *,
    now: datetime,
) -> CheckIn:
    """Carry a write out for the session's athlete, in a transaction of its own, and read the
    check-in back. Each refusal of the rules is an answer, and has written nothing."""
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
            try:
                write(session, athlete)
            except rules.NoSuchActivity:
                raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND) from None
            except rules.NotNow as refused:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")
                ) from None
            except rules.Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        return _check_in(session, athlete, activity_id, request.app.state.methodologies, now=now)


def _check_in(
    session: Session,
    athlete: Athlete | None,
    activity_id: uuid.UUID,
    installed: Installed,
    *,
    now: datetime,
) -> CheckIn:
    if athlete is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    try:
        recording = rules.recording_of(session, athlete.id, activity_id)
    except rules.NoSuchActivity:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND) from None
    today = today_of(athlete, now)
    answer, taken = rules.check_in_of(session, athlete.id, recording)
    state = rules.check_in_state(recording, answered=answer is not None, today=today)
    planned, _ = activity_planned(session, athlete, recording.id, recording.day, today=today)
    holds = (
        answer is not None
        and planned is not None
        and effort_holds_a_level(
            session,
            athlete,
            installed,
            effort=answer.rating.effort,
            session_id=planned.session_id,
            session_day=planned.session_day,
            today=today,
        )
    )
    return CheckIn(
        state=state,
        not_asked=rules.SET_ASIDE if state == "set_aside" else None,
        groups=["rating", "fuel"],
        rating=RatingGroup(
            effort_min=rules.EFFORT_MIN,
            effort_max=rules.EFFORT_MAX,
            feels=list(rules.FEELS),
            reasons=list(rules.REASONS),
            reason_after=list(rules.REASON_AFTER),
            reason_at_once=planned is not None and planned.kind == "partial",
            answer=None
            if answer is None
            else RatingAnswer(
                effort=answer.rating.effort,
                feel=answer.rating.feel,
                reasons=list(answer.rating.reasons),
            ),
        ),
        fuel=FuelGroup(
            carbs_min=rules.CARBS_MIN,
            carbs_max=rules.CARBS_MAX,
            gut_min=rules.GUT_MIN,
            gut_max=rules.GUT_MAX,
            answer=None if taken is None else FuelAnswer(carbs_g=taken.carbs_g, gut=taken.gut),
            taken_g_per_hour=None
            if taken is None or taken.carbs_g is None
            else taken_an_hour(taken.carbs_g, rules.moving_seconds_of(session, recording)),
            target=None if planned is None else _target(session, planned.session_id),
        ),
        # The same instant whatever time zone the database session answers in.
        answered_at=None if answer is None else answer.answered_at.astimezone(UTC),
        changes=None if state != "given" else EFFORT_SENTENCE if holds else rules.KEPT,
    )


def _target(session: Session, session_id: uuid.UUID) -> FuelSaid:
    """What the planned session takes; its id is the matching's, so it is the athlete's."""
    row = session.get_one(PlannedSession, session_id)
    return fuel_said(row, legs_of_the_day(session, row))
