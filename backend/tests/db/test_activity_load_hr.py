"""The heart rates an activity's heart-rate load of ours was worked out with, and whose,
Intervals.icu's heart-rate figures, the time at each heart rate, and the athlete's
weighting (spec 6 and 8.5).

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
from app.ingestion.encoding import encode_hr_time

pytestmark = pytest.mark.db

HEART_RATES = {"load_lthr": 160.0, "load_max_hr": 190.0, "load_rest_hr": 50.0}


def an_outdoor_ride(session: Session, **values: Any) -> Activity:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id="i100002",
        sport="bike",
        type="Ride",
        start_time=datetime(2026, 11, 22, 11, 30, tzinfo=UTC),
        local_date=date(2026, 11, 22),
        raw={},
        **values,
    )
    session.add(activity)
    return activity


STORED = (
    "load_lthr",
    "load_max_hr",
    "load_rest_hr",
    "load_hr_source",
    "intervals_hr_load",
    "intervals_lthr",
    "intervals_max_hr",
    "intervals_resting_hr",
    "hr_time",
)


@pytest.mark.parametrize(
    "values",
    [
        {"load": 88.4, **HEART_RATES, "load_hr_source": "ours"},
        {"load": 88.4, **HEART_RATES, "load_hr_source": "intervals"},
        {
            "intervals_hr_load": 91.2,
            "intervals_lthr": 161.0,
            "intervals_max_hr": 188.0,
            "intervals_resting_hr": 48.0,
        },
        {"hr_time": encode_hr_time([0.0] * 120 + [3.0, 6.5])},
        {"hr_time": encode_hr_time([])},
        {},
    ],
)
def test_heart_rates_with_whose_they_are_or_none_are_stored(
    engine: Engine, values: dict[str, Any]
) -> None:
    with Session(engine) as session, session.begin():
        an_outdoor_ride(session, **values)

    with Session(engine) as session:
        stored = session.scalars(select(Activity)).one()

    assert tuple(getattr(stored, name) for name in STORED) == tuple(
        values.get(name) for name in STORED
    )


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({**HEART_RATES, "load_hr_source": "manual"}, "ck_activity_load_hr_source"),
        (HEART_RATES, "ck_activity_load_hr_with_source"),
        ({"load_hr_source": "ours"}, "ck_activity_load_hr_with_source"),
        (
            {"load_lthr": 160.0, "load_max_hr": 190.0, "load_hr_source": "ours"},
            "ck_activity_load_hr_with_source",
        ),
        (
            {"load_lthr": 160.0, "load_rest_hr": 50.0, "load_hr_source": "ours"},
            "ck_activity_load_hr_with_source",
        ),
        (
            {"load_max_hr": 190.0, "load_rest_hr": 50.0, "load_hr_source": "ours"},
            "ck_activity_load_hr_with_source",
        ),
        (
            {**HEART_RATES, "load_rest_hr": 0.0, "load_hr_source": "ours"},
            "ck_activity_load_hr_order",
        ),
        (
            {**HEART_RATES, "load_rest_hr": 160.0, "load_hr_source": "ours"},
            "ck_activity_load_hr_order",
        ),
        (
            {**HEART_RATES, "load_lthr": 190.0, "load_hr_source": "intervals"},
            "ck_activity_load_hr_order",
        ),
        (
            {**HEART_RATES, "load_max_hr": 150.0, "load_hr_source": "intervals"},
            "ck_activity_load_hr_order",
        ),
        (
            {**HEART_RATES, "load_hr_source": "ours", "load_ftp": 250, "load_ftp_source": "ours"},
            "ck_activity_load_hr_or_ftp",
        ),
        (
            {
                **HEART_RATES,
                "load_hr_source": "ours",
                "load_pace": 250.0,
                "load_pace_source": "ours",
            },
            "ck_activity_load_hr_or_pace",
        ),
    ],
)
def test_what_is_not_heart_rates_with_whose_they_are_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        an_outdoor_ride(session, load=88.4, **values)

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint


@pytest.mark.parametrize("weighting", [1.67, 1.92, None])
def test_the_athlete_keeps_one_of_the_two_published_weightings_or_none(
    engine: Engine, weighting: float | None
) -> None:
    with Session(engine) as session, session.begin():
        session.add(Athlete(name="Test Athlete", hr_weighting=weighting))

    with Session(engine) as session:
        assert session.scalars(select(Athlete.hr_weighting)).one() == weighting


@pytest.mark.parametrize("weighting", [2.0, 1.9, 0.0, -1.67])
def test_any_other_weighting_is_refused(engine: Engine, weighting: float) -> None:
    with Session(engine) as session:
        session.add(Athlete(name="Test Athlete", hr_weighting=weighting))

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == "ck_athlete_hr_weighting"
