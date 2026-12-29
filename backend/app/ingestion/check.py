"""Check the Intervals.icu connection with real calls.

    uv run python -m app.ingestion.check
    uv run python -m app.ingestion.check --laps
    uv run python -m app.ingestion.check --positions
    uv run python -m app.ingestion.check [--laps | --positions] --env-file PATH

Needs INTERVALS_API_KEY, from the application's settings, or, with --env-file, read as
the probe of spec 14.2 reads it: from the environment or the file named (the environment
wins), with no other line of the file, no other setting and no database URL used.

It reports what each endpoint returned as counts and names of things, never a
person's name or a measurement, so the output can be pasted into a chat or an issue.
Of the sport settings it says which fields each group holds and, of a threshold
pace, only yes or no facts about its form (`pace_form`), so the unit Intervals.icu
stores it in can be told apart without the number ever being printed.

With --laps it is the probe of a pool swim's laps instead (stage 5, step A3): it
reads the activities of the last 90 days, keeps the pool swims and asks the
intervals of the newest 40 of them, one after another, to learn whether a pool
swim's intervals are its laps, its lengths or something else. It prints counts,
field names and yes or no facts only: never a time, a pace, a speed, a distance
of one swim or one interval, a date, a name, a label or an id, and of an error
only its kind and its status. The one number it prints of a record is a pool's
length, tallied, which is not personal (25, 50) and shows a unit other than
metres. It touches no database and sends nothing but reads.

With --positions it is the probe of an activity's positions instead (P4a): it reads
the activities of the last 90 days and asks the positions of the newest 5 outdoors
with a distance, one call each, to learn whether Intervals.icu gives a stream of type
latlng to a personal key, for recordings of which service, in which shape, whether it
lines up with the time, how many of its points are empty, and how many are exactly 0
and 0, which a device or the service may write where it has no fix. It prints counts,
names of services, of types and of keys only: never a coordinate or anything worked out
from one, nor an id, a name, a date or a time.

It answers 0 when it ran through, 1 when Intervals.icu failed, and 2 when --env-file
gave no key.
"""

import argparse
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TextIO

from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.schemas import (
    Activity,
    ActivityInterval,
    ActivityIntervals,
    ActivityPositions,
    PositionShape,
)
from app.ingestion.sport import is_pool_swim as is_pool_swim_type
from app.ingestion.sport import sport_of
from app.publishing import probe
from app.settings import get_settings

DAYS = 14
NAMED_STREAMS = ("watts", "heartrate")

# How close to a whole number counts as whole, in the form of a threshold pace.
WHOLE_WITHIN = 0.01
# A name from a response is printed only when it is made of these, so that
# nothing odd it holds reaches a terminal.
_PLAIN_NAME = re.compile(r"[A-Za-z0-9_]+")

type Connect = Callable[[str], IntervalsClient]


def connect_to_intervals(api_key: str) -> IntervalsClient:
    """The real client of a key read with --env-file. It cannot write."""
    return IntervalsClient(api_key)


