"""The pass stores a run's best efforts, as recorded and flat-equivalent (spec 8.3, 8.9)."""

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.athlete import compute
from app.athlete.compute import (
    POWER_CURVE,
    RUN_CURVE,
    RUN_FLAT_CURVE,
    ModelResult,
    compute_missing,
)
from app.db.models import Activity, ActivityCurve
from app.ingestion.intervals import IntervalsClient
from app.ingestion.streams import fetch_missing_streams
from tests.accounts import whose
from tests.athlete.test_compute import NOW, OUTDOOR_RIDE, STEADY, TRAINER_RIDE, store
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals

pytestmark = pytest.mark.db

EASY_RUN = "i100005"
UP_010 = 5.968214 / 3.6
# The durations ten minutes reach.
TEN_MINUTES = [180, 240, 300, 360, 420, 480, 600]


def climb(seconds: int = 600, *, altitude: bool = True) -> list[dict[str, Any]]:
    """Made-up streams of a run at 3 m/s up a steady 10% slope."""
    streams: list[dict[str, Any]] = [
        {"type": "time", "data": list(range(seconds + 1))},
        {"type": "distance", "data": [3.0 * s for s in range(seconds + 1)]},
    ]
    if altitude:
        streams.append({"type": "altitude", "data": [100.0 + 0.3 * s for s in range(seconds + 1)]})
    return streams


def curves(engine: Engine, intervals_id: str) -> dict[str, dict[int, float]]:
    with Session(engine) as session:
        rows = session.scalars(
            select(ActivityCurve).join(Activity).where(Activity.intervals_id == intervals_id)
        ).all()
    return {row.kind: dict(zip(row.durations, row.best_values, strict=True)) for row in rows}


def test_a_run_outdoors_gets_its_best_efforts_as_recorded_and_flat_equivalent(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.EASY_RUN, climb())

    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)

    stored = curves(engine, EASY_RUN)
    assert set(stored) == {RUN_CURVE, RUN_FLAT_CURVE}
    assert list(stored[RUN_CURVE]) == TEN_MINUTES
    assert stored[RUN_CURVE] == pytest.approx({d: 3.0 * d for d in TEN_MINUTES})
    assert stored[RUN_FLAT_CURVE] == pytest.approx({d: 3.0 * UP_010 * d for d in TEN_MINUTES})


def test_a_run_whose_place_is_not_known_counts_as_outdoors(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, {**payloads.EASY_RUN, "trainer": None}, climb())

    compute_missing(engine, whose(engine))

    assert set(curves(engine, EASY_RUN)) == {RUN_CURVE, RUN_FLAT_CURVE}


def test_a_run_indoors_gets_no_best_efforts(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, {**payloads.EASY_RUN, "trainer": True}, climb())

    compute_missing(engine, whose(engine))

    assert curves(engine, EASY_RUN) == {}


def test_a_run_without_altitude_gets_its_recorded_efforts_only(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.EASY_RUN, climb(altitude=False))

    compute_missing(engine, whose(engine))

    assert set(curves(engine, EASY_RUN)) == {RUN_CURVE}


def test_a_refused_recording_and_a_run_under_three_minutes_get_none(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    fallen = climb()
    fallen[1]["data"][300] = 0.0
    store(engine, client, server, payloads.EASY_RUN, fallen)
    compute_missing(engine, whose(engine))
    assert curves(engine, EASY_RUN) == {}

    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply(climb(170))
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))
    compute_missing(engine, whose(engine))
    assert curves(engine, EASY_RUN) == {}


def test_a_ride_gets_no_run_efforts(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine, whose(engine))
    assert set(curves(engine, TRAINER_RIDE)) == {POWER_CURVE}


def test_an_outdoor_ride_with_a_distance_gets_none_either(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.OUTDOOR_RIDE, climb())
    compute_missing(engine, whose(engine))
    assert curves(engine, OUTDOOR_RIDE) == {}


def test_a_run_computed_again_writes_nothing(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store(engine, client, server, payloads.EASY_RUN, climb())
    compute_missing(engine, whose(engine))

    def rows() -> list[tuple[object, ...]]:
        with Session(engine) as session:
            return [
                (row.id, row.kind, row.durations, row.best_values, row.updated_at)
                for row in session.scalars(select(ActivityCurve).order_by(ActivityCurve.kind))
            ]

    before = rows()
    assert compute_missing(engine, whose(engine)) == ModelResult()
    monkeypatch.setattr(compute, "MODEL_VERSION", compute.MODEL_VERSION + 1)
    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)

    assert rows() == before


def test_a_run_that_lost_its_altitude_loses_its_flat_equivalent_efforts(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.EASY_RUN, climb())
    compute_missing(engine, whose(engine))
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply(climb(altitude=False))
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    compute_missing(engine, whose(engine))

    assert set(curves(engine, EASY_RUN)) == {RUN_CURVE}
