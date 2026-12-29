"""The reader of FIT files. Every file here is invented and written by `fit_files.py`."""

import ast
import contextlib
import gzip
import io
import logging
import math
import random
import tracemalloc
import zipfile
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import get_args, get_type_hints

import pytest

from app.athlete.heart import time_at_heart_rate
from app.ingestion import fit
from app.ingestion.fit import (
    Lap,
    NotAnActivityFile,
    Reason,
    Recording,
    read_fit,
    seconds_moving,
    unpacked,
)
from app.ingestion.laps import lap_kind
from app.ingestion.sport import sport_of
from app.ingestion.streams import CHANNELS
from tests.ingestion import fit_files
from tests.ingestion.fit_files import (
    FILE_TYPES,
    LATITUDE,
    LONGITUDE,
    SERIAL_NUMBER,
    START,
    Message,
    Value,
    activity,
    after,
    crc_of,
    developer_fields_file,
    file_id,
    fit_file,
    lap,
    length,
    pool_swim,
    record,
    ride,
    run,
    session,
    triathlon,
)
from tests.publishing.test_probe_isolation import database_modules_loaded_by_importing

APP = Path(__file__).resolve().parents[2] / "app"

RIDE = ride()


def refused(call: Callable[[], object]) -> Reason:
    """The reason of a refusal, checked to carry nothing else, not even the original error."""
    with pytest.raises(NotAnActivityFile) as raised:
        call()
    error = raised.value
    assert str(error) == error.reason
    assert error.args == (error.reason,)
    assert error.__cause__ is None
    assert error.__context__ is None
    return error.reason


# --- one FIT file out of what was given ---------------------------------------------------------


def zipped(entries: dict[str, bytes], method: int = zipfile.ZIP_DEFLATED) -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", method) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return file.getvalue()


def with_a_password(archive: bytes) -> bytes:
    """The same ZIP, its one entry marked as encrypted in both places that say so."""
    marked = bytearray(archive)
    marked[archive.index(b"PK\x03\x04") + 6] |= 1
    marked[archive.index(b"PK\x01\x02") + 8] |= 1
    return bytes(marked)


def flipped(data: bytes, place: int) -> bytes:
    return data[:place] + bytes([data[place] ^ 0xFF]) + data[place + 1 :]


@pytest.mark.parametrize(
    "given",
    [
        pytest.param(RIDE, id="a FIT"),
        pytest.param(gzip.compress(RIDE), id="a gzip"),
        pytest.param(zipped({"ride.fit": RIDE}), id="a ZIP"),
        pytest.param(zipped({"ride.fit": RIDE}, zipfile.ZIP_STORED), id="a ZIP, not compressed"),
        pytest.param(zipped({"RIDE.FIT": RIDE}), id="a name in capitals"),
        pytest.param(zipped({"notes.txt": b"made up", "a/ride.fit": RIDE}), id="beside another"),
    ],
)
def test_one_fit_file_is_taken_out(given: bytes) -> None:
    assert unpacked(given) == RIDE


@pytest.mark.parametrize(
    ("given", "reason"),
    [
        pytest.param(zipped({"ride.tcx": b"made up"}), "not_one_file", id="a ZIP with no FIT"),
        pytest.param(zipped({}), "not_one_file", id="an empty ZIP"),
        pytest.param(
            zipped({"ride.fit": RIDE, "run.fit": run()}), "not_one_file", id="a ZIP with two"
        ),
        pytest.param(b"", "not_fit", id="empty"),
        pytest.param(b"a made-up line of text\n" * 9, "not_fit", id="text"),
        pytest.param(b'<?xml version="1.0"?><TrainingCenterDatabase/>', "not_fit", id="TCX"),
        pytest.param(b'<?xml version="1.0"?><gpx version="1.1"/>', "not_fit", id="GPX"),
        pytest.param(gzip.compress(b"a made-up text"), "not_fit", id="text in a gzip"),
        pytest.param(zipped({"ride.fit": b"made up"}), "not_fit", id="text in a ZIP"),
        pytest.param(gzip.compress(RIDE)[:-20], "damaged", id="a gzip cut short"),
        pytest.param(flipped(gzip.compress(RIDE), -6), "damaged", id="a gzip with a wrong sum"),
        pytest.param(flipped(gzip.compress(RIDE), 10), "damaged", id="a gzip that is no deflate"),
        pytest.param(zipped({"ride.fit": RIDE})[:-30], "damaged", id="a ZIP cut short"),
        pytest.param(
            flipped(zipped({"ride.fit": RIDE}, zipfile.ZIP_STORED), 60),
            "damaged",
            id="a ZIP with a wrong sum",
        ),
        pytest.param(with_a_password(zipped({"ride.fit": RIDE})), "damaged", id="a password"),
        # Only what can be unpacked a piece at a time is: these two hold no limit.
        pytest.param(zipped({"ride.fit": RIDE}, zipfile.ZIP_BZIP2), "damaged", id="bzip2"),
        pytest.param(zipped({"ride.fit": RIDE}, zipfile.ZIP_LZMA), "damaged", id="LZMA"),
    ],
)
def test_what_is_not_one_fit_file_is_refused(given: bytes, reason: Reason) -> None:
    assert refused(lambda: unpacked(given)) == reason


@pytest.mark.parametrize("packed", [gzip.compress(RIDE), zipped({"ride.fit": RIDE})])
def test_damage_anywhere_in_what_was_packed_is_refused_or_harmless(packed: bytes) -> None:
    # A byte of a date or of a name may change with nothing lost: then it is the same FIT.
    for place in range(0, len(packed), 3):
        for damaged in (flipped(packed, place), packed[:place]):
            with contextlib.suppress(NotAnActivityFile):
                assert unpacked(damaged) == RIDE


