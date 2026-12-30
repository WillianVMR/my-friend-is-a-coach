"""What the Intervals.icu API returns, reduced to the fields this application uses.

Field names follow the API's OpenAPI document (https://intervals.icu/api/v1/docs).
Unknown fields are ignored, so additions on their side do not break us. Almost
everything is optional: activities imported through Strava come back as stubs
with no data (spec 7.4), and wellness days are often partly empty.

`EventToSend`, what this application sends, is the other way round: it refuses
any field it does not know.
"""

import math
import re
from datetime import date, datetime
from itertools import zip_longest
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _ApiModel(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        frozen=True,
        populate_by_name=True,
        coerce_numbers_to_str=True,
        # Validation errors must not repeat what the API sent: it is health data.
        hide_input_in_errors=True,
    )


def _number_or_none(value: Any) -> Any:
    """A JSON number as it is; anything else, text or a boolean included, as None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value


def _whole_number_or_none(value: Any) -> Any:
    """A JSON number that is a whole number as an int; anything else as None."""
    number = _number_or_none(value)
    if isinstance(number, float):
        return int(number) if number.is_integer() else None
    return number


def _text_or_none(value: Any) -> Any:
    return value if isinstance(value, str) else None


def _names_with_a_value(value: dict[Any, Any]) -> tuple[str, ...]:
    return tuple(sorted(str(key) for key, held in value.items() if held is not None))


class Athlete(_ApiModel):
    id: str
    name: str | None = None
    timezone: str | None = None


class Activity(_ApiModel):
    id: str
    # Local wall-clock time where the activity happened, and the same instant in UTC.
    start_date_local: datetime | None = None
    start_date: datetime | None = None
    type: str | None = None
    name: str | None = None
    moving_time: int | None = None  # seconds
    elapsed_time: int | None = None  # seconds
    distance: float | None = None  # metres
    average_watts: int | None = Field(default=None, alias="icu_average_watts")
    # Intervals.icu's name for normalized power.
    weighted_average_watts: int | None = Field(default=None, alias="icu_weighted_avg_watts")
    average_heartrate: int | None = None
    # Intervals.icu's own load for the activity, kept to compare ours against (spec 8.8).
    training_load: int | None = Field(default=None, alias="icu_training_load")
    # The FTP Intervals.icu used for the activity, in watts.
    ftp: int | None = Field(default=None, alias="icu_ftp")
    # The threshold pace Intervals.icu used for a run or a swim, a speed in
    # metres per second, and its load from pace (spec 8.5 and 8.8). Kept only
    # when sent as a JSON number, as migration 0018 fills them from a stored
    # payload, so the sync after it changes nothing.
    threshold_pace: float | None = None
    pace_load: float | None = None
    # Intervals.icu's heart-rate load, and the LTHR, maximum and resting heart
    # rate it recorded on the activity (spec 8.5 and 8.8). Kept, like the two
    # above, only when sent as a JSON number, as migration 0020 fills them.
    hr_load: float | None = None
    lthr: float | None = None
    max_hr: float | None = Field(default=None, alias="athlete_max_hr")
    resting_hr: float | None = Field(default=None, alias="icu_resting_hr")
    # Intervals.icu's grade-adjusted pace of a run. Its unit is not known (spec
    # 7.1, a Verify), so it is kept as sent, and, like the fields above, only
    # when sent as a JSON number, as migration 0037 fills it.
    gap: float | None = None
    # The session's average temperature by the device and by the weather record, in
    # degrees Celsius, and its mean altitude in metres (spec 7.1). Kept, like the
    # fields above, only when sent as a JSON number, as migration 0048 fills them.
    # Whether Intervals.icu ever sends the weather's is not known (a Verify).
    average_temp: float | None = None
    average_weather_temp: float | None = None
    average_altitude: float | None = None
    trainer: bool | None = None
    device_watts: bool | None = None
    source: str | None = None
    device_name: str | None = None
    external_id: str | None = None
    file_type: str | None = None
    # A swim's laps as Intervals.icu counts them, the pool's length in metres and
    # the number of lengths (spec 7.1). Read by the probe of a pool swim's laps
    # (`check --laps`, stage 5 step A3) and stored nowhere. Kept only when sent as
    # a JSON number, so a record that holds something else still reads.
    icu_lap_count: int | None = None
    pool_length: float | None = None
    lengths: int | None = None
    # The record exactly as the API sent it, stored with the activity (spec 6).
    # Left out of the repr: it is large, and it is the athlete's data.
    raw: dict[str, Any] = Field(default_factory=dict, repr=False)

    @model_validator(mode="before")
    @classmethod
    def _keep_the_payload(cls, value: Any) -> Any:
        if isinstance(value, dict) and "raw" not in value:
            return {**value, "raw": value}
        return value

    @field_validator(
        "threshold_pace",
        "pace_load",
        "hr_load",
        "lthr",
        "max_hr",
        "resting_hr",
        "gap",
        "average_temp",
        "average_weather_temp",
        "average_altitude",
        mode="before",
    )
    @classmethod
    def _a_json_number_or_none(cls, value: Any) -> Any:
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None
        return value

    @field_validator("pool_length", mode="before")
    @classmethod
    def _a_pool_length_or_none(cls, value: Any) -> Any:
        return _number_or_none(value)

    @field_validator("icu_lap_count", "lengths", mode="before")
    @classmethod
    def _a_count_or_none(cls, value: Any) -> Any:
        return _whole_number_or_none(value)

    @property
    def is_stub(self) -> bool:
        """True for a record without usable data, whatever its source (spec 7.4).

        It has no type, no local start, or neither a moving nor an elapsed time. A
        Strava import has no type; what an emptied Garmin activity looks like is a
        guess (a Verify there). One of the two times is enough, as in an activity
        typed in by hand.
        """
        return (
            self.type is None
            or self.start_date_local is None
            or (self.moving_time is None and self.elapsed_time is None)
        )


class WellnessDay(_ApiModel):
    # The API uses the local day as the record's id.
    day: date = Field(alias="id")
    resting_hr: int | None = Field(default=None, alias="restingHR")
    hrv: float | None = None
    hrv_sdnn: float | None = Field(default=None, alias="hrvSDNN")
    sleep_seconds: int | None = Field(default=None, alias="sleepSecs")
    sleep_score: float | None = Field(default=None, alias="sleepScore")
    # Intervals.icu's own fitness, fatigue and ramp, kept for the data check (spec 8.8).
    fitness: float | None = Field(default=None, alias="ctl")
    fatigue: float | None = Field(default=None, alias="atl")
    ramp_rate: float | None = Field(default=None, alias="rampRate")


class ActivityStream(_ApiModel):
    """One channel of an activity; every channel has as many samples as `time`.

    The `time` channel holds each sample's offset from the start in seconds. A
    paused recording shows as a jump in `time`, not as empty samples, and some
    devices record at uneven steps rather than once a second (spec 7.1). A
    sample the device missed is None.
    """

    type: str
    data: list[float | None] | None = None

    @model_validator(mode="before")
    @classmethod
    def _keep_only_plain_number_series(cls, value: Any) -> Any:
        # Some streams (positions, for one) hold a pair per sample. Nothing here
        # uses them, and they must not make the whole reply unreadable.
        if isinstance(value, dict):
            data = value.get("data")
            plain = isinstance(data, list) and all(
                sample is None or (isinstance(sample, int | float) and not isinstance(sample, bool))
                for sample in data
            )
            if not plain:
                return {**value, "data": None}
        return value


# How the positions of an activity came: latitudes and longitudes as two lists (`data` and
# `data2`), as one list of pairs, as something else, or not at all (no stream of positions,
# or one that holds nothing to tell its shape by).
PositionShape = Literal["two lists", "pairs", "other", "none"]
type Position = tuple[float, float] | None

# A key is named only when it is letters, with one digit at most at its end (`data2`), so
# that a key made of a value is never kept.
_PLAIN_KEY = re.compile(r"[A-Za-z_]+[0-9]?")


class ActivityPositions(_ApiModel):
    """What `GET /activity/{id}/streams` answers when asked for the time and the positions.

    Built from the reply by `from_reply`, which takes any reply: the probe
    `check --positions` saw two lists on every recording it asked for, all from one source
    (spec 7.1), and another shape may come. No field that holds a coordinate is in the repr,
    nor the times.
    """

    # None when the answer holds no list of times.
    time_samples: int | None
    # The times themselves, as many as `time_samples`: seconds from the start, None for one
    # that is no finite number. Empty without a list of them.
    times: tuple[float | None, ...] = Field(default=(), repr=False)
    # Whether the answer holds a stream of type latlng, whatever is in it.
    has_latlng: bool
    shape: PositionShape
    # In the order they came, each pair as (first list, second list) or as sent, which is
    # expected to be (latitude, longitude). None for a sample with a half missing or not a
    # finite number. Empty unless the shape is one of the two known ones.
    positions: tuple[Position, ...] = Field(default=(), repr=False)
    # Of a shape that is not known, names of Python types and of keys, never a value.
    other_types: tuple[str, ...] = ()
    other_keys: tuple[str, ...] = ()

    @classmethod
    def from_reply(cls, reply: Any) -> Self:
        if not isinstance(reply, list) or not all(isinstance(stream, dict) for stream in reply):
            return cls(
                time_samples=None,
                has_latlng=False,
                shape="other",
                other_types=(f"reply {_type_name(reply)}",),
                other_keys=_keys_within(reply),
            )
        sent = next((s.get("data") for s in reply if s.get("type") == "time"), None)
        time_samples = len(sent) if isinstance(sent, list) else None
        times = tuple(_finite(one) for one in sent) if isinstance(sent, list) else ()
        stream = next((s for s in reply if s.get("type") == "latlng"), None)
        if stream is None:
            return cls(time_samples=time_samples, times=times, has_latlng=False, shape="none")

        first, second = stream.get("data"), stream.get("data2")
        shape: PositionShape = "other"
        positions: tuple[Position, ...] = ()
        if _holds_nothing(first) and not second:
            shape = "none"
        elif _are_halves(first) and _are_halves(second):
            shape = "two lists"
            positions = tuple(_position(a, b) for a, b in zip_longest(first, second))
        elif _are_pairs(first) and not second:
            shape = "pairs"
            positions = tuple(None if pair is None else _position(*pair) for pair in first)
        if shape != "other":
            return cls(
                time_samples=time_samples,
                times=times,
                has_latlng=True,
                shape=shape,
                positions=positions,
            )
        return cls(
            time_samples=time_samples,
            times=times,
            has_latlng=True,
            shape=shape,
            other_types=tuple(
                f"{key} {_type_name(stream[key])}" for key in ("data", "data2") if key in stream
            ),
            other_keys=_keys_within([stream, first, second]),
        )


def _holds_nothing(value: Any) -> bool:
    return value is None or (isinstance(value, list) and all(item is None for item in value))


def _are_halves(value: Any) -> bool:
    """A list that is not empty, of numbers and of samples with none."""
    return (
        isinstance(value, list)
        and bool(value)
        and all(item is None or _number_or_none(item) is not None for item in value)
    )


def _are_pairs(value: Any) -> bool:
    """A list of pairs and of samples with none."""
    return isinstance(value, list) and all(
        item is None or (_are_halves(item) and len(item) == 2) for item in value
    )


def _position(first: Any, second: Any) -> Position:
    one, other = _finite(first), _finite(second)
    return None if one is None or other is None else (one, other)


def _finite(value: Any) -> float | None:
    number = _number_or_none(value)
    if number is None:
        return None
    try:
        held = float(number)
    except OverflowError:  # a whole number too long to be a float
        return None
    return held if math.isfinite(held) else None


def _type_name(value: Any, depth: int = 0) -> str:
    """The name of a value's Python type, and of what a list holds, three lists deep."""
    if not isinstance(value, list) or not value or depth == 3:
        return type(value).__name__
    return f"list of {' or '.join(sorted({_type_name(item, depth + 1) for item in value}))}"


