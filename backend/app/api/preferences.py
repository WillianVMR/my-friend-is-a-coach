"""The athlete's preferences for planning: the long ride, the rest day, easy rides, the long
run, the brick days and the athlete's own split by sport (spec 3, 16).

The rules are `app.athlete.preferences`'s and `app.athlete.split`'s; here they
become answers. The preferences share their stored row with the limits on the
week, and saving them leaves the limits as they were.
"""

import math

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.athlete import preferences as rules
from app.athlete.availability import Sport, Weekday
from app.athlete.bricks import BrickKind
from app.athlete.inputs import Refused, the_athlete
from app.athlete.profile import sports_of
from app.athlete.split import LEAST_PERCENT, STEP_PERCENT, names_exactly
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session
from app.planner.brief import on_the_steps
from app.planner.fill import planned_shares

router = APIRouter(prefix="/api/v1", tags=["preferences"], dependencies=[Depends(require_session)])


class SplitShare(BaseModel):
    sport: Sport
    # Whole percent.
    percent: int


class SplitRules(BaseModel):
    # A share is a multiple of `step` percent, and at least `least`
    # (`app.athlete.split`); the shares add up to 100.
    step: int
    least: int


class Preferences(BaseModel):
    # Whether there is an athlete to hold them yet.
    athlete: bool
    # Null: no preference.
    long_ride_day: Weekday | None
    rest_day: Weekday | None
    easy_rides: rules.EasyRides
    # Null: no preference. Nothing plans by it before step 9 of stage 3.
    long_run_day: Weekday | None
    # The brick days: a weekday and the kind picked for it, in weekday order;
    # empty when none. The week builder plans by them (`app.planner.bricks`).
    bricks: dict[Weekday, BrickKind]
    # The athlete's own split, each sport's share of a week's planned time, in
    # the order bike, run, swim; null when none. Generate plans by it when it
    # names exactly the plan's sports (`app.planner.store.own_split`).
    split: list[SplitShare] | None
    # Whether a split is stored and names exactly the sports of the profile,
    # which are the sports Generate plans: one that does not is kept and not
    # read. False with none stored, and before the first sync.
    split_read: bool
    # What a split is held to, for the form's words.
    split_rules: SplitRules
    # What the form starts from when the athlete has no split: the planner's
    # shares for the profile's sports (`planned_shares`) on the split's steps
    # (`on_the_steps`), in the order bike, run, swim; empty before the first
    # sync. An event's format changes none of it.
    split_start: list[SplitShare]


class PreferencesSent(BaseModel):
    long_ride_day: Weekday | None
    rest_day: Weekday | None
    easy_rides: rules.EasyRides
    # Absent is null, so a body that does not name it still works.
    long_run_day: Weekday | None = None
    # Absent is none, so a body that does not name it still works.
    bricks: dict[Weekday, BrickKind] = {}
    # Absent or null is none, so a body that does not name it still works. A
    # share is taken as a number of any kind, so that one that is not whole or
    # not finite reaches the rule and is refused with its fixed sentence, not
    # with the framework's list.
    split: dict[Sport, float] | None = None


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {"description": "There is no athlete yet"},
    422: {
        "description": "The long ride, the rest day, the long run and the bricks are not on "
        "days that can go together, or the split breaks its rule"
    },
}


@router.get("/preferences")
def get_preferences(session: Session = Depends(get_session)) -> Preferences:  # noqa: B008
    """The athlete's preferences, or the defaults before any were saved, with whether the
    stored split is read, the split's rules and what its form starts from. Writes
    nothing."""
    return _preferences(session, the_athlete(session))


@router.put("/preferences", responses=_REFUSALS)
def save_preferences(said: PreferencesSent, request: Request) -> Preferences:
    """Store the preferences. Answers with them as they then stand.

    Only what differs is written, so the same preferences twice write nothing. A
    split is refused after the days and the bricks, with the rule's sentence; the
    sports it names are not held against the profile's.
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
                        long_run_day=said.long_run_day,
                        bricks=rules.in_weekday_order(said.bricks.items()),
                        split=_split_of(said.split),
                    ),
                )
            except Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        return _preferences(session, athlete)


def _split_of(sent: dict[Sport, float] | None) -> tuple[tuple[Sport, float], ...] | None:
    """The split sent, in the order bike, run, swim, a whole share sent as a float (`50.0`)
    taken as its whole number; one that is not whole or not finite is left for the rule
    to refuse."""
    if sent is None:
        return None
    return rules.in_sport_order(
        (sport, int(share) if math.isfinite(share) and share.is_integer() else share)
        for sport, share in sent.items()
    )


def _preferences(session: Session, athlete: Athlete | None) -> Preferences:
    stored = (
        rules.stored_preferences(session, athlete.id) if athlete is not None else rules.DEFAULTS
    )
    sports = sports_of(athlete) if athlete is not None else []
    split = stored.split
    return Preferences(
        athlete=athlete is not None,
        long_ride_day=stored.long_ride_day,
        rest_day=stored.rest_day,
        easy_rides=stored.easy_rides,
        long_run_day=stored.long_run_day,
        bricks=dict(stored.bricks),
        # A stored split holds whole percents (`save_preferences`).
        split=None
        if split is None
        else [SplitShare(sport=sport, percent=int(share)) for sport, share in split],
        split_read=split is not None and names_exactly(split, sports),
        split_rules=SplitRules(step=STEP_PERCENT, least=LEAST_PERCENT),
        split_start=[]
        if not sports
        else [
            SplitShare(sport=sport, percent=percent)
            for sport, percent in on_the_steps(planned_shares(sports)).items()
        ],
    )
