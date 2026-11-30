"""Which activities count: not deleted, and not a copy of another one (spec 7.3)."""

import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)


def add_activity(session: Session, athlete: Athlete, intervals_id: str, **values: object) -> None:
    session.add(
        Activity(
            athlete_id=athlete.id,
            intervals_id=intervals_id,
            sport="bike",
            type="VirtualRide",
            start_time=datetime(2026, 11, 21, 10, 5, tzinfo=UTC),
            local_date=date(2026, 11, 21),
            raw={},
            **values,
        )
    )


def test_a_new_activity_has_no_copy_and_counts(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        add_activity(session, athlete, "i1")

    with Session(engine) as session:
        stored = session.scalars(select(Activity)).one()

    assert stored.dedup_group_id is None
    assert stored.is_canonical is True
    assert stored.counts is True


def test_a_deleted_activity_and_a_copy_do_not_count(engine: Engine) -> None:
    group = uuid.uuid7()
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        add_activity(session, athlete, "plain")
        add_activity(session, athlete, "deleted", deleted_at=NOW)
        add_activity(session, athlete, "kept copy", dedup_group_id=group)
        add_activity(session, athlete, "other copy", dedup_group_id=group, is_canonical=False)

    with Session(engine) as session:
        # The same rule asked of the database and of a loaded row.
        in_a_query = set(session.scalars(select(Activity.intervals_id).where(Activity.counts)))
        on_a_row = {a.intervals_id for a in session.scalars(select(Activity)) if a.counts}

    assert in_a_query == {"plain", "kept copy"}
    assert on_a_row == in_a_query


def test_an_activity_stored_before_copies_were_looked_for_counts(engine: Engine) -> None:
    # What migration 0004 leaves on the rows that were already there.
    with engine.begin() as connection:
        athlete_id = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete_id}
        )
        connection.execute(
            text(
                "insert into activity (id, athlete_id, intervals_id, sport, type, start_time, "
                "local_date, raw) values (:id, :athlete, 'i1', 'bike', 'Ride', now(), "
                "current_date, '{}')"
            ),
            {"id": uuid.uuid7(), "athlete": athlete_id},
        )

    with Session(engine) as session:
        stored = session.scalars(select(Activity)).one()

    assert stored.is_canonical is True
    assert stored.counts is True
