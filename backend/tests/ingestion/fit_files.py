"""Invented FIT files, written byte by byte.

A FIT file is a header, a body of messages and a checksum. Before the first message of a
kind stands its definition: which fields it holds, and how each is packed. This writes just
enough of that for the reader's tests, from the FIT protocol and with no code of the library
that reads it, so a test never compares the library with itself.

Every value, time, place and serial number here is made up. No real file is ever a test's.
"""

import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

# FIT counts seconds from here.
EPOCH = datetime(1989, 12, 31, tzinfo=UTC)

# When every invented activity starts, in UTC and on the watch, two hours ahead.
START = datetime(2026, 5, 10, 6, 30, tzinfo=UTC)
WATCH_IS_AHEAD = timedelta(hours=2)

# Never to be read, so a test can look for them: a position in semicircles (a point in the
# South Pacific) and a serial number.
LATITUDE = -583456789
LONGITUDE = -1467891234
SERIAL_NUMBER = 3987654321

type Value = float | str | datetime | tuple[float, ...] | None


@dataclass(frozen=True)
class Message:
    """One message: its name, and its fields by name. None writes the field's invalid value."""

    name: str
    values: Mapping[str, Value]
    # Developer fields, by their number and their developer's index: one byte each.
    developer: Mapping[tuple[int, int], int] = field(default_factory=dict)


@dataclass(frozen=True)
class _Field:
    number: int
    kind: str
    scale: float = 1
    offset: float = 0


# A base type of the protocol: its number, its struct code and its invalid value.
_KINDS: dict[str, tuple[int, str, float]] = {
    "enum": (0x00, "B", 0xFF),
    "uint8": (0x02, "B", 0xFF),
    "uint16": (0x84, "H", 0xFFFF),
    "sint32": (0x85, "i", 0x7FFFFFFF),
    "uint32": (0x86, "I", 0xFFFFFFFF),
    "uint32z": (0x8C, "I", 0),
    "float64": (0x89, "d", float("nan")),
    "string": (0x07, "s", 0),
}

# A message's number, and its fields as the protocol numbers and packs them.
_MESSAGES: dict[str, tuple[int, dict[str, _Field]]] = {
    "file_id": (
        0,
        {
            "type": _Field(0, "enum"),
            "manufacturer": _Field(1, "uint16"),
            "product": _Field(2, "uint16"),
            "serial_number": _Field(3, "uint32z"),
            "time_created": _Field(4, "uint32"),
            "product_name": _Field(8, "string"),
        },
    ),
    "session": (
        18,
        {
            "timestamp": _Field(253, "uint32"),
            "start_time": _Field(2, "uint32"),
            "start_position_lat": _Field(3, "sint32"),
            "start_position_long": _Field(4, "sint32"),
            "sport": _Field(5, "enum"),
            "sub_sport": _Field(6, "enum"),
            "total_elapsed_time": _Field(7, "uint32", 1000),
            "total_timer_time": _Field(8, "uint32", 1000),
            "total_distance": _Field(9, "uint32", 100),
            "avg_heart_rate": _Field(16, "uint8"),
            "avg_power": _Field(20, "uint16"),
            "pool_length": _Field(44, "uint16", 100),
            "total_moving_time": _Field(59, "uint32", 1000),
        },
    ),
    "lap": (
        19,
        {
            "timestamp": _Field(253, "uint32"),
            "start_time": _Field(2, "uint32"),
            "total_elapsed_time": _Field(7, "uint32", 1000),
            "total_timer_time": _Field(8, "uint32", 1000),
            "total_distance": _Field(9, "uint32", 100),
            "num_active_lengths": _Field(40, "uint16"),
        },
    ),
    "record": (
        20,
        {
            "timestamp": _Field(253, "uint32"),
            "position_lat": _Field(0, "sint32"),
            "position_long": _Field(1, "sint32"),
            "altitude": _Field(2, "uint16", 5, 500),
            "heart_rate": _Field(3, "uint8"),
            "cadence": _Field(4, "uint8"),
            "distance": _Field(5, "uint32", 100),
            "speed": _Field(6, "uint16", 1000),
            "power": _Field(7, "uint16"),
            "enhanced_speed": _Field(73, "uint32", 1000),
            "enhanced_altitude": _Field(78, "uint32", 5, 500),
        },
    ),
    # The same message, with a power no watch writes: a decimal number, which may be infinite.
    "record with a decimal power": (
        20,
        {"timestamp": _Field(253, "uint32"), "power": _Field(7, "float64")},
    ),
    "activity": (
        34,
        {
            "timestamp": _Field(253, "uint32"),
            "num_sessions": _Field(1, "uint16"),
            "local_timestamp": _Field(5, "uint32"),
        },
    ),
    "length": (
        101,
        {
            "timestamp": _Field(253, "uint32"),
            "start_time": _Field(2, "uint32"),
            "total_elapsed_time": _Field(3, "uint32", 1000),
            "total_timer_time": _Field(4, "uint32", 1000),
            "total_strokes": _Field(5, "uint16"),
            "avg_swimming_cadence": _Field(9, "uint8"),
            "length_type": _Field(12, "enum"),
        },
    ),
    "field_description": (
        206,
        {
            "developer_data_index": _Field(0, "uint8"),
            "field_definition_number": _Field(1, "uint8"),
            "fit_base_type_id": _Field(2, "uint8"),
            "field_name": _Field(3, "string"),
        },
    ),
    "developer_data_id": (207, {"developer_data_index": _Field(3, "uint8")}),
}

