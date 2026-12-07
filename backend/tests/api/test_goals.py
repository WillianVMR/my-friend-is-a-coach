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
    "duration": {"min": "0:10", "max": "48:00"},
    "name_length": {"min": 1, "max": 80},
}

BASE = {
    "id": None,
    "type": "base",
    "state": "in_force",
    "name": None,
    "discipline": None,
    "sports": ["bike"],
    "date": None,
    "distance_km": None,
    "duration": None,
    "priority": None,
    "can_take_back": False,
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
    goal_id = post(api)["in_force"]["id"]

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
        "in_force": None,
        "earlier": [],
    }


def test_without_an_event_the_athlete_trains_for_a_base(api: TestClient, athlete: Athlete) -> None:
    assert api.get(GOALS).json() == {
        "today": TODAY,
        "last_day": LAST_DAY,
        "bounds": BOUNDS,
        "in_force": BASE,
        "earlier": [],
    }


@pytest.mark.parametrize(
    "sports", [["run"], ["bike", "swim"], ["bike", "run", "swim"], ["run", "swim"]]
)
def test_the_base_names_the_sports_of_the_profile(
    api: TestClient, athlete: Athlete, engine: Engine, sports: list[str]
) -> None:
    with Session(engine) as session, session.begin():
        session.get_one(Athlete, athlete.id).sports = sports

    assert api.get(GOALS).json()["in_force"] == BASE | {"sports": sports}