def run_check(client: IntervalsClient, *, today: date, out: TextIO) -> None:
    oldest = today - timedelta(days=DAYS)

    athlete = client.get_athlete()
    print(f"Athlete: found, time zone {athlete.timezone}", file=out)

    groups = client.list_sport_settings()
    print(f"Sport settings: {len(groups)} groups", file=out)
    for group in groups:
        print(
            f"  {', '.join(group.types)}: FTP {_is_set(group.ftp)}, "
            f"indoor FTP {_is_set(group.indoor_ftp)}, LTHR {_is_set(group.lthr)}, "
            f"maximum HR {_is_set(group.max_hr)}, "
            f"threshold pace {_is_set(group.threshold_pace)}, "
            f"pace units {_unit(group.pace_units)}",
            file=out,
        )
        print(f"    fields with a value: {_names(group.fields_with_a_value)}", file=out)
        if group.threshold_pace is not None:
            print(f"    threshold pace: {_describe(pace_form(group.threshold_pace))}", file=out)

    activities = client.list_activities(oldest=oldest, newest=today)
    with_data = [activity for activity in activities if not activity.is_stub]
    print(
        f"Activities since {oldest}: {len(activities)}, of which "
        f"{len(activities) - len(with_data)} without data",
        file=out,
    )
    if with_data:
        print(f"  types: {_tally(activity.type for activity in with_data)}", file=out)
    if activities:
        print(f"  sources: {_tally(activity.source for activity in activities)}", file=out)

    if with_data:
        newest = with_data[0]  # the API lists newest first
        everything = client.get_activity_streams(newest.id)
        described = ", ".join(
            sorted(
                f"{s.type} ({len(s.data) if s.data is not None else 0} samples)" for s in everything
            )
        )
        print(f"Streams of the newest activity with data: {described}", file=out)
        named = client.get_activity_streams(newest.id, types=NAMED_STREAMS)
        print(
            f"  asked for {' and '.join(NAMED_STREAMS)} by name, got: "
            f"{', '.join(sorted(s.type for s in named))}",
            file=out,
        )
    else:
        print("Streams: no activity with data to ask about", file=out)

    days = client.list_wellness(oldest=oldest, newest=today)
    print(
        f"Wellness since {oldest}: {len(days)} days; "
        f"resting HR on {sum(d.resting_hr is not None for d in days)}, "
        f"HRV on {sum(d.hrv is not None for d in days)}, "
        f"sleep on {sum(d.sleep_seconds is not None for d in days)}",
        file=out,
    )

    limit = client.rate_limit
    if limit is None:
        print("Rate limit: not reported", file=out)
    else:
        print(
            f"Rate limit: {limit.window_remaining} of {limit.window_limit} left in this "
            f"15-minute window, {limit.daily_remaining} of {limit.daily_limit} today",
            file=out,
        )


@dataclass(frozen=True)
class PaceForm:
    """Yes or no facts about a threshold pace, from which its unit can be told.

    Intervals.icu's threshold pace could be a speed in metres per second, a pace
    in minutes or one in seconds; the number itself is never printed.
    """

    # Below 30: a speed in m/s or a pace in minutes, not one in seconds.
    below_30: bool
    # 1000 / it is a whole number: a speed in m/s made from a whole number of
    # seconds per kilometre.
    per_km_whole: bool
    # 100 / it is a whole number: the same for seconds per 100 m.
    per_100m_whole: bool
    # It x 60 is a whole number: minutes per kilometre written to the second.
    minutes_whole: bool


def pace_form(value: float) -> PaceForm | None:
    """The form of a threshold pace, or None when it is not a positive number.

    Whole means within `WHOLE_WITHIN` of a whole number. Something that is not
    finite counts as not a positive number too (a ruling of step 2 of stage 3).
    """
    if not math.isfinite(value) or value <= 0:
        return None
    return PaceForm(
        below_30=value < 30,
        per_km_whole=_whole(1000 / value),
        per_100m_whole=_whole(100 / value),
        minutes_whole=_whole(value * 60),
    )


def _whole(number: float) -> bool:
    return abs(number - round(number)) <= WHOLE_WITHIN


def _describe(form: PaceForm | None) -> str:
    if form is None:
        return "not a positive number"
    return (
        f"below 30 {_yes(form.below_30)}; 1000 / pace whole {_yes(form.per_km_whole)}; "
        f"100 / pace whole {_yes(form.per_100m_whole)}; "
        f"pace x 60 whole {_yes(form.minutes_whole)}"
    )


def _yes(fact: bool) -> str:
    return "yes" if fact else "no"


def _unit(name: str | None) -> str:
    """The name of a unit as Intervals.icu gives it, printed only if it is a plain name."""
    if name is None:
        return "not set"
    return name if _PLAIN_NAME.fullmatch(name) else "set, not a plain name"


def _names(names: Iterable[str]) -> str:
    """Field names, sorted: the plain ones printed, the others only counted."""
    every = list(names)
    plain = sorted(name for name in every if _PLAIN_NAME.fullmatch(name))
    said = ", ".join(plain) if plain else "none"
    odd = len(every) - len(plain)
    if odd == 1:
        return f"{said}; 1 more not a plain name, not printed"
    if odd:
        return f"{said}; {odd} more not plain names, not printed"
    return said


