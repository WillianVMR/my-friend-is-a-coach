"""The table of what the athlete says of a session's conditions (spec 6). All of it is made up."""

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.athlete.conditions import TEMPERATURE_MAX, TEMPERATURE_MIN
from app.db.models import Activity, ActivityConditions
from tests.db.test_activity_flag import an_activity

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 21, 18, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "values",
    [
        *({"temperature_c": one} for one in (TEMPERATURE_MIN, 0, TEMPERATURE_MAX)),
        *({"hot": one} for one in (True, False)),
        *({"at_altitude": one} for one in (True, False)),
        # That a row says something is the application's rule, not the table's.
        {},
    ],
)
def test_the_table_takes_whatever_the_application_keeps(
    engine: Engine, values: dict[str, Any]
) -> None:
    with Session(engine) as session, session.begin():
        activity = an_activity(session)
        session.add(ActivityConditions(activity_id=activity.id, said_at=NOW, **values))

    with Session(engine) as session:
        stored = session.scalars(select(ActivityConditions)).one()
        assert {"hot": None, "at_altitude": None, "temperature_c": None} | values == {
            "hot": stored.hot,
            "at_altitude": stored.at_altitude,
            "temperature_c": stored.temperature_c,
        }


@pytest.mark.parametrize("temperature", [TEMPERATURE_MIN - 1, TEMPERATURE_MAX + 1])
def test_the_table_refuses_a_temperature_out_of_its_bounds(
    engine: Engine, temperature: int
) -> None:
    with Session(engine) as session:
        activity = an_activity(session)
        session.add(
            ActivityConditions(activity_id=activity.id, said_at=NOW, temperature_c=temperature)
        )
        with pytest.raises(IntegrityError, match="ck_activity_conditions_temperature_c"):
            session.flush()


def test_what_was_said_goes_with_its_activity(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = an_activity(session)
        session.add(ActivityConditions(activity_id=activity.id, hot=True, said_at=NOW))
        session.flush()
        session.execute(delete(Activity))
        assert session.scalar(select(func.count()).select_from(ActivityConditions)) == 0
