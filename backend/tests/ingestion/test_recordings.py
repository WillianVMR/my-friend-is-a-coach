"""A recording read from a file, stored as an activity (step G4 of the Garmin connection).

Every file is invented (`fit_files.py`).
"""

import math
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, func, inspect, select
from sqlalchemy.orm import Session

from app.db.models import Activity, ActivityLap, ActivityStream, Athlete
from app.ingestion.encoding import decode_samples
from app.ingestion.fit import Lap, Recording, read_fit
from app.ingestion.origin import FILE
from app.ingestion.recordings import store_recording
from tests.ingestion.fit_files import (
    LATITUDE,
    LONGITUDE,
    SERIAL_NUMBER,
    START,
    after,
    pool_swim,
    ride,
    run,
    triathlon,
)

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
ORIGIN_ID = f"{'0123456789abcdef' * 4}:1"


@pytest.fixture
def athlete_id(engine: Engine) -> uuid.UUID:
    return an_athlete(engine)


def an_athlete(engine: Engine) -> uuid.UUID:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        return athlete.id


def the_one(data: bytes) -> Recording:
    (recording,) = read_fit(data, "America/Sao_Paulo")
    return recording


def store(
    engine: Engine,
    athlete_id: uuid.UUID,
    recording: Recording,
    *,
    origin_id: str = ORIGIN_ID,
    now: datetime = NOW,
) -> tuple[uuid.UUID, bool]:
    with Session(engine) as session, session.begin():
        activity, created = store_recording(
            session,
            session.get_one(Athlete, athlete_id),
            recording,
            origin=FILE,
            origin_id=origin_id,
            now=now,
        )
        return activity.id, created


def stored(engine: Engine, activity_id: uuid.UUID) -> Activity:
    with Session(engine) as session:
        return session.get_one(Activity, activity_id)


def values_of(row: Any) -> dict[str, Any]:
    return {column.key: getattr(row, column.key) for column in inspect(type(row)).column_attrs}


def channels(engine: Engine, activity_id: uuid.UUID) -> dict[str, list[float | None]]:
    with Session(engine) as session:
        rows = session.scalars(
            select(ActivityStream).where(ActivityStream.activity_id == activity_id)
        ).all()
    assert all(row.sample_count == len(decode_samples(row.data)) for row in rows)
    return {
        row.channel: [None if math.isnan(one) else one for one in decode_samples(row.data)]
        for row in rows
    }


def laps_of(engine: Engine, activity_id: uuid.UUID) -> list[tuple[Any, ...]]:
    with Session(engine) as session:
        return [
            (
                row.position,
                row.kind,
                row.distance_m,
                row.moving_seconds,
                row.elapsed_seconds,
                row.first_sample,
                row.last_sample,
            )
            for row in session.scalars(
                select(ActivityLap)
                .where(ActivityLap.activity_id == activity_id)
                .order_by(ActivityLap.position)
            )
        ]


# What is stored of the three, worked out by hand from `fit_files`.
RIDE: dict[str, Any] = {
    "sport": "bike",
    "type": "Ride",
    # From the first sample to the last, at eleven seconds. The step of five counts whole.
    "moving_seconds": 11,
    "elapsed_seconds": 11,
    "distance_m": 40.75,
    "average_watts": 183,
    "average_heartrate": 124,
    "average_temp": 19.0,
    # The mean of its eight samples: 335.6 over 8.
    "average_altitude": pytest.approx(41.95),
    "measured_power": True,
    "pool_length_m": None,
    "laps_fetched_at": None,
}
RUN: dict[str, Any] = {
    "sport": "run",
    "type": "Run",
    "moving_seconds": 6,
    "elapsed_seconds": 6,
    "distance_m": 21.0,
    "average_watts": None,
    # The mean of 140 to 146.
    "average_heartrate": 143,
    # Its file has neither, and the next one's neither.
    "average_temp": None,
    "average_altitude": None,
    "measured_power": False,
    "pool_length_m": None,
    "laps_fetched_at": None,
}
SWIM: dict[str, Any] = {
    "sport": "swim",
    "type": "Swim",
    # The last sample is at 810 seconds, and 50 of them are rest.
    "moving_seconds": 760,
    "elapsed_seconds": 810,
    "distance_m": 800.0,
    "average_watts": None,
    "average_heartrate": 130,
    "measured_power": False,
    "pool_length_m": 25.0,
    "laps_fetched_at": NOW,
}


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param(ride(), RIDE, id="ride"),
        pytest.param(run(), RUN, id="run"),
        pytest.param(pool_swim(), SWIM, id="pool swim"),
    ],
)
def test_what_the_file_says_is_stored_and_nothing_of_intervals_icu(
    engine: Engine, athlete_id: uuid.UUID, data: bytes, expected: dict[str, Any]
) -> None:
    recording = the_one(data)

    activity_id, created = store(engine, athlete_id, recording)

    assert created
    assert recording.device is not None
    filled = {
        name: value
        for name, value in values_of(stored(engine, activity_id)).items()
        if value is not None and name not in ("created_at", "updated_at")
    }
    # Every other column is empty: the `intervals_` ones, `name`, `source`, `external_id`, the
    # weather's temperature, and our own numbers, which the pass still has to work out.
    assert filled == {
        "id": activity_id,
        "athlete_id": athlete_id,
        "origin": "file",
        "origin_id": ORIGIN_ID,
        "start_time": START,
        "local_date": date(2026, 5, 10),
        "indoor": False,
        "device_name": recording.device,
        "raw": {"created": NOW.isoformat()},
        "streams_fetched_at": NOW,
        "is_canonical": True,
        **{name: value for name, value in expected.items() if value is not None},
    }


