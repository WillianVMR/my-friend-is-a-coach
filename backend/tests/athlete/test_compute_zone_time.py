"""The pass stores a ride's time at each power and a run's at each speed (spec 4.3, 8.1).

What the times are is `app.athlete.zone_time`'s, tested on its own. Here: which activities
get them, from which streams, and what is written when. The recordings are steady wherever
the window does not matter, so these tests hold whatever the windows are settled at.
"""

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event, update
from sqlalchemy.orm import Session

from app.athlete import compute
from app.athlete.compute import ModelResult, compute_missing
from app.db.models import Activity, Athlete
from app.ingestion.encoding import decode_samples
from app.ingestion.fit import read_fit
from app.ingestion.intervals import IntervalsClient
from app.ingestion.origin import FILE
from app.ingestion.recordings import store_recording
from app.ingestion.streams import fetch_missing_streams
from tests.accounts import an_athlete, whose
from tests.athlete.test_compute import (
    CLIMB,
    EASY_RUN,
    NOW,
    OUTDOOR_RIDE,
    STEADY,
    TRAINER_RIDE,
    UP_010,
    activity,
    store,
    streams,
    sync,
)
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals
from tests.ingestion.fit_files import run

pytestmark = pytest.mark.db

POOL_SWIM = "i100004"

# The climb of `test_compute`, ten minutes at 3 m/s up a steady 10%, with its speed.
SPEED: dict[str, Any] = {"type": "velocity_smooth", "data": [3.0] * 601}
CLIMB_WITH_SPEED = [*CLIMB, SPEED]
# 3 m/s is item 300, a hundredth of a metre per second an item. On the climb each sample
# is worth 3 x 5.968214 / 3.6 = 4.9735 m/s on the flat: item 497.
AS_RECORDED = {300: 600.0}
ON_THE_FLAT = {497: 600.0}


def times(engine: Engine, intervals_id: str, column: str) -> dict[int, float] | None:
    """The stored seconds by item, the items without time left out; None when NULL."""
    stored = getattr(activity(engine, intervals_id), column)
    if stored is None:
        return None
    return {item: seconds for item, seconds in enumerate(decode_samples(stored)) if seconds}


def read_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, reply: list[dict[str, Any]]
) -> None:
    """The one stored activity's streams, fetched again with this answer."""
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply(reply)
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))


# --- a ride's time at each power ---------------------------------------------------------------


def test_a_ride_with_measured_power_gets_its_time_at_each_power(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)

    compute_missing(engine, whose(engine))

    # A minute at 200 W, a second a sample; the last sample stands for none.
    assert times(engine, TRAINER_RIDE, "power_time") == {200: 59.0}
    assert activity(engine, TRAINER_RIDE).speed_time is None


