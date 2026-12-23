"""The laps of pool swims that do not have them yet (spec 6, 7.1 and 7.2; step A3 of stage 5).

Every swim and every interval is made up (`payloads.py`).
"""

import itertools
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from app.db.locks import wait_for_lock
from app.db.models import Activity, ActivityLap
from app.ingestion import laps
from app.ingestion.intervals import IntervalsClient, IntervalsUnavailable
from app.ingestion.laps import LapsAlreadyRunning, LapsResult, fetch_missing_laps, lap_kind
from app.ingestion.sync import reconcile
from tests.accounts import whose
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals
from tests.ingestion.uploads import add_upload

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
AS_LENGTHS = "i700001"  # 21 November, the newest pool swim
AS_SETS = "i700002"  # 19 November
ONE = "i700003"  # 17 November
NONE = "i700004"  # 15 November
REFUSED = "i700005"  # 13 November
OPEN_WATER = "i700006"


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


def fetch(engine: Engine, client: IntervalsClient, **limits: Any) -> LapsResult:
    return fetch_missing_laps(engine, client, whose(engine), now=LATER, **limits)


def activity(engine: Engine, intervals_id: str) -> Activity:
    with Session(engine) as session:
        return session.scalars(select(Activity).where(Activity.intervals_id == intervals_id)).one()


def lap_rows(engine: Engine, intervals_id: str) -> list[ActivityLap]:
    with Session(engine) as session:
        return list(
            session.scalars(
                select(ActivityLap)
                .join(Activity)
                .where(Activity.intervals_id == intervals_id)
                .order_by(ActivityLap.position)
            )
        )


def laps_of(engine: Engine, intervals_id: str) -> list[tuple[Any, ...]]:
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
        for row in lap_rows(engine, intervals_id)
    ]


def asked_about(server: FakeIntervals) -> list[str]:
    return [request.url.path.split("/")[-2] for request in server.requests]


# --- what is stored -------------------------------------------------------------------------


def test_a_pool_swims_sets_and_rests_are_stored_as_given_in_their_order(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_SETS])
    server.reply(payloads.INTERVALS_AS_SETS)

    result = fetch(engine, client)

    assert result == LapsResult(fetched=1, failed=0, pending=0)
    assert asked_about(server) == [AS_SETS]
    assert {request.method for request in server.requests} == {"GET"}
    # Each as the made-up payload has it: elapsed is moving + 7, the last
    # sample 13 + the whole seconds of moving time.
    assert laps_of(engine, AS_SETS) == [
        (0, "work", 400.0, 377.3, 384.3, 13, 390),
        (1, "recovery", 0.0, 0.0, 7.0, 13, 13),
        (2, "work", 200.0, 183.6, 190.6, 13, 196),
        (3, "recovery", 0.0, 0.0, 7.0, 13, 13),
        (4, "work", 400.0, 379.9, 386.9, 13, 392),
        (5, "recovery", 0.0, 0.0, 7.0, 13, 13),
        (6, "work", 450.0, 431.2, 438.2, 13, 444),
    ]
    stored = lap_rows(engine, AS_SETS)
    assert all(row.id.version == 7 for row in stored)
    assert activity(engine, AS_SETS).laps_fetched_at == LATER


def test_a_swim_with_no_interval_is_read_and_not_asked_about_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_NO_INTERVALS])
    server.reply(payloads.INTERVALS_NONE)
    assert fetch(engine, client) == LapsResult(fetched=1)
    server.requests.clear()

    assert fetch(engine, client) == LapsResult()
    assert server.requests == []
    assert lap_rows(engine, NONE) == []
    assert activity(engine, NONE).laps_fetched_at == LATER


def test_a_missing_value_is_stored_empty_and_an_unknown_kind_as_other(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_ONE_INTERVAL])
    server.reply(
        {
            "icu_intervals": [
                payloads.interval(None, 61.5, kind="WARMUP"),
                payloads.interval(None, None, kind=None),
                {"type": "RECOVERY", "distance": "a pool's width"},
            ]
        }
    )

    fetch(engine, client)

    assert laps_of(engine, ONE) == [
        (0, "other", None, 61.5, 68.5, 13, 74),
        (1, "other", None, None, None, 13, 13),
        (2, "recovery", None, None, None, None, None),
    ]


@pytest.mark.parametrize(
    ("given", "kind"),
    [
        ("WORK", "work"),
        ("RECOVERY", "recovery"),
        ("work", "other"),
        ("REST", "other"),
        (None, "other"),
    ],
)
def test_the_kind_of_a_lap(given: str | None, kind: str) -> None:
    assert lap_kind(given) == kind


