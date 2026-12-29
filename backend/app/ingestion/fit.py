"""Read the file a watch or Zwift writes, a FIT file.

Pure: bytes in, no database, no settings, no log and nothing written to disk. What is in a
file is health data, so an error says one of the fixed reasons below and nothing of the file.
Positions and serial numbers are never read from a message.

The library is `fitdecode`, and this is the one module that imports it. A FIT message is a
name and some fields. A `record` is one sample; a `session` sums one sport up, and a
triathlon's file holds one for each sport and for each transition. In a pool, a `length` is one
length swum or one rest.
"""

import gzip
import io
import math
import struct
import zipfile
import zlib
from bisect import bisect_left
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from statistics import median
from typing import IO, Any, Literal
from zoneinfo import ZoneInfo

import fitdecode
import fitdecode.profile

from app.athlete.heart import MAX_STEP_SECONDS
from app.ingestion.sport import clean_text, is_pool_swim, sport_of

# What may be given, and what it may become once unpacked.
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_UNPACKED_BYTES = 50 * 1024 * 1024

type Reason = Literal[
    "too_large", "not_one_file", "not_fit", "damaged", "not_an_activity", "no_recording"
]

_PIECE_BYTES = 64 * 1024

_GZIP = b"\x1f\x8b"
# A ZIP begins with its first entry, or with its end when it holds none.
_ZIP = (b"PK\x03\x04", b"PK\x05\x06")

# The ways of compressing an entry that Python unpacks a piece at a time. With the others a
# few bytes can become gigabytes before the first piece is given back. No watch or service
# is known to use them for a FIT.
_IN_PIECES = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)

# What Python raises for a gzip or a ZIP that is broken.
_BROKEN = (
    zipfile.BadZipFile,
    zlib.error,
    struct.error,
    EOFError,
    OSError,
    ValueError,
    NotImplementedError,
)

# What the library raises for a damaged body. Its own errors come first; the others escape it
# when a changed byte gives a field a size or a type that cannot be.
_DAMAGED = (
    fitdecode.FitError,
    struct.error,
    AssertionError,
    KeyError,
    TypeError,
    ValueError,
)

# FIT counts seconds from here. A smaller number than the least is no date: it counts from when
# the watch was turned on.
_EPOCH = datetime(1989, 12, 31, tzinfo=UTC)
_LEAST_DATE = 0x10000000
_LAST_DATE = 0xFFFFFFFE

# How far a watch's clock may be from UTC, and in which steps, to be believed.
_FURTHEST_BEHIND = -12 * 3600
_FURTHEST_AHEAD = 14 * 3600
_QUARTER_HOUR = 15 * 60

# The channels of a sample, by our names, each with the fields that may hold it, best first.
_CHANNELS = {
    "power": ("power",),
    "heart_rate": ("heart_rate",),
    "cadence": ("cadence",),
    "speed": ("enhanced_speed", "speed"),
    "distance": ("distance",),
    "altitude": ("enhanced_altitude", "altitude"),
}

# The fields read, by message. Nothing else of a file is looked at.
_FIELDS = {
    "file_id": frozenset({"type", "manufacturer", "product", "product_name"}),
    "record": frozenset({"timestamp", *(name for names in _CHANNELS.values() for name in names)}),
    "session": frozenset(
        {
            "start_time",
            "sport",
            "sub_sport",
            "total_elapsed_time",
            "total_timer_time",
            "total_distance",
            "avg_heart_rate",
            "avg_power",
            "avg_temperature",
            "pool_length",
        }
    ),
    "lap": frozenset(
        {
            "start_time",
            "total_elapsed_time",
            "total_timer_time",
            "total_distance",
            "num_active_lengths",
        }
    ),
    "length": frozenset(
        {
            "start_time",
            "total_elapsed_time",
            "total_timer_time",
            "length_type",
            "avg_swimming_cadence",
        }
    ),
    "activity": frozenset({"timestamp", "local_timestamp"}),
}

_TRANSITION = "transition"

# The names FIT gives the sports. A file may hold a number with no name, or a text of its own.
_SPORT_NAMES, _SUB_SPORT_NAMES = (
    frozenset(fitdecode.profile.FIELD_TYPES[kind].enum.values()) for kind in ("sport", "sub_sport")
)
_UNKNOWN = "unknown"

