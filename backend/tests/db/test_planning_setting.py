"""The athlete's limits and preferences for planning, one row each (spec 3 and 6).

Every value here is made up.
"""

from typing import Any

import pytest
from psycopg.errors import CheckViolation, UniqueViolation
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Athlete, PlanningSetting

pytestmark = pytest.mark.db


def an_athlete(session: Session) -> Athlete:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    return athlete


def test_a_new_row_holds_the_defaults(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(PlanningSetting(athlete_id=an_athlete(session).id))

    with Session(engine) as session:
        stored = session.scalars(select(PlanningSetting)).one()

    assert stored.id.version == 7
    assert (stored.max_sessions_per_day, stored.weekly_minutes_max) == (2, None)
    assert (stored.long_ride_day, stored.rest_day, stored.easy_rides) == (None, None, "trainer")
    assert stored.long_run_day is None
    assert stored.bricks == {}
    assert stored.double_days == []


@pytest.mark.parametrize(
    "values",
    [
        {
            "max_sessions_per_day": 1,
            "weekly_minutes_max": 450,
            "long_ride_day": "sat",
            "rest_day": "mon",
            "easy_rides": "outdoor",
        },
        {"long_ride_day": "sun", "rest_day": None},
        {"long_ride_day": None, "rest_day": "fri"},
        {"long_ride_day": "sat", "rest_day": "mon", "long_run_day": "thu"},
        # The table does not hold the day after the long ride: the rules do.
        {"long_ride_day": "sat", "rest_day": None, "long_run_day": "sun"},
        {"long_ride_day": None, "rest_day": None, "long_run_day": "wed"},
        # The table holds an object; the rules judge its days and kinds.
        {"bricks": {"sat": "bike_run", "tue": "swim_bike"}},
        # The table holds an array; the rules judge its days.
        {"double_days": ["tue", "thu"]},
    ],
)
def test_limits_and_preferences_are_stored(engine: Engine, values: dict[str, Any]) -> None:
    with Session(engine) as session, session.begin():
        session.add(PlanningSetting(athlete_id=an_athlete(session).id, **values))

    with Session(engine) as session:
        stored = session.scalars(select(PlanningSetting)).one()

    assert {name: getattr(stored, name) for name in values} == values


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"max_sessions_per_day": 0}, "ck_planning_setting_max_sessions_per_day"),
        ({"max_sessions_per_day": 3}, "ck_planning_setting_max_sessions_per_day"),
        ({"weekly_minutes_max": 0}, "ck_planning_setting_weekly_minutes_max"),
        ({"long_ride_day": "saturday"}, "ck_planning_setting_long_ride_day"),
        ({"rest_day": "Mon"}, "ck_planning_setting_rest_day"),
        ({"long_ride_day": "sat", "rest_day": "sat"}, "ck_planning_setting_long_ride_not_rest"),
        ({"easy_rides": "gravel"}, "ck_planning_setting_easy_rides"),
        ({"long_run_day": "thursday"}, "ck_planning_setting_long_run_day"),
        ({"long_run_day": "mon", "rest_day": "mon"}, "ck_planning_setting_long_run_not_rest"),
        (
            {"long_run_day": "sat", "long_ride_day": "sat"},
            "ck_planning_setting_long_run_not_long_ride",
        ),
        ({"bricks": ["sat", "bike_run"]}, "ck_planning_setting_bricks"),
        ({"bricks": "sat"}, "ck_planning_setting_bricks"),
        ({"double_days": {"tue": True}}, "ck_planning_setting_double_days"),
        ({"double_days": "tue"}, "ck_planning_setting_double_days"),
    ],
)
def test_what_is_not_a_planning_setting_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(PlanningSetting(athlete_id=an_athlete(session).id, **values))

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint


def test_an_athlete_has_one_row(engine: Engine) -> None:
    with Session(engine) as session:
        athlete = an_athlete(session)
        session.add(PlanningSetting(athlete_id=athlete.id))
        session.commit()

        session.add(PlanningSetting(athlete_id=athlete.id, easy_rides="outdoor"))
        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, UniqueViolation)
    assert refused.value.orig.diag.constraint_name == "uq_planning_setting_athlete_id"


def test_removing_an_athlete_removes_their_row(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(PlanningSetting(athlete_id=an_athlete(session).id))

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(PlanningSetting)) == 0
