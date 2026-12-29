"""The gradient at each point of an activity's recording: `gradient_percent` and
`gradient_window_m` of `GET /activities/{id}/recording` (rule 12 of `app.api.recording`).

Every road is made up and each expected number is worked out by hand: a gradient is the rise
over the 100 m centred on a distance.
"""

import math
from collections.abc import Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.api.recording import Recording, drawn, gradients
from app.athlete import grade
from app.db.models import Athlete
from tests.api import test_activities
from tests.api.test_activities import NOW
from tests.api.test_activity_climbs import HILL
from tests.api.test_activity_recording import recorded, recording

anonymous = test_activities.anonymous
api = test_activities.api
athlete = test_activities.athlete

NAN = math.nan

# 200 m at 5 m/s, a sample a second: every 5 m from 0 to 200.
METRES = [5.0 * one for one in range(41)]
TIME = [float(one) for one in range(41)]


def along(slope: float, flat_to: float = 0.0) -> list[float]:
    """The altitudes of the road, from 100 m: flat to a distance and at one slope after it."""
    return [100 + slope * max(one - flat_to, 0.0) for one in METRES]


def at(points: Sequence[float | None], altitude: Sequence[float]) -> list[int | None] | None:
    return gradients(points, TIME, METRES, altitude)


def as_drawn(
    distance: Sequence[float],
    altitude: Sequence[float],
    *,
    time: Sequence[float] | None = None,
) -> Recording:
    channels = {
        "time": [float(one) for one in range(len(distance))] if time is None else time,
        "distance": distance,
        "altitude": altitude,
    }
    found = drawn(channels, sport="bike", measured_power=None, indoor=False)
    assert found is not None
    return found


# --- by hand --------------------------------------------------------------------------------------


@pytest.mark.parametrize(("slope", "percent"), [(0.05, 5), (0.0, 0), (-0.08, -8), (0.45, 45)])
def test_a_steady_road(slope: float, percent: int) -> None:
    """The same at every point, the two ends included; and nothing is cut off a steep one."""
    assert as_drawn(METRES, along(slope)).gradient_percent == [percent] * 41


def test_a_road_that_turns_up() -> None:
    """Flat to 100 m and 5% after it. The 100 m around 75 end at 125, 1.25 m up; around 125
    they rise 75 m of road, 3.75 m."""
    assert at([75.0, 125.0], along(0.05, 100)) == [1, 4]


def test_at_the_ends_the_window_is_held_inside_the_road() -> None:
    """From 0 to 50 m it is the first 100, all flat; from 150 on the last, all at 5%."""
    assert at([0.0, 30.0, 50.0], along(0.05, 100)) == [0, 0, 0]
    assert at([150.0, 180.0, 200.0], along(0.05, 100)) == [5, 5, 5]


def test_a_half_goes_up_whatever_the_sign() -> None:
    """Around 100 m the road rises, or falls, 50 m at 5%: 2.5% is 3 and -2.5% is -2."""
    assert at([100.0], along(0.05, 100)) == [3]
    assert at([100.0], along(-0.05, 100)) == [-2]


def test_it_is_read_at_the_distance_before_its_rounding() -> None:
    """The 100 m around 99.8 rise 49.8 m of road, 2.49 m; the point's distance is said as
    100, where they would rise 2.5."""
    assert at([99.8, 100.0], along(0.05, 100)) == [2, 3]


def test_a_point_without_a_distance_has_none() -> None:
    assert at([None, 60.0], along(0.05)) == [None, 5]

    distance = [*METRES[:20], NAN, *METRES[21:]]
    found = as_drawn(distance, along(0.05))

    assert found.gradient_percent == [5] * 20 + [None] + [5] * 20
    assert found.distance_m is not None
    assert found.distance_m[20] is None


def test_points_that_stand_still_share_a_gradient() -> None:
    """Five seconds more at 100 m, a sample a second."""
    distance = [*METRES[:21], *[100.0] * 5, *METRES[21:]]
    altitude = along(0.05, 100)

    found = as_drawn(distance, [*altitude[:21], *[100.0] * 5, *altitude[21:]])

    assert found.gradient_percent is not None
    assert found.gradient_percent[20:26] == [3] * 6


def test_a_pause_has_no_gradient_and_moves_none() -> None:
    """20 s with no sample after the one at 100 m: its 19 empty points have none, and the
    road's gradients are those of the road without it."""
    time = [one if one <= 20 else one + 19 for one in TIME]
    whole = as_drawn(METRES, along(0.05, 100)).gradient_percent
    assert whole is not None

    found = as_drawn(METRES, along(0.05, 100), time=time)

    assert found.gradient_percent == [*whole[:21], *[None] * 19, *whole[21:]]


def test_a_road_shorter_than_the_window_has_none() -> None:
    """95 m, and 100."""
    short, enough = (as_drawn(METRES[:count], along(0.05)[:count]) for count in (20, 21))

    assert (short.gradient_percent, short.gradient_window_m) == (None, None)
    assert short.altitude is not None
    assert (enough.gradient_percent, enough.gradient_window_m) == ([5] * 21, 100)
    assert grade.WINDOW_M == 100


# --- the route ------------------------------------------------------------------------------------


@pytest.mark.db
@pytest.mark.parametrize(
    "values",
    [{}, {"indoor": None}, {"sport": "run", "type": "Run"}, {"sport": "other", "type": "Hike"}],
    ids=["a ride outdoors", "where is unknown", "a run", "another sport"],
)
def test_who_has_the_gradient(
    api: TestClient, engine: Engine, athlete: Athlete, values: dict[str, Any]
) -> None:
    """601 s are 301 points of 2, the j-th ending at 10 j + 5 m. The climb is 5% from 1,000 to
    2,000 m. Around 955 m 5 of its metres are in the window, 0.25%; around 975, 25: 1.25%;
    around 1,005 and 1,995, 55: 2.75%; around 2,005, 45: 2.25%."""
    body = recording(api, recorded(engine, athlete, HILL, **values))

    percent = body["gradient_percent"]
    assert body["gradient_window_m"] == 100
    assert len(percent) == len(body["seconds"]) == len(body["altitude"]) == 301
    assert [percent[j] for j in (0, 95, 97, 100, 150, 199, 200, 300)] == [0, 0, 1, 3, 5, 3, 2, 0]


@pytest.mark.db
@pytest.mark.parametrize(
    ("values", "without"),
    [
        ({"indoor": True}, None),
        ({"sport": "swim", "type": "OpenWaterSwim"}, None),
        ({}, "altitude"),
        ({}, "distance"),
    ],
    ids=["indoors", "a swim", "no altitude", "no distance"],
)
def test_who_has_none(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    values: dict[str, Any],
    without: str | None,
) -> None:
    channels = {name: samples for name, samples in HILL.items() if name != without}

    body = recording(api, recorded(engine, athlete, channels, **values))

    assert body["state"] == "drawn"
    assert (body["gradient_percent"], body["gradient_window_m"]) == (None, None)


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

    assert body["state"] == state
    assert (body["gradient_percent"], body["gradient_window_m"]) == (None, None)
