import pytest
from psycopg.errors import CheckViolation
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Athlete

pytestmark = pytest.mark.db


def test_a_new_athlete_practices_the_bike_alone(engine: Engine) -> None:
    # Decided by the athlete on 2026-12-05, step 1 of stage 3: the sports
    # practiced start as the bike alone, for one a sync creates too.
    with Session(engine) as session:
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.commit()
        athlete_id = athlete.id

    with Session(engine) as session:
        assert session.get_one(Athlete, athlete_id).sports == ["bike"]


def test_the_sports_practiced_may_be_any_of_bike_run_and_swim(engine: Engine) -> None:
    with Session(engine) as session:
        athlete = Athlete(name="Test Athlete", sports=["bike", "run", "swim"])
        session.add(athlete)
        session.commit()
        athlete_id = athlete.id

    with Session(engine) as session:
        assert session.get_one(Athlete, athlete_id).sports == ["bike", "run", "swim"]


@pytest.mark.parametrize(
    ("sports", "constraint"),
    [
        ([], "ck_athlete_sports_not_empty"),
        (["ski"], "ck_athlete_sports_known"),
        (["bike", "ski"], "ck_athlete_sports_known"),
        (["bike", None], "ck_athlete_sports_known"),
        (["bike", "bike"], "ck_athlete_sports_once"),
        (["run", "swim", "run"], "ck_athlete_sports_once"),
    ],
)
def test_what_is_not_a_set_of_sports_is_refused(
    engine: Engine, sports: list[str | None], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(Athlete(name="Test Athlete", sports=sports))

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint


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
