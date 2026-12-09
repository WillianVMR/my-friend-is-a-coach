"""A marker goal stored beside events: one goal in force, set aside, taken back (spec 3.2, 6).

Every value here is made up.
"""

import uuid
from datetime import date
from typing import Any

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.athlete import goals
from app.athlete.goals import (
    ALREADY_A_MARKER,
    ALREADY_AN_EVENT,
    FOCUS_WEEKS_OUT_OF_BOUNDS,
    THE_TEST_DAY_HAS_PASSED,
    MarkerSent,
    NoSuchGoal,
    NotNow,
    Refused,
    Sent,
    change_event,
    change_marker,
    set_event,
    set_marker,
)
from app.db.models import Athlete, Goal

pytestmark = pytest.mark.db

TODAY = date(2026, 12, 1)


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def a_marker(**changed: Any) -> MarkerSent:
    said: dict[str, Any] = {
        "marker": "ftp",
        "day": date(2027, 1, 31),
        "focus_weeks": None,
        "target_value": 265.0,
        "target_pace": None,
    }
    said.update(changed)
    return MarkerSent(**said)


def an_event(**changed: Any) -> Sent:
    said: dict[str, Any] = {
        "name": "Made-up Gran Fondo",
        "day": date(2027, 5, 16),
        "discipline": "cycling",
        "event_format": None,
        "legs": None,
        "distance_km": 120.0,
        "duration": None,
        "priority": "A",
        "light_days": None,
    }
    said.update(changed)
    return Sent(**said)


def rows(engine: Engine) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(Goal.__table__).order_by(Goal.id))]


def setting(engine: Engine, athlete: Athlete, said: MarkerSent, today: date = TODAY) -> bool:
    with Session(engine) as session, session.begin():
        return set_marker(session, session.get_one(Athlete, athlete.id), said, today=today)


def setting_event(engine: Engine, athlete: Athlete, said: Sent) -> bool:
    with Session(engine) as session, session.begin():
        return set_event(session, session.get_one(Athlete, athlete.id), said, today=TODAY)


def changing(
    engine: Engine,
    athlete: Athlete,
    goal_id: uuid.UUID,
    said: MarkerSent,
    status: Any = "active",
    today: date = TODAY,
) -> bool:
    with Session(engine) as session, session.begin():
        return change_marker(
            session, session.get_one(Athlete, athlete.id), goal_id, said, status, today=today
        )


def changing_event(
    engine: Engine, athlete: Athlete, goal_id: uuid.UUID, said: Sent, status: Any = "active"
) -> bool:
    with Session(engine) as session, session.begin():
        return change_event(
            session, session.get_one(Athlete, athlete.id), goal_id, said, status, today=TODAY
        )


def the_only(engine: Engine) -> Goal:
    with Session(engine) as session:
        return session.scalars(select(Goal)).one()


def ids(engine: Engine) -> dict[str, uuid.UUID]:
    with Session(engine) as session:
        return {row.type: row.id for row in session.scalars(select(Goal))}


# --- setting ---------------------------------------------------------------------------------


def test_a_marker_goal_set_is_stored_with_its_sport_an_empty_name_and_no_event_field(
    engine: Engine, athlete: Athlete
) -> None:
    assert setting(engine, athlete, a_marker(marker="css", target_value=None, target_pace="1:40.5"))

    stored = the_only(engine)
    assert (stored.athlete_id, stored.type, stored.status, stored.name) == (
        athlete.id,
        "marker",
        "active",
        "",
    )
    # None said: 8 weeks; 1:40.5 is 60 + 40 + 0.5 = 100.5 seconds per 100 m.
    assert (stored.marker, stored.sports, stored.event_date) == ("css", ["swim"], date(2027, 1, 31))
    assert (stored.focus_weeks, stored.target_value) == (8, 100.5)
    assert (stored.discipline, stored.format, stored.distance_m, stored.duration_s) == (
        None,
        None,
        None,
        None,
    )
    assert (stored.priority, stored.light_days, stored.target_s) == (None, None, None)


def test_the_same_marker_goal_sent_twice_writes_nothing(engine: Engine, athlete: Athlete) -> None:
    assert setting(engine, athlete, a_marker()) is True
    before = rows(engine)

    assert setting(engine, athlete, a_marker()) is False

    assert rows(engine) == before


@pytest.mark.parametrize(
    "changed",
    [
        {"marker": "threshold_pace", "target_value": None, "target_pace": "4:05"},
        {"day": date(2027, 2, 7)},
        {"focus_weeks": 7},
        {"target_value": 270.0},
        {"target_value": None},
    ],
)
def test_another_marker_goal_while_one_is_in_force_is_refused_and_writes_nothing(
    engine: Engine, athlete: Athlete, changed: dict[str, Any]
) -> None:
    setting(engine, athlete, a_marker())
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        setting(engine, athlete, a_marker(**changed))

    assert refused.value.sentence == ALREADY_A_MARKER
    assert rows(engine) == before


