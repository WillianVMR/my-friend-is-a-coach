"""The matching of a period read from the tables (`app.adaptation.reads`, spec 13.1).

Every row is made up: the athlete, the plans, the sessions, the rides. The
athlete is in São Paulo, three hours behind UTC all year, unless a test says
otherwise. Monday 4 January 2027 starts the made-up week.
"""

import itertools
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event
from sqlalchemy.orm import Session

from app.adaptation.matching import Matching
from app.adaptation.reads import matches
from app.athlete.compute import MODEL_VERSION
from app.db.models import Activity, Athlete
from tests.api.made_up_plans import Made, edited, ftp_step, store_plan

pytestmark = pytest.mark.db

MON = date(2027, 1, 4)
TUE = MON + timedelta(days=1)
WED = MON + timedelta(days=2)
SUN = MON + timedelta(days=6)
NEXT_MON = MON + timedelta(days=7)
MADE_AT = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
# Long after every day here: a session with no pair is missed.
LATER = date(2027, 3, 1)

_numbers = itertools.count(1)


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(
            name="Made-up Athlete", intervals_athlete_id="i0001", timezone="America/Sao_Paulo"
        )
        session.add(athlete)
    return athlete


def made(
    day: date, at: str, *, seconds: int = 3600, load: float = 50.0, sport: str = "bike"
) -> Made:
    return Made(
        day,
        time.fromisoformat(at),
        "A made-up session",
        load,
        ftp_step("work", seconds, (0.56, 0.75), (140, 188)),
        sport=sport,
    )


def plan(
    engine: Engine, athlete: Athlete, monday: date, *sessions: Made, made_at: datetime = MADE_AT
) -> list[uuid.UUID]:
    return store_plan(engine, athlete.id, monday, sessions, made_at=made_at)


def ride(
    engine: Engine,
    athlete: Athlete,
    day: date,
    at: str,
    *,
    utc_day: date | None = None,
    **values: Any,
) -> uuid.UUID:
    """An activity on `day` for the athlete, started at `at` in UTC on `utc_day`, or on
    `day` three hours later than `at` says for São Paulo when no `utc_day` is given."""
    values.setdefault("intervals_id", f"i{next(_numbers)}")
    values.setdefault("sport", "bike")
    values.setdefault("type", "VirtualRide")
    values.setdefault("moving_seconds", 3600)
    values.setdefault("intervals_load", 50)
    start = (
        datetime.combine(utc_day, time.fromisoformat(at), tzinfo=UTC)
        if utc_day is not None
        else datetime.combine(day, time.fromisoformat(at), tzinfo=UTC) + timedelta(hours=3)
    )
    with Session(engine, expire_on_commit=False) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id, start_time=start, local_date=day, raw={}, **values
        )
        session.add(activity)
    return activity.id


def read(
    engine: Engine, athlete: Athlete, first_day: date, last_day: date, *, today: date = LATER
) -> Matching:
    with Session(engine) as session:
        found = session.get_one(Athlete, athlete.id)
        return matches(session, found, first_day, last_day, today=today)


def pairs(matching: Matching) -> dict[uuid.UUID, uuid.UUID | None]:
    return {
        one.planned.id: None if one.pair is None else one.pair.done_id for one in matching.sessions
    }


def test_the_newest_plan_of_a_week_is_read_and_an_older_ones_sessions_are_not(
    engine: Engine, athlete: Athlete
) -> None:
    (older,) = plan(engine, athlete, MON, made(TUE, "07:00"))
    (newer,) = plan(engine, athlete, MON, made(TUE, "08:00"), made_at=MADE_AT + timedelta(hours=1))
    activity = ride(engine, athlete, TUE, "07:00")
    matching = read(engine, athlete, MON, SUN)
    assert pairs(matching) == {newer: activity}
    assert older not in pairs(matching)


def test_a_skipped_and_a_deleted_session_are_not_read(engine: Engine, athlete: Athlete) -> None:
    standing, skipped, deleted = plan(
        engine, athlete, MON, made(MON, "07:00"), made(TUE, "07:00"), made(WED, "07:00")
    )
    edited(engine, skipped, status="skipped")
    edited(engine, deleted, status="deleted")
    matching = read(engine, athlete, MON, SUN)
    assert [(one.planned.id, one.kind) for one in matching.sessions] == [(standing, "missed")]


def test_a_copy_set_aside_a_deleted_activity_and_another_sport_are_not_read(
    engine: Engine, athlete: Athlete
) -> None:
    plan(engine, athlete, MON, made(MON, "07:00"))
    ride(engine, athlete, MON, "07:00", is_canonical=False)
    ride(engine, athlete, MON, "07:05", deleted_at=MADE_AT)
    ride(engine, athlete, MON, "07:10", sport="other", type="WeightTraining")
    counted = ride(engine, athlete, TUE, "07:00", sport="run", type="Run")
    matching = read(engine, athlete, MON, SUN)
    assert [one.done.id for one in matching.activities] == [counted]
    assert [one.kind for one in matching.sessions] == ["missed"]


