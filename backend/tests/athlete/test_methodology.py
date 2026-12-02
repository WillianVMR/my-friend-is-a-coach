"""The athlete's choice of methodology (spec 3.4 and 9). Every name and id here is made up."""

from typing import Any

import pytest
from psycopg.errors import LockNotAvailable
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.athlete.inputs import set_planning
from app.athlete.methodology import Standing, choose, standing, stored_choice
from app.db.base import Base
from app.db.models import Athlete, PlanningSetting


def test_no_choice_stored_is_none_chosen_and_none_gone() -> None:
    assert standing(None, {"made_up", "other_made_up"}) == Standing(chosen=None, gone=None)


def test_a_stored_id_that_is_installed_is_the_one_chosen() -> None:
    assert standing("made_up", {"made_up", "other_made_up"}) == Standing(
        chosen="made_up", gone=None
    )


def test_a_stored_id_no_longer_installed_counts_as_none_chosen_and_says_so() -> None:
    assert standing("removed_made_up", {"made_up"}) == Standing(chosen=None, gone="removed_made_up")


# --- stored ---------------------------------------------------------------------------------


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


@pytest.mark.db
def test_before_any_choice_none_is_stored(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session:
        assert stored_choice(session, athlete.id) is None


@pytest.mark.db
def test_choosing_makes_the_row_with_every_other_column_its_default(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        assert choose(session, athlete, "made_up") is True

    with Session(engine) as session:
        assert stored_choice(session, athlete.id) == "made_up"
        row = session.scalars(select(PlanningSetting)).one()
        assert (
            row.athlete_id,
            row.max_sessions_per_day,
            row.weekly_minutes_max,
            row.long_ride_day,
            row.rest_day,
            row.easy_rides,
        ) == (athlete.id, 2, None, None, None, "trainer")


@pytest.mark.db
def test_the_same_choice_twice_writes_nothing(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        choose(session, athlete, "made_up")
    before = every_table(engine)

    with Session(engine) as session, session.begin():
        assert choose(session, athlete, "made_up") is False

    assert every_table(engine) == before


@pytest.mark.db
def test_another_choice_replaces_the_first_and_leaves_the_rest(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        set_planning(session, athlete.id, {"long_ride_day": "sat", "max_sessions_per_day": 1})
        choose(session, athlete, "made_up")

    with Session(engine) as session, session.begin():
        assert choose(session, athlete, "other_made_up") is True

    with Session(engine) as session:
        row = session.scalars(select(PlanningSetting)).one()
        assert (row.methodology_id, row.long_ride_day, row.max_sessions_per_day) == (
            "other_made_up",
            "sat",
            1,
        )


@pytest.mark.db
def test_a_save_of_other_columns_leaves_the_choice(engine: Engine, athlete: Athlete) -> None:
    with Session(engine) as session, session.begin():
        choose(session, athlete, "made_up")

    with Session(engine) as session, session.begin():
        set_planning(session, athlete.id, {"rest_day": "mon", "easy_rides": "outdoor"})

    with Session(engine) as session:
        assert stored_choice(session, athlete.id) == "made_up"


@pytest.mark.db
def test_choosing_holds_the_athletes_row_until_the_transaction_ends(
    engine: Engine, athlete: Athlete
) -> None:
    with Session(engine) as session, session.begin():
        choose(session, athlete, "made_up")

    with Session(engine) as session, session.begin():
        # The same choice: nothing to write, and still one write at a time.
        assert choose(session, athlete, "made_up") is False

        with engine.connect() as other, pytest.raises(OperationalError) as held:
            other.execute(
                text("select id from athlete where id = :id for update nowait"),
                {"id": athlete.id},
            )

    assert isinstance(held.value.orig, LockNotAvailable)
