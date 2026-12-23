"""The daily values Garmin fills where Intervals.icu gave none (step G5 of the connection).

Every value is invented. What a sync does to a filled day is in `test_sync.py`.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.models import Athlete, WellnessDay
from app.ingestion import garmin_days
from app.ingestion.garmin import HrvNight, SleepNight
from app.ingestion.garmin_days import Filled, GarminDay, days_from, days_to_ask, fill_days

NOW = datetime(2026, 5, 12, 15, 0, tzinfo=UTC)
LATER = datetime(2026, 5, 12, 21, 0, tzinfo=UTC)
FIRST, DAY, LAST = date(2026, 5, 9), date(2026, 5, 10), date(2026, 5, 11)
NOTHING = Filled(0, resting_changed=False)


def told(
    day: date = DAY,
    *,
    resting_hr: int | None = None,
    hrv: float | None = None,
    sleep_seconds: int | None = None,
    sleep_score: float | None = None,
) -> GarminDay:
    return GarminDay(day, resting_hr, hrv, sleep_seconds, sleep_score)


FULL = told(resting_hr=52, hrv=44, sleep_seconds=25000, sleep_score=70)


# --- from the reads to days -----------------------------------------------------------


def night(seconds: int | None = None, **scores: int) -> SleepNight:
    return SleepNight(seconds=seconds, nap_seconds=1200, scores=scores)


def hrv(last_night: int | None) -> HrvNight:
    return HrvNight(last_night_avg=last_night, five_minute_high=90, weekly_avg=60)


def test_the_three_reads_become_one_day_each_in_order() -> None:
    days = days_from(
        {LAST: night(24000), DAY: night(25000, overall=70, remPercentage=20)},
        {DAY: hrv(44)},
        {FIRST: 50, DAY: 52},
    )

    assert days == [told(FIRST, resting_hr=50), FULL, told(LAST, sleep_seconds=24000)]


def test_what_cannot_be_a_measurement_is_no_value() -> None:
    assert days_from({DAY: night(0, overall=101)}, {DAY: hrv(0)}, {DAY: 0}) == []
    assert days_from({DAY: night(-1, overall=-1)}, {DAY: hrv(-1)}, {DAY: -1}) == []
    assert days_from({DAY: night(remPercentage=20)}, {DAY: hrv(None)}, {}) == []
    # A score's two ends are scores.
    assert days_from({FIRST: night(overall=0), DAY: night(overall=100)}, {}, {}) == [
        told(FIRST, sleep_score=0),
        told(DAY, sleep_score=100),
    ]


# --- filling --------------------------------------------------------------------------


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    return an_athlete(engine)


def an_athlete(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        return athlete.id


def store(engine: Engine, athlete_id: uuid.UUID, day: date = DAY, **values: Any) -> None:
    """A day as a sync stored it."""
    with Session(engine) as session, session.begin():
        session.add(WellnessDay(athlete_id=athlete_id, local_date=day, **values))


def fill(engine: Engine, athlete_id: uuid.UUID, *days: GarminDay, now: datetime = NOW) -> Filled:
    with Session(engine) as session, session.begin():
        return fill_days(session, session.get_one(Athlete, athlete_id), days, now=now)


def the_day(engine: Engine, athlete_id: uuid.UUID, day: date = DAY) -> WellnessDay:
    with Session(engine) as session:
        return session.scalars(
            select(WellnessDay).where(
                WellnessDay.athlete_id == athlete_id, WellnessDay.local_date == day
            )
        ).one()


def values(row: WellnessDay) -> tuple[int | None, float | None, int | None, float | None]:
    return row.resting_hr, row.hrv, row.sleep_seconds, row.sleep_score


@pytest.mark.db
def test_a_gap_is_filled_and_marked_and_intervals_values_are_left(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    # A value of zero is Intervals.icu's word too.
    store(engine, athlete_id, resting_hr=47, sleep_seconds=0, intervals_fitness=55.0)

    assert fill(engine, athlete_id, FULL) == Filled(1, resting_changed=False)

    day = the_day(engine, athlete_id)
    assert values(day) == (47, 44, 0, 70)
    assert day.from_garmin == ["hrv", "sleep_score"]
    assert (day.intervals_fitness, day.updated_at) == (55.0, NOW)


@pytest.mark.db
def test_garmin_corrects_what_it_filled(engine: Engine, athlete_id: uuid.UUID) -> None:
    fill(engine, athlete_id, FULL)

    corrected = told(resting_hr=50, hrv=44, sleep_seconds=26000, sleep_score=70)
    assert fill(engine, athlete_id, corrected) == Filled(1, resting_changed=True)

    day = the_day(engine, athlete_id)
    assert values(day) == (50, 44, 26000, 70)
    assert day.from_garmin == ["hrv", "resting_hr", "sleep_score", "sleep_seconds"]


@pytest.mark.db
def test_a_day_garmin_no_longer_has_keeps_what_was_filled(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    fill(engine, athlete_id, FULL)

    assert fill(engine, athlete_id, told()) == NOTHING

    day = the_day(engine, athlete_id)
    assert values(day) == (52, 44, 25000, 70)
    assert day.from_garmin == ["hrv", "resting_hr", "sleep_score", "sleep_seconds"]


@pytest.mark.db
def test_the_same_days_twice_write_nothing(engine: Engine, athlete_id: uuid.UUID) -> None:
    days = [FULL, told(LAST, hrv=41)]
    assert fill(engine, athlete_id, *days) == Filled(2, resting_changed=True)

    assert fill(engine, athlete_id, *days, now=LATER) == NOTHING

    assert the_day(engine, athlete_id).updated_at == NOW
    assert the_day(engine, athlete_id, LAST).updated_at == NOW


@pytest.mark.db
def test_only_a_resting_heart_rate_that_changed_is_told(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    fill(engine, athlete_id, told(resting_hr=52))

    assert fill(engine, athlete_id, FULL) == Filled(1, resting_changed=False)


@pytest.mark.db
def test_a_day_with_no_row_gets_one_with_no_fitness_of_intervals(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    other = an_athlete(engine)
    store(engine, other, resting_hr=60)

    assert fill(engine, athlete_id, FULL) == Filled(1, resting_changed=True)

    day = the_day(engine, athlete_id)
    assert values(day) == (52, 44, 25000, 70)
    assert (day.intervals_fitness, day.intervals_fatigue) == (None, None)
    assert values(the_day(engine, other)) == (60, None, None, None)


@pytest.mark.db
def test_a_day_with_no_value_gets_no_row(engine: Engine, athlete_id: uuid.UUID) -> None:
    empty = told(resting_hr=0, hrv=0, sleep_seconds=0, sleep_score=101)

    assert fill(engine, athlete_id, told(), empty) == NOTHING
    assert fill(engine, athlete_id) == NOTHING

    with Session(engine) as session:
        assert session.scalars(select(WellnessDay)).all() == []


@pytest.mark.db
def test_an_hrv_of_zero_is_no_value(engine: Engine, athlete_id: uuid.UUID) -> None:
    fill(engine, athlete_id, told(hrv=44))

    assert fill(engine, athlete_id, told(hrv=0)) == NOTHING

    assert the_day(engine, athlete_id).hrv == 44


@pytest.mark.db
def test_a_kind_the_check_did_not_allow_is_never_written_nor_asked_for(
    engine: Engine, athlete_id: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(garmin_days, "FILLED", frozenset({"resting_hr"}))

    assert fill(engine, athlete_id, FULL) == Filled(1, resting_changed=True)

    day = the_day(engine, athlete_id)
    assert (values(day), day.from_garmin) == ((52, None, None, None), ["resting_hr"])
    store(engine, athlete_id, LAST, resting_hr=47)
    with Session(engine) as session:
        assert days_to_ask(session, athlete_id, DAY, LAST) == [DAY]


# --- which days to ask for ------------------------------------------------------------


@pytest.mark.db
def test_the_days_to_ask_for_are_those_with_a_gap_or_a_value_of_garmins(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    whole = {"resting_hr": 47, "hrv": 60, "sleep_seconds": 27000, "sleep_score": 80}
    store(engine, athlete_id, date(2026, 5, 6), **whole)
    store(engine, athlete_id, date(2026, 5, 7), **{**whole, "hrv": None})
    store(engine, athlete_id, date(2026, 5, 8), **whole, from_garmin=["sleep_score"])
    store(engine, an_athlete(engine), date(2026, 5, 9), **whole)

    with Session(engine) as session:
        # The 9th has no row of this athlete's.
        assert days_to_ask(session, athlete_id, date(2026, 5, 6), date(2026, 5, 9)) == [
            date(2026, 5, 7),
            date(2026, 5, 8),
            date(2026, 5, 9),
        ]
        assert days_to_ask(session, athlete_id, date(2026, 5, 6), date(2026, 5, 6)) == []