def test_power_recorded_at_uneven_steps_counts_though_it_has_no_normalized_power(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    uneven = streams([200.0] * 60, time=list(range(0, 300, 5)))
    store(engine, client, server, payloads.TRAINER_RIDE, uneven)

    compute_missing(engine, whose(engine))

    # 59 steps of 5 s.
    assert times(engine, TRAINER_RIDE, "power_time") == {200: 295.0}
    assert activity(engine, TRAINER_RIDE).normalized_watts is None


def test_a_ride_leaves_out_the_seconds_its_distance_stands_still(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    distance = {"type": "distance", "data": [0.0, 8.0, 16.0, 16.0, 16.0, 24.0]}
    store(engine, client, server, payloads.TRAINER_RIDE, [*streams([200.0] * 6), distance])

    compute_missing(engine, whose(engine))

    # Samples 0, 1 and 2, a second each: 3 and 4 stand still, the last stands for none.
    assert times(engine, TRAINER_RIDE, "power_time") == {200: 3.0}


@pytest.mark.parametrize(
    ("window", "expected"),
    [
        # The last sample stands for no time.
        (None, {100: 1.0, 200: 2.0}),
        # The mean of a sample and the one before it: 100, 150 and 200 W.
        (2.0, {100: 1.0, 150: 1.0, 200: 1.0}),
    ],
)
def test_the_power_is_averaged_over_the_window_settled_for_it(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
    window: float | None,
    expected: dict[int, float],
) -> None:
    monkeypatch.setattr(compute, "POWER_WINDOW_SECONDS", window)
    store(engine, client, server, payloads.TRAINER_RIDE, streams([100.0, 200.0, 200.0, 300.0]))

    compute_missing(engine, whose(engine))

    assert times(engine, TRAINER_RIDE, "power_time") == expected


def test_power_samples_none_of_which_counts_store_no_time_at_any_power(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, streams([-5.0] * 3))

    compute_missing(engine, whose(engine))

    # Worked out: the empty list, not NULL.
    stored = activity(engine, TRAINER_RIDE).power_time
    assert stored is not None
    assert decode_samples(stored) == []


@pytest.mark.parametrize(
    ("change", "recording"),
    [
        pytest.param({"device_watts": False}, STEADY, id="estimated power"),
        pytest.param({"type": "VirtualRun"}, STEADY, id="power measured on a run"),
        pytest.param({}, [STEADY[0], STEADY[2]], id="no power stream"),
        pytest.param({}, STEADY[1:], id="no time stream"),
    ],
)
def test_any_other_power_brings_no_time_at_each_power(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    change: dict[str, Any],
    recording: list[dict[str, Any]],
) -> None:
    store(engine, client, server, {**payloads.TRAINER_RIDE, **change}, recording)

    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)

    assert activity(engine, TRAINER_RIDE).power_time is None


# --- a run's time at each speed ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("trainer", "recording", "expected"),
    [
        pytest.param(False, CLIMB_WITH_SPEED, ON_THE_FLAT, id="outdoors"),
        pytest.param(None, CLIMB_WITH_SPEED, ON_THE_FLAT, id="its place not known"),
        pytest.param(True, CLIMB_WITH_SPEED, AS_RECORDED, id="indoors"),
        pytest.param(False, [CLIMB[0], CLIMB[1], SPEED], AS_RECORDED, id="no altitude"),
        pytest.param(False, [CLIMB[0], CLIMB[2], SPEED], AS_RECORDED, id="no distance"),
        # Ten seconds, 30 m: less than one window of the slope, so no ratio is known.
        pytest.param(
            False,
            [{**stream, "data": stream["data"][:11]} for stream in CLIMB_WITH_SPEED],
            {300: 10.0},
            id="too short for a slope",
        ),
    ],
)
def test_a_run_gets_its_time_at_each_speed_worth_its_slope_outdoors(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    trainer: bool | None,
    recording: list[dict[str, Any]],
    expected: dict[int, float],
) -> None:
    store(engine, client, server, {**payloads.EASY_RUN, "trainer": trainer}, recording)

    compute_missing(engine, whose(engine))

    assert round(3 * UP_010, 2) == 4.97
    assert times(engine, EASY_RUN, "speed_time") == expected
    assert activity(engine, EASY_RUN).power_time is None


@pytest.mark.parametrize(
    ("window", "expected"),
    [(None, {200: 1.0, 300: 2.0}), (2.0, {200: 1.0, 250: 1.0, 300: 1.0})],
)
def test_the_speed_is_averaged_over_the_window_settled_for_it(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
    window: float | None,
    expected: dict[int, float],
) -> None:
    monkeypatch.setattr(compute, "SPEED_WINDOW_SECONDS", window)
    recording = [
        {"type": "time", "data": [0, 1, 2, 3]},
        {"type": "velocity_smooth", "data": [2.0, 3.0, 3.0, 4.0]},
    ]
    store(engine, client, server, payloads.EASY_RUN, recording)

    compute_missing(engine, whose(engine))

    assert times(engine, EASY_RUN, "speed_time") == expected


@pytest.mark.parametrize(
    ("payload", "intervals_id", "recording"),
    [
        pytest.param(payloads.EASY_RUN, EASY_RUN, CLIMB, id="a run with no speed stream"),
        pytest.param(payloads.EASY_RUN, EASY_RUN, [SPEED], id="a run with no time stream"),
        pytest.param(payloads.POOL_SWIM, POOL_SWIM, CLIMB_WITH_SPEED, id="a swim"),
        pytest.param(payloads.OUTDOOR_RIDE, OUTDOOR_RIDE, CLIMB_WITH_SPEED, id="a ride"),
    ],
)
def test_any_other_activity_has_neither_time(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    payload: dict[str, Any],
    intervals_id: str,
    recording: list[dict[str, Any]],
) -> None:
    store(engine, client, server, payload, recording)

    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)

    stored = activity(engine, intervals_id)
    assert (stored.power_time, stored.speed_time) == (None, None)


