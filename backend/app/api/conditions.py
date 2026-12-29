"""What the athlete says of the conditions of a completed workout (spec 4.1 and 16).

- `PUT /activities/{id}/conditions`: keep whether it was hot, whether it was at altitude and
  the temperature the athlete measured. Safe to send twice.

The rules are `app.athlete.conditions`'s, and what is shown of them is a field of the detail of
the activity (`app.api.activities`), which this answers alone.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, StrictBool, StrictFloat, StrictInt
from sqlalchemy.orm import Session

from app.api.activities import NOT_FOUND, ActivityConditions, read_activity
from app.api.intervals import athlete_id_of
from app.athlete import conditions as rules
from app.athlete.check_in import NoSuchActivity, NotNow, Refused
from app.auth.session import require_session
from app.db.models import Athlete

router = APIRouter(
    prefix="/api/v1/activities", tags=["activities"], dependencies=[Depends(require_session)]
)


class ConditionsSent(BaseModel):
    """The whole of what the athlete says. A value not sent, or null, is nothing said."""

    model_config = ConfigDict(extra="forbid")

    # True: mark it. False: remove the mark, whatever put it there.
    hot: StrictBool | None = None
    at_altitude: StrictBool | None = None
    # In degrees Celsius. Any number is taken here and judged by the rules, so one that is not
    # whole is refused in their words.
    temperature_c: StrictInt | StrictFloat | None = None


@router.put(
    "/{activity_id}/conditions",
    responses={
        404: {"description": "No such activity is stored"},
        409: {"description": "The recording is a copy set aside; the one that counts is marked"},
        422: {"description": "The temperature is not a whole number within its bounds"},
    },
)
def save_conditions(
    activity_id: uuid.UUID, sent: ConditionsSent, request: Request
) -> ActivityConditions:
    """Keep what the athlete says of a workout's conditions. Answers with them as they stand.

    Only what differs is written, so the same thing said twice writes nothing, and with
    nothing said nothing is kept. No number of the training changes, so nothing is rebuilt.
    """
    said = rules.Said(hot=sent.hot, at_altitude=sent.at_altitude, temperature_c=sent.temperature_c)
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
            try:
                rules.save(session, athlete, activity_id, said, now=request.app.state.clock())
            except NoSuchActivity:
                raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND) from None
            except NotNow as refused:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, refused.sentence.removesuffix(".")
                ) from None
            except Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        detail = read_activity(session, athlete, activity_id)
    if detail is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return detail.conditions
