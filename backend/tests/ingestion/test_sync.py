"""Reconciliation: Intervals.icu into the database (spec 7.2)."""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, select, text, update
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION
from app.db.locks import wait_for_lock
from app.db.models import Activity, Athlete, DedupChoice, SyncState, WellnessDay
from app.ingestion.garmin_days import Filled, GarminDay, fill_days
from app.ingestion.intervals import IntervalsClient, IntervalsUnavailable
from app.ingestion.sync import (
    SyncAlreadyRunning,
    SyncResult,
    TooManyDeletions,
    reconcile,
    run_backfill,
    run_sync,
)
from tests.accounts import whose
from tests.conftest import alembic_config
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals
from tests.ingestion.uploads import add_upload

pytestmark = pytest.mark.db

# Noon on 22 November in São Paulo.
NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)
RIDES = [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE]
DAYS = [payloads.WELLNESS_DAY, payloads.WELLNESS_EMPTY_DAY]


def serve(
    server: FakeIntervals,
    activities: list[dict[str, Any]],
    wellness: list[dict[str, Any]],
    athlete: dict[str, Any] = payloads.ATHLETE,
) -> None:
    """Queue the three replies one sync asks for."""
    server.reply(athlete)
    server.reply(activities)
    server.reply(wellness)


def sync(engine: Engine, client: IntervalsClient, now: datetime = NOW) -> SyncResult:
    with Session(engine) as session, session.begin():
        return reconcile(session, client, whose(session), now=now)


def activity(engine: Engine, intervals_id: str) -> Activity:
    with Session(engine) as session:
        return session.scalars(select(Activity).where(Activity.intervals_id == intervals_id)).one()


# --- first sync -----------------------------------------------------------------------


def test_first_sync_creates_the_athlete_from_the_profile(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])

    sync(engine, client)

    with Session(engine) as session:
        athlete = session.scalars(select(Athlete)).one()
    assert athlete.name == "Test Athlete"
    assert athlete.timezone == "America/Sao_Paulo"
    assert athlete.intervals_athlete_id == "i0001"


def test_first_sync_stores_activities(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)

    result = sync(engine, client)

    assert result.activities_created == 2
    ride = activity(engine, "i100001")
    assert ride.sport == "bike"
    assert ride.type == "VirtualRide"
    assert ride.name == "Morning trainer ride"
    assert ride.start_time == datetime(2026, 11, 21, 10, 5, 12, tzinfo=UTC)
    assert ride.local_date == date(2026, 11, 21)
    assert ride.moving_seconds == 3600
    assert ride.elapsed_seconds == 3725
    assert ride.distance_m == 31250.5
    assert ride.average_watts == 182
    assert ride.intervals_weighted_watts == 195
    assert ride.average_heartrate == 141
    assert ride.intervals_load == 62
    assert ride.indoor is True
    assert ride.measured_power is True
    assert ride.source == "ZWIFT"
    assert ride.device_name == "Zwift"
    assert ride.external_id == "zwift-123456"
    assert ride.raw == payloads.TRAINER_RIDE
    assert ride.deleted_at is None

    outdoor = activity(engine, "i100002")
    assert outdoor.average_watts is None
    assert outdoor.indoor is False
    assert outdoor.measured_power is False


def test_the_ftp_intervals_used_for_a_ride_is_stored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])

    sync(engine, client)

    assert activity(engine, "i100001").intervals_ftp == 250
    assert activity(engine, "i100002").intervals_ftp is None  # the payload has none


def test_the_threshold_pace_and_pace_load_intervals_used_are_stored_as_sent(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.POOL_SWIM, payloads.EASY_RUN, payloads.TRAINER_RIDE], [])

    sync(engine, client)

    swim, run, ride = (activity(engine, one) for one in ("i100004", "i100005", "i100001"))
    assert (swim.intervals_threshold_pace, swim.intervals_pace_load) == (1.0869565217391304, 38.7)
    assert (run.intervals_threshold_pace, run.intervals_pace_load) == (4.0, 47.0)
    assert (ride.intervals_threshold_pace, ride.intervals_pace_load) == (None, None)


@pytest.mark.parametrize(
    "sent",
    [
        pytest.param({"threshold_pace": None, "pace_load": None}, id="null"),
        pytest.param({"threshold_pace": "1.2", "pace_load": "38"}, id="text"),
        pytest.param({"threshold_pace": True, "pace_load": False}, id="true or false"),
        pytest.param({"threshold_pace": [1.2], "pace_load": {"x": 1}}, id="a list or an object"),
    ],
)
def test_a_threshold_pace_or_pace_load_that_is_no_json_number_is_not_kept(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, sent: dict[str, Any]
) -> None:
    # As migration 0018 reads the stored payload: a JSON number or nothing.
    serve(server, [{**payloads.POOL_SWIM, **sent}], [])

    sync(engine, client)

    swim = activity(engine, "i100004")
    assert (swim.intervals_threshold_pace, swim.intervals_pace_load) == (None, None)