def _is_set(value: object) -> str:
    return "set" if value is not None else "not set"


def _tally(values: Iterable[str | None]) -> str:
    counts = Counter(str(value) for value in values)
    return ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))


# --- the probe of a pool swim's laps (stage 5, step A3) -----------------------------------

LAPS_DAYS = 90
# The most swims whose intervals are asked, the newest first, one call each.
MOST_SWIMS_ASKED = 40
# The intervals' distances add up to the swim's when they are within 1% of it.
ADDS_UP_WITHIN = 0.01
# An interval is a whole number of pool lengths within a hundredth of a length.
LENGTHS_WITHIN = 0.01
# The record's fields about a pool swim's laps, as the activity list gives them.
LAP_FIELDS = ("pool_length", "lengths", "icu_lap_count")
# How many intervals a swim has, in bands: each is a lowest count and its name.
BANDS = ((0, "0"), (1, "1"), (2, "2 to 5"), (6, "6 to 20"), (21, "21 to 60"), (61, "over 60"))
LONG_ENOUGH = (200, 400)  # metres
# The one call of the probe whose failure ends it, as the client's errors name it.
ACTIVITIES_PATH = "/athlete/0/activities"
# The interval types counted apart; any other type, or none, is "other".
WORK = "WORK"
KINDS = (WORK, "RECOVERY", "other")
# What an interval's distance is: above zero, zero (or less), or none at all.
DISTANCE_KINDS = ("above zero", "zero", "none")
# An interval is exactly 200 m or 400 m within a quarter of a metre: a hundredth of
# a 25 m pool's length, the tolerance of a whole number of lengths.
EXACTLY_WITHIN = LENGTHS_WITHIN * 25
# The bands of a WORK interval's distance, in the order they are printed.
DISTANCE_BANDS = (
    "under 100 m",
    "100 to under 200 m",
    "200 m",
    "over 200 to under 400 m",
    "400 m",
    "over 400 to 800 m",
    "over 800 m",
)
# A distance that is not a whole number of pool lengths is nearly a whole number of
# 50 m when it is within one pool length of one: a rough "nearly".
NEARLY_OF = 50.0  # metres
# An interval's average speed agrees with its distance over its moving time within 2%.
SPEED_WITHIN = 0.02


def is_swim(activity: Activity) -> bool:
    """A swim of any kind: a type `sport.py` files under swim."""
    return activity.type is not None and sport_of(activity.type) == "swim"


def is_pool_swim(activity: Activity) -> bool:
    """A swim in a pool, by the rule of `sport.py` the pass of the laps reads too.

    The record's `pool_length` is not part of the rule: the probe counts how many
    pool swims carry one, which says whether the type alone is enough.
    """
    return is_pool_swim_type(activity.type)


@dataclass(frozen=True)
class SwimLaps:
    """Yes or no facts about one pool swim's intervals; None where they cannot be told."""

    intervals: int
    adds_up: bool | None
    whole_lengths: bool | None
    as_many_as_lap_count: bool | None
    as_many_as_lengths: bool | None
    longest_at_least: tuple[bool, ...]
    every_moving_time_above_zero: bool | None
    # The same two facts as adds_up and whole_lengths, of the WORK intervals alone.
    work_adds_up: bool | None
    work_whole_lengths: bool | None
    # A WORK interval of exactly 200 m in the swim, and one of exactly 400 m.
    work_exactly_200_400: tuple[bool, bool]
    # How many intervals more than icu_lap_count (fewer when below zero).
    beyond_lap_count: int | None


