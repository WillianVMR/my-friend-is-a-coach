"""Computing our numbers for the activities that still lack them (spec 8.2 and 8.5)."""

import itertools
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.athlete import compute
from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.compute import ModelAlreadyRunning, ModelResult, compute_missing
from app.db.locks import wait_for_lock
from app.db.models import Activity, ActivityCurve, ActivityFlag
from app.ingestion.encoding import decode_hr_time
from app.ingestion.intervals import IntervalsClient
from app.ingestion.streams import fetch_missing_streams
from app.ingestion.sync import reconcile
from tests.accounts import whose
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
        reconcile(session, client, whose(session), now=NOW)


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
    fetch_missing_streams(engine, client, whose(engine), now=NOW)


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


def test_a_trainer_ride_gets_its_normalized_power_and_curve_and_its_load_from_the_rebuild(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)

    result = compute_missing(engine, whose(engine))

    assert result == ModelResult(computed=1, pending=0)
    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts == pytest.approx(200.0)
    assert ride.model_version == compute.MODEL_VERSION
    stored = curve(engine, TRAINER_RIDE)
    assert stored is not None
    # A minute of riding: every duration up to 60 seconds, and nothing longer.
    assert list(stored) == [5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60]
    assert all(watts == pytest.approx(200.0) for watts in stored.values())
    # The load is not the pass's: it follows from the stored numbers.
    assert ride.load is None

    rebuild_activity_loads(engine, whose(engine))

    ride = activity(engine, TRAINER_RIDE)
    assert ride.load == pytest.approx(64.0)
    assert (ride.load_ftp, ride.load_ftp_source) == (250, "intervals")


