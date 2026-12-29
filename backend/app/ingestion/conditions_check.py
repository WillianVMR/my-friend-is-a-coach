"""What the stored records say of a session's temperature and altitude, as counts (spec 4.3).

    docker compose exec backend python -m app.ingestion.conditions_check

The measurement before a log of heat and altitude is built: which fields of Intervals.icu's
record hold a temperature or an altitude, on how many activities, and how far two
temperatures of one activity sit apart. Real training is health data, so it prints counts and
the names of the record's own fields, and nothing else: never a value, a date, an id or a
name of an activity.

No field is guessed at: it looks at every top-level key of the record whose name holds one of
`PARTS`. A name is matched by its letters alone, so a key of something else may be listed
(`tempo` holds `temp`); the names are printed for a person to tell them apart, and such a key
counts in the lines on temperatures too. A field the athlete defined at Intervals.icu is
listed under the name the athlete gave it, should it hold one of them.

It prints which database it reads first, host and name, never a password. It opens a
read-only transaction and writes nothing.

The database it reads may be many migrations behind, so it relies only on columns that every
revision since 0006 has, and names each one: of `activity`, `id`, `athlete_id`, `sport`,
`indoor`, `raw`, `deleted_at` and `is_canonical` (the last two are what `Activity.counts`
reads); of `activity_stream`, `activity_id` and `channel`. So it cannot say which activities
were read from a file and not from Intervals.icu: those hold no such key.

An activity whose `indoor` is not known counts as outdoors, as for a run's grade factor.
"""

import math
import sys
import uuid
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any, TextIO

from sqlalchemy import Engine, exists, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.auth.accounts import owner_athlete_id
from app.db.models import Activity, ActivityStream
from app.db.session import create_db_engine
from app.settings import Settings, get_settings

# What a key's name has to hold to be counted, whatever its capitals.
TEMPERATURE = "temp"
PARTS = (TEMPERATURE, "weather", "feels", "altitude", "elevation")

# The bands of how far two temperatures sit apart: under the first, up to the second with
# both ends included, and over it.
CLOSE = 2
FAR = 5
BAND_NAMES = (f"under {CLOSE}", f"{CLOSE} to {FAR}", f"over {FAR}")

SPORTS = {"bike": "rides", "run": "runs", "swim": "swims", "other": "other sports"}

# A sport, and whether indoors.
Group = tuple[str, bool]


@dataclass(frozen=True)
class Stored:
    """What the count needs to know about one activity that counts."""

    sport: str
    indoor: bool | None
    # The record as Intervals.icu sent it. Only its keys and kinds are ever printed.
    record: Mapping[str, Any]
    has_altitude_stream: bool

    @property
    def group(self) -> Group:
        return self.sport, self.indoor is True


@dataclass
class KeyCounts:
    """On how many activities a key is there, and on how many its value is a number."""

    present: Counter[Group] = field(default_factory=Counter)
    number: Counter[Group] = field(default_factory=Counter)


@dataclass
class ConditionsReport:
    activities: Counter[Group] = field(default_factory=Counter)
    # Activities whose `indoor` is not known, counted as outdoors.
    place_unknown: int = 0
    keys: dict[str, KeyCounts] = field(default_factory=dict)
    # By two keys that hold `temp`, in the order of their names: a count for each band.
    pairs: dict[tuple[str, str], list[int]] = field(default_factory=dict)
    # Outdoor activities with no number under a key that holds `temp`.
    outdoors_without_temperature: Counter[Group] = field(default_factory=Counter)
    altitude_streams: Counter[Group] = field(default_factory=Counter)


def count(activities: Iterable[Stored]) -> ConditionsReport:
    """Count what the report prints. Pure: it keeps no value of any activity."""
    report = ConditionsReport()
    for one in activities:
        group = one.group
        report.activities[group] += 1
        report.place_unknown += one.indoor is None
        report.altitude_streams[group] += one.has_altitude_stream
        temperatures: dict[str, float] = {}
        for key, value in one.record.items():
            if not any(part in key.lower() for part in PARTS):
                continue
            counts = report.keys.setdefault(key, KeyCounts())
            counts.present[group] += 1
            if not _is_number(value):
                continue
            counts.number[group] += 1
            if TEMPERATURE in key.lower():
                temperatures[key] = value
        for first, second in combinations(sorted(temperatures), 2):
            bands = report.pairs.setdefault((first, second), [0] * len(BAND_NAMES))
            bands[_band(temperatures[first], temperatures[second])] += 1
        _, indoors = group
        report.outdoors_without_temperature[group] += not indoors and not temperatures
    return report


