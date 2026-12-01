"""The athlete's own word on a recording and its copies: one row per activity (spec 6 and 7.3)."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete, DedupChoice

pytestmark = pytest.mark.db

CHOSEN = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)


def an_activity(session: Session) -> Activity:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    activity = Activity(
        athlete_id=athlete.id,
        intervals_id="i100003",
        sport="bike",
        type="Ride",
        start_time=datetime(2026, 11, 21, 10, 5, 40, tzinfo=UTC),
        local_date=date(2026, 11, 21),
        raw={},
    )
    session.add(activity)
    session.flush()
    return activity


def test_a_choice_is_stored_with_the_activity_it_is_about(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = an_activity(session)
        session.add(DedupChoice(activity_id=activity.id, choice="counts", chosen_at=CHOSEN))

    with Session(engine) as session:
        stored = session.scalars(select(DedupChoice)).one()
        about = session.get_one(Activity, stored.activity_id)

    assert stored.id.version == 7
    assert about.intervals_id == "i100003"
    assert (stored.choice, stored.chosen_at) == ("counts", CHOSEN)


def test_an_activity_has_one_choice_at_most(engine: Engine) -> None:
    with Session(engine) as session:
        activity = an_activity(session)
        session.add(DedupChoice(activity_id=activity.id, choice="counts", chosen_at=CHOSEN))
        session.commit()

        session.add(DedupChoice(activity_id=activity.id, choice="alone", chosen_at=CHOSEN))
        with pytest.raises(IntegrityError):
            session.commit()


def test_a_choice_is_one_of_the_two_there_are(engine: Engine) -> None:
    with Session(engine) as session:
        activity = an_activity(session)
        session.add(DedupChoice(activity_id=activity.id, choice="whatever", chosen_at=CHOSEN))

        with pytest.raises(IntegrityError):
            session.commit()


def test_removing_an_athlete_removes_the_choices_about_their_activities(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        activity = an_activity(session)
        session.add(DedupChoice(activity_id=activity.id, choice="alone", chosen_at=CHOSEN))

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(DedupChoice)) == 0
