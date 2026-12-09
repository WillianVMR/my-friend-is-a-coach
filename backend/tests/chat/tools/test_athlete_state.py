"""The tool `get_athlete_state` (spec 15). Every row and number here is made up."""

import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.chat.tools.athlete_state import GET_ATHLETE_STATE
from app.db.models import Goal
from app.methodology.loader import Installed
from tests.api.test_plan import an_athlete
from tests.chat.tools.world import Rows, call, read, refusal

pytestmark = pytest.mark.db


def test_it_says_where_the_athlete_stands_today(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    assert call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {}) == {
        "today": "2027-01-13",
        "sports": ["bike"],
        # Only those that hold, bike, run, then swim, each in the field of its unit.
        "thresholds": [
            {
                "sport": "bike",
                "kind": "ftp",
                "value_watts": 250.0,
                "value_bpm": None,
                "value_s_per_km": None,
                "value_s_per_100m": None,
                "valid_from": "2026-12-01",
                "source": "manual",
            },
            {
                "sport": "bike",
                "kind": "lthr",
                "value_watts": None,
                "value_bpm": 160.0,
                "value_s_per_km": None,
                "value_s_per_100m": None,
                "valid_from": "2026-12-01",
                "source": "manual",
            },
            {
                "sport": "run",
                "kind": "threshold_pace",
                "value_watts": None,
                "value_bpm": None,
                "value_s_per_km": 245.0,
                "value_s_per_100m": None,
                "valid_from": "2026-12-01",
                "source": "manual",
            },
            {
                "sport": "swim",
                "kind": "css",
                "value_watts": None,
                "value_bpm": None,
                "value_s_per_km": None,
                "value_s_per_100m": 100.5,
                "valid_from": "2026-12-01",
                "source": "manual",
            },
        ],
        # The series' last day is today; with no day a week before it, the ramp
        # is measured against zero: 45 - 0.
        "standing": [
            {
                "series": "all",
                "day": "2027-01-13",
                "fitness": 45.0,
                "fatigue": 0.0,
                "form": 45.0,
                "ramp": 45.0,
            },
            {
                "series": "bike",
                "day": "2027-01-13",
                "fitness": 45.0,
                "fatigue": 0.0,
                "form": 45.0,
                "ramp": 45.0,
            },
        ],
        "methodology": "Polarized 80/20",
        # 100,000 m is 100 km. A cycling event has no format and no legs.
        "event": {
            "name": "A made-up race",
            "day": "2027-03-28",
            "discipline": "cycling",
            "sports": ["bike"],
            "format": None,
            "legs": None,
            "distance_km": 100.0,
            "duration_h_mm": None,
            "priority": "A",
            # An A event has no lighter days.
            "light_days": None,
        },
    }