def swim_laps(swim: Activity, answer: ActivityIntervals) -> SwimLaps:
    """What one swim's intervals say against its record. A fact about every
    interval, or about their sum, is None for a swim with no interval."""
    intervals = answer.icu_intervals
    distances = [interval.distance for interval in intervals]
    known = [distance for distance in distances if distance is not None]
    every_distance = bool(intervals) and len(known) == len(intervals)

    adds_up: bool | None = None
    if every_distance:
        adds_up = _adds_up(known, swim.distance)

    whole_lengths: bool | None = None
    pool = _pool(swim)
    if intervals and pool is not None:
        whole_lengths = every_distance and all(whole_lengths_of(d, pool) for d in known)

    work = [interval.distance for interval in intervals if kind(interval) == WORK]
    work_known = [distance for distance in work if distance is not None]
    work_above_zero = [distance for distance in work_known if distance > 0]
    work_adds_up: bool | None = None
    if work and len(work_known) == len(work):
        work_adds_up = _adds_up(work_known, swim.distance)
    work_whole_lengths: bool | None = None
    if work_above_zero and pool is not None:
        work_whole_lengths = all(whole_lengths_of(d, pool) for d in work_above_zero)

    return SwimLaps(
        intervals=len(intervals),
        adds_up=adds_up,
        whole_lengths=whole_lengths,
        as_many_as_lap_count=_same_count(len(intervals), swim.icu_lap_count),
        as_many_as_lengths=_same_count(len(intervals), swim.lengths),
        longest_at_least=tuple(any(d >= metres for d in known) for metres in LONG_ENOUGH),
        every_moving_time_above_zero=(
            all(i.moving_time is not None and i.moving_time > 0 for i in intervals)
            if intervals
            else None
        ),
        work_adds_up=work_adds_up,
        work_whole_lengths=work_whole_lengths,
        work_exactly_200_400=(
            any(_exactly(d, 200) for d in work_above_zero),
            any(_exactly(d, 400) for d in work_above_zero),
        ),
        beyond_lap_count=(
            None if swim.icu_lap_count is None else len(intervals) - swim.icu_lap_count
        ),
    )


def _adds_up(distances: list[float], swim_distance: float | None) -> bool | None:
    """Whether the distances add up to the swim's within 1%; None without the swim's."""
    if swim_distance is None or swim_distance <= 0:
        return None
    return abs(sum(distances) - swim_distance) <= ADDS_UP_WITHIN * swim_distance


def _pool(swim: Activity) -> float | None:
    """The swim's pool length, when it is above zero."""
    pool = swim.pool_length
    return pool if pool is not None and pool > 0 else None


def whole_lengths_of(distance: float, pool: float) -> bool:
    """A distance is a whole number of pool lengths, within a hundredth of a length."""
    return abs(distance / pool - round(distance / pool)) <= LENGTHS_WITHIN


def nearly_fifties(distance: float, pool: float) -> bool:
    """A distance within one pool length of a whole number of 50 m."""
    return abs(distance - NEARLY_OF * round(distance / NEARLY_OF)) <= pool


def kind(interval: ActivityInterval) -> str:
    """An interval's type as the probe counts it: WORK, RECOVERY or other."""
    return interval.type if interval.type in KINDS[:2] else "other"


def distance_kind(distance: float | None) -> str:
    """Whether an interval carries a distance above zero, zero (or less), or none."""
    if distance is None:
        return "none"
    return "above zero" if distance > 0 else "zero"


def distance_band(distance: float) -> str:
    """The band of a WORK interval's distance in metres, exactly 200 and 400 within
    `EXACTLY_WITHIN`."""
    if _exactly(distance, 200):
        return "200 m"
    if _exactly(distance, 400):
        return "400 m"
    if distance < 100:
        return "under 100 m"
    if distance < 200:
        return "100 to under 200 m"
    if distance < 400:
        return "over 200 to under 400 m"
    if distance <= 800:
        return "over 400 to 800 m"
    return "over 800 m"


def _exactly(distance: float, metres: float) -> bool:
    return abs(distance - metres) <= EXACTLY_WITHIN


def speed_agrees(interval: ActivityInterval) -> bool | None:
    """Whether the average speed is the distance over the moving time within 2%;
    None unless all three are there and the distance and moving time above zero."""
    distance, moving, speed = interval.distance, interval.moving_time, interval.average_speed
    if distance is None or moving is None or speed is None or distance <= 0 or moving <= 0:
        return None
    return abs(speed - distance / moving) <= SPEED_WITHIN * (distance / moving)