# Intervals.icu's type and whether it is indoors, by the file's sport and sub-sport; then what
# any other sub-sport of that sport is. Any other sport is a Workout.
_TYPES: dict[str, dict[str, tuple[str, bool]]] = {
    "cycling": {
        "mountain": ("MountainBikeRide", False),
        "downhill": ("MountainBikeRide", False),
        "gravel_cycling": ("GravelRide", False),
        "cyclocross": ("Cyclocross", False),
        "track_cycling": ("TrackRide", False),
        "virtual_activity": ("VirtualRide", True),
        "indoor_cycling": ("Ride", True),
        "spin": ("Ride", True),
    },
    "running": {
        "trail": ("TrailRun", False),
        "virtual_activity": ("VirtualRun", True),
        "treadmill": ("Run", True),
        "indoor_running": ("Run", True),
    },
    "swimming": {"open_water": ("OpenWaterSwim", False)},
    "training": {"strength_training": ("WeightTraining", False)},
    "fitness_equipment": {"pilates": ("Pilates", False)},
}
_OTHERWISE = {
    "cycling": "Ride",
    "running": "Run",
    "swimming": "Swim",
    "e_biking": "EBikeRide",
    "walking": "Walk",
    "hiking": "Hike",
    "rowing": "Rowing",
    "kayaking": "Kayaking",
}
_ANY_OTHER = "Workout"


# --- the moving time ----------------------------------------------------------------------------

# Moving is this many metres a second or more, says the site's developer on Intervals.icu's
# forum (2023-07-10). What it does with a gap between two samples is not said there.
MOVING_SPEED = 0.05

type SpeedRule = Literal["at most ten seconds", "no long step"]

# What a step between two samples counts for, given the recording's median step.
_STEP_COUNTS: dict[SpeedRule, Callable[[float, float], float]] = {
    "at most ten seconds": lambda step, usual: min(step, MAX_STEP_SECONDS),
    "no long step": lambda step, usual: 0.0 if step > 2 * usual else step,
}

# The rule whose time is Intervals.icu's moving time most often, by sport, held against it on 90
# days of real recordings on 2026-12-23 (spec 7.6). Within 2 seconds or 1%:
# - bike: at most ten seconds 32 of 32; no long step 31, the watch's running time 31.
# - run: no long step 4 of 5; at most ten seconds 2, the watch's running time 1.
# - swim: no long step 41 of 41; at most ten seconds 40, the watch's running time 6 of 42.
# Any other sport has the watch's running time, 15 of 16: only one of those had a speed, and
# neither rule agreed on it.
MOVING_BY: dict[str, SpeedRule] = {
    "bike": "at most ten seconds",
    "run": "no long step",
    "swim": "no long step",
}


def seconds_moving(
    times: Sequence[float | None], speeds: Sequence[float | None], rule: SpeedRule
) -> int | None:
    """The seconds at `MOVING_SPEED` or more. None without two samples to count between.

    A sample stands for the time to the next one, as in the heart-rate load; the last, for
    none. A sample with no speed is not known to move.
    """
    samples = [
        (at, speed)
        for at, speed in zip(times, speeds, strict=False)
        if at is not None and math.isfinite(at)
    ]
    steps = [(after - at, speed) for (at, speed), (after, _) in pairwise(samples) if after > at]
    if not steps:
        return None
    usual = median(step for step, _ in steps)
    counts_for = _STEP_COUNTS[rule]
    return round(
        math.fsum(
            counts_for(step, usual)
            for step, speed in steps
            if speed is not None and speed >= MOVING_SPEED
        )
    )


