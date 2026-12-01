"""The FTP an activity's load of ours was worked out with, and whose (spec 8.5). All made up."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from psycopg.errors import CheckViolation
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete

pytestmark = pytest.mark.db


def an_activity(session: Session, **values: Any) -> Activity:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id="i100001",
        sport="bike",
        type="VirtualRide",
        start_time=datetime(2026, 11, 21, 10, 5, 12, tzinfo=UTC),
        local_date=date(2026, 11, 21),
        raw={},
        **values,
    )
    session.add(activity)
    return activity


@pytest.mark.parametrize(
    "values",
    [
        {"load": 61.5, "load_ftp": 244, "load_ftp_source": "ours"},
        {"load": 61.5, "load_ftp": 231, "load_ftp_source": "intervals"},
        {},
    ],
)
def test_an_ftp_with_whose_it_is_or_neither_is_stored(
    engine: Engine, values: dict[str, Any]
) -> None:
    with Session(engine) as session, session.begin():
        an_activity(session, **values)

    with Session(engine) as session:
        stored = session.scalars(select(Activity)).one()

    assert (stored.load_ftp, stored.load_ftp_source) == (
        values.get("load_ftp"),
        values.get("load_ftp_source"),
    )


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"load_ftp": 244, "load_ftp_source": "manual"}, "ck_activity_load_ftp_source"),
        ({"load_ftp": 244}, "ck_activity_load_ftp_with_source"),
        ({"load_ftp_source": "ours"}, "ck_activity_load_ftp_with_source"),
        ({"load_ftp": 0, "load_ftp_source": "ours"}, "ck_activity_load_ftp"),
        ({"load_ftp": -244, "load_ftp_source": "intervals"}, "ck_activity_load_ftp"),
    ],
)
def test_what_is_not_an_ftp_with_whose_it_is_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        an_activity(session, load=61.5, **values)

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint
