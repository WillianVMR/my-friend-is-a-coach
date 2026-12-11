"""The athlete's goal (spec 3, 4.4 and 16). Every name, day and number here is made up."""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.goals import read_goals
from app.db.base import Base
from app.db.models import Athlete, Goal
from app.main import create_app
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

GOALS = "/api/v1/goals"

# Noon on 1 December where the athlete lives (America/Sao_Paulo, three hours behind UTC).
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = "2026-12-01"
# 2026-12-01 + 730 days: 2027-12-01 is 365 days on, and 2028 is a leap year,
# so 2028-12-01 is 731 days on and the day before it is 730.
LAST_DAY = "2028-11-30"

BOUNDS = {
    "distance_km": {"min": 1, "max": 1000},
    "swim_km": {"min": 0.1, "max": 100},
    "duration": {"min": "0:10", "max": "48:00"},
    "name_length": {"min": 1, "max": 80},
    "light_days": {"min": 3, "max": 5, "default": 3},
    "focus_weeks": {"min": 6, "max": 8, "default": 8},
    # The thresholds' own bounds: an FTP from 50 to 600 watts, a threshold pace from
    # 2:30 to 10:00 per kilometre (150 to 600 seconds), a CSS from 0:50 to 5:00 per
    # 100 m (50 to 300 seconds).
    "markers": [
        {"marker": "ftp", "sport": "bike", "lowest": 50, "highest": 600},
        {"marker": "threshold_pace", "sport": "run", "lowest": 150, "highest": 600},
        {"marker": "css", "sport": "swim", "lowest": 50, "highest": 300},
    ],
}

# Today Tuesday 1 December: next week begins on Monday 7 December, and a block of 6, 7
# or 8 weeks counted from it ends on Sunday 17, 24 or 31 January.
TEST_DAYS = [
    {"focus_weeks": 6, "date": "2027-01-17"},
    {"focus_weeks": 7, "date": "2027-01-24"},
    {"focus_weeks": 8, "date": "2027-01-31"},
]

# What an event and the base answer in a marker goal's fields.
NO_MARKER = {
    "marker": None,
    "target": None,
    "focus_weeks": None,
    "block_first_day": None,
    "test_week_first_day": None,
    "test_week_last_day": None,
    "threshold_now": None,
    "reached": None,
}

# The standard distances of the named formats, in kilometres: the legs of spec 3.2's
# table (750 m, 20 km, 5 km; 1,500 m, 40 km, 10 km; 1,900 m, 90 km, 21.1 km; 3,800 m,
# 180 km, 42.2 km).
FORMATS = [
    {"id": "sprint", "swim_km": 0.75, "bike_km": 20, "run_km": 5},
    {"id": "olympic", "swim_km": 1.5, "bike_km": 40, "run_km": 10},
    {"id": "half", "swim_km": 1.9, "bike_km": 90, "run_km": 21.1},
    {"id": "full", "swim_km": 3.8, "bike_km": 180, "run_km": 42.2},
]

BASE = {
    "id": None,
    "type": "base",
    "state": "in_force",
    "name": None,
    "discipline": None,
    "sports": ["bike"],
    "format": None,
    "legs": None,
    "date": None,
    "distance_km": None,
    "duration": None,
    "priority": None,
    "light_days": None,
    "can_take_back": False,
    "not_practiced": [],
    **NO_MARKER,
    "not_planned_yet": None,
    "test_week_note": None,
}

FONDO = {
    "type": "event",
    "name": "Made-up Gran Fondo",
    "discipline": "cycling",
    "date": "2027-05-16",
    "distance_km": 120,
    "duration": None,
    "priority": "A",
}


class Clock:
    """The time the application reads. A test moves it forward."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def anonymous(migrated_database: str, clock: Clock) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in."""
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = clock
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


# The one refusal of a second event: on a day an event in force already holds.
NEW_SENTENCE = "There is already an event on that day"


def event(**changed: Any) -> dict[str, Any]:
    said = dict(FONDO)
    said.update(changed)
    return said


def post(api: TestClient, **changed: Any) -> dict[str, Any]:
    response = api.post(GOALS, json=event(**changed))
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def put(api: TestClient, goal_id: str, status: str = "active", **changed: Any) -> dict[str, Any]:
    response = api.put(f"{GOALS}/{goal_id}", json=event(status=status, **changed))
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def refusal(response: Any) -> tuple[int, Any]:
    return response.status_code, response.json()["detail"]


def stored(engine: Engine) -> list[tuple[Any, ...]]:
    """Every goal row, every column, in a fixed order: what a refusal must leave as it was."""
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(Goal.__table__).order_by(Goal.id))]


def count(engine: Engine) -> int:
    with Session(engine) as session:
        return session.scalars(select(func.count()).select_from(Goal)).one()


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    """Every row of every table, in a fixed order: what a read must leave as it was."""
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


# --- the login --------------------------------------------------------------------------------


def test_every_route_needs_a_login(anonymous: TestClient, engine: Engine) -> None:
    assert anonymous.get(GOALS).status_code == 401
    assert anonymous.post(GOALS, json=event()).status_code == 401
    assert anonymous.put(f"{GOALS}/{uuid.uuid4()}", json=event(status="active")).status_code == 401
    assert count(engine) == 0


def test_no_route_deletes_a_goal(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api)["in_force"][0]["id"]

    assert api.delete(f"{GOALS}/{goal_id}").status_code == 405
    assert api.delete(GOALS).status_code == 405
    assert count(engine) == 1


def test_every_answer_is_not_to_be_stored(api: TestClient, athlete: Athlete) -> None:
    for response in (
        api.get(GOALS),
        api.post(GOALS, json=event()),
        api.post(GOALS, json=event(name="")),
        api.put(f"{GOALS}/{uuid.uuid4()}", json=event(status="active")),
    ):
        assert response.headers["cache-control"] == "no-store"


# --- reading ----------------------------------------------------------------------------------


def test_before_there_is_an_athlete_there_is_no_goal_and_no_day(api: TestClient) -> None:
    response = api.get(GOALS)

    assert response.status_code == 200
    assert response.json() == {
        "today": None,
        "last_day": None,
        "bounds": BOUNDS,
        "formats": FORMATS,
        "in_force": [],
        "base": None,
        "earlier": [],
        "test_days": [],
    }


