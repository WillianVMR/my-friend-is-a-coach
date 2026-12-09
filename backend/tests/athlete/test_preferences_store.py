"""The athlete's own split and double threshold days stored with the preferences (spec
3.4, stage 3). Every value here is made up."""

from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete.availability import Sport
from app.athlete.inputs import Refused
from app.athlete.preferences import (
    DEFAULTS,
    DOUBLE_ON_BRICK_DAY,
    SPLIT_NOT_THE_WHOLE,
    Preferences,
    save_preferences,
    stored_preferences,
)
from app.db.base import Base
from app.db.models import Athlete, PlanningSetting

pytestmark = pytest.mark.db

Split = tuple[tuple[Sport, float], ...]

THREE: Split = (("bike", 50), ("run", 30), ("swim", 20))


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


def save(engine: Engine, athlete: Athlete, said: Preferences) -> bool:
    with Session(engine) as session, session.begin():
        return save_preferences(session, session.get_one(Athlete, athlete.id), said)


def stored(engine: Engine, athlete: Athlete) -> Preferences:
    with Session(engine) as session:
        return stored_preferences(session, athlete.id)


def split_column(engine: Engine) -> object:
    with Session(engine) as session:
        return session.scalars(select(PlanningSetting.split)).one()


def test_before_anything_is_saved_there_is_no_split(engine: Engine, athlete: Athlete) -> None:
    assert stored(engine, athlete).split is None


def test_the_defaults_make_no_row(engine: Engine, athlete: Athlete) -> None:
    assert save(engine, athlete, DEFAULTS) is False
    with Session(engine) as session:
        assert session.scalars(select(PlanningSetting)).all() == []


def test_only_a_split_makes_the_row_and_it_is_stored_as_an_object(
    engine: Engine, athlete: Athlete
) -> None:
    assert save(engine, athlete, Preferences(None, None, "trainer", split=THREE)) is True

    assert split_column(engine) == {"bike": 50, "run": 30, "swim": 20}
    assert stored(engine, athlete) == Preferences(None, None, "trainer", split=THREE)


def test_a_split_is_read_back_in_sport_order(engine: Engine, athlete: Athlete) -> None:
    sent: Split = (("swim", 30), ("bike", 70))

    save(engine, athlete, Preferences("sat", "mon", "outdoor", split=sent))

    assert stored(engine, athlete).split == (("bike", 70), ("swim", 30))


def test_a_whole_share_sent_as_a_float_is_stored_whole(engine: Engine, athlete: Athlete) -> None:
    save(engine, athlete, Preferences(None, None, "trainer", split=(("bike", 60.0), ("run", 40.0))))

    column = split_column(engine)
    assert column == {"bike": 60, "run": 40}
    assert isinstance(column, dict)
    assert all(type(share) is int for share in column.values())


def test_the_same_split_twice_in_any_order_writes_nothing(engine: Engine, athlete: Athlete) -> None:
    save(engine, athlete, Preferences("sat", "mon", "outdoor", split=THREE))
    before = every_table(engine)

    again: Split = (("swim", 20), ("run", 30), ("bike", 50))
    assert save(engine, athlete, Preferences("sat", "mon", "outdoor", split=again)) is False
    # Every column, `updated_at` among them, is as it was.
    assert every_table(engine) == before


def test_a_split_taken_away_is_null(engine: Engine, athlete: Athlete) -> None:
    save(engine, athlete, Preferences("sat", "mon", "outdoor", split=THREE))

    assert save(engine, athlete, Preferences("sat", "mon", "outdoor", split=None)) is True
    assert split_column(engine) is None
    assert stored(engine, athlete).split is None


def test_another_split_is_written(engine: Engine, athlete: Athlete) -> None:
    save(engine, athlete, Preferences(None, None, "trainer", split=THREE))

    other: Split = (("bike", 40), ("run", 40), ("swim", 20))
    assert save(engine, athlete, Preferences(None, None, "trainer", split=other)) is True
    assert split_column(engine) == {"bike": 40, "run": 40, "swim": 20}


def test_a_refused_split_writes_nothing(engine: Engine, athlete: Athlete) -> None:
    save(engine, athlete, Preferences("sat", "mon", "outdoor", split=THREE))
    before = every_table(engine)

    with pytest.raises(Refused) as refused:
        save(engine, athlete, Preferences("sat", "mon", "outdoor", split=()))

    assert refused.value.sentence == SPLIT_NOT_THE_WHOLE
    assert every_table(engine) == before


# --- the double threshold days ------------------------------------------------------------


def double_days_column(engine: Engine) -> object:
    with Session(engine) as session:
        return session.scalars(select(PlanningSetting.double_days)).one()


def test_before_anything_is_saved_there_are_no_double_days(
    engine: Engine, athlete: Athlete
) -> None:
    assert stored(engine, athlete).doubles == ()


def test_only_double_days_make_the_row_stored_as_an_array(engine: Engine, athlete: Athlete) -> None:
    assert save(engine, athlete, Preferences(None, None, "trainer", doubles=("tue",))) is True

    assert double_days_column(engine) == ["tue"]
    assert stored(engine, athlete) == Preferences(None, None, "trainer", doubles=("tue",))


def test_double_days_are_stored_and_read_back_in_weekday_order_a_day_twice_once(
    engine: Engine, athlete: Athlete
) -> None:
    save(engine, athlete, Preferences("sat", "mon", "outdoor", doubles=("fri", "tue", "fri")))

    assert double_days_column(engine) == ["tue", "fri"]
    assert stored(engine, athlete).doubles == ("tue", "fri")


def test_the_same_double_days_twice_in_any_order_write_nothing(
    engine: Engine, athlete: Athlete
) -> None:
    save(engine, athlete, Preferences("sat", "mon", "outdoor", doubles=("tue", "fri")))
    before = every_table(engine)

    again = Preferences("sat", "mon", "outdoor", doubles=("fri", "tue", "tue"))
    assert save(engine, athlete, again) is False
    # Every column, `updated_at` among them, is as it was.
    assert every_table(engine) == before


def test_double_days_taken_away_are_empty(engine: Engine, athlete: Athlete) -> None:
    save(engine, athlete, Preferences("sat", "mon", "outdoor", doubles=("tue",)))

    assert save(engine, athlete, Preferences("sat", "mon", "outdoor")) is True
    assert double_days_column(engine) == []
    assert stored(engine, athlete).doubles == ()


def test_refused_double_days_write_nothing(engine: Engine, athlete: Athlete) -> None:
    save(engine, athlete, Preferences("sat", "mon", "outdoor", doubles=("tue",)))
    before = every_table(engine)

    with pytest.raises(Refused) as refused:
        save(
            engine,
            athlete,
            Preferences("sat", "mon", "outdoor", bricks=(("fri", "bike_run"),), doubles=("fri",)),
        )

    assert refused.value.sentence == DOUBLE_ON_BRICK_DAY
    assert every_table(engine) == before
