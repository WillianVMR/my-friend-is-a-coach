"""Where an activity came from, and what names it there (spec 6, migrations 0044 and 0045)."""

from datetime import UTC, date, datetime

import pytest
from psycopg.errors import UniqueViolation
from sqlalchemy import CheckConstraint, Engine, func, inspect, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Activity, Athlete
from app.ingestion.origin import FILE, GARMIN, INTERVALS
from tests.db.test_plan import assert_check, refused

pytestmark = pytest.mark.db


def an_athlete(session: Session) -> Athlete:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    return athlete


def add_activity(session: Session, athlete: Athlete, **values: str) -> None:
    session.add(
        Activity(
            athlete_id=athlete.id,
            sport="bike",
            type="Ride",
            start_time=datetime(2026, 11, 21, 10, 5, tzinfo=UTC),
            local_date=date(2026, 11, 21),
            raw={},
            **values,
        )
    )


def test_the_migrated_table_holds_the_checks_the_model_names(engine: Engine) -> None:
    in_the_model = {
        str(one.name)
        for one in Base.metadata.tables["activity"].constraints
        if isinstance(one, CheckConstraint)
    }
    in_the_database = {one["name"] for one in inspect(engine).get_check_constraints("activity")}
    assert in_the_database == in_the_model


def test_an_activity_is_of_intervals_unless_it_says_otherwise(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        add_activity(session, an_athlete(session), intervals_id="i1")

    with Session(engine) as session:
        stored = session.scalars(select(Activity)).one()
    assert (stored.origin, stored.intervals_id, stored.origin_id) == (INTERVALS, "i1", None)


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"origin": INTERVALS}, "ck_activity_origin_intervals_id"),
        ({"intervals_id": "i1", "origin_id": "a:1"}, "ck_activity_origin_origin_id"),
        ({"origin": FILE}, "ck_activity_origin_origin_id"),
        (
            {"origin": FILE, "origin_id": "a:1", "intervals_id": "i1"},
            "ck_activity_origin_intervals_id",
        ),
        ({"origin": GARMIN}, "ck_activity_origin_origin_id"),
        (
            {"origin": GARMIN, "origin_id": "12:1", "intervals_id": "i1"},
            "ck_activity_origin_intervals_id",
        ),
        ({"origin": "elsewhere", "origin_id": "a:1"}, "ck_activity_origin"),
    ],
)
def test_what_is_not_an_origin_is_refused(
    engine: Engine, values: dict[str, str], constraint: str
) -> None:
    with Session(engine) as session:
        add_activity(session, an_athlete(session), **values)

        assert_check(refused(session), constraint)


def test_an_athlete_has_each_recording_of_a_file_once(engine: Engine) -> None:
    with Session(engine) as session:
        athlete = an_athlete(session)
        add_activity(session, athlete, origin=FILE, origin_id="a:1")
        add_activity(session, athlete, origin=FILE, origin_id="a:2")
        # Another athlete's upload of the same file.
        add_activity(session, an_athlete(session), origin=FILE, origin_id="a:1")
        # A Garmin workout that is named the same is another recording.
        add_activity(session, athlete, origin=GARMIN, origin_id="a:1")
        # Intervals.icu's have no such id, and any number of them stand together.
        add_activity(session, athlete, intervals_id="i1")
        add_activity(session, athlete, intervals_id="i2")
        session.commit()
        assert session.scalar(select(func.count()).select_from(Activity)) == 6

        add_activity(session, athlete, origin=FILE, origin_id="a:1")
        error = refused(session)

    assert isinstance(error.orig, UniqueViolation)
    assert error.orig.diag.constraint_name == "uq_activity_athlete_id_origin_origin_id"