FILE_TYPES = {"activity": 4, "workout": 5}

SPORTS = {
    "generic": 0,
    "running": 1,
    "cycling": 2,
    "transition": 3,
    "swimming": 5,
    "training": 10,
    "walking": 11,
    "rowing": 15,
    "hiking": 17,
    "e_biking": 21,
    "kayaking": 41,
}

SUB_SPORTS = {
    "generic": 0,
    "treadmill": 1,
    "trail": 3,
    "track": 4,
    "spin": 5,
    "indoor_cycling": 6,
    "road": 7,
    "mountain": 8,
    "downhill": 9,
    "cyclocross": 11,
    "track_cycling": 13,
    "lap_swimming": 17,
    "open_water": 18,
    "strength_training": 20,
    "pilates": 44,
    "indoor_running": 45,
    "gravel_cycling": 46,
    "virtual_activity": 58,
}


# --- the file -----------------------------------------------------------------------------------


def crc_of(data: bytes) -> int:
    """FIT's checksum: the 16-bit CRC of the polynomial 0xA001, a bit at a time."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def fit_file(messages: Sequence[Message]) -> bytes:
    """One FIT file with these messages, in this order, its header and both checksums."""
    body = bytearray()
    local_numbers: dict[str, int] = {}
    defined: dict[str, bytes] = {}
    for message in messages:
        local = local_numbers.setdefault(message.name, len(local_numbers))
        definition, data = _packed(message, local)
        # Defined once, and again only when its fields change.
        if defined.get(message.name) != definition:
            defined[message.name] = definition
            body += definition
        body += data
    header = struct.pack("<BBHI4s", 14, 0x20, 2100, len(body), b".FIT")
    header += struct.pack("<H", crc_of(header))
    return header + bytes(body) + struct.pack("<H", crc_of(header + bytes(body)))


def _packed(message: Message, local: int) -> tuple[bytes, bytes]:
    number, known = _MESSAGES[message.name]
    fields = b""
    data = bytes([local])
    for name, value in message.values.items():
        kind, _, _ = _KINDS[known[name].kind]
        packed = _packed_value(known[name], value)
        fields += bytes([known[name].number, len(packed), kind])
        data += packed
    definition = struct.pack("<BBBHB", 0x40 | local, 0, 0, number, len(message.values)) + fields
    if message.developer:
        definition = bytes([definition[0] | 0x20]) + definition[1:]
        definition += bytes([len(message.developer)])
        for (field_number, developer), byte in message.developer.items():
            definition += bytes([field_number, 1, developer])
            data += bytes([byte])
    return definition, data


def _packed_value(field_: _Field, value: Value) -> bytes:
    _, code, invalid = _KINDS[field_.kind]
    if isinstance(value, str):
        text = value.encode() + b"\x00"
        return struct.pack(f"<{len(text)}s", text)
    if isinstance(value, tuple):
        return b"".join(_packed_value(field_, each) for each in value)
    if isinstance(value, datetime):
        value = round((value - EPOCH).total_seconds())
    number = invalid if value is None else (value + field_.offset) * field_.scale
    return struct.pack(f"<{code}", number if code == "d" else round(number))


# --- messages -----------------------------------------------------------------------------------


def after(seconds: float) -> datetime:
    """So many seconds after the start."""
    return START + timedelta(seconds=seconds)


def file_id(**values: Value) -> Message:
    """The first message of a file: a made-up watch's, unless told otherwise."""
    return Message(
        "file_id",
        {
            "type": FILE_TYPES["activity"],
            "manufacturer": 1,
            "product": 4315,
            "serial_number": SERIAL_NUMBER,
            "time_created": START,
            **values,
        },
    )


