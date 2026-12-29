"""The detail of one activity (spec 4.1 and 16). Every activity and number here is made up."""

import itertools
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION
from app.db.locks import wait_for_lock
from app.db.models import Activity, ActivityFlag, Athlete, DailyLoad, DedupChoice
from app.ingestion.dedup import mark_duplicates
from app.main import create_app
from tests.accounts import whose
from tests.conftest import TEST_PASSWORD, make_settings

pytestmark = pytest.mark.db

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
DAY = date(2026, 11, 24)

NOT_FOUND = {"detail": "No such activity. It may be gone from Intervals.icu"}

_numbers = itertools.count(100001)


@pytest.fixture
def anonymous(migrated_database: str) -> Iterator[TestClient]:
    """The application on a real database, with nobody logged in."""
    app = create_app(make_settings(database_url=migrated_database))
    app.state.clock = lambda: NOW
    with TestClient(app) as client:
        yield client


@pytest.fixture
def api(anonymous: TestClient) -> TestClient:
    assert anonymous.post("/api/v1/auth/login", json={"password": TEST_PASSWORD}).is_success
    return anonymous


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name="Test Athlete", intervals_athlete_id="i0001")
        session.add(athlete)
    return athlete


def add(engine: Engine, athlete: Athlete, *, at: str = "09:05:12", **values: Any) -> Activity:
    """An activity that started on DAY at `at`, in UTC."""
    values.setdefault("intervals_id", f"i{next(_numbers)}")
    values.setdefault("sport", "bike")
    values.setdefault("type", "VirtualRide")
    with Session(engine, expire_on_commit=False) as session, session.begin():
        activity = Activity(
            athlete_id=athlete.id,
            start_time=datetime.combine(DAY, time.fromisoformat(at), tzinfo=UTC),
            local_date=DAY,
            raw={},
            **values,
        )
        session.add(activity)
    return activity


def detail(api: TestClient, activity: Activity) -> dict[str, Any]:
    response = api.get(f"/api/v1/activities/{activity.id}")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


# --- asking -----------------------------------------------------------------------------------


def test_the_detail_needs_a_login(anonymous: TestClient, engine: Engine, athlete: Athlete) -> None:
    ride = add(engine, athlete)

    assert anonymous.get(f"/api/v1/activities/{ride.id}").status_code == 401


def test_an_activity_nobody_stored_is_not_found(api: TestClient, athlete: Athlete) -> None:
    response = api.get(f"/api/v1/activities/{uuid.uuid7()}")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_before_the_first_sync_no_activity_is_found(api: TestClient) -> None:
    response = api.get(f"/api/v1/activities/{uuid.uuid7()}")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_what_is_not_an_id_is_refused(api: TestClient) -> None:
    assert api.get("/api/v1/activities/the-long-ride").status_code == 422


def test_an_activity_gone_from_intervals_icu_is_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    gone = add(engine, athlete, deleted_at=NOW)

    response = api.get(f"/api/v1/activities/{gone.id}")

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


# --- what it carries --------------------------------------------------------------------------


