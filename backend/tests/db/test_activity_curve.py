"""Our own numbers for an activity, and its curve (spec 6 and 8.2)."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Activity, ActivityCurve, Athlete

pytestmark = pytest.mark.db


def add_activity(session: Session) -> Activity:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id="i100001",
        sport="bike",
        type="VirtualRide",
        start_time=datetime(2026, 11, 21, 10, 5, tzinfo=UTC),
        local_date=date(2026, 11, 21),
        raw={},
    )
    session.add(activity)
    session.flush()
    return activity


def test_a_new_activity_has_no_numbers_of_ours_yet(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity_id = add_activity(session).id

    with Session(engine) as session:
        stored = session.get_one(Activity, activity_id)

    assert stored.intervals_ftp is None
    assert stored.normalized_watts is None
    assert stored.load is None
    # Empty means: still to be computed.
    assert stored.model_version is None


def test_a_curve_is_stored_as_durations_and_best_values(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = add_activity(session)
        session.add(
            ActivityCurve(
                activity_id=activity.id,
                kind="power",
                durations=[5, 60, 300],
                best_values=[612.4, 344.0, 281.25],
            )
        )

    with Session(engine) as session:
        stored = session.scalars(select(ActivityCurve)).one()

    assert stored.id.version == 7
    assert stored.kind == "power"
    assert stored.durations == [5, 60, 300]
    assert stored.best_values == [612.4, 344.0, 281.25]
    assert stored.updated_at == stored.created_at


def test_an_activity_has_one_curve_of_each_kind(engine: Engine) -> None:
    with Session(engine) as session:
        activity = add_activity(session)
        session.add(
            ActivityCurve(activity_id=activity.id, kind="power", durations=[], best_values=[])
        )
        session.commit()

        session.add(
            ActivityCurve(activity_id=activity.id, kind="power", durations=[], best_values=[])
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_removing_an_activity_removes_its_curve(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = add_activity(session)
        session.add(
            ActivityCurve(activity_id=activity.id, kind="power", durations=[5], best_values=[1.0])
        )

    with Session(engine) as session, session.begin():
        session.execute(delete(Activity))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityCurve)) == 0
