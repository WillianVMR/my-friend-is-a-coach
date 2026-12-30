"""Streams of activities that do not have them yet (spec 6 and 7.2)."""

import itertools
import math
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.db.locks import wait_for_lock
from app.db.models import Activity, ActivityStream
from app.ingestion.encoding import decode_samples
from app.ingestion.intervals import IntervalsClient, IntervalsUnavailable
from app.ingestion.streams import (
    StreamsAlreadyRunning,
    StreamsResult,
    fetch_missing_streams,
    without_recording,
)
from app.ingestion.sync import reconcile
from tests.accounts import whose
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals
from tests.ingestion.fit_files import run
from tests.ingestion.test_recordings import store as store_upload
from tests.ingestion.test_recordings import the_one
from tests.ingestion.uploads import add_upload

pytestmark = pytest.mark.db

# Noon on 22 November in São Paulo; the streams are read an hour later.
NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
TRAINER_RIDE = "i100001"  # 21 November
OUTDOOR_RIDE = "i100002"  # 22 November, so the newer of the two
RIDES = [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE]


def store(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, activities: list[dict[str, Any]]
) -> None:
    """Sync these activities into the database, then forget the requests it took."""
    server.reply(payloads.ATHLETE)
    server.reply(activities)
    server.reply([])
    with Session(engine) as session, session.begin():
        reconcile(session, client, whose(session), now=NOW)
    server.requests.clear()


def fetch(engine: Engine, client: IntervalsClient, **limits: Any) -> StreamsResult:
    return fetch_missing_streams(engine, client, whose(engine), now=LATER, **limits)


def activity(engine: Engine, intervals_id: str) -> Activity:
    with Session(engine) as session:
        return session.scalars(select(Activity).where(Activity.intervals_id == intervals_id)).one()


def stream_rows(engine: Engine, intervals_id: str) -> dict[str, ActivityStream]:
    with Session(engine) as session:
        rows = session.scalars(
            select(ActivityStream).join(Activity).where(Activity.intervals_id == intervals_id)
        ).all()
    return {row.channel: row for row in rows}


def channels(engine: Engine, intervals_id: str) -> dict[str, list[float]]:
    return {
        name: decode_samples(row.data) for name, row in stream_rows(engine, intervals_id).items()
    }


def asked_about(server: FakeIntervals) -> list[str]:
    return [request.url.path.split("/")[-2] for request in server.requests]


# --- what is stored -----------------------------------------------------------------------