class NotAnActivityFile(Exception):
    """What was given cannot be read as a recorded activity, and why."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason: Reason = reason


@dataclass(frozen=True, repr=False)
class Lap:
    """One lap of a pool swim, a set or a rest, as `ActivityLap` stores one. No repr either."""

    # As `laps.lap_kind` names them; a watch knows no other.
    kind: Literal["work", "recovery"]
    distance_m: float | None
    # The watch's running time.
    moving_seconds: float | None
    elapsed_seconds: float | None
    # Its first and last sample in the recording's channels. None when it has none.
    first_sample: int | None
    last_sample: int | None


@dataclass(frozen=True, repr=False)
class Recording:
    """One sport of a file, as it was recorded. Its values are health data, so it has no repr."""

    # In UTC.
    start: datetime
    # The day on the watch where it was recorded.
    local_date: date
    # Ours, and Intervals.icu's name of the type, as the activities stored now have them.
    sport: str
    type: str
    indoor: bool
    # The file's own words for them, `unknown` where FIT has no name for what it says.
    file_sport: str
    file_sub_sport: str
    # From the first sample to the last, as Intervals.icu counts it: on 95 of 95 real recordings
    # (spec 7.6). The session's own where fewer than two samples say nothing.
    elapsed_seconds: int | None
    # The watch's running time, its pauses left out.
    timer_seconds: int | None
    # The time in which the distance grew. None without a distance.
    advancing_seconds: int | None
    distance_m: float | None
    average_heart_rate: int | None
    average_watts: int | None
    # By the watch's own summary, in degrees Celsius: the watch's warmth, not the air's.
    average_temp_c: float | None
    # The mean of the samples that have an altitude, in metres. None without one.
    average_altitude_m: float | None
    measured_power: bool
    device: str | None
    pool_length_m: float | None
    # A pool swim's; no other sport's are read.
    laps: tuple[Lap, ...]
    # The channels of `streams.CHANNELS`, each as long as `time`, None where a sample is missing.
    # A pool swim's distance, speed and cadence are made from its lengths when no sample has a
    # distance.
    channels: dict[str, list[float | None]]

    @property
    def moving_seconds(self) -> int | None:
        """By the sport's rule of `MOVING_BY`; the watch's running time without one or a speed."""
        rule = MOVING_BY.get(self.sport)
        if rule is not None and "speed" in self.channels:
            moving = seconds_moving(self.channels["time"], self.channels["speed"], rule)
            if moving is not None:
                return moving
        return self.timer_seconds


# Every error here is raised after its `except` block has ended, not inside it. Raised inside,
# the original exception stays attached as context, and those originals hold parts of the file.


def unpacked(data: bytes, *, max_unpacked: int = MAX_UNPACKED_BYTES) -> bytes:
    """The one FIT file in what was given: itself, or out of a gzip or a ZIP.

    Told by the first bytes, never by a name. Raises `NotAnActivityFile`, also when the FIT
    is over `max_unpacked` bytes, packed or not.
    """
    if len(data) > MAX_FILE_BYTES:
        raise NotAnActivityFile("too_large")
    if data.startswith((_GZIP, *_ZIP)):
        broken = False
        try:
            data = (
                _from_gzip(data, max_unpacked)
                if data.startswith(_GZIP)
                else _from_zip(data, max_unpacked)
            )
        except _BROKEN:
            broken = True
        if broken:
            raise NotAnActivityFile("damaged")
    if len(data) > max_unpacked:
        raise NotAnActivityFile("too_large")
    if not _is_fit(data):
        raise NotAnActivityFile("not_fit")
    return data


def _is_fit(data: bytes) -> bool:
    return data[8:12] == b".FIT"


def _from_gzip(data: bytes, limit: int) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as file:
        return _up_to_the_limit(file, limit)


def _from_zip(data: bytes, limit: int) -> bytes:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # A name is only compared: nothing is written, so it is never a path.
        entries = [entry for entry in archive.infolist() if entry.filename.lower().endswith(".fit")]
        if len(entries) != 1:
            raise NotAnActivityFile("not_one_file")
        (entry,) = entries
        needs_a_password = entry.flag_bits & 1
        if needs_a_password or entry.compress_type not in _IN_PIECES:
            raise NotAnActivityFile("damaged")
        with archive.open(entry) as file:
            return _up_to_the_limit(file, limit)


def _up_to_the_limit(file: IO[bytes] | gzip.GzipFile, limit: int) -> bytes:
    """All of it, or a refusal at the first piece past the limit, the rest left packed."""
    pieces: list[bytes] = []
    size = 0
    while piece := file.read(_PIECE_BYTES):
        size += len(piece)
        if size > limit:
            raise NotAnActivityFile("too_large")
        pieces.append(piece)
    return b"".join(pieces)


# --- what was recorded --------------------------------------------------------------------------


# One message's fields that are read, by name. A missing value is not among them.
type _Values = dict[str, Any]


@dataclass(repr=False)
class _Sample:
    # In FIT's seconds, as every time below.
    at: int
    # In the order of `_CHANNELS`.
    values: list[float | None]


def read_fit(data: bytes, timezone: str) -> tuple[Recording, ...]:
    """What one FIT file recorded, one recording a sport, in the order they started.

    `data` is the FIT itself, as `unpacked` gives it. `timezone` is the athlete's, for a file
    that does not say what the watch's clock showed. Raises `NotAnActivityFile`.
    """
    home = ZoneInfo(timezone)
    device: str | None = None
    ahead: int | None = None
    is_an_activity = True
    sessions: list[_Values] = []
    laps: list[_Values] = []
    lengths: list[_Values] = []
    samples: list[_Sample] = []
    for name, values in _messages(data):
        if name == "record":
            _add_sample(samples, values)
        elif name == "session":
            sessions.append(values)
        elif name in ("lap", "length"):
            # One that does not say when it started cannot be placed.
            if _date_of(values, "start_time") is not None:
                (laps if name == "lap" else lengths).append(values)
        elif name == "activity":
            ahead = _watch_ahead(values)
        else:
            is_an_activity = is_an_activity and values.get("type") == "activity"
            device = _device(values)

    if not is_an_activity:
        raise NotAnActivityFile("not_an_activity")
    if any(_date_of(session, "start_time") is None for session in sessions):
        raise NotAnActivityFile("no_recording")
    sessions.sort(key=_start)
    laps.sort(key=_start)
    lengths.sort(key=_start)
    starts = [_start(session) for session in sessions]
    recordings = tuple(
        _recording(
            session, its_samples, its_laps, its_lengths, ahead=ahead, home=home, device=device
        )
        for session, its_samples, its_laps, its_lengths in zip(
            sessions,
            _by_session(starts, samples, lambda sample: sample.at),
            _by_session(starts, laps, _start),
            _by_session(starts, lengths, _start),
            strict=True,
        )
        if session.get("sport") != _TRANSITION
    )
    if not recordings:
        raise NotAnActivityFile("no_recording")
    return recordings


def _messages(data: bytes) -> Iterator[tuple[str, _Values]]:
    """The messages that are read, each by its name with the fields that are read."""
    for frame in _frames(data):
        if frame.frame_type != fitdecode.FIT_FRAME_DATA:
            continue
        name = frame.name
        wanted = _FIELDS.get(name)
        if wanted is not None:
            yield name, _values_of(frame, wanted)


def _frames(data: bytes) -> Iterator[Any]:
    """The library's pieces of one whole file. Only the library's own work is guarded here."""
    # No processor: a time stays FIT's number of seconds, which is what is compared below, and
    # no field is gone over a second time.
    with fitdecode.FitReader(
        io.BytesIO(data),
        processor=None,
        check_crc=fitdecode.CrcCheck.RAISE,
        error_handling=fitdecode.ErrorHandling.IGNORE,
    ) as reader:
        frames = iter(reader)
        headers = 0
        reason: Reason | None = None
        while reason is None:
            try:
                frame = next(frames, None)
            except fitdecode.FitHeaderError:
                # After a whole file, whatever follows it is no header either.
                reason = "damaged" if headers else "not_fit"
                continue
            except _DAMAGED:
                reason = "damaged"
                continue
            if frame is None:
                break
            if frame.frame_type == fitdecode.FIT_FRAME_HEADER:
                headers += 1
                if headers > 1:
                    # The library reads files one after the other as one.
                    reason = "not_one_file"
                    continue
            yield frame
    if reason is None and headers == 0:
        reason = "not_fit"
    if reason is not None:
        raise NotAnActivityFile(reason)


def _values_of(message: Any, wanted: Collection[str]) -> _Values:
    """The wanted fields that have a value, in one pass over the message."""
    found: _Values = {}
    for data in message.fields:
        value = data.value
        # The library knows no field for a number the protocol does not name.
        if value is None or data.field is None:
            continue
        # A field with several meanings has the name of the one it has here, and a parent.
        name = (data.parent_field or data.field).name
        if name not in wanted:
            continue
        written = data.field_def
        if written is None:
            # Worked out by the library from another field, as `enhanced_speed` from `speed`:
            # it never takes the place of one the watch wrote.
            found.setdefault(name, value)
        elif not written.is_dev:
            # Not a field an add-on named as one of ours.
            found[name] = value
    return found


def _add_sample(samples: list[_Sample], values: _Values) -> None:
    at = _date_of(values, "timestamp")
    if at is None:
        return
    channels = [_first_number(values, names) for names in _CHANNELS.values()]
    if not samples or at > samples[-1].at:
        samples.append(_Sample(at, channels))
    elif at == samples[-1].at:
        # Two messages of one second are one sample, the later value winning.
        before = samples[-1].values
        samples[-1].values = [
            old if new is None else new for old, new in zip(before, channels, strict=True)
        ]


def _by_session[T](
    starts: Sequence[int], things: Sequence[T], at: Callable[[T], int]
) -> list[list[T]]:
    """Each session's samples, laps or lengths, all in order of time.

    Each is of the last session that started at or before it, and of none before the first.
    """
    shared: list[list[T]] = [[] for _ in starts]
    current = -1
    for thing in things:
        while current + 1 < len(starts) and starts[current + 1] <= at(thing):
            current += 1
        if current >= 0:
            shared[current].append(thing)
    return shared


def _recording(
    session: _Values,
    samples: Sequence[_Sample],
    laps: Sequence[_Values],
    lengths: Sequence[_Values],
    *,
    ahead: int | None,
    home: ZoneInfo,
    device: str | None,
) -> Recording:
    start = _EPOCH + timedelta(seconds=_start(session))
    local = start.astimezone(home) if ahead is None else start + timedelta(seconds=ahead)
    type_, indoor = _type_of(session.get("sport"), session.get("sub_sport"))
    sport = sport_of(type_)
    in_a_pool = is_pool_swim(type_)
    pool_length = _first_number(session, ("pool_length",))
    channels = _channels(samples)
    if in_a_pool and pool_length is not None and "distance" not in channels:
        channels |= _channels_of_lengths(lengths, samples, pool_length)
    power = channels.get("power", [])
    return Recording(
        start=start,
        local_date=local.date(),
        sport=sport,
        type=type_,
        indoor=indoor,
        file_sport=_name(session.get("sport"), _SPORT_NAMES),
        file_sub_sport=_name(session.get("sub_sport"), _SUB_SPORT_NAMES),
        elapsed_seconds=(
            samples[-1].at - samples[0].at
            if len(samples) > 1
            else _whole(session, "total_elapsed_time")
        ),
        timer_seconds=_whole(session, "total_timer_time"),
        advancing_seconds=_advancing_seconds(channels),
        distance_m=_first_number(session, ("total_distance",)),
        average_heart_rate=_average(session, "avg_heart_rate", channels.get("heart_rate", [])),
        average_watts=_average(session, "avg_power", power),
        average_temp_c=_first_number(session, ("avg_temperature",)),
        average_altitude_m=_mean(channels.get("altitude", [])),
        measured_power=sport == "bike" and any(watts is not None and watts > 0 for watts in power),
        device=device,
        pool_length_m=pool_length,
        laps=_laps(laps, samples) if in_a_pool else (),
        channels=channels,
    )


def _channels(samples: Sequence[_Sample]) -> dict[str, list[float | None]]:
    if not samples:
        return {}
    first = samples[0].at
    channels: dict[str, list[float | None]] = {
        "time": [float(sample.at - first) for sample in samples]
    }
    for place, channel in enumerate(_CHANNELS):
        values = [sample.values[place] for sample in samples]
        if channel == "distance":
            # A watch may write one that stays at zero, as in Pilates. Kept, it would say that
            # the athlete never moved, and nearly all the heart-rate load would be lost.
            there = any(value is not None and value > 0 for value in values)
        else:
            there = any(value is not None for value in values)
        if there:
            channels[channel] = values
    return channels


def _channels_of_lengths(
    lengths: Sequence[_Values], samples: Sequence[_Sample], pool_length: float
) -> dict[str, list[float | None]]:
    """Distance, speed and cadence at the samples' times, from a pool swim's lengths.

    A watch in a pool writes neither of the first two in its samples. The distance grows evenly
    across a length that was swum and stays where it is otherwise. Nothing is made without a
    length swum in a pool of some length.

    A length lasts its elapsed time, since the samples are on the clock too: by the running time
    it would end too early when the watch was paused within it.
    """
    if not samples or pool_length <= 0 or not any(_is_swum(length) for length in lengths):
        return {}
    distances: list[float | None] = []
    speeds: list[float | None] = []
    cadences: list[float | None] = []
    lengths_done = 0
    following = 0
    for sample in samples:
        while following < len(lengths) and _start(lengths[following]) <= sample.at:
            # The one before is over, whatever it says of its own time.
            lengths_done += following > 0 and _is_swum(lengths[following - 1])
            following += 1
        done: float = lengths_done
        speed: float | None = 0.0
        cadence: float | None = 0.0
        if following > 0 and _is_swum(length := lengths[following - 1]):
            since = sample.at - _start(length)
            lasts = _first_number(length, ("total_elapsed_time", "total_timer_time")) or 0.0
            if since < lasts:
                done += since / lasts
                speed = pool_length / lasts
                cadence = _first_number(length, ("avg_swimming_cadence",))
            else:
                done += 1
        distances.append(done * pool_length)
        speeds.append(speed)
        cadences.append(cadence)
    made = {"distance": distances, "speed": speeds}
    if any(
        _is_swum(length) and _first_number(length, ("avg_swimming_cadence",)) is not None
        for length in lengths
    ):
        made["cadence"] = cadences
    return made


def _advancing_seconds(channels: dict[str, list[float | None]]) -> int | None:
    """The steps between samples across which the distance rose, each at most ten seconds."""
    if "distance" not in channels:
        return None
    total = 0.0
    before: tuple[float, float] | None = None
    for at, distance in zip(channels["time"], channels["distance"], strict=True):
        if at is None or distance is None:
            continue
        if before is not None and distance > before[1]:
            total += min(at - before[0], MAX_STEP_SECONDS)
        before = (at, distance)
    return round(total)


def _laps(laps: Sequence[_Values], samples: Sequence[_Sample]) -> tuple[Lap, ...]:
    """A pool swim's laps in order. A sample is of the last lap that started at or before it."""
    times = [sample.at for sample in samples]
    # Where each lap's samples begin, and where the last one's end.
    bounds = [*(bisect_left(times, _start(lap)) for lap in laps), len(times)]
    read = []
    for lap, (first, following) in zip(laps, pairwise(bounds), strict=True):
        has_samples = first < following
        distance = _first_number(lap, ("total_distance",))
        lengths = _first_number(lap, ("num_active_lengths",))
        # A watch that counts lengths says how many were swum; another only how far.
        swum = distance if lengths is None else lengths
        read.append(
            Lap(
                kind="work" if swum else "recovery",
                distance_m=distance,
                moving_seconds=_first_number(lap, ("total_timer_time",)),
                elapsed_seconds=_first_number(lap, ("total_elapsed_time",)),
                first_sample=first if has_samples else None,
                last_sample=following - 1 if has_samples else None,
            )
        )
    return tuple(read)