def _is_number(value: object) -> bool:
    """Whether a value of the record is a JSON number: a true or a false is none."""
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _band(first: float, second: float) -> int:
    # Rounded so that a difference on an edge on paper is on it here too.
    apart = round(abs(first - second), 9)
    return 0 if apart < CLOSE else 1 if apart <= FAR else 2


def measure(session: Session, athlete_id: uuid.UUID | None) -> ConditionsReport:
    """Count, over the athlete's activities that count, what the report prints."""
    altitude = exists().where(
        ActivityStream.activity_id == Activity.id, ActivityStream.channel == "altitude"
    )
    rows = session.execute(
        select(Activity.sport, Activity.indoor, Activity.raw, altitude).where(
            Activity.athlete_id == athlete_id, Activity.counts
        )
    )
    return count(
        Stored(sport=sport, indoor=indoor, record=raw, has_altitude_stream=has_altitude)
        for sport, indoor, raw, has_altitude in rows
    )


def run_check(engine: Engine, *, out: TextIO) -> ConditionsReport:
    """Measure the owner's athlete inside a read-only transaction, print the report, and write
    nothing."""
    with Session(engine) as session:
        session.execute(text("set transaction read only"))
        try:
            report = measure(session, owner_athlete_id(session))
        finally:
            session.rollback()
    print_report(report, out)
    return report


def print_report(report: ConditionsReport, out: TextIO) -> None:
    """The report as plain text, each line readable without the code."""

    def say(line: str) -> None:
        print(line, file=out)

    every = report.activities.total()
    outdoors = sum(held for (_, indoors), held in report.activities.items() if not indoors)
    say(f"Activities that count: {_by_group(report.activities)}")
    say(f"  Of those, not known to be indoors or not, counted as outdoors: {report.place_unknown}")

    held = ", ".join(PARTS[:-1])
    say(f"1. The fields of the stored record whose name holds {held} or {PARTS[-1]}.")
    if not report.keys:
        say("  None.")
    for key, counts in sorted(report.keys.items()):
        say(f"  {key}, there on: {_by_group(counts.present)}")
        say(f"  {key}, a number on: {_by_group(counts.number)}")

    say(
        f"2. Two of those fields that hold {TEMPERATURE}, on the activities where both are "
        "numbers: how many by how far apart the two are."
    )
    if not report.pairs:
        say("  None.")
    for (first, second), bands in sorted(report.pairs.items()):
        spread = ", ".join(f"{name}: {held}" for name, held in zip(BAND_NAMES, bands, strict=True))
        say(f"  {first} and {second}, on {sum(bands)}: {spread}")

    say("3. What is missing, and what could be worked out.")
    without = report.outdoors_without_temperature
    say(
        f"  Outdoors with no number in a field that holds {TEMPERATURE}: {without.total()} of "
        f"{outdoors} ({_by_sport(without)})"
    )
    say(
        f"  With a stored altitude stream, of the {every} that count: "
        f"{_by_group(report.altitude_streams)}"
    )
    say("Finished: every line above was printed, and nothing was written to the database.")


def main(*, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    # Host and database name only: the URL also holds a password.
    target = make_url(settings.database_url.get_secret_value())
    print(f"Database: {target.database} on {target.host}", flush=True)
    engine = create_db_engine(settings)
    try:
        run_check(engine, out=sys.stdout)
    finally:
        engine.dispose()
    return 0


def _by_group(counts: Counter[Group]) -> str:
    """The count, then each sport's outdoors and indoors."""
    split = ", ".join(
        f"{name} {counts[sport, False]} outdoors and {counts[sport, True]} indoors"
        for sport, name in SPORTS.items()
    )
    return f"{counts.total()} ({split})"


def _by_sport(counts: Counter[Group]) -> str:
    return ", ".join(
        f"{name} {counts[sport, False] + counts[sport, True]}" for sport, name in SPORTS.items()
    )


if __name__ == "__main__":
    sys.exit(main())