def test_a_marker_goal_while_an_event_is_in_force_is_refused_with_the_events_sentence(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        setting(engine, athlete, a_marker())

    assert refused.value.sentence == ALREADY_AN_EVENT
    assert rows(engine) == before


def test_an_event_while_a_marker_goal_is_in_force_is_refused_with_the_markers_sentence(
    engine: Engine, athlete: Athlete
) -> None:
    setting(engine, athlete, a_marker())
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        setting_event(engine, athlete, an_event())

    assert refused.value.sentence == ALREADY_A_MARKER
    assert rows(engine) == before


def test_what_is_sent_is_checked_before_the_goal_in_force(engine: Engine, athlete: Athlete) -> None:
    setting_event(engine, athlete, an_event())

    with pytest.raises(Refused) as refused:
        setting(engine, athlete, a_marker(focus_weeks=9))

    assert refused.value.sentence == FOCUS_WEEKS_OUT_OF_BOUNDS


def test_a_marker_goal_whose_day_has_passed_no_longer_stands_in_the_way(
    engine: Engine, athlete: Athlete
) -> None:
    setting(engine, athlete, a_marker(day=date(2026, 12, 6)))

    # The day after Sunday 6 December the marker goal is past.
    with Session(engine) as session, session.begin():
        assert set_event(
            session, session.get_one(Athlete, athlete.id), an_event(), today=date(2026, 12, 7)
        )


def test_the_athletes_row_is_locked_before_anything_is_checked(
    engine: Engine, athlete: Athlete, monkeypatch: pytest.MonkeyPatch
) -> None:
    locked: list[uuid.UUID] = []
    monkeypatch.setattr(goals, "lock_athlete", lambda _session, one: locked.append(one.id))

    with pytest.raises(Refused):
        setting(engine, athlete, a_marker(focus_weeks=5))
    with pytest.raises(NoSuchGoal):
        changing(engine, athlete, uuid.uuid7(), a_marker())

    assert locked == [athlete.id, athlete.id]


# --- changing --------------------------------------------------------------------------------


def test_a_marker_goal_can_be_changed_its_sport_following_and_twice_writes_nothing(
    engine: Engine, athlete: Athlete
) -> None:
    setting(engine, athlete, a_marker())
    goal_id = the_only(engine).id
    said = a_marker(marker="threshold_pace", target_value=None, target_pace="4:05", focus_weeks=6)

    assert changing(engine, athlete, goal_id, said) is True

    stored = the_only(engine)
    assert (stored.marker, stored.sports, stored.focus_weeks, stored.target_value) == (
        "threshold_pace",
        ["run"],
        6,
        245.0,
    )
    before = rows(engine)
    assert changing(engine, athlete, goal_id, said) is False
    assert rows(engine) == before


def test_set_aside_and_taken_back(engine: Engine, athlete: Athlete) -> None:
    setting(engine, athlete, a_marker())
    goal_id = the_only(engine).id

    assert changing(engine, athlete, goal_id, a_marker(), "set_aside") is True
    assert the_only(engine).status == "set_aside"
    assert changing(engine, athlete, goal_id, a_marker(), "active") is True
    assert the_only(engine).status == "active"


def test_once_set_aside_a_goal_of_the_other_kind_can_be_set_and_blocks_the_take_back(
    engine: Engine, athlete: Athlete
) -> None:
    setting(engine, athlete, a_marker())
    marker_id = the_only(engine).id
    changing(engine, athlete, marker_id, a_marker(), "set_aside")
    assert setting_event(engine, athlete, an_event())
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        changing(engine, athlete, marker_id, a_marker(), "active")

    assert refused.value.sentence == ALREADY_AN_EVENT
    assert rows(engine) == before


def test_a_set_aside_event_cannot_be_taken_back_while_a_marker_goal_is_in_force(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())
    event_id = the_only(engine).id
    changing_event(engine, athlete, event_id, an_event(), "set_aside")
    setting(engine, athlete, a_marker())
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        changing_event(engine, athlete, event_id, an_event(), "active")

    assert refused.value.sentence == ALREADY_A_MARKER
    assert rows(engine) == before


def test_a_goal_never_changes_its_kind(engine: Engine, athlete: Athlete) -> None:
    setting_event(engine, athlete, an_event())
    event_id = the_only(engine).id
    changing_event(engine, athlete, event_id, an_event(), "set_aside")
    setting(engine, athlete, a_marker())
    marker_id = ids(engine)["marker"]
    before = rows(engine)

    with pytest.raises(NoSuchGoal):
        changing(engine, athlete, event_id, a_marker())
    with pytest.raises(NoSuchGoal):
        changing_event(engine, athlete, marker_id, an_event())

    assert rows(engine) == before


def test_a_marker_goal_whose_day_has_passed_cannot_be_changed(
    engine: Engine, athlete: Athlete
) -> None:
    setting(engine, athlete, a_marker(day=date(2026, 12, 6)))
    goal_id = the_only(engine).id
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        changing(engine, athlete, goal_id, a_marker(), today=date(2026, 12, 7))

    assert refused.value.sentence == THE_TEST_DAY_HAS_PASSED
    assert rows(engine) == before


def test_a_change_is_checked_whatever_the_status(engine: Engine, athlete: Athlete) -> None:
    setting(engine, athlete, a_marker())
    goal_id = the_only(engine).id
    before = rows(engine)

    with pytest.raises(Refused) as refused:
        changing(engine, athlete, goal_id, a_marker(focus_weeks=5), "set_aside")

    assert refused.value.sentence == FOCUS_WEEKS_OUT_OF_BOUNDS
    assert rows(engine) == before


def test_nothing_deletes_a_goal() -> None:
    names = [name for name in vars(goals) if not name.startswith("__")]

    assert not [name for name in names if "delete" in name.lower() or "remove" in name.lower()]


# --- what the planner reads ------------------------------------------------------------------


def test_the_planners_read_holds_events_alone(engine: Engine, athlete: Athlete) -> None:
    setting_event(engine, athlete, an_event())
    event_id = the_only(engine).id
    changing_event(engine, athlete, event_id, an_event(), "set_aside")
    setting(engine, athlete, a_marker())

    with Session(engine) as session:
        assert [one.id for one in goals.events(session, athlete.id)] == [event_id]
        # Latest day first: the event's 16 May before the marker goal's 31 January.
        assert [one.type for one in goals.goals(session, athlete.id)] == ["event", "marker"]