def test_today_is_today_where_the_athlete_lives(
    api: TestClient, athlete: Athlete, clock: Clock
) -> None:
    # Half past one at night in UTC is still the evening before in Sao Paulo.
    clock.now = datetime(2026, 12, 2, 1, 30, tzinfo=UTC)

    body = api.get(GOALS).json()
    assert (body["today"], body["last_day"]) == (TODAY, LAST_DAY)
    # So an event on 1 December is not on a day that has passed.
    assert post(api, date=TODAY)["in_force"]["state"] == "in_force"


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

    goal_id = after["in_force"]["id"]
    assert after == {
        "today": TODAY,
        "last_day": LAST_DAY,
        "bounds": BOUNDS,
        "in_force": {
            "id": goal_id,
            "type": "event",
            "state": "in_force",
            "name": "Made-up Gran Fondo",
            "discipline": "cycling",
            "sports": ["bike"],
            "date": "2027-05-16",
            "distance_km": 120.0,
            "duration": "5:30",
            "priority": "B",
            "can_take_back": False,
        },
        "earlier": [],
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
    assert response.json()["in_force"]["priority"] == "A"


def test_a_distance_is_kept_in_whole_metres_and_answered_in_kilometres(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = post(api, distance_km=42.195)

    assert after["in_force"]["distance_km"] == 42.195
    with Session(engine) as session:
        assert session.scalars(select(Goal.distance_m)).one() == 42_195


def test_a_duration_is_answered_as_hours_without_a_leading_zero(
    api: TestClient, athlete: Athlete
) -> None:
    after = post(api, distance_km=None, duration="05:00")

    assert (after["in_force"]["distance_km"], after["in_force"]["duration"]) == (None, "5:00")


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
    goal_id = post(api)["in_force"]["id"]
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

    assert after["in_force"]["date"] == LAST_DAY
    assert (after["in_force"]["distance_km"], after["in_force"]["duration"]) == (1000.0, "48:00")


def test_a_duration_with_spaces_around_it_is_kept_trimmed(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    after = post(api, distance_km=None, duration=" 5:30 ")

    assert after["in_force"]["duration"] == "5:30"
    with Session(engine) as session:
        # 5 * 3600 + 30 * 60 = 19,800 seconds.
        assert session.scalars(select(Goal.duration_s)).one() == 19_800
    assert refusal(api.post(GOALS, json=event(duration="   "))) == (
        422,
        "A duration is written as hours and minutes, like 5:30",
    )


def test_an_event_can_be_today(api: TestClient, athlete: Athlete) -> None:
    after = post(api, date=TODAY, distance_km=1, duration="0:10")

    assert after["in_force"]["state"] == "in_force"


def test_what_the_framework_refuses_is_its_own_list(api: TestClient, athlete: Athlete) -> None:
    for wrong in (
        {"discipline": "running"},
        {"priority": "D"},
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


def test_a_different_event_while_one_is_in_force_is_refused(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    post(api)
    before = stored(engine)

    for changed in ({"name": "Another"}, {"date": "2027-05-17"}, {"priority": "B"}):
        assert refusal(api.post(GOALS, json=event(**changed))) == (
            409,
            "There is already an event. Change it or set it aside first",
        )
    assert stored(engine) == before


def test_the_fields_are_checked_before_the_one_event_rule(
    api: TestClient, athlete: Athlete
) -> None:
    post(api)

    assert refusal(api.post(GOALS, json=event(name=""))) == (422, "An event needs a name")


# --- changing an event ------------------------------------------------------------------------


def test_an_event_can_be_changed(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api)["in_force"]["id"]

    after = put(api, goal_id, name="Made-up Fondo", distance_km=None, duration="4:00")

    assert after["in_force"] | {"id": None} == BASE | {
        "type": "event",
        "name": "Made-up Fondo",
        "discipline": "cycling",
        "date": "2027-05-16",
        "duration": "4:00",
        "priority": "A",
    }
    assert after["in_force"]["id"] == goal_id
    assert count(engine) == 1


def test_a_change_that_changes_nothing_writes_nothing(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = post(api)["in_force"]["id"]
    before = stored(engine)
    clock.now += timedelta(minutes=5)

    after = put(api, goal_id, name="  Made-up Gran Fondo ")

    assert after["in_force"]["id"] == goal_id
    # Every column, `updated_at` among them, is as it was.
    assert stored(engine) == before


def test_a_change_moves_updated_at(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api)["in_force"]["id"]
    with Session(engine) as session:
        created = session.get_one(Goal, uuid.UUID(goal_id)).updated_at

    put(api, goal_id, priority="B")

    with Session(engine) as session:
        assert session.get_one(Goal, uuid.UUID(goal_id)).updated_at > created


def test_set_aside_and_take_back(api: TestClient, athlete: Athlete, engine: Engine) -> None:
    goal_id = post(api)["in_force"]["id"]

    aside = put(api, goal_id, status="set_aside")

    assert aside["in_force"] == BASE
    (earlier,) = aside["earlier"]
    assert (earlier["id"], earlier["state"], earlier["can_take_back"]) == (
        goal_id,
        "set_aside",
        True,
    )

    back = put(api, goal_id, status="active")

    assert (back["in_force"]["id"], back["in_force"]["state"]) == (goal_id, "in_force")
    assert back["earlier"] == []
    assert count(engine) == 1


def test_a_new_event_can_be_set_once_the_one_in_force_is_set_aside(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = post(api)["in_force"]["id"]
    put(api, first, status="set_aside")

    after = post(api, name="Made-up Criterium", date="2027-03-07", distance_km=40)

    assert after["in_force"]["name"] == "Made-up Criterium"
    # The first may not be taken back while the second is in force.
    assert [(one["id"], one["can_take_back"]) for one in after["earlier"]] == [(first, False)]
    assert refusal(api.put(f"{GOALS}/{first}", json=event(status="active"))) == (
        409,
        "There is already an event. Change it or set it aside first",
    )
    assert count(engine) == 2


def test_a_refused_take_back_writes_nothing_even_with_other_fields(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    first = post(api)["in_force"]["id"]
    put(api, first, status="set_aside")
    post(api, name="Made-up Criterium", date="2027-03-07", distance_km=40)
    before = stored(engine)

    response = api.put(f"{GOALS}/{first}", json=event(status="active", name="Renamed"))

    assert response.status_code == 409
    assert stored(engine) == before


def test_a_set_aside_event_can_be_changed_while_it_stays_aside(
    api: TestClient, athlete: Athlete
) -> None:
    first = post(api)["in_force"]["id"]
    put(api, first, status="set_aside")
    post(api, name="Made-up Criterium", date="2027-03-07", distance_km=40)

    after = put(api, first, status="set_aside", name="Made-up Gran Fondo, later")

    assert after["earlier"][0]["name"] == "Made-up Gran Fondo, later"
    assert after["in_force"]["name"] == "Made-up Criterium"


def test_a_change_is_checked_like_a_new_event_whatever_the_status(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    goal_id = post(api)["in_force"]["id"]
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
    assert api.get(GOALS).json()["in_force"] == BASE


def test_a_past_event_cannot_be_changed(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = post(api, date="2026-12-05")["in_force"]["id"]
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
    goal_id = post(api, date="2026-12-05")["in_force"]["id"]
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
    goal_id = post(api, date="2026-12-05")["in_force"]["id"]

    clock.now = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    assert api.get(GOALS).json()["in_force"]["id"] == goal_id

    clock.now = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)
    body = api.get(GOALS).json()
    assert body["in_force"] == BASE
    assert [(one["id"], one["state"], one["can_take_back"]) for one in body["earlier"]] == [
        (goal_id, "past", False)
    ]
    # Stored as it was: the state is worked out when read.
    with Session(engine) as session:
        assert session.get_one(Goal, uuid.UUID(goal_id)).status == "active"
    # And a new event may be set.
    assert post(api, date="2027-05-16")["in_force"]["state"] == "in_force"


def test_earlier_events_are_listed_latest_day_first_then_latest_created_first(
    api: TestClient, athlete: Athlete, clock: Clock, engine: Engine
) -> None:
    def set_aside(**changed: Any) -> str:
        goal_id: str = post(api, **changed)["in_force"]["id"]
        put(api, goal_id, status="set_aside", **changed)
        return goal_id

    may = set_aside(name="May, first", date="2027-05-16")
    march = set_aside(name="March", date="2027-03-07")
    may_again = set_aside(name="May, second", date="2027-05-16")
    past = post(api, name="December", date="2026-12-05")["in_force"]["id"]
    clock.now = datetime(2026, 12, 6, 15, 0, tzinfo=UTC)

    body = api.get(GOALS).json()

    assert [one["id"] for one in body["earlier"]] == [may_again, may, march, past]
    assert [one["state"] for one in body["earlier"]] == ["set_aside"] * 3 + ["past"]
    assert all(one["can_take_back"] for one in body["earlier"][:3])
    assert body["in_force"] == BASE
    assert count(engine) == 4