def moving_is_elapsed(interval: ActivityInterval) -> bool | None:
    """Whether the moving time equals the elapsed time; None without either."""
    if interval.moving_time is None or interval.elapsed_time is None:
        return None
    return interval.moving_time == interval.elapsed_time


def pool_length_name(value: object) -> str:
    """A pool length as a plain number (a pool's length is not personal), or what it is not."""
    if value is None:
        return "none"
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return "not a number"
    return f"{float(value):g}"


def _same_count(intervals: int, count: int | None) -> bool | None:
    return None if count is None else intervals == count


def band(intervals: int) -> str:
    """The band a number of intervals falls in."""
    return [name for lowest, name in BANDS if intervals >= lowest][-1]


def run_laps(client: IntervalsClient, *, today: date, out: TextIO) -> None:
    """The probe of a pool swim's laps: reads only, and prints counts only."""
    oldest = today - timedelta(days=LAPS_DAYS)
    activities = client.list_activities(oldest=oldest, newest=today)
    swims = [activity for activity in activities if is_swim(activity)]
    pool = sorted((swim for swim in swims if is_pool_swim(swim)), key=_start, reverse=True)
    asked = pool[:MOST_SWIMS_ASKED]

    answered: list[tuple[Activity, ActivityIntervals]] = []
    refused: Counter[str] = Counter()
    for swim in asked:
        path = f"/activity/{swim.id}/intervals"
        try:
            answered.append((swim, client.get_activity_intervals(swim.id)))
        except IntervalsError as error:
            refused[error_kind(error, path)] += 1

    print(f"Pool swims' intervals, the last {LAPS_DAYS} days", file=out)
    said_refused = f" ({counted(refused)})" if refused else ""
    print(
        f"Swims: {len(swims)}, pool swims {len(pool)}; asked {len(asked)}, "
        f"answered {len(answered)}, refused {sum(refused.values())}{said_refused}",
        file=out,
    )
    numbers = ", ".join(
        f"{field} {sum(_a_number(swim.raw.get(field)) for swim in pool)}" for field in LAP_FIELDS
    )
    print(f"Pool swims carrying, as a number: {numbers}", file=out)
    others = ", ".join(
        f"{field} {sum(_held_not_a_number(swim.raw.get(field)) for swim in pool)}"
        for field in LAP_FIELDS
    )
    print(f"  holding something else: {others}", file=out)

    facts = [swim_laps(swim, answer) for swim, answer in answered]
    per_band = Counter(band(fact.intervals) for fact in facts)
    print(
        "Intervals per swim: " + ", ".join(f"{name}: {per_band[name]}" for _, name in BANDS),
        file=out,
    )
    keys = sorted({key for _, answer in answered for key in answer.keys_of_the_answer})
    print(f"Keys of the answer: {_names(keys)}", file=out)
    fields = sorted(
        {
            name
            for _, answer in answered
            for interval in answer.icu_intervals
            for name in interval.fields_with_a_value
        }
    )
    print(f"Interval fields with a value: {_names(fields)}", file=out)
    types = Counter(
        plain_value(interval.type) for _, answer in answered for interval in answer.icu_intervals
    )
    print(f"Intervals by type: {counted(types) or 'none'}", file=out)

    with_intervals = [fact for fact in facts if fact.intervals > 0]
    print(f"Of the {len(with_intervals)} swims answered with at least one interval:", file=out)
    print(
        f"  distances add up to the swim's within 1%: {_of(f.adds_up for f in with_intervals)}",
        file=out,
    )
    print(
        "  every distance a whole number of pool lengths: "
        f"{_of(f.whole_lengths for f in with_intervals)}",
        file=out,
    )
    print(
        "  as many intervals as icu_lap_count: "
        f"{_of(f.as_many_as_lap_count for f in with_intervals)}; as many as lengths: "
        f"{_of(f.as_many_as_lengths for f in with_intervals)}",
        file=out,
    )
    for place, metres in enumerate(LONG_ENOUGH):
        print(
            f"  an interval of {metres} m or longer: "
            f"{sum(f.longest_at_least[place] for f in with_intervals)}",
            file=out,
        )
    print(
        "  every moving time above zero: "
        f"{_of(f.every_moving_time_above_zero for f in with_intervals)}",
        file=out,
    )
    print(
        "  the WORK intervals' distances alone add up to the swim's within 1%: "
        f"{_of(f.work_adds_up for f in with_intervals)}",
        file=out,
    )
    print(
        "  every WORK distance a whole number of pool lengths: "
        f"{_of(f.work_whole_lengths for f in with_intervals)}",
        file=out,
    )
    beyond = [f.beyond_lap_count for f in with_intervals if f.beyond_lap_count is not None]
    print(
        "  not as many intervals as icu_lap_count: more on "
        f"{sum(b > 0 for b in beyond)}, fewer on {sum(b < 0 for b in beyond)}",
        file=out,
    )
    exactly = [f.work_exactly_200_400 for f in with_intervals]
    print(
        "  a WORK interval of exactly 200 m and one of exactly 400 m: "
        f"{sum(a and b for a, b in exactly)}; either: {sum(a or b for a, b in exactly)}",
        file=out,
    )

    pairs = [(swim, i) for swim, answer in answered for i in answer.icu_intervals]
    carrying = Counter((kind(i), distance_kind(i.distance)) for _, i in pairs)
    print(
        "Intervals' distances by type: "
        + "; ".join(
            f"{k} " + ", ".join(f"{d} {carrying[k, d]}" for d in DISTANCE_KINDS) for k in KINDS
        ),
        file=out,
    )
    work = [
        (swim, i)
        for swim, i in pairs
        if kind(i) == WORK and i.distance is not None and i.distance > 0
    ]
    print(f"WORK intervals with a distance above zero: {len(work)}", file=out)
    bands = Counter(distance_band(i.distance) for _, i in work if i.distance is not None)
    print(
        "  by distance: " + ", ".join(f"{name} {bands[name]}" for name in DISTANCE_BANDS),
        file=out,
    )
    in_a_pool = [
        (i.distance, length)
        for swim, i in work
        if i.distance is not None and (length := _pool(swim)) is not None
    ]
    not_whole = [(d, length) for d, length in in_a_pool if not whole_lengths_of(d, length)]
    print(
        f"  in a swim with a pool length: {len(in_a_pool)}; a whole number of pool lengths "
        f"{len(in_a_pool) - len(not_whole)}, not {len(not_whole)}; of those not, within a "
        f"pool length of a whole number of 50 m {sum(nearly_fifties(d, p) for d, p in not_whole)}",
        file=out,
    )
    print(
        "  average speed within 2% of distance over moving time: "
        f"{_of(speed_agrees(i) for _, i in work)}",
        file=out,
    )
    print(
        "Moving time equal to elapsed time: "
        + ", ".join(
            f"{k} {_of(moving_is_elapsed(i) for _, i in pairs if kind(i) == k)}" for k in KINDS
        ),
        file=out,
    )
    lengths = Counter(pool_length_name(swim.raw.get("pool_length")) for swim in pool)
    print(f"Pool lengths of the pool swims: {_pool_lengths(lengths) or 'none'}", file=out)


