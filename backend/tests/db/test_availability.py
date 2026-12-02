"""When the athlete can train: the weekly template and the days that differ (spec 3 and 6).

Every value here is made up.
"""

from datetime import date, time
from typing import Any

import pytest
from psycopg.errors import CheckViolation, UniqueViolation
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Athlete, AvailabilityOverride, AvailabilityWindow

pytestmark = pytest.mark.db

DAY = date(2027, 1, 14)


def an_athlete(session: Session) -> Athlete:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    return athlete


def a_window(athlete: Athlete, **values: Any) -> AvailabilityWindow:
    values.setdefault("weekday", "tue")
    values.setdefault("start_time", time(6, 0))
    values.setdefault("end_time", time(7, 30))
    return AvailabilityWindow(athlete_id=athlete.id, **values)


@pytest.mark.parametrize("sports", [None, ["bike", "run"]])
def test_a_window_is_stored_with_its_sports_or_any_sport(
    engine: Engine, sports: list[str] | None
) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_window(an_athlete(session), sports=sports))

    with Session(engine) as session:
        stored = session.scalars(select(AvailabilityWindow)).one()

    assert stored.id.version == 7
    assert (stored.weekday, stored.start_time, stored.end_time) == ("tue", time(6), time(7, 30))
    assert stored.sports == sports


def test_a_day_can_hold_several_windows(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(a_window(athlete))
        session.add(a_window(athlete, start_time=time(18, 0), end_time=time(19, 0)))
        session.add(a_window(athlete, weekday="sat"))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(AvailabilityWindow)) == 3


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"weekday": "monday"}, "ck_availability_window_weekday"),
        ({"end_time": time(6, 0)}, "ck_availability_window_span"),
        ({"end_time": time(5, 0)}, "ck_availability_window_span"),
    ],
)
def test_what_is_not_a_window_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_window(an_athlete(session), **values))

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint


def test_a_day_holds_one_window_for_each_start(engine: Engine) -> None:
    with Session(engine) as session:
        athlete = an_athlete(session)
        session.add(a_window(athlete))
        session.commit()

        session.add(a_window(athlete, end_time=time(8, 0)))
        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, UniqueViolation)
    assert (
        refused.value.orig.diag.constraint_name
        == "uq_availability_window_athlete_id_weekday_start_time"
    )


@pytest.mark.parametrize(
    "windows",
    [
        [],
        [
            {"start": "06:00", "end": "07:00", "sports": None},
            {"start": "17:30", "end": "19:00", "sports": ["bike"]},
        ],
    ],
)
def test_an_override_keeps_its_windows_or_says_the_day_is_not_available(
    engine: Engine, windows: list[dict[str, Any]]
) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(AvailabilityOverride(athlete_id=athlete.id, local_date=DAY, windows=windows))

    with Session(engine) as session:
        stored = session.scalars(select(AvailabilityOverride)).one()

    assert stored.id.version == 7
    assert (stored.local_date, stored.windows) == (DAY, windows)


def test_a_day_has_one_override(engine: Engine) -> None:
    with Session(engine) as session:
        athlete = an_athlete(session)
        session.add(AvailabilityOverride(athlete_id=athlete.id, local_date=DAY, windows=[]))
        session.commit()

        session.add(AvailabilityOverride(athlete_id=athlete.id, local_date=DAY, windows=[]))
        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, UniqueViolation)
    assert (
        refused.value.orig.diag.constraint_name == "uq_availability_override_athlete_id_local_date"
    )


def test_removing_an_athlete_removes_their_windows_and_overrides(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(a_window(athlete))
        session.add(AvailabilityOverride(athlete_id=athlete.id, local_date=DAY, windows=[]))

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(AvailabilityWindow)) == 0
        assert session.scalar(select(func.count()).select_from(AvailabilityOverride)) == 0
