"""A stretch of a recording that a stream check flagged (spec 6 and 7.4). All made up."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Activity, ActivityFlag, Athlete

pytestmark = pytest.mark.db


def an_activity(session: Session) -> Activity:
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
    )
    session.add(activity)
    session.flush()
    return activity


def a_flag(activity: Activity, **values: Any) -> ActivityFlag:
    values.setdefault("kind", "power_spike")
    values.setdefault("start_seconds", 1867.0)
    values.setdefault("end_seconds", 1869.0)
    return ActivityFlag(activity_id=activity.id, **values)


def test_a_flag_is_stored_with_the_activity_it_is_about(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_flag(an_activity(session), kind="hr_dropout"))

    with Session(engine) as session:
        stored = session.scalars(select(ActivityFlag)).one()
        about = session.get_one(Activity, stored.activity_id)

    assert stored.id.version == 7
    assert about.intervals_id == "i100001"
    assert (stored.kind, stored.start_seconds, stored.end_seconds) == ("hr_dropout", 1867.0, 1869.0)


def test_an_activity_can_hold_several_flags_of_one_kind_and_of_others(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = an_activity(session)
        session.add(a_flag(activity))
        session.add(a_flag(activity, start_seconds=2400.0, end_seconds=2400.0))
        session.add(a_flag(activity, kind="gap"))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityFlag)) == 3


def test_a_stretch_is_flagged_once_for_each_kind(engine: Engine) -> None:
    with Session(engine) as session:
        activity = an_activity(session)
        session.add(a_flag(activity))
        session.commit()

        session.add(a_flag(activity, end_seconds=1900.0))
        with pytest.raises(IntegrityError):
            session.commit()


@pytest.mark.parametrize(
    "values",
    [
        {"kind": "bad_data"},
        # A stretch does not end before it starts.
        {"start_seconds": 1869.0, "end_seconds": 1867.0},
    ],
)
def test_what_is_not_a_flag_is_refused(engine: Engine, values: dict[str, Any]) -> None:
    with Session(engine) as session:
        session.add(a_flag(an_activity(session), **values))

        with pytest.raises(IntegrityError):
            session.commit()


def test_removing_an_athlete_removes_the_flags_of_their_activities(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_flag(an_activity(session)))

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityFlag)) == 0