def _pool_lengths(counts: Counter[str]) -> str:
    """The tally of pool lengths, the numbers first in their order."""

    def order(name: str) -> tuple[int, float, str]:
        try:
            return (0, float(name), name)
        except ValueError:
            return (1, 0.0, name)

    return ", ".join(f"{name} {counts[name]}" for name in sorted(counts, key=order))


def error_kind(error: IntervalsError, path: str) -> str:
    """An error's kind and, where it has one, its HTTP status: nothing else of it.

    The status is read from this module's own message after the path, which
    holds the activity's id and is never printed.
    """
    kind = type(error).__name__
    status = re.match(r"HTTP (\d{3})\b", str(error).removeprefix(f"{path}: "))
    return f"{kind} HTTP {status.group(1)}" if status else kind


def _start(activity: Activity) -> datetime:
    """When the activity started, local wall-clock time, for the newest first."""
    start = activity.start_date_local
    return datetime.min if start is None else start.replace(tzinfo=None)


def _a_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _held_not_a_number(value: object) -> bool:
    return value is not None and not _a_number(value)


def plain_value(value: str | None) -> str:
    """A value of a field, such as an interval's type, printed only if it is a plain name."""
    if value is None:
        return "none"
    return value if _PLAIN_NAME.fullmatch(value) else "not a plain name"


