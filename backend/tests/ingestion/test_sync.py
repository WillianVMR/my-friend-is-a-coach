"""Reconciliation: Intervals.icu into the database (spec 7.2)."""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete, SyncState, WellnessDay
from app.ingestion.intervals import IntervalsClient, IntervalsUnavailable
from app.ingestion.sync import SyncAlreadyRunning, SyncResult, reconcile, run_sync
from tests.ingestion import payloads
from tests.ingestion.conftest import FakeIntervals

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
        return reconcile(session, client, now=now)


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

    result = run_sync(engine, client, now=NOW)

    assert result == SyncResult(activities_created=2, wellness_created=2)
    with Session(engine) as session:
        state = session.scalars(select(SyncState)).one()
    assert state.last_succeeded_at == NOW
    assert state.last_error is None
    assert state.last_result == {
        "activities_created": 2,
        "activities_updated": 0,
        "activities_unchanged": 0,
        "activities_deleted": 0,
        "stubs_skipped": 0,
        "wellness_created": 2,
        "wellness_updated": 0,
        "wellness_unchanged": 0,
    }


def test_run_sync_remembers_a_failure_without_losing_the_last_success(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve(server, RIDES, DAYS)
    run_sync(engine, client, now=NOW)

    server.reply(status=503, text="resting HR 47 for Test Athlete")
    later = NOW.replace(hour=18)
    with pytest.raises(IntervalsUnavailable):
        run_sync(engine, client, now=later)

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
        other.execute(text("select pg_advisory_xact_lock(hashtext('intervals-sync'))"))

        with pytest.raises(SyncAlreadyRunning):
            run_sync(engine, client, now=NOW)

    assert server.requests == []
