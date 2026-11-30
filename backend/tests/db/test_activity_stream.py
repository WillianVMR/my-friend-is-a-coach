"""Stored streams: one row per activity and channel (spec 6)."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Activity, ActivityStream, Athlete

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


def test_a_stream_is_stored_with_its_channel_sample_count_and_bytes(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = add_activity(session)
        session.add(
            ActivityStream(
                activity_id=activity.id, channel="power", sample_count=3, data=b"\x00\x01\xff"
            )
        )

    with Session(engine) as session:
        stored = session.scalars(select(ActivityStream)).one()

    assert stored.id.version == 7
    assert (stored.channel, stored.sample_count, stored.data) == ("power", 3, b"\x00\x01\xff")
    assert stored.created_at.tzinfo is not None
    assert stored.updated_at == stored.created_at


def test_an_activity_holds_each_channel_once(engine: Engine) -> None:
    with Session(engine) as session:
        activity = add_activity(session)
        session.add(
            ActivityStream(activity_id=activity.id, channel="time", sample_count=0, data=b"")
        )
        session.commit()

        session.add(
            ActivityStream(activity_id=activity.id, channel="time", sample_count=0, data=b"")
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_two_channels_of_one_activity_sit_side_by_side(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = add_activity(session)
        for channel in ("time", "heart_rate"):
            session.add(
                ActivityStream(activity_id=activity.id, channel=channel, sample_count=0, data=b"")
            )

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityStream)) == 2


def test_removing_an_activity_removes_its_streams(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = add_activity(session)
        session.add(
            ActivityStream(activity_id=activity.id, channel="time", sample_count=0, data=b"")
        )

    with Session(engine) as session, session.begin():
        session.execute(delete(Activity))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityStream)) == 0


def test_a_new_activity_has_not_had_its_streams_read(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity_id = add_activity(session).id

    with Session(engine) as session:
        stored = session.get_one(Activity, activity_id)

    assert stored.streams_fetched_at is None
    assert stored.streams_error is None
