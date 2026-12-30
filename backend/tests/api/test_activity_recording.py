"""An activity's recording as its page draws it: `GET /activities/{id}/recording` (spec 4.1
and 16). What each part holds is tested by hand in `test_recording_drawn.py`; here is whose
it is, its four states and what it reads. Every activity and recording is made up.
"""

import uuid
from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Activity, ActivityFlag, ActivityStream, Athlete
from app.ingestion.encoding import encode_samples
from app.ingestion.origin import GARMIN
from tests.accounts import TwoAccounts
from tests.api import test_activities
from tests.api.test_activities import NOT_FOUND, NOW, add, detail
from tests.api.test_activity_files import send, trainer_ride
from tests.api.test_garmin_hidden import take
from tests.api.test_matched import statements
from tests.api.unbound import unbind
from tests.chat.tools.world import every_row

pytestmark = pytest.mark.db

anonymous = test_activities.anonymous
api = test_activities.api
athlete = test_activities.athlete

# Four seconds of a ride outdoors, with a spike at second 2.
RIDE: dict[str, Sequence[float]] = {
    "time": [0.0, 1.0, 2.0, 3.0],
    "power": [200.0, 210.0, 2500.0, 190.0],
    "heart_rate": [130.0, 131.0, 132.0, 133.0],
    "cadence": [80.0, 81.0, 82.0, 83.0],
    "speed": [8.0, 8.0, 8.0, 8.0],
    "distance": [0.0, 8.0, 16.0, 24.0],
    "altitude": [700.0, 700.0, 701.0, 702.0],
}
NOTHING_DRAWN = {
    "flags": [],
    "point_seconds": 1,
    "seconds": [],
    "distance_m": None,
    "power": None,
    "heart_rate": None,
    "pace": None,
    "altitude": None,
    "gradient_percent": None,
    "gradient_window_m": None,
    "work": None,
    "climbs": None,
    "route_offered": False,
}


def recorded(
    engine: Engine,
    athlete: Athlete,
    channels: Mapping[str, Sequence[float]] = RIDE,
    flags: Sequence[tuple[str, float, float]] = (),
    **values: Any,
) -> Activity:
    """An activity with its recording fetched, a ride outdoors with measured power unless
    said otherwise."""
    values = {"streams_fetched_at": NOW, "measured_power": True, "indoor": False, **values}
    activity = add(engine, athlete, **values)
    with Session(engine) as session, session.begin():
        for name, samples in channels.items():
            session.add(
                ActivityStream(
                    activity_id=activity.id,
                    channel=name,
                    sample_count=len(samples),
                    data=encode_samples(samples),
                )
            )
        for kind, start, end in flags:
            session.add(
                ActivityFlag(
                    activity_id=activity.id, kind=kind, start_seconds=start, end_seconds=end
                )
            )
    return activity


def path(activity: Activity) -> str:
    return f"/api/v1/activities/{activity.id}/recording"


