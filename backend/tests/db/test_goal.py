"""What the athlete trains for (spec 3 and 6). Every value here is made up."""

from datetime import date
from typing import Any

import pytest
from psycopg.errors import CheckViolation
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Athlete, Goal

pytestmark = pytest.mark.db


def an_athlete(session: Session) -> Athlete:
    athlete = Athlete(name="Test Athlete")
    session.add(athlete)
    session.flush()
    return athlete


def an_event(athlete: Athlete, **values: Any) -> Goal:
    values.setdefault("type", "event")
    values.setdefault("name", "Made-up Gran Fondo")
    values.setdefault("discipline", "cycling")
    values.setdefault("sports", ["bike"])
    values.setdefault("event_date", date(2027, 5, 16))
    values.setdefault("distance_m", 160_000)
    values.setdefault("priority", "A")
    values.setdefault("status", "active")
    return Goal(athlete_id=athlete.id, **values)


def test_an_event_is_stored_with_the_athlete_it_belongs_to(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(an_event(an_athlete(session), duration_s=19_800))

    with Session(engine) as session:
        stored = session.scalars(select(Goal)).one()
        owner = session.get_one(Athlete, stored.athlete_id)

    assert stored.id.version == 7
    assert owner.name == "Test Athlete"
    assert (stored.type, stored.name, stored.discipline, stored.sports) == (
        "event",
        "Made-up Gran Fondo",
        "cycling",
        ["bike"],
    )
    assert (stored.event_date, stored.distance_m, stored.duration_s, stored.target_s) == (
        date(2027, 5, 16),
        160_000,
        19_800,
        None,
    )
    assert (stored.priority, stored.light_days, stored.status) == ("A", None, "active")
    assert stored.created_at is not None
    assert stored.updated_at is not None


@pytest.mark.parametrize(
    "values",
    [
        {"distance_m": 160_000, "duration_s": None},
        {"distance_m": None, "duration_s": 19_800},
    ],
)
def test_an_event_with_a_distance_or_a_duration_alone_is_stored(
    engine: Engine, values: dict[str, Any]
) -> None:
    with Session(engine) as session, session.begin():
        session.add(an_event(an_athlete(session), **values))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Goal)) == 1


def test_a_base_row_needs_no_day_priority_discipline_or_size(engine: Engine) -> None:
    # The application writes no base: the table still takes one.
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(
            Goal(
                athlete_id=athlete.id,
                type="base",
                name="Made-up goal",
                sports=[],
                status="active",
            )
        )

    with Session(engine) as session:
        stored = session.scalars(select(Goal)).one()

    assert (stored.event_date, stored.priority, stored.discipline) == (None, None, None)
    assert (stored.distance_m, stored.duration_s) == (None, None)


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"event_date": None}, "ck_goal_event"),
        ({"priority": None}, "ck_goal_event"),
        ({"discipline": None}, "ck_goal_event"),
        ({"distance_m": None, "duration_s": None}, "ck_goal_event"),
        ({"type": "race"}, "ck_goal_type"),
        ({"discipline": "rowing"}, "ck_goal_discipline"),
        ({"priority": "D"}, "ck_goal_priority"),
        ({"status": "deleted"}, "ck_goal_status"),
        ({"distance_m": 0}, "ck_goal_distance_m"),
        ({"duration_s": -60}, "ck_goal_duration_s"),
        ({"target_s": 0}, "ck_goal_target_s"),
        ({"priority": "B", "light_days": 2}, "ck_goal_light_days"),
        ({"priority": "B", "light_days": 6}, "ck_goal_light_days"),
        ({"priority": "A", "light_days": 3}, "ck_goal_light_days"),
        ({"priority": "C", "light_days": 5}, "ck_goal_light_days"),
    ],
)
def test_what_is_not_a_goal_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(an_event(an_athlete(session), **values))

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint


@pytest.mark.parametrize(
    ("priority", "light_days"), [("B", 3), ("B", 4), ("B", 5), ("B", None), ("C", None)]
)
def test_a_b_event_keeps_3_to_5_lighter_days_or_none_and_another_none(
    engine: Engine, priority: str, light_days: int | None
) -> None:
    with Session(engine) as session, session.begin():
        session.add(an_event(an_athlete(session), priority=priority, light_days=light_days))

    with Session(engine) as session:
        stored = session.scalars(select(Goal)).one()

    assert (stored.priority, stored.light_days) == (priority, light_days)


