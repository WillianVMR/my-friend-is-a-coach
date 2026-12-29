"""Whether the athlete's workouts carry a rating at Intervals.icu, as counts (spec 17).

    uv run python -m app.ingestion.rating_check --env-file PATH [--days 90]

An athlete may rate a workout on the watch or at Intervals.icu, and its record of the
activity has two fields for it: `icu_rpe`, the effort, and `feel`. Before the check-in reads
them (its pull request 3), this counts how many records carry them and in which form.

It makes two reads, the athlete (for the time zone, so that today is the athlete's) and the
list of activities of the last 90 days, or of as many as --days says, 3650 at most. It asks
Intervals.icu itself and not what is stored: a stored record is refreshed only when a stored
field changes, so a rating given later would not be in it.

It needs INTERVALS_API_KEY, from the environment or from the file named with --env-file (the
environment wins); no other line of that file is used, no other setting is read and no database
is opened. It sends nothing but reads: its client is built unable to write. It is run by a
person, since it asks for real training.

It prints counts, yes or no, the names of the services the records came from (such as
GARMIN_CONNECT), the four sports, and the names of a record's own fields that look like a
rating, a field the athlete defined among them; a name that is not made of plain letters,
digits and underscores is only counted. It never prints a value of a rating, a date, a time, a
distance, a load, a name, a title, a device or an id, nor anything else of a record, and of an
error only its kind and its status, so the output can be pasted into a chat.

It answers 0 when it ran through, 1 when a read failed or the time zone is not known, and 2
without a key or for a command line it cannot read.
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import TextIO

from app.ingestion.check import ACTIVITIES_PATH, error_kind, plain_value
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.schemas import Activity
from app.ingestion.sport import clean_text, sport_of
from app.publishing import probe

# The days read unless --days says another number: as the check of the FIT reader's.
DAYS = 90
# Ten years, more than the check needs: no number typed may reach back past the first date
# there is, which would end in a traceback.
MOST_DAYS = 3650
# The newest days counted alone, so that a setting turned on lately shows: the plan's choice.
NEWEST_DAYS = 30

# The two fields and the range a value is taken to have, both ends included. The ranges are the
# plan's assumptions, still **Verify** (R612): this check is what tests them.
RANGES = {"icu_rpe": (1, 10), "feel": (1, 5)}

# What the name of a field holds when it may be a rating, whatever its capitals: the plan's
# guess, wide on purpose (`feels_like` holds `feel`), for a person to tell apart.
NAME_PARTS = ("rpe", "feel", "exertion", "effort")

SPORTS = ("bike", "run", "swim", "other")

# What a value is, each value in exactly one.
IN_RANGE = "whole and in range"
ZERO = "zero"
OUT_OF_RANGE = "whole, out of range otherwise"
NOT_WHOLE = "a number that is not whole"
NOT_A_NUMBER = "not a number"
CLASSES = (IN_RANGE, ZERO, OUT_OF_RANGE, NOT_WHOLE, NOT_A_NUMBER)


# --- what is counted -------------------------------------------------------------------------


@dataclass(frozen=True)
class Group:
    """Some records, and how many of them carry each of the two fields."""

    records: int
    carried: dict[str, int]


@dataclass(frozen=True)
class Values:
    """The values carried under one field: how many of each class, and how many differ."""

    classes: dict[str, int]
    different: int

    @property
    def carried(self) -> int:
        return sum(self.classes.values())


@dataclass(frozen=True)
class Counts:
    """What the records say. All but `read` and `without_data` is of the records with data."""

    read: int
    without_data: int
    # The key is there, with or without a value.
    named: dict[str, int]
    both: int
    every: Group
    by_service: dict[str, Group]
    by_sport: dict[str, Group]
    # None when nothing newer was asked to be counted alone.
    newest: Group | None
    values: dict[str, Values]
    # By the plain name of a key that looks like a rating, the records with a value under it.
    keys: dict[str, int]
    # The names that are not plain: how many, and the records with a value under one or more.
    other_names: int
    under_other_names: int


def _carries(record: Activity, field: str) -> bool:
    return record.raw.get(field) is not None


def _group(records: Sequence[Activity]) -> Group:
    return Group(
        records=len(records),
        carried={field: sum(_carries(record, field) for record in records) for field in RANGES},
    )


def _grouped(
    records: Sequence[Activity], names: Iterable[str], name_of: Callable[[Activity], str]
) -> dict[str, Group]:
    return {name: _group([r for r in records if name_of(r) == name]) for name in names}


def _service(record: Activity) -> str:
    return plain_value(record.source)


def _sport(record: Activity) -> str:
    """bike, run, swim or other, by Intervals.icu's type, cleaned as the sync cleans a text."""
    return sport_of(clean_text(record.type) or "")


