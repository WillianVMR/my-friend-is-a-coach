"""The tool `get_planned_session` (spec 15). Every session and number here is made up.

The sessions are stored by hand (`tests.api.made_up_plans`), so every number
is chosen here and the targets are given, worked out by hand.
"""

import uuid
from datetime import date, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.plan import NO_SUCH_SESSION
from app.chat.tools.planned_session import GET_PLANNED_SESSION
from app.methodology.loader import Installed
from app.planner.model import PlannedHrCeiling, PlannedStep, Snapshot, reason_sentence
from tests.api.made_up_plans import Made, edited, ftp_step, repeat, store_plan
from tests.api.test_matched import coach_done
from tests.api.test_plan import an_athlete
from tests.chat.tools.world import MONDAY, NOW, call, read, refusal

pytestmark = pytest.mark.db

TUESDAY = date(2027, 1, 19)

THRESHOLD = Made(
    TUESDAY,
    time(18, 0),
    "Made-up threshold",
    80.0,
    # 0.50 to 0.60 of an FTP of 250 W is 125 to 150 W; 0.95 to 1.05 is 237.5,
    # a half going up to 238, to 262.5, up to 263; 0.50 to 0.55 is 125 to 137.5,
    # up to 138.
    ftp_step("warmup", 600, (0.50, 0.60), (125, 150)),
    repeat(
        2,
        ftp_step("work", 480, (0.95, 1.05), (238, 263)),
        ftp_step("recovery", 240, (0.50, 0.55), (125, 138)),
    ),
    reason="key",
    level=1,
)


def pace_step(anchor: str, range: tuple[float, float], resolved: tuple[int, int]) -> PlannedStep:
    return PlannedStep(
        kind="work",
        seconds=600,
        anchor=anchor,  # type: ignore[arg-type]
        range=range,
        power_equivalent=None,
        resolved=resolved,
    )


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        return an_athlete(session).id


def test_a_session_is_its_page_with_each_target_in_the_field_of_its_unit(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID
) -> None:
    (session_id,) = store_plan(engine, athlete_id, MONDAY, [THRESHOLD], made_at=NOW)

    def ftp(kind: str, seconds: int, watts: list[int], percent: list[int]) -> dict[str, Any]:
        return {
            "kind": kind,
            "seconds": seconds,
            "anchor": "ftp",
            "target_watts": watts,
            "target_bpm": None,
            "target_s_per_km": None,
            "target_s_per_100m": None,
            "percent_of_anchor": percent,
            "distance_m": None,
            "hr_ceiling_bpm": None,
            "hr_ceiling_beats_below_lthr": None,
        }

    assert call(
        engine, installed, athlete_id, GET_PLANNED_SESSION, {"session_id": str(session_id)}
    ) == {
        "day": "2027-01-19",
        "week_start": "2027-01-18",
        "start": "18:00",
        # 600 + 2 x (480 + 240).
        "seconds": 2040,
        "title": "Made-up threshold",
        "sport": "bike",
        "environment": "trainer",
        "key": True,
        "level": 1,
        "load": 80.0,
        "reason": reason_sentence("key", "bike"),
        "brick_kind": None,
        "brick_leg": None,
        "brick_legs": None,
        # The made-up file plans no double threshold day.
        "double": None,
        "origin": "engine",
        "locked": False,
        "skipped": False,
        "written": False,
        "purpose": None,
        "made_with": {
            "ftp_watts": 250.0,
            "lthr_bpm": 160.0,
            "threshold_pace_s_per_km": None,
            "css_s_per_100m": None,
            "run_lthr_bpm": None,
        },
        "steps": [
            ftp("warmup", 600, [125, 150], [50, 60]),
            {
                "times": 2,
                "steps": [
                    ftp("work", 480, [238, 263], [95, 105]),
                    ftp("recovery", 240, [125, 138], [50, 55]),
                ],
            },
        ],
        "published": False,
        # Its day is to come: nothing done, not missed.
        "done": None,
        "missed": False,
    }


def as_the_tool(page: dict[str, Any]) -> dict[str, Any]:
    """The session's page, its fields selected and renamed as the tool's."""
    units = {"ftp": "watts", "lthr": "bpm", "threshold_pace": "s_per_km", "css": "s_per_100m"}

    def step(one: dict[str, Any]) -> dict[str, Any]:
        return {
            "kind": one["kind"],
            "seconds": one["seconds"],
            "anchor": one["anchor"],
            **{
                f"target_{unit}": one["target"] if units[one["anchor"]] == unit else None
                for unit in ("watts", "bpm", "s_per_km", "s_per_100m")
            },
            "percent_of_anchor": one["percent"],
            "distance_m": one["metres"],
            "hr_ceiling_bpm": None if one["hr_ceiling"] is None else one["hr_ceiling"]["beats"],
            "hr_ceiling_beats_below_lthr": None
            if one["hr_ceiling"] is None
            else one["hr_ceiling"]["below_lthr"],
        }

    brick = page["brick"]
    snapshot = page["snapshot"]
    return {
        "day": page["day"],
        "week_start": page["week_start"],
        "start": page["start"],
        "seconds": page["seconds"],
        "title": page["title"],
        "sport": page["sport"],
        "environment": page["environment"],
        "key": page["key"],
        "level": page["level"],
        "load": page["load"],
        "reason": page["reason"]["sentence"],
        "brick_kind": None if brick is None else brick["kind"],
        "brick_leg": None if brick is None else brick["leg"],
        "brick_legs": None if brick is None else brick["legs"],
        "double": page["double"],
        "origin": page["origin"],
        "locked": page["locked"],
        "skipped": page["skipped"],
        "written": page["written"],
        "purpose": page["purpose"],
        "made_with": {
            "ftp_watts": snapshot["ftp"],
            "lthr_bpm": snapshot["lthr"],
            "threshold_pace_s_per_km": snapshot["threshold_pace"],
            "css_s_per_100m": snapshot["css"],
            "run_lthr_bpm": snapshot["run_lthr"],
        },
        "steps": [
            {"times": one["count"], "steps": [step(inner) for inner in one["steps"]]}
            if "count" in one
            else step(one)
            for one in page["steps"]
        ],
        "published": page["published"],
        "done": coach_done(page["done"]),
        "missed": page["missed"],
    }


