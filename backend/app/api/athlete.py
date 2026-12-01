"""The athlete's thresholds: what holds, confirming one, what Intervals.icu holds (spec 3.1, 16).

A threshold never changes without the athlete confirming it. So there is one
write here, and it is a confirmation: it adds a value that holds from a day,
and nothing is ever edited (`app.athlete.thresholds`). What Intervals.icu
holds is only shown, as something the athlete may confirm.

In this stage the thresholds are the bike's: FTP, LTHR and maximum heart rate.
"""

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.intervals import CANNOT_ASK, intervals_client
from app.athlete.thresholds import (
    BIKE,
    BOUNDS,
    KINDS,
    Confirmed,
    Kind,
    Refused,
    Source,
    confirm,
    confirmed,
    held_at_intervals,
    timeline,
    today_of,
)
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session

router = APIRouter(
    prefix="/api/v1/athlete", tags=["athlete"], dependencies=[Depends(require_session)]
)

# A fixed sentence: the frontend repeats it to the athlete.
NO_ATHLETE = "There is no athlete yet. Sync with Intervals.icu first"


class ThresholdValue(BaseModel):
    """One value the athlete confirmed."""

    # In the unit of its kind: watts for an FTP, beats per minute for a heart rate.
    value: float
    # The first day it holds, on the athlete's calendar.
    valid_from: date
    # Typed by the athlete, taken from Intervals.icu, or proposed by the athlete model.
    source: Source
    confirmed_at: datetime


class ThresholdOf(BaseModel):
    """One threshold: what holds today, and what held before."""

    sport: Literal["bike"]
    kind: Kind
    # What a value may be at all. A confirmation outside them is refused.
    lowest: int
    highest: int
    # Null while nothing was confirmed.
    in_force: ThresholdValue | None
    # The values that held before it, the latest first.
    earlier: list[ThresholdValue]


class Thresholds(BaseModel):
    # Today on the athlete's calendar: the last day a value may hold from.
    # Null before the first sync, when there is no athlete to hold a threshold.
    today: date | None
    # The bike's FTP, LTHR and maximum heart rate, always in that order.
    thresholds: list[ThresholdOf]


class Confirmation(BaseModel):
    """A value the athlete confirms."""

    sport: Literal["bike"]
    kind: Kind
    value: float = Field(allow_inf_nan=False)
    # The first day it holds: today on the athlete's calendar when left out,
    # and never a day to come.
    valid_from: date | None = None
    # Typed by the athlete, or taken from what Intervals.icu holds. An estimate
    # of ours is not something a caller can claim.
    source: Literal["manual", "imported"]


class IntervalsThreshold(BaseModel):
    sport: Literal["bike"]
    kind: Kind
    value: float


class IntervalsThresholds(BaseModel):
    """What Intervals.icu holds now. Nothing here holds in this application until confirmed."""

    # Intervals.icu keeps an FTP for the trainer apart from the one for the
    # road. True when the FTP below is that one: ours is the trainer's (D3).
    indoor_ftp: bool
    # Only what Intervals.icu holds, in the order of `Thresholds.thresholds`.
    thresholds: list[IntervalsThreshold]


@router.get("/thresholds")
def get_thresholds(request: Request, session: Session = Depends(get_session)) -> Thresholds:  # noqa: B008
    """The thresholds that hold today, since when, and what held before."""
    return _thresholds(session, request.app.state.clock())


@router.post(
    "/thresholds",
    responses={
        409: {"description": "There is no athlete yet: nothing was synced"},
        422: {"description": "The value cannot be confirmed; the sentence says why"},
    },
)
def confirm_threshold(said: Confirmation, request: Request) -> Thresholds:
    """Confirm a value for one threshold. It holds from `valid_from`, or from today.

    Answers with the thresholds as they are afterwards. Nothing is edited: the
    value is added, and what held before stays on record. A value that already
    holds on that day changes nothing and is not added, so this is safe to
    repeat. A value that cannot be confirmed answers 422 with a fixed sentence,
    having written nothing.
    """
    engine: Engine = request.app.state.engine
    now = request.app.state.clock()
    with Session(engine) as session, session.begin():
        # Version 1 has one athlete (decision D5); it exists after the first sync.
        athlete = session.scalars(select(Athlete)).first()
        if athlete is None:
            raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
        try:
            confirm(
                session,
                athlete,
                kind=said.kind,
                value=said.value,
                valid_from=said.valid_from,
                source=said.source,
                now=now,
            )
        except Refused as refused:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence) from None
    with Session(engine) as session:
        return _thresholds(session, now)


@router.get("/thresholds/intervals", responses=CANNOT_ASK)
def get_thresholds_at_intervals(request: Request) -> IntervalsThresholds:
    """What Intervals.icu holds for the bike now, asked at this moment.

    Something to confirm, not a threshold: nothing here is stored. For the FTP
    it is the one for the trainer where Intervals.icu keeps one apart.
    """
    with intervals_client(request) as client:
        held = held_at_intervals(client.list_sport_settings())
    return IntervalsThresholds(
        indoor_ftp=held.indoor_ftp,
        thresholds=[
            IntervalsThreshold(sport=BIKE, kind=kind, value=held.values[kind])
            for kind in KINDS
            if kind in held.values
        ],
    )


def _thresholds(session: Session, now: datetime) -> Thresholds:
    athlete = session.scalars(select(Athlete)).first()
    stored = confirmed(session, athlete.id) if athlete is not None else {}
    thresholds = []
    for kind in KINDS:
        holding = timeline(stored.get(kind, []))
        thresholds.append(
            ThresholdOf(
                sport=BIKE,
                kind=kind,
                lowest=BOUNDS[kind].lowest,
                highest=BOUNDS[kind].highest,
                in_force=_value(holding[0]) if holding else None,
                earlier=[_value(one) for one in holding[1:]],
            )
        )
    return Thresholds(
        today=today_of(athlete, now) if athlete is not None else None, thresholds=thresholds
    )


def _value(one: Confirmed) -> ThresholdValue:
    return ThresholdValue(
        value=one.value,
        valid_from=one.valid_from,
        source=one.source,
        confirmed_at=one.confirmed_at,
    )
