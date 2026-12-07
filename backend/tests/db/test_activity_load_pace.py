"""The threshold pace an activity's load of ours was worked out with, and whose (spec 8.5).

All made up.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from psycopg.errors import CheckViolation
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete

pytestmark = pytest.mark.db


def a_swim(session: Session, **values: Any) -> Activity:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id="i100004",
        sport="swim",
        type="Swim",
        start_time=datetime(2026, 11, 20, 9, 30, tzinfo=UTC),
        local_date=date(2026, 11, 20),
        raw={},
        **values,
    )
    session.add(activity)
    return activity


@pytest.mark.parametrize(
    "values",
    [
        {"load": 72.9, "load_pace": 100.5, "load_pace_source": "ours"},
        {"load": 72.9, "load_pace": 100 / 1.2, "load_pace_source": "intervals"},
        {"intervals_threshold_pace": 1.2, "intervals_pace_load": 38.7},
        {},
    ],
)
def test_a_pace_with_whose_it_is_or_neither_is_stored(
    engine: Engine, values: dict[str, Any]
) -> None:
    with Session(engine) as session, session.begin():
        a_swim(session, **values)

    with Session(engine) as session:
        stored = session.scalars(select(Activity)).one()

    assert (
        stored.load_pace,
        stored.load_pace_source,
        stored.intervals_threshold_pace,
        stored.intervals_pace_load,
    ) == (
        values.get("load_pace"),
        values.get("load_pace_source"),
        values.get("intervals_threshold_pace"),
        values.get("intervals_pace_load"),
    )


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"load_pace": 100.5, "load_pace_source": "manual"}, "ck_activity_load_pace_source"),
        ({"load_pace": 100.5}, "ck_activity_load_pace_with_source"),
        ({"load_pace_source": "ours"}, "ck_activity_load_pace_with_source"),
        ({"load_pace": 0.0, "load_pace_source": "ours"}, "ck_activity_load_pace"),
        ({"load_pace": -80.0, "load_pace_source": "intervals"}, "ck_activity_load_pace"),
        (
            {
                "load_pace": 100.5,
                "load_pace_source": "ours",
                "load_ftp": 250,
                "load_ftp_source": "ours",
            },
            "ck_activity_load_pace_or_ftp",
        ),
    ],
)
def test_what_is_not_a_pace_with_whose_it_is_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        a_swim(session, load=72.9, **values)

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint
