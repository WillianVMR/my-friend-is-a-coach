"""The tool `get_plan` (spec 15). Every plan and number here is made up."""

import uuid
from datetime import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.chat.tools.plan import GET_PLAN
from app.methodology.loader import Installed
from app.planner.ready import MISSING
from tests.api.made_up_plans import Made, ftp_step, store_plan
from tests.api.test_plan import an_athlete
from tests.chat.tools.world import MONDAY, NOW, Rows, call, read, refusal

pytestmark = pytest.mark.db


def test_a_plan_stored_by_hand_is_its_outline(engine: Engine, installed: Installed) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    store_plan(
        engine,
        athlete_id,
        MONDAY,
        [
            Made(
                MONDAY,
                time(18, 0),
                "Made-up ride",
                50.0,
                ftp_step("work", 3600, (0.6, 0.7), (150, 175)),
            )
        ],
        made_at=NOW,
        parameters={
            "event": {"name": "A made-up race", "day": "2027-03-28"},
            "snapshot": {"ftp": 250.0, "lthr": 160.0},
            "reference_load": 280.0,
            "fitness": 42.0,
            "series_last_day": "2027-01-12",
        },
    )

    assert call(engine, installed, athlete_id, GET_PLAN, {}) == {
        "today": "2027-01-13",
        # On a Wednesday Generate makes the next Monday's week, which this plan holds.
        "next_week": {"week_start": "2027-01-18", "week_end": "2027-01-24", "planned": True},
        # The athlete has no sync, no FTP, no window and no methodology.
        "missing": [
            MISSING["stale_sync"],
            MISSING["no_ftp"],
            MISSING["no_window"],
            MISSING["no_methodology"],
        ],
        "plan": {
            "made_on": "2027-01-13",
            "week_start": "2027-01-18",
            "is_next": True,
            "methodology_name": "Polarized 80/20",
            "methodology_installed": True,
            "methodology_changed": False,
            "event_name": "A made-up race",
            "event_day": "2027-03-28",
            "phases": [
                {
                    "name": "build",
                    "first_day": "2027-01-18",
                    "last_day": "2027-01-24",
                    "no_week": None,
                }
            ],
            "weeks": [
                {
                    "week_start": "2027-01-18",
                    "week_end": "2027-01-24",
                    "phase": "build",
                    "kind": "build",
                    "planned_days": 7,
                    "target_load": 300.0,
                    "set_by": "progression",
                    "generated": True,
                }
            ],
            # No FTP or LTHR is confirmed now, and the plan was made with both:
            # its thresholds have changed.
            "made_from": {
                "ftp_watts": 250.0,
                "lthr_bpm": 160.0,
                "threshold_pace_s_per_km": None,
                "css_s_per_100m": None,
                "reference_load": 280.0,
                "fitness": 42.0,
                "series_last_day": "2027-01-12",
                "thresholds_changed": True,
            },
        },
    }


def as_the_tool(screen: dict[str, Any]) -> dict[str, Any]:
    """GET /plan's answer, its fields selected and renamed as the tool's."""
    plan = screen["plan"]
    return {
        "today": screen["today"],
        "next_week": screen["next"],
        "missing": [one["sentence"] for one in screen["missing"]],
        "plan": None
        if plan is None
        else {
            "made_on": plan["made_on"],
            "week_start": plan["week_start"],
            "is_next": plan["is_next"],
            "methodology_name": plan["methodology"]["name"],
            "methodology_installed": plan["methodology"]["installed"],
            "methodology_changed": plan["methodology"]["changed"],
            "event_name": None if plan["event"] is None else plan["event"]["name"],
            "event_day": None if plan["event"] is None else plan["event"]["day"],
            "phases": plan["phases"],
            "weeks": plan["weeks"],
            "made_from": {
                "ftp_watts": plan["made_from"]["ftp"],
                "lthr_bpm": plan["made_from"]["lthr"],
                "threshold_pace_s_per_km": plan["made_from"]["threshold_pace"],
                "css_s_per_100m": plan["made_from"]["css"],
                "reference_load": plan["made_from"]["reference_load"],
                "fitness": plan["made_from"]["fitness"],
                "series_last_day": plan["made_from"]["series_last_day"],
                "thresholds_changed": plan["made_from"]["thresholds_changed"],
            },
        },
    }


def test_a_plan_generated_is_the_one_planning_shows(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    assert call(engine, installed, rows.athlete_id, GET_PLAN, {}) == as_the_tool(
        read(api, "/api/v1/plan")
    )
    generated = api.post("/api/v1/plan/generate", json={"week_start": MONDAY.isoformat()})
    assert generated.status_code == 200, generated.text

    plan = call(engine, installed, rows.athlete_id, GET_PLAN, {})

    assert plan == as_the_tool(read(api, "/api/v1/plan"))
    assert plan["plan"] is not None
    assert plan["missing"] == []


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), GET_PLAN, {}) == NO_ATHLETE
