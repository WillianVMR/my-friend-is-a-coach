"""A value the athlete confirmed for a threshold, holding from a day (spec 3.1 and 6).

Every value here is made up.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Athlete, Threshold

pytestmark = pytest.mark.db

CONFIRMED = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
DAY = date(2026, 12, 1)


def an_athlete(session: Session) -> Athlete:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    return athlete


def a_threshold(athlete: Athlete, **values: Any) -> Threshold:
    values.setdefault("sport", "bike")
    values.setdefault("kind", "ftp")
    values.setdefault("value", 250.0)
    values.setdefault("source", "manual")
    values.setdefault("valid_from", DAY)
    values.setdefault("confirmed_at", CONFIRMED)
    return Threshold(athlete_id=athlete.id, **values)


def test_a_threshold_is_stored_with_the_athlete_it_belongs_to(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(a_threshold(athlete, value=245.0, source="imported"))

    with Session(engine) as session:
        stored = session.scalars(select(Threshold)).one()
        owner = session.get_one(Athlete, stored.athlete_id)

    assert stored.id.version == 7
    assert owner.name == "Test Athlete"
    assert (stored.sport, stored.kind, stored.value) == ("bike", "ftp", 245.0)
    assert (stored.source, stored.valid_from, stored.confirmed_at) == ("imported", DAY, CONFIRMED)


def test_a_day_can_hold_a_value_and_its_correction(engine: Engine) -> None:
    # Rows are only ever added: a correction is a second row for the same day.
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(a_threshold(athlete, value=250.0))
        session.add(a_threshold(athlete, value=255.0))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Threshold)) == 2


@pytest.mark.parametrize(
    "values",
    [
        {"sport": "other"},
        {"kind": "vo2max"},
        {"source": "guessed"},
        {"value": 0.0},
        {"value": -250.0},
    ],
)
def test_what_is_not_a_threshold_is_refused(engine: Engine, values: dict[str, Any]) -> None:
    with Session(engine) as session:
        athlete = an_athlete(session)
        session.add(a_threshold(athlete, **values))

        with pytest.raises(IntegrityError):
            session.commit()


@pytest.mark.parametrize(
    ("sport", "kind"),
    [("bike", "lthr"), ("bike", "max_hr"), ("run", "threshold_pace"), ("swim", "css")],
)
def test_every_kind_of_spec_6_can_be_stored(engine: Engine, sport: str, kind: str) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(a_threshold(athlete, sport=sport, kind=kind, source="estimated"))

    with Session(engine) as session:
        assert session.scalars(select(Threshold.kind)).one() == kind


def test_removing_an_athlete_removes_their_thresholds(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(a_threshold(athlete))

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Threshold)) == 0
