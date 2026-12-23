"""Check our reader of FIT files against Intervals.icu, with real calls (step G3).

    uv run python -m app.ingestion.fit_check --env-file PATH [--days 90]

For each activity of the period, one after the other, it asks Intervals.icu for the original
file and the streams, and for a pool swim's intervals. It reads the file with our own reader
(`app.ingestion.fit`) and counts, for the bike, the run, the swim and any other sport, how many
activities agree with what Intervals.icu says (`app.ingestion.fit_compare`). A record with no
data is passed over, and a transition of a triathlon is set aside, since our reader leaves it
out: it is counted and nothing is asked about it. An activity Intervals.icu refuses, does not
answer about, or answers in a way that cannot be read, is counted and the walk goes on. A
refused key, the rate limit, or no answer about three activities in a row ends it, and what was
counted so far is still printed.

Which rule Intervals.icu counts a moving, an elapsed or a lap's time by is not known, so every
rule that may be it is a line of its own. Under a line of a time stands how its misses go, ours
shorter or longer than Intervals.icu's and by how much, or, of a swim's laps, how each of them
goes. Two rules are tried on Intervals.icu's own samples too, against its own moving time. A
rule nothing could be compared on has no line; how many there were is said.

It needs INTERVALS_API_KEY, from the environment or from the file named with --env-file (the
environment wins); no other line of that file is used, no other setting is read and no database
is opened. It sends nothing but reads: its client is built unable to write. It is run by a
person, since it asks for real training.

It prints counts, yes or no facts as counts, names of types, of kinds of file, of channels and
of the services the activities came from (such as GARMIN_CONNECT), FIT's own names of a sport and
a sub-sport where the type differs, our reader's fixed reasons, and of an error only its kind
and its status. It never prints a time, a distance, a heart rate, a power, a load, a threshold,
a date, a place, a person's name, a device or an id, nor any other text of Intervals.icu's or of
a file, so the output can be pasted into a chat. Which threshold or which weighting of the heart
rate is the athlete's is neither known nor said. How far it is goes to the standard error, apart
from the result.

It answers 0 when it ran through, 1 when it stopped early or a first read failed, and 2
without a key.
"""

import argparse
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, fields
from datetime import timedelta
from pathlib import Path
from typing import TextIO

from app.ingestion import fit
from app.ingestion.check import ACTIVITIES_PATH, counted, error_kind, plain_value
from app.ingestion.fit import NotAnActivityFile, Recording, read_fit, unpacked
from app.ingestion.fit_compare import (
    CANDIDATE_LINES,
    CANDIDATES,
    FIXED_KINDS,
    LAP_TIMES,
    LINES,
    SIZES,
    compare,
    format_of,
    lap_line,
    nearest,
    sport_by_intervals,
    type_by_intervals,
)
from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsClient,
    IntervalsError,
    IntervalsRequestError,
    IntervalsUnavailable,
    IntervalsUnexpectedResponse,
)
from app.ingestion.schemas import Activity
from app.ingestion.sport import is_pool_swim
from app.ingestion.streams import CHANNELS
from app.publishing import probe

DAYS = 90

SPORTS = ("bike", "run", "swim", "other")
FORMATS = ("FIT", "gzip", "ZIP", "other")

# Intervals.icu's type of the minutes between two sports of a triathlon.
TRANSITION = "Transition"

# So many activities in a row with no answer, and Intervals.icu is taken to be away.
MOST_UNANSWERED = 3

type Connect = Callable[[str], IntervalsClient]


def connect_to_intervals(api_key: str) -> IntervalsClient:
    """The real client, built here and nowhere else in the check. It cannot write."""
    return IntervalsClient(api_key)


# --- what is counted -------------------------------------------------------------------------


# Something counted, and the sport of the activity it was counted on.
type _BySport = Counter[tuple[str, str]]