def test_an_uploaded_run_gets_its_time_at_each_speed_too(engine: Engine) -> None:
    athlete_id = an_athlete(engine, "Test Athlete")
    # Seven samples at 3.5 m/s, a second apart, with no altitude.
    (recording,) = read_fit(run(), "America/Sao_Paulo")
    with Session(engine) as session, session.begin():
        athlete = session.get_one(Athlete, athlete_id)
        uploaded, _ = store_recording(
            session, athlete, recording, origin=FILE, origin_id="a-made-up-file:1", now=NOW
        )
        activity_id = uploaded.id

    assert compute_missing(engine, athlete_id) == ModelResult(computed=1)

    with Session(engine) as session:
        stored = session.get_one(Activity, activity_id).speed_time
    assert stored is not None
    assert decode_samples(stored) == [0.0] * 350 + [6.0]


# --- when again, and what is written -----------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "intervals_id", "recording", "column"),
    [
        (payloads.TRAINER_RIDE, TRAINER_RIDE, STEADY, "power_time"),
        (payloads.EASY_RUN, EASY_RUN, CLIMB_WITH_SPEED, "speed_time"),
    ],
)
def test_the_same_recording_again_writes_no_time(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
    payload: dict[str, Any],
    intervals_id: str,
    recording: list[dict[str, Any]],
    column: str,
) -> None:
    store(engine, client, server, payload, recording)
    compute_missing(engine, whose(engine))
    first = activity(engine, intervals_id)

    assert compute_missing(engine, whose(engine)) == ModelResult()
    assert activity(engine, intervals_id).updated_at == first.updated_at

    updates: list[str] = []

    def watch(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        if statement.lower().startswith("update activity "):
            updates.append(statement)

    event.listen(engine, "before_cursor_execute", watch)
    monkeypatch.setattr(compute, "MODEL_VERSION", compute.MODEL_VERSION + 1)
    try:
        assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)
    finally:
        event.remove(engine, "before_cursor_execute", watch)

    # Done again: the version is written, and neither time.
    assert len(updates) == 1
    assert "model_version" in updates[0]
    assert "power_time" not in updates[0]
    assert "speed_time" not in updates[0]
    assert getattr(activity(engine, intervals_id), column) == getattr(first, column)


def test_an_activity_of_version_six_is_due_and_gets_its_time(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    with engine.begin() as connection:
        # As the version before left it: worked out, and no time at any power.
        connection.execute(update(Activity).values(model_version=6))

    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)

    assert times(engine, TRAINER_RIDE, "power_time") == {200: 59.0}


def test_a_ride_whose_power_is_no_longer_measured_loses_its_time_at_each_power(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine, whose(engine))
    assert activity(engine, TRAINER_RIDE).power_time is not None

    sync(engine, client, server, [{**payloads.TRAINER_RIDE, "device_watts": False}])

    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)
    assert activity(engine, TRAINER_RIDE).power_time is None


def test_a_run_that_lost_its_altitude_and_then_its_speed_follows(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.EASY_RUN, CLIMB_WITH_SPEED)
    compute_missing(engine, whose(engine))
    assert times(engine, EASY_RUN, "speed_time") == ON_THE_FLAT

    read_again(engine, client, server, [CLIMB[0], CLIMB[1], SPEED])
    compute_missing(engine, whose(engine))
    assert times(engine, EASY_RUN, "speed_time") == AS_RECORDED

    read_again(engine, client, server, CLIMB)
    compute_missing(engine, whose(engine))
    assert activity(engine, EASY_RUN).speed_time is None


def test_an_empty_streams_reply_leaves_the_time_at_each_power(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine, whose(engine))

    read_again(engine, client, server, [])

    # Worked out again, from the recording that stayed (spec 7.2).
    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)
    assert times(engine, TRAINER_RIDE, "power_time") == {200: 59.0}
