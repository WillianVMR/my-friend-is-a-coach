"""The athlete's two numbers of the conditions, as the table takes them (spec 6). Made up."""

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.athlete.conditions import (
    ALTITUDE_FROM_MAX,
    ALTITUDE_FROM_MIN,
    TEMPERATURE_MAX,
    TEMPERATURE_MIN,
)
from app.db.models import Athlete

pytestmark = pytest.mark.db


@pytest.mark.parametrize(
    ("hot", "altitude"),
    [
        (None, None),
        (TEMPERATURE_MIN, ALTITUDE_FROM_MIN),
        (TEMPERATURE_MAX, ALTITUDE_FROM_MAX),
        (0, None),
    ],
)
def test_the_table_takes_whatever_the_application_keeps(
    engine: Engine, hot: int | None, altitude: int | None
) -> None:
    with Session(engine) as session, session.begin():
        session.add(Athlete(name="Test Athlete", hot_from_c=hot, altitude_from_m=altitude))

    with Session(engine) as session:
        row = session.scalars(select(Athlete)).one()
        assert (row.hot_from_c, row.altitude_from_m) == (hot, altitude)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("hot_from_c", TEMPERATURE_MIN - 1),
        ("hot_from_c", TEMPERATURE_MAX + 1),
        ("altitude_from_m", ALTITUDE_FROM_MIN - 1),
        ("altitude_from_m", ALTITUDE_FROM_MAX + 1),
    ],
)
def test_the_table_refuses_a_number_out_of_its_bounds(
    engine: Engine, column: str, value: int
) -> None:
    with Session(engine) as session:
        session.add(Athlete(name="Test Athlete", **{column: value}))
        with pytest.raises(IntegrityError, match=f"ck_athlete_{column}"):
            session.flush()
