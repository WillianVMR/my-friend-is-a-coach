"""The recovery signals over time on the Statistics screen (spec 4.3, 8.7 and 16).

Reads only, and stores nothing. Each day of the period answers what the watch recorded and
the lines readiness judges that day by, from `app.athlete.recovery`, which decides every one
of them: a day it would flag is a day flagged here. Readiness's own verdict is not answered.

The rounding is decided here: a recorded value is answered as stored; the lines of HRV and
resting heart rate have one decimal and those of sleep are whole seconds. A state is judged
before any rounding.
"""

import math
from datetime import date, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.calendar import wellness_between
from app.api.marked import marked_workouts
from app.athlete import recovery
from app.athlete.conditions_log import AFTER_ALTITUDE
from app.athlete.recovery import BandedLines, SignalState, Wellness
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/stats", tags=["statistics"], dependencies=[Depends(require_session)]
)

# How many days are answered unless asked otherwise, and at most.
DEFAULT_DAYS = 90
MAX_DAYS = 366

Days = Annotated[int, Query(ge=1, le=MAX_DAYS)]


class BandedDay(BaseModel):
    """HRV in milliseconds, or resting heart rate in beats per minute, on one day."""

    # As recorded. Null where nothing was, and for an HRV of 0 or below, which is no value.
    value: float | None
    # The mean of the recent days ending on this one, to one decimal; HRV's is worked out on
    # its logarithm. Null with too few values.
    recent: float | None
    # The usual range, to one decimal. Both null with a baseline of too few values or of no
    # deviation.
    low: float | None
    high: float | None
    state: SignalState


class SleepDay(BaseModel):
    """The night's sleep, in seconds."""

    # As recorded. Null where nothing was.
    seconds: int | None
    # The mean of the nights before, in whole seconds. Null with too few.
    usual: int | None
    # The night is flagged under this, in whole seconds. Null with `usual`.
    short_under: int | None
    state: SignalState


class WellnessOfDay(BaseModel):
    day: date
    hrv: BandedDay
    resting_hr: BandedDay
    sleep: SleepDay
    # Whether a workout of the day before is marked at altitude: the day's values are of the
    # night that followed it. No value, line or state reads it.
    after_altitude: bool


class FlagSentences(BaseModel):
    """What is said of each signal on a day it is flagged, whichever day it is."""

    hrv: Sentence
    resting_hr: Sentence
    sleep: Sentence


class NotEnoughSentences(BaseModel):
    """Why a line is missing on a day."""

    # The usual range of HRV or of resting heart rate, or the usual sleep.
    baseline: Sentence
    # The recent mean of HRV or of resting heart rate.
    recent: Sentence


class WellnessRules(BaseModel):
    """The numbers of the rules (spec 8.7), for the screen to say; it judges nothing by them."""

    # The days before the one judged that make the baseline: HRV's and resting heart rate's,
    # and sleep's.
    baseline_days: int
    sleep_baseline_days: int
    # The values any of the three baselines needs.
    baseline_least: int
    # The days of the recent mean, ending on the one judged, and the values it needs.
    recent_days: int
    recent_least: int
    # How many standard deviations the usual range reaches each way.
    band_deviations: int
    # How far `short_under` is below the usual sleep.
    sleep_shortfall_minutes: int


class WellnessTrend(BaseModel):
    # Today on the athlete's calendar. Null before the first sync.
    today: date | None
    # Said with the signals wherever they are shown (R16).
    label: Sentence
    flagged: FlagSentences
    not_enough: NotEnoughSentences
    rules: WellnessRules
    # Said of a day whose `after_altitude` is true.
    after_altitude: Sentence
    # Every day of the period, oldest first, those with no record included.
    days: list[WellnessOfDay]