def record(seconds: float, **values: Value) -> Message:
    """One sample, so many seconds after the start."""
    return Message("record", {"timestamp": after(seconds), **values})


def session(sport: str | int, sub_sport: str | int = "generic", **values: Value) -> Message:
    """One sport's summary, from the start unless `start_time` says otherwise."""
    return Message(
        "session",
        {
            "start_time": START,
            "sport": SPORTS[sport] if isinstance(sport, str) else sport,
            "sub_sport": SUB_SPORTS[sub_sport] if isinstance(sub_sport, str) else sub_sport,
            **values,
        },
    )


def lap(seconds: float, lasts: float, **values: Value) -> Message:
    """One lap, from so many seconds after the start."""
    return Message(
        "lap",
        {
            "start_time": after(seconds),
            "total_elapsed_time": lasts,
            "total_timer_time": lasts,
            **values,
        },
    )


def length(seconds: float, lasts: float, *, swum: bool = True, **values: Value) -> Message:
    """One length of a pool, or the rest between two, from so many seconds after the start."""
    return Message(
        "length",
        {
            "start_time": after(seconds),
            "total_elapsed_time": lasts,
            "total_timer_time": lasts,
            "length_type": 1 if swum else 0,
            **values,
        },
    )


def activity(ends: datetime = START, ahead: timedelta | None = WATCH_IS_AHEAD) -> Message:
    """The last message: when the file ends, in UTC and by the watch's own clock."""
    local = None if ahead is None else ends + ahead
    return Message("activity", {"timestamp": ends, "local_timestamp": local})


# --- whole activities ---------------------------------------------------------------------------


def ride() -> bytes:
    """An outdoor ride of twelve seconds: power, a pause of five seconds, two samples missing
    something, positions and a serial number."""
    place: dict[str, Value] = {"position_lat": LATITUDE, "position_long": LONGITUDE}
    rows: list[tuple[float, float | None, float | None, float, float, float, float]] = [
        (0, 180, 121, 84, 5.0, 0.0, 41.2),
        (1, 210, 123, 86, 6.25, 6.25, 41.4),
        (2, None, 125, 88, 7.5, 13.75, 41.8),
        (3, 230, None, 90, 7.5, 21.25, 42.0),
        (4, 0, 131, 0, 7.0, 28.25, 42.0),
        (9, 200, 118, 80, 2.0, 30.25, 42.2),
        (10, 220, 120, 85, 4.5, 34.75, 42.4),
        (11, 240, 127, 91, 6.0, 40.75, 42.6),
    ]
    records = [
        record(
            seconds,
            **place,
            power=power,
            heart_rate=heart_rate,
            cadence=cadence,
            enhanced_speed=speed,
            distance=distance,
            enhanced_altitude=altitude,
        )
        for seconds, power, heart_rate, cadence, speed, distance, altitude in rows
    ]
    return fit_file(
        [
            file_id(),
            *records,
            session(
                "cycling",
                "road",
                start_position_lat=LATITUDE,
                start_position_long=LONGITUDE,
                total_elapsed_time=12.0,
                total_timer_time=7.6,
                total_moving_time=6.4,
                total_distance=40.75,
                avg_heart_rate=124,
                avg_power=183,
            ),
            activity(after(12)),
        ]
    )