def test_without_an_event_the_athlete_trains_for_a_base(api: TestClient, athlete: Athlete) -> None:
    assert api.get(GOALS).json() == {
        "today": TODAY,
        "last_day": LAST_DAY,
        "bounds": BOUNDS,
        "formats": FORMATS,
        "in_force": [],
        "base": BASE,
        "earlier": [],
        "test_days": TEST_DAYS,
    }


@pytest.mark.parametrize(
    "sports", [["run"], ["bike", "swim"], ["bike", "run", "swim"], ["run", "swim"]]
)
def test_the_base_names_the_sports_of_the_profile(
    api: TestClient, athlete: Athlete, engine: Engine, sports: list[str]
) -> None:
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).sports = sports

    body = api.get(GOALS).json()
    assert (body["in_force"], body["base"]) == ([], BASE | {"sports": sports})


def test_today_is_today_where_the_athlete_lives(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    # Half past one at night in UTC is still the evening before in Sao Paulo.
    clock.now = datetime(2026, 12, 2, 1, 30, tzinfo=UTC)

    body = api.get(GOALS).json()
    assert (body["today"], body["last_day"]) == (TODAY, LAST_DAY)
    # So an event on 1 December is not on a day that has passed.
    assert post(api, date=TODAY)["in_force"][0]["state"] == "in_force"


def test_a_read_writes_nothing(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    post(api)
    before = every_table(engine)

    assert api.get(GOALS).status_code == 200
    assert every_table(engine) == before


# --- setting an event -------------------------------------------------------------------------


def test_an_event_set_is_the_one_in_force(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = post(api, name="  Made-up Gran Fondo  ", duration="5:30", priority="B")

    goal_id = after["in_force"][0]["id"]
    assert after == {
        "today": TODAY,
        "last_day": LAST_DAY,
        "bounds": BOUNDS,
        "formats": FORMATS,
        "in_force": [
            {
                "id": goal_id,
                "type": "event",
                "state": "in_force",
                "name": "Made-up Gran Fondo",
                "discipline": "cycling",
                "sports": ["bike"],
                "format": None,
                "legs": None,
                "date": "2027-05-16",
                "distance_km": 120.0,
                "duration": "5:30",
                "priority": "B",
                # None said: the default.
                "light_days": 3,
                "can_take_back": False,
                "not_practiced": [],
                **NO_MARKER,
                "not_planned_yet": None,
                "test_week_note": None,
            }
        ],
        "base": None,
        "earlier": [],
        "test_days": TEST_DAYS,
    }
    assert api.get(GOALS).json() == after
    with Session(engine) as session:
        row = session.get_one(Goal, uuid.UUID(goal_id))
        assert (row.athlete_id, row.type, row.status) == (athlete.id, "event", "active")
        # 120 km in whole metres; 5 * 3600 + 30 * 60 = 19,800 seconds.
        assert (row.distance_m, row.duration_s, row.sports) == (120_000, 19_800, ["bike"])
        assert row.target_s is None


def test_the_priority_is_a_when_not_said(api: TestClient, athlete: Athlete) -> None:
    said = event()
    del said["priority"]

    response = api.post(GOALS, json=said)

    assert response.status_code == 200
    assert response.json()["in_force"][0]["priority"] == "A"


def test_a_distance_is_kept_in_whole_metres_and_answered_in_kilometres(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = post(api, distance_km=42.195)

    assert after["in_force"][0]["distance_km"] == 42.195
    with Session(engine) as session:
        assert session.scalars(select(Goal.distance_m)).one() == 42_195


def test_a_duration_is_answered_as_hours_without_a_leading_zero(
    api: TestClient, athlete: Athlete
) -> None:
    after = post(api, distance_km=None, duration="05:00")

    assert (after["in_force"][0]["distance_km"], after["in_force"][0]["duration"]) == (None, "5:00")


def test_without_an_athlete_nothing_can_be_set(api: TestClient, engine: Engine) -> None:
    assert refusal(api.post(GOALS, json=event())) == (409, NO_ATHLETE)
    # Before the fields are looked at.
    assert refusal(api.post(GOALS, json=event(name=""))) == (409, NO_ATHLETE)
    assert refusal(api.put(f"{GOALS}/{uuid.uuid4()}", json=event(status="active"))) == (
        409,
        NO_ATHLETE,
    )
    assert count(engine) == 0


@pytest.mark.parametrize(
    ("changed", "sentence"),
    [
        ({"name": "   "}, "An event needs a name"),
        ({"name": "a" * 81}, "An event's name can have at most 80 characters"),
        ({"date": "2026-11-30"}, "An event cannot be on a day that has passed"),
        ({"date": "2028-12-01"}, "An event can be at most two years ahead"),
        ({"distance_km": None, "duration": None}, "An event needs a distance or a duration"),
        ({"distance_km": 0.9996}, "The distance has to be between 1 and 1,000 km"),
        ({"distance_km": 1000.5}, "The distance has to be between 1 and 1,000 km"),
        ({"duration": "5:60"}, "A duration is written as hours and minutes, like 5:30"),
        ({"duration": "abc"}, "A duration is written as hours and minutes, like 5:30"),
        ({"duration": "48:01"}, "The duration has to be between 0:10 and 48:00"),
        ({"duration": "0:09"}, "The duration has to be between 0:10 and 48:00"),
        # Two faults: the first in order is said.
        ({"name": "", "date": "2026-11-30"}, "An event needs a name"),
        (
            {"distance_km": 0.5, "duration": "abc"},
            "The distance has to be between 1 and 1,000 km",
        ),
    ],
)
def test_what_cannot_be_an_event_is_refused_with_its_sentence(
    api: TestClient, athlete: Athlete, engine: Engine, changed: dict[str, Any], sentence: str
) -> None:
    assert refusal(api.post(GOALS, json=event(**changed))) == (422, sentence)
    assert count(engine) == 0


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_what_is_not_a_number_is_refused_with_the_distance_sentence(
    api: TestClient, athlete: Athlete, engine: Engine, number: str
) -> None:
    # JSON has no such numbers and the screen cannot send one, but Python's
    # reader takes them. They reach the rule, which refuses them with its
    # sentence; the framework's own answer would have to repeat them.
    sent = json.dumps(event()).replace('"distance_km": 120', f'"distance_km": {number}')
    assert number in sent

    response = api.post(GOALS, content=sent, headers={"content-type": "application/json"})

    assert refusal(response) == (422, "The distance has to be between 1 and 1,000 km")
    assert count(engine) == 0


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_what_is_not_a_number_is_refused_in_a_change_too(
    api: TestClient, athlete: Athlete, engine: Engine, number: str
) -> None:
    goal_id = post(api)["in_force"][0]["id"]
    before = stored(engine)
    sent = json.dumps(event(status="active")).replace(
        '"distance_km": 120', f'"distance_km": {number}'
    )
    assert number in sent

    response = api.put(
        f"{GOALS}/{goal_id}", content=sent, headers={"content-type": "application/json"}
    )

    assert refusal(response) == (422, "The distance has to be between 1 and 1,000 km")
    assert stored(engine) == before


def test_the_bounds_themselves_are_allowed(api: TestClient, athlete: Athlete) -> None:
    after = post(api, name="a" * 80, date=LAST_DAY, distance_km=1000, duration="48:00")

    assert after["in_force"][0]["date"] == LAST_DAY
    assert (after["in_force"][0]["distance_km"], after["in_force"][0]["duration"]) == (
        1000.0,
        "48:00",
    )


def test_a_duration_with_spaces_around_it_is_kept_trimmed(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = post(api, distance_km=None, duration=" 5:30 ")

    assert after["in_force"][0]["duration"] == "5:30"
    with Session(engine) as session:
        # 5 * 3600 + 30 * 60 = 19,800 seconds.
        assert session.scalars(select(Goal.duration_s)).one() == 19_800
    assert refusal(api.post(GOALS, json=event(duration="   "))) == (
        422,
        "A duration is written as hours and minutes, like 5:30",
    )


def test_an_event_can_be_today(api: TestClient, athlete: Athlete) -> None:
    after = post(api, date=TODAY, distance_km=1, duration="0:10")

    assert after["in_force"][0]["state"] == "in_force"


def test_what_the_framework_refuses_is_its_own_list(api: TestClient, athlete: Athlete) -> None:
    for wrong in (
        {"discipline": "rowing"},
        {"format": "ironman"},
        {"legs": {"swim_km": "far"}},
        {"legs": [1.5, 40, 10]},
        {"priority": "D"},
        {"priority": "B", "light_days": "four"},
        {"priority": "B", "light_days": 3.5},
        {"type": "base"},
        {"distance_km": "far"},
        {"date": "someday"},
    ):
        response = api.post(GOALS, json=event(**wrong))
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], list)


def test_the_same_event_sent_twice_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    first = post(api, name="Made-up Gran Fondo", distance_km=120, duration="5:30")
    before = stored(engine)
    clock.now += timedelta(minutes=5)

    # The same once trimmed, and in the same units once stored: 120.0004 km is
    # 120,000 m, "05:30" is 19,800 s.
    again = post(api, name=" Made-up Gran Fondo ", distance_km=120.0004, duration="05:30")

    assert again == first
    assert stored(engine) == before


def test_a_different_event_on_the_day_of_one_in_force_is_refused(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    post(api)
    before = stored(engine)

    for changed in ({"name": "Another"}, {"priority": "B"}):
        assert refusal(api.post(GOALS, json=event(**changed))) == (409, NEW_SENTENCE)
    assert stored(engine) == before


def test_an_event_on_another_day_is_set_beside_the_one_in_force(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Step 17 of stage 3: several goals may be in force.
    post(api)

    post(api, name="Another", date="2027-05-17")

    assert count(engine) == 2


def test_the_fields_are_checked_before_the_one_event_rule(
    api: TestClient, athlete: Athlete
) -> None:
    post(api)

    assert refusal(api.post(GOALS, json=event(name=""))) == (422, "An event needs a name")


def light_days_stored(engine: Engine) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [tuple(row) for row in session.execute(select(Goal.priority, Goal.light_days))]


@pytest.mark.parametrize("light_days", [3, 4, 5])
def test_a_b_event_keeps_the_lighter_days_sent(
    api: TestClient, athlete: Athlete, engine: Engine, light_days: int
) -> None:
    after = post(api, priority="B", light_days=light_days)

    assert after["in_force"][0]["light_days"] == light_days
    assert light_days_stored(engine) == [("B", light_days)]


def test_a_b_event_with_no_lighter_days_said_has_3(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    said = event(priority="B")
    assert "light_days" not in said

    response = api.post(GOALS, json=said)

    assert response.status_code == 200, response.text
    assert response.json()["in_force"][0]["light_days"] == 3
    assert light_days_stored(engine) == [("B", 3)]


@pytest.mark.parametrize("priority", ["A", "C"])
def test_an_a_or_a_c_event_keeps_no_lighter_days_whatever_is_sent(
    api: TestClient, athlete: Athlete, engine: Engine, priority: str
) -> None:
    after = post(api, priority=priority, light_days=9)

    assert after["in_force"][0]["light_days"] is None
    assert light_days_stored(engine) == [(priority, None)]


@pytest.mark.parametrize("light_days", [2, 6, 0, -3])
def test_a_b_event_with_other_lighter_days_is_refused_and_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, light_days: int
) -> None:
    assert refusal(api.post(GOALS, json=event(priority="B", light_days=light_days))) == (
        422,
        "A B event has 3, 4 or 5 lighter days before it",
    )
    assert count(engine) == 0


def test_the_lighter_days_are_the_last_fault_said(api: TestClient, athlete: Athlete) -> None:
    assert refusal(api.post(GOALS, json=event(priority="B", light_days=6, duration="49:00"))) == (
        422,
        "The duration has to be between 0:10 and 48:00",
    )


def test_a_b_event_stored_before_the_lighter_days_were_kept_answers_the_default(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    goal_id = post(api, priority="B", light_days=5)["in_force"][0]["id"]
    with Session(engine) as session, session.begin():
        session.get_one(Goal, uuid.UUID(goal_id)).light_days = None

    assert api.get(GOALS).json()["in_force"][0]["light_days"] == 3


# --- changing an event ------------------------------------------------------------------------


def test_an_event_can_be_changed(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api)["in_force"][0]["id"]

    after = put(api, goal_id, name="Made-up Fondo", distance_km=None, duration="4:00")

    assert after["in_force"][0] | {"id": None} == BASE | {
        "type": "event",
        "name": "Made-up Fondo",
        "discipline": "cycling",
        "date": "2027-05-16",
        "duration": "4:00",
        "priority": "A",
    }
    assert after["in_force"][0]["id"] == goal_id
    assert count(engine) == 1


def test_a_change_that_changes_nothing_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = post(api)["in_force"][0]["id"]
    before = stored(engine)
    clock.now += timedelta(minutes=5)

    after = put(api, goal_id, name="  Made-up Gran Fondo ")

    assert after["in_force"][0]["id"] == goal_id
    # Every column, `updated_at` among them, is as it was.
    assert stored(engine) == before


def test_a_change_moves_updated_at(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api)["in_force"][0]["id"]
    with Session(engine) as session:
        created = session.get_one(Goal, uuid.UUID(goal_id)).updated_at

    put(api, goal_id, priority="B")

    with Session(engine) as session:
        assert session.get_one(Goal, uuid.UUID(goal_id)).updated_at > created


def test_the_same_b_event_sent_twice_writes_nothing_and_other_lighter_days_change_it(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = post(api, priority="B", light_days=4)["in_force"][0]["id"]
    before = stored(engine)
    clock.now += timedelta(minutes=5)

    post(api, priority="B", light_days=4)
    put(api, goal_id, priority="B", light_days=4)

    assert stored(engine) == before
    assert refusal(api.post(GOALS, json=event(priority="B", light_days=5))) == (
        409,
        NEW_SENTENCE,
    )

    after = put(api, goal_id, priority="B", light_days=5)

    assert after["in_force"][0]["light_days"] == 5
    assert light_days_stored(engine) == [("B", 5)]


@pytest.mark.parametrize("priority", ["A", "C"])
def test_a_b_event_made_an_a_or_a_c_event_keeps_no_lighter_days(
    api: TestClient, athlete: Athlete, engine: Engine, priority: str
) -> None:
    goal_id = post(api, priority="B", light_days=5)["in_force"][0]["id"]

    after = put(api, goal_id, priority=priority, light_days=5)

    assert after["in_force"][0]["light_days"] is None
    assert light_days_stored(engine) == [(priority, None)]


def test_an_a_event_made_a_b_event_with_none_said_has_3(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    goal_id = post(api)["in_force"][0]["id"]

    after = put(api, goal_id, priority="B")

    assert after["in_force"][0]["light_days"] == 3
    assert light_days_stored(engine) == [("B", 3)]


def test_set_aside_and_take_back(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api)["in_force"][0]["id"]

    aside = put(api, goal_id, status="set_aside")

    assert (aside["in_force"], aside["base"]) == ([], BASE)
    (earlier,) = aside["earlier"]
    assert (earlier["id"], earlier["state"], earlier["can_take_back"]) == (
        goal_id,
        "set_aside",
        True,
    )

    back = put(api, goal_id, status="active")

    assert (back["in_force"][0]["id"], back["in_force"][0]["state"]) == (goal_id, "in_force")
    assert back["earlier"] == []
    assert count(engine) == 1


def test_a_new_event_can_be_set_on_the_day_of_one_set_aside(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = post(api)["in_force"][0]["id"]
    put(api, first, status="set_aside")

    after = post(api, name="Made-up Criterium", distance_km=40)

    assert after["in_force"][0]["name"] == "Made-up Criterium"
    # The first may not be taken back while the second is in force on its day.
    assert [(one["id"], one["can_take_back"]) for one in after["earlier"]] == [(first, False)]
    assert refusal(api.put(f"{GOALS}/{first}", json=event(status="active"))) == (
        409,
        NEW_SENTENCE,
    )
    assert count(engine) == 2


def test_a_set_aside_event_is_taken_back_beside_an_event_of_another_day(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Step 17 of stage 3: an event of another day is in nobody's way.
    first = post(api)["in_force"][0]["id"]
    put(api, first, status="set_aside")
    post(api, name="Made-up Criterium", date="2027-03-07", distance_km=40)

    response = api.put(f"{GOALS}/{first}", json=event(status="active"))

    assert response.status_code == 200, response.text
    with Session(engine) as session:
        assert sorted(session.scalars(select(Goal.status))) == ["active", "active"]


def test_a_refused_take_back_writes_nothing_even_with_other_fields(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = post(api)["in_force"][0]["id"]
    put(api, first, status="set_aside")
    post(api, name="Made-up Criterium", distance_km=40)
    before = stored(engine)

    response = api.put(f"{GOALS}/{first}", json=event(status="active", name="Renamed"))

    assert response.status_code == 409
    assert stored(engine) == before


def test_a_set_aside_event_can_be_changed_while_it_stays_aside(
    api: TestClient, athlete: Athlete
) -> None:
    first = post(api)["in_force"][0]["id"]
    put(api, first, status="set_aside")
    post(api, name="Made-up Criterium", date="2027-03-07", distance_km=40)

    after = put(api, first, status="set_aside", name="Made-up Gran Fondo, later")

    assert after["earlier"][0]["name"] == "Made-up Gran Fondo, later"
    assert after["in_force"][0]["name"] == "Made-up Criterium"


def test_a_change_is_checked_like_a_new_event_whatever_the_status(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    goal_id = post(api)["in_force"][0]["id"]
    before = stored(engine)

    for status in ("active", "set_aside"):
        assert refusal(
            api.put(f"{GOALS}/{goal_id}", json=event(status=status, duration="5:60"))
        ) == (422, "A duration is written as hours and minutes, like 5:30")
    assert stored(engine) == before


def test_an_unknown_goal_is_not_found(api: TestClient, athlete: Athlete) -> None:
    response = api.put(f"{GOALS}/{uuid.uuid4()}", json=event(status="active", name=""))

    # Before the fields are looked at.
    assert refusal(response) == (404, "There is no such goal")


def test_another_athletes_goal_is_not_found(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Other Test Athlete", intervals_athlete_id="i0002")
        session.add(other)
        session.flush()
        theirs = Goal(
            athlete_id=other.id,
            type="event",
            name="Their made-up race",
            discipline="cycling",
            sports=["bike"],
            event_date=datetime(2027, 6, 1).date(),
            distance_m=50_000,
            priority="A",
            status="active",
        )
        session.add(theirs)
    before = stored(engine)

    response = api.put(f"{GOALS}/{theirs.id}", json=event(status="set_aside"))

    assert refusal(response) == (404, "There is no such goal")
    assert stored(engine) == before
    # Nor is it listed.
    body = api.get(GOALS).json()
    assert (body["in_force"], body["base"]) == ([], BASE)


def test_a_past_event_cannot_be_changed(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = post(api, date="2026-12-05")["in_force"][0]["id"]
    clock.now = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
    before = stored(engine)

    for status in ("active", "set_aside"):
        response = api.put(
            f"{GOALS}/{goal_id}", json=event(status=status, name="", date="2027-01-01")
        )
        # Before the fields are looked at.
        assert refusal(response) == (409, "This event's day has passed")
    assert stored(engine) == before


def test_a_set_aside_event_whose_day_has_passed_cannot_be_taken_back(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    goal_id = post(api, date="2026-12-05")["in_force"][0]["id"]
    put(api, goal_id, status="set_aside", date="2026-12-05")
    clock.now = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)

    body = api.get(GOALS).json()
    assert [(one["state"], one["can_take_back"]) for one in body["earlier"]] == [
        ("set_aside", False)
    ]
    response = api.put(f"{GOALS}/{goal_id}", json=event(status="active"))
    assert refusal(response) == (409, "This event's day has passed")


# --- what came before -------------------------------------------------------------------------


def test_an_event_is_in_force_on_its_day_and_past_the_day_after(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = post(api, date="2026-12-05")["in_force"][0]["id"]

    clock.now = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    assert api.get(GOALS).json()["in_force"][0]["id"] == goal_id

    clock.now = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
    body = api.get(GOALS).json()
    assert (body["in_force"], body["base"]) == ([], BASE)
    assert [(one["id"], one["state"], one["can_take_back"]) for one in body["earlier"]] == [
        (goal_id, "past", False)
    ]
    # Stored as it was: the state is worked out when read.
    with Session(engine) as session:
        assert session.get_one(Goal, uuid.UUID(goal_id)).status == "active"
    # And a new event may be set.
    assert post(api, date="2027-05-16")["in_force"][0]["state"] == "in_force"


def test_earlier_events_are_listed_latest_day_first_then_latest_created_first(
    api: TestClient, athlete: Athlete, clock: Clock, engine: Engine
) -> None:
    def set_aside(**changed: Any) -> str:
        goal_id: str = post(api, **changed)["in_force"][0]["id"]
        put(api, goal_id, status="set_aside", **changed)
        return goal_id

    may = set_aside(name="May, first", date="2027-05-16")
    march = set_aside(name="March", date="2027-03-07")
    may_again = set_aside(name="May, second", date="2027-05-16")
    past = post(api, name="December", date="2026-12-05")["in_force"][0]["id"]
    clock.now = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)

    body = api.get(GOALS).json()

    assert [one["id"] for one in body["earlier"]] == [may_again, may, march, past]
    assert [one["state"] for one in body["earlier"]] == ["set_aside"] * 3 + ["past"]
    assert all(one["can_take_back"] for one in body["earlier"][:3])
    assert (body["in_force"], body["base"]) == ([], BASE)
    assert count(engine) == 4


# --- every discipline -------------------------------------------------------------------------

LAKE = {
    "type": "event",
    "name": "Made-up Lake Triathlon",
    "discipline": "triathlon",
    "format": "olympic",
    "date": "2027-06-20",
    "duration": None,
    "priority": "A",
}


def triathlon(**changed: Any) -> dict[str, Any]:
    said = dict(LAKE)
    said.update(changed)
    return said


def columns(engine: Engine) -> list[tuple[Any, ...]]:
    """What the event's row holds of what this step adds, beside its distance and sports."""
    with Session(engine) as session:
        return [
            tuple(row)
            for row in session.execute(
                select(
                    Goal.discipline,
                    Goal.sports,
                    Goal.format,
                    Goal.swim_m,
                    Goal.bike_m,
                    Goal.run_m,
                    Goal.distance_m,
                ).order_by(Goal.id)
            )
        ]


def sent_ok(api: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    response = api.post(GOALS, json=body)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def test_an_olympic_triathlon_is_stored_with_the_standard_legs_and_their_sum(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = sent_ok(api, triathlon())

    goal_id = after["in_force"][0]["id"]
    assert after["in_force"] == [
        {
            "id": goal_id,
            "type": "event",
            "state": "in_force",
            "name": "Made-up Lake Triathlon",
            "discipline": "triathlon",
            "sports": ["bike", "run", "swim"],
            "format": "olympic",
            "legs": {"swim_km": 1.5, "bike_km": 40.0, "run_km": 10.0},
            "date": "2027-06-20",
            # 1.5 + 40 + 10 = 51.5 km.
            "distance_km": 51.5,
            "duration": None,
            "priority": "A",
            "light_days": None,
            "can_take_back": False,
            # The profile names the bike alone.
            "not_practiced": ["run", "swim"],
            **NO_MARKER,
            "not_planned_yet": None,
            "test_week_note": None,
        }
    ]
    assert columns(engine) == [
        ("triathlon", ["bike", "run", "swim"], "olympic", 1_500, 40_000, 10_000, 51_500)
    ]


def test_a_named_triathlon_sent_with_legs_and_a_distance_stores_the_tables(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    sent_ok(
        api,
        triathlon(legs={"swim_km": 2, "bike_km": 50, "run_km": 12}, distance_km=5000),
    )

    assert columns(engine) == [
        ("triathlon", ["bike", "run", "swim"], "olympic", 1_500, 40_000, 10_000, 51_500)
    ]


@pytest.mark.parametrize(
    ("event_format", "legs", "distance_m"),
    [
        ("sprint", (750, 20_000, 5_000), 25_750),
        ("half", (1_900, 90_000, 21_100), 113_000),
        ("full", (3_800, 180_000, 42_200), 226_000),
    ],
)
def test_each_named_format_stores_its_legs(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    event_format: str,
    legs: tuple[int, int, int],
    distance_m: int,
) -> None:
    sent_ok(api, triathlon(format=event_format))

    assert columns(engine) == [
        ("triathlon", ["bike", "run", "swim"], event_format, *legs, distance_m)
    ]


def test_a_custom_triathlon_stores_the_legs_sent_and_their_sum(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = sent_ok(
        api,
        triathlon(
            format="custom",
            legs={"swim_km": 1.2, "bike_km": 56.5, "run_km": 13.05},
            distance_km=3,
            duration="5:15",
        ),
    )

    assert (after["in_force"][0]["format"], after["in_force"][0]["legs"]) == (
        "custom",
        {"swim_km": 1.2, "bike_km": 56.5, "run_km": 13.05},
    )
    # 1,200 + 56,500 + 13,050 = 70,750 m; the distance sent is not read.
    assert (after["in_force"][0]["distance_km"], after["in_force"][0]["duration"]) == (
        70.75,
        "5:15",
    )
    assert columns(engine) == [
        ("triathlon", ["bike", "run", "swim"], "custom", 1_200, 56_500, 13_050, 70_750)
    ]


def test_a_cycling_event_sent_with_a_format_and_legs_stores_neither(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = post(api, format="olympic", legs={"swim_km": 1.5, "bike_km": 40, "run_km": 10})

    assert (after["in_force"][0]["format"], after["in_force"][0]["legs"]) == (None, None)
    assert columns(engine) == [("cycling", ["bike"], None, None, None, None, 120_000)]


@pytest.mark.parametrize(
    ("discipline", "distance_km", "sports", "distance_m"),
    [("running", 42.195, ["run"], 42_195), ("swimming", 3.8, ["swim"], 3_800)],
)
def test_a_running_or_swimming_event_trains_its_sport(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    discipline: str,
    distance_km: float,
    sports: list[str],
    distance_m: int,
) -> None:
    after = post(api, discipline=discipline, distance_km=distance_km)

    assert (after["in_force"][0]["discipline"], after["in_force"][0]["sports"]) == (
        discipline,
        sports,
    )
    assert after["in_force"][0]["distance_km"] == distance_km
    # The profile names the bike alone.
    assert after["in_force"][0]["not_practiced"] == sports
    assert columns(engine) == [(discipline, sports, None, None, None, None, distance_m)]


@pytest.mark.parametrize(
    ("practiced", "not_practiced"),
    [
        (["bike"], ["run", "swim"]),
        (["bike", "swim"], ["run"]),
        (["run", "swim"], ["bike"]),
        (["bike", "run", "swim"], []),
    ],
)
def test_not_practiced_names_the_events_sports_the_profile_does_not(
    api: TestClient,
    athlete: Athlete,
    engine: Engine,
    practiced: list[str],
    not_practiced: list[str],
) -> None:
    goal_id = sent_ok(api, triathlon())["in_force"][0]["id"]
    response = api.put(f"{GOALS}/{goal_id}", json=triathlon(status="set_aside"))
    assert response.status_code == 200, response.text
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).sports = practiced

    body = api.get(GOALS).json()

    # Set aside, it is listed among the earlier ones, and worked out there too.
    assert body["earlier"][0]["not_practiced"] == not_practiced
    assert (body["in_force"], body["base"]) == ([], BASE | {"sports": practiced})


def test_a_triathlon_sent_twice_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    first = sent_ok(api, triathlon())
    before = stored(engine)
    clock.now += timedelta(minutes=5)

    # Legs and a distance are not read for a named format.
    again = sent_ok(api, triathlon(legs={"swim_km": 9}, distance_km=12))

    assert again == first
    assert stored(engine) == before


def test_a_custom_triathlon_sent_twice_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    legs = {"swim_km": 1.2, "bike_km": 56.5, "run_km": 13.05}
    first = sent_ok(api, triathlon(format="custom", legs=legs))
    before = stored(engine)
    clock.now += timedelta(minutes=5)

    # The same legs to the metre: 1.2004 km is 1,200 m.
    again = sent_ok(api, triathlon(format="custom", legs=legs | {"swim_km": 1.2004}))

    assert again == first
    assert stored(engine) == before


@pytest.mark.parametrize(
    "changed",
    [
        {"format": "half"},
        {"discipline": "cycling", "distance_km": 51.5},
        {"format": "custom", "legs": {"swim_km": 1.5, "bike_km": 40, "run_km": 10.001}},
    ],
)
def test_another_format_discipline_or_leg_is_another_event(
    api: TestClient, athlete: Athlete, engine: Engine, changed: dict[str, Any]
) -> None:
    sent_ok(api, triathlon())
    before = stored(engine)

    assert refusal(api.post(GOALS, json=triathlon(**changed))) == (409, NEW_SENTENCE)
    assert stored(engine) == before


def test_a_change_can_change_the_discipline_and_the_format(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    goal_id = post(api)["in_force"][0]["id"]

    to_olympic = put(api, goal_id, discipline="triathlon", format="olympic", distance_km=None)

    assert (to_olympic["in_force"][0]["id"], to_olympic["in_force"][0]["distance_km"]) == (
        goal_id,
        51.5,
    )
    assert columns(engine) == [
        ("triathlon", ["bike", "run", "swim"], "olympic", 1_500, 40_000, 10_000, 51_500)
    ]

    put(api, goal_id, discipline="triathlon", format="sprint", distance_km=None)

    assert columns(engine) == [
        ("triathlon", ["bike", "run", "swim"], "sprint", 750, 20_000, 5_000, 25_750)
    ]

    to_run = put(api, goal_id, discipline="running", format="sprint", distance_km=21.1)

    assert (to_run["in_force"][0]["format"], to_run["in_force"][0]["legs"]) == (None, None)
    assert columns(engine) == [("running", ["run"], None, None, None, None, 21_100)]
    assert count(engine) == 1


def test_a_change_to_the_same_triathlon_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = sent_ok(
        api, triathlon(format="custom", legs={"swim_km": 1, "bike_km": 30, "run_km": 8})
    )["in_force"][0]["id"]
    before = stored(engine)
    clock.now += timedelta(minutes=5)

    response = api.put(
        f"{GOALS}/{goal_id}",
        json=triathlon(
            status="active", format="custom", legs={"swim_km": 1, "bike_km": 30, "run_km": 8}
        ),
    )

    assert response.status_code == 200
    assert stored(engine) == before


@pytest.mark.parametrize(
    ("changed", "sentence"),
    [
        ({"format": None}, "A triathlon needs a format"),
        ({"format": "custom"}, "A custom triathlon needs the distance of each leg"),
        (
            {"format": "custom", "legs": {"swim_km": 1.5, "bike_km": 40}},
            "A custom triathlon needs the distance of each leg",
        ),
        (
            {"format": "custom", "legs": {"swim_km": 0.05, "bike_km": 40, "run_km": 10}},
            "The swim has to be between 0.1 and 100 km",
        ),
        (
            {"format": "custom", "legs": {"swim_km": 1.5, "bike_km": 0.5, "run_km": 10}},
            "The ride has to be between 1 and 1,000 km",
        ),
        (
            {"format": "custom", "legs": {"swim_km": 1.5, "bike_km": 40, "run_km": 1001}},
            "The run has to be between 1 and 1,000 km",
        ),
        ({"duration": "abc"}, "A duration is written as hours and minutes, like 5:30"),
        (
            {"discipline": "swimming", "distance_km": 150},
            "The distance of a swim has to be between 0.1 and 100 km",
        ),
        (
            {"discipline": "swimming", "distance_km": None},
            "An event needs a distance or a duration",
        ),
        (
            {"discipline": "running", "distance_km": 0.5},
            "The distance has to be between 1 and 1,000 km",
        ),
        # The day before the format.
        ({"format": None, "date": "2026-11-30"}, "An event cannot be on a day that has passed"),
    ],
)
def test_what_cannot_be_an_event_of_another_discipline_is_refused_with_its_sentence(
    api: TestClient, athlete: Athlete, engine: Engine, changed: dict[str, Any], sentence: str
) -> None:
    assert refusal(api.post(GOALS, json=triathlon(**changed))) == (422, sentence)
    assert count(engine) == 0


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize(
    ("leg", "sentence"),
    [
        ("swim_km", "The swim has to be between 0.1 and 100 km"),
        ("bike_km", "The ride has to be between 1 and 1,000 km"),
        ("run_km", "The run has to be between 1 and 1,000 km"),
    ],
)
def test_a_leg_that_is_not_a_number_is_refused_with_its_sentence(
    api: TestClient, athlete: Athlete, engine: Engine, number: str, leg: str, sentence: str
) -> None:
    legs = {"swim_km": 1.5, "bike_km": 40, "run_km": 10}
    sent = json.dumps(triathlon(format="custom", legs=legs)).replace(
        f'"{leg}": {legs[leg]}', f'"{leg}": {number}'
    )
    assert number in sent

    response = api.post(GOALS, content=sent, headers={"content-type": "application/json"})

    assert refusal(response) == (422, sentence)
    assert count(engine) == 0


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_a_swims_distance_that_is_not_a_number_is_refused_with_its_sentence(
    api: TestClient, athlete: Athlete, engine: Engine, number: str
) -> None:
    sent = json.dumps(event(discipline="swimming")).replace(
        '"distance_km": 120', f'"distance_km": {number}'
    )
    assert number in sent

    response = api.post(GOALS, content=sent, headers={"content-type": "application/json"})

    assert refusal(response) == (422, "The distance of a swim has to be between 0.1 and 100 km")
    assert count(engine) == 0


def test_a_leg_that_is_not_a_number_is_refused_in_a_change_too(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    goal_id = sent_ok(api, triathlon())["in_force"][0]["id"]
    before = stored(engine)
    sent = json.dumps(
        triathlon(
            status="active", format="custom", legs={"swim_km": 1.5, "bike_km": 40, "run_km": 10}
        )
    ).replace('"bike_km": 40', '"bike_km": NaN')

    response = api.put(
        f"{GOALS}/{goal_id}", content=sent, headers={"content-type": "application/json"}
    )

    assert refusal(response) == (422, "The ride has to be between 1 and 1,000 km")
    assert stored(engine) == before


def test_the_swims_bounds_themselves_are_allowed(api: TestClient, athlete: Athlete) -> None:
    low = sent_ok(api, triathlon(format="custom", legs={"swim_km": 0.1, "bike_km": 1, "run_km": 1}))
    # 0.1 + 1 + 1 = 2.1 km.
    assert low["in_force"][0]["distance_km"] == 2.1
    goal_id = low["in_force"][0]["id"]

    high = put(api, goal_id, discipline="swimming", distance_km=100)

    assert high["in_force"][0]["distance_km"] == 100.0


# --- what the plan does not plan yet (step 17 of stage 3, part 1) -----------------------------

WAITS_FOR_AN_A_EVENT = "The plan aims at the A event before this one first."
WAITS_FOR_A_MARKER_GOAL = "The plan reads the marker goal with the earlier test week first."


def said_of(body: dict[str, Any]) -> list[tuple[str | None, str | None]]:
    """Each goal in force by its name, or its marker, and what it says of the plan."""
    return [(one["name"] or one["marker"], one["not_planned_yet"]) for one in body["in_force"]]


def test_each_goal_in_force_says_why_the_plan_does_not_plan_it_yet(
    api: TestClient, athlete: Athlete
) -> None:
    # The week Generate makes is that of Monday 7 December: the plan aims at the A event
    # of 16 May; the one of 15 August waits for it; the FTP goal of a practiced sport,
    # whose test week is before the event's, is read beside it (step 17 of stage 3, part
    # 2) and says nothing; the B event says nothing.
    post(api)
    post(api, name="A later fondo", date="2027-08-15")
    post(api, name="A club race", date="2027-03-07", priority="B")
    marker = api.post(GOALS, json={"type": "marker", "marker": "ftp", "date": "2027-01-31"})
    assert marker.status_code == 200, marker.text
    # The answer of a POST says it too.
    assert said_of(marker.json()) == [
        ("ftp", None),
        ("A club race", None),
        ("Made-up Gran Fondo", None),
        ("A later fondo", WAITS_FOR_AN_A_EVENT),
    ]

    assert said_of(api.get(GOALS).json()) == said_of(marker.json())


def test_a_marker_goal_after_the_a_events_week_says_it_waits_for_the_event(
    api: TestClient, athlete: Athlete
) -> None:
    # Step 17 of stage 3, part 2, ruling 9: its test week, that of 31 May, is after the
    # week of the A event of 16 May.
    post(api)
    marker = api.post(GOALS, json={"type": "marker", "marker": "ftp", "date": "2027-06-02"})
    assert marker.status_code == 200, marker.text

    assert said_of(marker.json()) == [
        ("Made-up Gran Fondo", None),
        ("ftp", WAITS_FOR_AN_A_EVENT),
    ]


def test_a_marker_goal_with_a_later_test_week_says_it_waits_and_an_earlier_goal_nothing(
    api: TestClient, athlete: Athlete
) -> None:
    for day in ("2027-01-31", "2027-03-28"):
        response = api.post(GOALS, json={"type": "marker", "marker": "ftp", "date": day})
        assert response.status_code == 200, response.text
    later_id = api.get(GOALS).json()["in_force"][1]["id"]
    # Setting a later A event aside: it is earlier goals', which say nothing.
    set_aside = post(api, name="A fondo set aside", date="2027-05-16")["in_force"][2]["id"]
    put(api, set_aside, "set_aside", name="A fondo set aside", date="2027-05-16")

    body = api.get(GOALS).json()

    assert said_of(body) == [("ftp", None), ("ftp", WAITS_FOR_A_MARKER_GOAL)]
    assert body["in_force"][1]["id"] == later_id
    assert [one["not_planned_yet"] for one in body["earlier"]] == [None]


def test_the_coachs_read_of_the_goals_says_nothing_of_the_plan(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # The coach's tools read the goals without the threshold tests, and send no such field.
    post(api)
    post(api, name="A later fondo", date="2027-08-15")

    with Session(engine) as session:
        body = read_goals(session, session.get_one(Athlete, athlete.id), NOW)

    assert [one.not_planned_yet for one in body.in_force] == [None, None]


# --- what a marker goal's test week is in the plan towards the A event (step 17 of stage 3,
# part 2, ruling 10) ---------------------------------------------------------------------------

LAST_WEEKS = "Its test week is in the last weeks before your A event: the plan holds no test there."
NOT_RECOVERY = "Its test week is not a recovery week of the plan towards your A event."


def noted_of(body: dict[str, Any]) -> list[tuple[str | None, str | None]]:
    """Each goal in force by its name, or its marker, and what it says of its test week."""
    return [(one["name"] or one["marker"], one["test_week_note"]) for one in body["in_force"]]


def chosen(api: TestClient, methodology: str = "polarized_80_20") -> None:
    response = api.put("/api/v1/methodologies/chosen", json={"id": methodology})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    ("day", "note"),
    [
        # The week Generate makes is that of Monday 7 December, its A event on Sunday 16
        # May. On the shipped Polarized file (a build of 7 weeks, no peak, a taper of 2, a
        # cycle of 3 build weeks and 1 recovery week) the taper is the weeks of 3 and 10
        # May and the build the 7 weeks from 15 March; a week n weeks before 3 May takes
        # the place (3 - n) mod 4, and place 3 is a recovery week.
        # The week of 12 April, n = 3: place 0, a build week.
        pytest.param("2027-04-14", NOT_RECOVERY, id="a build week"),
        # The week of 5 April, n = 4: place 3, a recovery week.
        pytest.param("2027-04-07", None, id="a recovery week"),
        # The week of 3 May, the taper's first.
        pytest.param("2027-05-05", LAST_WEEKS, id="the taper"),
        # The week of 10 May, the event's own.
        pytest.param("2027-05-12", LAST_WEEKS, id="the event's week"),
    ],
)
def test_the_marker_goal_read_beside_the_a_event_says_its_test_week(
    api: TestClient, athlete: Athlete, day: str, note: str | None
) -> None:
    chosen(api)
    post(api)
    marker = api.post(GOALS, json={"type": "marker", "marker": "ftp", "date": day})
    assert marker.status_code == 200, marker.text

    # The answer of a POST says it too, and the event says nothing.
    assert noted_of(marker.json()) == [("ftp", note), ("Made-up Gran Fondo", None)]
    assert noted_of(api.get(GOALS).json()) == noted_of(marker.json())


def test_a_change_of_a_marker_goal_answers_its_test_week(api: TestClient, athlete: Athlete) -> None:
    chosen(api)
    post(api)
    body = api.post(GOALS, json={"type": "marker", "marker": "ftp", "date": "2027-04-07"}).json()
    goal_id = body["in_force"][0]["id"]

    response = api.put(
        f"{GOALS}/{goal_id}",
        json={"type": "marker", "marker": "ftp", "date": "2027-05-05", "status": "active"},
    )

    assert response.status_code == 200, response.text
    assert noted_of(response.json()) == [("ftp", LAST_WEEKS), ("Made-up Gran Fondo", None)]


def test_with_no_a_event_or_no_methodology_chosen_no_test_week_is_said(
    api: TestClient, athlete: Athlete
) -> None:
    # No methodology chosen yet: nothing, beside the event too.
    marker = api.post(GOALS, json={"type": "marker", "marker": "ftp", "date": "2027-04-14"})
    assert noted_of(marker.json()) == [("ftp", None)]
    post(api)
    assert noted_of(api.get(GOALS).json()) == [("ftp", None), ("Made-up Gran Fondo", None)]
    # The methodology chosen, the goal beside the event says its test week.
    chosen(api)
    assert noted_of(api.get(GOALS).json()) == [("ftp", NOT_RECOVERY), ("Made-up Gran Fondo", None)]


def test_an_earlier_goal_and_the_base_say_no_test_week(api: TestClient, athlete: Athlete) -> None:
    chosen(api)
    body = api.get(GOALS).json()
    assert body["base"]["test_week_note"] is None

    post(api)
    marker = api.post(GOALS, json={"type": "marker", "marker": "ftp", "date": "2027-04-14"})
    goal_id = marker.json()["in_force"][0]["id"]
    put_aside = api.put(
        f"{GOALS}/{goal_id}",
        json={"type": "marker", "marker": "ftp", "date": "2027-04-14", "status": "set_aside"},
    )
    assert put_aside.status_code == 200, put_aside.text

    assert [one["test_week_note"] for one in put_aside.json()["earlier"]] == [None]


def test_the_coachs_read_of_the_goals_says_no_test_week(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # The coach's tools read the goals without the tests and the methodologies.
    chosen(api)
    post(api)
    api.post(GOALS, json={"type": "marker", "marker": "ftp", "date": "2027-04-14"})

    with Session(engine) as session:
        body = read_goals(session, session.get_one(Athlete, athlete.id), NOW)

    assert [one.test_week_note for one in body.in_force] == [None, None]
