"""The climbs of an activity's recording: `climbs` of `GET /activities/{id}/recording` (spec
4.1). How a climb is found is tested by hand in `tests/adaptation/test_ascents.py`; here is
who has them and how they are rounded. Every activity and recording is made up.
"""

from collections.abc import Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.adaptation.ascents import Ascent
from app.api.recording import climb_row
from app.db.models import Athlete
from tests.accounts import TwoAccounts
from tests.api import test_activities
from tests.api.test_activities import NOT_FOUND, NOW
from tests.api.test_activity_recording import path, recorded, recording

anonymous = test_activities.anonymous
api = test_activities.api
athlete = test_activities.athlete

# A kilometre flat, one at 5% and one flat again at 5 m/s, sampled once a second for 600 s.
# The climb is from 1,000 to 2,000 m, 50 m up, from 200 to 400 s.
_SECONDS = range(601)
HILL: dict[str, Sequence[float]] = {
    "time": [float(one) for one in _SECONDS],
    "distance": [5.0 * one for one in _SECONDS],
    "altitude": [100.0 + 0.25 * min(max(one - 200, 0), 200) for one in _SECONDS],
    "speed": [5.0] * 601,
    # 250 W and 150 bpm on the way up, and less beside it.
    "power": [250.0 if 200 <= one < 400 else 120.0 for one in _SECONDS],
    "heart_rate": [150.0 if 200 <= one < 400 else 110.0 for one in _SECONDS],
}
FLAT = {**HILL, "altitude": [100.0] * 601}

ROW = {
    "starts_at": 200,
    "ends_at": 400,
    "seconds": 200,
    "length_m": 1000,
    "gain_m": 50,
    "start_distance_m": 1000,
    "end_distance_m": 2000,
    "gradient_percent": 5.0,
    # 50 m in 200 s.
    "climb_rate_m_per_h": 900,
    "from_altitude_m": 100,
    "to_altitude_m": 150,
    "heart_rate": 150,
    "power": 250,
    "pace": None,
    "flagged": False,
}


def climbs_of(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"climbs": rows, "min_length_m": 500, "min_gradient_percent": 3}


@pytest.mark.db
@pytest.mark.parametrize("indoor", [False, None])
def test_a_ride_with_measured_power(
    api: TestClient, engine: Engine, athlete: Athlete, indoor: bool | None
) -> None:
    body = recording(api, recorded(engine, athlete, HILL, indoor=indoor))

    assert body["climbs"] == climbs_of([ROW])


@pytest.mark.db
@pytest.mark.parametrize("measured", [False, None])
def test_power_that_was_not_measured_is_not_said(
    api: TestClient, engine: Engine, athlete: Athlete, measured: bool | None
) -> None:
    body = recording(api, recorded(engine, athlete, HILL, measured_power=measured))

    assert body["climbs"] == climbs_of([{**ROW, "power": None}])