def test_a_file_over_the_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    assert (fit.MAX_FILE_BYTES, fit.MAX_UNPACKED_BYTES) == (25 * 1024 * 1024, 50 * 1024 * 1024)
    monkeypatch.setattr(fit, "MAX_FILE_BYTES", len(RIDE))
    assert unpacked(RIDE) == RIDE

    monkeypatch.setattr(fit, "MAX_FILE_BYTES", len(RIDE) - 1)
    assert refused(lambda: unpacked(RIDE)) == "too_large"


@pytest.mark.parametrize("given", [RIDE, gzip.compress(RIDE), zipped({"ride.fit": RIDE})])
def test_a_file_over_the_limit_once_unpacked_is_refused(given: bytes) -> None:
    assert unpacked(given, max_unpacked=len(RIDE)) == RIDE

    assert refused(lambda: unpacked(given, max_unpacked=len(RIDE) - 1)) == "too_large"


@pytest.mark.parametrize("pack", [gzip.compress, lambda data: zipped({"ride.fit": data})])
def test_a_zip_is_not_unpacked_past_the_limit(pack: Callable[[bytes], bytes]) -> None:
    packed = pack(bytes(60 * 1024 * 1024))

    tracemalloc.start()
    try:
        reason = refused(lambda: unpacked(packed, max_unpacked=1024 * 1024))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert reason == "too_large"
    assert peak < 5 * 1024 * 1024


def test_a_name_in_a_zip_is_only_a_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inside = tmp_path / "a" / "b"
    inside.mkdir(parents=True)
    monkeypatch.chdir(inside)

    assert unpacked(zipped({"../../x.FIT": RIDE})) == RIDE

    assert sorted(tmp_path.rglob("*")) == [tmp_path / "a", inside]


# --- what was recorded ---------------------------------------------------------------------------

# Where the athlete of these tests lives: an hour ahead of UTC in winter, two in summer.
HOME = "Europe/Madrid"


def read(*messages: Message) -> tuple[Recording, ...]:
    """What is read from a file with these messages after its `file_id`."""
    return read_fit(fit_file([file_id(), *messages]), HOME)


def read_one(*messages: Message) -> Recording:
    (recording,) = read(*messages)
    return recording


def file_refused(data: bytes) -> Reason:
    return refused(lambda: read_fit(data, HOME))


def test_a_ride_reads_as_it_was_written() -> None:
    (recording,) = read_fit(RIDE, HOME)

    assert recording.start == datetime(2026, 5, 10, 6, 30, tzinfo=UTC)
    assert recording.start.tzinfo is UTC
    assert recording.local_date == date(2026, 5, 10)
    assert (recording.sport, recording.type, recording.indoor) == ("bike", "Ride", False)
    # From the first sample to the last, where the session says 12.
    assert recording.elapsed_seconds == 11
    assert recording.timer_seconds == 8
    # The pause of five seconds after a sample that was moving counts, being under ten.
    assert recording.moving_seconds == 11
    # Every sample rises above the one before it but the fourth second's pause of five.
    assert recording.advancing_seconds == 11
    assert recording.distance_m == 40.75
    assert recording.average_heart_rate == 124
    assert recording.average_watts == 183
    assert recording.measured_power is True
    assert recording.device == "garmin fr965"
    assert recording.pool_length_m is None
    assert recording.laps == ()
    assert recording.channels == {
        "time": [0, 1, 2, 3, 4, 9, 10, 11],
        "power": [180, 210, None, 230, 0, 200, 220, 240],
        "heart_rate": [121, 123, 125, None, 131, 118, 120, 127],
        "cadence": [84, 86, 88, 90, 0, 80, 85, 91],
        "speed": [5.0, 6.25, 7.5, 7.5, 7.0, 2.0, 4.5, 6.0],
        "distance": [0.0, 6.25, 13.75, 21.25, 28.25, 30.25, 34.75, 40.75],
        "altitude": pytest.approx([41.2, 41.4, 41.8, 42.0, 42.0, 42.2, 42.4, 42.6]),
    }


TYPES = [
    ("cycling", "mountain", "MountainBikeRide", False),
    ("cycling", "downhill", "MountainBikeRide", False),
    ("cycling", "gravel_cycling", "GravelRide", False),
    ("cycling", "cyclocross", "Cyclocross", False),
    ("cycling", "track_cycling", "TrackRide", False),
    ("cycling", "virtual_activity", "VirtualRide", True),
    ("cycling", "indoor_cycling", "Ride", True),
    ("cycling", "spin", "Ride", True),
    ("cycling", "road", "Ride", False),
    ("cycling", 250, "Ride", False),
    ("running", "trail", "TrailRun", False),
    ("running", "virtual_activity", "VirtualRun", True),
    ("running", "treadmill", "Run", True),
    ("running", "indoor_running", "Run", True),
    ("running", "track", "Run", False),
    ("swimming", "open_water", "OpenWaterSwim", False),
    ("swimming", "lap_swimming", "Swim", False),
    ("swimming", "generic", "Swim", False),
    ("e_biking", "mountain", "EBikeRide", False),
    ("walking", "generic", "Walk", False),
    ("hiking", "trail", "Hike", False),
    ("rowing", "generic", "Rowing", False),
    ("training", "strength_training", "WeightTraining", False),
    ("fitness_equipment", "pilates", "Pilates", False),
    ("fitness_equipment", "generic", "Workout", False),
    ("kayaking", "generic", "Kayaking", False),
    # Seen in no real file.
    ("training", "pilates", "Workout", False),
    ("training", "generic", "Workout", False),
    ("generic", "generic", "Workout", False),
    ("walking", "pilates", "Walk", False),
    (200, "generic", "Workout", False),
    # None of its own sub-sports: a treadmill says nothing of a ride.
    ("cycling", "treadmill", "Ride", False),
]


