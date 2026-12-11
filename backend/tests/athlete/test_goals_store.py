"""Goals stored: several in force, one event a day, set aside, taken back (spec 3.2, 6).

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
    ALREADY_AN_EVENT_THAT_DAY,
    FOCUS_WEEKS_OUT_OF_BOUNDS,
    NEEDS_A_NAME,
    THE_DAY_HAS_PASSED,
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


def setting_event(engine: Engine, athlete: Athlete, said: Sent, today: date = TODAY) -> bool:
    with Session(engine) as session, session.begin():
        return set_event(session, session.get_one(Athlete, athlete.id), said, today=today)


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
    engine: Engine,
    athlete: Athlete,
    goal_id: uuid.UUID,
    said: Sent,
    status: Any = "active",
    today: date = TODAY,
) -> bool:
    with Session(engine) as session, session.begin():
        return change_event(
            session, session.get_one(Athlete, athlete.id), goal_id, said, status, today=today
        )


def the_only(engine: Engine) -> Goal:
    with Session(engine) as session:
        return session.scalars(select(Goal)).one()


def ids(engine: Engine) -> dict[str, uuid.UUID]:
    with Session(engine) as session:
        return {row.type: row.id for row in session.scalars(select(Goal))}


def id_on(engine: Engine, day: date, kind: str = "event") -> uuid.UUID:
    """The id of the one goal of `kind` stored on `day`."""
    with Session(engine) as session:
        return session.scalars(
            select(Goal.id).where(Goal.event_date == day, Goal.type == kind)
        ).one()


def stored(engine: Engine) -> list[tuple[str, date | None, str | None, str]]:
    """Every goal stored, as its kind, day, priority and status, in day order."""
    with Session(engine) as session:
        return [
            (row.type, row.event_date, row.priority, row.status)
            for row in session.scalars(select(Goal).order_by(Goal.event_date, Goal.id))
        ]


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
def test_another_marker_goal_beside_one_in_force_is_stored_too(
    engine: Engine, athlete: Athlete, changed: dict[str, Any]
) -> None:
    # Step 17 of stage 3: several goals may be in force, the one in force a different goal.
    setting(engine, athlete, a_marker())

    assert setting(engine, athlete, a_marker(**changed)) is True

    assert [(kind, status) for kind, _, _, status in stored(engine)] == [
        ("marker", "active"),
        ("marker", "active"),
    ]


def test_two_marker_goals_may_share_a_day(engine: Engine, athlete: Athlete) -> None:
    setting(engine, athlete, a_marker())

    assert setting(engine, athlete, a_marker(marker="css", target_value=None)) is True

    assert [day for _, day, _, _ in stored(engine)] == [date(2027, 1, 31), date(2027, 1, 31)]


def test_a_marker_goal_beside_an_event_in_force_is_stored_on_its_day_too(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())

    assert setting(engine, athlete, a_marker()) is True
    assert setting(engine, athlete, a_marker(day=date(2027, 5, 16))) is True

    assert [(kind, day) for kind, day, _, _ in stored(engine)] == [
        ("marker", date(2027, 1, 31)),
        ("event", date(2027, 5, 16)),
        ("marker", date(2027, 5, 16)),
    ]


def test_an_event_beside_a_marker_goal_in_force_is_stored_on_its_day_too(
    engine: Engine, athlete: Athlete
) -> None:
    # A marker goal holds no day: an event may be on its test day.
    setting(engine, athlete, a_marker())

    assert setting_event(engine, athlete, an_event(day=date(2027, 1, 31))) is True

    # One day, so in the order stored (UUIDv7 ids follow the clock).
    assert [(kind, day) for kind, day, _, _ in stored(engine)] == [
        ("marker", date(2027, 1, 31)),
        ("event", date(2027, 1, 31)),
    ]


def test_the_same_marker_goal_sent_again_among_several_writes_nothing(
    engine: Engine, athlete: Athlete
) -> None:
    setting(engine, athlete, a_marker())
    setting(engine, athlete, a_marker(marker="css", target_value=None, day=date(2027, 3, 14)))
    setting_event(engine, athlete, an_event())
    before = rows(engine)

    assert setting(engine, athlete, a_marker()) is False
    assert (
        setting(engine, athlete, a_marker(marker="css", target_value=None, day=date(2027, 3, 14)))
        is False
    )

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


def test_a_set_aside_marker_goal_is_taken_back_beside_goals_in_force(
    engine: Engine, athlete: Athlete
) -> None:
    # Step 17 of stage 3: no other goal in force stands in its way, on its day or not.
    setting(engine, athlete, a_marker())
    marker_id = the_only(engine).id
    changing(engine, athlete, marker_id, a_marker(), "set_aside")
    assert setting_event(engine, athlete, an_event(day=date(2027, 1, 31)))
    assert setting(engine, athlete, a_marker(marker="css", target_value=None))

    assert changing(engine, athlete, marker_id, a_marker(), "active") is True

    # One day, so in the order stored (UUIDv7 ids follow the clock).
    assert [(kind, status) for kind, _, _, status in stored(engine)] == [
        ("marker", "active"),
        ("event", "active"),
        ("marker", "active"),
    ]


def test_a_set_aside_event_is_taken_back_beside_a_marker_goal_and_an_event_of_another_day(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())
    event_id = the_only(engine).id
    changing_event(engine, athlete, event_id, an_event(), "set_aside")
    setting(engine, athlete, a_marker(day=date(2027, 5, 16)))
    setting_event(engine, athlete, an_event(day=date(2027, 6, 6)))

    assert changing_event(engine, athlete, event_id, an_event(), "active") is True

    assert [(kind, day, status) for kind, day, _, status in stored(engine)] == [
        ("event", date(2027, 5, 16), "active"),
        ("marker", date(2027, 5, 16), "active"),
        ("event", date(2027, 6, 6), "active"),
    ]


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


# --- several events, one a day ---------------------------------------------------------------


def test_two_events_on_two_days_are_both_in_force(engine: Engine, athlete: Athlete) -> None:
    assert setting_event(engine, athlete, an_event()) is True
    assert setting_event(engine, athlete, an_event(name="Made-up Marathon", day=date(2027, 9, 26)))

    assert stored(engine) == [
        ("event", date(2027, 5, 16), "A", "active"),
        ("event", date(2027, 9, 26), "A", "active"),
    ]


def test_a_b_and_a_c_event_stand_beside_an_a_event(engine: Engine, athlete: Athlete) -> None:
    setting_event(engine, athlete, an_event())

    assert setting_event(engine, athlete, an_event(day=date(2027, 4, 18), priority="B"))
    assert setting_event(engine, athlete, an_event(day=date(2027, 3, 7), priority="C"))

    assert stored(engine) == [
        ("event", date(2027, 3, 7), "C", "active"),
        ("event", date(2027, 4, 18), "B", "active"),
        ("event", date(2027, 5, 16), "A", "active"),
    ]


def test_the_same_event_sent_again_among_several_writes_nothing(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())
    setting_event(engine, athlete, an_event(day=date(2027, 4, 18), priority="B"))
    setting(engine, athlete, a_marker())
    before = rows(engine)

    assert setting_event(engine, athlete, an_event()) is False
    assert setting_event(engine, athlete, an_event(day=date(2027, 4, 18), priority="B")) is False

    assert rows(engine) == before


@pytest.mark.parametrize(
    "changed",
    [{"name": "Made-up Criterium"}, {"priority": "C"}, {"distance_km": 90.0}],
)
def test_another_event_on_a_day_held_by_an_event_in_force_is_refused_and_writes_nothing(
    engine: Engine, athlete: Athlete, changed: dict[str, Any]
) -> None:
    setting_event(engine, athlete, an_event())
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        setting_event(engine, athlete, an_event(**changed))

    assert refused.value.sentence == ALREADY_AN_EVENT_THAT_DAY
    assert rows(engine) == before


def test_what_is_sent_is_checked_before_the_day_held(engine: Engine, athlete: Athlete) -> None:
    setting_event(engine, athlete, an_event())

    with pytest.raises(Refused) as refused:
        setting_event(engine, athlete, an_event(name=""))

    assert refused.value.sentence == NEEDS_A_NAME


def test_a_set_aside_event_holds_no_day(engine: Engine, athlete: Athlete) -> None:
    setting_event(engine, athlete, an_event())
    changing_event(engine, athlete, the_only(engine).id, an_event(), "set_aside")

    assert setting_event(engine, athlete, an_event(name="Made-up Criterium")) is True

    # One day, so in the order stored (UUIDv7 ids follow the clock).
    assert [status for _, _, _, status in stored(engine)] == ["set_aside", "active"]


# A day that has passed cannot be sent (`DAY_HAS_PASSED`), so an event whose
# day has passed never holds the day of one sent: no test can ask it.


def test_another_athletes_event_holds_no_day(engine: Engine, athlete: Athlete) -> None:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Other Test Athlete", intervals_athlete_id="i0002")
        session.add(other)
    setting_event(engine, other, an_event())

    assert setting_event(engine, athlete, an_event()) is True

    with Session(engine) as session:
        owners = sorted(str(one) for one in session.scalars(select(Goal.athlete_id)))
    assert owners == sorted([str(athlete.id), str(other.id)])


def test_an_event_moved_to_a_day_held_by_another_is_refused_and_writes_nothing(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())
    setting_event(engine, athlete, an_event(day=date(2027, 4, 18), priority="B"))
    b_event = id_on(engine, date(2027, 4, 18))
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        changing_event(engine, athlete, b_event, an_event(priority="B"))

    assert refused.value.sentence == ALREADY_AN_EVENT_THAT_DAY
    assert rows(engine) == before


def test_an_event_changed_on_its_own_day_holds_no_day_against_itself(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())

    assert changing_event(engine, athlete, the_only(engine).id, an_event(priority="B")) is True


def test_an_event_taken_back_onto_a_day_held_by_another_is_refused_and_writes_nothing(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())
    first = the_only(engine).id
    changing_event(engine, athlete, first, an_event(), "set_aside")
    setting_event(engine, athlete, an_event(name="Made-up Criterium"))
    before = rows(engine)

    with pytest.raises(NotNow) as refused:
        changing_event(engine, athlete, first, an_event(), "active")

    assert refused.value.sentence == ALREADY_AN_EVENT_THAT_DAY
    assert rows(engine) == before


def test_setting_aside_is_never_refused_for_a_day(engine: Engine, athlete: Athlete) -> None:
    setting_event(engine, athlete, an_event())
    setting_event(engine, athlete, an_event(day=date(2027, 4, 18), priority="B"))
    b_event = id_on(engine, date(2027, 4, 18))

    # Set aside and moved to the A event's day in one write: a set-aside event holds no day.
    assert changing_event(engine, athlete, b_event, an_event(priority="B"), "set_aside") is True

    # One day, so in the order stored (UUIDv7 ids follow the clock).
    assert stored(engine) == [
        ("event", date(2027, 5, 16), "A", "active"),
        ("event", date(2027, 5, 16), "B", "set_aside"),
    ]


def test_a_change_is_refused_first_for_no_such_goal_then_the_day_passed_then_a_fault_then_the_day(
    engine: Engine, athlete: Athlete
) -> None:
    setting_event(engine, athlete, an_event())
    setting_event(engine, athlete, an_event(day=date(2026, 12, 6), priority="C"))
    c_event = id_on(engine, date(2026, 12, 6))
    before = rows(engine)

    # No such goal before all: an unknown id sent with a fault onto a held day.
    with pytest.raises(NoSuchGoal):
        changing_event(engine, athlete, uuid.uuid7(), an_event(name=""))
    # The stored day passed (Monday 7 December, the C event of Sunday 6 is past)
    # before a fault and a held day.
    with pytest.raises(NotNow) as passed:
        changing_event(
            engine, athlete, c_event, an_event(name="", priority="C"), today=date(2026, 12, 7)
        )
    assert passed.value.sentence == THE_DAY_HAS_PASSED
    # A fault before the held day.
    with pytest.raises(Refused) as fault:
        changing_event(engine, athlete, c_event, an_event(name="", priority="C"))
    assert fault.value.sentence == NEEDS_A_NAME
    # The held day last.
    with pytest.raises(NotNow) as held:
        changing_event(engine, athlete, c_event, an_event(priority="C"))
    assert held.value.sentence == ALREADY_AN_EVENT_THAT_DAY

    assert rows(engine) == before