def counted(counts: Counter[str]) -> str:
    return ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))


def _of(facts: Iterable[bool | None]) -> str:
    """Yes on how many, of how many it could be told on."""
    told = [fact for fact in facts if fact is not None]
    return f"{sum(told)} of {len(told)}"


# --- the probe of an activity's positions (P4a) --------------------------------------------

POSITIONS_DAYS = 90
# The most activities whose positions are asked, the newest first, one call each.
MOST_POSITIONS_ASKED = 5
SHAPES: tuple[PositionShape, ...] = ("two lists", "pairs", "other", "none")
KNOWN_SHAPES = ("two lists", "pairs")
# No half of a position is further from 0 than this, whichever of the two it is.
DEGREES_MOST = 180


def is_outdoors(activity: Activity) -> bool:
    """Not marked as indoors, not of a virtual type and not in a pool."""
    virtual = activity.type is not None and activity.type.startswith("Virtual")
    return not (activity.trainer or virtual or is_pool_swim(activity))


def within_degrees(answer: ActivityPositions) -> bool | None:
    """Whether both halves of every position are within plus or minus 180; None without one.

    Which of the two is the latitude is not checked, here or anywhere in the probe: any
    check of it (a half beyond 90, the sign of one, how far apart they lie) would say
    something about where the athlete trains.
    """
    fixes = [position for position in answer.positions if position is not None]
    if not fixes:
        return None
    return all(abs(half) <= DEGREES_MOST for position in fixes for half in position)


def zero_and_zero(answer: ActivityPositions) -> int:
    """How many positions are exactly 0 and 0, both halves; -0.0 is 0.

    This may be counted where the order of the halves may not be checked (`within_degrees`):
    0 and 0 is a point in the open sea where no one trains, so the count says only whether a
    device or the service wrote a placeholder, and nothing about where the athlete is. It
    stays a count: never where in the recording, when, or in which activity.
    """
    return sum(position == (0, 0) for position in answer.positions)