@dataclass
class _Tally:
    """The counts of some activities. One activity's are added once it is done with."""

    formats: _BySport = field(default_factory=Counter)
    no_file: _BySport = field(default_factory=Counter)
    read: _BySport = field(default_factory=Counter)
    refused_files: _BySport = field(default_factory=Counter)
    compared: _BySport = field(default_factory=Counter)
    agreed: _BySport = field(default_factory=Counter)
    # By line and sport, which of `SIZES`.
    apart: Counter[tuple[str, str, str]] = field(default_factory=Counter)
    candidates: _BySport = field(default_factory=Counter)
    streams_only: _BySport = field(default_factory=Counter)
    file_only: _BySport = field(default_factory=Counter)
    # Of every sport together.
    other_formats: Counter[str] = field(default_factory=Counter)
    files_asked: Counter[str] = field(default_factory=Counter)
    files_given: Counter[str] = field(default_factory=Counter)
    several_recordings: Counter[str] = field(default_factory=Counter)
    refused: Counter[str] = field(default_factory=Counter)
    unanswered: Counter[str] = field(default_factory=Counter)
    unreadable: Counter[str] = field(default_factory=Counter)
    failures: Counter[str] = field(default_factory=Counter)
    types: Counter[str] = field(default_factory=Counter)
    places: Counter[str] = field(default_factory=Counter)
    fixed: Counter[str] = field(default_factory=Counter)

    def add(self, other: _Tally) -> None:
        for each in fields(self):
            getattr(self, each.name).update(getattr(other, each.name))


class _Stopped(Exception):
    """The walk cannot go on. Its text is a kind of error and what was asked, and no more."""


# --- one activity ----------------------------------------------------------------------------


def _ask[T](tally: _Tally, record: Activity, what: str, request: Callable[[], T]) -> T | None:
    """One read about one activity: None, counted, when it brings nothing that can be read.

    `what` is the end of its path. A 403 is a refusal of this activity, since the key was
    accepted when the athlete was read. A 401 and the rate limit end the walk.
    """
    path = f"/activity/{record.id}/{what}"
    stopped: str | None = None
    try:
        return request()
    except IntervalsRequestError as error:
        tally.refused[f"{what} HTTP {error.status_code}"] += 1
    except IntervalsUnexpectedResponse:
        tally.unreadable[what] += 1
    except IntervalsUnavailable as error:
        tally.unanswered[f"{what} {_no_answer(error, path)}"] += 1
    except IntervalsError as error:
        if isinstance(error, IntervalsAuthError) and error.status_code == 403:
            tally.refused[f"{what} HTTP 403"] += 1
        else:
            stopped = _asking(error_kind(error, path), what)
    # Raised out here, so that the error, which names the activity, is not attached.
    if stopped is not None:
        raise _Stopped(stopped)
    return None


def _no_answer(error: IntervalsUnavailable, path: str) -> str:
    """The status, or the kind of failure where none came: the client's own words after the
    path, which names the activity."""
    said = str(error).removeprefix(f"{path}: ")
    return said if re.fullmatch(r"HTTP \d{3}|\w+", said) else "no answer"


def _asking(kind: str, what: str) -> str:
    return f"{kind}, asking for the {what} of an activity"


def _one_activity(client: IntervalsClient, record: Activity, timezone: str) -> _Tally:
    """What one activity counts for. Raises `_Stopped`, and then it counts for nothing."""
    tally = _Tally()
    sport = sport_by_intervals(record)
    data = _ask(
        tally,
        record,
        "file",
        lambda: client.get_activity_file(record.id, max_bytes=fit.MAX_FILE_BYTES),
    )
    source = plain_value(record.source)
    tally.files_asked[source] += 1
    tally.files_given[source] += bool(data)
    if not data:
        tally.no_file["file", sport] += 1
        return tally
    recordings = _read(tally, record, sport, data, timezone)
    if recordings is None:
        return tally

    streams = _ask(
        tally,
        record,
        "streams",
        lambda: client.get_activity_streams(record.id, types=list(CHANNELS)),
    )
    intervals = None
    if is_pool_swim(type_by_intervals(record)):
        intervals = _ask(
            tally, record, "intervals", lambda: client.get_activity_intervals(record.id)
        )
    try:
        facts = compare(record, nearest(record, recordings), streams, intervals)
    except Exception as error:
        tally.failures[f"comparing {type(error).__name__}"] += 1
        return tally
    for line, agrees in facts.agrees.items():
        tally.compared[line, sport] += 1
        tally.agreed[line, sport] += agrees
    for line, sizes in facts.apart.items():
        for size, count in sizes.items():
            tally.apart[line, sport, size] += count
    tally.candidates.update((candidate, sport) for candidate in facts.candidates)
    tally.streams_only.update((channel, sport) for channel in facts.streams_only)
    tally.file_only.update((channel, sport) for channel in facts.file_only)
    tally.types.update(_pair(facts.types))
    tally.places.update(_pair(facts.places))
    tally.fixed.update(facts.fixed)
    return tally