def test_the_channels_read_back_as_they_were_recorded(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    recording = the_one(ride())

    activity_id, _ = store(engine, athlete_id, recording)

    assert channels(engine, activity_id) == recording.channels
    assert recording.channels == {
        "time": [0, 1, 2, 3, 4, 9, 10, 11],
        "power": [180, 210, None, 230, 0, 200, 220, 240],
        "heart_rate": [121, 123, 125, None, 131, 118, 120, 127],
        "cadence": [84, 86, 88, 90, 0, 80, 85, 91],
        "speed": [5.0, 6.25, 7.5, 7.5, 7.0, 2.0, 4.5, 6.0],
        "distance": [0.0, 6.25, 13.75, 21.25, 28.25, 30.25, 34.75, 40.75],
        "altitude": pytest.approx([41.2, 41.4, 41.8, 42.0, 42.0, 42.2, 42.4, 42.6]),
    }


def test_a_swims_laps_are_stored_in_their_order(engine: Engine, athlete_id: uuid.UUID) -> None:
    activity_id, _ = store(engine, athlete_id, the_one(pool_swim()))

    # A sample every five seconds, so a lap from second 400 begins at sample 80.
    assert laps_of(engine, activity_id) == [
        (0, "work", 400.0, 400, 400, 0, 79),
        (1, "recovery", 0.0, 30, 30, 80, 85),
        (2, "work", 200.0, 180, 180, 86, 121),
        (3, "recovery", 0.0, 20, 20, 122, 125),
        (4, "work", 200.0, 185, 185, 126, 162),
    ]


def test_a_laps_times_are_stored_in_whole_seconds(engine: Engine, athlete_id: uuid.UUID) -> None:
    given = (
        Lap("work", 100.0, 91.4, 92.6, 0, 18),
        Lap("recovery", None, None, None, None, None),
    )
    swim = replace(the_one(pool_swim()), laps=given)

    activity_id, _ = store(engine, athlete_id, swim)

    assert laps_of(engine, activity_id) == [
        (0, "work", 100.0, 91, 93, 0, 18),
        (1, "recovery", None, None, None, None, None),
    ]


def test_a_triathlon_is_an_activity_for_each_sport(engine: Engine, athlete_id: uuid.UUID) -> None:
    recordings = read_fit(triathlon(), "America/Sao_Paulo")

    ids = [
        store(engine, athlete_id, recording, origin_id=f"the-file:{place}")
        for place, recording in enumerate(recordings, start=1)
    ]

    assert [created for _, created in ids] == [True] * 3
    rows = [stored(engine, activity_id) for activity_id, _ in ids]
    assert [(row.origin_id, row.type, row.start_time, row.average_heartrate) for row in rows] == [
        ("the-file:1", "OpenWaterSwim", START, 150),
        ("the-file:2", "Ride", after(15), 140),
        ("the-file:3", "Run", after(30), 160),
    ]
    # Only a swim in a pool has laps to read.
    assert [row.laps_fetched_at for row in rows] == [None] * 3


def test_a_recording_with_no_sample_is_stored_with_no_channel(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    activity_id, created = store(engine, athlete_id, replace(the_one(run()), channels={}))

    assert created
    assert channels(engine, activity_id) == {}
    assert stored(engine, activity_id).streams_fetched_at == NOW


def test_the_same_recording_twice_writes_nothing(engine: Engine, athlete_id: uuid.UUID) -> None:
    swim = the_one(pool_swim())
    first, _ = store(engine, athlete_id, swim)

    def everything() -> list[dict[str, Any]]:
        with Session(engine) as session:
            return [
                values_of(row)
                for table in (Activity, ActivityStream, ActivityLap)
                for row in session.scalars(select(table).order_by(table.id))
            ]

    before = everything()
    assert store(engine, athlete_id, swim, now=LATER) == (first, False)

    # The time each row was last changed is among them.
    assert everything() == before


def test_another_athletes_upload_of_the_same_file_is_their_own(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    other = an_athlete(engine)
    first, _ = store(engine, athlete_id, the_one(ride()))

    second, created = store(engine, other, the_one(ride()))

    assert created
    assert second != first
    assert stored(engine, second).athlete_id == other


def test_the_caller_owns_the_transaction(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as session:
        store_recording(
            session,
            session.get_one(Athlete, athlete_id),
            the_one(pool_swim()),
            origin=FILE,
            origin_id=ORIGIN_ID,
            now=NOW,
        )
        session.rollback()

        for table in (Activity, ActivityStream, ActivityLap):
            assert session.scalar(select(func.count()).select_from(table)) == 0


def test_no_position_and_no_serial_number_is_in_any_column(
    engine: Engine, athlete_id: uuid.UUID
) -> None:
    activity_id, _ = store(engine, athlete_id, the_one(ride()))

    row = repr(values_of(stored(engine, activity_id)))
    samples = {one for channel in channels(engine, activity_id).values() for one in channel}
    for secret in (LATITUDE, LONGITUDE):
        degrees = secret * 180 / 2**31
        assert str(abs(secret)) not in row
        assert f"{abs(degrees):.3f}" not in row
        assert samples.isdisjoint({secret, degrees})
    assert str(SERIAL_NUMBER) not in row