def recording(
    api: TestClient, activity: Activity, headers: dict[str, str] | None = None
) -> dict[str, Any]:
    response = api.get(path(activity), headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# --- asking ---------------------------------------------------------------------------------------


def test_the_recording_needs_a_login(
    anonymous: TestClient, engine: Engine, athlete: Athlete
) -> None:
    assert anonymous.get(path(recorded(engine, athlete))).status_code == 401


def test_what_is_not_an_id_is_refused(api: TestClient) -> None:
    assert api.get("/api/v1/activities/the-long-ride/recording").status_code == 422


def test_an_activity_nobody_stored_is_not_found(api: TestClient, athlete: Athlete) -> None:
    response = api.get(f"/api/v1/activities/{uuid.uuid7()}/recording")

    assert (response.status_code, response.json()) == (404, NOT_FOUND)


def test_before_the_first_sync_no_recording_is_found(api: TestClient) -> None:
    response = api.get(f"/api/v1/activities/{uuid.uuid7()}/recording")

    assert (response.status_code, response.json()) == (404, NOT_FOUND)


def test_an_activity_gone_from_intervals_icu_is_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    response = api.get(path(recorded(engine, athlete, deleted_at=NOW)))

    assert (response.status_code, response.json()) == (404, NOT_FOUND)


@pytest.mark.parametrize("bound", [True, False], ids=["with an athlete", "with none"])
def test_another_athletes_recording_is_not_found(two: TwoAccounts, bound: bool) -> None:
    with Session(two.engine, expire_on_commit=False) as session:
        ride = recorded(two.engine, session.get_one(Athlete, two.owner_id))
    if not bound:
        unbind(two)

    read = two.second.get(path(ride))

    assert (read.status_code, read.json()) == (404, NOT_FOUND)
    assert two.owner.get(path(ride)).json()["state"] == "drawn"


def test_each_account_reads_its_own_recording(two: TwoAccounts) -> None:
    for client, athlete_id in ((two.owner, two.owner_id), (two.second, two.second_id)):
        with Session(two.engine, expire_on_commit=False) as session:
            ride = recorded(two.engine, session.get_one(Athlete, athlete_id))
        assert recording(client, ride)["state"] == "drawn"


# --- the four states ------------------------------------------------------------------------------


def test_a_ride_is_drawn(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    ride = recorded(engine, athlete, flags=[("power_spike", 2.0, 2.0)], distance_m=24.0)

    response = api.get(path(ride))

    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "state": "drawn",
        "sentence": None,
        "flags": [
            {
                "kind": "power_spike",
                "start_seconds": 2,
                "end_seconds": 2,
                "left_out_of": ["power_curve"],
            }
        ],
        "point_seconds": 1,
        "seconds": [0, 1, 2, 3],
        "distance_m": [0, 8, 16, 24],
        "power": {
            "mean": [200, 210, 2500, 190],
            "highest": [200, 210, 2500, 190],
            "axis_highest": 210,
        },
        "heart_rate": {"mean": [130, 131, 132, 133], "highest": [130, 131, 132, 133]},
        "pace": None,
        "altitude": [700, 700, 701, 702],
        # 24 m of road, too short to read a gradient or to look for a climb on.
        "gradient_percent": None,
        "gradient_window_m": None,
        "work": None,
        "climbs": None,
        "route_offered": True,
    }


def test_a_run_indoors_is_drawn_by_what_is_stored_of_it(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    body = recording(api, recorded(engine, athlete, sport="run", type="Run", indoor=True))

    # 8 m/s, made up: 125 s/km, and an axis to one and a half times that, 187.5.
    assert body["pace"] == {"mean": [125] * 4, "fastest": [125] * 4, "axis_slowest": 188}
    assert (body["power"], body["altitude"]) == (None, None)


def test_a_recording_not_fetched_yet(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    ride = recorded(engine, athlete, {}, streams_fetched_at=None)

    assert recording(api, ride) == {
        "state": "not_fetched",
        "sentence": "The activity's recording is not fetched yet.",
        **NOTHING_DRAWN,
    }


def test_a_changed_activity_due_again_draws_nothing_of_its_old_recording(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = recorded(engine, athlete, flags=[("gap", 1.0, 2.0)], streams_fetched_at=None)

    assert recording(api, ride) == {
        "state": "not_fetched",
        "sentence": "The activity's recording is not fetched yet.",
        **NOTHING_DRAWN,
    }


@pytest.mark.parametrize("fetched_at", [None, NOW])
def test_a_recording_intervals_icu_refused(
    api: TestClient, engine: Engine, athlete: Athlete, fetched_at: Any
) -> None:
    ride = recorded(
        engine, athlete, streams_error="a made-up refusal", streams_fetched_at=fetched_at
    )

    assert recording(api, ride) == {
        "state": "refused",
        "sentence": "Intervals.icu did not give this activity's recording.",
        **NOTHING_DRAWN,
    }


@pytest.mark.parametrize(
    "channels",
    [{}, {"time": [0.0, 1.0], "distance": [0.0, 8.0]}],
    ids=["none stored", "nothing to chart"],
)
def test_an_activity_with_no_recording(
    api: TestClient, engine: Engine, athlete: Athlete, channels: dict[str, list[float]]
) -> None:
    ride = recorded(engine, athlete, channels, flags=[("gap", 0.0, 1.0)])

    assert recording(api, ride) == {
        "state": "none",
        "sentence": "This activity has no recording.",
        **NOTHING_DRAWN,
    }


def test_a_channel_of_another_length_is_left_out(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    body = recording(api, recorded(engine, athlete, {**RIDE, "power": [200.0]}))

    assert body["state"] == "drawn"
    assert body["power"] is None


@pytest.mark.parametrize(
    ("language", "none", "not_fetched", "refused"),
    [
        (
            "pt-BR,pt;q=0.9",
            "Esta atividade não tem registro.",
            "O registro da atividade ainda não foi buscado.",
            "Intervals.icu não entregou o registro desta atividade.",
        ),
        (
            "es",
            "Esta actividad no tiene registro.",
            "El registro de la actividad aún no se ha descargado.",
            "Intervals.icu no entregó el registro de esta actividad.",
        ),
    ],
)
def test_the_sentences_in_the_language_asked_for(
    api: TestClient,
    engine: Engine,
    athlete: Athlete,
    language: str,
    none: str,
    not_fetched: str,
    refused: str,
) -> None:
    asked = {"Accept-Language": language}
    empty = recorded(engine, athlete, {})
    due = recorded(engine, athlete, {}, streams_fetched_at=None)
    not_given = recorded(engine, athlete, {}, streams_error="a made-up refusal")

    assert recording(api, empty, asked)["sentence"] == none
    assert recording(api, due, asked)["sentence"] == not_fetched
    assert recording(api, not_given, asked)["sentence"] == refused


# --- which activities, and what is read -----------------------------------------------------------


def test_the_flags_are_the_details_in_its_order(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = recorded(
        engine,
        athlete,
        flags=[("gap", 1.0, 3.0), ("hr_dropout", 0.0, 1.0), ("power_spike", 1.0, 1.0)],
    )
    # Another activity's are not this one's.
    recorded(engine, athlete, flags=[("gap", 0.0, 2.0)])

    flags = recording(api, ride)["flags"]

    assert [one["kind"] for one in flags] == ["hr_dropout", "power_spike", "gap"]
    assert flags == detail(api, ride)["flags"]


def test_a_copy_set_aside_is_drawn(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    counts = recorded(engine, athlete)
    aside = recorded(engine, athlete, is_canonical=False, dedup_group_id=counts.id)

    assert recording(api, aside) == recording(api, counts)


def test_an_upload_from_a_file_is_drawn_as_any_other(two: TwoAccounts) -> None:
    (stored,) = send(two.owner, trainer_ride())["activities"]

    response = two.owner.get(f"/api/v1/activities/{stored['id']}/recording")

    assert response.status_code == 200
    body = response.json()
    # 1,201 seconds at a steady 200 W and 140 bpm: points of 3 seconds, the 401st holding
    # one second alone.
    assert (body["state"], body["point_seconds"]) == ("drawn", 3)
    assert body["seconds"] == [3 * one for one in range(401)]
    assert body["power"] == {"mean": [200] * 401, "highest": [200] * 401, "axis_highest": 200}
    assert body["heart_rate"] == {"mean": [140] * 401, "highest": [140] * 401}
    assert (body["pace"], body["altitude"]) == (None, None)
    # Its positions, if it had any, were never kept.
    assert body["route_offered"] is False


def test_a_workout_from_garmin_is_drawn_as_any_other(two: TwoAccounts) -> None:
    """Its file is read as it is stored, so nothing of it is left to fetch from anyone."""
    stored = take(two, trainer_ride())
    with Session(two.engine) as session:
        assert session.get_one(Activity, stored).origin == GARMIN

    response = two.owner.get(f"/api/v1/activities/{stored}/recording")

    assert response.status_code == 200
    body = response.json()
    # The trainer ride of the upload above.
    assert (body["state"], body["sentence"], body["point_seconds"]) == ("drawn", None, 3)
    assert body["power"] == {"mean": [200] * 401, "highest": [200] * 401, "axis_highest": 200}
    assert body["heart_rate"] == {"mean": [140] * 401, "highest": [140] * 401}
    assert body["route_offered"] is False


def test_the_read_writes_nothing(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    ride = recorded(engine, athlete, flags=[("power_spike", 2.0, 2.0)])
    # The first request brings the account in (`app.auth.accounts`), whatever it asks.
    recording(api, ride)
    before = every_row(engine)
    for table in ("activity", "activity_stream", "activity_flag"):
        assert before[table]

    recording(api, ride)

    assert every_row(engine) == before


def test_the_statements_of_each_state(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    ride = recorded(engine, athlete, flags=[("power_spike", 2.0, 2.0)])
    due = recorded(engine, athlete, streams_fetched_at=None)
    # The first request brings the account in, once; the ones counted come after it.
    recording(api, ride)
    app: Any = api.app

    with statements(app.state.engine) as drawing:
        assert recording(api, ride)["state"] == "drawn"
    with statements(app.state.engine) as waiting:
        assert recording(api, due)["state"] == "not_fetched"

    # Whose the session is, as on every route, is the first four: the account by its name,
    # whether there is a table of accounts, the athlete of the owner's account, the
    # athlete. Then the activity, all its channels, its flags; and the matching of its day
    # and the days beside it, with no week generated: the plans and the activities.
    assert _read_from(drawing) == [
        "account",
        "to_regclass",
        "account",
        "athlete",
        "activity",
        "activity_stream",
        "activity_flag",
        "plan",
        "activity",
    ]
    # No channel is read for a recording that is not drawn, nor its flags.
    assert _read_from(waiting) == ["account", "to_regclass", "account", "athlete", "activity"]


def _read_from(heard: Sequence[str]) -> list[str]:
    """The table each statement reads, all of them being reads."""
    assert all(one.startswith("SELECT ") for one in heard)
    return [one.split("FROM ")[1].split()[0] if "FROM " in one else "to_regclass" for one in heard]