def test_a_trainer_ride_carries_what_its_page_shows(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = add(
        engine,
        athlete,
        intervals_id="i100002",
        name="Sweet spot on the trainer",
        moving_seconds=3600,
        elapsed_seconds=3725,
        distance_m=31250.5,
        average_watts=182,
        intervals_weighted_watts=197,
        average_heartrate=141,
        intervals_load=64,
        intervals_ftp=250,
        indoor=True,
        measured_power=True,
        source="ZWIFT",
        device_name="Zwift",
        normalized_watts=195.4,
        load=61.5,
        load_ftp=250,
        load_ftp_source="intervals",
        model_version=MODEL_VERSION,
    )

    assert detail(api, ride) == {
        "id": str(ride.id),
        "origin": "intervals",
        "intervals_id": "i100002",
        "timezone": "America/Sao_Paulo",
        "start_time": "2026-11-24T09:05:12Z",
        "day": "2026-11-24",
        "sport": "bike",
        "type": "VirtualRide",
        "name": "Sweet spot on the trainer",
        "indoor": True,
        "device": "Zwift",
        "moving_seconds": 3600,
        "elapsed_seconds": 3725,
        "distance_m": 31250.5,
        # A ride has no pace.
        "pace": None,
        "grade_adjusted_pace": None,
        "average_heartrate": 141,
        "average_watts": 182,
        "normalized_watts": 195.4,
        "intervals_normalized_watts": 197,
        "load": 61.5,
        "load_source": "ours",
        "intervals_load": 64,
        # Intervals.icu's load from pace belongs to runs and swims.
        "intervals_pace_load": None,
        "ftp": 250,
        "ftp_source": "intervals",
        # A ride's load is worked out with an FTP, never a threshold pace.
        "pace_load": None,
        "threshold_pace": None,
        "threshold_pace_source": None,
        # A ride with power has no heart-rate load of ours.
        "hr_load": None,
        "load_lthr": None,
        "load_max_hr": None,
        "load_rest_hr": None,
        "hr_source": None,
        "hr_load_counts": None,
        "intervals_hr_load": None,
        "counts": True,
        "duplicate_group": None,
        "choice": None,
        "copies": [],
        "flags": [],
        # No plan: no pair, and not on a day of a generated week.
        "planned": None,
        "unplanned": False,
        # Nothing is stored of its temperature, and the athlete said nothing.
        "conditions": {
            "temperature_c": None,
            "temperature_source": None,
            "altitude_m": None,
            "hot": {"marked": False, "by": None, "removed": False},
            "at_altitude": {"marked": False, "by": None, "removed": False},
            "said": {"hot": None, "at_altitude": None, "temperature_c": None},
        },
    }


def test_an_activity_names_each_flagged_stretch_in_the_order_of_its_recording(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = add(engine, athlete)
    with Session(engine) as session, session.begin():
        for kind, start, end in (
            ("power_spike", 1867.0, 1869.0),
            ("gap", 600.0, 720.0),
            ("hr_dropout", 100.0, 130.0),
        ):
            session.add(
                ActivityFlag(activity_id=ride.id, kind=kind, start_seconds=start, end_seconds=end)
            )

    assert detail(api, ride)["flags"] == [
        # Nothing of ours reads heart rate or distance yet: those two only mark.
        {"kind": "hr_dropout", "start_seconds": 100.0, "end_seconds": 130.0, "left_out_of": []},
        {"kind": "gap", "start_seconds": 600.0, "end_seconds": 720.0, "left_out_of": []},
        {
            "kind": "power_spike",
            "start_seconds": 1867.0,
            "end_seconds": 1869.0,
            "left_out_of": ["power_curve"],
        },
    ]


def test_the_flags_of_another_activity_are_not_this_ones(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride, other = add(engine, athlete, at="08:00"), add(engine, athlete, at="18:00")
    with Session(engine) as session, session.begin():
        session.add(
            ActivityFlag(activity_id=other.id, kind="gap", start_seconds=600.0, end_seconds=720.0)
        )

    assert detail(api, ride)["flags"] == []


def test_an_activity_with_little_recorded_carries_little(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    yoga = add(engine, athlete, sport="other", type="Yoga", elapsed_seconds=1800)

    body = detail(api, yoga)

    assert body["name"] is None
    assert body["indoor"] is None
    assert body["device"] is None
    assert (body["moving_seconds"], body["elapsed_seconds"]) == (None, 1800)
    assert body["distance_m"] is None
    assert (body["average_heartrate"], body["average_watts"]) == (None, None)
    assert (body["normalized_watts"], body["intervals_normalized_watts"]) == (None, None)
    assert (body["load"], body["load_source"], body["intervals_load"]) == (None, None, None)
    assert (body["ftp"], body["ftp_source"]) == (None, None)


def test_power_that_was_not_measured_is_not_shown(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Intervals.icu estimates power for an outdoor ride. An estimate is not a
    # measurement (decision D3).
    ride = add(
        engine,
        athlete,
        type="Ride",
        measured_power=False,
        average_watts=150,
        intervals_weighted_watts=165,
    )

    body = detail(api, ride)

    assert body["average_watts"] is None
    assert body["intervals_normalized_watts"] is None


def test_normalized_power_from_older_formulas_is_not_shown_as_ours(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = add(
        engine,
        athlete,
        measured_power=True,
        normalized_watts=195.4,
        intervals_weighted_watts=197,
        model_version=MODEL_VERSION - 1,
    )

    body = detail(api, ride)

    assert body["normalized_watts"] is None
    assert body["intervals_normalized_watts"] == 197


def test_the_load_is_intervals_icus_where_we_have_none_and_says_so(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    swim = add(engine, athlete, sport="swim", type="Swim", intervals_load=38)

    body = detail(api, swim)

    assert (body["load"], body["load_source"], body["intervals_load"]) == (38.0, "intervals", 38)


def test_the_ftp_is_given_only_with_a_load_it_was_used_for(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Intervals.icu holds an FTP for every ride. Only our load was worked out
    # with it here; theirs for a ride without power was not.
    watch = add(engine, athlete, type="Ride", intervals_load=58, intervals_ftp=250)

    body = detail(api, watch)

    assert body["load_source"] == "intervals"
    assert (body["ftp"], body["ftp_source"]) == (None, None)


def test_a_load_worked_out_with_the_athletes_ftp_names_it_as_theirs(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Intervals.icu recorded another FTP on the ride; ours is what the load used.
    ride = add(
        engine,
        athlete,
        intervals_ftp=250,
        intervals_load=64,
        load=74.3,
        load_ftp=231,
        load_ftp_source="ours",
        model_version=MODEL_VERSION,
    )

    body = detail(api, ride)

    assert (body["load"], body["load_source"]) == (74.3, "ours")
    assert (body["ftp"], body["ftp_source"]) == (231, "ours")


def test_a_load_worked_out_with_intervals_icus_ftp_names_it_as_theirs(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = add(
        engine,
        athlete,
        intervals_ftp=245,
        intervals_load=64,
        load=63.2,
        load_ftp=245,
        load_ftp_source="intervals",
        model_version=MODEL_VERSION,
    )

    body = detail(api, ride)

    assert (body["ftp"], body["ftp_source"]) == (245, "intervals")


def test_an_ftp_kept_with_a_load_from_older_formulas_is_not_given(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # The load shown is Intervals.icu's, worked out with an FTP of its own.
    ride = add(
        engine,
        athlete,
        intervals_ftp=250,
        intervals_load=64,
        load=74.3,
        load_ftp=231,
        load_ftp_source="ours",
        model_version=MODEL_VERSION - 1,
    )

    body = detail(api, ride)

    assert body["load_source"] == "intervals"
    assert (body["ftp"], body["ftp_source"]) == (None, None)


def test_a_runs_load_of_ours_names_the_threshold_pace_it_was_worked_out_with(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # The athlete's threshold pace of 300 s/km held on the run's day. No streams
    # behind it, so no formulas version: the load is ours all the same.
    run = add(
        engine,
        athlete,
        sport="run",
        type="Run",
        intervals_load=55,
        intervals_pace_load=74.0,
        load=79.0,
        load_pace=300.0,
        load_pace_source="ours",
    )

    body = detail(api, run)

    assert (body["load"], body["load_source"]) == (79.0, "ours")
    assert body["pace_load"] == 79.0
    assert (body["threshold_pace"], body["threshold_pace_source"]) == (300.0, "ours")
    assert (body["ftp"], body["ftp_source"]) == (None, None)
    # Its load from heart rate and its load from pace, both Intervals.icu's.
    assert (body["intervals_load"], body["intervals_pace_load"]) == (55, 74.0)


# Step A1 of stage 5: 10,200 m in 3,060 s is 300 s/km; by a grade factor of 1.04 of the
# current formulas, 300 / 1.04 = 288.4615 on the flat.
A_HILLY_RUN: dict[str, Any] = {
    "sport": "run",
    "type": "Run",
    "moving_seconds": 3060,
    "distance_m": 10200.0,
    "grade_factor": 1.04,
    "model_version": MODEL_VERSION,
}


def test_a_run_outdoors_gives_its_pace_and_its_grade_adjusted_pace(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    body = detail(api, add(engine, athlete, **A_HILLY_RUN))

    assert body["pace"] == pytest.approx(300.0)
    assert body["grade_adjusted_pace"] == pytest.approx(300 / 1.04)


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"indoor": True}, id="indoors"),
        pytest.param({"model_version": MODEL_VERSION - 1}, id="a factor of older formulas"),
        pytest.param({"grade_factor": None}, id="without a factor"),
    ],
)
def test_a_run_without_a_factor_in_use_gives_its_pace_alone(
    api: TestClient, engine: Engine, athlete: Athlete, values: dict[str, Any]
) -> None:
    body = detail(api, add(engine, athlete, **{**A_HILLY_RUN, **values}))

    assert (body["pace"], body["grade_adjusted_pace"]) == (pytest.approx(300.0), None)


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"distance_m": None}, id="no distance"),
        pytest.param({"distance_m": 0.0}, id="a distance of nothing"),
        pytest.param({"moving_seconds": None}, id="no moving time"),
        pytest.param({"sport": "swim", "type": "Swim"}, id="a swim"),
    ],
)
def test_no_pace_where_it_cannot_be_told_or_is_not_a_runs(
    api: TestClient, engine: Engine, athlete: Athlete, values: dict[str, Any]
) -> None:
    body = detail(api, add(engine, athlete, **{**A_HILLY_RUN, **values}))

    assert (body["pace"], body["grade_adjusted_pace"]) == (None, None)


def test_a_swims_load_on_intervals_icus_threshold_is_shown_and_not_counted(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Intervals.icu's 1.25 m/s is a CSS of 100 / 1.25 = 80 s per 100 m. Our
    # load on it is stored, and Intervals.icu's own is what the swim brings
    # (the athlete's decision of 2026-12-07).
    swim = add(
        engine,
        athlete,
        sport="swim",
        type="Swim",
        intervals_load=38,
        intervals_threshold_pace=1.25,
        intervals_pace_load=29.0,
        load=28.9,
        load_pace=80.0,
        load_pace_source="intervals",
    )

    body = detail(api, swim)

    assert (body["load"], body["load_source"]) == (38.0, "intervals")
    assert body["pace_load"] == 28.9
    assert (body["threshold_pace"], body["threshold_pace_source"]) == (80.0, "intervals")
    assert (body["ftp"], body["ftp_source"]) == (None, None)
    assert body["intervals_pace_load"] == 29.0


def test_a_run_whose_load_is_intervals_icus_gives_no_threshold_pace(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Intervals.icu recorded a threshold, but no load of ours was worked out.
    run = add(
        engine, athlete, sport="run", type="Run", intervals_load=55, intervals_threshold_pace=3.5
    )

    body = detail(api, run)

    assert body["load_source"] == "intervals"
    assert body["pace_load"] is None
    assert (body["threshold_pace"], body["threshold_pace_source"]) == (None, None)
    # Nothing of Intervals.icu's from pace was stored, and none is made up.
    assert body["intervals_pace_load"] is None


def test_a_runs_heart_rate_load_counts_and_is_no_load_from_pace(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Worked out on the run's own heart rates, where no threshold pace of the
    # athlete's held: it counts, and is not shown as a load from pace.
    run = add(
        engine,
        athlete,
        sport="run",
        type="Run",
        intervals_load=55,
        intervals_threshold_pace=3.5,
        load=80.0,
        load_lthr=160.0,
        load_max_hr=190.0,
        load_rest_hr=50.0,
        load_hr_source="ours",
        model_version=MODEL_VERSION,
        intervals_hr_load=78.5,
    )

    body = detail(api, run)

    assert (body["load"], body["load_source"]) == (80.0, "ours")
    assert body["hr_load"] == 80.0
    assert (body["load_lthr"], body["load_max_hr"], body["load_rest_hr"]) == (160.0, 190.0, 50.0)
    assert (body["hr_source"], body["hr_load_counts"]) == ("ours", True)
    assert body["intervals_hr_load"] == 78.5
    assert body["pace_load"] is None
    assert (body["threshold_pace"], body["threshold_pace_source"]) == (None, None)
    assert (body["ftp"], body["ftp_source"]) == (None, None)


def test_a_heart_rate_load_on_intervals_icus_heart_rates_does_not_count(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    ride = add(
        engine,
        athlete,
        type="Ride",
        measured_power=False,
        intervals_load=55,
        load=80.0,
        load_lthr=150.0,
        load_max_hr=190.0,
        load_rest_hr=50.0,
        load_hr_source="intervals",
        model_version=MODEL_VERSION,
        intervals_hr_load=81.0,
    )

    body = detail(api, ride)

    assert (body["load"], body["load_source"]) == (55, "intervals")
    # Shown with the heart rates it used, and not counted.
    assert body["hr_load"] == 80.0
    assert (body["load_lthr"], body["load_max_hr"], body["load_rest_hr"]) == (150.0, 190.0, 50.0)
    assert (body["hr_source"], body["hr_load_counts"]) == ("intervals", False)
    assert body["intervals_hr_load"] == 81.0
    assert (body["ftp"], body["ftp_source"]) == (None, None)


def test_a_heart_rate_load_of_older_formulas_does_not_count(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # On the athlete's own heart rates, but from a time at each heart rate of
    # older formulas: `load_brought` does not bring it.
    ride = add(
        engine,
        athlete,
        type="Ride",
        measured_power=False,
        intervals_load=55,
        load=80.0,
        load_lthr=160.0,
        load_max_hr=190.0,
        load_rest_hr=50.0,
        load_hr_source="ours",
        model_version=MODEL_VERSION - 1,
        intervals_hr_load=81.0,
    )

    body = detail(api, ride)

    assert (body["load"], body["load_source"]) == (55, "intervals")
    assert (body["hr_load"], body["hr_source"], body["hr_load_counts"]) == (80.0, "ours", False)


@pytest.mark.parametrize(
    "values",
    [
        # A ride with power and its load from power.
        {
            "type": "VirtualRide",
            "measured_power": True,
            "normalized_watts": 200.0,
            "load": 64.0,
            "load_ftp": 250,
            "load_ftp_source": "intervals",
            "model_version": MODEL_VERSION,
        },
        # A run whose load of ours is from pace.
        {
            "sport": "run",
            "type": "Run",
            "load": 70.0,
            "load_pace": 320.0,
            "load_pace_source": "ours",
        },
        # An outdoor ride with no load of ours.
        {"type": "Ride", "measured_power": False},
    ],
    ids=["a ride with power", "a load from pace", "no load of ours"],
)
def test_with_no_heart_rate_load_of_ours_none_of_its_numbers_is_given(
    api: TestClient, engine: Engine, athlete: Athlete, values: dict[str, Any]
) -> None:
    activity = add(
        engine,
        athlete,
        intervals_load=55,
        intervals_hr_load=81.0,
        intervals_lthr=160.0,
        intervals_max_hr=190.0,
        intervals_resting_hr=50.0,
        **values,
    )

    body = detail(api, activity)

    for field in (
        "hr_load",
        "load_lthr",
        "load_max_hr",
        "load_rest_hr",
        "hr_source",
        "hr_load_counts",
        "intervals_hr_load",
    ):
        assert body[field] is None, field


def test_intervals_icus_pace_load_is_given_only_for_a_run_or_a_swim(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    # Stored on a ride, as the sync keeps whatever Intervals.icu sends; not given.
    ride = add(engine, athlete, intervals_load=64, intervals_pace_load=12.0)

    assert detail(api, ride)["intervals_pace_load"] is None


# --- copies of one workout --------------------------------------------------------------------


def test_the_one_that_counts_names_its_copy(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted = add(engine, athlete, at="09:05:12", name="Sweet spot on the trainer")
    copy = add(
        engine,
        athlete,
        at="09:04:40",
        type="Ride",
        name="Indoor Cycling",
        device_name="Garmin fenix 6",
        dedup_group_id=counted.id,
        is_canonical=False,
    )
    with Session(engine) as session, session.begin():
        session.get_one(Activity, counted.id).dedup_group_id = counted.id

    body = detail(api, counted)

    assert body["counts"] is True
    assert body["duplicate_group"] == str(counted.id)
    assert body["copies"] == [
        {
            "id": str(copy.id),
            "start_time": "2026-11-24T09:04:40Z",
            "type": "Ride",
            "name": "Indoor Cycling",
            "device": "Garmin fenix 6",
            "counts": False,
        }
    ]


def test_a_copy_set_aside_names_the_one_that_counts_first(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    group = uuid.uuid7()
    # Three recordings of one workout; the first to start is not the one that counts.
    other = add(engine, athlete, at="09:04:00", dedup_group_id=group, is_canonical=False)
    counted = add(engine, athlete, at="09:05:12", dedup_group_id=group)
    copy = add(engine, athlete, at="09:04:40", dedup_group_id=group, is_canonical=False)

    body = detail(api, copy)

    assert body["counts"] is False
    assert [(one["id"], one["counts"]) for one in body["copies"]] == [
        (str(counted.id), True),
        (str(other.id), False),
    ]


def test_a_copy_gone_from_intervals_icu_is_not_named(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    group = uuid.uuid7()
    counted = add(engine, athlete, dedup_group_id=group)
    add(engine, athlete, at="09:04:40", dedup_group_id=group, is_canonical=False, deleted_at=NOW)

    assert detail(api, counted)["copies"] == []


# --- the athlete's own word on copies (spec 7.3) ---------------------------------------------


def a_pair(engine: Engine, athlete: Athlete) -> tuple[Activity, Activity]:
    """A trainer ride and the watch's recording of it, marked the way the rules mark them."""
    counted = add(
        engine,
        athlete,
        at="09:05:12",
        name="Sweet spot on the trainer",
        moving_seconds=3600,
        elapsed_seconds=3725,
        indoor=True,
        measured_power=True,
        average_heartrate=141,
        intervals_load=64,
        load=61.5,
        model_version=MODEL_VERSION,
    )
    copy = add(
        engine,
        athlete,
        at="09:05:40",
        type="Ride",
        name="Indoor Cycling",
        moving_seconds=3590,
        elapsed_seconds=3790,
        average_heartrate=139,
        intervals_load=58,
    )
    with Session(engine) as session, session.begin():
        mark_duplicates(session, athlete.id)
    return counted, copy


def say(api: TestClient, activity: Activity, choice: str) -> dict[str, Any]:
    response = api.post(f"/api/v1/activities/{activity.id}/dedup", json={"choice": choice})
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def load_of_the_day(engine: Engine) -> float | None:
    """What the stored daily series holds for DAY, all sports together."""
    with Session(engine) as session:
        return session.scalar(
            select(DailyLoad.load).where(DailyLoad.local_date == DAY, DailyLoad.sport == "all")
        )


def test_the_rules_set_the_watchs_recording_aside(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted, copy = a_pair(engine, athlete)

    assert detail(api, counted)["counts"] is True
    assert detail(api, copy)["counts"] is False
    assert detail(api, copy)["choice"] is None


def test_a_choice_needs_a_login(anonymous: TestClient, engine: Engine, athlete: Athlete) -> None:
    _, copy = a_pair(engine, athlete)

    response = anonymous.post(f"/api/v1/activities/{copy.id}/dedup", json={"choice": "counts"})

    assert response.status_code == 401


def test_a_choice_about_an_activity_nobody_stored_is_not_found(
    api: TestClient, athlete: Athlete
) -> None:
    response = api.post(f"/api/v1/activities/{uuid.uuid7()}/dedup", json={"choice": "counts"})

    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_a_choice_about_an_activity_gone_from_intervals_icu_is_not_found(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    gone = add(engine, athlete, deleted_at=NOW)

    response = api.post(f"/api/v1/activities/{gone.id}/dedup", json={"choice": "alone"})

    assert response.status_code == 404
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(DedupChoice)) == 0


@pytest.mark.parametrize("body", [{}, {"choice": "both"}, {"choice": None}])
def test_a_choice_is_one_of_the_three_there_are(
    api: TestClient, engine: Engine, athlete: Athlete, body: dict[str, Any]
) -> None:
    _, copy = a_pair(engine, athlete)

    assert api.post(f"/api/v1/activities/{copy.id}/dedup", json=body).status_code == 422


def test_the_recording_chosen_to_count_counts_and_the_other_is_set_aside(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted, copy = a_pair(engine, athlete)

    answer = say(api, copy, "counts")

    assert (answer["id"], answer["counts"], answer["choice"]) == (str(copy.id), True, "counts")
    assert [(one["id"], one["counts"]) for one in answer["copies"]] == [(str(counted.id), False)]
    assert detail(api, counted)["counts"] is False
    assert detail(api, copy) == answer


def test_a_recording_called_no_copy_counts_beside_the_other(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted, copy = a_pair(engine, athlete)

    answer = say(api, copy, "alone")

    assert (answer["counts"], answer["choice"]) == (True, "alone")
    assert (answer["duplicate_group"], answer["copies"]) == (None, [])
    other = detail(api, counted)
    assert (other["counts"], other["duplicate_group"], other["copies"]) == (True, None, [])


def test_taking_a_choice_back_lets_the_rules_decide_again(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted, copy = a_pair(engine, athlete)
    say(api, copy, "counts")

    answer = say(api, copy, "rules")

    assert (answer["counts"], answer["choice"]) == (False, None)
    assert detail(api, counted)["counts"] is True
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(DedupChoice)) == 0


def test_taking_back_what_was_never_said_changes_nothing(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted, copy = a_pair(engine, athlete)

    answer = say(api, copy, "rules")

    assert (answer["counts"], answer["choice"]) == (False, None)
    assert detail(api, counted)["counts"] is True


def test_saying_the_same_thing_twice_is_safe(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    _, copy = a_pair(engine, athlete)

    first = say(api, copy, "counts")
    second = say(api, copy, "counts")

    assert second == first
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(DedupChoice)) == 1


def test_a_choice_can_be_changed(api: TestClient, engine: Engine, athlete: Athlete) -> None:
    counted, copy = a_pair(engine, athlete)
    say(api, copy, "counts")

    answer = say(api, copy, "alone")

    assert (answer["counts"], answer["choice"], answer["copies"]) == (True, "alone", [])
    assert detail(api, counted)["counts"] is True


def test_between_two_recordings_chosen_to_count_the_one_chosen_last_does(
    anonymous: TestClient, api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted, copy = a_pair(engine, athlete)
    say(api, copy, "counts")
    # An hour later the athlete thinks again.
    anonymous.app.state.clock = lambda: NOW.replace(hour=16)  # type: ignore[attr-defined]

    answer = say(api, counted, "counts")

    assert (answer["counts"], answer["choice"]) == (True, "counts")
    assert detail(api, copy)["counts"] is False
    # What was said about the other recording is still there, and no longer the last word.
    assert detail(api, copy)["choice"] == "counts"


def test_the_daily_series_follows_a_choice_at_once(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    _, copy = a_pair(engine, athlete)
    assert load_of_the_day(engine) is None

    say(api, copy, "counts")
    # The watch's recording has Intervals.icu's load only.
    assert load_of_the_day(engine) == 58.0

    say(api, copy, "alone")
    assert load_of_the_day(engine) == 61.5 + 58.0

    say(api, copy, "rules")
    assert load_of_the_day(engine) == 61.5


def test_no_choice_is_taken_while_a_sync_runs(
    api: TestClient, engine: Engine, athlete: Athlete
) -> None:
    counted, copy = a_pair(engine, athlete)

    with engine.connect() as other, other.begin():
        wait_for_lock(other, "intervals-sync", whose(engine))
        response = api.post(f"/api/v1/activities/{copy.id}/dedup", json={"choice": "counts"})

    assert response.status_code == 409
    assert response.json() == {"detail": "A sync is already running"}
    assert detail(api, counted)["counts"] is True
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(DedupChoice)) == 0
