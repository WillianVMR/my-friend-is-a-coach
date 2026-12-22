"""An event's race day as its page reads it, and the Calendar's events (spec 4.1, 10.6 and
16; step B2 of stage 5). Every name, day and number here is made up."""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.race_day import BASIS, NO_EVENT, NO_RACE_DAY, NoRaceDay, read_race_day
from app.athlete.goals import SPORTS, Discipline
from app.db.base import Base
from app.db.models import Athlete, Goal, Threshold
from app.main import create_app
from app.planner import race
from app.planner.model import Snapshot
from app.planner.targets import nearest_whole
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

# Noon on Tuesday 1 December where the athlete lives (America/Sao_Paulo, three hours
# behind UTC).
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = date(2026, 12, 1)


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


def add_event(
    engine: Engine,
    athlete: Athlete,
    *,
    discipline: str = "running",
    day: date = date(2027, 3, 14),
    name: str = "Made-up Riverside 10K",
    priority: str = "A",
    status: str = "active",
    format: str | None = None,
    legs: tuple[int, int, int] | None = None,
    distance_m: int | None = None,
    duration_s: int | None = None,
) -> uuid.UUID:
    """An event stored as the goals' rules store one: a triathlon's legs added up."""
    swim_m, bike_m, run_m = legs if legs is not None else (None, None, None)
    if legs is not None:
        distance_m = sum(legs)
    with Session(engine, expire_on_commit=False) as session, session.begin():
        goal = Goal(
            athlete_id=athlete.id,
            type="event",
            name=name,
            discipline=discipline,
            sports=list(SPORTS[cast(Discipline, discipline)]),
            format=format,
            swim_m=swim_m,
            bike_m=bike_m,
            run_m=run_m,
            event_date=day,
            distance_m=distance_m,
            duration_s=duration_s,
            priority=priority,
            status=status,
        )
        session.add(goal)
    return goal.id


def add_marker(engine: Engine, athlete: Athlete, day: date) -> uuid.UUID:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        goal = Goal(
            athlete_id=athlete.id,
            type="marker",
            name="",
            sports=["bike"],
            marker="ftp",
            event_date=day,
            focus_weeks=8,
            status="active",
        )
        session.add(goal)
    return goal.id


def confirm(
    engine: Engine,
    athlete: Athlete,
    sport: str,
    kind: str,
    value: float,
    valid_from: date = date(2026, 11, 1),
) -> None:
    """A value the athlete confirmed, holding from `valid_from`."""
    with Session(engine) as session, session.begin():
        session.add(
            Threshold(
                athlete_id=athlete.id,
                sport=sport,
                kind=kind,
                value=value,
                source="manual",
                valid_from=valid_from,
                confirmed_at=datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
            )
        )


def every_threshold(engine: Engine, athlete: Athlete) -> None:
    """FTP 240 W and bike LTHR 158, threshold pace 280 s/km and run LTHR 166, CSS 110 s/100 m."""
    confirm(engine, athlete, "bike", "ftp", 240)
    confirm(engine, athlete, "bike", "lthr", 158)
    confirm(engine, athlete, "run", "threshold_pace", 280)
    confirm(engine, athlete, "run", "lthr", 166)
    confirm(engine, athlete, "swim", "css", 110)


def race_day_of(api: TestClient, goal_id: uuid.UUID) -> dict[str, Any]:
    response = api.get(f"/api/v1/goals/{goal_id}/race-day")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def not_found(api: TestClient, goal_id: uuid.UUID) -> None:
    response = api.get(f"/api/v1/goals/{goal_id}/race-day")
    assert (response.status_code, response.json()["detail"]) == (404, NO_RACE_DAY)