@pytest.mark.parametrize(("sport", "sub_sport", "type_", "indoor"), TYPES)
def test_each_sport_has_its_type(
    sport: str | int, sub_sport: str | int, type_: str, indoor: bool
) -> None:
    recording = read_one(session(sport, sub_sport))

    assert (recording.type, recording.indoor) == (type_, indoor)
    assert recording.sport == sport_of(type_)
    ours = {"cycling": "bike", "running": "run", "swimming": "swim"}
    assert recording.sport == ours.get(str(sport), "other")


@pytest.mark.parametrize(
    ("sport", "sub_sport", "names"),
    [
        ("training", "pilates", ("training", "pilates")),
        ("cycling", 250, ("cycling", "unknown")),
        (200, "generic", ("unknown", "generic")),
        (200, None, ("unknown", "unknown")),
    ],
)
def test_the_files_own_names_of_a_sport_are_kept(
    sport: str | int, sub_sport: str | int | None, names: tuple[str, str]
) -> None:
    # 255 is how a file says that it has no value.
    recording = read_one(session(sport, 255 if sub_sport is None else sub_sport))

    assert (recording.file_sport, recording.file_sub_sport) == names


def test_a_text_where_a_sport_belongs_is_not_a_name(monkeypatch: pytest.MonkeyPatch) -> None:
    # A file says how each of its fields is packed, so a sport may come as any text.
    number, fields = fit_files._MESSAGES["session"]
    as_text = {**fields, "sport": fit_files._Field(fields["sport"].number, "string")}
    monkeypatch.setitem(fit_files._MESSAGES, "session", (number, as_text))

    recording = read_one(Message("session", {"start_time": START, "sport": "Nowhere"}))

    assert (recording.file_sport, recording.type) == ("unknown", "Workout")


def test_a_session_with_no_sport_is_a_workout() -> None:
    recording = read_one(Message("session", {"start_time": START}))

    assert (recording.type, recording.sport, recording.indoor) == ("Workout", "other", False)


def test_a_triathlon_is_three_recordings() -> None:
    recordings = read_fit(triathlon(), HOME)

    assert [(each.type, each.start) for each in recordings] == [
        ("OpenWaterSwim", after(0)),
        ("Ride", after(15)),
        ("Run", after(30)),
    ]
    # Each sport's samples have a heart rate of their own, so none is in another's.
    assert [each.channels["heart_rate"] for each in recordings] == [
        [150] * 10,
        [140] * 10,
        [160] * 10,
    ]
    assert [each.channels["time"] for each in recordings] == [list(range(10))] * 3
    assert [each.measured_power for each in recordings] == [False, True, False]


def test_recordings_are_in_the_order_they_started() -> None:
    recordings = read(
        session("running", start_time=after(20)),
        session("cycling", start_time=after(0)),
        record(0, heart_rate=140),
        record(19, heart_rate=141),
        record(20, heart_rate=160),
    )

    assert [each.type for each in recordings] == ["Ride", "Run"]
    assert [each.channels["heart_rate"] for each in recordings] == [[140, 141], [160]]


def test_a_sample_before_any_session_is_left_out() -> None:
    recording = read_one(record(-2, heart_rate=90), record(0, heart_rate=100), session("cycling"))

    assert recording.channels == {"time": [0], "heart_rate": [100]}


# --- a file that is refused ---------------------------------------------------------------------


@pytest.mark.parametrize("type_", ["workout", "none"])
def test_a_file_of_another_type_is_not_an_activity(type_: str) -> None:
    data = fit_file([file_id(type=FILE_TYPES.get(type_)), session("cycling"), activity()])

    assert file_refused(data) == "not_an_activity"


@pytest.mark.parametrize(
    "messages",
    [
        pytest.param([record(0, heart_rate=100)], id="no session"),
        pytest.param([session("transition")], id="only a transition"),
        pytest.param([session("cycling", start_time=None)], id="a session with no start"),
        pytest.param([Message("session", {"sport": 2})], id="a session that names no start"),
        # Below 2 to the 28th it counts the seconds since the watch was turned on.
        pytest.param([session("cycling", start_time=4000)], id="a start that is no date"),
        pytest.param(
            [session("cycling"), session("running", start_time=None)], id="one of two with none"
        ),
    ],
)
def test_a_file_with_nothing_recorded_is_refused(messages: list[Message]) -> None:
    data = fit_file([file_id(), *messages])

    assert file_refused(data) == "no_recording"