def _is_swum(length: _Values) -> bool:
    return length.get("length_type") == "active"


def _type_of(sport: object, sub_sport: object) -> tuple[str, bool]:
    """Intervals.icu's type, and whether indoors. A sport the library cannot name is a number."""
    if not isinstance(sport, str):
        return _ANY_OTHER, False
    if isinstance(sub_sport, str) and sub_sport in _TYPES.get(sport, {}):
        return _TYPES[sport][sub_sport]
    return _OTHERWISE.get(sport, _ANY_OTHER), False


def _name(value: object, names: Collection[str]) -> str:
    return value if isinstance(value, str) and value in names else _UNKNOWN


def _device(values: _Values) -> str | None:
    name = values.get("product_name")
    if isinstance(name, str) and (cleaned := clean_text(name)) is not None:
        return cleaned
    parts = [str(values[part]) for part in ("manufacturer", "product") if part in values]
    return clean_text(" ".join(parts))


def _watch_ahead(values: _Values) -> int | None:
    """How far the watch's clock was ahead of UTC, in seconds, when it can be believed."""
    at = _date_of(values, "timestamp")
    local = _date_of(values, "local_timestamp")
    if at is None or local is None:
        return None
    ahead = local - at
    if ahead % _QUARTER_HOUR != 0 or not _FURTHEST_BEHIND <= ahead <= _FURTHEST_AHEAD:
        return None
    return ahead


def _start(session: _Values) -> int:
    start: int = session["start_time"]
    return start


def _date_of(values: _Values, name: str) -> int | None:
    """A time in FIT's seconds, when it is a date."""
    value = values.get(name)
    return value if isinstance(value, int) and _LEAST_DATE <= value <= _LAST_DATE else None


def _first_number(values: _Values, names: Sequence[str]) -> float | None:
    for name in names:
        value = values.get(name)
        if isinstance(value, (int, float)) and math.isfinite(value):
            return float(value)
    return None


def _whole(values: _Values, name: str) -> int | None:
    value = _first_number(values, (name,))
    return None if value is None else round(value)


def _average(session: _Values, name: str, samples: Sequence[float | None]) -> int | None:
    """The watch's own average, else the mean of the samples that have a value."""
    given = _whole(session, name)
    if given is not None:
        return given
    mean = _mean(samples)
    return None if mean is None else round(mean)


def _mean(samples: Sequence[float | None]) -> float | None:
    """Each sample counts the same, however long it stands for. None without one."""
    values = [value for value in samples if value is not None]
    if not values:
        return None
    try:
        return math.fsum(values) / len(values)
    except OverflowError:
        # Finite numbers whose sum is not, which only a damaged or a made-up file holds.
        return None