@pytest.mark.db
def test_a_run_has_its_pace_and_no_power(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """5 m/s, made up: 200 s/km. Its power is stored as measured, and is not said."""
    body = recording(api, recorded(engine, athlete, HILL, sport="run", type="Run"))

    assert body["climbs"] == climbs_of([{**ROW, "power": None, "pace": 200}])


@pytest.mark.db
@pytest.mark.parametrize(
    "values",
    [
        {"indoor": True},
        {"sport": "run", "type": "Run", "indoor": True},
        {"sport": "swim", "type": "OpenWaterSwim"},
        {"sport": "other", "type": "Hike"},
    ],
    ids=["a ride indoors", "a run indoors", "a swim", "another sport"],
)
def test_whose_climbs_are_not_looked_for(
    api: TestClient, engine: Engine, athlete: Athlete, values: dict[str, Any]
) -> None:
    body = recording(api, recorded(engine, athlete, HILL, **values))

    assert (body["state"], body["climbs"]) == ("drawn", None)


@pytest.mark.db
@pytest.mark.parametrize("channel", ["altitude", "distance"])
@pytest.mark.parametrize("as_stored", ["none", "of another length"])
def test_without_a_road_or_its_altitude_none_is_looked_for(
    api: TestClient, engine: Engine, athlete: Athlete, channel: str, as_stored: str
) -> None:
    channels = {name: samples for name, samples in HILL.items() if name != channel}
    if as_stored == "of another length":
        channels[channel] = HILL[channel][:-1]

    body = recording(api, recorded(engine, athlete, channels))

    assert (body["state"], body["climbs"]) == ("drawn", None)


@pytest.mark.db
def test_a_flat_ride_has_an_empty_list(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    assert recording(api, recorded(engine, athlete, FLAT))["climbs"] == climbs_of([])


@pytest.mark.db
@pytest.mark.parametrize(
    ("start", "end", "flagged"),
    [(300.0, 300.0, True), (150.0, 200.0, True), (100.0, 199.0, False), (400.0, 420.0, False)],
)
def test_a_climb_that_touches_a_flagged_stretch(
    api: TestClient, engine: Engine, athlete: Athlete, start: float, end: float, flagged: bool
) -> None:
    ride = recorded(engine, athlete, HILL, flags=[("power_spike", start, end)])

    assert recording(api, ride)["climbs"] == climbs_of([{**ROW, "flagged": flagged}])


@pytest.mark.db
@pytest.mark.parametrize(
    ("state", "channels", "values"),
    [
        ("not_fetched", HILL, {"streams_fetched_at": None}),
        ("refused", HILL, {"streams_error": "a made-up refusal", "streams_fetched_at": NOW}),
        ("none", {}, {}),
    ],
)
def test_a_recording_that_is_not_drawn_has_none(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    state: str,
    channels: dict[str, Sequence[float]],
    values: dict[str, Any],
) -> None:
    body = recording(api, recorded(engine, athlete, channels, **values))

    assert (body["state"], body["climbs"]) == (state, None)


@pytest.mark.db
def test_another_accounts_activity_is_not_found(two: TwoAccounts) -> None:
    with Session(two.engine, expire_on_commit=False) as session:
        ride = recorded(two.engine, session.get_one(Athlete, two.owner_id), HILL)

    read = two.second.get(path(ride))

    assert (read.status_code, read.json()) == (404, NOT_FOUND)
    assert two.owner.get(path(ride)).json()["climbs"] == climbs_of([ROW])


def test_each_number_is_rounded_once_a_half_going_up() -> None:
    """800 m and 50 m up: 6.25%, a half of a tenth, to 6.3. 50 m in 144 s are 1,250 an hour.
    From 99.5 to 149.5: 100 and 150. From 999.5 m to 1,799.5: 1,000 and 1,800."""
    row = climb_row(
        Ascent(
            start_m=999.5,
            end_m=1799.5,
            start_height=99.5,
            top_height=149.5,
            starts_at=200,
            ends_at=344,
            heart_rate=150.5,
            power=249.4,
            pace=None,
        ),
        [],
    )

    assert row.model_dump() == {
        "starts_at": 200,
        "ends_at": 344,
        "seconds": 144,
        "length_m": 800,
        "gain_m": 50,
        "start_distance_m": 1000,
        "end_distance_m": 1800,
        "gradient_percent": 6.3,
        "climb_rate_m_per_h": 1250,
        "from_altitude_m": 100,
        "to_altitude_m": 150,
        "heart_rate": 151,
        "power": 249,
        "pace": None,
        "flagged": False,
    }


def test_a_length_may_differ_by_a_metre_from_its_two_distances() -> None:
    """From 1,000.4 m to 1,800.6 are 800.2 m: 1,000, 1,801 and 800."""
    row = climb_row(
        Ascent(
            start_m=1000.4,
            end_m=1800.6,
            start_height=100.0,
            top_height=140.0,
            starts_at=200,
            ends_at=360,
            heart_rate=None,
            power=None,
            pace=None,
        ),
        [],
    )

    assert (row.start_distance_m, row.end_distance_m, row.length_m) == (1000, 1801, 800)