# --- which swims ------------------------------------------------------------------------------


def test_only_pool_swims_that_count_are_asked_about_the_newest_first(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(
        engine,
        client,
        server,
        [
            payloads.OUTDOOR_RIDE,
            payloads.OPEN_WATER_SWIM,
            payloads.SWIM_ONE_INTERVAL,
            payloads.SWIM_LAPS_AS_SETS,
            payloads.SWIM_LAPS_AS_LENGTHS,
            payloads.EASY_RUN,
        ],
    )
    with engine.begin() as connection:
        # A copy set aside does not count, so its laps are not asked about.
        connection.execute(
            update(Activity).where(Activity.intervals_id == ONE).values(is_canonical=False)
        )
    server.reply(payloads.INTERVALS_AS_LENGTHS)
    server.reply(payloads.INTERVALS_AS_SETS)

    result = fetch(engine, client)

    assert result == LapsResult(fetched=2)
    assert asked_about(server) == [AS_LENGTHS, AS_SETS]
    assert activity(engine, OPEN_WATER).laps_fetched_at is None


def test_a_pool_swim_marked_deleted_is_passed_over(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_LENGTHS, payloads.SWIM_LAPS_AS_SETS])
    store(engine, client, server, [payloads.SWIM_LAPS_AS_LENGTHS])  # the sets swim is gone
    server.reply(payloads.INTERVALS_AS_LENGTHS)

    assert fetch(engine, client) == LapsResult(fetched=1)
    assert asked_about(server) == [AS_LENGTHS]


# --- bounded batches -------------------------------------------------------------------------


def test_an_upload_is_never_asked_for(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [])
    add_upload(engine, sport="swim", type="Swim")

    assert fetch(engine, client) == LapsResult()

    assert server.requests == []


def test_a_batch_stops_at_its_swim_limit_and_says_what_is_left(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_LENGTHS, payloads.SWIM_LAPS_AS_SETS])
    server.reply(payloads.INTERVALS_AS_LENGTHS)

    assert fetch(engine, client, max_activities=1) == LapsResult(fetched=1, pending=1)
    server.requests.clear()
    server.reply(payloads.INTERVALS_AS_SETS)

    assert fetch(engine, client, max_activities=1) == LapsResult(fetched=1)
    assert asked_about(server) == [AS_SETS]


def test_a_batch_starts_no_swim_after_its_time_is_up(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_LENGTHS, payloads.SWIM_LAPS_AS_SETS])
    server.reply(payloads.INTERVALS_AS_LENGTHS)
    # Each look at the clock finds it 25 seconds further on.
    clock = itertools.count(start=0, step=25)

    result = fetch(engine, client, max_seconds=20, monotonic=lambda: float(next(clock)))

    assert result == LapsResult(fetched=1, pending=1)


@pytest.mark.parametrize("left", [0.0, -3.5])
def test_a_batch_with_no_time_left_asks_about_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, left: float
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_LENGTHS])

    assert fetch(engine, client, max_seconds=left) == LapsResult(pending=1)
    assert server.requests == []


def test_only_one_batch_runs_at_a_time(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_LENGTHS])
    with engine.connect() as other:
        wait_for_lock(other, "intervals-laps", whose(engine))

        with pytest.raises(LapsAlreadyRunning):
            fetch(engine, client)

    assert server.requests == []


# --- failures --------------------------------------------------------------------------------


def test_a_refused_swim_is_remembered_by_its_status_and_not_asked_about_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_LENGTHS, payloads.SWIM_REFUSED])
    server.reply(payloads.INTERVALS_AS_LENGTHS)
    server.reply({"error": "Invented pool swim refused"}, status=404)

    assert fetch(engine, client) == LapsResult(fetched=1, failed=1)
    refused = activity(engine, REFUSED)
    # The status only: never anything the reply said.
    assert refused.laps_error == "HTTP 404"
    assert refused.laps_fetched_at is None
    server.requests.clear()

    assert fetch(engine, client) == LapsResult()
    assert server.requests == []
    with Session(engine) as session:
        assert (
            laps.count_pending(session, whose(session)),
            laps.count_refused(session, whose(session)),
        ) == (0, 1)


def test_a_failure_keeps_the_swims_already_done(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_LENGTHS, payloads.SWIM_LAPS_AS_SETS])
    server.reply(payloads.INTERVALS_AS_LENGTHS)
    server.reply(status=503, text="distance 450 for Invented pool swim")

    with pytest.raises(IntervalsUnavailable):
        fetch(engine, client)

    assert len(lap_rows(engine, AS_LENGTHS)) == 4
    assert activity(engine, AS_SETS).laps_fetched_at is None
    assert activity(engine, AS_SETS).laps_error is None
    assert lap_rows(engine, AS_SETS) == []


