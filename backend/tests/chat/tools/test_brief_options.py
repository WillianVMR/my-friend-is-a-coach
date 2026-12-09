"""The tool `get_brief_options` (spec 15; step C3 of the coach). Every row and number here
is made up."""

import uuid
from itertools import pairwise
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.chat.tools.brief_options import GET_BRIEF_OPTIONS
from app.methodology.loader import Installed
from app.planner.brief import LEAST_PERCENT, STEP_PERCENT
from app.planner.ready import MISSING
from tests.api.test_plan import an_athlete
from tests.chat.tools.world import MONDAY, Rows, call, refusal

pytestmark = pytest.mark.db


def as_the_tool(screen: dict[str, Any]) -> dict[str, Any]:
    """GET /plan/brief's answer, its fields selected and renamed as the tool's."""
    split, keys = screen["split"], screen["keys"]
    return {
        "week_start": screen["week_start"],
        "week_end": screen["week_end"],
        "phase": screen["phase"],
        "kind": screen["kind"],
        "planned_days": screen["planned_days"],
        "sports": screen["sports"],
        "refused": screen["refused"],
        "load": screen["load"],
        "split": {
            "step_percent": split["step"],
            "least_percent": split["least"],
            "methodology": split["methodology"],
            "suggested": split["suggested"],
        },
        "bricks": screen["bricks"],
        "days": [
            {"day": one["day"], "date": one["date"], "sports": one["allowed"]}
            for one in screen["days"]
        ],
        "keys": keys,
        "long": [
            {
                "sport": one["sport"],
                "least_seconds": one["least"],
                "most_seconds": one["most"],
                "lengths_seconds": one["lengths"],
                "methodology_seconds": one["methodology"],
            }
            for one in screen["long"]
        ],
    }


def brief_screen(api: TestClient) -> Any:
    response = api.get("/api/v1/plan/brief", params={"week_start": MONDAY.isoformat()})
    assert response.status_code == 200, response.text
    return response.json()


def test_the_options_are_what_planning_reads_for_the_week_generate_makes_now(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    options = call(engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {})

    assert options == as_the_tool(brief_screen(api))
    # On a Wednesday Generate makes the next Monday's week, of the bike alone.
    assert (options["week_start"], options["week_end"]) == ("2027-01-18", "2027-01-24")
    assert options["sports"] == ["bike"]
    assert options["refused"] is None
    # The planner's own steps of a split.
    assert (options["split"]["step_percent"], options["split"]["least_percent"]) == (
        STEP_PERCENT,
        LEAST_PERCENT,
    )
    # The bike alone: its whole share, and its whole percent on the steps.
    assert options["split"]["methodology"] == [{"sport": "bike", "share": 1.0}]
    assert options["split"]["suggested"] == [{"sport": "bike", "percent": 100}]
    # Monday is the reference cyclist's day of rest: no window allows a sport.
    assert options["days"][0] == {"day": "mon", "date": "2027-01-18", "sports": []}
    # The lengths of the long ride run from its least to its most, one step apart.
    (long,) = options["long"]
    lengths = long["lengths_seconds"]
    assert (lengths[0], lengths[-1]) == (long["least_seconds"], long["most_seconds"])
    assert len({b - a for a, b in pairwise(lengths)}) == 1


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), GET_BRIEF_OPTIONS, {}) == NO_ATHLETE


def test_what_is_missing_is_refused_with_generates_sentences_as_its_route_writes_them(
    engine: Engine, installed: Installed, api: TestClient
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    route = api.get("/api/v1/plan/brief", params={"week_start": MONDAY.isoformat()})

    sentence = refusal(engine, installed, athlete_id, GET_BRIEF_OPTIONS, {})

    # The athlete has no sync, no FTP, no window and no methodology: the four sentences
    # in the planner's order, joined by a space, the last full stop dropped.
    assert sentence == " ".join(
        MISSING[case] for case in ("stale_sync", "no_ftp", "no_window", "no_methodology")
    ).removesuffix(".")
    assert (route.status_code, route.json()["detail"]) == (409, sentence)