def every_table(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with Session(engine) as session:
        return {
            table.name: sorted((tuple(row) for row in session.execute(select(table))), key=repr)
            for table in Base.metadata.sorted_tables
        }


# --- the route --------------------------------------------------------------------------------


def test_the_race_day_needs_a_login(anonymous: TestClient) -> None:
    assert anonymous.get(f"/api/v1/goals/{uuid.uuid4()}/race-day").status_code == 401


def test_before_there_is_an_athlete_there_is_no_race_day(api: TestClient) -> None:
    not_found(api, uuid.uuid4())


def test_an_id_no_goal_has_is_not_found(api: TestClient, athlete: Athlete) -> None:
    not_found(api, uuid.uuid4())


def test_a_10_km_run_is_raced_at_its_row_worked_out_by_hand(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    every_threshold(engine, athlete)
    goal_id = add_event(engine, athlete, distance_m=10_000, priority="C")

    answer = race_day_of(api, goal_id)

    assert {key: answer[key] for key in ("id", "name", "date", "priority", "discipline")} == {
        "id": str(goal_id),
        "name": "Made-up Riverside 10K",
        "date": "2027-03-14",
        "priority": "C",
        "discipline": "running",
    }
    assert answer["format"] is None
    assert answer["basis"] == BASIS
    (leg,) = answer["legs"]
    # The 10 km row: 0.97 to 1.02 of the threshold speed. 280 / 1.02 = 274.5, a half going
    # up to 275; 280 / 0.97 = 288.66 to 289 seconds per kilometre.
    assert leg["row"] == "ten_k"
    assert leg["target"]["share_of_anchor"] == [0.97, 1.02]
    assert leg["target"]["target_s_per_km"] == [275, 289]
    assert (leg["target"]["target_bpm"], leg["target"]["power_watts"]) == (None, None)
    # 10 km at 275 and 289 seconds a kilometre.
    assert leg["time_seconds"] == [2750, 2890]
    assert (leg["distance_m"], leg["duration_seconds"]) == (10_000, None)
    assert (leg["missing"], leg["sentences"], leg["hr_ceiling"]) == ([], [], None)
    assert [one["sport"] for one in answer["warmups"]] == ["run"]


@pytest.mark.parametrize(
    "fields",
    [
        {"discipline": "triathlon", "format": "half", "legs": (1_900, 90_000, 21_100)},
        {"discipline": "triathlon", "format": "sprint", "legs": (750, 20_000, 5_000)},
        {"discipline": "running", "distance_m": 42_200},
        {"discipline": "running", "duration_s": 3 * 3600},
        {"discipline": "cycling", "duration_s": 2 * 3600, "distance_m": 70_000},
        {"discipline": "cycling", "duration_s": 20 * 60},
        {"discipline": "swimming", "distance_m": 3_000},
    ],
)
def test_each_discipline_answers_what_the_planner_works_out(
    api: TestClient, athlete: Athlete, engine: Engine, fields: dict[str, Any]
) -> None:
    every_threshold(engine, athlete)
    goal_id = add_event(engine, athlete, **fields)

    answer = race_day_of(api, goal_id)

    with Session(engine) as session:
        goal = session.get_one(Goal, goal_id)
        expected = race.race_day(
            goal,
            Snapshot(ftp=240, lthr=158, threshold_pace=280, css=110, run_lthr=166),
        )
        assert answer == read_race_day(session, athlete, goal_id, NOW).model_dump(mode="json")
    assert [leg["sport"] for leg in answer["legs"]] == [leg.sport for leg in expected.legs]
    assert [leg["row"] for leg in answer["legs"]] == [leg.row for leg in expected.legs]
    assert [leg["missing"] for leg in answer["legs"]] == [[] for _ in expected.legs]
    for leg, worked in zip(answer["legs"], expected.legs, strict=True):
        assert worked.target is not None
        unit = {
            "lthr": "target_bpm",
            "threshold_pace": "target_s_per_km",
            "css": "target_s_per_100m",
        }
        assert leg["target"]["anchor"] == worked.target.anchor
        assert leg["target"][unit[worked.target.anchor]] == list(worked.target.resolved or ())
        if leg["sport"] == "bike":
            assert leg["target"]["power_watts"] == list(worked.target.watts or ())
            assert leg["target"]["power_share_of_ftp"] is not None
        else:
            assert leg["target"]["power_share_of_ftp"] is None
        if leg["sport"] == "swim":
            assert leg["target"]["share_of_anchor"] is None
            assert leg["target"]["css_offset_s_per_100m"] is not None
        else:
            assert leg["target"]["css_offset_s_per_100m"] is None
    assert [one["sport"] for one in answer["warmups"]] == [one.sport for one in expected.warmups]


def test_a_triathlon_is_raced_swim_bike_run_and_the_run_has_its_ceiling(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    every_threshold(engine, athlete)
    goal_id = add_event(
        engine, athlete, discipline="triathlon", format="half", legs=(1_900, 90_000, 21_100)
    )

    answer = race_day_of(api, goal_id)

    assert answer["format"] == "half"
    swim, bike, run = answer["legs"]
    assert [swim["sport"], bike["sport"], run["sport"]] == ["swim", "bike", "run"]
    assert [swim["row"], bike["row"], run["row"]] == ["half", "half", "half"]
    assert [one["distance_m"] for one in answer["legs"]] == [1_900, 90_000, 21_100]
    assert all(one["duration_seconds"] is None for one in answer["legs"])
    # A ride has no time: no speed is assumed.
    assert bike["time_seconds"] is None
    assert swim["time_seconds"] is not None
    assert run["time_seconds"] is not None
    ceiling = run["hr_ceiling"]
    assert ceiling is not None
    # The ceiling in whole beats is the share of the run's LTHR, 166, to the nearest.
    assert ceiling["ceiling_bpm"] == nearest_whole(166 * ceiling["share_of_run_lthr"])
    # No bike warm-up in a triathlon (ruling 5).
    assert "bike" not in [one["sport"] for one in answer["warmups"]]


def test_a_custom_triathlon_takes_each_legs_row_by_its_own_length(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    every_threshold(engine, athlete)
    # A sprint's swim, a half's ride and an olympic's run.
    goal_id = add_event(
        engine, athlete, discipline="triathlon", format="custom", legs=(750, 90_000, 10_000)
    )

    answer = race_day_of(api, goal_id)

    rows = [leg["row"] for leg in answer["legs"]]
    with Session(engine) as session:
        goal = session.get_one(Goal, goal_id)
        expected = race.race_day(goal, Snapshot(ftp=240, lthr=158))
    assert rows == [leg.row for leg in expected.legs]
    assert len(set(rows)) > 1
    assert answer["format"] == "custom"


def test_a_leg_whose_threshold_is_missing_keeps_its_shares_and_says_why(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    confirm(engine, athlete, "bike", "lthr", 158)
    goal_id = add_event(
        engine, athlete, discipline="triathlon", format="olympic", legs=(1_500, 40_000, 10_000)
    )

    swim, bike, run = race_day_of(api, goal_id)["legs"]

    assert swim["missing"] == ["css"]
    assert swim["sentences"] == [race.MISSING["css"]]
    assert swim["target"]["target_s_per_100m"] is None
    assert swim["target"]["css_offset_s_per_100m"] is not None
    assert swim["time_seconds"] is None
    # The ride has its heart rates; its watts need the FTP.
    assert bike["missing"] == ["ftp"]
    assert bike["target"]["target_bpm"] is not None
    assert bike["target"]["power_watts"] is None
    assert bike["target"]["power_share_of_ftp"] is not None
    assert run["missing"][0] == "threshold_pace"
    assert run["target"]["target_s_per_km"] is None
    assert run["target"]["share_of_anchor"] is not None


def test_a_cycling_event_with_only_a_distance_has_no_range_and_says_why(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    every_threshold(engine, athlete)
    goal_id = add_event(engine, athlete, discipline="cycling", distance_m=120_000)

    answer = race_day_of(api, goal_id)

    (leg,) = answer["legs"]
    assert (leg["row"], leg["target"], leg["distance_m"]) == (None, None, 120_000)
    assert leg["sentences"] == [race.RIDE_NEEDS_A_DURATION]
    assert answer["warmups"] == []


def test_a_threshold_changed_shows_at_once(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    every_threshold(engine, athlete)
    goal_id = add_event(engine, athlete, distance_m=10_000)
    before = race_day_of(api, goal_id)["legs"][0]["target"]["target_s_per_km"]

    # From today, a threshold pace of 270 s/km: 270 / 1.02 = 264.7 to 265; 270 / 0.97 =
    # 278.4 to 278.
    confirm(engine, athlete, "run", "threshold_pace", 270, valid_from=TODAY)

    assert before == [275, 289]
    assert race_day_of(api, goal_id)["legs"][0]["target"]["target_s_per_km"] == [265, 278]


def test_a_threshold_from_a_day_to_come_is_not_read(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    every_threshold(engine, athlete)
    confirm(engine, athlete, "run", "threshold_pace", 270, valid_from=TODAY + timedelta(days=1))
    goal_id = add_event(engine, athlete, distance_m=10_000)

    assert race_day_of(api, goal_id)["legs"][0]["target"]["target_s_per_km"] == [275, 289]


def test_an_event_has_its_race_day_on_its_own_day_and_none_after(
    api: TestClient, athlete: Athlete, engine: Engine, clock: Clock
) -> None:
    goal_id = add_event(engine, athlete, distance_m=10_000, day=date(2026, 12, 2))

    clock.now = NOW + timedelta(days=1)
    assert race_day_of(api, goal_id)["date"] == "2026-12-02"
    clock.now = NOW + timedelta(days=2)
    not_found(api, goal_id)


def test_a_set_aside_event_and_a_marker_goal_have_none(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    not_found(api, add_event(engine, athlete, distance_m=10_000, status="set_aside"))
    not_found(api, add_marker(engine, athlete, date(2027, 1, 31)))


def test_another_athletes_event_is_not_found(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Other Athlete", intervals_athlete_id="i0002")
        session.add(other)

    not_found(api, add_event(engine, other, distance_m=10_000))


def test_a_read_writes_nothing_and_is_not_to_be_stored(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    every_threshold(engine, athlete)
    goal_id = add_event(engine, athlete, distance_m=10_000)
    # The first request brings the accounts into their table (spec 5.6); here it has been.
    api.get(f"/api/v1/goals/{goal_id}/race-day")
    before = every_table(engine)

    response = api.get(f"/api/v1/goals/{goal_id}/race-day")
    missing = api.get(f"/api/v1/goals/{uuid.uuid4()}/race-day")

    assert every_table(engine) == before
    assert response.headers["cache-control"] == "no-store"
    assert missing.headers["cache-control"] == "no-store"


# --- the next event, as the coach's tool reads it ----------------------------------------------


def test_with_no_id_the_next_event_in_force_is_read(athlete: Athlete, engine: Engine) -> None:
    add_event(engine, athlete, distance_m=10_000, day=date(2027, 5, 1), name="Made-up Later")
    add_event(engine, athlete, distance_m=5_000, day=date(2027, 2, 1), name="Made-up Sooner")
    add_event(engine, athlete, distance_m=5_000, day=date(2027, 1, 1), status="set_aside")
    add_marker(engine, athlete, date(2026, 12, 20))

    with Session(engine) as session:
        assert read_race_day(session, athlete, None, NOW).name == "Made-up Sooner"


def test_with_no_id_and_no_event_in_force_there_is_none(athlete: Athlete, engine: Engine) -> None:
    add_marker(engine, athlete, date(2026, 12, 20))

    with Session(engine) as session, pytest.raises(NoRaceDay) as refused:
        read_race_day(session, athlete, None, NOW)
    assert refused.value.sentence == NO_EVENT


# --- the Calendar's events --------------------------------------------------------------------


def calendar_events(api: TestClient, start: str, end: str) -> dict[str, list[dict[str, Any]]]:
    response = api.get("/api/v1/calendar", params={"from": start, "to": end})
    assert response.status_code == 200, response.text
    return {
        day["day"]: day["events"]
        for week in response.json()["weeks"]
        for day in week["days"]
        if day["events"]
    }


def test_the_calendar_shows_events_on_their_days(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    # Today is Tuesday 1 December: Sunday 29 November is past, Saturday 5 December to come.
    past = add_event(engine, athlete, distance_m=10_000, day=date(2026, 11, 29), name="Made-up Z")
    c_race = add_event(
        engine, athlete, distance_m=5_000, day=date(2026, 12, 5), name="Made-up A", priority="C"
    )
    a_race = add_event(
        engine,
        athlete,
        discipline="cycling",
        duration_s=7200,
        day=date(2026, 12, 5),
        name="Made-up Z",
        priority="A",
    )
    b_race = add_event(
        engine, athlete, distance_m=5_000, day=date(2026, 12, 5), name="Made-up B", priority="B"
    )
    add_event(engine, athlete, distance_m=5_000, day=date(2026, 12, 3), status="set_aside")
    add_marker(engine, athlete, date(2026, 12, 6))
    # Outside the weeks asked for.
    add_event(engine, athlete, distance_m=5_000, day=date(2026, 12, 14))

    # The weeks of Monday 23 November and Monday 30 November.
    events = calendar_events(api, "2026-11-29", "2026-12-01")

    assert events == {
        "2026-11-29": [
            {
                "id": str(past),
                "name": "Made-up Z",
                "priority": "A",
                "discipline": "running",
                "state": "past",
            }
        ],
        "2026-12-05": [
            {
                "id": str(a_race),
                "name": "Made-up Z",
                "priority": "A",
                "discipline": "cycling",
                "state": "in_force",
            },
            {
                "id": str(b_race),
                "name": "Made-up B",
                "priority": "B",
                "discipline": "running",
                "state": "in_force",
            },
            {
                "id": str(c_race),
                "name": "Made-up A",
                "priority": "C",
                "discipline": "running",
                "state": "in_force",
            },
        ],
    }


def test_events_of_one_priority_on_a_day_are_by_name(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    for name in ("Made-up Second", "Made-up First"):
        add_event(engine, athlete, distance_m=5_000, day=date(2026, 12, 5), name=name)

    (day,) = calendar_events(api, "2026-12-01", "2026-12-01").values()

    assert [one["name"] for one in day] == ["Made-up First", "Made-up Second"]


def test_an_events_link_from_the_calendar_opens_its_race_day(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    add_event(engine, athlete, distance_m=10_000, day=date(2026, 12, 5))

    ((event,),) = calendar_events(api, "2026-12-01", "2026-12-01").values()

    assert race_day_of(api, uuid.UUID(event["id"]))["name"] == event["name"]


def test_another_athletes_events_are_not_on_the_calendar(
    api: TestClient, athlete: Athlete, engine: Engine
) -> None:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        other = Athlete(name="Other Athlete", intervals_athlete_id="i0002")
        session.add(other)
    add_event(engine, other, distance_m=10_000, day=date(2026, 12, 5))

    assert calendar_events(api, "2026-12-01", "2026-12-01") == {}
