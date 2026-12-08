"""The tool `get_athlete_state` (spec 15). Every row and number here is made up."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.chat.tools.athlete_state import GET_ATHLETE_STATE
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
        # 100,000 m is 100 km.
        "event": {
            "name": "A made-up race",
            "day": "2027-03-28",
            "sports": ["bike"],
            "distance_km": 100.0,
            "duration_h_mm": None,
            "priority": "A",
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
        "sports": event["sports"],
        "distance_km": event["distance_km"],
        "duration_h_mm": event["duration"],
        "priority": event["priority"],
    }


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
