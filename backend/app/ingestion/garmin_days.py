"""The daily values Garmin gives where Intervals.icu gave none (spec 7.8).

`days_to_ask` answers the days worth asking Garmin for, `days_from` turns its three reads into
days, and `fill_days` stores what is missing. Nothing here asks Garmin for anything
(`app.ingestion.garmin`).

A value Garmin filled is named in the day's `from_garmin`, and Garmin may correct it. Once
Intervals.icu gives a value, the same one included, the sync takes the name out and the value
is Intervals.icu's.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Athlete, WellnessDay
from app.ingestion.garmin import HrvNight, SleepNight

# The kinds Garmin may fill, by their column. Each was held against Intervals.icu's value of
# the same day over 90 days on 2026-12-23 (`app.ingestion.garmin_check`), and Garmin's date is
# Intervals.icu's.
FILLED: frozenset[str] = frozenset(
    {
        "resting_hr",  # equal on 90 of 90 days
        "hrv",  # equal on 87 of 87
        "sleep_seconds",  # equal on 86 of 86
        "sleep_score",  # equal on 86 of 86
    }
)

# Garmin's name of the score that is Intervals.icu's: equal on 86 of 86 days.
_SLEEP_SCORE = "overall"


@dataclass(frozen=True)
class GarminDay:
    """What Garmin says of one day on the athlete's calendar."""

    local_date: date
    resting_hr: int | None
    hrv: float | None
    sleep_seconds: int | None
    sleep_score: float | None


@dataclass(frozen=True)
class Filled:
    """What a fill wrote. A changed resting heart rate makes the heart-rate loads due again."""

    days: int
    resting_changed: bool


def days_from(
    sleep: Mapping[date, SleepNight],
    hrv: Mapping[date, HrvNight],
    resting: Mapping[date, int],
) -> list[GarminDay]:
    """The three reads as days, oldest first, without the days that have no value.

    `resting` is the daily summaries' (`GarminReads.summary_resting`): equal to
    Intervals.icu's on 90 of 90 days, as the one-day call is, in fewer requests.
    """
    days = []
    for day in sorted(sleep.keys() | hrv.keys() | resting.keys()):
        night, variability = sleep.get(day), hrv.get(day)
        told = _measured(
            GarminDay(
                local_date=day,
                resting_hr=resting.get(day),
                # The night's average: equal on 87 of 87 days.
                hrv=variability.last_night_avg if variability else None,
                # Without the naps: equal on 86 of 86 days.
                sleep_seconds=night.seconds if night else None,
                sleep_score=night.scores.get(_SLEEP_SCORE) if night else None,
            )
        )
        if told != GarminDay(day, None, None, None, None):
            days.append(told)
    return days


def days_to_ask(session: Session, athlete_id: uuid.UUID, first: date, last: date) -> list[date]:
    """The days, both ends included, on which a kind of `FILLED` is empty or Garmin's."""
    whole = {
        row.local_date
        for row in session.scalars(
            select(WellnessDay).where(
                WellnessDay.athlete_id == athlete_id, WellnessDay.local_date.between(first, last)
            )
        )
        if all(getattr(row, kind) is not None and kind not in row.from_garmin for kind in FILLED)
    }
    days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    return [day for day in days if day not in whole]


def fill_days(
    session: Session, athlete: Athlete, days: Sequence[GarminDay], *, now: datetime
) -> Filled:
    """Write Garmin's values where the stored one is empty or Garmin's own, and mark them.

    A day Garmin has nothing for keeps what it had, and the same days twice write nothing.
    The caller owns the transaction and holds the sync lock (`hold_the_sync_lock`), so a sync
    and a fill never write a day at once. When `resting_changed`, it rebuilds the loads and
    then the daily series.
    """
    stored = {
        row.local_date: row
        for row in session.scalars(
            select(WellnessDay).where(
                WellnessDay.athlete_id == athlete.id,
                WellnessDay.local_date.in_([day.local_date for day in days]),
            )
        )
    }
    written: set[date] = set()
    resting_changed = False
    for day in days:
        row = stored.get(day.local_date)
        told = _measured(day)
        changed = {
            kind: value
            for kind in FILLED
            if (value := getattr(told, kind)) is not None and _is_garmins_to_write(row, kind, value)
        }
        if not changed:
            continue
        if row is None:
            row = WellnessDay(athlete_id=athlete.id, local_date=day.local_date, from_garmin=[])
            session.add(row)
            stored[day.local_date] = row
        for kind, value in changed.items():
            setattr(row, kind, value)
        row.from_garmin = sorted({*row.from_garmin, *changed})
        row.updated_at = now
        written.add(day.local_date)
        resting_changed = resting_changed or "resting_hr" in changed
    return Filled(days=len(written), resting_changed=resting_changed)


def _is_garmins_to_write(row: WellnessDay | None, kind: str, value: float) -> bool:
    if row is None:
        return True
    held = getattr(row, kind)
    return held is None or (kind in row.from_garmin and held != value)


def _measured(day: GarminDay) -> GarminDay:
    """The day with None for what cannot be a measurement."""
    score = day.sleep_score
    return replace(
        day,
        resting_hr=_above_zero(day.resting_hr),
        hrv=_above_zero(day.hrv),
        sleep_seconds=_above_zero(day.sleep_seconds),
        sleep_score=score if score is not None and 0 <= score <= 100 else None,
    )


def _above_zero[N: (int, float)](value: N | None) -> N | None:
    return value if value is not None and value > 0 else None