def _keys_within(value: Any) -> tuple[str, ...]:
    """The keys of an object, or of the objects of a list, two lists deep."""
    found: set[str] = set()
    level = [value]
    for _ in range(3):
        for item in level:
            if isinstance(item, dict):
                found.update(
                    key if _PLAIN_KEY.fullmatch(key) else "not a plain name" for key in item
                )
        level = [inner for item in level if isinstance(item, list) for inner in item]
    return tuple(sorted(found))


class ActivityPowerCurve(_ApiModel):
    """The best power of one activity at each of the durations that were asked for."""

    id: str
    # In step with `ActivityPowerCurves.secs`; None where the activity is too short.
    watts: list[int | None] = Field(default_factory=list)


class ActivityPowerCurves(_ApiModel):
    secs: list[int] = Field(default_factory=list)
    curves: list[ActivityPowerCurve] = Field(default_factory=list)


class ActivityInterval(_ApiModel):
    """One interval of an activity as Intervals.icu draws it (spec 7.1).

    Whether a pool swim's intervals are its laps, its lengths or something else is
    not known (**Verify**); the probe `check --laps` is there to say. Every field
    is optional, and a number that comes as anything else is kept as None, so one
    odd interval does not make the whole answer unreadable.
    """

    type: str | None = None  # WORK or RECOVERY, says the API's description
    label: str | None = None
    distance: float | None = None  # metres
    moving_time: float | None = None  # seconds
    elapsed_time: float | None = None  # seconds
    average_speed: float | None = None  # metres per second
    # The interval's first and last sample in the activity's streams.
    start_index: int | None = None
    end_index: int | None = None
    # The names of every field the interval came with whose value is not null,
    # sorted, those not read here included; their values are dropped. Only the
    # probe prints them.
    fields_with_a_value: tuple[str, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def _name_the_fields(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return {**value, "fields_with_a_value": _names_with_a_value(value)}
        return value

    @field_validator("type", "label", mode="before")
    @classmethod
    def _text(cls, value: Any) -> Any:
        return _text_or_none(value)

    @field_validator("distance", "moving_time", "elapsed_time", "average_speed", mode="before")
    @classmethod
    def _number(cls, value: Any) -> Any:
        return _number_or_none(value)

    @field_validator("start_index", "end_index", mode="before")
    @classmethod
    def _index(cls, value: Any) -> Any:
        return _whole_number_or_none(value)


class ActivityIntervals(_ApiModel):
    """What `GET /activity/{id}/intervals` answers (spec 7.1)."""

    id: str | None = None
    analyzed: str | None = None
    icu_intervals: list[ActivityInterval] = Field(default_factory=list)
    # Groups of similar intervals; their shape is not read, only how many there are.
    icu_groups: list[Any] = Field(default_factory=list, repr=False)
    # The names of every key of the answer, sorted, a null one included. Only the
    # probe prints them.
    keys_of_the_answer: tuple[str, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def _name_the_keys(cls, value: Any) -> Any:
        if isinstance(value, dict):
            keys = tuple(sorted(str(key) for key in value))
            return {**value, "keys_of_the_answer": keys}
        return value

    @field_validator("analyzed", mode="before")
    @classmethod
    def _text(cls, value: Any) -> Any:
        return _text_or_none(value)

    @field_validator("icu_intervals", "icu_groups", mode="before")
    @classmethod
    def _none_is_empty(cls, value: Any) -> Any:
        return [] if value is None else value


class Event(_ApiModel):
    """An event on the athlete's calendar, such as a planned workout (spec 14.2)."""

    id: int
    # A UUID the server makes for the event.
    uid: str | None = None
    # Ours: the planned session's id, when the event was sent by this application.
    external_id: str | None = None
    oauth_client_id: int | None = None
    category: str | None = None  # WORKOUT, NOTE, ...
    type: str | None = None  # the sport, such as Ride
    name: str | None = None
    description: str | None = None
    # Local wall-clock time, with no zone.
    start_date_local: datetime | None = None
    # Local wall-clock time, listed in the API's description with nothing more said.
    # How a real event over several days fills it (its last day, or the day after)
    # is not yet seen (spec 7.1).
    end_date_local: datetime | None = None
    indoor: bool | None = None
    moving_time: int | None = None  # seconds
    # Intervals.icu's own load for the event, which can be held against ours.
    training_load: int | None = Field(default=None, alias="icu_training_load")
    updated: datetime | None = None
    # The record exactly as the API sent it, so a caller can tell which field
    # names a reply carried. Left out of the repr, as for an activity.
    raw: dict[str, Any] = Field(default_factory=dict, repr=False)

    @model_validator(mode="before")
    @classmethod
    def _keep_the_payload(cls, value: Any) -> Any:
        if isinstance(value, dict) and "raw" not in value:
            return {**value, "raw": value}
        return value


class EventToSend(BaseModel):
    """What this application sends for an event (spec 14.2).

    Frozen, and it refuses fields it does not know, so nothing reaches the far
    side by accident. It has no id: an event's id only ever goes into a path or
    a delete entry.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    category: Literal["WORKOUT"] = "WORKOUT"
    # The session's start in the athlete's zone, as wall-clock time with no zone.
    start_date_local: datetime
    type: str  # the sport, such as Ride
    name: str
    description: str
    indoor: bool | None = None
    external_id: str | None = None
    uid: str | None = None

    @field_validator("start_date_local")
    @classmethod
    def _local_wall_clock_time(cls, value: datetime) -> datetime:
        if value.utcoffset() is not None:
            raise ValueError(
                "must be local wall-clock time in the athlete's zone, without a time zone"
            )
        return value

    def to_payload(self) -> dict[str, Any]:
        """The JSON object to send: seconds always written, no zone, None left out."""
        payload = self.model_dump(exclude_none=True)
        payload["start_date_local"] = self.start_date_local.isoformat(timespec="seconds")
        return payload


class SportSettings(_ApiModel):
    id: int | None = None
    types: list[str] = Field(default_factory=list)
    ftp: int | None = None
    indoor_ftp: int | None = None
    lthr: int | None = None
    max_hr: int | None = None
    threshold_pace: float | None = None
    pace_units: str | None = None
    # The names of every field the group came with whose value is not null,
    # sorted, those the schema does not read included; their values are still
    # dropped. Only the check prints it, to learn what a group holds that we do
    # not read, such as a swim's (a ruling of step 2 of stage 3).
    fields_with_a_value: tuple[str, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def _name_the_fields(cls, value: Any) -> Any:
        if isinstance(value, dict):
            names = tuple(sorted(str(key) for key, held in value.items() if held is not None))
            return {**value, "fields_with_a_value": names}
        return value