def test_an_athlete_can_hold_several_active_events(engine: Engine) -> None:
    # One event in force is the application's rule: an event whose day has
    # passed stays active in storage.
    with Session(engine) as session, session.begin():
        athlete = an_athlete(session)
        session.add(an_event(athlete, event_date=date(2026, 3, 1)))
        session.add(an_event(athlete))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Goal)) == 2


def test_removing_an_athlete_removes_their_goals(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        session.add(an_event(an_athlete(session)))

    with Session(engine) as session, session.begin():
        session.execute(delete(Athlete))

    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Goal)) == 0


# --- a marker goal (migration 0028) -------------------------------------------------------------


def a_marker_goal(athlete: Athlete, **values: Any) -> Goal:
    values.setdefault("type", "marker")
    values.setdefault("name", "")
    values.setdefault("sports", ["bike"])
    values.setdefault("marker", "ftp")
    values.setdefault("event_date", date(2027, 2, 21))
    values.setdefault("focus_weeks", 8)
    values.setdefault("status", "active")
    return Goal(athlete_id=athlete.id, **values)


@pytest.mark.parametrize(
    ("marker", "sport", "target_value"),
    [("ftp", "bike", 265.0), ("threshold_pace", "run", 245.0), ("css", "swim", 100.5)],
)
def test_a_marker_goal_is_stored_with_an_empty_name_and_no_event_field(
    engine: Engine, marker: str, sport: str, target_value: float
) -> None:
    with Session(engine) as session, session.begin():
        session.add(
            a_marker_goal(
                an_athlete(session), marker=marker, sports=[sport], target_value=target_value
            )
        )

    with Session(engine) as session:
        stored = session.scalars(select(Goal)).one()

    assert (stored.type, stored.name, stored.marker, stored.sports) == (
        "marker",
        "",
        marker,
        [sport],
    )
    assert (stored.event_date, stored.focus_weeks, stored.target_value) == (
        date(2027, 2, 21),
        8,
        target_value,
    )
    assert (stored.discipline, stored.priority, stored.distance_m, stored.duration_s) == (
        None,
        None,
        None,
        None,
    )


@pytest.mark.parametrize("focus_weeks", [6, 7, 8])
def test_a_marker_goal_keeps_a_block_of_6_to_8_weeks_and_no_target(
    engine: Engine, focus_weeks: int
) -> None:
    with Session(engine) as session, session.begin():
        session.add(a_marker_goal(an_athlete(session), focus_weeks=focus_weeks))

    with Session(engine) as session:
        stored = session.scalars(select(Goal)).one()

    assert (stored.focus_weeks, stored.target_value) == (focus_weeks, None)


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"marker": "lthr"}, "ck_goal_marker"),
        ({"marker": None}, "ck_goal_marker_type"),
        ({"event_date": None}, "ck_goal_marker_goal"),
        ({"focus_weeks": None}, "ck_goal_marker_goal"),
        ({"focus_weeks": 5}, "ck_goal_marker_goal"),
        ({"focus_weeks": 9}, "ck_goal_marker_goal"),
        ({"target_value": 0.0}, "ck_goal_target_value"),
        ({"target_value": -1.0}, "ck_goal_target_value"),
    ],
)
def test_what_is_not_a_marker_goal_is_refused(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(a_marker_goal(an_athlete(session), **values))

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"marker": "ftp"}, "ck_goal_marker_type"),
        ({"focus_weeks": 8}, "ck_goal_focus_weeks"),
        ({"target_value": 265.0}, "ck_goal_target_value"),
    ],
)
def test_an_event_holds_no_marker_block_or_target(
    engine: Engine, values: dict[str, Any], constraint: str
) -> None:
    with Session(engine) as session:
        session.add(an_event(an_athlete(session), **values))

        with pytest.raises(IntegrityError) as refused:
            session.commit()

    assert isinstance(refused.value.orig, CheckViolation)
    assert refused.value.orig.diag.constraint_name == constraint