def run_positions(client: IntervalsClient, *, today: date, out: TextIO) -> None:
    """The probe of an activity's positions: reads only, and prints counts only."""
    oldest = today - timedelta(days=POSITIONS_DAYS)
    activities = client.list_activities(oldest=oldest, newest=today)
    with_data = [activity for activity in activities if not activity.is_stub]
    outdoors = sorted(
        (a for a in with_data if is_outdoors(a) and a.distance is not None and a.distance > 0),
        key=_start,
        reverse=True,
    )
    asked = outdoors[:MOST_POSITIONS_ASKED]

    by_source: list[tuple[str, ActivityPositions]] = []
    refused: Counter[str] = Counter()
    for activity in asked:
        path = f"/activity/{activity.id}/streams"
        try:
            answer = client.get_activity_positions(activity.id)
        except IntervalsError as error:
            refused[error_kind(error, path)] += 1
        else:
            by_source.append((plain_value(activity.source), answer))
    answered = [answer for _, answer in by_source]

    print(f"Positions of activities outdoors, the last {POSITIONS_DAYS} days", file=out)
    print(
        f"Activities: {len(activities)}, of which {len(activities) - len(with_data)} without "
        f"data; outdoors with a distance {len(outdoors)}, asked {len(asked)}",
        file=out,
    )
    sources = Counter(plain_value(activity.source) for activity in asked)
    print(f"  sources of those asked: {counted(sources) or 'none'}", file=out)
    said_refused = f" ({counted(refused)})" if refused else ""
    print(f"Answered {len(answered)}, refused {sum(refused.values())}{said_refused}", file=out)
    print(
        f"Answers with a latlng stream: {_of(answer.has_latlng for answer in answered)}", file=out
    )
    print(
        f"  by source: {_of_each((source, answer.has_latlng) for source, answer in by_source)}",
        file=out,
    )
    shapes = Counter(answer.shape for answer in answered)
    print(
        "Shapes of the positions: " + ", ".join(f"{shape} {shapes[shape]}" for shape in SHAPES),
        file=out,
    )
    readable = _of_each((source, answer.shape in KNOWN_SHAPES) for source, answer in by_source)
    print(f"  in two lists or in pairs, by source: {readable}", file=out)

    known = [answer for answer in answered if answer.shape in KNOWN_SHAPES]
    print(f"Of the {len(known)} answers in two lists or in pairs:", file=out)
    as_many = _of(
        None if answer.time_samples is None else len(answer.positions) == answer.time_samples
        for answer in known
    )
    print(f"  as many positions as time samples: {as_many}", file=out)
    empty = sum(position is None for answer in known for position in answer.positions)
    print(
        f"  points: {sum(len(answer.positions) for answer in known)}, of which {empty} empty",
        file=out,
    )
    zeros: Counter[str] = Counter()
    for source, answer in by_source:
        if answer.shape in KNOWN_SHAPES:
            zeros[source] += zero_and_zero(answer)  # a source with none is said, as 0
    print(f"  positions that are exactly 0 and 0: {sum(zeros.values())}", file=out)
    print(f"    by source: {counted(zeros) or 'none'}", file=out)
    print(
        "  every position that is not empty two numbers within plus or minus "
        f"{DEGREES_MOST}: {_of(within_degrees(answer) for answer in known)}",
        file=out,
    )
    others = [answer for answer in answered if answer.shape == "other"]
    if others:
        types = Counter(name for answer in others for name in answer.other_types)
        keys = Counter(name for answer in others for name in answer.other_keys)
        print(f"Another shape, its types: {counted(types) or 'none'}", file=out)
        print(f"  its keys: {counted(keys) or 'none'}", file=out)


def _of_each(facts: Iterable[tuple[str, bool]]) -> str:
    """Yes on how many of how many, for each name, the names in alphabetical order."""
    named: dict[str, list[bool]] = {}
    for name, fact in facts:
        named.setdefault(name, []).append(fact)
    return ", ".join(f"{name} {_of(named[name])}" for name in sorted(named)) or "none"


def main(argv: Sequence[str] | None = None, *, connect: Connect | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.ingestion.check",
        description="Check the Intervals.icu connection with real calls; counts only.",
    )
    parser.add_argument(
        "--env-file", type=Path, help="a file that sets INTERVALS_API_KEY; no setting is read"
    )
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument(
        "--laps",
        action="store_true",
        help="the probe of a pool swim's laps, over the last 90 days, instead",
    )
    probes.add_argument(
        "--positions",
        action="store_true",
        help="the probe of an activity's positions, over the last 90 days, instead",
    )
    args = parser.parse_args(argv)
    key = None
    if args.env_file is not None:
        key = probe.key_from(args.env_file, print)
        if key is None:
            return 2
    try:
        if key is None:
            made = IntervalsClient.from_settings(get_settings())
        else:
            # Looked up when called, so that a test can take its place.
            made = (connect or connect_to_intervals)(key.get_secret_value())
        with made as client:
            if args.laps:
                run_laps(client, today=date.today(), out=sys.stdout)
            elif args.positions:
                run_positions(client, today=date.today(), out=sys.stdout)
            else:
                run_check(client, today=date.today(), out=sys.stdout)
    except IntervalsError as error:
        if args.laps or args.positions:
            kind = error_kind(error, ACTIVITIES_PATH)
            name = "laps" if args.laps else "positions"
            print(f"Intervals.icu {name} probe failed: {kind}", file=sys.stderr)
        else:
            print(f"Intervals.icu check failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