def _read(
    tally: _Tally, record: Activity, sport: str, data: bytes, timezone: str
) -> tuple[Recording, ...] | None:
    """What our reader makes of the file; None, counted, when it refuses it."""
    form = format_of(data)
    tally.formats[form, sport] += 1
    if form == "other":
        tally.other_formats[plain_value(record.file_type)] += 1
    try:
        recordings = read_fit(unpacked(data), timezone)
    except NotAnActivityFile as error:
        tally.refused_files[f"{form}, {error.reason}", sport] += 1
        return None
    except Exception as error:
        # A fault of ours, met here for the first time on a real file. Its text could hold
        # something of the file, so only its kind is kept, and the walk goes on.
        tally.failures[f"reading {type(error).__name__}"] += 1
        return None
    tally.read["read", sport] += 1
    if len(recordings) > 1:
        tally.several_recordings["file"] += 1
    return recordings


def _pair(names: tuple[str, str] | None) -> list[str]:
    return [] if names is None else [f"{names[0]} -> {names[1]}"]


# --- what is printed -------------------------------------------------------------------------


def _agreement(tally: _Tally) -> list[str]:
    """Each line of the comparison, a time's misses under it."""
    of_laps = {lap_line(way) for way in LAP_TIMES}
    lines = []
    left_out = 0
    for line in LINES:
        if line in CANDIDATE_LINES and not any(tally.compared[line, sport] for sport in SPORTS):
            left_out += 1
            continue
        lines.append(
            f"  {line}: "
            + ", ".join(
                f"{sport} {tally.agreed[line, sport]} of {tally.compared[line, sport]}"
                for sport in SPORTS
            )
        )
        by_sport = [
            f"{sport} " + ", ".join(f"{count} {size}" for size, count in sizes)
            for sport in SPORTS
            if (
                sizes := [
                    (size, count) for size in SIZES if (count := tally.apart[line, sport, size])
                ]
            )
        ]
        if by_sport:
            said = "lap by lap" if line in of_laps else "misses"
            lines.append(f"    {said}: " + "; ".join(by_sport))
    lines.append(
        f"Ways to count a time that nothing could be compared on, their lines left out: {left_out}"
    )
    return lines


def _report(tally: _Tally) -> list[str]:
    lines = [
        "Files, by their first bytes:",
        *(
            f"  {'other format' if form == 'other' else form}: {_each(tally.formats, form)}"
            for form in FORMATS
        ),
        f"  none given: {_each(tally.no_file, 'file')}",
        f"Files given, of those asked, by source: {_by_source(tally) or 'none'}",
        "Files of another format, by Intervals.icu's file_type: "
        f"{counted(tally.other_formats) or 'none'}",
        f"Files our reader read: {_each(tally.read, 'read')}",
    ]
    refusals = sorted({name for name, _ in tally.refused_files})
    if refusals:
        lines.append("Files our reader refused, by form and reason:")
        lines += [f"  {name}: {_each(tally.refused_files, name)}" for name in refusals]
    else:
        lines.append("Files our reader refused, by form and reason: none")
    lines += [
        f"Files with more than one recording: {tally.several_recordings['file']}",
        f"Refused by Intervals.icu: {counted(tally.refused) or 'none'}",
        f"Not answered by Intervals.icu: {counted(tally.unanswered) or 'none'}",
        f"Replies of Intervals.icu that could not be read: {counted(tally.unreadable) or 'none'}",
        f"Failures of our own, by kind: {counted(tally.failures) or 'none'}",
        "Agree, of those compared, by Intervals.icu's sport:",
        *_agreement(tally),
        "Files that have each time, those that no file has left out:",
        *(
            f"  {candidate}: {_each(tally.candidates, candidate)}"
            for candidate in CANDIDATES
            if any(tally.candidates[candidate, sport] for sport in SPORTS)
        ),
        "Channels on one side only:",
    ]
    for channel in CHANNELS.values():
        lines.append(f"  {channel}, in the streams only: {_each(tally.streams_only, channel)}")
        lines.append(f"  {channel}, in the file only: {_each(tally.file_only, channel)}")
    lines += [
        "Types that differ, Intervals.icu's -> the file's: " + (counted(tally.types) or "none"),
        "Indoors or outdoors where they differ, Intervals.icu's -> the file's: "
        + (counted(tally.places) or "none"),
        "Activities whose loads were compared on a made-up threshold, by its kind: "
        + ", ".join(f"{kind} {tally.fixed[kind]}" for kind in FIXED_KINDS),
    ]
    return lines