def test_the_streams_of_an_activity_are_stored_sample_for_sample(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    result = fetch(engine, client)

    assert result == StreamsResult(fetched=1, failed=0, pending=0)
    stored = channels(engine, TRAINER_RIDE)
    # The pause stays visible as the jump from 2 to 63 seconds.
    assert stored["time"] == [0, 1, 2, 63, 64]
    assert stored["heart_rate"] == [100, 101, 103, 104, 106]
    assert stored["cadence"] == [0, 80, 85, 86, 88]
    assert stored["speed"] == [0.0, 5.21, 7.4, 7.9, 8.333]
    assert stored["distance"] == [0.0, 5.2, 12.6, 20.5, 28.83]
    assert stored["altitude"] == [12.0, 12.0, 12.2, 12.4, 12.4]


def test_a_missing_sample_keeps_its_place(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    fetch(engine, client)

    power = channels(engine, TRAINER_RIDE)["power"]
    assert power[:3] == [0, 120, 180]
    assert math.isnan(power[3])
    assert power[4] == 200


def test_every_channel_records_how_many_samples_it_has(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    fetch(engine, client)

    assert {row.sample_count for row in stream_rows(engine, TRAINER_RIDE).values()} == {5}


def test_positions_and_channels_nothing_uses_are_not_stored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # The reply here also holds torque, temperature and positions.
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    fetch(engine, client)

    assert set(stream_rows(engine, TRAINER_RIDE)) == {
        "time",
        "power",
        "heart_rate",
        "cadence",
        "speed",
        "distance",
        "altitude",
    }


def test_only_the_channels_that_are_kept_are_asked_for(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    fetch(engine, client)

    request = server.last_request
    assert request.url.path == "/api/v1/activity/i100001/streams"
    assert dict(request.url.params) == {
        "types": "time,watts,heartrate,cadence,velocity_smooth,distance,altitude"
    }


def test_a_channel_without_a_single_sample_is_not_stored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(
        [
            {"type": "time", "data": [0, 1]},
            {"type": "watts", "data": [None, None]},
            {"type": "cadence", "data": []},
        ]
    )

    fetch(engine, client)

    assert set(stream_rows(engine, TRAINER_RIDE)) == {"time"}


# --- which activities, and in what order ----------------------------------------------------


def test_the_activity_remembers_when_its_streams_were_read(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    assert activity(engine, TRAINER_RIDE).streams_fetched_at is None
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    fetch(engine, client)

    assert activity(engine, TRAINER_RIDE).streams_fetched_at == LATER


def test_a_second_batch_asks_for_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)
    fetch(engine, client)
    before = {name: row.updated_at for name, row in stream_rows(engine, TRAINER_RIDE).items()}
    server.requests.clear()

    result = fetch(engine, client)

    assert result == StreamsResult()
    assert server.requests == []
    after = {name: row.updated_at for name, row in stream_rows(engine, TRAINER_RIDE).items()}
    assert after == before


def test_the_newest_activity_comes_first(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    result = fetch(engine, client)

    assert result == StreamsResult(fetched=2)
    assert asked_about(server) == [OUTDOOR_RIDE, TRAINER_RIDE]
    assert set(channels(engine, OUTDOOR_RIDE)) == {
        "time",
        "heart_rate",
        "speed",
        "distance",
        "altitude",
    }
    # Uneven steps, as the watch records them.
    assert channels(engine, OUTDOOR_RIDE)["time"] == [0, 3, 9, 10, 16]


def test_an_activity_with_no_streams_is_not_asked_about_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply([])

    first = fetch(engine, client)
    server.requests.clear()
    second = fetch(engine, client)

    assert first == StreamsResult(fetched=1)
    assert stream_rows(engine, TRAINER_RIDE) == {}
    assert activity(engine, TRAINER_RIDE).streams_fetched_at == LATER
    assert second == StreamsResult()
    assert server.requests == []


def test_an_activity_marked_deleted_is_passed_over(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    store(engine, client, server, [payloads.OUTDOOR_RIDE])  # the trainer ride is gone
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)

    result = fetch(engine, client)

    assert result == StreamsResult(fetched=1)
    assert asked_about(server) == [OUTDOOR_RIDE]


# --- bounded batches ------------------------------------------------------------------------


def test_an_upload_is_never_asked_for(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [])
    add_upload(engine)

    assert fetch(engine, client) == StreamsResult()

    assert server.requests == []


def test_a_batch_stops_at_its_activity_limit_and_says_what_is_left(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)

    result = fetch(engine, client, max_activities=1)

    assert result == StreamsResult(fetched=1, pending=1)
    assert asked_about(server) == [OUTDOOR_RIDE]


def test_a_batch_starts_no_activity_after_its_time_is_up(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    # Each look at the clock finds it 25 seconds further on.
    clock = itertools.count(start=0, step=25)

    result = fetch(engine, client, max_seconds=20, monotonic=lambda: float(next(clock)))

    assert result == StreamsResult(fetched=1, pending=1)


def test_the_next_batch_carries_on_where_the_last_one_stopped(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    fetch(engine, client, max_activities=1)
    server.requests.clear()
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    result = fetch(engine, client, max_activities=1)

    assert result == StreamsResult(fetched=1)
    assert asked_about(server) == [TRAINER_RIDE]


def test_only_one_batch_runs_at_a_time(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    with engine.connect() as other:
        # Another batch holds the lock while it works on an activity.
        wait_for_lock(other, "intervals-streams", whose(engine))

        with pytest.raises(StreamsAlreadyRunning):
            fetch(engine, client)

    assert server.requests == []


# --- failures -------------------------------------------------------------------------------


def test_a_failure_keeps_the_activities_already_done(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(status=503, text="down")

    with pytest.raises(IntervalsUnavailable):
        fetch(engine, client)

    # One activity, one transaction: the first is in, the second is still to do.
    assert set(channels(engine, OUTDOOR_RIDE)) >= {"time", "heart_rate"}
    assert activity(engine, OUTDOOR_RIDE).streams_fetched_at == LATER
    assert activity(engine, TRAINER_RIDE).streams_fetched_at is None
    assert stream_rows(engine, TRAINER_RIDE) == {}


def test_an_activity_whose_streams_are_refused_is_recorded_and_passed_over(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, RIDES)
    server.reply(status=404, text="heart rate 133 for Test Athlete")
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    result = fetch(engine, client)

    assert result == StreamsResult(fetched=1, failed=1)
    refused = activity(engine, OUTDOOR_RIDE)
    # The status only: never anything the reply said.
    assert refused.streams_error == "HTTP 404"
    assert refused.streams_fetched_at is None
    assert set(channels(engine, TRAINER_RIDE)) >= {"time", "power"}


def test_a_refused_activity_is_not_asked_about_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.OUTDOOR_RIDE])
    server.reply(status=404, text="gone")
    fetch(engine, client)
    server.requests.clear()

    result = fetch(engine, client)

    assert result == StreamsResult()
    assert server.requests == []


# --- reading streams again ----------------------------------------------------------------------


def test_streams_read_again_follow_what_intervals_has_now(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(payloads.TRAINER_RIDE_STREAMS)
    fetch(engine, client)
    before = stream_rows(engine, TRAINER_RIDE)
    with engine.begin() as connection:
        # What the sync does when the activity itself changed.
        connection.execute(update(Activity).values(streams_fetched_at=None))

    # The same recording with a power spike edited out and no altitude any more.
    edited = [
        {"type": "watts", "data": [0, 120, 150, None, 200]} if stream["type"] == "watts" else stream
        for stream in payloads.TRAINER_RIDE_STREAMS
        if stream["type"] != "altitude"
    ]
    server.reply(edited)
    fetch(engine, client)

    after = stream_rows(engine, TRAINER_RIDE)
    assert "altitude" not in after
    assert decode_samples(after["power"].data)[2] == 150
    assert after["power"].id == before["power"].id
    # A channel that did not change is not written again.
    assert after["time"].updated_at == before["time"].updated_at


@pytest.mark.parametrize(
    "reply",
    [
        [],
        [{"type": "time", "data": []}, {"type": "watts", "data": [None, None]}],
        [{"type": "torque", "data": [0, 14, 20]}],
    ],
    ids=["no streams", "no samples", "nothing that is kept"],
)
def test_an_empty_reply_keeps_the_stored_channels(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, reply: list[dict[str, Any]]
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(payloads.TRAINER_RIDE_STREAMS)
    fetch(engine, client)
    before = {
        name: (row.data, row.updated_at) for name, row in stream_rows(engine, TRAINER_RIDE).items()
    }
    assert len(before) == 7
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))

    server.reply(reply)
    result = fetch(engine, client)

    assert result == StreamsResult(fetched=1)
    after = {
        name: (row.data, row.updated_at) for name, row in stream_rows(engine, TRAINER_RIDE).items()
    }
    assert after == before
    # Read, so it is not asked about again.
    assert activity(engine, TRAINER_RIDE).streams_fetched_at == LATER


# --- known to hold no recording -------------------------------------------------------------------


def known_to_hold_none(engine: Engine) -> bool:
    """What the condition says of the one activity there is, as a column and as a filter alike."""
    with Session(engine) as session:
        said = session.scalars(select(without_recording().label("none"))).one()
        kept = session.scalars(select(Activity.id).where(without_recording())).all()
        left = session.scalars(select(Activity.id).where(~without_recording())).all()
    assert (len(kept), len(left)) == ((1, 0) if said else (0, 1))
    return said


def test_a_recording_not_asked_for_yet_is_not_known_to_be_missing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])

    assert not known_to_hold_none(engine)


def test_a_recording_that_was_read_is_held(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply([{"type": "time", "data": [0, 1, 2]}])
    fetch(engine, client)

    assert set(stream_rows(engine, TRAINER_RIDE)) == {"time"}
    assert not known_to_hold_none(engine)


def test_a_recording_read_and_empty_is_none(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply([])
    fetch(engine, client)

    assert known_to_hold_none(engine)


def test_a_recording_that_was_refused_is_none(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(status=404, text="gone")
    fetch(engine, client)

    assert known_to_hold_none(engine)


def test_a_refusal_counts_whatever_older_samples_are_stored(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.TRAINER_RIDE])
    server.reply(payloads.TRAINER_RIDE_STREAMS)
    fetch(engine, client)
    with engine.begin() as connection:
        # What the sync does when the activity itself changed.
        connection.execute(update(Activity).values(streams_fetched_at=None))
    assert not known_to_hold_none(engine)

    server.reply(status=404, text="gone")
    fetch(engine, client)

    assert len(stream_rows(engine, TRAINER_RIDE)) == 7
    assert known_to_hold_none(engine)


def test_an_upload_holds_its_recording(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [])
    athlete_id = whose(engine)
    assert athlete_id is not None
    store_upload(engine, athlete_id, the_one(run()))

    assert not known_to_hold_none(engine)
