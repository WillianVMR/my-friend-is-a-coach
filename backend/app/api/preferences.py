"""The athlete's preferences for planning: the long ride, the rest day, easy rides (spec 3, 16).

The rules are `app.athlete.preferences`'s; here they become answers. The
preferences share their stored row with the limits on the week, and saving
them leaves the limits as they were.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.athlete import preferences as rules
from app.athlete.availability import Weekday
from app.athlete.inputs import Refused, the_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session

router = APIRouter(prefix="/api/v1", tags=["preferences"], dependencies=[Depends(require_session)])


class Preferences(BaseModel):
    # Whether there is an athlete to hold them yet.
    athlete: bool
    # Null: no preference.
    long_ride_day: Weekday | None
    rest_day: Weekday | None
    easy_rides: rules.EasyRides


class PreferencesSent(BaseModel):
    long_ride_day: Weekday | None
    rest_day: Weekday | None
    easy_rides: rules.EasyRides


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {"description": "There is no athlete yet"},
    422: {"description": "The long ride and the rest day are the same day"},
}


@router.get("/preferences")
def get_preferences(session: Session = Depends(get_session)) -> Preferences:  # noqa: B008
    """The athlete's preferences, or the defaults before any were saved. Writes nothing."""
    return _preferences(session, the_athlete(session))


@router.put("/preferences", responses=_REFUSALS)
def save_preferences(said: PreferencesSent, request: Request) -> Preferences:
    """Store the preferences. Answers with them as they then stand.

    Only what differs is written, so the same preferences twice write nothing.
    """
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = the_athlete(session)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            try:
                rules.save_preferences(
                    session,
                    athlete,
                    rules.Preferences(
                        long_ride_day=said.long_ride_day,
                        rest_day=said.rest_day,
                        easy_rides=said.easy_rides,
                    ),
                )
            except Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        return _preferences(session, athlete)


def _preferences(session: Session, athlete: Athlete | None) -> Preferences:
    stored = (
        rules.stored_preferences(session, athlete.id) if athlete is not None else rules.DEFAULTS
    )
    return Preferences(
        athlete=athlete is not None,
        long_ride_day=stored.long_ride_day,
        rest_day=stored.rest_day,
        easy_rides=stored.easy_rides,
    )