def test_a_damaged_file_is_refused() -> None:
    # A byte of a value, one of the header's and one of the last checksum.
    for place in (len(RIDE) // 2, 5, len(RIDE) - 1):
        damaged = flipped(RIDE, place)
        assert file_refused(damaged) == "damaged"
    for tenth in range(1, 11):
        cut = RIDE[: len(RIDE) * tenth // 11]
        assert file_refused(cut) == "damaged"
    assert file_refused(b"") == "not_fit"
    assert file_refused(b"a made-up line of text\n" * 9) == "not_fit"
    assert file_refused(RIDE + run()) == "not_one_file"
    assert file_refused(RIDE + b"more than a file") == "damaged"


@pytest.mark.parametrize("data", [RIDE, pool_swim(), developer_fields_file()])
def test_no_damage_raises_anything_else(data: bytes) -> None:
    # Seeded, so the same few hundred cases every run. pytest makes a warning an error. The
    # last checksum is put right half of the time: without it no damage could be read past.
    draw = random.Random(20260510)  # noqa: S311  (no secret: it chooses bytes to break)
    for case in range(200):
        damaged = bytearray(data)
        for _ in range(draw.choice((1, 1, 2, 5))):
            damaged[draw.randrange(len(damaged))] = draw.randrange(256)
        if case % 4 == 0:
            del damaged[draw.randrange(len(damaged)) :]
        elif case % 2 == 0:
            damaged[-2:] = crc_of(bytes(damaged[:-2])).to_bytes(2, "little")
        given = bytes(damaged)
        with contextlib.suppress(NotAnActivityFile):
            assert all(isinstance(each, Recording) for each in read_fit(given, HOME))


# --- the samples --------------------------------------------------------------------------------


def test_the_channels_are_the_ones_we_store() -> None:
    (recording,) = read_fit(RIDE, HOME)

    assert set(recording.channels) == set(CHANNELS.values())


def test_a_channel_with_no_value_is_left_out() -> None:
    recording = read_one(
        record(0, heart_rate=None, power=100), record(1, heart_rate=None), session("cycling")
    )

    assert recording.channels == {"time": [0, 1], "power": [100, None]}


def test_a_distance_that_never_rises_above_zero_is_no_channel() -> None:
    # As of an hour of Pilates: the watch writes a distance, and it stays at zero.
    still = [record(second, heart_rate=110, distance=0.0) for second in range(61)]

    channels = read_one(*still, session("fitness_equipment", "pilates")).channels

    assert set(channels) == {"time", "heart_rate"}
    # What it would do: only a sample whose distance grew counts for the heart-rate load, so
    # all but the first of the sixty seconds would be lost.
    times, heart = numbers(channels["time"]), numbers(channels["heart_rate"])
    assert sum(time_at_heart_rate(times, heart, [0.0] * 61)) == 1
    assert sum(time_at_heart_rate(times, heart, None)) == 60


def test_a_distance_that_rises_once_is_kept() -> None:
    recording = read_one(
        *(record(second, distance=each) for second, each in enumerate((None, 0.0, 0.0, 2.5))),
        session("running"),
    )

    assert recording.channels["distance"] == [None, 0.0, 0.0, 2.5]


def test_a_pool_swim_whose_distance_stays_at_zero_has_it_made_from_its_lengths() -> None:
    recording = read_one(
        *samples(0, 10, distance=0.0, speed=0.0), length(0, 10), session("swimming", pool_length=25)
    )

    assert recording.channels["distance"] == [0.0, 25.0]
    assert recording.channels["speed"] == [2.5, 0.0]


def numbers(channel: list[float | None]) -> list[float]:
    return [math.nan if value is None else value for value in channel]


def test_an_activity_with_no_sample_has_no_channel() -> None:
    recording = read_one(session("training", "strength_training", total_elapsed_time=1800))

    assert recording.channels == {}
    assert recording.elapsed_seconds == 1800
    assert recording.average_heart_rate is None
    assert recording.advancing_seconds is None


def test_time_counts_from_the_first_sample() -> None:
    recording = read_one(record(3, power=1), record(5, power=2), session("cycling"))

    assert recording.start == START
    assert recording.channels["time"] == [0, 2]


def test_the_gaps_of_a_watch_stay_gaps() -> None:
    # A sample every few seconds, then a pause: no sample is made up between them.
    recording = read_one(
        *(record(second, heart_rate=130) for second in (0, 4, 11, 300, 307)), session("running")
    )

    assert recording.channels == {"time": [0, 4, 11, 300, 307], "heart_rate": [130] * 5}


def test_speed_and_altitude_take_the_enhanced_field_first() -> None:
    recording = read_one(
        record(0, enhanced_speed=5.125, speed=5.0, enhanced_altitude=30.2, altitude=30.0),
        record(1, speed=6.0, enhanced_speed=6.125, altitude=31.0, enhanced_altitude=31.2),
        record(2, speed=7.0, altitude=32.0),
        record(3, speed=8.0, enhanced_speed=None, altitude=33.0, enhanced_altitude=None),
        session("cycling"),
    )

    assert recording.channels["speed"] == [5.125, 6.125, 7.0, 8.0]
    assert recording.channels["altitude"] == pytest.approx([30.2, 31.2, 32.0, 33.0])


def test_two_messages_of_one_second_are_one_sample() -> None:
    recording = read_one(
        record(0, heart_rate=130, cadence=80),
        record(0, power=210, cadence=82),
        record(1, power=220, heart_rate=None),
        record(1, heart_rate=131, power=None),
        session("cycling"),
    )

    assert recording.channels == {
        "time": [0, 1],
        "heart_rate": [130, 131],
        "power": [210, 220],
        "cadence": [82, None],
    }


def test_a_sample_that_goes_back_in_time_is_dropped() -> None:
    recording = read_one(
        record(0, heart_rate=130),
        record(5, heart_rate=135),
        record(3, heart_rate=133),
        record(4, heart_rate=134),
        record(6, heart_rate=136),
        session("running"),
    )

    assert recording.channels == {"time": [0, 5, 6], "heart_rate": [130, 135, 136]}


def test_a_sample_with_no_time_is_dropped() -> None:
    recording = read_one(
        Message("record", {"heart_rate": 99}), record(0, heart_rate=130), session("running")
    )

    assert recording.channels == {"time": [0], "heart_rate": [130]}


def test_only_finite_numbers_count() -> None:
    def decimal_power(seconds: float, power: Value) -> Message:
        return Message("record with a decimal power", {"timestamp": after(seconds), "power": power})

    recording = read_one(
        decimal_power(0, math.inf),
        decimal_power(1, 200.5),
        decimal_power(2, math.nan),
        # Two numbers where one belongs.
        decimal_power(3, (100.0, 200.0)),
        session("cycling"),
    )

    assert recording.channels == {"time": [0, 1, 2, 3], "power": [None, 200.5, None, None]}


def test_numbers_too_large_to_add_up_have_no_average() -> None:
    recording = read_one(
        *(
            Message("record with a decimal power", {"timestamp": after(second), "power": 1e308})
            for second in range(2)
        ),
        session("cycling"),
    )

    assert recording.average_watts is None


def test_a_developers_field_is_not_ours() -> None:
    # An add-on of the watch may give its own field the name of one of ours.
    (recording,) = read_fit(developer_fields_file(), HOME)

    assert recording.channels == {"time": [0], "power": [250]}


def test_a_developers_field_that_was_never_described_is_ignored() -> None:
    recording = read_one(
        Message("record", {"timestamp": START, "power": 250}, developer={(7, 3): 99}),
        session("cycling"),
    )

    assert recording.channels == {"time": [0], "power": [250]}


# --- the numbers --------------------------------------------------------------------------------


def moved(*samples: tuple[float, float | None]) -> int | None:
    return read_one(
        *(record(second, distance=distance) for second, distance in samples), session("running")
    ).advancing_seconds


def test_advancing_seconds_are_those_in_which_the_distance_rose() -> None:
    assert moved((0, 0.0), (1, 3.0), (3, 9.0), (4, 9.0), (5, 9.0), (6, 12.0)) == 4
    # A step longer than ten seconds counts for ten.
    assert moved((0, 0.0), (10, 30.0), (21, 60.0), (321, 90.0)) == 30
    # A sample with no distance is passed over.
    assert moved((0, 0.0), (1, None), (2, 6.0)) == 2
    # A distance that never grows is none.
    assert moved((0, 0.0), (1, 0.0)) is None
    assert moved((0, None), (1, None)) is None


# When each sample came: a pause of thirty seconds, and at the end one of four.
PAUSED = (0, 1, 2, 32, 33, 37)


@pytest.mark.parametrize(
    ("times", "speeds", "capped", "left_out"),
    [
        # A sample stands for the time to the next one, and the last for none.
        ([0, 1, 2, 3], [3.0, 3.0, 3.0, 3.0], 3, 3),
        # 0.05 m/s is moving, and less is not.
        ([0, 1, 2, 3], [0.05, 0.049, 3.0, 3.0], 2, 2),
        # A pause of 60 seconds after a sample that was moving: ten of them, or none.
        ([0, 1, 2, 62, 63], [3.0, 3.0, 3.0, 3.0, 3.0], 13, 3),
        # Twice the median step still counts, and a second more does not.
        ([0, 3, 6, 9, 15, 22, 25], [3.0] * 7, 25, 18),
        # Of a watch that writes every fifteen seconds only one rule counts them whole.
        ([0, 15, 30, 45], [3.0] * 4, 30, 45),
        # With no speed it is not known to move, and with no time it is nowhere.
        ([0, 1, 2, 3], [3.0, None, math.nan, 3.0], 1, 1),
        ([0, None, math.nan, 2], [3.0, 3.0, 3.0, 3.0], 2, 2),
        ([0, 1, 2], [0.0, 0.0, 0.0], 0, 0),
        ([0], [3.0], None, None),
        ([], [], None, None),
    ],
)
def test_the_seconds_at_a_speed_that_is_moving(
    times: list[float | None],
    speeds: list[float | None],
    capped: int | None,
    left_out: int | None,
) -> None:
    assert seconds_moving(times, speeds, "at most ten seconds") == capped
    assert seconds_moving(times, speeds, "no long step") == left_out


@pytest.mark.parametrize(
    ("sport", "sub_sport", "moving"),
    [
        # Three seconds between samples, ten of the thirty and the last four.
        ("cycling", "road", 17),
        # The three seconds alone.
        ("running", "generic", 3),
        ("swimming", "lap_swimming", 3),
        ("swimming", "open_water", 3),
        # What the watch says.
        ("kayaking", "generic", 25),
        ("walking", "generic", 25),
    ],
)
def test_the_moving_time_is_counted_by_the_sports_own_rule(
    sport: str, sub_sport: str, moving: int
) -> None:
    recording = read_one(
        *(record(second, speed=3.0) for second in PAUSED),
        session(sport, sub_sport, total_timer_time=25.0),
    )

    assert recording.moving_seconds == moving


def test_without_a_speed_the_moving_time_is_the_watchs_running_time() -> None:
    unknown = [record(second, heart_rate=130) for second in PAUSED]
    for messages in (unknown, unknown[:0], [record(0, speed=3.0)]):
        recording = read_one(*messages, session("running", total_timer_time=25.0))
        assert recording.moving_seconds == 25


def test_the_elapsed_time_is_from_the_first_sample_to_the_last() -> None:
    a_run = session("running", total_elapsed_time=60.0)

    assert read_one(*samples(3, 5, 50), a_run).elapsed_seconds == 47
    # One sample or none spans nothing.
    assert read_one(*samples(3), a_run).elapsed_seconds == 60
    assert read_one(a_run).elapsed_seconds == 60
    assert read_one(session("running")).elapsed_seconds is None


@pytest.mark.parametrize(
    ("ahead", "day"),
    [
        # 23:30 at home on the 11th, where it is two hours ahead of UTC.
        pytest.param(timedelta(hours=9), date(2026, 7, 12), id="abroad, just after midnight"),
        pytest.param(timedelta(hours=-10), date(2026, 7, 11), id="behind UTC"),
        pytest.param(timedelta(hours=5, minutes=45), date(2026, 7, 12), id="quarter hours"),
        pytest.param(timedelta(hours=14), date(2026, 7, 12), id="the furthest ahead"),
        pytest.param(timedelta(hours=14, minutes=15), date(2026, 7, 11), id="too far ahead"),
        pytest.param(timedelta(hours=9, seconds=1), date(2026, 7, 11), id="no quarter hour"),
        pytest.param(timedelta(days=-3), date(2026, 7, 11), id="a clock never set"),
        pytest.param(None, date(2026, 7, 11), id="none given"),
    ],
)
def test_the_day_is_the_watchs(ahead: timedelta | None, day: date) -> None:
    start = datetime(2026, 7, 11, 21, 30, tzinfo=UTC)

    recording = read_one(
        session("running", start_time=start), activity(start + timedelta(hours=1), ahead)
    )

    assert recording.start == start
    assert recording.local_date == day


@pytest.mark.parametrize(("hours", "day"), [(-12, date(2026, 7, 11)), (-12.25, date(2026, 7, 12))])
def test_the_furthest_behind_is_twelve_hours(hours: float, day: date) -> None:
    # 01:00 at home on the 12th.
    start = datetime(2026, 7, 11, 23, 0, tzinfo=UTC)

    recording = read_one(
        session("running", start_time=start), activity(start, timedelta(hours=hours))
    )

    assert recording.local_date == day


def test_the_day_with_no_activity_message_is_the_athletes() -> None:
    late = datetime(2026, 7, 11, 22, 30, tzinfo=UTC)

    assert read_one(session("running", start_time=late)).local_date == date(2026, 7, 12)


def test_an_average_the_watch_did_not_give_is_the_samples_mean() -> None:
    samples = [
        record(0, heart_rate=120, power=100),
        record(1, heart_rate=None, power=0),
        record(2, heart_rate=131, power=201),
    ]

    given = read_one(*samples, session("cycling", avg_heart_rate=140, avg_power=250))
    worked_out = read_one(*samples, session("cycling", avg_heart_rate=None))

    assert (given.average_heart_rate, given.average_watts) == (140, 250)
    assert (worked_out.average_heart_rate, worked_out.average_watts) == (126, 100)


@pytest.mark.parametrize("given", [19, 0, -7])
def test_the_temperature_is_the_watchs_own_average(given: int) -> None:
    recording = read_one(record(0, heart_rate=120), session("running", avg_temperature=given))

    assert recording.average_temp_c == given


def test_a_watch_that_gives_no_temperature_gives_none() -> None:
    assert read_one(session("running")).average_temp_c is None
    assert read_one(session("running", avg_temperature=None)).average_temp_c is None


def test_the_altitude_is_the_mean_of_the_samples_that_have_one() -> None:
    """Each counts the same, a long step before it or not, and it is not rounded."""
    samples = [
        record(0, enhanced_altitude=100.0),
        record(1, enhanced_altitude=None, altitude=None),
        record(2, enhanced_altitude=101.0),
        record(60, enhanced_altitude=104.4),
    ]

    assert read_one(*samples, session("running")).average_altitude_m == pytest.approx(305.4 / 3)


def test_a_recording_with_no_altitude_has_no_mean_of_it() -> None:
    assert read_one(record(0, heart_rate=120), session("running")).average_altitude_m is None
    assert read_one(session("running")).average_altitude_m is None


def test_each_sport_of_a_file_has_its_own_altitude_and_temperature() -> None:
    first, second = read_fit(
        fit_file(
            [
                file_id(),
                record(0, enhanced_altitude=100.0),
                record(10, enhanced_altitude=200.0),
                session("cycling", avg_temperature=24),
                session("running", start_time=after(10)),
                activity(after(20)),
            ]
        ),
        "America/Sao_Paulo",
    )

    assert (first.average_temp_c, first.average_altitude_m) == (24, 100.0)
    assert (second.average_temp_c, second.average_altitude_m) == (None, 200.0)


@pytest.mark.parametrize(
    ("sport", "power", "measured"),
    [
        ("cycling", 1, True),
        ("cycling", 0, False),
        ("cycling", None, False),
        ("running", 250, False),
    ],
)
def test_power_is_measured_on_a_ride_with_some(
    sport: str, power: float | None, measured: bool
) -> None:
    recording = read_one(record(0, power=power), record(1, power=0), session(sport))

    assert recording.measured_power is measured


@pytest.mark.parametrize(
    ("values", "device"),
    [
        ({"product_name": " Made-up\tWatch\x07 9 "}, "Made-up Watch 9"),
        ({}, "garmin fr965"),
        ({"product_name": " "}, "garmin fr965"),
        # Numbers the library has no name for, and one that is missing.
        ({"manufacturer": 64000, "product": 7}, "64000 7"),
        ({"product": None}, "garmin"),
        ({"manufacturer": None, "product": None}, None),
    ],
)
def test_the_device_is_named(values: dict[str, Value], device: str | None) -> None:
    (recording,) = read_fit(fit_file([file_id(**values), session("cycling")]), HOME)

    assert recording.device == device


def test_a_pool_has_a_length() -> None:
    (recording,) = read_fit(pool_swim(), HOME)

    assert (recording.type, recording.pool_length_m) == ("Swim", 25.0)
    assert recording.distance_m == 800.0


# --- a pool swim's laps -------------------------------------------------------------------------


def laps_of(recording: Recording) -> list[tuple[str, float | None, float | None, float | None]]:
    return [
        (each.kind, each.distance_m, each.moving_seconds, each.elapsed_seconds)
        for each in recording.laps
    ]


@pytest.mark.parametrize("counts_lengths", [True, False])
def test_a_pool_swims_rests_are_recovery_laps(counts_lengths: bool) -> None:
    (recording,) = read_fit(pool_swim(counts_lengths=counts_lengths), HOME)

    assert laps_of(recording) == [
        ("work", 400.0, 400.0, 400.0),
        ("recovery", 0.0, 30.0, 30.0),
        ("work", 200.0, 180.0, 180.0),
        ("recovery", 0.0, 20.0, 20.0),
        ("work", 200.0, 185.0, 185.0),
    ]
    # A sample every five seconds: 80 in the first lap, 6 in the first rest.
    assert [(each.first_sample, each.last_sample) for each in recording.laps] == [
        (0, 79),
        (80, 85),
        (86, 121),
        (122, 125),
        (126, 162),
    ]
    assert len(recording.channels["time"]) == 163


def test_a_lap_is_a_rest_by_its_lengths_before_its_distance() -> None:
    recording = read_one(
        lap(0, 60, num_active_lengths=0, total_distance=25.0),
        lap(60, 60, num_active_lengths=2, total_distance=None),
        lap(120, 60, num_active_lengths=None, total_distance=50.0),
        lap(180, 60, num_active_lengths=None, total_distance=None),
        session("swimming", "lap_swimming"),
    )

    assert [(each.kind, each.distance_m) for each in recording.laps] == [
        ("recovery", 25.0),
        ("work", None),
        ("work", 50.0),
        ("recovery", None),
    ]


def test_a_lap_keeps_its_two_times_as_written() -> None:
    recording = read_one(
        lap(0, 61.25, total_timer_time=58.5, total_distance=50.0), session("swimming")
    )

    assert laps_of(recording) == [("work", 50.0, 58.5, 61.25)]


def test_a_lap_with_no_sample_of_its_own_names_none() -> None:
    recording = read_one(
        *(record(second, heart_rate=120) for second in (0, 1, 40, 41)),
        lap(0, 10, total_distance=25.0),
        lap(10, 20, total_distance=0.0),
        lap(30, 15, total_distance=25.0),
        session("swimming"),
    )

    assert [(each.first_sample, each.last_sample) for each in recording.laps] == [
        (0, 1),
        (None, None),
        (2, 3),
    ]


def test_a_swim_among_others_has_its_own_laps() -> None:
    recordings = read(
        lap(0, 20, total_distance=50.0),
        lap(20, 30, total_distance=300.0),
        lap(50, 20, total_distance=100.0),
        *(record(second, heart_rate=120) for second in range(0, 70, 10)),
        session("swimming"),
        session("cycling", start_time=after(20)),
        session("swimming", start_time=after(50)),
    )

    assert [laps_of(each) for each in recordings] == [
        [("work", 50.0, 20.0, 20.0)],
        [],
        [("work", 100.0, 20.0, 20.0)],
    ]
    (last,) = recordings[2].laps
    assert (last.first_sample, last.last_sample) == (0, 1)


def test_other_sports_have_no_laps() -> None:
    (a_run,) = read_fit(run(), HOME)
    in_the_sea = read_one(lap(0, 600, total_distance=500.0), session("swimming", "open_water"))

    assert a_run.laps == ()
    assert in_the_sea.type == "OpenWaterSwim"
    assert in_the_sea.laps == ()


def test_the_kinds_of_a_lap_are_the_ones_we_store() -> None:
    kinds = get_args(get_type_hints(Lap)["kind"])

    assert kinds == (lap_kind("WORK"), lap_kind("RECOVERY"))


# --- a pool swim's lengths ----------------------------------------------------------------------

A_POOL = session("swimming", "lap_swimming", pool_length=25.0)


def samples(*seconds: int, **values: Value) -> list[Message]:
    return [record(second, heart_rate=130, **values) for second in seconds]


def test_a_pool_swims_distance_and_speed_are_made_from_its_lengths() -> None:
    recording = read_one(
        *samples(0, 5, 10, 20, 25, 30, 45, 50, 60),
        length(5, 20, avg_swimming_cadence=30),
        length(25, 20, swum=False),
        length(45, 10, avg_swimming_cadence=None),
        A_POOL,
    )

    assert recording.channels == {
        "time": [0, 5, 10, 20, 25, 30, 45, 50, 60],
        "heart_rate": [130] * 9,
        # At rest before the first length, between the two, and after the last.
        "distance": [0.0, 0.0, 6.25, 18.75, 25.0, 25.0, 25.0, 37.5, 50.0],
        "speed": [0.0, 1.25, 1.25, 1.25, 0.0, 0.0, 2.5, 2.5, 0.0],
        # Unknown where the length does not say, which is not a rest.
        "cadence": [0.0, 30.0, 30.0, 30.0, 0.0, 0.0, None, None, 0.0],
    }
    assert recording.advancing_seconds == 5 + 10 + 5 + 5 + 10
    # The session's own, not the lengths'.
    assert recording.distance_m is None


def test_a_length_is_as_long_as_the_clock_says() -> None:
    # The samples are on the clock, so a pause within a length is part of it.
    paused = length(0, 40, total_timer_time=20.0)
    by_the_timer = length(0, 40, total_elapsed_time=None, total_timer_time=20.0)

    for swum, metres in ((paused, 12.5), (by_the_timer, 25.0)):
        recording = read_one(*samples(0, 20, 40), swum, A_POOL)
        assert recording.channels["distance"] == [0.0, metres, 25.0]


def test_a_length_that_is_cut_short_by_the_next_is_whole() -> None:
    recording = read_one(*samples(0, 10, 20, 30), length(0, 40), length(20, 10), A_POOL)

    assert recording.channels["distance"] == [0.0, 6.25, 25.0, 50.0]


def test_a_length_with_no_time_is_swum_at_once() -> None:
    timeless = length(10, 0, total_elapsed_time=None, total_timer_time=None)

    recording = read_one(*samples(0, 10, 20), timeless, A_POOL)

    assert recording.channels["distance"] == [0.0, 25.0, 25.0]
    assert recording.channels["speed"] == [0.0, 0.0, 0.0]


@pytest.mark.parametrize(
    "messages",
    [
        pytest.param([session("swimming"), length(0, 20)], id="no length of the pool"),
        pytest.param([session("swimming", pool_length=0.0), length(0, 20)], id="a pool of 0 m"),
        pytest.param([A_POOL], id="no lengths"),
        pytest.param([A_POOL, length(0, 20, swum=False)], id="none of them swum"),
        pytest.param(
            [session("swimming", "open_water", pool_length=25.0), length(0, 20)], id="in the sea"
        ),
    ],
)
def test_no_channel_is_made_without_what_it_takes(messages: list[Message]) -> None:
    recording = read_one(*samples(0, 10, 20), *messages)

    assert set(recording.channels) == {"time", "heart_rate"}


def test_a_swim_with_no_sample_has_no_channel_made() -> None:
    assert read_one(length(0, 20), A_POOL).channels == {}


def test_a_distance_of_the_samples_is_the_files_own() -> None:
    recording = read_one(
        record(0, distance=0.0),
        record(10, distance=11.0),
        length(0, 10, avg_swimming_cadence=30),
        A_POOL,
    )

    assert recording.channels == {"time": [0, 10], "distance": [0.0, 11.0]}


def test_a_length_is_of_the_swim_it_was_swum_in() -> None:
    recordings = read(
        *samples(0, 10, 20, 40, 50, 60),
        # Written in any order; and one with no start cannot be placed.
        length(50, 10),
        length(0, 10),
        length(10, 10, start_time=None),
        length(40, 10, swum=False),
        A_POOL,
        session("cycling", start_time=after(20)),
        session("swimming", start_time=after(40), pool_length=50.0),
    )

    assert [each.channels.get("distance") for each in recordings] == [
        [0.0, 25.0],
        None,
        [0.0, 0.0, 50.0],
    ]


def test_no_cadence_is_made_when_no_length_has_one() -> None:
    recording = read_one(*samples(0, 10), length(0, 10), A_POOL)

    assert set(recording.channels) == {"time", "heart_rate", "distance", "speed"}


def test_the_whole_swim_adds_up_to_its_laps() -> None:
    (recording,) = read_fit(pool_swim(), HOME)

    distance = recording.channels["distance"]
    assert [distance[each.first_sample or 0] for each in recording.laps] == [
        *(0.0, 400.0, 400.0, 600.0, 600.0)
    ]
    # Five seconds of the last length are left after the last sample.
    assert distance[-1] == pytest.approx(800 - 25 * 5 / 23.125, abs=1)
    assert len(distance) == 163


# --- nothing personal ---------------------------------------------------------------------------


def test_nothing_personal_can_be_printed(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)

    (recording,) = read_fit(RIDE, HOME)
    reason = file_refused(flipped(RIDE, len(RIDE) // 2))

    # Not in a value either: positions and serial numbers are never read.
    values = repr([getattr(recording, name) for name in recording.__dataclass_fields__])
    for never in (LATITUDE, LONGITUDE, SERIAL_NUMBER):
        assert str(never).lstrip("-") not in values
    assert repr(recording).startswith("<app.ingestion.fit.Recording object at 0x")
    (swim,) = read_fit(pool_swim(), HOME)
    assert repr(swim.laps[0]).startswith("<app.ingestion.fit.Lap object at 0x")
    assert reason == "damaged"
    assert caplog.text == ""


# --- what the reader may touch ------------------------------------------------------------------


def imports_fitdecode(path: Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] == "fitdecode" for alias in node.names):
                return True
        elif (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module is not None
            and node.module.split(".")[0] == "fitdecode"
        ):
            return True
    return False


def test_only_the_reader_imports_fitdecode() -> None:
    files = sorted(APP.rglob("*.py"))
    assert len(files) > 50, "the application's code was not found"
    importing = {path.relative_to(APP).as_posix() for path in files if imports_fitdecode(path)}

    assert importing == {"ingestion/fit.py"}


def test_the_check_of_imports_sees_every_form_of_import(tmp_path: Path) -> None:
    for number, line in enumerate(
        [
            "import fitdecode",
            "import fitdecode.records",
            "from fitdecode import FitReader",
            "def f() -> None:\n    import fitdecode",
        ]
    ):
        path = tmp_path / f"case_{number}.py"
        path.write_text(line + "\n")
        assert imports_fitdecode(path), line
    ours = tmp_path / "ours.py"
    ours.write_text("from app.ingestion.fit import unpacked\n")
    assert not imports_fitdecode(ours)


def test_the_reader_loads_no_database_code() -> None:
    assert database_modules_loaded_by_importing("app.ingestion.fit") == ""


def test_the_reader_names_no_database_settings_or_log() -> None:
    source = (APP / "ingestion" / "fit.py").read_text()

    for name in ("app.db", "app.settings", "logging"):
        assert name not in source, name