def test_each_session_is_the_page_of_the_route(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID, api: TestClient
) -> None:
    paces = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=245.0, css=100.5)
    ids = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [
            THRESHOLD,
            Made(
                TUESDAY,
                time(7, 0),
                "Made-up tempo run",
                50.0,
                pace_step("threshold_pace", (0.95, 1.0), (245, 258)),
                sport="run",
                environment="outdoor",
                snapshot=paces,
            ),
            Made(
                date(2027, 1, 20),
                time(7, 0),
                "Made-up swim",
                30.0,
                pace_step("css", (-2.0, 2.0), (99, 103)),
                sport="swim",
                environment="pool",
                level=None,
                snapshot=paces,
            ),
        ],
        made_at=NOW,
    )
    edited(engine, ids[1], origin="manual", locked=True)
    edited(engine, ids[2], status="skipped")

    for session_id in ids:
        page = read(api, f"/api/v1/plan/sessions/{session_id}")
        assert call(
            engine, installed, athlete_id, GET_PLANNED_SESSION, {"session_id": str(session_id)}
        ) == as_the_tool(page)


def ceilinged_pace_step(beats: int | None) -> PlannedStep:
    # Made up: 0.92-0.97 of the threshold speed at a threshold pace of 270 s/km:
    # 270 / 0.97 = 278.35, 278 s/km; 270 / 0.92 = 293.48, 293 s/km; a ceiling 5 beats
    # under the run's LTHR.
    return PlannedStep(
        kind="work",
        seconds=360,
        anchor="threshold_pace",
        range=(0.92, 0.97),
        power_equivalent=None,
        resolved=(278, 293),
        hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=beats),
    )


def test_a_step_s_heart_rate_ceiling_and_the_runs_lthr_are_given(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID, api: TestClient
) -> None:
    """A run planned with a made-up run's LTHR of 170, its ceiling 170 - 5 = 165 bpm, and
    one planned without it, its ceiling with no beats; both as the page says them."""
    with_lthr, without = store_plan(
        engine,
        athlete_id,
        MONDAY,
        [
            Made(
                TUESDAY,
                time(7, 0),
                "Made-up threshold run",
                50.0,
                ceilinged_pace_step(165),
                sport="run",
                environment="outdoor",
                reason="key",
                snapshot=Snapshot(ftp=None, lthr=None, threshold_pace=270.0, run_lthr=170.0),
            ),
            Made(
                date(2027, 1, 21),
                time(7, 0),
                "Made-up threshold run without the LTHR",
                50.0,
                ceilinged_pace_step(None),
                sport="run",
                environment="outdoor",
                reason="key",
                snapshot=Snapshot(ftp=None, lthr=None, threshold_pace=270.0),
            ),
        ],
        made_at=NOW,
    )

    first = call(engine, installed, athlete_id, GET_PLANNED_SESSION, {"session_id": str(with_lthr)})
    second = call(engine, installed, athlete_id, GET_PLANNED_SESSION, {"session_id": str(without)})

    assert first["made_with"]["run_lthr_bpm"] == 170.0
    assert [
        (one["hr_ceiling_bpm"], one["hr_ceiling_beats_below_lthr"]) for one in first["steps"]
    ] == [(165, 5)]
    assert second["made_with"]["run_lthr_bpm"] is None
    assert [
        (one["hr_ceiling_bpm"], one["hr_ceiling_beats_below_lthr"]) for one in second["steps"]
    ] == [(None, 5)]
    for session_id, result in ((with_lthr, first), (without, second)):
        assert result == as_the_tool(read(api, f"/api/v1/plan/sessions/{session_id}"))


def test_a_session_not_found_is_refused_with_the_routes_sentence(
    engine: Engine, installed: Installed, athlete_id: uuid.UUID
) -> None:
    (session_id,) = store_plan(engine, athlete_id, MONDAY, [THRESHOLD], made_at=NOW)
    edited(engine, session_id, status="deleted")

    for one in (uuid.uuid7(), session_id):
        assert (
            refusal(engine, installed, athlete_id, GET_PLANNED_SESSION, {"session_id": str(one)})
            == NO_SUCH_SESSION
        )


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert (
        refusal(
            engine, installed, uuid.uuid7(), GET_PLANNED_SESSION, {"session_id": str(uuid.uuid7())}
        )
        == NO_ATHLETE
    )