def test_an_activity_brings_the_load_load_brought_chooses(engine: Engine, athlete: Athlete) -> None:
    plan(engine, athlete, MON, made(MON, "07:00"), made(TUE, "07:00"))
    # Ours, from the current formulas: 60 of a planned 50.
    ours = ride(engine, athlete, MON, "07:00", load=60.0, model_version=MODEL_VERSION)
    # Ours from older formulas is not used: Intervals.icu's 40 of a planned 50.
    theirs = ride(engine, athlete, TUE, "07:00", load=60.0, model_version=MODEL_VERSION - 1)
    found = {one.done.id: one.done.load for one in read(engine, athlete, MON, SUN).activities}
    assert found == {ours: 60.0, theirs: 50.0}
    ratios = [one.pair.load_ratio for one in read(engine, athlete, MON, SUN).sessions if one.pair]
    assert ratios == [1.2, 1.0]


def test_a_start_late_in_the_evening_utc_is_read_on_its_next_local_day(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).timezone = "Asia/Tokyo"
    # 22:30 UTC on Monday is 07:30 on Tuesday in Tokyo, nine hours ahead.
    (session_id,) = plan(engine, athlete, MON, made(TUE, "07:00"))
    activity = ride(engine, athlete, TUE, "22:30", utc_day=MON)
    matching = read(engine, athlete, MON, SUN)
    (one,) = matching.activities
    assert (one.done.day, one.done.start) == (TUE, time(7, 30))
    assert pairs(matching) == {session_id: activity}
    assert matching.sessions[0].pair is not None
    assert matching.sessions[0].pair.adjacent is False


def test_an_activity_outside_a_generated_week_is_not_unplanned(
    engine: Engine, athlete: Athlete
) -> None:
    plan(engine, athlete, MON, made(MON, "07:00"))
    inside = ride(engine, athlete, WED, "07:00")
    ride(engine, athlete, NEXT_MON + timedelta(days=1), "07:00")
    found = read(engine, athlete, MON, NEXT_MON + timedelta(days=6)).activities
    assert [one.done.id for one in found if one.unplanned] == [inside]


def _a_month(engine: Engine, athlete: Athlete) -> None:
    """Four generated weeks, each with a pair across its edge, and rides no session asked
    for. Each Sunday's long ride is done on the next Monday, which holds no session."""
    first = MON - timedelta(days=7)
    for week in range(4):
        monday = first + timedelta(days=7 * week)
        plan(
            engine,
            athlete,
            monday,
            made(monday + timedelta(days=1), "07:00"),
            made(monday + timedelta(days=2), "18:00", seconds=1800, sport="run"),
            made(monday + timedelta(days=6), "09:00", seconds=7200, load=120.0),
        )
        ride(engine, athlete, monday + timedelta(days=1), "07:15")
        ride(
            engine,
            athlete,
            monday + timedelta(days=2),
            "18:10",
            sport="run",
            type="Run",
            moving_seconds=1500,
        )
        ride(engine, athlete, monday + timedelta(days=3), "12:00")
        ride(engine, athlete, monday + timedelta(days=7), "06:00", moving_seconds=7000)


@pytest.mark.parametrize(
    ("today", "sundays", "unplanned"),
    [
        # Wednesday 6 January: only Sunday 3 January is over, so only it looks at the
        # next Monday; the Mondays of 11 and 18 January ride unplanned, beside the four
        # Thursdays.
        (WED, [MON - timedelta(days=1)], 6),
        # Every day over: each of the four Sundays is paired with the next Monday's ride,
        # the last one with a Monday after the period; the four Thursdays are unplanned.
        (LATER, [MON - timedelta(days=1 + 7 * week) for week in (0, -1, -2, -3)], 4),
    ],
)
def test_a_read_of_one_week_is_that_week_cut_out_of_a_read_of_four(
    engine: Engine, athlete: Athlete, today: date, sundays: list[date], unplanned: int
) -> None:
    _a_month(engine, athlete)
    month = read(engine, athlete, MON - timedelta(days=7), MON + timedelta(days=20), today=today)
    for week in range(-1, 3):
        monday = MON + timedelta(days=7 * week)
        alone = read(engine, athlete, monday, monday + timedelta(days=6), today=today)
        assert alone == month.within(monday, monday + timedelta(days=6))
        assert alone.sessions
        assert alone.activities
    adjacent = [one.planned.day for one in month.sessions if one.pair and one.pair.adjacent]
    assert adjacent == sundays
    assert sum(one.unplanned for one in month.activities) == unplanned


@contextmanager
def statements(engine: Engine) -> Iterator[list[str]]:
    heard: list[str] = []

    def counted(*args: Any) -> None:
        heard.append(args[2])

    event.listen(engine, "before_cursor_execute", counted)
    try:
        yield heard
    finally:
        event.remove(engine, "before_cursor_execute", counted)


def test_the_number_of_queries_does_not_grow_with_the_period(
    engine: Engine, athlete: Athlete
) -> None:
    _a_month(engine, athlete)
    with Session(engine) as session:
        found = session.get_one(Athlete, athlete.id)
        with statements(engine) as week:
            matches(session, found, MON, SUN, today=WED)
        with statements(engine) as month:
            matches(session, found, MON - timedelta(days=7), MON + timedelta(days=20), today=WED)
    assert len(week) == len(month) == 3
    assert all(one.lstrip().upper().startswith("SELECT") for one in week + month)