def test_a_pause_in_the_recording_is_skipped(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Half a minute, a break of over a minute, half a minute. Counted as zero
    # watts, the break would pull normalized power far below 200.
    paused = streams([200.0] * 60, time=[*range(30), *range(100, 130)])
    store(engine, client, server, payloads.TRAINER_RIDE, paused)

    compute_missing(engine, whose(engine))

    assert activity(engine, TRAINER_RIDE).normalized_watts == pytest.approx(200.0)


def test_a_pause_counts_as_no_power_in_the_curve(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # The same ride as above. On the clock it lasts 130 seconds, and any 60 of
    # them hold some of the break: at best 30 s of riding out of 60.
    paused = streams([200.0] * 60, time=[*range(30), *range(100, 130)])
    store(engine, client, server, payloads.TRAINER_RIDE, paused)

    compute_missing(engine, whose(engine))

    stored = curve(engine, TRAINER_RIDE)
    assert stored is not None
    assert stored[30] == pytest.approx(200.0)
    assert stored[60] == pytest.approx(100.0)
    assert max(stored) == 120


def test_an_activity_without_power_gets_no_numbers_and_is_not_looked_at_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.OUTDOOR_RIDE, payloads.OUTDOOR_RIDE_STREAMS)

    first = compute_missing(engine, whose(engine))
    second = compute_missing(engine, whose(engine))

    assert first == ModelResult(computed=1)
    assert second == ModelResult()
    ride = activity(engine, OUTDOOR_RIDE)
    assert ride.normalized_watts is None
    assert ride.model_version == compute.MODEL_VERSION
    assert curve(engine, OUTDOOR_RIDE) is None


def test_power_that_was_not_measured_is_not_used(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    estimated = {**payloads.TRAINER_RIDE, "device_watts": False}
    store(engine, client, server, estimated, STEADY)

    compute_missing(engine, whose(engine))

    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts is None
    assert curve(engine, TRAINER_RIDE) is None


def test_power_measured_on_a_run_is_not_the_bike_models_business(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    run = {**payloads.TRAINER_RIDE, "type": "VirtualRun"}
    store(engine, client, server, run, STEADY)

    compute_missing(engine, whose(engine))

    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts is None
    assert curve(engine, TRAINER_RIDE) is None


def test_power_recorded_at_uneven_steps_is_not_used(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # The functions count samples as seconds, and these are five seconds apart.
    uneven = streams([200.0] * 60, time=list(range(0, 300, 5)))
    store(engine, client, server, payloads.TRAINER_RIDE, uneven)

    compute_missing(engine, whose(engine))

    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts is None
    assert curve(engine, TRAINER_RIDE) is None
    assert ride.model_version == compute.MODEL_VERSION


def test_a_ride_without_a_known_ftp_has_power_numbers_but_no_load(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, {**payloads.TRAINER_RIDE, "icu_ftp": None}, STEADY)

    compute_missing(engine, whose(engine))
    rebuild_activity_loads(engine, whose(engine))

    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts == pytest.approx(200.0)
    assert ride.load is None
    assert curve(engine, TRAINER_RIDE) is not None


def test_a_ride_shorter_than_thirty_seconds_has_a_curve_but_no_normalized_power(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, streams([300.0] * 20))

    compute_missing(engine, whose(engine))

    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts is None
    assert curve(engine, TRAINER_RIDE) == {
        5: 300.0,
        6: 300.0,
        8: 300.0,
        10: 300.0,
        12: 300.0,
        15: 300.0,
        20: 300.0,
    }


# --- what is flagged (spec 7.4) ----------------------------------------------------------------


def flags(engine: Engine, intervals_id: str) -> list[tuple[str, float, float]]:
    """The flags stored for one activity, in the order of its recording."""
    with Session(engine) as session:
        return [
            (flag.kind, flag.start_seconds, flag.end_seconds)
            for flag in session.scalars(
                select(ActivityFlag)
                .join(Activity)
                .where(Activity.intervals_id == intervals_id)
                .order_by(ActivityFlag.start_seconds, ActivityFlag.kind)
            )
        ]


def flag_ids(engine: Engine) -> set[uuid.UUID]:
    with Session(engine) as session:
        return set(session.scalars(select(ActivityFlag.id)))


def with_a_spike(*, seconds: int = 1) -> list[dict[str, Any]]:
    """A minute at 200 W with `seconds` of 5,000 W from its thirtieth second on."""
    watts = [200.0] * 60
    watts[30 : 30 + seconds] = [5000.0] * seconds
    return streams(watts)


def test_a_recording_without_a_fault_has_no_flag(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)

    compute_missing(engine, whose(engine))

    assert flags(engine, TRAINER_RIDE) == []


def test_a_power_spike_is_flagged_and_counts_as_no_power_in_the_curve(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, with_a_spike())

    compute_missing(engine, whose(engine))

    assert flags(engine, TRAINER_RIDE) == [("power_spike", 30.0, 30.0)]
    stored = curve(engine, TRAINER_RIDE)
    assert stored is not None
    # With the spike in it, the best five seconds would be (4 x 200 + 5000) / 5 = 1160.
    assert stored[5] == pytest.approx(200.0)
    # Over the whole minute the second of the spike counts as no power.
    assert stored[60] == pytest.approx(59 * 200 / 60)


def test_normalized_power_and_load_keep_a_spike_as_it_was_recorded(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, with_a_spike())

    compute_missing(engine, whose(engine))
    rebuild_activity_loads(engine, whose(engine))

    # Of the 31 half minutes in the ride, 30 hold the spike: (29 x 200 + 5000) / 30 = 360.
    expected = ((30 * 360.0**4 + 200.0**4) / 31) ** 0.25
    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts == pytest.approx(expected)
    assert ride.load == pytest.approx((expected / 250) ** 2 * 100)


def test_power_that_was_not_measured_is_not_checked_for_spikes(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    estimated = {**payloads.TRAINER_RIDE, "device_watts": False}
    store(engine, client, server, estimated, with_a_spike())

    compute_missing(engine, whose(engine))

    assert flags(engine, TRAINER_RIDE) == []


def test_a_heart_rate_dropout_is_flagged_on_an_activity_with_no_numbers_of_ours(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    dropped = [
        {"type": "time", "data": list(range(60))},
        {"type": "heartrate", "data": [120] * 20 + [0] * 15 + [120] * 25},
    ]
    store(engine, client, server, payloads.OUTDOOR_RIDE, dropped)

    compute_missing(engine, whose(engine))

    assert flags(engine, OUTDOOR_RIDE) == [("hr_dropout", 20.0, 34.0)]
    ride = activity(engine, OUTDOOR_RIDE)
    assert ride.normalized_watts is None
    assert ride.model_version == compute.MODEL_VERSION


def test_a_gap_is_flagged_where_the_distance_went_on_and_a_pause_is_not(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Two jumps of two minutes. Across the first the distance stands still;
    # across the second the athlete is a kilometre further.
    recording = [
        {"type": "time", "data": [*range(10), *range(130, 140), *range(260, 270)]},
        {"type": "heartrate", "data": [120] * 30},
        {
            "type": "distance",
            "data": [
                *[8.0 * second for second in range(10)],
                *[72.0 + 8.0 * second for second in range(10)],
                *[1144.0 + 8.0 * second for second in range(10)],
            ],
        },
    ]
    store(engine, client, server, payloads.OUTDOOR_RIDE, recording)

    compute_missing(engine, whose(engine))

    assert flags(engine, OUTDOOR_RIDE) == [("gap", 139.0, 260.0)]


def test_flags_that_still_hold_are_not_written_again(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, with_a_spike())
    compute_missing(engine, whose(engine))
    before = flag_ids(engine)

    # New formulas make the ride due again; its recording is what it was.
    monkeypatch.setattr(compute, "MODEL_VERSION", compute.MODEL_VERSION + 1)
    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)

    assert len(before) == 1
    assert flag_ids(engine) == before


def test_streams_read_again_take_their_flags_with_them(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, with_a_spike())
    compute_missing(engine, whose(engine))
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply(STEADY)
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    compute_missing(engine, whose(engine))

    assert flags(engine, TRAINER_RIDE) == []
    stored = curve(engine, TRAINER_RIDE)
    assert stored is not None
    assert stored[60] == pytest.approx(200.0)


def test_a_flag_whose_stretch_changed_is_replaced(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, with_a_spike())
    compute_missing(engine, whose(engine))
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    # The same start, a second longer.
    server.reply(with_a_spike(seconds=2))
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    compute_missing(engine, whose(engine))

    assert flags(engine, TRAINER_RIDE) == [("power_spike", 30.0, 31.0)]


def test_a_ride_that_lost_its_power_loses_its_power_spike(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, with_a_spike())
    compute_missing(engine, whose(engine))
    assert flags(engine, TRAINER_RIDE) == [("power_spike", 30.0, 30.0)]
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply([stream for stream in with_a_spike() if stream["type"] != "watts"])
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    compute_missing(engine, whose(engine))

    assert flags(engine, TRAINER_RIDE) == []


# --- the time at each heart rate ---------------------------------------------------------------


def hr_time(engine: Engine, intervals_id: str) -> list[float] | None:
    stored = activity(engine, intervals_id).hr_time
    return None if stored is None else decode_hr_time(stored)


def seconds_at(**beats: float) -> list[float]:
    """The time at each heart rate from `b<beat>=seconds`, as it is stored."""
    by_beat = {int(name[1:]): value for name, value in beats.items()}
    result = [0.0] * (max(by_beat) + 1)
    for beat, value in by_beat.items():
        result[beat] = value
    return result


def test_an_outdoor_ride_gets_its_time_at_each_heart_rate(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Samples at 0, 3, 9, 10 and 16 s, the distance rising at each: steps of
    # 3, 6, 1 and 6 s, and the last sample stands for none.
    store(engine, client, server, payloads.OUTDOOR_RIDE, payloads.OUTDOOR_RIDE_STREAMS)

    compute_missing(engine, whose(engine))

    assert hr_time(engine, OUTDOOR_RIDE) == seconds_at(b95=3.0, b99=6.0, b110=1.0, b112=6.0)
    # The time is the pass's; no load of ours comes from it here.
    assert activity(engine, OUTDOOR_RIDE).load is None


def test_a_trainer_ride_gets_its_time_at_each_heart_rate_beside_its_power_numbers(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)

    compute_missing(engine, whose(engine))

    # A minute at 120, a second a sample; the last sample stands for none.
    assert hr_time(engine, TRAINER_RIDE) == seconds_at(b120=59.0)
    assert activity(engine, TRAINER_RIDE).normalized_watts == pytest.approx(200.0)


def test_a_swims_rests_where_the_distance_stands_still_are_left_out(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    recording = [
        {"type": "time", "data": [0, 1, 2, 3, 4, 5]},
        {"type": "heartrate", "data": [130, 131, 120, 118, 140.5, 141]},
        {"type": "distance", "data": [0.0, 25.0, 25.0, 25.0, 50.0, 50.0]},
    ]
    store(engine, client, server, payloads.POOL_SWIM, recording)

    compute_missing(engine, whose(engine))

    # Samples 0, 1 and 4 count, a second each; 140.5 is put at 141.
    assert hr_time(engine, "i100004") == seconds_at(b130=1.0, b131=1.0, b141=1.0)


def test_a_run_without_a_distance_stream_counts_every_sample(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    recording = [
        {"type": "time", "data": [0, 1, 2, 30]},
        {"type": "heartrate", "data": [150, 150, 152, 152]},
    ]
    store(engine, client, server, payloads.EASY_RUN, recording)

    compute_missing(engine, whose(engine))

    # 1 + 1 s at 150, and 10 s at 152: the 28 s step is a pause, cut to 10.
    assert hr_time(engine, "i100005") == seconds_at(b150=2.0, b152=10.0)


def test_heart_rate_samples_none_of_which_counts_store_no_time_at_any_heart_rate(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    recording: list[dict[str, Any]] = [
        {"type": "time", "data": [0, 1, 2]},
        {"type": "heartrate", "data": [0, None, 20]},
    ]
    store(engine, client, server, payloads.OUTDOOR_RIDE, recording)

    compute_missing(engine, whose(engine))

    # Worked out: the empty list, not NULL.
    assert hr_time(engine, OUTDOOR_RIDE) == []


def test_an_activity_without_a_heart_rate_stream_has_no_time_at_any_heart_rate(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    recording = [{"type": "time", "data": [0, 1, 2]}, {"type": "watts", "data": [200] * 3}]
    store(engine, client, server, payloads.TRAINER_RIDE, recording)

    compute_missing(engine, whose(engine))

    ride = activity(engine, TRAINER_RIDE)
    assert ride.hr_time is None
    assert ride.model_version == compute.MODEL_VERSION


def test_an_activity_that_lost_its_heart_rate_loses_its_time_at_each_heart_rate(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.OUTDOOR_RIDE, payloads.OUTDOOR_RIDE_STREAMS)
    compute_missing(engine, whose(engine))
    assert hr_time(engine, OUTDOOR_RIDE) == seconds_at(b95=3.0, b99=6.0, b110=1.0, b112=6.0)
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply(
        [stream for stream in payloads.OUTDOOR_RIDE_STREAMS if stream["type"] != "heartrate"]
    )
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    compute_missing(engine, whose(engine))

    assert hr_time(engine, OUTDOOR_RIDE) is None


def test_an_empty_streams_reply_leaves_the_flags_and_the_time_at_each_heart_rate(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, with_a_spike())
    compute_missing(engine, whose(engine))
    before = flag_ids(engine)
    assert len(before) == 1
    assert hr_time(engine, TRAINER_RIDE) == seconds_at(b120=59.0)
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply([])
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    # Worked out again, from the recording that stayed (spec 7.2).
    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)

    assert flag_ids(engine) == before
    assert flags(engine, TRAINER_RIDE) == [("power_spike", 30.0, 30.0)]
    assert hr_time(engine, TRAINER_RIDE) == seconds_at(b120=59.0)


# --- the grade factor of a run --------------------------------------------------------------

EASY_RUN = "i100005"

# Made-up streams of a run: ten minutes at 3 m/s up a steady 10% slope. By the
# curve of `app.athlete.grade`, Cr(0.10) / 3.6 = 5.968214 / 3.6.
CLIMB = [
    {"type": "time", "data": list(range(601))},
    {"type": "distance", "data": [3.0 * s for s in range(601)]},
    {"type": "altitude", "data": [100.0 + 0.3 * s for s in range(601)]},
    {"type": "heartrate", "data": [150] * 601},
]
UP_010 = 5.968214 / 3.6


def test_a_run_outdoors_gets_its_grade_factor_and_its_load_reads_it(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.EASY_RUN, CLIMB)

    compute_missing(engine, whose(engine))
    rebuild_activity_loads(engine, whose(engine))

    run = activity(engine, EASY_RUN)
    assert run.grade_factor == pytest.approx(UP_010)
    assert run.model_version == compute.MODEL_VERSION
    # The load is worked out on the distance on the flat (step A1 of stage 5): 0.75 h
    # x (3 m/s x UP_010 / 4 m/s)^2 x 100, with Intervals.icu's threshold of 4 m/s.
    assert run.load == pytest.approx(0.75 * (3 * UP_010 / 4) ** 2 * 100)


def test_a_run_indoors_gets_no_grade_factor(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, {**payloads.EASY_RUN, "trainer": True}, CLIMB)

    compute_missing(engine, whose(engine))

    assert activity(engine, EASY_RUN).grade_factor is None


def test_a_run_whose_place_is_not_known_counts_as_outdoors(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, {**payloads.EASY_RUN, "trainer": None}, CLIMB)

    compute_missing(engine, whose(engine))

    assert activity(engine, EASY_RUN).grade_factor == pytest.approx(UP_010)


def test_a_run_without_an_altitude_stream_gets_no_grade_factor(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.EASY_RUN, CLIMB[:2] + CLIMB[3:])

    compute_missing(engine, whose(engine))

    run = activity(engine, EASY_RUN)
    assert run.grade_factor is None
    assert run.model_version == compute.MODEL_VERSION


def test_a_ride_gets_no_grade_factor(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.OUTDOOR_RIDE, CLIMB)

    compute_missing(engine, whose(engine))

    assert activity(engine, OUTDOOR_RIDE).grade_factor is None


def test_a_run_computed_again_writes_no_new_grade_factor(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store(engine, client, server, payloads.EASY_RUN, CLIMB)
    compute_missing(engine, whose(engine))
    first = activity(engine, EASY_RUN)

    assert compute_missing(engine, whose(engine)) == ModelResult()
    assert activity(engine, EASY_RUN).updated_at == first.updated_at

    written: list[object] = []
    real = compute._grade_factor

    def watched(one: Activity, channels: dict[str, list[float]]) -> float | None:
        factor = real(one, channels)
        written.append(factor)
        return factor

    monkeypatch.setattr(compute, "_grade_factor", watched)
    monkeypatch.setattr(compute, "MODEL_VERSION", compute.MODEL_VERSION + 1)
    compute_missing(engine, whose(engine))

    assert written == [first.grade_factor]
    assert activity(engine, EASY_RUN).grade_factor == first.grade_factor


@pytest.mark.parametrize(("before", "after"), [(False, True), (True, False)])
def test_a_run_whose_indoor_flag_changes_is_due_again_and_its_factor_follows(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, before: bool, after: bool
) -> None:
    store(engine, client, server, {**payloads.EASY_RUN, "trainer": before}, CLIMB)
    compute_missing(engine, whose(engine))

    sync(engine, client, server, [{**payloads.EASY_RUN, "trainer": after}])

    assert activity(engine, EASY_RUN).model_version is None
    assert compute_missing(engine, whose(engine)) == ModelResult(computed=1)
    factor = activity(engine, EASY_RUN).grade_factor
    assert factor is None if after else factor == pytest.approx(UP_010)


def test_a_run_that_lost_its_altitude_loses_its_grade_factor(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.EASY_RUN, CLIMB)
    compute_missing(engine, whose(engine))
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply(CLIMB[:2])
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    compute_missing(engine, whose(engine))

    assert activity(engine, EASY_RUN).grade_factor is None


# --- which activities, and when again ----------------------------------------------------------


def test_an_activity_whose_streams_are_not_read_yet_waits(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    sync(engine, client, server, [payloads.TRAINER_RIDE])

    result = compute_missing(engine, whose(engine))

    # Not counted as pending either: there is nothing to compute from yet.
    assert result == ModelResult()
    assert activity(engine, TRAINER_RIDE).model_version is None


def test_a_second_pass_computes_nothing_and_writes_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine, whose(engine))
    before = activity(engine, TRAINER_RIDE).updated_at

    result = compute_missing(engine, whose(engine))

    assert result == ModelResult()
    assert activity(engine, TRAINER_RIDE).updated_at == before


def test_streams_read_again_bring_new_numbers(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine, whose(engine))
    with engine.begin() as connection:
        # What the sync does when the recording itself changed.
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply(streams([100.0] * 60))
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    result = compute_missing(engine, whose(engine))
    rebuild_activity_loads(engine, whose(engine))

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
    compute_missing(engine, whose(engine))
    rebuild_activity_loads(engine, whose(engine))
    assert activity(engine, TRAINER_RIDE).load is not None
    with engine.begin() as connection:
        connection.execute(update(Activity).values(streams_fetched_at=None))
    server.reply([stream for stream in STEADY if stream["type"] != "watts"])
    fetch_missing_streams(engine, client, whose(engine), now=NOW + timedelta(hours=1))

    compute_missing(engine, whose(engine))
    rebuild_activity_loads(engine, whose(engine))

    ride = activity(engine, TRAINER_RIDE)
    assert ride.normalized_watts is None
    assert (ride.load, ride.load_ftp, ride.load_ftp_source) == (None, None, None)
    assert curve(engine, TRAINER_RIDE) is None


def test_a_changed_ftp_brings_a_new_load_without_computing_the_ride_again(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine, whose(engine))
    server.requests.clear()

    # The threshold of that day was corrected in Intervals.icu. The FTP is no
    # input of the pass: the load follows at the loads rebuild.
    sync(engine, client, server, [{**payloads.TRAINER_RIDE, "icu_ftp": 200}])
    result = compute_missing(engine, whose(engine))
    rebuild_activity_loads(engine, whose(engine))

    assert result == ModelResult()
    ride = activity(engine, TRAINER_RIDE)
    assert ride.model_version == compute.MODEL_VERSION
    assert ride.load == pytest.approx(100.0)  # 1 x (200 / 200)^2 x 100
    assert ride.streams_fetched_at == NOW
    assert len(server.requests) == 3  # the sync's own three; no streams


def test_a_renamed_ride_keeps_its_numbers(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine, whose(engine))
    rebuild_activity_loads(engine, whose(engine))

    sync(engine, client, server, [{**payloads.TRAINER_RIDE, "name": "Sweet spot"}])

    assert compute_missing(engine, whose(engine)) == ModelResult()
    assert rebuild_activity_loads(engine, whose(engine)) == 0
    assert activity(engine, TRAINER_RIDE).load == pytest.approx(64.0)


def test_new_formulas_compute_everything_again(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    compute_missing(engine, whose(engine))

    monkeypatch.setattr(compute, "MODEL_VERSION", compute.MODEL_VERSION + 1)
    result = compute_missing(engine, whose(engine))

    assert result == ModelResult(computed=1)
    assert activity(engine, TRAINER_RIDE).model_version == compute.MODEL_VERSION


def test_an_activity_marked_deleted_is_passed_over(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    sync(engine, client, server, [])  # gone from Intervals.icu

    assert compute_missing(engine, whose(engine)) == ModelResult()
    assert activity(engine, TRAINER_RIDE).model_version is None


# --- bounded batches ---------------------------------------------------------------------------


def both_rides(engine: Engine, client: IntervalsClient, server: FakeIntervals) -> None:
    sync(engine, client, server, [payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE])
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(STEADY)
    fetch_missing_streams(engine, client, whose(engine), now=NOW)


def test_a_batch_stops_at_its_activity_limit_newest_first_and_says_what_is_left(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    both_rides(engine, client, server)

    result = compute_missing(engine, whose(engine), max_activities=1)

    assert result == ModelResult(computed=1, pending=1)
    assert activity(engine, OUTDOOR_RIDE).model_version == compute.MODEL_VERSION
    assert activity(engine, TRAINER_RIDE).model_version is None


def test_a_batch_starts_no_activity_after_its_time_is_up(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    both_rides(engine, client, server)
    clock = itertools.count(start=0, step=10)

    result = compute_missing(
        engine, whose(engine), max_seconds=8, monotonic=lambda: float(next(clock))
    )

    assert result == ModelResult(computed=1, pending=1)


def test_only_one_batch_runs_at_a_time(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    store(engine, client, server, payloads.TRAINER_RIDE, STEADY)
    with engine.connect() as other:
        wait_for_lock(other, "athlete-model", whose(engine))

        with pytest.raises(ModelAlreadyRunning):
            compute_missing(engine, whose(engine))

    assert activity(engine, TRAINER_RIDE).model_version is None