def class_of(value: object, field: str) -> str:
    """Which of `CLASSES` a value is. A boolean is not a number, and 7.0 is whole."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return NOT_A_NUMBER
    if isinstance(value, float) and not value.is_integer():
        return NOT_WHOLE
    if value == 0:
        return ZERO
    lowest, highest = RANGES[field]
    return IN_RANGE if lowest <= value <= highest else OUT_OF_RANGE


def _told_apart(value: object) -> str:
    """A text that is the same for the same value: 7 and 7.0 are one, 1 and true are two."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return json.dumps(value, sort_keys=True)


def _values(records: Sequence[Activity], field: str) -> Values:
    held = [record.raw[field] for record in records if _carries(record, field)]
    classes = Counter(class_of(value, field) for value in held)
    return Values(
        classes={name: classes[name] for name in CLASSES},
        different=len({_told_apart(value) for value in held}),
    )


def _looks_like_a_rating(name: str) -> bool:
    return any(part in name.casefold() for part in NAME_PARTS)


def _is_plain(name: str) -> bool:
    return plain_value(name) == name


def count(listed: Sequence[Activity], *, newest_from: date | None) -> Counts:
    """The counts of some records; those from `newest_from` on are counted alone too."""
    records = [record for record in listed if not record.is_stub]
    names = {name for record in records for name in record.raw if _looks_like_a_rating(name)}
    plain = sorted(name for name in names if _is_plain(name))
    others = names.difference(plain)
    newest = None
    if newest_from is not None:
        newest = _group(
            [
                record
                for record in records
                if record.start_date_local is not None
                and record.start_date_local.date() >= newest_from
            ]
        )
    return Counts(
        read=len(listed),
        without_data=len(listed) - len(records),
        named={field: sum(field in record.raw for record in records) for field in RANGES},
        both=sum(all(_carries(record, field) for field in RANGES) for record in records),
        every=_group(records),
        by_service=_grouped(records, sorted({_service(r) for r in records}), _service),
        by_sport=_grouped(records, SPORTS, _sport),
        newest=newest,
        values={field: _values(records, field) for field in RANGES},
        keys={name: sum(_carries(record, name) for record in records) for name in plain},
        other_names=len(others),
        under_other_names=sum(any(_carries(r, name) for name in others) for r in records),
    )


# --- what is printed -------------------------------------------------------------------------


def _yes(fact: bool) -> str:
    return "yes" if fact else "no"


def _carrying(group: Group) -> str:
    carried = ", ".join(f"{field} on {number}" for field, number in group.carried.items())
    return f"{carried}, of {group.records}"


def _values_said(field: str, values: Values) -> list[str]:
    if not values.carried:
        return [f"Values of {field}: none"]
    lines = [f"Values of {field}: {values.carried}"]
    lines += [f"  {name}: {number}" for name, number in values.classes.items()]
    every = values.classes[IN_RANGE] == values.carried
    lines.append(f"  every value a whole number in range: {_yes(every)}")
    if values.carried > 1:
        lines.append(f"  all one and the same value: {_yes(values.different == 1)}")
        lines.append(f"  different values: {values.different}")
    return lines