def _by_source(tally: _Tally) -> str:
    return ", ".join(
        f"{source} {tally.files_given[source]} of {asked}"
        for source, asked in sorted(tally.files_asked.items())
    )


def _each(counts: _BySport, name: str) -> str:
    return ", ".join(f"{sport} {counts[name, sport]}" for sport in SPORTS)


# --- the command line ------------------------------------------------------------------------


def run(
    client: IntervalsClient,
    *,
    now: probe.Clock,
    days: int,
    say: Callable[[str], None],
    progress: TextIO,
) -> int:
    """The whole check; 0 when it ran through, 1 otherwise."""
    try:
        athlete = client.get_athlete()
    except IntervalsError as error:
        say(f"Could not read the athlete: {error_kind(error, probe.ATHLETE_PATH)}")
        return 1
    today = probe.today_of(athlete.timezone, now())
    if today is None or athlete.timezone is None:
        say(probe.NO_ZONE)
        return 1
    try:
        listed = client.list_activities(oldest=today - timedelta(days=days), newest=today)
    except IntervalsError as error:
        say(f"Could not read the list of activities: {error_kind(error, ACTIVITIES_PATH)}")
        return 1

    with_data = [record for record in listed if not record.is_stub]
    records = [record for record in with_data if type_by_intervals(record) != TRANSITION]
    total = _Tally()
    done = in_a_row = 0
    stopped: str | None = None
    for record in records:
        try:
            one = _one_activity(client, record, athlete.timezone)
        except _Stopped as why:
            stopped = str(why)
            break
        total.add(one)
        done += 1
        print(f"\r{done} of {len(records)}", end="", file=progress, flush=True)
        in_a_row = in_a_row + 1 if one.unanswered else 0
        # After the last one there is nothing left to stop.
        if in_a_row == MOST_UNANSWERED and done < len(records):
            what, kind = list(one.unanswered)[-1].split(" ", 1)
            stopped = _asking(f"IntervalsUnavailable {kind}", what)
            break
    print(file=progress)

    say(f"Our reader of FIT files against Intervals.icu, the last {days} days: counts only")
    say(
        f"Activities in the period: {len(listed)}, of which empty records passed over: "
        f"{len(listed) - len(with_data)}"
    )
    say(f"Transitions set aside, since our reader leaves them out: {len(with_data) - len(records)}")
    for line in _report(total):
        say(line)
    if stopped is not None:
        say(f"Stopped early: {stopped}, after {done} of {len(records)} activities")
        return 1
    say(f"Ran through: {done} of {len(records)} activities")
    return 0


def _days(text: str) -> int:
    if not (text.isascii() and text.isdigit()) or int(text) < 1:
        raise argparse.ArgumentTypeError("must be a whole number of days, 1 or more")
    return int(text)


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """The command line; a mistyped one raises SystemExit(2) after argparse says why."""
    parser = argparse.ArgumentParser(
        prog="python -m app.ingestion.fit_check",
        description="Check our reader of FIT files against Intervals.icu. Reads only, counts only.",
    )
    parser.add_argument("--env-file", type=Path, help="a file that sets INTERVALS_API_KEY")
    parser.add_argument(
        "--days", type=_days, default=DAYS, help=f"how many days back, {DAYS} unless said"
    )
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    connect: Connect | None = None,
    clock: probe.Clock = probe._now,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    say = probe._Out(out if out is not None else sys.stdout)
    try:
        args = _parse(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    key = probe.key_from(args.env_file, say)
    if key is None:
        return 2
    # Looked up when called, so that a test can take its place.
    make = connect if connect is not None else connect_to_intervals
    with make(key.get_secret_value()) as client:
        return run(
            client,
            now=clock,
            days=args.days,
            say=say,
            progress=err if err is not None else sys.stderr,
        )


if __name__ == "__main__":
    raise SystemExit(main())