def test_its_numbers_are_the_screens(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    assert state["sports"] == read(api, "/api/v1/athlete")["sports"]
    thresholds = read(api, "/api/v1/athlete/thresholds")
    assert state["today"] == thresholds["today"]
    in_force = [one for one in thresholds["thresholds"] if one["in_force"] is not None]
    assert len(state["thresholds"]) == len(in_force)
    for ours, screen in zip(state["thresholds"], in_force, strict=True):
        assert (ours["sport"], ours["kind"]) == (screen["sport"], screen["kind"])
        values = [ours[f"value_{unit}"] for unit in ("watts", "bpm", "s_per_km", "s_per_100m")]
        assert [value for value in values if value is not None] == [screen["in_force"]["value"]]
        assert ours["valid_from"] == screen["in_force"]["valid_from"]
        assert ours["source"] == screen["in_force"]["source"]
    every = read(api, "/api/v1/stats/load", sport="all")
    assert [one["series"] for one in state["standing"]] == every["sports"]
    for ours in state["standing"]:
        last = read(api, "/api/v1/stats/load", sport=ours["series"])["days"][-1]
        assert {key: ours[key] for key in last if key != "load"} == {
            key: value for key, value in last.items() if key != "load"
        }
    methodologies = read(api, "/api/v1/methodologies")
    (chosen,) = [one for one in methodologies["installed"] if one["id"] == methodologies["chosen"]]
    assert state["methodology"] == chosen["name"]
    event = read(api, "/api/v1/goals")["in_force"]
    assert state["event"] == {
        "name": event["name"],
        "day": event["date"],
        "discipline": event["discipline"],
        "sports": event["sports"],
        "format": event["format"],
        "legs": event["legs"],
        "distance_km": event["distance_km"],
        "duration_h_mm": event["duration"],
        "priority": event["priority"],
        "light_days": event["light_days"],
    }


@pytest.mark.parametrize(
    ("event_format", "legs_m", "legs_km", "distance_km"),
    [
        # The standard legs of an Olympic triathlon: 1,500 m, 40,000 m and 10,000 m
        # are 1.5, 40 and 10 km, 51.5 km in all.
        ("olympic", (1_500, 40_000, 10_000), (1.5, 40.0, 10.0), 51.5),
        # A custom triathlon's legs are the athlete's own: 2,000 m, 60,000 m and
        # 15,000 m are 2, 60 and 15 km, 77 km in all.
        ("custom", (2_000, 60_000, 15_000), (2.0, 60.0, 15.0), 77.0),
    ],
)
def test_a_triathlon_is_given_with_its_format_and_legs(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    api: TestClient,
    event_format: str,
    legs_m: tuple[int, int, int],
    legs_km: tuple[float, float, float],
    distance_km: float,
) -> None:
    swim_m, bike_m, run_m = legs_m
    with Session(engine) as session, session.begin():
        session.execute(
            update(Goal)
            .where(Goal.athlete_id == rows.athlete_id)
            .values(
                discipline="triathlon",
                sports=["bike", "run", "swim"],
                format=event_format,
                swim_m=swim_m,
                bike_m=bike_m,
                run_m=run_m,
                distance_m=sum(legs_m),
            )
        )

    event = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})["event"]

    swim_km, bike_km, run_km = legs_km
    assert event == {
        "name": "A made-up race",
        "day": "2027-03-28",
        "discipline": "triathlon",
        "sports": ["bike", "run", "swim"],
        "format": event_format,
        "legs": {"swim_km": swim_km, "bike_km": bike_km, "run_km": run_km},
        "distance_km": distance_km,
        "duration_h_mm": None,
        "priority": "A",
        "light_days": None,
    }
    screen = read(api, "/api/v1/goals")["in_force"]
    assert (event["discipline"], event["format"], event["legs"]) == (
        screen["discipline"],
        screen["format"],
        screen["legs"],
    )


@pytest.mark.parametrize(
    ("stored", "given"),
    [
        # A B event's lighter days, as the athlete chose them.
        (4, 4),
        # A B event stored with none has the default, 3.
        (None, 3),
    ],
)
def test_a_b_event_is_given_with_its_lighter_days(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    api: TestClient,
    stored: int | None,
    given: int,
) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            update(Goal)
            .where(Goal.athlete_id == rows.athlete_id)
            .values(priority="B", light_days=stored)
        )

    event = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})["event"]

    assert (event["priority"], event["light_days"]) == ("B", given)
    screen = read(api, "/api/v1/goals")["in_force"]
    assert (event["priority"], event["light_days"]) == (screen["priority"], screen["light_days"])


def test_a_c_event_has_no_lighter_days(engine: Engine, installed: Installed, rows: Rows) -> None:
    with Session(engine) as session, session.begin():
        session.execute(update(Goal).where(Goal.athlete_id == rows.athlete_id).values(priority="C"))

    event = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})["event"]

    assert (event["priority"], event["light_days"]) == ("C", None)


def test_a_marker_goal_in_force_is_given_as_no_event(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # The coach's tools say nothing of a marker goal yet (step 16 of stage 3, part 1).
    with Session(engine) as session, session.begin():
        session.execute(
            update(Goal).where(Goal.athlete_id == rows.athlete_id).values(status="set_aside")
        )
        session.add(
            Goal(
                athlete_id=rows.athlete_id,
                type="marker",
                name="",
                sports=["bike"],
                marker="ftp",
                event_date=date(2027, 2, 28),
                focus_weeks=8,
                target_value=265.0,
                status="active",
            )
        )

    state = call(engine, installed, rows.athlete_id, GET_ATHLETE_STATE, {})

    assert state["event"] is None
    assert read(api, "/api/v1/goals")["in_force"]["type"] == "marker"


def test_with_no_event_and_no_series_there_is_none_of_either(
    engine: Engine, installed: Installed
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id

    state = call(engine, installed, athlete_id, GET_ATHLETE_STATE, {})

    assert state["thresholds"] == []
    assert state["standing"] == []
    assert state["methodology"] is None
    assert state["event"] is None


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), GET_ATHLETE_STATE, {}) == NO_ATHLETE
