"""The stored daily series: one row per athlete, day and sport (spec 6)."""

from datetime import date

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Athlete, DailyLoad

pytestmark = pytest.mark.db

DAY = date(2026, 11, 21)


def a_day(athlete: Athlete, sport: str = "all", day: date = DAY) -> DailyLoad:
    return DailyLoad(
        athlete_id=athlete.id,
        local_date=day,
        sport=sport,
        load=110.0,
        fitness_load=80.0,
        fitness=41.5,
        fatigue=63.25,
        form=-21.75,
    )


def test_a_day_is_stored_with_its_load_fitness_fatigue_and_form(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        session.add(a_day(athlete))

    with Session(engine) as session:
        stored = session.scalars(select(DailyLoad)).one()

    assert stored.id.version == 7
    assert (stored.local_date, stored.sport) == (DAY, "all")
    assert (stored.load, stored.fitness_load) == (110.0, 80.0)
    assert (stored.fitness, stored.fatigue, stored.form) == (41.5, 63.25, -21.75)
    assert stored.updated_at == stored.created_at


def test_an_athlete_has_one_row_per_day_and_sport(engine: Engine) -> None:
    with Session(engine) as session:
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        session.add_all([a_day(athlete), a_day(athlete, sport="bike")])
        session.add(a_day(athlete, day=date(2026, 11, 22)))
        session.commit()

        session.add(a_day(athlete))
        with pytest.raises(IntegrityError):
            session.commit()


def test_removing_an_athlete_removes_the_series(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        session.add(a_day(athlete))

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(DailyLoad)) == 0
