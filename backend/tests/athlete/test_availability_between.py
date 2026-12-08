"""The single days stored between two days, past ones included (step 11 of stage 3).

Every day and window here is made up.
"""

from datetime import date, time

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.athlete.availability import Override, Window, overrides_between, to_stored
from app.db.models import Athlete, AvailabilityOverride

pytestmark = pytest.mark.db

MORNING = Window(start=time(6, 0), end=time(7, 30), sports=None)
EVENING = Window(start=time(18, 0), end=time(19, 0), sports=("run",))


def stored(session: Session, athlete_id: object, day: date, *windows: Window) -> None:
    session.add(
        AvailabilityOverride(athlete_id=athlete_id, local_date=day, windows=to_stored(windows))
    )


def test_the_single_days_between_two_days_are_read_both_included_oldest_first(
    engine: Engine,
) -> None:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete", timezone="UTC")
        other = Athlete(name="Another Athlete", timezone="UTC")
        session.add_all([athlete, other])
        session.flush()
        # Given out of order; the 13th and the 21st are outside the days asked.
        stored(session, athlete.id, date(2027, 1, 20), EVENING)
        stored(session, athlete.id, date(2027, 1, 13), MORNING)
        stored(session, athlete.id, date(2027, 1, 14))
        stored(session, athlete.id, date(2027, 1, 21), MORNING)
        stored(session, athlete.id, date(2027, 1, 16), MORNING, EVENING)
        stored(session, other.id, date(2027, 1, 15), MORNING)
        athlete_id = athlete.id

    with Session(engine) as session:
        found = overrides_between(session, athlete_id, date(2027, 1, 14), date(2027, 1, 20))

    # The 14th (no window), the 16th and the 20th: whatever today is, a day that has
    # passed is read like any other; another athlete's day is not.
    assert found == [
        Override(day=date(2027, 1, 14), windows=[]),
        Override(day=date(2027, 1, 16), windows=[MORNING, EVENING]),
        Override(day=date(2027, 1, 20), windows=[EVENING]),
    ]


def test_one_day_asked_reads_that_day_alone(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete", timezone="UTC")
        session.add(athlete)
        session.flush()
        stored(session, athlete.id, date(2027, 1, 15), MORNING)
        stored(session, athlete.id, date(2027, 1, 16), EVENING)
        athlete_id = athlete.id

    with Session(engine) as session:
        assert overrides_between(session, athlete_id, date(2027, 1, 16), date(2027, 1, 16)) == [
            Override(day=date(2027, 1, 16), windows=[EVENING])
        ]
        assert overrides_between(session, athlete_id, date(2027, 1, 17), date(2027, 1, 16)) == []
