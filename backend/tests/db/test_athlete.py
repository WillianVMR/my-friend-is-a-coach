import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Athlete

pytestmark = pytest.mark.db


def test_new_athlete_gets_id_default_time_zone_and_timestamps(engine: Engine) -> None:
    with Session(engine) as session:
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.commit()
        athlete_id = athlete.id

    with Session(engine) as session:
        stored = session.get_one(Athlete, athlete_id)

        assert stored.id.version == 7
        assert stored.name == "Test Athlete"
        assert stored.timezone == "America/Sao_Paulo"  # spec 3.1 default
        assert stored.intervals_athlete_id is None
        assert stored.created_at.tzinfo is not None
        assert stored.updated_at == stored.created_at


def test_updating_an_athlete_moves_updated_at(engine: Engine) -> None:
    with Session(engine) as session:
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.commit()

        athlete.timezone = "Europe/Lisbon"
        session.commit()

        assert athlete.updated_at > athlete.created_at


def test_two_athletes_cannot_share_an_intervals_athlete_id(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(Athlete(name="First", intervals_athlete_id="i1"))
        session.commit()

        session.add(Athlete(name="Second", intervals_athlete_id="i1"))
        with pytest.raises(IntegrityError):
            session.commit()
