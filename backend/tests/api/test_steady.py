"""The steady work of a ride on the trainer: `GET /activities/{id}/steady` (spec 8, 16). What
is worked out is tested by hand in `tests/athlete/test_decoupling.py`; here is whose it is, its
states with their sentences, its rounding and what it reads. Every ride is made up.
"""

import math
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete
from tests.accounts import TwoAccounts
from tests.api import test_activities
from tests.api.test_activities import NOT_FOUND, NOW
from tests.api.test_activity_recording import recorded
from tests.api.unbound import unbind
from tests.chat.tools.world import every_row

pytestmark = pytest.mark.db

anonymous = test_activities.anonymous
api = test_activities.api
athlete = test_activities.athlete

# 600 s of warm-up and two halves of 1,200 s, at one sample a second.
SECONDS = 3000


def ride(
    second_bpm: float = 147.0, second_watts: float = 200.0, first_watts: float = 200.0
) -> dict[str, Sequence[float]]:
    """140 bpm in the first half, and what is said in the second."""
    return {
        "time": [float(one) for one in range(SECONDS)],
        "power": [first_watts] * 1800 + [second_watts] * 1200,
        "heart_rate": [110.0] * 600 + [140.0] * 1200 + [second_bpm] * 1200,
    }


NO_NUMBERS = {
    "decoupling_percent": None,
    "direction": None,
    "change_percent": None,
    "starts_seconds": None,
    "ends_seconds": None,
    "first": None,
    "second": None,
}


def on_the_trainer(
    engine: Engine,
    athlete: Athlete,
    channels: Mapping[str, Sequence[float]] | None = None,
    **values: Any,
) -> Activity:
    values = {"indoor": True, **values}
    return recorded(engine, athlete, ride() if channels is None else channels, **values)


def path(activity: Activity) -> str:
    return f"/api/v1/activities/{activity.id}/steady"


