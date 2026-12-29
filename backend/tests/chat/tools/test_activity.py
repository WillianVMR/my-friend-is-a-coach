"""The tool `get_activity` (spec 15). Every activity and number here is made up."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.api.activities import NOT_FOUND
from app.api.athlete import NO_ATHLETE
from app.athlete.compute import MODEL_VERSION
from app.chat.tools.activity import GET_ACTIVITY
from app.db.models import Activity
from app.methodology.loader import Installed
from tests.api.test_matched import coach_planned
from tests.chat.tools.world import RIDE_DAY, Rows, add, call, read, refusal

pytestmark = pytest.mark.db


def test_a_ride_is_its_page(engine: Engine, installed: Installed, rows: Rows) -> None:
    assert call(
        engine, installed, rows.athlete_id, GET_ACTIVITY, {"activity_id": str(rows.ride_id)}
    ) == {
        "day": "2027-01-12",
        "sport": "bike",
        "type": "VirtualRide",
        "name": "Sweet spot on the trainer",
        "indoor": True,
        "device": "Zwift",
        "moving_seconds": 3600,
        "elapsed_seconds": 3725,
        "distance_m": 31250.5,
        # A ride has no pace.
        "pace_s_per_km": None,
        "grade_adjusted_pace_s_per_km": None,
        "average_hr_bpm": 141,
        "average_watts": 182,
        "normalized_watts": 195.4,
        "intervals_normalized_watts": 197,
        "load": 61.5,
        "load_source": "ours",
        "intervals_load": 64,
        # A load from pace belongs to runs and swims.
        "intervals_pace_load": None,
        "ftp_watts": 250,
        "ftp_source": "ours",
        "pace_load": None,
        "threshold_pace_s_per_km": None,
        "css_s_per_100m": None,
        "threshold_pace_source": None,
        # A ride with power has no heart-rate load of ours.
        "hr_load": None,
        "lthr_bpm": None,
        "max_hr_bpm": None,
        "hr_source": None,
        "hr_load_counts": None,
        "intervals_hr_load": None,
        "counts": True,
        "choice": None,
        "copies": [],
        "flags": [{"kind": "power_spike", "start_seconds": 120.0, "end_seconds": 125.0}],
        # No plan generated its week: nothing planned it, and it is not unplanned.
        "planned": None,
        "unplanned": False,
        # The athlete said nothing of it (`test_check_in.py`).
        "check_in": None,
    }


def as_the_tool(page: dict[str, Any]) -> dict[str, Any]:
    """The activity's page, its fields selected and renamed as the tool's."""
    swim = page["sport"] == "swim"
    kept = [
        "day",
        "sport",
        "type",
        "name",
        "indoor",
        "device",
        "moving_seconds",
        "elapsed_seconds",
        "distance_m",
        "average_watts",
        "normalized_watts",
        "intervals_normalized_watts",
        "load",
        "load_source",
        "intervals_load",
        "intervals_pace_load",
        "ftp_source",
        "pace_load",
        "threshold_pace_source",
        "hr_load",
        "hr_source",
        "hr_load_counts",
        "intervals_hr_load",
        "counts",
        "choice",
    ]
    return {
        **{key: page[key] for key in kept},
        "average_hr_bpm": page["average_heartrate"],
        "ftp_watts": page["ftp"],
        "pace_s_per_km": page["pace"],
        "grade_adjusted_pace_s_per_km": page["grade_adjusted_pace"],
        "threshold_pace_s_per_km": None if swim else page["threshold_pace"],
        "css_s_per_100m": page["threshold_pace"] if swim else None,
        "lthr_bpm": page["load_lthr"],
        "max_hr_bpm": page["load_max_hr"],
        "copies": [
            {key: one[key] for key in ("type", "name", "device", "counts")}
            for one in page["copies"]
        ],
        "flags": [
            {key: one[key] for key in ("kind", "start_seconds", "end_seconds")}
            for one in page["flags"]
        ],
        "planned": coach_planned(page["planned"]),
        "unplanned": page["unplanned"],
        # On its page it is a read of its own (`test_check_in.py`); none was answered here.
        "check_in": None,
    }


def test_each_activity_is_the_page_of_the_route(
    engine: Engine, installed: Installed, rows: Rows, api: TestClient
) -> None:
    # A watch's copy of the run, set aside, and an outdoor ride with a heart-rate load.
    group = uuid.uuid7()
    copy = add(
        engine,
        rows.athlete_id,
        RIDE_DAY,
        "21:01",
        intervals_id="i900004",
        sport="run",
        type="Run",
        name="Run",
        device_name="A made-up watch",
        moving_seconds=1795,
        is_canonical=False,
        dedup_group_id=group,
    )
    with Session(engine) as session, session.begin():
        session.execute(
            update(Activity).where(Activity.id == rows.run_id).values(dedup_group_id=group)
        )
    outdoor = add(
        engine,
        rows.athlete_id,
        RIDE_DAY,
        "15:00",
        intervals_id="i900005",
        sport="bike",
        type="Ride",
        name="Outdoors",
        moving_seconds=5400,
        average_heartrate=135,
        intervals_load=70,
        intervals_hr_load=68.0,
        load=66.5,
        load_lthr=160.0,
        load_max_hr=185.0,
        load_rest_hr=50.0,
        load_hr_source="ours",
        model_version=MODEL_VERSION,
    )

    for one in (rows.ride_id, rows.run_id, rows.swim_id, rows.hr_run_id, copy, outdoor):
        page = read(api, f"/api/v1/activities/{one}")
        assert call(
            engine, installed, rows.athlete_id, GET_ACTIVITY, {"activity_id": str(one)}
        ) == as_the_tool(page)


def test_a_runs_grade_adjusted_pace_comes_under_a_name_of_its_unit(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    answer = call(
        engine, installed, rows.athlete_id, GET_ACTIVITY, {"activity_id": str(rows.hr_run_id)}
    )

    # 2700 s over 7 km is 385.7143 s/km; by its grade factor of 1.05, 367.3469.
    assert answer["pace_s_per_km"] == pytest.approx(2700 / 7)
    assert answer["grade_adjusted_pace_s_per_km"] == pytest.approx(2700 / 7 / 1.05)


def test_an_activity_not_found_is_refused_with_the_routes_sentence(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    with Session(engine) as session, session.begin():
        session.execute(
            update(Activity)
            .where(Activity.id == rows.swim_id)
            .values(deleted_at=datetime(2027, 1, 13, 10, 0, tzinfo=UTC))
        )

    for one in (uuid.uuid7(), rows.swim_id):
        assert (
            refusal(engine, installed, rows.athlete_id, GET_ACTIVITY, {"activity_id": str(one)})
            == NOT_FOUND
        )


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert (
        refusal(engine, installed, uuid.uuid7(), GET_ACTIVITY, {"activity_id": str(uuid.uuid7())})
        == NO_ATHLETE
    )