def report(counts: Counts) -> list[str]:
    """The lines printed about the records read: counts, yes or no, and plain names only."""
    lines = [
        f"Activities read: {counts.read}, of which records without data: {counts.without_data}",
        "Of the records with data, how many name each field, with a value or without:",
        *(f"  {field}: {number}" for field, number in counts.named.items()),
        "How many carry a value:",
        f"  every record: {_carrying(counts.every)}",
        f"  both fields on one record: {counts.both}",
    ]
    if counts.newest is not None:
        lines.append(f"  the newest {NEWEST_DAYS} days: {_carrying(counts.newest)}")
    lines.append("By the service the record came from:")
    lines += [f"  {name}: {_carrying(group)}" for name, group in counts.by_service.items()]
    lines.append("By sport:")
    lines += [f"  {name}: {_carrying(group)}" for name, group in counts.by_sport.items()]
    for field, values in counts.values.items():
        lines += _values_said(field, values)
    lines.append(
        f"Fields whose name holds {', '.join(NAME_PARTS)}, and the records with a value under each:"
    )
    lines += [f"  {name}: {number}" for name, number in counts.keys.items()]
    lines.append(
        f"  other names, not printed: {counts.other_names}, with a value on"
        f" {counts.under_other_names}"
    )
    return lines


# --- the command line ------------------------------------------------------------------------


def run(client: IntervalsClient, *, now: probe.Clock, days: int, say: Callable[[str], None]) -> int:
    """The two reads and what they found; 0 when both were read, 1 otherwise."""
    try:
        athlete = client.get_athlete()
    except IntervalsError as error:
        say(f"Could not read the athlete: {error_kind(error, probe.ATHLETE_PATH)}")
        return 1
    today = probe.today_of(athlete.timezone, now())
    if today is None:
        say(probe.NO_ZONE)
        return 1
    try:
        listed = client.list_activities(oldest=today - timedelta(days=days), newest=today)
    except IntervalsError as error:
        say(f"Could not read the list of activities: {error_kind(error, ACTIVITIES_PATH)}")
        return 1
    newest_from = today - timedelta(days=NEWEST_DAYS) if days > NEWEST_DAYS else None
    say(f"The rating of a workout at Intervals.icu, the last {days} days: counts only")
    for line in report(count(listed, newest_from=newest_from)):
        say(line)
    return 0


def _days(text: str) -> int:
    if not (text.isascii() and text.isdigit()) or not 1 <= int(text) <= MOST_DAYS:
        raise argparse.ArgumentTypeError(f"must be a whole number of days, 1 to {MOST_DAYS}")
    return int(text)


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """The command line; a mistyped one raises SystemExit(2) after argparse says why."""
    parser = argparse.ArgumentParser(
        prog="python -m app.ingestion.rating_check",
        description="Whether workouts carry a rating at Intervals.icu. Reads only, counts only.",
    )
    parser.add_argument("--env-file", type=Path, help="a file that sets INTERVALS_API_KEY")
    parser.add_argument(
        "--days",
        type=_days,
        default=DAYS,
        help=f"how many days back, 1 to {MOST_DAYS}, {DAYS} unless said",
    )
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    connect: probe.Connect | None = None,
    clock: probe.Clock = probe._now,
    out: TextIO | None = None,
) -> int:
    say = probe._Out(out if out is not None else sys.stdout)
    try:
        args = _parse(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    key = probe.key_from(args.env_file, say)
    if key is None:
        return 2
    # The probe's own way to the real service, looked up when called, and never able to
    # write: the second argument is always False.
    make = connect if connect is not None else probe.connect_to_intervals
    with make(key.get_secret_value(), False) as client:
        return run(client, now=clock, days=args.days, say=say)


if __name__ == "__main__":
    raise SystemExit(main())