def steady(
    api: TestClient, activity: Activity, headers: dict[str, str] | None = None
) -> dict[str, Any]:
    response = api.get(path(activity), headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def not_measured(sentence: str) -> dict[str, Any]:
    return {"state": "not_measured", "sentence": sentence, **NO_NUMBERS}


# --- asking ---------------------------------------------------------------------------------------


def test_it_needs_a_login(anonymous: TestClient, engine: Engine, athlete: Athlete) -> None:
    assert anonymous.get(path(on_the_trainer(engine, athlete, {}))).status_code == 401


def test_an_activity_nobody_stored_is_not_found(api: TestClient, athlete: Athlete) -> None:
    response = api.get(f"/api/v1/activities/{uuid.uuid7()}/steady")

    assert (response.status_code, response.json()) == (404, NOT_FOUND)


def test_before_the_first_sync_none_is_found(api: TestClient) -> None:
    response = api.get(f"/api/v1/activities/{uuid.uuid7()}/steady")

    assert (response.status_code, response.json()) == (404, NOT_FOUND)


def test_a_ride_gone_from_intervals_icu_is_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    response = api.get(path(on_the_trainer(engine, athlete, deleted_at=NOW)))

    assert (response.status_code, response.json()) == (404, NOT_FOUND)


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
def test_another_athletes_ride_is_not_found(two: TwoAccounts, bound: bool) -> None:
    with Session(two.engine, expire_on_commit=False) as session:
        theirs = on_the_trainer(two.engine, session.get_one(Athlete, two.owner_id))
    if not bound:
        unbind(two)

    read = two.second.get(path(theirs))

    assert (read.status_code, read.json()) == (404, NOT_FOUND)
    assert two.owner.get(path(theirs)).json()["state"] == "measured"


# --- measured -------------------------------------------------------------------------------------


def test_a_steady_ride_on_the_trainer(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    """200/140 then 200/147: 1 - 140/147 = 4.76%, so 4.8."""
    response = api.get(path(on_the_trainer(engine, athlete)))

    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "state": "measured",
        "sentence": None,
        "decoupling_percent": 4.8,
        "direction": "fell",
        "change_percent": 4.8,
        "starts_seconds": 600,
        "ends_seconds": 3000,
        "first": {"power_watts": 200, "heart_rate_bpm": 140},
        "second": {"power_watts": 200, "heart_rate_bpm": 147},
    }


@pytest.mark.parametrize(
    ("bpm", "percent", "direction", "change"),
    [
        # 1 - 140/136 = -2.94%.
        (136.0, -2.9, "rose", 2.9),
        (140.0, 0.0, "fell", 0.0),
        # 1 - 140/139.944 = -0.04%, and 1 - 140/139.916 = -0.06%.
        (139.944, 0.0, "fell", 0.0),
        (139.916, -0.1, "rose", 0.1),
        # 1 - 140/140.056 = 0.04%, and 1 - 140/140.084 = 0.06%.
        (140.056, 0.0, "fell", 0.0),
        (140.084, 0.1, "fell", 0.1),
    ],
)
def test_which_way_it_went_is_the_rounded_numbers(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    bpm: float,
    percent: float,
    direction: str,
    change: float,
) -> None:
    body = steady(api, on_the_trainer(engine, athlete, ride(second_bpm=bpm)))

    assert (body["decoupling_percent"], body["direction"], body["change_percent"]) == (
        percent,
        direction,
        change,
    )
    # Never a minus before a zero.
    assert percent != 0 or math.copysign(1, body["decoupling_percent"]) == 1


def test_the_halves_are_rounded_a_half_going_up(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    channels = ride(second_bpm=143.4, first_watts=200.5, second_watts=199.4)

    body = steady(api, on_the_trainer(engine, athlete, channels))

    assert body["first"] == {"power_watts": 201, "heart_rate_bpm": 140}
    assert body["second"] == {"power_watts": 199, "heart_rate_bpm": 143}


def test_a_copy_set_aside_is_measured(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    counts = on_the_trainer(engine, athlete)
    aside = on_the_trainer(engine, athlete, is_canonical=False, dedup_group_id=counts.id)

    assert steady(api, aside) == steady(api, counts)


# --- no such ride ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        {"indoor": False},
        {"indoor": None},
        {"sport": "run", "type": "Run"},
        # Asked before anything else.
        {"indoor": False, "measured_power": False, "streams_fetched_at": None},
    ],
    ids=["outdoors", "not known where", "a run", "outdoors with nothing"],
)
def test_nothing_is_said_of_any_other_activity(
    api: TestClient, engine: Engine, athlete: Athlete, values: dict[str, Any]
) -> None:
    body = steady(api, on_the_trainer(engine, athlete, **values))

    assert body == {"state": "none", "sentence": None, **NO_NUMBERS}


# --- not measured ---------------------------------------------------------------------------------


@pytest.mark.parametrize("measured", [False, None])
def test_a_ride_whose_power_was_not_measured(
    api: TestClient, engine: Engine, athlete: Athlete, measured: bool | None
) -> None:
    """Said before what its recording is."""
    body = steady(
        api, on_the_trainer(engine, athlete, measured_power=measured, streams_fetched_at=None)
    )

    assert body == not_measured(
        "This ride has no measured power, so its steady work is not measured."
    )


@pytest.mark.parametrize("fetched_at", [None, NOW])
def test_a_recording_intervals_icu_refused(
    api: TestClient, engine: Engine, athlete: Athlete, fetched_at: Any
) -> None:
    refused = on_the_trainer(
        engine, athlete, streams_error="a made-up refusal", streams_fetched_at=fetched_at
    )

    assert steady(api, refused) == not_measured(
        "Intervals.icu did not give this activity's recording."
    )


def test_a_changed_rides_old_recording_is_not_read(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    due = on_the_trainer(engine, athlete, streams_fetched_at=None)

    assert steady(api, due) == not_measured("The activity's recording is not fetched yet.")


def without(name: str) -> dict[str, Sequence[float]]:
    return {channel: samples for channel, samples in ride().items() if channel != name}


@pytest.mark.parametrize(
    "channels",
    [
        {},
        without("time"),
        {"time": [], "power": [], "heart_rate": []},
        without("power"),
        {**ride(), "power": [200.0]},
        # No power is said before no heart rate.
        {"time": ride()["time"]},
    ],
    ids=["none", "no time", "empty", "no power", "power of another length", "only a time"],
)
def test_a_ride_with_no_recording_of_its_power(
    api: TestClient, engine: Engine, athlete: Athlete, channels: dict[str, Sequence[float]]
) -> None:
    body = steady(api, on_the_trainer(engine, athlete, channels))

    assert body == not_measured("This activity has no recording.")


@pytest.mark.parametrize(
    "channels",
    [
        without("heart_rate"),
        {**ride(), "heart_rate": [140.0]},
        {**ride(), "heart_rate": [math.nan] * 1500 + [29.0] * 1500},
    ],
    ids=["none", "of another length", "with no reading"],
)
def test_a_ride_with_no_heart_rate(
    api: TestClient, engine: Engine, athlete: Athlete, channels: dict[str, Sequence[float]]
) -> None:
    body = steady(api, on_the_trainer(engine, athlete, channels))

    assert body == not_measured("This ride has no heart rate, so its steady work is not measured.")


@pytest.mark.parametrize("kind", ["gap", "hr_dropout"])
def test_a_flagged_stretch_in_the_steady_part(
    api: TestClient, engine: Engine, athlete: Athlete, kind: str
) -> None:
    flagged = on_the_trainer(engine, athlete, flags=[(kind, 1000.0, 1020.0)])
    in_the_warm_up = on_the_trainer(engine, athlete, flags=[(kind, 100.0, 120.0)])

    assert steady(api, flagged) == not_measured(
        "Too much of this ride's recording is missing or flagged to measure its steady work."
    )
    assert steady(api, in_the_warm_up)["state"] == "measured"


def test_a_flagged_spike_alone_changes_nothing(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    """Its seconds are no reading, which the function sees for itself."""
    spiked = on_the_trainer(engine, athlete, flags=[("power_spike", 1000.0, 1020.0)])

    assert steady(api, spiked)["state"] == "measured"


def test_a_ride_too_short_and_one_not_steady(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    short = {name: samples[:2999] for name, samples in ride().items()}
    # 11 W of 200 is more than a twentieth.
    uneven = ride(second_watts=211.0)

    assert steady(api, on_the_trainer(engine, athlete, short)) == not_measured(
        "The steady part of this ride is too short to measure."
    )
    assert steady(api, on_the_trainer(engine, athlete, uneven)) == not_measured(
        "The power of this ride was not steady enough to measure."
    )


@pytest.mark.parametrize(
    ("language", "said"),
    [
        ("pt", "A potência deste pedal não foi constante o bastante para medir."),
        (
            "es",
            "La potencia de esta sesión en bici no fue lo bastante constante para medir.",
        ),
    ],
)
def test_the_sentence_in_the_language_asked_for(
    api: TestClient, engine: Engine, athlete: Athlete, language: str, said: str
) -> None:
    uneven = on_the_trainer(engine, athlete, ride(second_watts=211.0))

    assert steady(api, uneven, {"Accept-Language": language})["sentence"] == said


def test_the_read_writes_nothing(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    activity = on_the_trainer(engine, athlete, flags=[("gap", 100.0, 120.0)])
    # The first request brings the account in (`app.auth.accounts`), whatever it asks.
    steady(api, activity)
    before = every_row(engine)
    for table in ("activity", "activity_stream", "activity_flag"):
        assert before[table]

    assert steady(api, activity)["state"] == "measured"

    assert every_row(engine) == before
