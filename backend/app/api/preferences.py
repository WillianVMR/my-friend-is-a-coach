"""The athlete's preferences for planning: the long ride, the rest day, easy rides, the long
run, the brick days, the athlete's own split by sport and the double threshold days (spec
3, 16).

The rules are `app.athlete.preferences`'s and `app.athlete.split`'s; here they
become answers. The preferences share their stored row with the limits on the
week, and saving them leaves the limits as they were.
"""

import math
from collections.abc import Mapping

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.intervals import athlete_id_of
from app.athlete import preferences as rules
from app.athlete.availability import Sport, Weekday
from app.athlete.bricks import BrickKind
from app.athlete.inputs import Refused
from app.athlete.methodology import standing, stored_choice
from app.athlete.profile import sports_of
from app.athlete.split import LEAST_PERCENT, STEP_PERCENT, names_exactly
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session
from app.methodology.loader import LoadedMethodology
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
    # The double threshold days, weekdays in weekday order; empty when none.
    # Nothing plans by them yet, and they are kept whatever methodology is
    # chosen.
    doubles: list[Weekday]
    # Whether the methodology chosen in Settings, as installed, plans double
    # threshold days (a `double_days` block in its base). False with none
    # chosen, with one no longer installed, and before the first sync.
    doubles_offered: bool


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
    # Absent is none, so a body that does not name it still works. A day sent
    # twice is that day once.
    doubles: list[Weekday] = []


_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {"description": "There is no athlete yet"},
    422: {
        "description": "The long ride, the rest day, the long run, the bricks and the double "
        "threshold days are not on days that can go together, or the split breaks its rule"
    },
}


@router.get("/preferences")
def get_preferences(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Preferences:
    """The athlete's preferences, or the defaults before any were saved, with whether the
    stored split is read, the split's rules, what its form starts from and whether the
    methodology chosen plans double threshold days. Writes nothing."""
    return _preferences(session, athlete, request.app.state.methodologies)


@router.put("/preferences", responses=_REFUSALS)
def save_preferences(said: PreferencesSent, request: Request) -> Preferences:
    """Store the preferences. Answers with them as they then stand.

    Only what differs is written, so the same preferences twice write nothing. A
    split is refused after the days, the bricks and the double threshold days, with
    the rule's sentence; the sports it names are not held against the profile's,
    and the double threshold days are not held against the methodology chosen.
    """
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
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
                        doubles=rules.doubles_in_order(said.doubles),
                    ),
                )
            except Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        return _preferences(session, athlete, request.app.state.methodologies)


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


def _preferences(
    session: Session, athlete: Athlete | None, installed: Mapping[str, LoadedMethodology]
) -> Preferences:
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
        doubles=list(stored.doubles),
        doubles_offered=_doubles_offered(session, athlete, installed),
    )


def _doubles_offered(
    session: Session, athlete: Athlete | None, installed: Mapping[str, LoadedMethodology]
) -> bool:
    """Whether the methodology chosen, as installed, plans double threshold days: the choice
    read as the methodologies' routes read it, so one no longer installed is none."""
    if athlete is None:
        return False
    chosen = standing(stored_choice(session, athlete.id), installed).chosen
    return chosen is not None and installed[chosen].methodology.key_sessions.double_days is not None