@router.get("/wellness")
def get_wellness(
    request: Request,
    days: Days = DEFAULT_DAYS,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> WellnessTrend:
    """HRV, resting heart rate and sleep over time, with the lines readiness judges them by."""
    return read_wellness(session, athlete, days, now=request.app.state.clock())


def read_wellness(
    session: Session, athlete: Athlete | None, days: int, *, now: datetime
) -> WellnessTrend:
    """The `days` days that end with the one holding `now`, as `GET /stats/wellness` answers."""
    if athlete is None:
        return _answer(None, [])

    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    first = today - timedelta(days=days - 1)
    by_day = {
        one.day: one
        for one in wellness_between(session, athlete.id, recovery.first_day_read(first), today)
    }
    at_altitude = {
        one.day
        for one in marked_workouts(
            session, athlete, first - timedelta(days=1), today - timedelta(days=1)
        )
        if one.conditions.at_altitude.marked
    }
    return _answer(
        today,
        [
            _on(by_day, day, after_altitude=day - timedelta(days=1) in at_altitude)
            for day in (first + timedelta(days=after) for after in range(days))
        ],
    )


def _answer(today: date | None, days: list[WellnessOfDay]) -> WellnessTrend:
    return WellnessTrend(
        today=today,
        label=recovery.LABEL,
        flagged=FlagSentences(
            hrv=recovery.FLAG_SENTENCES["hrv"],
            resting_hr=recovery.FLAG_SENTENCES["resting_hr"],
            sleep=recovery.SLEEP_FLAGGED_ON_A_NIGHT,
        ),
        not_enough=NotEnoughSentences(
            baseline=recovery.STATE_SENTENCES["not_enough_data"], recent=recovery.TOO_FEW_RECENT
        ),
        rules=WellnessRules(
            baseline_days=recovery.BASELINE_DAYS,
            sleep_baseline_days=recovery.SLEEP_BASELINE_DAYS,
            baseline_least=recovery.BASELINE_LEAST,
            recent_days=recovery.RECENT_DAYS,
            recent_least=recovery.RECENT_LEAST,
            band_deviations=recovery.BAND_DEVIATIONS,
            sleep_shortfall_minutes=recovery.SLEEP_SHORTFALL_MINUTES,
        ),
        after_altitude=AFTER_ALTITUDE,
        days=days,
    )


def _on(by_day: dict[date, Wellness], day: date, *, after_altitude: bool) -> WellnessOfDay:
    lines = recovery.lines_on(by_day, day)
    states = recovery.states_of(lines)
    recorded = by_day.get(day, Wellness(day=day, hrv=None, resting_hr=None, sleep_seconds=None))
    return WellnessOfDay(
        day=day,
        hrv=_banded(
            recovery.recorded_hrv(recorded), _in_milliseconds(lines.hrv), state=states["hrv"]
        ),
        resting_hr=_banded(recorded.resting_hr, lines.resting_hr, state=states["resting_hr"]),
        sleep=SleepDay(
            seconds=_whole(recorded.sleep_seconds),
            usual=_whole(lines.sleep.usual),
            short_under=_whole(lines.sleep.short_under),
            state=states["sleep"],
        ),
        after_altitude=after_altitude,
    )


def _in_milliseconds(lines: BandedLines) -> BandedLines:
    """HRV's lines, worked out on its logarithm, turned back."""
    usual = lines.usual
    return BandedLines(
        recent=None if lines.recent is None else math.exp(lines.recent),
        usual=(
            None
            if usual is None
            else recovery.UsualRange(low=math.exp(usual.low), high=math.exp(usual.high))
        ),
    )


def _banded(value: float | None, lines: BandedLines, *, state: SignalState) -> BandedDay:
    return BandedDay(
        value=value,
        recent=_one_decimal(lines.recent),
        low=None if lines.usual is None else _one_decimal(lines.usual.low),
        high=None if lines.usual is None else _one_decimal(lines.usual.high),
        state=state,
    )


def _one_decimal(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def _whole(seconds: float | None) -> int | None:
    return None if seconds is None else round(seconds)
