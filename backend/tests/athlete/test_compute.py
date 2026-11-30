"""Computing our numbers for the activities that still lack them (spec 8.2 and 8.5)."""

import itertools
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select, text, update
from sqlalchemy.orm import Session

from app.athlete import compute
from app.athlete.compute import ModelAlreadyRunning, ModelResult, compute_missing
from app.db.models import Activity, ActivityCurve
from app.ingestion.intervals import IntervalsClient
from app.ingestion.streams import fetch_missing_streams
from app.ingestion.sync import reconcile
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)
TRAINER_RIDE = "i100001"  # an hour of moving time, FTP 250
OUTDOOR_RIDE = "i100002"  # the newer of the two; no power


def streams(watts: list[float], time: list[int] | None = None) -> list[dict[str, Any]]:
    """Made-up streams of a trainer ride: one sample a second unless `time` says otherwise."""
    return [
        {"type": "time", "data": time or list(range(len(watts)))},
        {"type": "watts", "data": watts},
        {"type": "heartrate", "data": [120] * len(watts)},
    ]


# A minute at 200 W. Normalized power 200; with an hour of moving time and an
# FTP of 250 the load is 1 x (200 / 250)^2 x 100 = 64.
STEADY = streams([200.0] * 60)


def sync(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, activities: list[dict[str, Any]]
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply(activities)
    server.reply([])
    with Session(engine) as session, session.begin():
        reconcile(session, client, now=NOW)


def store(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    activity: dict[str, Any],
    its_streams: list[dict[str, Any]],
) -> None:
    """Sync one activity and fetch its streams."""
    sync(engine, client, server, [activity])
    server.reply(its_streams)
    fetch_missing_streams(engine, client, now=NOW)


def activity(engine: Engine, intervals_id: str) -> Activity:
    with Session(engine) as session:
        return session.scalars(select(Activity).where(Activity.intervals_id == intervals_id)).one()


def curve(engine: Engine, intervals_id: str) -> dict[int, float] | None:
    with Session(engine) as session:
        row = session.scalars(
            select(ActivityCurve).join(Activity).where(Activity.intervals_id == intervals_id)
        ).one_or_none()
    return None if row is None else dict(zip(row.durations, row.best_values, strict=True))


# --- what is computed ------------------------------------------------------------------------


def test_a_trainer_ride_gets_its_normalized_power_load_and_curve(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)

    result = compute_missing(engine)

    assert result == ModelResult(computed=1, pending=0)
    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts == pytest.approx(200.0)
    assert ride.load == pytest.approx(64.0)
    assert ride.model_version == compute.MODEL_VERSION
    stored = curve(engine, TRAINER_RIDE)
    assert stored is not None
    # A minute of riding: every duration up to 60 seconds, and nothing longer.
    assert list(stored) == [5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60]
    assert all(watts == pytest.approx(200.0) for watts in stored.values())


def test_a_pause_in_the_recording_is_skipped(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Half a minute, a break of over a minute, half a minute. Counted as zero
    # watts, the break would pull normalized power far below 200.
    paused = streams([200.0] * 60, time=[*range(30), *range(100, 130)])
    store(engine, client, server, payloads.TRAINER_RIDE, paused)

    compute_missing(engine)

    assert activity(engine, TRAINER_RIDE).normalized_watts == pytest.approx(200.0)


def test_a_pause_counts_as_no_power_in_the_curve(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # The same ride as above. On the clock it lasts 130 seconds, and any 60 of
    # them hold some of the break: at best 30 s of riding out of 60.
    paused = streams([200.0] * 60, time=[*range(30), *range(100, 130)])
    store(engine, client, server, payloads.TRAINER_RIDE, paused)

    compute_missing(engine)

    stored = curve(engine, TRAINER_RIDE)
    assert stored is not None
    assert stored[30] == pytest.approx(200.0)
    assert stored[60] == pytest.approx(100.0)
    assert max(stored) == 120


def test_an_activity_without_power_gets_no_numbers_and_is_not_looked_at_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.OUTDOOR_RIDE, payloads.OUTDOOR_RIDE_STREAMS)

    first = compute_missing(engine)
    second = compute_missing(engine)

    assert first == ModelResult(computed=1)
    assert second == ModelResult()
    ride = activity(engine, OUTDOOR_RIDE)
    assert (ride.normalized_watts, ride.load) == (None, None)
    assert ride.model_version == compute.MODEL_VERSION
    assert curve(engine, OUTDOOR_RIDE) is None


def test_power_that_was_not_measured_is_not_used(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    estimated = {**payloads.TRAINER_RIDE, "device_watts": False}
    store(engine, client, server, estimated, STEADY)

    compute_missing(engine)

    ride = activity(engine, TRAINER_RIDE)
    assert (ride.normalized_watts, ride.load) == (None, None)
    assert curve(engine, TRAINER_RIDE) is None


def test_power_measured_on_a_run_is_not_the_bike_models_business(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    run = {**payloads.TRAINER_RIDE, "type": "VirtualRun"}
    store(engine, client, server, run, STEADY)

    compute_missing(engine)

    ride = activity(engine, TRAINER_RIDE)
    assert (ride.normalized_watts, ride.load) == (None, None)
    assert curve(engine, TRAINER_RIDE) is None


def test_power_recorded_at_uneven_steps_is_not_used(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # The functions count samples as seconds, and these are five seconds apart.
    uneven = streams([200.0] * 60, time=list(range(0, 300, 5)))
    store(engine, client, server, payloads.TRAINER_RIDE, uneven)

    compute_missing(engine)

    ride = activity(engine, TRAINER_RIDE)
    assert (ride.normalized_watts, ride.load) == (None, None)
    assert curve(engine, TRAINER_RIDE) is None
    assert ride.model_version == compute.MODEL_VERSION


def test_a_ride_without_a_known_ftp_has_power_numbers_but_no_load(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, {**payloads.TRAINER_RIDE, "icu_ftp": None}, STEADY)

    compute_missing(engine)

    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts == pytest.approx(200.0)
    assert ride.load is None
    assert curve(engine, TRAINER_RIDE) is not None


def test_a_ride_shorter_than_thirty_seconds_has_a_curve_but_no_normalized_power(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, streams([300.0] * 20))

    compute_missing(engine)

    ride = activity(engine, TRAINER_RIDE)
    assert (ride.normalized_watts, ride.load) == (None, None)
    assert curve(engine, TRAINER_RIDE) == {
        5: 300.0,
        6: 300.0,
        8: 300.0,
        10: 300.0,
        12: 300.0,
        15: 300.0,
        20: 300.0,
    }


# --- which activities, and when again ----------------------------------------------------------


def test_an_activity_whose_streams_are_not_read_yet_waits(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    sync(engine, client, server, [payloads.TRAINER_RIDE])

    result = compute_missing(engine)

    # Not counted as pending either: there is nothing to compute from yet.
    assert result == ModelResult()
    assert activity(engine, TRAINER_RIDE).model_version is None


def test_a_second_pass_computes_nothing_and_writes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine)
    before = activity(engine, TRAINER_RIDE).updated_at

    result = compute_missing(engine)

    assert result == ModelResult()
    assert activity(engine, TRAINER_RIDE).updated_at == before


def test_streams_read_again_bring_new_numbers(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine)
    with engine.begin() as connection:
        # What the sync does when the recording itself changed.
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply(streams([100.0] * 60))
    fetch_missing_streams(engine, client, now=NOW + timedelta(hours=1))

    result = compute_missing(engine)

    assert result == ModelResult(computed=1)
    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts == pytest.approx(100.0)
    assert ride.load == pytest.approx(16.0)  # 1 x (100 / 250)^2 x 100
    stored = curve(engine, TRAINER_RIDE)
    assert stored is not None
    assert stored[60] == pytest.approx(100.0)


def test_a_ride_that_lost_its_power_loses_its_numbers_and_its_curve(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine)
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply([stream for stream in STEADY if stream["type"] != "watts"])
    fetch_missing_streams(engine, client, now=NOW + timedelta(hours=1))

    compute_missing(engine)

    ride = activity(engine, TRAINER_RIDE)
    assert (ride.normalized_watts, ride.load) == (None, None)
    assert curve(engine, TRAINER_RIDE) is None


def test_a_changed_ftp_brings_a_new_load_without_reading_streams_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine)
    server.requests.clear()

    # The threshold of that day was corrected in Intervals.icu.
    sync(engine, client, server, [{**payloads.TRAINER_RIDE, "icu_ftp": 200}])
    result = compute_missing(engine)

    assert result == ModelResult(computed=1)
    assert activity(engine, TRAINER_RIDE).load == pytest.approx(100.0)  # 1 x (200 / 200)^2 x 100
    assert activity(engine, TRAINER_RIDE).streams_fetched_at == NOW
    assert len(server.requests) == 3  # the sync's own three; no streams


def test_a_renamed_ride_keeps_its_numbers(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine)

    sync(engine, client, server, [{**payloads.TRAINER_RIDE, "name": "Sweet spot"}])

    assert compute_missing(engine) == ModelResult()
    assert activity(engine, TRAINER_RIDE).load == pytest.approx(64.0)


def test_new_formulas_compute_everything_again(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine)

    monkeypatch.setattr(compute, "MODEL_VERSION", compute.MODEL_VERSION + 1)
    result = compute_missing(engine)

    assert result == ModelResult(computed=1)
    assert activity(engine, TRAINER_RIDE).model_version == compute.MODEL_VERSION


def test_an_activity_marked_deleted_is_passed_over(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    sync(engine, client, server, [])  # gone from Intervals.icu

    assert compute_missing(engine) == ModelResult()
    assert activity(engine, TRAINER_RIDE).model_version is None


# --- bounded batches ---------------------------------------------------------------------------


def both_rides(engine: Engine, client: IntervalsClient, server: FakeIntervals) -> None:
    sync(engine, client, server, [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(STEADY)
    fetch_missing_streams(engine, client, now=NOW)


def test_a_batch_stops_at_its_activity_limit_newest_first_and_says_what_is_left(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    both_rides(engine, client, server)

    result = compute_missing(engine, max_activities=1)

    assert result == ModelResult(computed=1, pending=1)
    assert activity(engine, OUTDOOR_RIDE).model_version == compute.MODEL_VERSION
    assert activity(engine, TRAINER_RIDE).model_version is None


def test_a_batch_starts_no_activity_after_its_time_is_up(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    both_rides(engine, client, server)
    clock = itertools.count(start=0, step=10)

    result = compute_missing(engine, max_seconds=8, monotonic=lambda: float(next(clock)))

    assert result == ModelResult(computed=1, pending=1)


def test_only_one_batch_runs_at_a_time(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    with engine.connect() as other:
        other.execute(text("select pg_advisory_xact_lock(hashtext('athlete-model'))"))

        with pytest.raises(ModelAlreadyRunning):
            compute_missing(engine)

    assert activity(engine, TRAINER_RIDE).model_version is None