# --- reading laps again ---------------------------------------------------------------------


def read_again(engine: Engine) -> None:
    """What the sync does when a pool swim's record changed."""
    with engine.begin() as connection:
        connection.execute(update(Activity).values(laps_fetched_at=None))


def test_the_same_laps_read_again_write_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_SETS])
    server.reply(payloads.INTERVALS_AS_SETS)
    fetch(engine, client)
    before = [(row.id, row.updated_at) for row in lap_rows(engine, AS_SETS)]
    read_again(engine)
    server.reply(payloads.INTERVALS_AS_SETS)

    assert fetch(engine, client) == LapsResult(fetched=1)
    assert [(row.id, row.updated_at) for row in lap_rows(engine, AS_SETS)] == before


def test_an_empty_reply_keeps_the_stored_laps(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_SETS])
    server.reply(payloads.INTERVALS_AS_SETS)
    fetch(engine, client)
    rows = [(row.id, row.updated_at) for row in lap_rows(engine, AS_SETS)]
    values = laps_of(engine, AS_SETS)
    assert len(values) == 7
    read_again(engine)
    server.reply({**payloads.INTERVALS_AS_SETS, "icu_intervals": []})

    assert fetch(engine, client) == LapsResult(fetched=1)
    assert [(row.id, row.updated_at) for row in lap_rows(engine, AS_SETS)] == rows
    assert laps_of(engine, AS_SETS) == values
    # Read, so it is not asked about again.
    assert activity(engine, AS_SETS).laps_fetched_at == LATER


def test_laps_that_differ_replace_the_swims_rows_whole(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_SETS])
    server.reply(payloads.INTERVALS_AS_SETS)
    fetch(engine, client)
    before = {row.id for row in lap_rows(engine, AS_SETS)}
    read_again(engine)
    # The same swim with its last two intervals drawn as one.
    edited = {
        **payloads.INTERVALS_AS_SETS,
        "icu_intervals": [
            *payloads.INTERVALS_AS_SETS["icu_intervals"][:5],
            payloads.interval(450.0, 431.2, label="Invented set label"),
        ],
    }
    server.reply(edited)

    fetch(engine, client)

    after = lap_rows(engine, AS_SETS)
    assert [row.position for row in after] == [0, 1, 2, 3, 4, 5]
    assert after[5].distance_m == 450.0
    assert before.isdisjoint(row.id for row in after)
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ActivityLap)) == 6


# --- what the sync stores of a pool swim ------------------------------------------------------


def test_the_sync_stores_the_pool_length_as_a_number_or_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_SETS, payloads.SWIM_NO_INTERVALS])

    assert activity(engine, AS_SETS).pool_length_m == 25.0
    # "25m" is text, so nothing.
    assert activity(engine, NONE).pool_length_m is None


def test_a_second_sync_of_the_same_swims_changes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    swims = [payloads.SWIM_LAPS_AS_SETS, payloads.SWIM_NO_INTERVALS]
    store(engine, client, server, swims)
    server.reply(payloads.INTERVALS_AS_SETS)
    server.reply(payloads.INTERVALS_NONE)
    fetch(engine, client)

    server.reply(payloads.ATHLETE)
    server.reply(swims)
    server.reply([])
    with Session(engine) as session, session.begin():
        result = reconcile(session, client, whose(session), now=NOW)

    assert result.activities_unchanged == 2
    assert activity(engine, AS_SETS).laps_fetched_at == LATER


def test_a_swim_whose_pool_length_changed_has_its_laps_read_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, [payloads.SWIM_LAPS_AS_SETS, payloads.SWIM_REFUSED])
    server.reply(payloads.INTERVALS_AS_SETS)
    server.reply(status=404, text="gone")
    fetch(engine, client)

    # The athlete set the pool right: 25 m was 25 yards. The refused swim's
    # record changed too, so it gets another try.
    store(
        engine,
        client,
        server,
        [
            {**payloads.SWIM_LAPS_AS_SETS, "pool_length": 22.86},
            {**payloads.SWIM_REFUSED, "name": "Invented renamed swim"},
        ],
    )

    sets, refused = activity(engine, AS_SETS), activity(engine, REFUSED)
    assert (sets.pool_length_m, sets.laps_fetched_at) == (22.86, None)
    assert (refused.laps_error, refused.laps_fetched_at) == (None, None)
    with Session(engine) as session:
        assert laps.count_pending(session, whose(session)) == 2