def run() -> bytes:
    """An outdoor run of six seconds in two laps, with no power."""
    records = [
        record(second, heart_rate=140 + second, enhanced_speed=3.5, distance=3.5 * second)
        for second in range(7)
    ]
    return fit_file(
        [
            file_id(),
            *records,
            lap(0, 3, total_distance=10.5),
            lap(3, 3, total_distance=10.5),
            session("running", total_elapsed_time=6.0, total_timer_time=6.0, total_distance=21.0),
            activity(after(6)),
        ]
    )


# A pool swim's laps: when each starts, how long it lasts, its metres and its lengths of 25 m.
POOL_LAPS = [
    (0, 400, 400.0, 16),
    (400, 30, 0.0, 0),
    (430, 180, 200.0, 8),
    (610, 20, 0.0, 0),
    (630, 185, 200.0, 8),
]
# Of every length swum in it, in strokes a minute.
POOL_CADENCE = 28


def pool_swim(*, counts_lengths: bool = True) -> bytes:
    """400 m, a rest, 200 m, a rest, 200 m, in a pool of 25 m, a sample every five seconds.

    The samples hold a heart rate alone, as a watch writes them in a pool.
    """
    laps = []
    lengths = []
    for starts, lasts, metres, count in POOL_LAPS:
        counted: dict[str, Value] = {"num_active_lengths": count} if counts_lengths else {}
        laps.append(lap(starts, lasts, total_distance=metres, **counted))
        strokes: dict[str, Value] = (
            {"total_strokes": 11, "avg_swimming_cadence": POOL_CADENCE} if count else {}
        )
        each = lasts / max(count, 1)
        lengths += [
            length(starts + number * each, each, swum=count > 0, **strokes)
            for number in range(max(count, 1))
        ]
    return fit_file(
        [
            file_id(),
            *(record(second, heart_rate=130) for second in range(0, 815, 5)),
            *(lengths if counts_lengths else []),
            *laps,
            session(
                "swimming",
                "lap_swimming",
                total_elapsed_time=815.0,
                total_timer_time=815.0,
                total_distance=800.0,
                pool_length=25.0,
            ),
            activity(after(815)),
        ]
    )


def triathlon() -> bytes:
    """A swim, a ride and a run of ten seconds each, with two transitions of five between them.

    Each sport's samples have a heart rate of their own: 150, 140 and 160, and 100 in a
    transition.
    """
    legs: list[tuple[str, str, int, int, int]] = [
        ("swimming", "open_water", 0, 10, 150),
        ("transition", "generic", 10, 5, 100),
        ("cycling", "road", 15, 10, 140),
        ("transition", "generic", 25, 5, 100),
        ("running", "generic", 30, 10, 160),
    ]
    messages = [file_id()]
    for sport, _, starts, lasts, heart_rate in legs:
        for second in range(starts, starts + lasts):
            power: dict[str, Value] = {"power": 200} if sport == "cycling" else {}
            messages.append(record(second, heart_rate=heart_rate, **power))
    messages += [
        session(
            sport,
            sub_sport,
            start_time=after(starts),
            total_elapsed_time=float(lasts),
            total_timer_time=float(lasts),
        )
        for sport, sub_sport, starts, lasts, _ in legs
    ]
    return fit_file([*messages, activity(after(40))])


def developer_fields_file() -> bytes:
    """A ride of one sample, to which an add-on of the watch adds a `heart_rate` of its own."""
    return fit_file(
        [
            file_id(),
            Message("developer_data_id", {"developer_data_index": 0}),
            Message(
                "field_description",
                {
                    "developer_data_index": 0,
                    "field_definition_number": 1,
                    "fit_base_type_id": 0x02,
                    "field_name": "heart_rate",
                },
            ),
            Message("record", {"timestamp": START, "power": 250}, developer={(1, 0): 77}),
            session("cycling"),
            activity(),
        ]
    )
