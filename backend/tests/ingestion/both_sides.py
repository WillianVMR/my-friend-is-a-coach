"""One invented activity from both sides: the file a watch wrote, and Intervals.icu's replies.

Both are made from the same made-up numbers, so that where a test finds them agreeing, the
reader, the units and the formulas had to bring it about. Nothing here was ever recorded.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import cache
from typing import Any

from tests.ingestion.fit_files import (
    LATITUDE,
    LONGITUDE,
    POOL_CADENCE,
    POOL_LAPS,
    Message,
    Value,
    activity,
    after,
    file_id,
    fit_file,
    pool_swim,
    record,
    session,
)

# On the watch, two hours ahead of UTC, as `fit_files` starts every activity.
START_UTC = "2026-05-10T06:30:00Z"
START_LOCAL = "2026-05-10T08:30:00"
SECONDS = 1800

type Json = dict[str, Any]


@dataclass(frozen=True)
class BothSides:
    # What the list of activities says of it.
    listed: Json
    file: bytes
    streams: list[Json]
    intervals: Json | None = None

    def saying(self, **values: Any) -> BothSides:
        """The same, with Intervals.icu's record saying something else."""
        return replace(self, listed={**self.listed, **values})

    def with_stream(self, type_: str, data: Sequence[float | None] | None) -> BothSides:
        """The same, with one of Intervals.icu's streams changed, or gone."""
        kept = [stream for stream in self.streams if stream["type"] != type_]
        return replace(
            self,
            streams=kept if data is None else [*kept, {"type": type_, "data": list(data)}],
        )

    def stream(self, type_: str) -> list[float]:
        (data,) = [stream["data"] for stream in self.streams if stream["type"] == type_]
        return list(data)


def _wave(second: int, middle: float, swing: float, lasts: int = 120) -> int:
    return round(middle + swing * math.sin(2 * math.pi * second / lasts))


def _samples(messages: list[tuple[int, dict[str, float]]]) -> list[Json]:
    """The samples written in the file, as Intervals.icu's streams give them."""
    names = {
        "power": "watts",
        "heart_rate": "heartrate",
        "cadence": "cadence",
        "enhanced_speed": "velocity_smooth",
        "distance": "distance",
        "enhanced_altitude": "altitude",
    }
    streams: list[Json] = [{"type": "time", "data": [second for second, _ in messages]}]
    for name, type_ in names.items():
        if any(name in values for _, values in messages):
            streams.append({"type": type_, "data": [values.get(name) for _, values in messages]})
    return streams


def _file(samples: list[tuple[int, dict[str, float]]], summary: Message) -> bytes:
    place: dict[str, Value] = {"position_lat": LATITUDE, "position_long": LONGITUDE}
    records = [record(second, **place, **values) for second, values in samples]
    return fit_file([file_id(), *records, summary, activity(after(SECONDS))])


@cache
def ride() -> BothSides:
    """Half an hour outdoors with power, 8 m a second, up and down a little."""
    samples: list[tuple[int, dict[str, float]]] = [
        (
            second,
            {
                "power": _wave(second, 233, 70),
                "heart_rate": _wave(second, 148, 17, 600),
                "cadence": _wave(second, 87, 6),
                "enhanced_speed": 8.0,
                "distance": 8.0 * second,
                "enhanced_altitude": _wave(second, 612, 20, 900),
            },
        )
        for second in range(SECONDS)
    ]
    file = _file(
        samples,
        session(
            "cycling",
            "road",
            total_elapsed_time=float(SECONDS),
            total_timer_time=float(SECONDS),
            total_distance=8.0 * SECONDS,
        ),
    )
    listed = {
        "id": "i987654",
        "name": "Invented ride to Nowhere",
        "start_date": START_UTC,
        "start_date_local": START_LOCAL,
        "type": "Ride",
        "moving_time": SECONDS,
        "elapsed_time": SECONDS,
        "distance": 8.0 * SECONDS,
        "icu_ftp": 263,
        "lthr": 171,
        "athlete_max_hr": 189,
        "icu_resting_hr": 47,
        "trainer": False,
        "device_watts": True,
        "device_name": "Invented Watch 7",
        "external_id": "invented-external-id",
        "file_type": "fit",
    }
    return BothSides(listed, file, _samples(samples))


@cache
def run() -> BothSides:
    """Half an hour outdoors, all of it uphill: 3 m a second, 5 m up in every 100."""
    samples: list[tuple[int, dict[str, float]]] = [
        (
            second,
            {
                "heart_rate": _wave(second, 157, 8, 600),
                "enhanced_speed": 3.0,
                "distance": 3.0 * second,
                "enhanced_altitude": round(412 + 0.15 * second, 1),
            },
        )
        for second in range(SECONDS)
    ]
    file = _file(
        samples,
        session(
            "running",
            total_elapsed_time=float(SECONDS),
            total_timer_time=float(SECONDS),
            total_distance=3.0 * SECONDS,
        ),
    )
    listed = {
        "id": "i987655",
        "name": "Invented run up Nowhere",
        "start_date": START_UTC,
        "start_date_local": START_LOCAL,
        "type": "Run",
        "moving_time": SECONDS,
        "elapsed_time": SECONDS,
        "distance": 3.0 * SECONDS,
        # A speed: 1000 / 3.7 = 270 seconds a kilometre.
        "threshold_pace": 3.7,
        "lthr": 173,
        "athlete_max_hr": 191,
        "icu_resting_hr": 47,
        "file_type": "fit",
    }
    return BothSides(listed, file, _samples(samples))


@cache
def swim() -> BothSides:
    """The pool swim of `fit_files`, as Intervals.icu would have it, on no threshold.

    Its streams of distance, speed and cadence are made from the sets, evenly swum, while the
    file has them by length alone.
    """
    seconds = range(0, 815, 5)
    metres_at, speeds, cadences = [], [], []
    for second in seconds:
        before = [set_ for set_ in POOL_LAPS if set_[0] <= second]
        starts, lasts, metres, _ = before[-1]
        done = sum(set_[2] for set_ in before[:-1])
        metres_at.append(done + metres * (second - starts) / lasts)
        speeds.append(metres / lasts)
        cadences.append(POOL_CADENCE if metres else 0)
    kinds = {True: "WORK", False: "RECOVERY"}
    listed = {
        "id": "i987656",
        "name": "Invented swim in Nowhere",
        "start_date": START_UTC,
        "start_date_local": START_LOCAL,
        "type": "Swim",
        # The 50 seconds of its two rests left out, and none after its last sample.
        "moving_time": 765,
        "elapsed_time": 810,
        "distance": 800.0,
        "file_type": "fit",
    }
    streams = [
        {"type": "time", "data": list(seconds)},
        {"type": "heartrate", "data": [130 for _ in seconds]},
        {"type": "distance", "data": metres_at},
        {"type": "velocity_smooth", "data": speeds},
        {"type": "cadence", "data": cadences},
    ]
    intervals = {
        "id": "i987656",
        "icu_intervals": [
            {
                "type": kinds[lengths > 0],
                "label": "Invented set",
                "distance": metres,
                "moving_time": lasts,
                "elapsed_time": lasts,
            }
            for _, lasts, metres, lengths in POOL_LAPS
        ],
    }
    return BothSides(listed, pool_swim(), streams, intervals)