@pytest.mark.fresh_schema
def test_what_the_sync_stores_is_what_migration_0018_fills_from_the_same_payload(
    migrated_database: str, engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    sent = [
        payloads.POOL_SWIM,
        payloads.EASY_RUN,
        payloads.TRAINER_RIDE,
        {**payloads.OUTDOOR_RIDE, "threshold_pace": "n/a", "pace_load": None},
        # A speed with every digit a double holds, and a load with a long tail.
        {
            **payloads.POOL_SWIM,
            "id": "i100006",
            "threshold_pace": 0.1 + 0.2,
            "pace_load": 1 / 3,
        },
    ]
    serve(server, sent, [])
    sync(engine, client)
    read = text("select intervals_id, intervals_threshold_pace, intervals_pace_load from activity")
    with engine.connect() as connection:
        synced = set(connection.execute(read).all())

    # The stored rows as they were before the columns existed, filled again by the upgrade.
    command.downgrade(alembic_config(migrated_database), "0017")
    command.upgrade(alembic_config(migrated_database), "head")
    with engine.connect() as connection:
        filled = set(connection.execute(read).all())

    assert filled == synced
    assert ("i100006", 0.1 + 0.2, 1 / 3) in filled
    # And the first sync after the upgrade writes nothing.
    serve(server, sent, [])
    assert sync(engine, client, now=NOW.replace(hour=18)) == SyncResult(activities_unchanged=5)


# Made-up heart-rate figures as Intervals.icu records them on an activity.
HEART_RATE_FIGURES: dict[str, Any] = {
    "hr_load": 91.2,
    "lthr": 161,
    "athlete_max_hr": 188,
    "icu_resting_hr": 48,
}


def heart_rate_figures(row: Activity) -> tuple[float | None, ...]:
    return (
        row.intervals_hr_load,
        row.intervals_lthr,
        row.intervals_max_hr,
        row.intervals_resting_hr,
    )


def test_intervals_icus_heart_rate_load_and_heart_rates_are_stored_as_sent(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(
        server,
        [{**payloads.OUTDOOR_RIDE, **HEART_RATE_FIGURES}, payloads.TRAINER_RIDE],
        [],
    )

    sync(engine, client)

    assert heart_rate_figures(activity(engine, "i100002")) == (91.2, 161.0, 188.0, 48.0)
    assert heart_rate_figures(activity(engine, "i100001")) == (None, None, None, None)


@pytest.mark.parametrize(
    "sent",
    [
        pytest.param(dict.fromkeys(HEART_RATE_FIGURES), id="null"),
        pytest.param(
            {"hr_load": "91", "lthr": "161", "athlete_max_hr": "188", "icu_resting_hr": "48"},
            id="text",
        ),
        pytest.param(
            {"hr_load": True, "lthr": False, "athlete_max_hr": True, "icu_resting_hr": False},
            id="true or false",
        ),
        pytest.param(
            {"hr_load": [91], "lthr": {"x": 1}, "athlete_max_hr": [188], "icu_resting_hr": {}},
            id="a list or an object",
        ),
    ],
)
def test_a_heart_rate_figure_that_is_no_json_number_is_not_kept(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, sent: dict[str, Any]
) -> None:
    # As migration 0020 reads the stored payload: a JSON number or nothing.
    serve(server, [{**payloads.OUTDOOR_RIDE, **sent}], [])

    sync(engine, client)

    assert heart_rate_figures(activity(engine, "i100002")) == (None, None, None, None)


@pytest.mark.fresh_schema
def test_what_the_sync_stores_is_what_migration_0020_fills_from_the_same_payload(
    migrated_database: str, engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    sent = [
        {**payloads.OUTDOOR_RIDE, **HEART_RATE_FIGURES},
        {**payloads.POOL_SWIM, "hr_load": 1 / 3, "lthr": 150.5, "athlete_max_hr": 180},
        {**payloads.EASY_RUN, "hr_load": "n/a", "lthr": None, "icu_resting_hr": 0.1 + 0.2},
        payloads.TRAINER_RIDE,
    ]
    serve(server, sent, [])
    sync(engine, client)
    read = text(
        "select intervals_id, intervals_hr_load, intervals_lthr, intervals_max_hr, "
        "intervals_resting_hr from activity"
    )
    with engine.connect() as connection:
        synced = set(connection.execute(read).all())

    # The stored rows as they were before the columns existed, filled again by the upgrade.
    command.downgrade(alembic_config(migrated_database), "0019")
    command.upgrade(alembic_config(migrated_database), "head")
    with engine.connect() as connection:
        filled = set(connection.execute(read).all())

    assert filled == synced
    assert ("i100004", 1 / 3, 150.5, 180.0, None) in filled
    assert ("i100005", None, None, None, 0.1 + 0.2) in filled
    # And the first sync after the upgrade writes nothing.
    serve(server, sent, [])
    assert sync(engine, client, now=NOW.replace(hour=18)) == SyncResult(activities_unchanged=4)


def test_intervals_icus_grade_adjusted_pace_is_stored_as_sent(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Made up; its unit is not known (spec 7.1), so it is kept as it comes.
    serve(server, [{**payloads.EASY_RUN, "gap": 3.1234}, payloads.TRAINER_RIDE], [])

    sync(engine, client)

    assert activity(engine, "i100005").intervals_gap == 3.1234
    assert activity(engine, "i100001").intervals_gap is None


@pytest.mark.parametrize(
    "gap",
    [
        pytest.param(None, id="null"),
        pytest.param("3.1", id="text"),
        pytest.param(True, id="true or false"),
        pytest.param([3.1], id="a list"),
    ],
)
def test_a_grade_adjusted_pace_that_is_no_json_number_is_not_kept(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, gap: object
) -> None:
    # As migration 0037 reads the stored payload: a JSON number or nothing.
    serve(server, [{**payloads.EASY_RUN, "gap": gap}], [])

    sync(engine, client)

    assert activity(engine, "i100005").intervals_gap is None


def test_a_changed_grade_adjusted_pace_is_written_and_the_same_one_is_not(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    run = {**payloads.EASY_RUN, "gap": 3.1}
    serve(server, [run], [])
    sync(engine, client)

    serve(server, [run], [])
    assert sync(engine, client, now=NOW.replace(hour=16)) == SyncResult(activities_unchanged=1)

    serve(server, [{**run, "gap": 3.2}], [])
    assert sync(engine, client, now=NOW.replace(hour=17)) == SyncResult(activities_updated=1)
    assert activity(engine, "i100005").intervals_gap == 3.2


@pytest.mark.fresh_schema
def test_what_the_sync_stores_is_what_migration_0037_fills_from_the_same_payload(
    migrated_database: str, engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    sent = [
        {**payloads.EASY_RUN, "gap": 0.1 + 0.2},
        {**payloads.POOL_SWIM, "gap": "n/a"},
        {**payloads.OUTDOOR_RIDE, "gap": 4},
        payloads.TRAINER_RIDE,
    ]
    serve(server, sent, [])
    sync(engine, client)
    read = text("select intervals_id, intervals_gap from activity")
    with engine.connect() as connection:
        synced = set(connection.execute(read).all())

    # The stored rows as they were before the column existed, filled again by the upgrade.
    command.downgrade(alembic_config(migrated_database), "0036")
    command.upgrade(alembic_config(migrated_database), "head")
    with engine.connect() as connection:
        filled = set(connection.execute(read).all())

    assert filled == synced
    assert filled == {
        ("i100005", 0.1 + 0.2),
        ("i100004", None),
        ("i100002", 4.0),
        ("i100001", None),
    }
    # And the first sync after the upgrade writes nothing.
    serve(server, sent, [])
    assert sync(engine, client, now=NOW.replace(hour=18)) == SyncResult(activities_unchanged=4)


# The device's temperature, the weather's and the mean altitude, made up.
CONDITIONS = {"average_temp": 21.734, "average_weather_temp": 19.25, "average_altitude": 812.375}


def conditions(row: Activity) -> tuple[float | None, float | None, float | None]:
    return row.average_temp, row.average_weather_temp, row.average_altitude


def test_the_temperatures_and_the_mean_altitude_are_stored_as_sent(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [{**payloads.EASY_RUN, **CONDITIONS}, payloads.TRAINER_RIDE], [])

    sync(engine, client)

    assert conditions(activity(engine, "i100005")) == (21.734, 19.25, 812.375)
    assert conditions(activity(engine, "i100001")) == (None, None, None)


@pytest.mark.parametrize("field", list(CONDITIONS))
@pytest.mark.parametrize(
    "value",
    [
        pytest.param(None, id="null"),
        pytest.param("21.7", id="text"),
        pytest.param(True, id="true or false"),
        pytest.param([21.7], id="a list"),
    ],
)
def test_a_temperature_or_an_altitude_that_is_no_json_number_is_not_kept(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, field: str, value: object
) -> None:
    # As migration 0048 reads the stored payload: a JSON number or nothing.
    serve(server, [{**payloads.EASY_RUN, **CONDITIONS, field: value}], [])

    sync(engine, client)

    kept = dict(zip(CONDITIONS, conditions(activity(engine, "i100005")), strict=True))
    assert kept == {**CONDITIONS, field: None}


@pytest.mark.parametrize("field", list(CONDITIONS))
def test_a_changed_temperature_or_altitude_is_written_and_makes_nothing_due_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, field: str
) -> None:
    # A swim, whose laps would be read again after a change of its recording.
    swim = {**payloads.POOL_SWIM, **CONDITIONS}
    serve(server, [swim], [])
    sync(engine, client)
    with Session(engine) as session, session.begin():
        row = session.scalars(select(Activity)).one()
        row.streams_fetched_at = row.laps_fetched_at = NOW
        row.model_version = MODEL_VERSION

    serve(server, [swim], [])
    assert sync(engine, client, now=NOW.replace(hour=16)) == SyncResult(activities_unchanged=1)

    changed = {**CONDITIONS, field: 5.5}
    serve(server, [{**swim, **changed}], [])
    assert sync(engine, client, now=NOW.replace(hour=17)) == SyncResult(activities_updated=1)
    stored = activity(engine, "i100004")
    assert dict(zip(CONDITIONS, conditions(stored), strict=True)) == changed
    assert stored.model_version == MODEL_VERSION
    assert stored.streams_fetched_at is not None
    assert stored.laps_fetched_at is not None


@pytest.mark.fresh_schema
def test_what_the_sync_stores_is_what_migration_0048_fills_from_the_same_payload(
    migrated_database: str, engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    sent = [
        {**payloads.EASY_RUN, **CONDITIONS, "average_temp": 0.1 + 0.2},
        {**payloads.POOL_SWIM, "average_temp": "n/a", "average_altitude": None},
        {**payloads.OUTDOOR_RIDE, "average_temp": 24, "average_altitude": -3},
        payloads.TRAINER_RIDE,
    ]
    serve(server, sent, [])
    sync(engine, client)
    read = text(
        "select intervals_id, average_temp, average_weather_temp, average_altitude from activity"
    )
    with engine.connect() as connection:
        synced = set(connection.execute(read).all())

    # The stored rows as they were before the columns existed, filled again by the upgrade.
    command.downgrade(alembic_config(migrated_database), "0047")
    command.upgrade(alembic_config(migrated_database), "head")
    with engine.connect() as connection:
        filled = set(connection.execute(read).all())

    assert filled == synced
    assert filled == {
        ("i100005", 0.1 + 0.2, 19.25, 812.375),
        ("i100004", None, None, None),
        ("i100002", 24.0, None, -3.0),
        ("i100001", None, None, None),
    }
    # And the first sync after the upgrade writes nothing.
    serve(server, sent, [])
    assert sync(engine, client, now=NOW.replace(hour=18)) == SyncResult(activities_unchanged=4)


def test_a_changed_heart_rate_load_is_written(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    ride = {**payloads.OUTDOOR_RIDE, **HEART_RATE_FIGURES}
    serve(server, [ride], [])
    sync(engine, client)

    changed = {**ride, "hr_load": 95.0}
    serve(server, [changed], [])
    result = sync(engine, client, now=NOW.replace(hour=18))

    assert result == SyncResult(activities_updated=1)
    stored = activity(engine, "i100002")
    assert heart_rate_figures(stored) == (95.0, 161.0, 188.0, 48.0)
    assert stored.raw == changed


def test_every_activity_belongs_to_the_athlete(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)

    sync(engine, client)

    with Session(engine) as session:
        athlete = session.scalars(select(Athlete)).one()
        assert {a.athlete_id for a in session.scalars(select(Activity))} == {athlete.id}
        assert {d.athlete_id for d in session.scalars(select(WellnessDay))} == {athlete.id}


def test_first_sync_stores_wellness_days(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)

    result = sync(engine, client)

    assert result.wellness_created == 2
    with Session(engine) as session:
        full, empty = session.scalars(select(WellnessDay).order_by(WellnessDay.local_date)).all()
    assert full.local_date == date(2026, 11, 21)
    assert (full.resting_hr, full.hrv, full.sleep_seconds, full.sleep_score) == (
        47,
        68.5,
        27000,
        81.0,
    )
    # Intervals.icu's own figures, kept for the stage 1 data check (spec 8.8).
    assert (full.intervals_fitness, full.intervals_fatigue) == (55.2, 61.7)
    assert empty.local_date == date(2026, 11, 22)
    assert empty.resting_hr is None


def test_sync_asks_for_the_last_14_days_on_the_athletes_calendar(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])

    # 01:30 UTC on the 23rd is still 22:30 on the 22nd in São Paulo.
    sync(engine, client, now=datetime(2026, 11, 23, 1, 30, tzinfo=UTC))

    _, activities, wellness = server.requests
    assert dict(activities.url.params) == {"oldest": "2026-11-08", "newest": "2026-11-22"}
    assert dict(wellness.url.params) == {"oldest": "2026-11-08", "newest": "2026-11-22"}


# --- running it again -------------------------------------------------------------------


def test_second_sync_of_the_same_data_changes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)
    sync(engine, client)
    with Session(engine) as session:
        before = {
            "activity": [(a.id, a.updated_at) for a in session.scalars(select(Activity))],
            "wellness": [(d.id, d.updated_at) for d in session.scalars(select(WellnessDay))],
        }

    serve(server, RIDES, DAYS)
    result = sync(engine, client, now=NOW.replace(hour=18))

    assert result == SyncResult(activities_unchanged=2, wellness_unchanged=2)
    with Session(engine) as session:
        after = {
            "activity": [(a.id, a.updated_at) for a in session.scalars(select(Activity))],
            "wellness": [(d.id, d.updated_at) for d in session.scalars(select(WellnessDay))],
        }
    assert sorted(after["activity"]) == sorted(before["activity"])
    assert sorted(after["wellness"]) == sorted(before["wellness"])


def test_figures_intervals_keeps_recomputing_do_not_count_as_a_change(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Seen on real data: icu_ctl, icu_atl and the like differ between two fetches.
    serve(server, [{**payloads.TRAINER_RIDE, "icu_ctl": 50.1, "icu_atl": 60.2}], [])
    sync(engine, client)

    serve(server, [{**payloads.TRAINER_RIDE, "icu_ctl": 50.4, "icu_atl": 59.8}], [])
    result = sync(engine, client)

    assert result == SyncResult(activities_unchanged=1)


def test_changed_activity_is_updated_in_place(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)
    original = activity(engine, "i100001")

    renamed = {**payloads.TRAINER_RIDE, "name": "Sweet spot", "icu_training_load": 70}
    serve(server, [payloads.OUTDOOR_RIDE, renamed], [])
    result = sync(engine, client)

    assert result == SyncResult(activities_updated=1, activities_unchanged=1)
    updated = activity(engine, "i100001")
    assert updated.id == original.id
    assert (updated.name, updated.intervals_load) == ("Sweet spot", 70)
    assert updated.raw == renamed
    assert updated.updated_at > original.updated_at


def test_changed_wellness_day_is_updated(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], DAYS)
    sync(engine, client)

    # The watch synced late: yesterday's record now has its sleep.
    serve(server, [], [payloads.WELLNESS_DAY, {**payloads.WELLNESS_EMPTY_DAY, "sleepSecs": 25200}])
    result = sync(engine, client)

    assert result == SyncResult(wellness_updated=1, wellness_unchanged=1)
    with Session(engine) as session:
        day = session.scalars(
            select(WellnessDay).where(WellnessDay.local_date == date(2026, 11, 22))
        ).one()
    assert day.sleep_seconds == 25200


# A day whose values Intervals.icu no longer passes on: its own two figures are all that is left.
EMPTIED_DAY = {"id": "2026-11-21", "ctl": 55.2, "atl": 61.7}


def the_day(engine: Engine) -> WellnessDay:
    with Session(engine) as session:
        return session.scalars(select(WellnessDay)).one()


def test_a_wellness_value_that_comes_back_empty_is_kept(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [payloads.WELLNESS_DAY])
    sync(engine, client)
    before = the_day(engine).updated_at

    serve(server, [], [EMPTIED_DAY])
    result = sync(engine, client)

    assert result == SyncResult(wellness_unchanged=1)
    day = the_day(engine)
    assert (day.resting_hr, day.hrv, day.sleep_seconds, day.sleep_score) == (47, 68.5, 27000, 81.0)
    assert day.updated_at == before


def test_a_wellness_value_that_changes_is_still_updated(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [payloads.WELLNESS_DAY])
    sync(engine, client)

    serve(server, [], [{**payloads.WELLNESS_DAY, "restingHR": 49, "hrv": None}])
    result = sync(engine, client)

    assert result == SyncResult(wellness_updated=1)
    assert (the_day(engine).resting_hr, the_day(engine).hrv) == (49, 68.5)


def test_a_wellness_value_of_zero_is_a_value(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [payloads.WELLNESS_DAY])
    sync(engine, client)

    serve(server, [], [{**payloads.WELLNESS_DAY, "sleepSecs": 0, "sleepScore": 0}])
    result = sync(engine, client)

    assert result == SyncResult(wellness_updated=1)
    assert (the_day(engine).sleep_seconds, the_day(engine).sleep_score) == (0, 0)


def test_a_night_that_arrives_after_the_heart_rate_is_added_to_its_day(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # The day is stored first with its sleep empty, as it came.
    serve(server, [], [{**payloads.WELLNESS_DAY, "sleepSecs": None, "sleepScore": None}])
    assert sync(engine, client) == SyncResult(wellness_created=1)
    assert (the_day(engine).resting_hr, the_day(engine).sleep_seconds) == (47, None)

    serve(server, [], [payloads.WELLNESS_DAY])
    result = sync(engine, client)

    assert result == SyncResult(wellness_updated=1)
    assert (the_day(engine).sleep_seconds, the_day(engine).sleep_score) == (27000, 81.0)


def test_the_fitness_intervals_works_out_itself_is_followed_even_when_empty(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [payloads.WELLNESS_DAY])
    sync(engine, client)

    serve(server, [], [{**payloads.WELLNESS_DAY, "ctl": None, "atl": 60.1}])
    result = sync(engine, client)

    assert result == SyncResult(wellness_updated=1)
    assert (the_day(engine).intervals_fitness, the_day(engine).intervals_fatigue) == (None, 60.1)


# --- days Garmin filled ---------------------------------------------------------------


def fill(engine: Engine, **values: Any) -> Filled:
    """Garmin's word on the day of `EMPTIED_DAY`, stored as a fetch of Garmin's stores it."""
    empty = GarminDay(date(2026, 11, 21), None, None, None, None)
    with Session(engine) as session, session.begin():
        athlete = session.scalars(select(Athlete)).one()
        return fill_days(session, athlete, [replace(empty, **values)], now=NOW)


def test_intervals_takes_a_day_back(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [EMPTIED_DAY])
    sync(engine, client)
    fill(engine, resting_hr=52, hrv=44, sleep_seconds=25000, sleep_score=70)

    serve(server, [], [{**EMPTIED_DAY, "restingHR": 49, "sleepSecs": 26000}])
    assert sync(engine, client) == SyncResult(wellness_updated=1)

    day = the_day(engine)
    assert (day.resting_hr, day.hrv, day.sleep_seconds, day.sleep_score) == (49, 44, 26000, 70)
    assert day.from_garmin == ["hrv", "sleep_score"]
    # What Intervals.icu gave is its own from then on; the rest is still Garmin's to correct.
    assert fill(engine, resting_hr=53, sleep_seconds=1000) == Filled(0, resting_changed=False)
    assert (the_day(engine).resting_hr, the_day(engine).sleep_seconds) == (49, 26000)


def test_the_same_value_from_intervals_clears_the_mark(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [EMPTIED_DAY])
    sync(engine, client)
    fill(engine, resting_hr=52)

    serve(server, [], [{**EMPTIED_DAY, "restingHR": 52}])
    assert sync(engine, client) == SyncResult(wellness_updated=1)
    assert (the_day(engine).resting_hr, the_day(engine).from_garmin) == (52, [])

    assert fill(engine, resting_hr=53) == Filled(0, resting_changed=False)
    before = the_day(engine).updated_at
    serve(server, [], [{**EMPTIED_DAY, "restingHR": 52}])
    assert sync(engine, client) == SyncResult(wellness_unchanged=1)
    assert (the_day(engine).resting_hr, the_day(engine).updated_at) == (52, before)


def test_a_zero_from_intervals_takes_the_value_back_too(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [EMPTIED_DAY])
    sync(engine, client)
    fill(engine, sleep_seconds=25000)

    serve(server, [], [{**EMPTIED_DAY, "sleepSecs": 0}])
    sync(engine, client)

    assert (the_day(engine).sleep_seconds, the_day(engine).from_garmin) == (0, [])


def test_an_empty_reply_keeps_what_garmin_filled_and_its_mark(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [EMPTIED_DAY])
    sync(engine, client)
    fill(engine, resting_hr=52, hrv=44)
    before = the_day(engine).updated_at

    serve(server, [], [EMPTIED_DAY])
    assert sync(engine, client) == SyncResult(wellness_unchanged=1)

    day = the_day(engine)
    assert (day.resting_hr, day.hrv, day.from_garmin) == (52, 44, ["hrv", "resting_hr"])
    assert day.updated_at == before


def test_athlete_profile_changes_are_followed(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    sync(engine, client)

    serve(server, [], [], athlete={**payloads.ATHLETE, "timezone": "Europe/Lisbon"})
    sync(engine, client)

    with Session(engine) as session:
        athlete = session.scalars(select(Athlete)).one()
    assert athlete.timezone == "Europe/Lisbon"


def test_the_first_sync_makes_an_athlete_who_practices_the_bike_alone(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Decided by the athlete on 2026-12-05, step 1 of stage 3.
    serve(server, [], [])

    sync(engine, client)

    with Session(engine) as session:
        assert session.scalars(select(Athlete)).one().sports == ["bike"]


def test_a_sync_copies_the_time_zone_and_leaves_the_sports_practiced(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    sync(engine, client)
    with Session(engine) as session, session.begin():
        session.execute(update(Athlete).values(sports=["bike", "run"]))

    serve(server, [], [], athlete={**payloads.ATHLETE, "timezone": "Europe/Lisbon"})
    sync(engine, client)

    with Session(engine) as session:
        athlete = session.scalars(select(Athlete)).one()
    assert (athlete.timezone, athlete.sports) == ("Europe/Lisbon", ["bike", "run"])


# --- activities that disappear ------------------------------------------------------------


def test_activity_gone_from_intervals_is_marked_deleted_not_removed(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)

    serve(server, [payloads.OUTDOOR_RIDE], [])
    result = sync(engine, client)

    assert result == SyncResult(activities_deleted=1, activities_unchanged=1)
    assert activity(engine, "i100001").deleted_at == NOW
    assert activity(engine, "i100002").deleted_at is None


def test_deleted_activity_is_not_counted_again_on_the_next_sync(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)
    serve(server, [payloads.OUTDOOR_RIDE], [])
    sync(engine, client)

    serve(server, [payloads.OUTDOOR_RIDE], [])
    result = sync(engine, client)

    assert result == SyncResult(activities_unchanged=1)


def test_activity_that_comes_back_is_restored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)
    serve(server, [payloads.OUTDOOR_RIDE], [])
    sync(engine, client)

    serve(server, RIDES, [])
    result = sync(engine, client)

    assert result == SyncResult(activities_updated=1, activities_unchanged=1)
    assert activity(engine, "i100001").deleted_at is None


def test_activity_older_than_the_window_is_never_marked_deleted(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # The sync only asked about the last 14 days. Silence about an older
    # activity says nothing about whether it still exists.
    old_ride = {
        **payloads.TRAINER_RIDE,
        "id": "i90000",
        "start_date_local": "2026-10-01T07:00:00",
        "start_date": "2026-10-01T10:00:00Z",
    }
    serve(server, [old_ride], [])
    sync(engine, client, now=datetime(2026, 10, 2, 15, 0, tzinfo=UTC))

    serve(server, [], [])
    result = sync(engine, client)

    assert result == SyncResult()
    assert activity(engine, "i90000").deleted_at is None


# --- what real data is like ---------------------------------------------------------------


def test_strava_stubs_are_counted_but_not_stored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.STRAVA_STUB, payloads.TRAINER_RIDE], [])

    result = sync(engine, client)

    assert result == SyncResult(activities_created=1, stubs_skipped=1)
    with Session(engine) as session:
        assert [a.intervals_id for a in session.scalars(select(Activity))] == ["i100001"]


def test_stray_control_characters_are_removed_from_text(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    dirty = {**payloads.TRAINER_RIDE, "device_name": "ZWIFT \x1b\x19", "name": "Morning\x00 ride"}
    serve(server, [dirty], [])

    sync(engine, client)

    ride = activity(engine, "i100001")
    assert ride.device_name == "ZWIFT"
    assert ride.name == "Morning ride"
    # PostgreSQL cannot store a NUL, in text or in JSON.
    assert ride.raw["name"] == "Morning ride"
    assert ride.raw["device_name"] == "ZWIFT \x1b\x19"


def test_sports_are_recorded_per_activity(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    swim = {**payloads.OUTDOOR_RIDE, "id": "i3", "type": "Swim", "source": "GARMIN_CONNECT"}
    pilates = {**payloads.OUTDOOR_RIDE, "id": "i4", "type": "Pilates", "distance": 0}
    serve(server, [swim, pilates, payloads.TRAINER_RIDE], [])

    sync(engine, client)

    with Session(engine) as session:
        sports = dict(session.execute(select(Activity.intervals_id, Activity.sport)).all())
    assert sports == {"i3": "swim", "i4": "other", "i100001": "bike"}


# --- failures -----------------------------------------------------------------------------


def test_failed_fetch_leaves_the_database_as_it_was(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)
    sync(engine, client)

    server.reply(payloads.ATHLETE)
    server.reply([{**payloads.TRAINER_RIDE, "name": "Changed"}])
    server.reply(status=503, text="down")  # wellness fails after activities were read
    with pytest.raises(IntervalsUnavailable):
        sync(engine, client)

    assert activity(engine, "i100001").name == "Morning trainer ride"


# --- run_sync: one at a time, and remembered -------------------------------------------------


def test_run_sync_records_when_it_ran_and_what_it_did(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)

    result = run_sync(engine, client, whose(engine), now=NOW).result

    assert result == SyncResult(activities_created=2, wellness_created=2)
    with Session(engine) as session:
        state = session.scalars(select(SyncState)).one()
    assert state.last_succeeded_at == NOW
    assert state.last_error is None
    assert state.last_result == {
        # The first day it asked about.
        "oldest": "2026-11-08",
        "activities_created": 2,
        "activities_updated": 0,
        "activities_unchanged": 0,
        "activities_deleted": 0,
        "stubs_skipped": 0,
        "garmin_stubs": 0,
        "wellness_created": 2,
        "wellness_updated": 0,
        "wellness_unchanged": 0,
    }


def test_run_sync_remembers_a_failure_without_losing_the_last_success(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)
    run_sync(engine, client, whose(engine), now=NOW)

    server.reply(status=503, text="resting HR 47 for Test Athlete")
    later = NOW.replace(hour=18)
    with pytest.raises(IntervalsUnavailable):
        run_sync(engine, client, whose(engine), now=later)

    with Session(engine) as session:
        state = session.scalars(select(SyncState)).one()
    assert state.last_succeeded_at == NOW
    assert state.last_failed_at == later
    assert state.last_error == "/athlete/0: HTTP 503"
    assert state.last_result is not None


def test_only_one_sync_runs_at_a_time(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    with engine.connect() as other:
        # Another sync holds the lock for as long as its transaction is open.
        wait_for_lock(other, "intervals-sync", whose(engine))

        with pytest.raises(SyncAlreadyRunning):
            run_sync(engine, client, whose(engine), now=NOW)

    assert server.requests == []


# --- a sync after a silence ---------------------------------------------------------------------
#
# A sync asks about every day since 14 days before the last one that succeeded,
# so that a run that comes late finds what a run on time would have found.

# Noon on 1 November in São Paulo, three weeks before NOW.
EARLIER = datetime(2026, 11, 1, 15, 0, tzinfo=UTC)


def days_asked_about(server: FakeIntervals) -> list[tuple[str, str]]:
    """The first and the last day of the latest sync's two questions."""
    return [
        (request.url.params["oldest"], request.url.params["newest"])
        for request in server.requests[-2:]
    ]


def rides_in_late_october(count: int) -> list[dict[str, Any]]:
    """Rides from 20 October on: inside the days a sync on 1 November asks about."""
    return [
        {
            **payloads.TRAINER_RIDE,
            "id": f"i4{number:05d}",
            "start_date_local": f"2026-10-{20 + number:02d}T07:00:00",
            "start_date": f"2026-10-{20 + number:02d}T10:00:00Z",
        }
        for number in range(count)
    ]


def state_of_the_sync(engine: Engine) -> SyncState:
    with Session(engine) as session:
        return session.scalars(select(SyncState)).one()


def test_the_first_sync_asks_about_the_last_14_days(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])

    run_sync(engine, client, whose(engine), now=NOW)

    assert days_asked_about(server) == [("2026-11-08", "2026-11-22")] * 2


def test_a_second_sync_on_the_same_day_asks_about_the_same_14_days(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW)

    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW.replace(hour=18))

    assert days_asked_about(server) == [("2026-11-08", "2026-11-22")] * 2


def test_a_sync_after_a_silence_asks_from_14_days_before_the_last_one(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=EARLIER)

    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW)

    # 18 October is 14 days before 1 November. A sync on any day in between
    # would have reached at least that far back.
    assert days_asked_about(server) == [("2026-10-18", "2026-11-22")] * 2
    remembered = state_of_the_sync(engine).last_result
    assert remembered is not None
    assert remembered["oldest"] == "2026-10-18"


def test_a_sync_on_the_next_day_asks_one_day_further_back(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=datetime(2026, 11, 21, 15, 0, tzinfo=UTC))

    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW)

    assert days_asked_about(server) == [("2026-11-07", "2026-11-22")] * 2


def test_the_day_of_the_last_sync_is_a_day_on_the_athletes_calendar(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    # 01:30 UTC on 2 November is still 22:30 on the 1st in São Paulo.
    run_sync(engine, client, whose(engine), now=datetime(2026, 11, 2, 1, 30, tzinfo=UTC))

    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW)

    assert days_asked_about(server) == [("2026-10-18", "2026-11-22")] * 2


def test_a_sync_that_failed_does_not_count_as_the_last_one(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    server.reply(status=503, text="down")
    with pytest.raises(IntervalsUnavailable):
        run_sync(engine, client, whose(engine), now=datetime(2026, 11, 10, 15, 0, tzinfo=UTC))

    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW)

    assert days_asked_about(server) == [("2026-10-18", "2026-11-22")] * 2


def test_a_history_import_does_not_count_as_the_last_sync(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    serve(server, [], [])
    backfill(engine, client, now=datetime(2026, 11, 10, 15, 0, tzinfo=UTC))

    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW)

    assert days_asked_about(server) == [("2026-10-18", "2026-11-22")] * 2


def test_a_sync_never_asks_further_back_than_a_history_import_does(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=datetime(2023, 1, 10, 15, 0, tzinfo=UTC))

    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW)

    # 24 months, the same day a history import would start from.
    assert days_asked_about(server) == [("2024-11-22", "2026-11-22")] * 2


def test_a_last_sync_dated_after_today_leaves_the_14_days_as_they_are(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=NOW)

    # A clock that was put back, or a server whose clock ran ahead.
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=datetime(2026, 11, 20, 15, 0, tzinfo=UTC))

    assert days_asked_about(server) == [("2026-11-06", "2026-11-20")] * 2


def test_an_activity_deleted_during_the_silence_is_marked(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, rides_in_late_october(1), [])
    run_sync(engine, client, whose(engine), now=EARLIER)

    # 20 October is more than 14 days before NOW, and inside what is asked.
    serve(server, [], [])
    result = run_sync(engine, client, whose(engine), now=NOW).result

    assert result == SyncResult(activities_deleted=1)
    assert activity(engine, "i400000").deleted_at == NOW


def test_what_is_older_than_the_longer_window_is_still_never_marked(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, rides_in_march(1), [])
    backfill(engine, client, now=EARLIER)
    serve(server, [], [])
    run_sync(engine, client, whose(engine), now=EARLIER)

    serve(server, [], [])
    result = run_sync(engine, client, whose(engine), now=NOW).result

    assert result == SyncResult()
    assert activity(engine, "i200000").deleted_at is None


def test_a_few_deletions_in_a_longer_window_are_marked(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)

    # Three of twelve: a quarter, and not more than a handful.
    serve(server, rides[3:], [])
    result = run_sync(engine, client, whose(engine), now=NOW).result

    assert result == SyncResult(activities_deleted=3, activities_unchanged=9)


def test_a_sync_after_a_silence_refuses_to_mark_much_of_what_is_stored_as_deleted(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)

    # A reply that lost eleven of the twelve, and renames the one it kept. Over
    # a window this long, one bad reply could take weeks of training away.
    serve(server, [{**rides[0], "name": "Renamed"}], [])
    with pytest.raises(TooManyDeletions) as refusal:
        run_sync(engine, client, whose(engine), now=NOW)

    assert (refusal.value.gone, refusal.value.stored) == (11, 12)
    # The days it asked about, from 14 days before 1 November, and the days of
    # the first and the last ride it lost: 21 and 31 October.
    assert (refusal.value.oldest, refusal.value.newest) == (date(2026, 10, 18), date(2026, 11, 22))
    assert (refusal.value.first_gone, refusal.value.last_gone) == (
        date(2026, 10, 21),
        date(2026, 10, 31),
    )
    # Nothing was written: not the deletions, and not the rename either.
    assert len(live_ids(engine)) == 12
    assert activity(engine, "i400000").name == "Morning trainer ride"


def test_a_refused_sync_is_remembered_as_the_last_failed_attempt(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)

    serve(server, rides[:1], [])
    with pytest.raises(TooManyDeletions):
        run_sync(engine, client, whose(engine), now=NOW)

    # Nobody is asked to confirm a sync, so the reason has to be kept for the screen.
    state = state_of_the_sync(engine)
    assert state.last_succeeded_at == EARLIER
    assert state.last_failed_at == NOW
    assert state.last_error == (
        "11 of the 12 activities stored for this period are missing from Intervals.icu. "
        "Nothing was changed."
    )
    assert state.last_result is not None
    assert state.last_result["oldest"] == "2026-10-18"
    # And what it found, as data a screen can act on: 11 of the 12 rides of 20
    # to 31 October are gone, the first on the 21st and the last on the 31st,
    # of the days from 14 days before 1 November to today.
    assert state.last_refusal == REFUSED_ON_THE_22ND


# What the refused sync of the tests above found, as `sync_state.last_refusal` keeps it.
REFUSED_ON_THE_22ND = {
    "gone": 11,
    "stored": 12,
    "oldest": "2026-10-18",
    "newest": "2026-11-22",
    "first_gone": "2026-10-21",
    "last_gone": "2026-10-31",
}


def refuse_a_late_sync(engine: Engine, client: IntervalsClient, server: FakeIntervals) -> None:
    """Twelve rides in late October, then a sync three weeks later whose reply lost eleven."""
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    serve(server, rides[:1], [])
    with pytest.raises(TooManyDeletions):
        run_sync(engine, client, whose(engine), now=NOW)


def test_a_sync_that_succeeds_has_no_refusal_to_remember(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)

    run_sync(engine, client, whose(engine), now=NOW)

    assert state_of_the_sync(engine).last_refusal is None


def test_a_failure_of_another_kind_after_a_refused_sync_is_no_refusal(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    refuse_a_late_sync(engine, client, server)

    server.reply(status=503, text="down")
    later = NOW.replace(hour=18)
    with pytest.raises(IntervalsUnavailable):
        run_sync(engine, client, whose(engine), now=later)

    # The last attempt failed because Intervals.icu was down, not over deletions.
    state = state_of_the_sync(engine)
    assert state.last_failed_at == later
    assert state.last_error == "/athlete/0: HTTP 503"
    assert state.last_refusal is None


def test_a_refused_sync_goes_through_once_the_reply_is_whole_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    serve(server, rides[:1], [])
    with pytest.raises(TooManyDeletions):
        run_sync(engine, client, whose(engine), now=NOW)

    serve(server, rides, [])
    later = NOW.replace(hour=18)
    result = run_sync(engine, client, whose(engine), now=later).result

    # It asks about the same days again: the refused run was not a success.
    assert days_asked_about(server) == [("2026-10-18", "2026-11-22")] * 2
    assert result == SyncResult(activities_unchanged=12)
    state = state_of_the_sync(engine)
    assert state.last_succeeded_at == later
    assert state.last_error is None
    assert state.last_refusal is None


def test_a_refused_sync_goes_through_after_an_import_confirmed_the_deletions(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    serve(server, rides[:1], [])
    with pytest.raises(TooManyDeletions):
        run_sync(engine, client, whose(engine), now=NOW)

    serve(server, rides[:1], [])
    backfill(engine, client, accept_deletions=11)
    # The import that accepted them clears the refusal, before any sync.
    assert state_of_the_sync(engine).last_error is None
    assert state_of_the_sync(engine).last_refusal is None
    serve(server, rides[:1], [])
    result = run_sync(engine, client, whose(engine), now=NOW).result

    assert result == SyncResult(activities_unchanged=1)
    assert live_ids(engine) == {"i400000"}
    assert state_of_the_sync(engine).last_error is None
    assert state_of_the_sync(engine).last_refusal is None


def test_after_a_refused_sync_an_import_told_nothing_is_refused_too(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    serve(server, rides[:1], [])
    with pytest.raises(TooManyDeletions):
        run_sync(engine, client, whose(engine), now=NOW)

    serve(server, rides[:1], [])
    with pytest.raises(TooManyDeletions) as refusal:
        backfill(engine, client)
    # The person who sent the import is at the screen and was told. What the
    # screen says about the sync stays as the sync left it.
    state = state_of_the_sync(engine)
    assert state.last_failed_at == NOW
    assert state.last_error == (
        "11 of the 12 activities stored for this period are missing from Intervals.icu. "
        "Nothing was changed."
    )
    assert state.last_refusal == REFUSED_ON_THE_22ND
    serve(server, rides[:1], [])
    with pytest.raises(TooManyDeletions) as again:
        run_sync(engine, client, whose(engine), now=NOW)

    assert (refusal.value.gone, refusal.value.stored) == (11, 12)
    assert (again.value.gone, again.value.stored) == (11, 12)
    assert len(live_ids(engine)) == 12


def test_a_second_sync_after_a_silence_writes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(3)
    serve(server, rides[:2], [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    serve(server, rides, DAYS)
    run_sync(engine, client, whose(engine), now=NOW)
    with Session(engine) as session:
        before = dict(session.execute(select(Activity.intervals_id, Activity.updated_at)).all())

    serve(server, rides, DAYS)
    result = run_sync(engine, client, whose(engine), now=NOW.replace(hour=18)).result

    assert result == SyncResult(activities_unchanged=3, wellness_unchanged=2)
    with Session(engine) as session:
        after = dict(session.execute(select(Activity.intervals_id, Activity.updated_at)).all())
    assert after == before


# --- uploads, which Intervals.icu knows nothing about -----------------------------------------


def test_an_empty_reply_marks_no_upload_deleted(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    sync(engine, client)
    upload = add_upload(engine)

    serve(server, [], [])
    result = sync(engine, client)

    assert result.activities_deleted == 0
    with Session(engine) as session:
        assert session.get_one(Activity, upload).deleted_at is None


def test_a_reply_without_it_marks_no_upload_deleted(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)
    upload = add_upload(engine)

    serve(server, [payloads.OUTDOOR_RIDE], [])
    result = sync(engine, client)

    # The ride that is gone from Intervals.icu, and not the upload beside it.
    assert result == SyncResult(activities_deleted=1, activities_unchanged=1)
    assert activity(engine, "i100001").deleted_at == NOW
    with Session(engine) as session:
        assert session.get_one(Activity, upload).deleted_at is None


def test_an_import_does_not_count_uploads_among_the_gone(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])
    sync(engine, client)
    upload = add_upload(engine)

    # Told to accept none, it refuses over a single activity gone.
    serve(server, [], [])
    result = backfill(engine, client)

    assert result == SyncResult()
    with Session(engine) as session:
        assert session.get_one(Activity, upload).deleted_at is None


# --- streams follow the activity --------------------------------------------------------------

STREAMS_READ_AT = datetime(2026, 11, 22, 16, 0, tzinfo=UTC)


def mark_streams_as_read(engine: Engine, **values: Any) -> None:
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=STREAMS_READ_AT, **values))


def test_an_activity_whose_recording_changed_has_its_streams_read_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)
    mark_streams_as_read(engine)

    # Cropped in Intervals.icu: the stored streams no longer describe it.
    cropped = {**payloads.TRAINER_RIDE, "moving_time": 3000, "elapsed_time": 3100}
    serve(server, [payloads.OUTDOOR_RIDE, cropped], [])
    sync(engine, client)

    assert activity(engine, "i100001").streams_fetched_at is None
    assert activity(engine, "i100002").streams_fetched_at == STREAMS_READ_AT


def test_a_renamed_activity_keeps_its_streams(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)
    mark_streams_as_read(engine)

    renamed = {**payloads.TRAINER_RIDE, "name": "Sweet spot", "icu_training_load": 70}
    serve(server, [payloads.OUTDOOR_RIDE, renamed], [])
    result = sync(engine, client)

    assert result.activities_updated == 1
    assert activity(engine, "i100001").streams_fetched_at == STREAMS_READ_AT


def test_a_changed_activity_gets_another_try_after_its_streams_were_refused(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.TRAINER_RIDE], [])
    sync(engine, client)
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_error="HTTP 404"))

    serve(server, [{**payloads.TRAINER_RIDE, "name": "Uploaded again"}], [])
    sync(engine, client)

    assert activity(engine, "i100001").streams_error is None


# --- history backfill ----------------------------------------------------------------------------


def rides_in_march(count: int) -> list[dict[str, Any]]:
    """Rides months before NOW, far outside the 14 days a sync asks about."""
    return [
        {
            **payloads.TRAINER_RIDE,
            "id": f"i2{number:05d}",
            "start_date_local": f"2026-03-{number + 1:02d}T07:00:00",
            "start_date": f"2026-03-{number + 1:02d}T10:00:00Z",
        }
        for number in range(count)
    ]


def backfill(
    engine: Engine, client: IntervalsClient, now: datetime = NOW, **options: Any
) -> SyncResult:
    return run_backfill(engine, client, whose(engine), now=now, **options).result


def live_ids(engine: Engine) -> set[str]:
    with Session(engine) as session:
        return set(
            session.scalars(select(Activity.intervals_id).where(Activity.deleted_at.is_(None)))
        )


def test_backfill_asks_for_24_months_on_the_athletes_calendar(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])

    # 01:30 UTC on the 23rd is still 22:30 on the 22nd in São Paulo.
    backfill(engine, client, now=datetime(2026, 11, 23, 1, 30, tzinfo=UTC))

    _, activities, wellness = server.requests
    assert dict(activities.url.params) == {"oldest": "2024-11-22", "newest": "2026-11-22"}
    assert dict(wellness.url.params) == {"oldest": "2024-11-22", "newest": "2026-11-22"}


def test_backfill_can_be_asked_for_more_or_fewer_months(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [])

    backfill(engine, client, months=120)

    assert server.requests[1].url.params["oldest"] == "2016-11-22"


@pytest.mark.parametrize(
    ("months", "oldest"),
    [(1, "2026-11-30"), (10, "2026-02-28"), (12, "2025-12-31"), (34, "2024-02-29")],
)
def test_backfill_counts_back_whole_months_to_a_day_that_exists(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, months: int, oldest: str
) -> None:
    serve(server, [], [])

    backfill(engine, client, now=datetime(2026, 12, 31, 15, 0, tzinfo=UTC), months=months)

    assert server.requests[1].url.params["oldest"] == oldest


def test_backfill_stores_old_activities_and_wellness_the_way_the_sync_does(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    dirty = {**rides_in_march(1)[0], "device_name": "ZWIFT \x1b\x19"}
    old_day = {**payloads.WELLNESS_DAY, "id": "2026-03-01"}
    serve(server, [payloads.STRAVA_STUB, payloads.TRAINER_RIDE, dirty], [old_day])

    result = backfill(engine, client)

    assert result == SyncResult(activities_created=2, stubs_skipped=1, wellness_created=1)
    old_ride = activity(engine, "i200000")
    assert old_ride.sport == "bike"
    assert old_ride.local_date == date(2026, 3, 1)
    assert old_ride.device_name == "ZWIFT"
    assert old_ride.streams_fetched_at is None  # waiting for its streams
    with Session(engine) as session:
        assert session.scalars(select(WellnessDay.local_date)).all() == [date(2026, 3, 1)]


def test_second_backfill_of_the_same_data_changes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    history = [payloads.TRAINER_RIDE, *rides_in_march(3)]
    serve(server, history, DAYS)
    backfill(engine, client)
    with Session(engine) as session:
        before = sorted((a.id, a.updated_at) for a in session.scalars(select(Activity)))

    serve(server, history, DAYS)
    result = backfill(engine, client, now=NOW.replace(hour=18))

    assert result == SyncResult(activities_unchanged=4, wellness_unchanged=2)
    with Session(engine) as session:
        after = sorted((a.id, a.updated_at) for a in session.scalars(select(Activity)))
    assert after == before


def test_a_history_import_keeps_a_wellness_value_that_comes_back_empty_too(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [], [payloads.WELLNESS_DAY])
    backfill(engine, client)

    serve(server, [], [EMPTIED_DAY])
    result = backfill(engine, client)

    assert result == SyncResult(wellness_unchanged=1)
    day = the_day(engine)
    assert (day.resting_hr, day.hrv, day.sleep_seconds, day.sleep_score) == (47, 68.5, 27000, 81.0)


def test_a_sync_after_a_backfill_finds_nothing_to_do(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [*RIDES, *rides_in_march(3)], DAYS)
    backfill(engine, client)

    serve(server, RIDES, DAYS)
    result = sync(engine, client)

    assert result == SyncResult(activities_unchanged=2, wellness_unchanged=2)
    assert len(live_ids(engine)) == 5


def test_backfill_notices_an_old_activity_that_is_gone_from_intervals(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # The 14-day sync can never see this: the ride is from March.
    serve(server, [payloads.TRAINER_RIDE, *rides_in_march(2)], [])
    backfill(engine, client)

    # Told nothing, an import marks nothing: one activity gone is enough to refuse.
    serve(server, [payloads.TRAINER_RIDE, rides_in_march(2)[0]], [])
    with pytest.raises(TooManyDeletions) as refusal:
        backfill(engine, client)
    assert (refusal.value.gone, refusal.value.stored) == (1, 3)
    assert refusal.value.first_gone == refusal.value.last_gone == date(2026, 3, 2)
    assert len(live_ids(engine)) == 3

    serve(server, [payloads.TRAINER_RIDE, rides_in_march(2)[0]], [])
    result = backfill(engine, client, accept_deletions=1)

    assert result == SyncResult(activities_deleted=1, activities_unchanged=2)
    assert activity(engine, "i200001").deleted_at == NOW
    assert live_ids(engine) == {"i100001", "i200000"}


def test_an_import_told_nothing_marks_nothing_and_refuses(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    history = rides_in_march(12)
    serve(server, history, [])
    backfill(engine, client)

    # A reply that lost eleven of the twelve, and renames the one it kept.
    serve(server, [{**history[0], "name": "Renamed"}], [])
    with pytest.raises(TooManyDeletions) as refusal:
        backfill(engine, client)

    assert (refusal.value.gone, refusal.value.stored) == (11, 12)
    # 24 months back from today on the athlete's calendar, and the rides of
    # 2 and 12 March are the first and the last it lost.
    assert (refusal.value.oldest, refusal.value.newest) == (date(2024, 11, 22), date(2026, 11, 22))
    assert (refusal.value.first_gone, refusal.value.last_gone) == (
        date(2026, 3, 2),
        date(2026, 3, 12),
    )
    # Nothing was written: not the deletions, and not the rename either.
    assert len(live_ids(engine)) == 12
    assert activity(engine, "i200000").name == "Morning trainer ride"


def test_an_import_told_to_accept_fewer_than_are_gone_is_refused_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    history = rides_in_march(12)
    serve(server, history, [])
    backfill(engine, client)

    serve(server, history[:1], [])
    with pytest.raises(TooManyDeletions) as refusal:
        backfill(engine, client, accept_deletions=10)

    assert (refusal.value.gone, refusal.value.stored) == (11, 12)
    assert len(live_ids(engine)) == 12


@pytest.mark.parametrize("accepted", [11, 12])
def test_an_import_marks_them_when_told_to_accept_as_many_or_more(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, accepted: int
) -> None:
    history = rides_in_march(12)
    serve(server, history, [])
    backfill(engine, client)

    serve(server, history[:1], [])
    result = backfill(engine, client, accept_deletions=accepted)

    assert result == SyncResult(activities_deleted=11, activities_unchanged=1)
    assert live_ids(engine) == {"i200000"}


def test_an_accepted_import_sent_again_writes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    history = rides_in_march(12)
    serve(server, history, [])
    backfill(engine, client)
    serve(server, history[:1], [])
    backfill(engine, client, accept_deletions=11)
    with Session(engine) as session:
        before = dict(session.execute(select(Activity.intervals_id, Activity.updated_at)).all())

    # The same number again: those eleven are already marked, so none is gone now.
    serve(server, history[:1], [])
    result = backfill(engine, client, now=NOW.replace(hour=18), accept_deletions=11)

    assert result == SyncResult(activities_unchanged=1)
    with Session(engine) as session:
        after = dict(session.execute(select(Activity.intervals_id, Activity.updated_at)).all())
    assert after == before
    assert live_ids(engine) == {"i200000"}


def test_an_import_refuses_even_a_small_part_of_the_history_unless_it_is_accepted(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    history = rides_in_march(31) + [
        {**ride, "id": ride["id"].replace("i2", "i3"), "start_date_local": "2026-04-10T07:00:00"}
        for ride in rides_in_march(20)
    ]
    serve(server, history, [])
    backfill(engine, client)

    # Eleven of 51 gone, the rides of 1 to 11 March: well under a quarter, and
    # still not marked unless the athlete accepted them.
    serve(server, history[11:], [])
    with pytest.raises(TooManyDeletions) as refusal:
        backfill(engine, client)
    assert (refusal.value.gone, refusal.value.stored) == (11, 51)
    assert (refusal.value.first_gone, refusal.value.last_gone) == (
        date(2026, 3, 1),
        date(2026, 3, 11),
    )
    assert len(live_ids(engine)) == 51

    serve(server, history[11:], [])
    result = backfill(engine, client, accept_deletions=11)

    assert result == SyncResult(activities_deleted=11, activities_unchanged=40)


def test_an_import_counts_an_empty_record_as_there_and_a_missing_one_as_gone(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    history = rides_in_march(3)
    serve(server, history, [])
    backfill(engine, client)

    serve(server, [history[0], {**payloads.STRAVA_STUB, "id": history[1]["id"]}], [])
    with pytest.raises(TooManyDeletions) as refusal:
        backfill(engine, client)

    assert (refusal.value.gone, refusal.value.stored) == (1, 3)
    assert refusal.value.first_gone == refusal.value.last_gone == date(2026, 3, 3)
    assert len(live_ids(engine)) == 3


def test_the_sync_still_marks_whatever_is_gone_from_its_14_days(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    recent = [
        {**ride, "start_date_local": "2026-11-20T07:00:00", "start_date": "2026-11-20T10:00:00Z"}
        for ride in rides_in_march(12)
    ]
    serve(server, recent, [])
    run_sync(engine, client, whose(engine), now=NOW)

    # No tripwire here: 14 days is a short window, and this is how it has worked.
    serve(server, [], [])
    result = run_sync(engine, client, whose(engine), now=NOW).result

    assert result == SyncResult(activities_deleted=12)


# --- a stored activity whose record comes back empty -------------------------------------------
# Intervals.icu can answer for a stored activity with a record that holds no usable
# data (spec 7.4). That says nothing about whether the activity is gone.


def empty_record_of(ride: dict[str, Any]) -> dict[str, Any]:
    return {**payloads.STRAVA_STUB, "id": ride["id"]}


def row_of(engine: Engine, intervals_id: str) -> dict[str, Any]:
    """Every stored column of an activity, to see that none of them changed."""
    row = activity(engine, intervals_id)
    return {column.key: getattr(row, column.key) for column in Activity.__table__.columns}


def mark_deleted(engine: Engine, intervals_id: str, at: datetime) -> None:
    with engine.begin() as connection:
        connection.execute(
            update(Activity).where(Activity.intervals_id == intervals_id).values(deleted_at=at)
        )


def test_the_sync_leaves_a_stored_activity_whose_record_comes_back_empty_as_it_is(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)
    mark_streams_as_read(engine)
    before = row_of(engine, "i100001")

    serve(server, [payloads.OUTDOOR_RIDE, empty_record_of(payloads.TRAINER_RIDE)], [])
    result = sync(engine, client, now=NOW.replace(hour=18))

    assert result == SyncResult(activities_unchanged=1, stubs_skipped=1)
    assert row_of(engine, "i100001") == before


def test_a_deleted_activity_whose_record_comes_back_empty_stays_deleted(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    sync(engine, client)
    mark_deleted(engine, "i100001", EARLIER)
    before = row_of(engine, "i100001")

    serve(server, [payloads.OUTDOOR_RIDE, empty_record_of(payloads.TRAINER_RIDE)], [])
    result = sync(engine, client)

    assert result == SyncResult(activities_unchanged=1, stubs_skipped=1)
    assert row_of(engine, "i100001") == before
    assert activity(engine, "i100001").deleted_at == EARLIER


def test_a_late_sync_counts_activities_whose_records_come_back_empty_as_still_there(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    before = {ride["id"]: row_of(engine, ride["id"]) for ride in rides}

    # Eleven of twelve come back empty: none of them is gone, so nothing is refused.
    serve(server, [rides[0], *map(empty_record_of, rides[1:])], [])
    result = run_sync(engine, client, whose(engine), now=NOW).result

    assert result == SyncResult(activities_unchanged=1, stubs_skipped=11)
    assert {ride["id"]: row_of(engine, ride["id"]) for ride in rides} == before


def test_an_import_leaves_a_stored_activity_whose_record_comes_back_empty_as_it_is(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    history = rides_in_march(2)
    serve(server, history, [])
    backfill(engine, client)
    mark_streams_as_read(engine)
    before = row_of(engine, "i200001")

    serve(server, [history[0], empty_record_of(history[1])], [])
    result = backfill(engine, client, now=NOW.replace(hour=18))

    assert result == SyncResult(activities_unchanged=1, stubs_skipped=1)
    assert row_of(engine, "i200001") == before


def test_an_import_leaves_a_deleted_activity_whose_record_comes_back_empty_deleted(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    history = rides_in_march(2)
    serve(server, history, [])
    backfill(engine, client)
    mark_deleted(engine, "i200001", EARLIER)
    before = row_of(engine, "i200001")

    serve(server, [history[0], empty_record_of(history[1])], [])
    result = backfill(engine, client)

    assert result == SyncResult(activities_unchanged=1, stubs_skipped=1)
    assert row_of(engine, "i200001") == before


# --- an empty record that carries a type ---------------------------------------------------------
# What Garmin's activities may come back as (spec 7.4): the form is our guess.


def garmin_stub_of(ride: dict[str, Any]) -> dict[str, Any]:
    return {
        **payloads.GARMIN_STUB,
        "id": ride["id"],
        "start_date_local": ride["start_date_local"],
        "type": ride["type"],
    }


def test_a_stub_with_a_type_leaves_the_stored_activity_alone(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.OUTDOOR_RIDE], [])
    sync(engine, client)
    mark_streams_as_read(engine)
    before = row_of(engine, "i100002")

    serve(server, [payloads.GARMIN_STUB], [])
    result = sync(engine, client, now=NOW.replace(hour=18))

    assert result == SyncResult(stubs_skipped=1, garmin_stubs=1)
    assert row_of(engine, "i100002") == before


def test_a_stub_with_a_type_is_not_stored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.GARMIN_STUB], [])

    result = sync(engine, client)

    assert result == SyncResult(stubs_skipped=1, garmin_stubs=1)
    with Session(engine) as session:
        assert session.scalars(select(Activity)).all() == []


def test_a_deleted_activity_whose_stub_has_a_type_stays_deleted(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.OUTDOOR_RIDE], [])
    sync(engine, client)
    mark_deleted(engine, "i100002", EARLIER)
    before = row_of(engine, "i100002")

    serve(server, [payloads.GARMIN_STUB], [])
    result = sync(engine, client)

    assert result == SyncResult(stubs_skipped=1, garmin_stubs=1)
    assert row_of(engine, "i100002") == before
    assert activity(engine, "i100002").deleted_at == EARLIER


def test_a_late_reply_of_nothing_but_stubs_with_a_type_changes_nothing_and_is_not_refused(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    rides = rides_in_late_october(12)
    serve(server, rides, [])
    run_sync(engine, client, whose(engine), now=EARLIER)
    before = {ride["id"]: row_of(engine, ride["id"]) for ride in rides}

    serve(server, [garmin_stub_of(ride) for ride in rides], [])
    result = run_sync(engine, client, whose(engine), now=NOW).result

    assert result == SyncResult(stubs_skipped=12, garmin_stubs=12)
    assert {ride["id"]: row_of(engine, ride["id"]) for ride in rides} == before


def test_only_an_empty_record_whose_own_source_is_garmin_connect_counts_as_garmins(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    others = ["STRAVA", "GARMIN", "garmin_connect", None]
    emptied = [
        {**payloads.GARMIN_STUB, "id": f"i10002{n}", "source": source}
        for n, source in enumerate(others)
    ]
    # Usable, and from Garmin: no stub at all.
    serve(server, [payloads.GARMIN_STUB, *emptied, payloads.EASY_RUN], [])

    result = sync(engine, client)

    assert result == SyncResult(activities_created=1, stubs_skipped=5, garmin_stubs=1)


@pytest.mark.parametrize("duration", ["moving_time", "elapsed_time"])
@pytest.mark.parametrize("kind", ["Ride", "Swim"])
def test_an_activity_with_one_duration_and_nothing_else_is_stored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, kind: str, duration: str
) -> None:
    # Typed in by hand: no distance, no heart rate, no recording.
    typed_in = {
        "id": "i100009",
        "start_date_local": "2026-11-22T08:30:00",
        "type": kind,
        duration: 1800,
    }
    serve(server, [typed_in], [])

    result = sync(engine, client)

    assert result == SyncResult(activities_created=1)
    stored = activity(engine, "i100009")
    seconds = {"moving_time": stored.moving_seconds, "elapsed_time": stored.elapsed_seconds}
    assert seconds == {"moving_time": None, "elapsed_time": None, duration: 1800}


def test_backfill_keeps_its_outcome_apart_from_the_last_sync(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)
    run_sync(engine, client, whose(engine), now=NOW)
    later = NOW.replace(hour=18)

    emptied = {**payloads.GARMIN_STUB, "id": "i100010"}
    serve(server, [payloads.STRAVA_STUB, emptied, *RIDES, *rides_in_march(3)], DAYS)
    backfill(engine, client, now=later)

    with Session(engine) as session:
        state = session.scalars(select(SyncState)).one()
    assert state.last_succeeded_at == NOW
    assert state.last_result is not None
    assert state.last_result["activities_created"] == 2
    assert state.last_backfill == {
        "at": "2026-11-22T18:00:00+00:00",
        "oldest": "2024-11-22",
        "activities_created": 3,
        "activities_updated": 0,
        "activities_unchanged": 2,
        "activities_deleted": 0,
        "stubs_skipped": 2,
        "garmin_stubs": 1,
        "wellness_created": 0,
        "wellness_updated": 0,
        "wellness_unchanged": 2,
    }


def test_a_failed_backfill_is_remembered_and_writes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    run_sync(engine, client, whose(engine), now=NOW)

    server.reply(payloads.ATHLETE)
    server.reply(status=503, text="resting HR 47 for Test Athlete")
    later = NOW.replace(hour=18)
    with pytest.raises(IntervalsUnavailable):
        backfill(engine, client, now=later)

    with Session(engine) as session:
        state = session.scalars(select(SyncState)).one()
    assert state.last_failed_at == later
    assert state.last_error == "/athlete/0/activities: HTTP 503"
    assert state.last_backfill is None


def test_a_successful_backfill_clears_the_last_failure(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, [])
    run_sync(engine, client, whose(engine), now=NOW)
    server.reply(status=503, text="down")
    with pytest.raises(IntervalsUnavailable):
        run_sync(engine, client, whose(engine), now=NOW)

    serve(server, RIDES, [])
    backfill(engine, client)

    with Session(engine) as session:
        assert session.scalars(select(SyncState)).one().last_error is None


def test_a_backfill_and_a_sync_never_run_together(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    with engine.connect() as other:
        # A sync holds the lock for as long as its transaction is open.
        wait_for_lock(other, "intervals-sync", whose(engine))

        with pytest.raises(SyncAlreadyRunning):
            backfill(engine, client)

    assert server.requests == []


# --- copies of one workout (spec 7.3) ----------------------------------------------------------

COPY = payloads.WATCH_COPY_OF_TRAINER_RIDE
PAIR = [payloads.TRAINER_RIDE, COPY]


def counted(engine: Engine) -> set[str]:
    with Session(engine) as session:
        return set(session.scalars(select(Activity.intervals_id).where(Activity.counts)))


def versions(engine: Engine) -> dict[str | None, datetime]:
    with Session(engine) as session:
        return dict(session.execute(select(Activity.intervals_id, Activity.updated_at)).all())


def test_a_ride_recorded_twice_is_stored_twice_and_counted_once(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.OUTDOOR_RIDE, *PAIR], [])

    result = sync(engine, client)

    assert result == SyncResult(activities_created=3)
    zwift, watch, outdoor = (activity(engine, name) for name in ("i100001", "i100003", "i100002"))
    assert zwift.dedup_group_id == watch.dedup_group_id is not None
    # Zwift's file has the trainer's power; the watch's has heart rate only.
    assert (zwift.is_canonical, watch.is_canonical) == (True, False)
    assert (outdoor.dedup_group_id, outdoor.is_canonical) == (None, True)
    assert counted(engine) == {"i100001", "i100002"}


def test_second_sync_with_a_duplicate_writes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.OUTDOOR_RIDE, *PAIR], [])
    sync(engine, client)
    before = versions(engine)

    serve(server, [payloads.OUTDOOR_RIDE, *PAIR], [])
    result = sync(engine, client, now=NOW.replace(hour=18))

    assert result == SyncResult(activities_unchanged=3)
    assert versions(engine) == before


def test_a_copy_that_arrives_in_a_later_sync_joins_the_one_already_stored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, [payloads.TRAINER_RIDE], [])
    sync(engine, client)
    assert activity(engine, "i100001").dedup_group_id is None

    serve(server, PAIR, [])
    sync(engine, client)

    zwift, watch = activity(engine, "i100001"), activity(engine, "i100003")
    # The group is named after the copy that was stored first.
    assert zwift.dedup_group_id == watch.dedup_group_id == zwift.id
    assert counted(engine) == {"i100001"}


def test_when_the_copy_that_counted_is_deleted_the_other_one_counts(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, PAIR, [])
    sync(engine, client)

    serve(server, [COPY], [])
    sync(engine, client)

    zwift, watch = activity(engine, "i100001"), activity(engine, "i100003")
    assert zwift.deleted_at == NOW
    assert (watch.dedup_group_id, watch.is_canonical) == (None, True)
    # A deleted activity is in no group: there is nothing left for it to be a copy of.
    assert (zwift.dedup_group_id, zwift.is_canonical) == (None, True)
    assert counted(engine) == {"i100003"}


def test_a_copy_that_comes_back_is_set_aside_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, PAIR, [])
    sync(engine, client)
    serve(server, [COPY], [])
    sync(engine, client)

    serve(server, PAIR, [])
    sync(engine, client)

    assert activity(engine, "i100001").deleted_at is None
    assert counted(engine) == {"i100001"}


def test_copies_that_stop_matching_are_two_workouts_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, PAIR, [])
    sync(engine, client)

    # Cropped in Intervals.icu to its first ten minutes.
    serve(server, [payloads.TRAINER_RIDE, {**COPY, "moving_time": 600, "elapsed_time": 600}], [])
    sync(engine, client)

    zwift, watch = activity(engine, "i100001"), activity(engine, "i100003")
    assert (zwift.dedup_group_id, watch.dedup_group_id) == (None, None)
    assert counted(engine) == {"i100001", "i100003"}


def test_a_backfill_finds_copies_in_the_history_and_a_sync_leaves_them_alone(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    march = {"start_date_local": "2026-03-01T07:05:12", "start_date": "2026-03-01T10:05:12Z"}
    old_ride = {**payloads.TRAINER_RIDE, "id": "i200000", **march}
    old_copy = {**COPY, "id": "i200001", **march}
    serve(server, [old_ride, old_copy], [])
    backfill(engine, client)
    assert counted(engine) == {"i200000"}
    before = versions(engine)

    # The sync asks about the last 14 days only. The old pair is not in its
    # reply, and must be neither forgotten nor written again.
    serve(server, [], [])
    sync(engine, client, now=NOW.replace(hour=18))

    assert counted(engine) == {"i200000"}
    assert activity(engine, "i200001").is_canonical is False
    assert versions(engine) == before


def test_a_ride_paused_on_one_device_only_is_still_one_workout(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Zwift stopped its clock during a long break; the watch kept running. By
    # moving time the two look nothing alike. From first sample to last, they match.
    paused = {**payloads.TRAINER_RIDE, "moving_time": 2400}
    serve(server, [paused, COPY], [])

    sync(engine, client)

    assert counted(engine) == {"i100001"}


def test_between_copies_without_power_the_one_with_heart_rate_counts(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Longer, and it arrived first, but the strap was not on.
    silent = {**COPY, "id": "i300001", "average_heartrate": None, "elapsed_time": 3800}
    serve(server, [silent, {**COPY, "id": "i300002"}], [])

    sync(engine, client)

    assert counted(engine) == {"i300002"}


def test_between_equal_copies_the_one_that_reached_intervals_first_counts(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    late = {**COPY, "id": "i300001", "created": "2026-11-21T12:00:00.000+00:00"}
    early = {**COPY, "id": "i300002", "created": "2026-11-21T11:00:00.000+00:00"}
    # Stored first, so it would win if arrival were not looked at.
    serve(server, [late], [])
    sync(engine, client)

    serve(server, [late, early], [])
    sync(engine, client)

    assert counted(engine) == {"i300002"}


@pytest.mark.parametrize("created", ["not a date", "", None, 1732187250, "2026-11-21T11:00:00"])
def test_an_arrival_time_that_cannot_be_read_is_treated_as_unknown(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, created: object
) -> None:
    odd = {**COPY, "id": "i300001", "created": created}
    known = {**COPY, "id": "i300002", "created": "2026-11-21T12:00:00.000+00:00"}
    serve(server, [odd], [])
    sync(engine, client)

    serve(server, [odd, known], [])
    sync(engine, client)

    assert counted(engine) == {"i300002"}


# --- the athlete's own word on copies (spec 7.3) ---------------------------------------------


def choose(engine: Engine, intervals_id: str, choice: str, at: datetime = NOW) -> None:
    """Store what the athlete said about one recording. The next sync has to honour it."""
    with Session(engine) as session, session.begin():
        chosen = session.scalars(
            select(Activity).where(Activity.intervals_id == intervals_id)
        ).one()
        session.add(DedupChoice(activity_id=chosen.id, choice=choice, chosen_at=at))


def choices(engine: Engine) -> list[tuple[str, datetime, datetime]]:
    with Session(engine) as session:
        return [
            (row.choice, row.chosen_at, row.updated_at)
            for row in session.scalars(select(DedupChoice))
        ]


def test_the_copy_the_athlete_chose_is_the_one_a_sync_counts(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, PAIR, [])
    sync(engine, client)
    assert counted(engine) == {"i100001"}
    choose(engine, "i100003", "counts")

    serve(server, PAIR, [])
    sync(engine, client)

    zwift, watch = activity(engine, "i100001"), activity(engine, "i100003")
    assert zwift.dedup_group_id == watch.dedup_group_id is not None
    assert (zwift.is_canonical, watch.is_canonical) == (False, True)
    assert counted(engine) == {"i100003"}


def test_a_recording_the_athlete_calls_no_copy_counts_beside_the_other(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, PAIR, [])
    sync(engine, client)
    choose(engine, "i100003", "alone")

    serve(server, PAIR, [])
    sync(engine, client)

    zwift, watch = activity(engine, "i100001"), activity(engine, "i100003")
    assert (zwift.dedup_group_id, watch.dedup_group_id) == (None, None)
    assert counted(engine) == {"i100001", "i100003"}


def test_a_sync_after_a_choice_writes_nothing_and_leaves_the_choice_alone(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, PAIR, [])
    sync(engine, client)
    choose(engine, "i100003", "counts")
    serve(server, PAIR, [])
    sync(engine, client)
    before, said = versions(engine), choices(engine)

    serve(server, PAIR, [])
    result = sync(engine, client, now=NOW.replace(hour=18))

    assert result == SyncResult(activities_unchanged=2)
    assert versions(engine) == before
    assert choices(engine) == said
    assert counted(engine) == {"i100003"}


def test_a_choice_waits_while_its_activity_is_gone_and_holds_when_it_comes_back(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, PAIR, [])
    sync(engine, client)
    choose(engine, "i100003", "counts")

    # The watch's recording disappears from Intervals.icu, and comes back.
    serve(server, [payloads.TRAINER_RIDE], [])
    sync(engine, client)
    assert counted(engine) == {"i100001"}
    serve(server, PAIR, [])
    sync(engine, client)

    assert activity(engine, "i100003").deleted_at is None
    assert counted(engine) == {"i100003"}


def test_between_two_chosen_copies_a_sync_counts_the_one_chosen_last(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, PAIR, [])
    sync(engine, client)
    # Zwift's file is what the rules prefer, and it was chosen first.
    choose(engine, "i100001", "counts", at=NOW.replace(hour=16))
    choose(engine, "i100003", "counts", at=NOW.replace(hour=17))

    serve(server, PAIR, [])
    sync(engine, client)

    assert counted(engine) == {"i100003"}
