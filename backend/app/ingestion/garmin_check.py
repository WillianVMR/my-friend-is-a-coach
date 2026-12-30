"""Check Garmin's data against Intervals.icu's, with real calls (step G5).

    uv run python -m app.ingestion.garmin_check --env-file PATH [--days 90] [--files 40]
    uv run python -m app.ingestion.garmin_check --env-file PATH --unpaired [--days 90]

For the days of the period, today on the athlete's calendar the last of them, it asks
Intervals.icu for the athlete, the activities and the wellness days. Only with all three does it
ask Garmin for one token and, with it, at most one request a second:

- the list of workouts, legs included, and which of them Intervals.icu holds too, by the time
  the two share (`app.ingestion.dedup.share_enough`);
- the files of the newest recorded workouts, one after the other: what came, whether our reader
  (`app.ingestion.fit`) reads it, and whether it is the very file Intervals.icu holds;
- the daily values of sleep, HRV and resting heart rate. Where Garmin has several numbers that
  could be the one Intervals.icu shows, each is held against it. A number meets the limit when it
  is within it on 95% of the days both have, 30 days at the least. The limits are ours: no source
  gives them.

With --unpaired it looks closer at the recorded workouts Intervals.icu seems not to hold, since one
it does hold would be stored a second time. It asks for no wellness day, no daily value and no file
of the newest workouts. After the list and the pairs it says how each such workout lies beside
the activity of Intervals.icu's that shares the most time with it, whether other lengths would
pair the two, and what the files of the newest 10 of them say.

A read of Garmin's that fails is said and the run goes on. The resting heart rate asked for day
by day is given up after five failed days in a row. A rate limit or a refused token ends the run
at once, and what was counted so far is still printed. Nothing is asked a second time.

It needs INTERVALS_API_KEY, from the environment or from the file named with --env-file (the
environment wins); no other line of that file is used and no other setting is read. It needs
Garmin's key in the Mac's keychain (`app.ingestion.keychain`), which macOS may ask to allow. No
database is opened and nothing is written, here or there: it sends nothing but reads, and the
request for the token. So which workouts Intervals.icu holds goes by time alone, and one it holds
without its recording, which the server's fetch takes (`app.ingestion.garmin_take`), counts as held.

It is run by a person, since it asks for real training. At most twice a day, since Garmin may count
the requests for a token.

It prints counts, yes or no, Garmin's and Intervals.icu's own names of fields, types, sources and
kinds of file, our reader's fixed reasons, and of an error only its kind, its status and the names
of the fields that did not fit. It never prints a time, a date, a duration, a distance, a heart
rate, an HRV, a score, an id, a name of a person or a place, the key, the token, nor any other
text of an answer, so the output can be pasted into a chat. How far it is goes to the standard
error, apart from the result.

It answers 0 when it ran through, 1 when it stopped early, a first read of Intervals.icu failed
or Garmin gave no token, and 2 without a key of either kind.
"""

import argparse
import hashlib
import io
import re
import sys
import time
import zipfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path, PurePosixPath
from typing import TextIO
from zoneinfo import ZoneInfo

import httpx2
from pydantic import SecretStr

from app.ingestion import fit, reading
from app.ingestion.check import ACTIVITIES_PATH, counted, error_kind, plain_value
from app.ingestion.dedup import share_enough
from app.ingestion.fit import NotAnActivityFile, Recording, read_fit, unpacked
from app.ingestion.garmin import (
    Answer,
    GarminError,
    GarminReads,
    ListedActivity,
    SleepNight,
    request_token,
)
from app.ingestion.intervals import (
    IntervalsAuthError,
    IntervalsClient,
    IntervalsError,
    IntervalsRateLimited,
    IntervalsRequestError,
)
from app.ingestion.keychain import SERVICE, key_from_keychain
from app.ingestion.schemas import Activity, WellnessDay
from app.publishing import probe

DAYS = 90
FILES = 40
# Of the workouts looked at closer.
UNPAIRED_FILES = 10

ELAPSED_WITHIN = 2  # seconds
DISTANCE_WITHIN = 0.01

# How far a daily value of Garmin's may be from Intervals.icu's, on how many of the days both have.
RESTING_WITHIN = 1
HRV_WITHIN = 1.0
SLEEP_WITHIN = 300  # seconds
SCORE_WITHIN = 1.0
MEETS_PERCENT = 95
MEETS_DAYS = 30

# So many days in a row that cannot be read, and the one-day call is given up.
MOST_FAILED_DAYS = 5

WELLNESS_PATH = "/athlete/0/wellness"
NO_GARMIN_KEY = (
    "No Garmin key was read from the keychain. Add it with: "
    f'security add-generic-password -a "$USER" -s {SERVICE} -w'
)

type Say = Callable[[str], None]
type Connect = Callable[[str], IntervalsClient]
type OpenGarmin = Callable[[SecretStr], tuple[Answer, GarminReads | None]]


# --- the three ways out of here, each built in one place -------------------------------------


def connect_to_intervals(api_key: str) -> IntervalsClient:
    """The real client, built here and nowhere else in the check. It cannot write."""
    return IntervalsClient(api_key)


def open_garmin(
    key: SecretStr,
    *,
    transport: httpx2.BaseTransport | None = None,
    wait: Callable[[float], None] = time.sleep,
) -> tuple[Answer, GarminReads | None]:
    """One request for a token, and the reads with it; None when no token can be used.

    Only a test gives a transport: without one it is Garmin that is asked.
    """
    answer, token = request_token(key, transport=transport)
    if token is None:
        return answer, None
    return answer, GarminReads(token.value, transport=transport, wait=wait)


def garmin_key() -> SecretStr | None:
    return key_from_keychain()


# --- what ends a run, and what does not ------------------------------------------------------


class _Stopped(Exception):
    """The run cannot go on. Its text is the kind of an error and its status, and no more."""


def _read[T](request: Callable[[], T]) -> T | GarminError:
    """One read of Garmin's, or how it failed. A rate limit or a refused token ends the run."""
    try:
        return request()
    except GarminError as error:
        if error.kind in ("rate_limited", "unauthorized"):
            raise _Stopped(_kind_of(error)) from None
        return error


def _kind_of(error: GarminError) -> str:
    status = "no answer" if error.status_code is None else f"HTTP {error.status_code}"
    fields = f", fields: {', '.join(error.fields)}" if error.fields else ""
    return f"{error.kind}, {status}{fields}"


# --- the list, and which workouts both have --------------------------------------------------


@dataclass(frozen=True)
class _Pairs:
    # Intervals.icu's activity of a workout, by Garmin's id.
    of_garmin: Mapping[int, Activity]
    # The ids of Intervals.icu's activities that a workout of Garmin's shares its time with.
    of_intervals: frozenset[str]


def _start(activity: Activity) -> datetime | None:
    start = activity.start_date
    return start.replace(tzinfo=UTC) if start is not None and start.tzinfo is None else start


def _pairs(workouts: Sequence[ListedActivity], activities: Sequence[Activity]) -> _Pairs:
    of_garmin: dict[int, Activity] = {}
    of_intervals: set[str] = set()
    for workout in workouts:
        if workout.elapsed_seconds is None:
            continue
        shared = [
            (abs(start - workout.start), activity)
            for activity in activities
            if (start := _start(activity)) is not None
            and activity.elapsed_time is not None
            and share_enough(workout.start, workout.elapsed_seconds, start, activity.elapsed_time)
        ]
        if shared:
            of_garmin[workout.garmin_id] = min(shared, key=lambda one: one[0])[1]
            of_intervals.update(activity.id for _, activity in shared)
    return _Pairs(of_garmin, frozenset(of_intervals))


def _list_lines(listed: Sequence[ListedActivity], requests: int) -> list[str]:
    workouts = [one for one in listed if one.parent_id is None]
    named = {one.parent_id for one in listed}
    types = Counter(plain_value(one.type_key or None) for one in workouts)
    legs = Counter(plain_value(one.type_key or None) for one in listed if one.parent_id is not None)
    return [
        f"  workouts: {len(workouts)}",
        f"  legs of a workout: {len(listed) - len(workouts)}",
        f"  workouts typed by hand: {sum(one.manual for one in workouts)}",
        f"  workouts that a leg names: {sum(one.garmin_id in named for one in workouts)}",
        f"  requests the list took: {requests}",
        f"  workouts by type: {counted(types) or 'none'}",
        f"  legs by type: {counted(legs) or 'none'}",
    ]


def _pair_lines(
    listed: Sequence[ListedActivity], activities: Sequence[Activity], pairs: _Pairs
) -> list[str]:
    workouts = [one for one in listed if one.parent_id is None]
    timed = [one for one in workouts if one.elapsed_seconds is not None]
    alone = [one for one in timed if one.garmin_id not in pairs.of_garmin]
    typed = sum(one.manual for one in alone)
    types = Counter(plain_value(one.type_key or None) for one in alone if not one.manual)
    held = [one for one in activities if _start(one) is not None and one.elapsed_time is not None]
    sources = Counter(plain_value(one.source) for one in held)
    paired = Counter(plain_value(one.source) for one in held if one.id in pairs.of_intervals)
    by_source = ", ".join(
        f"{source} {paired[source]} with and {count - paired[source]} without"
        for source, count in sorted(sources.items())
    )
    return [
        f"  Garmin's workouts with a pair: {len(timed) - len(alone)}",
        f"  Garmin's workouts with none, recorded: {len(alone) - typed}",
        f"  those, by type: {counted(types) or 'none'}",
        f"  Garmin's workouts with none, typed by hand: {typed}",
        f"  Garmin's workouts with no elapsed time, not compared: {len(workouts) - len(timed)}",
        f"  workouts of several sports: {_of_several_sports(listed, activities, pairs)}",
        f"  Intervals.icu's activities, by source, with and without a pair: {by_source or 'none'}",
        "  Intervals.icu's activities with no start or no elapsed time, not compared: "
        f"{len(activities) - len(held)}",
    ]


def _of_several_sports(
    listed: Sequence[ListedActivity], activities: Sequence[Activity], pairs: _Pairs
) -> str:
    """The workouts that a leg names: how many of their legs Intervals.icu holds."""
    legs = [one for one in listed if one.parent_id is not None]
    paired_legs = _pairs(legs, activities).of_garmin
    counts: Counter[str] = Counter()
    for workout in listed:
        its_legs = [
            leg.garmin_id in paired_legs for leg in legs if leg.parent_id == workout.garmin_id
        ]
        if workout.parent_id is not None or not its_legs:
            continue
        counts["every" if all(its_legs) else "some" if any(its_legs) else "none"] += 1
        counts["whole"] += workout.garmin_id in pairs.of_garmin
    return (
        f"every leg with a pair {counts['every']}, some {counts['some']}, none {counts['none']}; "
        f"paired by their own time {counts['whole']}"
    )


# --- the files -------------------------------------------------------------------------------


@dataclass
class _Files:
    asked: int = 0
    one_fit: int = 0
    something_else: int = 0
    none: int = 0
    extensions: Counter[str] = field(default_factory=Counter)
    failed: Counter[str] = field(default_factory=Counter)
    read: int = 0
    refused: Counter[str] = field(default_factory=Counter)
    failures: Counter[str] = field(default_factory=Counter)
    recordings: Counter[str] = field(default_factory=Counter)
    # Against Intervals.icu's original.
    same: int = 0
    different: int = 0
    theirs_none: int = 0
    not_compared: int = 0
    theirs_failed: Counter[str] = field(default_factory=Counter)
    # Of the files that differ and that our reader reads both of.
    compared: Counter[str] = field(default_factory=Counter)
    agreed: Counter[str] = field(default_factory=Counter)

    def lines(self) -> list[str]:
        agreement = ", ".join(
            f"{name} {self.agreed[name]} of {self.compared[name]}" for name in _FACTS
        )
        gave = ", ".join(f"{name} from {self.recordings[name]}" for name in _RECORDINGS)
        return [
            f"  asked for: {self.asked}",
            f"  a ZIP of one FIT: {self.one_fit}",
            f"  something else: {self.something_else}",
            f"  something else, by the extensions inside: {counted(self.extensions) or 'none'}",
            f"  no file: {self.none}",
            f"  failed, by kind: {counted(self.failed) or 'none'}",
            f"  read by our reader: {self.read}",
            f"  refused by our reader, by reason: {counted(self.refused) or 'none'}",
            f"  failures of our own, by kind: {counted(self.failures) or 'none'}",
            f"  recordings a file gave: {gave}",
            "Files of the workouts with a pair, against Intervals.icu's original:",
            f"  the same bytes: {self.same}",
            f"  different: {self.different}",
            f"  Intervals.icu has none: {self.theirs_none}",
            f"  not compared, one of the two being no FIT that unpacks: {self.not_compared}",
            f"  not given by Intervals.icu, by kind: {counted(self.theirs_failed) or 'none'}",
            f"  of those different, agreeing: {agreement}",
        ]


_FACTS = ("start", "elapsed time within 2 seconds", "distance within 1%")
_RECORDINGS = ("one", "two", "three or more")

_NOT_A_ZIP = "not_a_zip"
# Told only when it looks like a kind of file: a name inside a ZIP may end in anything.
_AN_EXTENSION = re.compile(r"\.[a-z][a-z0-9]{0,3}")


def _inside(data: bytes) -> list[str]:
    """The extension of each file inside a ZIP."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [each.filename for each in archive.infolist() if not each.is_dir()]
    except Exception:
        # Whatever a broken ZIP makes the library raise, it is no ZIP to us.
        return [_NOT_A_ZIP]
    return [_extension(name) for name in names] or ["nothing inside"]


def _extension(name: str) -> str:
    suffix = PurePosixPath(name).suffix.lower()
    return suffix[1:] if _AN_EXTENSION.fullmatch(suffix) else "no known kind"


class _FileWalk:
    """The files one after the other, and what they count for."""

    def __init__(
        self, client: IntervalsClient, reads: GarminReads, pairs: _Pairs, timezone: str
    ) -> None:
        self.tally = _Files()
        self._client = client
        self._reads = reads
        self._pairs = pairs
        self._timezone = timezone
        # Off once Intervals.icu refuses the key or limits the rate.
        self._asking_intervals = True

    def one(self, workout: ListedActivity) -> None:
        tally = self.tally
        body = _read(lambda: self._reads.activity_file(workout.garmin_id))
        tally.asked += 1
        if body is None:
            tally.none += 1
            return
        if isinstance(body, GarminError):
            tally.failed[body.kind] += 1
            return
        inside = _inside(body)
        if inside == ["fit"]:
            tally.one_fit += 1
        else:
            tally.something_else += 1
            tally.extensions.update(inside)

        data: bytes | None = None
        try:
            data = unpacked(body, max_unpacked=reading.LARGEST_FILE_BYTES)
        except NotAnActivityFile as error:
            tally.refused[error.reason] += 1
        recordings = None if data is None else self._recordings(data, tally.refused)
        if recordings is not None:
            tally.read += 1
            tally.recordings[_RECORDINGS[min(len(recordings), 3) - 1]] += 1

        activity = self._pairs.of_garmin.get(workout.garmin_id)
        if activity is not None:
            self._against_intervals(activity, data, recordings)

    def _recordings(self, data: bytes, refused: Counter[str]) -> tuple[Recording, ...] | None:
        try:
            return read_fit(data, self._timezone)
        except NotAnActivityFile as error:
            refused[error.reason] += 1
        except Exception as error:
            # A fault of ours. Its text could hold something of the file, so only its kind is kept.
            self.tally.failures[type(error).__name__] += 1
        return None

    def _against_intervals(
        self, activity: Activity, ours: bytes | None, recordings: tuple[Recording, ...] | None
    ) -> None:
        tally = self.tally
        if ours is None:
            tally.not_compared += 1
            return
        original = self._original(activity)
        if original is None:
            return
        try:
            theirs = unpacked(original)
        except NotAnActivityFile:
            tally.not_compared += 1
            return
        if hashlib.sha256(ours).digest() == hashlib.sha256(theirs).digest():
            tally.same += 1
            return
        tally.different += 1
        others = self._recordings(theirs, Counter())
        if recordings is not None and others is not None:
            for name, agrees in _agreement(recordings[0], others[0]).items():
                tally.compared[name] += 1
                tally.agreed[name] += agrees

    def _original(self, activity: Activity) -> bytes | None:
        """Intervals.icu's original file; None, counted, when it gives none."""
        tally = self.tally
        if not self._asking_intervals:
            tally.theirs_failed["not asked"] += 1
            return None
        try:
            data = self._client.get_activity_file(activity.id, max_bytes=fit.MAX_FILE_BYTES)
        except IntervalsError as error:
            if isinstance(error, IntervalsRequestError) and error.status_code == 404:
                tally.theirs_none += 1
            else:
                tally.theirs_failed[error_kind(error, f"/activity/{activity.id}/file")] += 1
            # A 403 is a refusal of this activity, since the key was accepted before.
            refused = isinstance(error, IntervalsAuthError) and error.status_code != 403
            if refused or isinstance(error, IntervalsRateLimited):
                self._asking_intervals = False
            return None
        if not data:
            tally.theirs_none += 1
        return data or None


def _agreement(ours: Recording, theirs: Recording) -> dict[str, bool]:
    """Whether two files say the same, on each fact both have."""
    start, elapsed, distance = _FACTS
    agrees = {start: ours.start == theirs.start}
    if ours.elapsed_seconds is not None and theirs.elapsed_seconds is not None:
        agrees[elapsed] = abs(ours.elapsed_seconds - theirs.elapsed_seconds) <= ELAPSED_WITHIN
    if ours.distance_m is not None and theirs.distance_m is not None:
        longer = max(ours.distance_m, theirs.distance_m)
        agrees[distance] = abs(ours.distance_m - theirs.distance_m) <= DISTANCE_WITHIN * longer
    return agrees


# --- a closer look at what has no pair ---------------------------------------------------------


def _shared_seconds(
    first_start: datetime, first_seconds: int, second_start: datetime, second_seconds: int
) -> float:
    """How long two recordings share, 0 or less when they do not."""
    first_end = first_start + timedelta(seconds=first_seconds)
    second_end = second_start + timedelta(seconds=second_seconds)
    return (min(first_end, second_end) - max(first_start, second_start)).total_seconds()


@dataclass(frozen=True)
class _Held:
    """An activity of Intervals.icu's that can be compared."""

    activity: Activity
    start: datetime
    elapsed: int

    def shared_with(self, workout: ListedActivity) -> float:
        if workout.elapsed_seconds is None:
            return 0.0
        return _shared_seconds(workout.start, workout.elapsed_seconds, self.start, self.elapsed)

    @property
    def name(self) -> str:
        return f"{plain_value(self.activity.type)} {plain_value(self.activity.source)}"


def _held(activities: Sequence[Activity]) -> list[_Held]:
    return [
        _Held(activity, start, activity.elapsed_time)
        for activity in activities
        if (start := _start(activity)) is not None and activity.elapsed_time is not None
    ]


def _with_no_pair(listed: Sequence[ListedActivity], pairs: _Pairs) -> list[ListedActivity]:
    """The recorded workouts to look at, newest first."""
    named = {one.parent_id for one in listed}
    found = [
        one
        for one in listed
        if one.parent_id is None
        and not one.manual
        and one.elapsed_seconds is not None
        and one.garmin_id not in pairs.of_garmin
        and one.garmin_id not in named
    ]
    return sorted(found, key=lambda one: one.start, reverse=True)


# How far apart, in seconds or as a share of the longer: the most each name takes, in order.
_STARTS = ((300, "within 5 minutes"), (1800, "5 to 30 minutes"), (float("inf"), "further"))
_LENGTHS = ((0.05, "within 5%"), (0.2, "5 to 20%"), (0.5, "20 to 50%"), (1.0, "more"))
# The least each name takes.
_SHARED = ((0.8, "80% or more"), (0.5, "50 to 80%"), (0.0, "less"))
_LONGER = ("Garmin's", "Intervals.icu's", "neither")
_LENGTHS_TRIED = (
    "Intervals.icu's moving time",
    "Garmin's timer time",
    "Garmin's moving time",
    "both moving times",
)


def _closer_lines(
    workouts: Sequence[ListedActivity], activities: Sequence[Activity], zone: ZoneInfo
) -> list[str]:
    held = _held(activities)
    names: Counter[str] = Counter()
    facts: Counter[str] = Counter()
    # Of no workout but those that share no time with any activity.
    apart: Counter[str] = Counter()
    begun = [start for activity in activities if (start := _start(activity)) is not None]
    for workout in workouts:
        best = max(held, key=lambda one: one.shared_with(workout), default=None)
        if best is not None and best.shared_with(workout) > 0:
            names[f"{plain_value(workout.type_key or None)} with {best.name}"] += 1
            facts.update(_beside(workout, best))
        elif any(abs(start - workout.start) <= timedelta(hours=1) for start in begun):
            apart["hour"] += 1
        elif any(_day(start, zone) == _day(workout.start, zone) for start in begun):
            apart["day"] += 1
        else:
            apart["none"] += 1

    def each(bands: Sequence[str]) -> str:
        return ", ".join(f"{band} {facts[band]}" for band in bands)

    return [
        f"A closer look at Garmin's recorded workouts with no pair: {len(workouts)}",
        f"  an Intervals.icu activity shares some time with it: {names.total()}",
        "  those, by Garmin's type and Intervals.icu's type and source: "
        f"{counted(names) or 'none'}",
        f"  those, the starts: {each([name for _, name in _STARTS])}",
        f"  those, the lengths apart: {each([name for _, name in _LENGTHS])}",
        f"  those, the longer one: {each(_LONGER)}",
        f"  those, the shared time of the longer: {each([name for _, name in _SHARED])}",
        *(f"  those that would pair with {name}: {facts[name]}" for name in _LENGTHS_TRIED),
        f"  none shares time, but one starts within an hour: {apart['hour']}",
        f"  none shares time, but one starts the same day: {apart['day']}",
        f"  none that day: {apart['none']}",
    ]


def _day(moment: datetime, zone: ZoneInfo) -> date:
    return moment.astimezone(zone).date()


def _beside(workout: ListedActivity, held: _Held) -> list[str]:
    """What is true of a workout and the activity that shares the most time with it."""
    ours, theirs = workout.elapsed_seconds or 0, held.elapsed
    longer = max(ours, theirs)
    started = abs(held.start - workout.start).total_seconds()
    length = abs(ours - theirs) / longer
    shared = held.shared_with(workout) / longer
    moving = held.activity.moving_time
    tried = (
        (ours, moving),
        (workout.timer_seconds, theirs),
        (workout.moving_seconds, theirs),
        (workout.moving_seconds, moving),
    )
    return [
        next(name for most, name in _STARTS if started <= most),
        next(name for most, name in _LENGTHS if length <= most),
        _LONGER[2] if ours == theirs else _LONGER[0] if ours > theirs else _LONGER[1],
        next(name for least, name in _SHARED if shared >= least),
        *(
            name
            for name, (first, second) in zip(_LENGTHS_TRIED, tried, strict=True)
            if first is not None
            and second is not None
            and share_enough(workout.start, first, held.start, second)
        ),
    ]


def _their_lines(listed: Sequence[ListedActivity], activities: Sequence[Activity]) -> list[str]:
    """Intervals.icu's activities that no workout and no leg of Garmin's is a pair of."""
    paired = _pairs(listed, activities).of_intervals
    alone = [one for one in _held(activities) if one.activity.id not in paired]
    beside = sum(any(one.shared_with(workout) > 0 for workout in listed) for one in alone)
    return [
        f"Intervals.icu's activities with no pair among Garmin's workouts and legs: {len(alone)}",
        f"  by type and source: {counted(Counter(one.name for one in alone)) or 'none'}",
        f"  a workout or a leg of Garmin's shares some time with it: {beside}",
    ]


class _UnpairedFiles:
    """The files of the workouts looked at, held against Garmin's list and Intervals.icu."""

    def __init__(self, reads: GarminReads, activities: Sequence[Activity], timezone: str) -> None:
        self._reads = reads
        self._held = _held(activities)
        self._timezone = timezone
        self._asked = self._read = 0
        self._failed: Counter[str] = Counter()
        self._start = self._timed = self._elapsed = self._pairs = 0

    def one(self, workout: ListedActivity) -> None:
        body = _read(partial(self._reads.activity_file, workout.garmin_id))
        self._asked += 1
        if body is None or isinstance(body, GarminError):
            self._failed["no file" if body is None else _kind_in_a_count(body)] += 1
            return
        try:
            data = unpacked(body, max_unpacked=reading.LARGEST_FILE_BYTES)
            recording = read_fit(data, self._timezone)[0]
        except NotAnActivityFile as error:
            self._failed[error.reason] += 1
            return
        except Exception as error:
            # A fault of ours. Its text could hold something of the file, so only its kind is kept.
            self._failed[type(error).__name__] += 1
            return
        self._read += 1
        # A file knows whole seconds.
        self._start += recording.start == workout.start.replace(microsecond=0)
        elapsed = recording.elapsed_seconds
        if elapsed is None or workout.elapsed_seconds is None:
            return
        self._timed += 1
        self._elapsed += abs(elapsed - workout.elapsed_seconds) <= ELAPSED_WITHIN
        self._pairs += any(
            share_enough(recording.start, elapsed, one.start, one.elapsed) for one in self._held
        )

    def lines(self) -> list[str]:
        return [
            "Their files:",
            f"  asked for: {self._asked}; read by our reader: {self._read}; "
            f"refused or failed: {self._failed.total()}",
            f"  refused or failed, by kind: {counted(self._failed) or 'none'}",
            f"  the file's start equal to the list's: {self._start} of {self._read}",
            "  the file's elapsed time within 2 seconds of the list's: "
            f"{self._elapsed} of {self._timed}",
            "  the file's recording shares enough time with an Intervals.icu activity: "
            f"{self._pairs} of {self._timed}",
        ]


def _look_closer(
    theirs: _Theirs,
    reads: GarminReads,
    listed: Sequence[ListedActivity],
    pairs: _Pairs,
    say: Say,
    progress: TextIO,
) -> None:
    workouts = _with_no_pair(listed, pairs)
    for line in _closer_lines(workouts, theirs.activities, ZoneInfo(theirs.timezone)):
        say(line)
    files = _UnpairedFiles(reads, theirs.activities, theirs.timezone)
    asked = workouts[:UNPAIRED_FILES]
    try:
        for done, workout in enumerate(asked, start=1):
            files.one(workout)
            _show(progress, "files", done, len(asked))
    finally:
        # Also when the run ends here: the rest needs no more of Garmin.
        print(file=progress)
        for line in (*files.lines(), *_their_lines(listed, theirs.activities)):
            say(line)


# --- the daily values ------------------------------------------------------------------------


type _Days = Mapping[date, float]


def _have[N](nights: Mapping[date, N], value: Callable[[N], float | None]) -> _Days:
    """The days of a read that have a value."""
    return {day: found for day, night in nights.items() if (found := value(night)) is not None}


def _candidate(name: str, garmin: _Days, intervals: _Days, limit: float) -> str:
    """How one number of Garmin's does against Intervals.icu's, in counts of days."""
    both = garmin.keys() & intervals.keys()
    equal = sum(garmin[day] == intervals[day] for day in both)
    near = sum(abs(garmin[day] - intervals[day]) <= limit for day in both)
    meets = len(both) >= MEETS_DAYS and near * 100 >= MEETS_PERCENT * len(both)
    return (
        f"  {name}: both {len(both)}, equal {equal}, within the limit {near - equal}, "
        f"apart {len(both) - near}, only Garmin {len(garmin.keys() - both)}, "
        f"only Intervals.icu {len(intervals.keys() - both)}, "
        f"meets the limit: {'yes' if meets else 'no'}; "
        f"equal with Garmin's date one day earlier {_equal_moved(garmin, intervals, -1)}, "
        f"one day later {_equal_moved(garmin, intervals, 1)}"
    )


def _equal_moved(garmin: _Days, intervals: _Days, days: int) -> int:
    """The days that are equal when Garmin's dates are moved, to see a calendar a day off."""
    moved = {day + timedelta(days=days): value for day, value in garmin.items()}
    return sum(moved[day] == intervals[day] for day in moved.keys() & intervals.keys())


def _daily_values(
    reads: GarminReads,
    wellness: Sequence[WellnessDay],
    days: Sequence[date],
    say: Say,
    progress: TextIO,
) -> None:
    """Each kind of value, said as soon as it is read."""
    theirs = {day.day: day for day in wellness}
    first, last = days[0], days[-1]

    nights = _read(lambda: reads.sleep(first, last))
    if isinstance(nights, GarminError):
        say(f"  sleep and sleep score: {_not_read(nights)}")
    else:
        slept = _have(theirs, lambda day: day.sleep_seconds)
        alone = _have(nights, lambda night: night.seconds)
        with_naps = _have(nights, _with_naps)
        say(_candidate("sleep, seconds", alone, slept, SLEEP_WITHIN))
        say(_candidate("sleep, seconds + nap_seconds", with_naps, slept, SLEEP_WITHIN))
        scored = _have(theirs, lambda day: day.sleep_score)
        names = sorted({name for night in nights.values() for name in night.scores})
        for name in names:
            given = {day: n.scores[name] for day, n in nights.items() if name in n.scores}
            say(_candidate(f"sleep score, {plain_value(name)}", given, scored, SCORE_WITHIN))
        if not names:
            say("  sleep score: Garmin gave none")

    hrv = _read(lambda: reads.hrv(first, last))
    if isinstance(hrv, GarminError):
        say(f"  HRV: {_not_read(hrv)}")
    else:
        measured = _have(theirs, lambda day: day.hrv)
        for name, values in (
            ("last_night_avg", _have(hrv, lambda night: night.last_night_avg)),
            ("five_minute_high", _have(hrv, lambda night: night.five_minute_high)),
            ("weekly_avg", _have(hrv, lambda night: night.weekly_avg)),
        ):
            say(_candidate(f"HRV, {name}", values, measured, HRV_WITHIN))

    resting = _have(theirs, lambda day: day.resting_hr)
    summed = _read(lambda: reads.summary_resting(first, last))
    if isinstance(summed, GarminError):
        say(f"  resting heart rate, the summaries: {_not_read(summed)}")
    else:
        say(_candidate("resting heart rate, the summaries", summed, resting, RESTING_WITHIN))

    # Last, since it is a request a day.
    _resting_by_day(reads, days, resting, say, progress)


def _not_read(error: GarminError) -> str:
    return f"could not be read ({_kind_of(error)})"


def _with_naps(night: SleepNight) -> int | None:
    return None if night.seconds is None else night.seconds + (night.nap_seconds or 0)


def _resting_by_day(
    reads: GarminReads, days: Sequence[date], resting: _Days, say: Say, progress: TextIO
) -> None:
    """The one-day call, day by day. A day that fails is counted and left out of both sides."""
    found: dict[date, float] = {}
    answered: set[date] = set()
    failed: Counter[str] = Counter()
    in_a_row = 0
    try:
        for done, day in enumerate(days, start=1):
            value = _read(partial(reads.resting_heart_rate, day))
            _show(progress, "days", done, len(days))
            if isinstance(value, GarminError):
                failed[_kind_in_a_count(value)] += 1
                in_a_row += 1
                if in_a_row == MOST_FAILED_DAYS:
                    break
                continue
            in_a_row = 0
            answered.add(day)
            if value is not None:
                found[day] = value
    finally:
        print(file=progress)
    name = "resting heart rate, the one-day call"
    theirs = {day: value for day, value in resting.items() if day in answered}
    say(_candidate(name, found, theirs, RESTING_WITHIN))
    say(f"  {name}, days that could not be read, by kind: {counted(failed) or 'none'}")
    if in_a_row == MOST_FAILED_DAYS:
        say(f"  {name}, ended early after {in_a_row} days in a row that could not be read")


def _kind_in_a_count(error: GarminError) -> str:
    """As `_kind_of`, with no comma, since a count follows it in a list."""
    status = "no answer" if error.status_code is None else f"HTTP {error.status_code}"
    fields = f" ({' '.join(error.fields)})" if error.fields else ""
    return f"{error.kind} {status}{fields}"


# --- the whole run ---------------------------------------------------------------------------


def _show(progress: TextIO, what: str, done: int, of: int) -> None:
    print(f"\r{what} {done} of {of}", end="", file=progress, flush=True)


def run(
    client: IntervalsClient,
    key: SecretStr,
    *,
    open_reads: OpenGarmin,
    now: probe.Clock,
    days: int,
    files: int,
    unpaired: bool,
    say: Say,
    progress: TextIO,
) -> int:
    """The whole check; 0 when it ran through, 1 otherwise.

    Garmin is opened, and its one token spent, once Intervals.icu has given all it is asked for.
    """
    try:
        athlete = client.get_athlete()
    except IntervalsError as error:
        say(f"Could not read the athlete: {error_kind(error, probe.ATHLETE_PATH)}")
        return 1
    today = probe.today_of(athlete.timezone, now())
    if today is None or athlete.timezone is None:
        say(probe.NO_ZONE)
        return 1
    period = [today - timedelta(days=back) for back in reversed(range(days))]
    try:
        activities = client.list_activities(oldest=period[0], newest=today)
    except IntervalsError as error:
        say(f"Could not read the list of activities: {error_kind(error, ACTIVITIES_PATH)}")
        return 1
    try:
        # The closer look compares no daily value.
        wellness = [] if unpaired else client.list_wellness(oldest=period[0], newest=today)
    except IntervalsError as error:
        say(f"Could not read the wellness days: {error_kind(error, WELLNESS_PATH)}")
        return 1

    answer, reads = open_reads(key)
    if reads is None:
        unusable = ", but its end cannot be read" if answer.outcome == "granted" else ""
        say(f"Garmin gave no token: {answer.outcome}{unusable}")
        return 1
    with reads:
        theirs = _Theirs(client, athlete.timezone, activities, wellness)
        return _compare(
            theirs, reads, period, files=files, unpaired=unpaired, say=say, progress=progress
        )


@dataclass(frozen=True)
class _Theirs:
    """What Intervals.icu gave, and the client its files are asked with."""

    client: IntervalsClient
    timezone: str
    activities: Sequence[Activity]
    wellness: Sequence[WellnessDay]


def _compare(
    theirs: _Theirs,
    reads: GarminReads,
    period: Sequence[date],
    *,
    files: int,
    unpaired: bool,
    say: Say,
    progress: TextIO,
) -> int:
    say(f"Garmin's data against Intervals.icu's, the last {len(period)} days: counts only")
    stopped: str | None = None
    try:
        say("Garmin's list:")
        listed = _read(lambda: reads.activities(period[0], period[-1]))
        if isinstance(listed, GarminError):
            say(f"  {_not_read(listed)}, so no pair and no file is counted")
        else:
            for line in _list_lines(listed, reads.requests):
                say(line)
            workouts = [one for one in listed if one.parent_id is None]
            pairs = _pairs(workouts, theirs.activities)
            say("Pairs, by the time they share:")
            for line in _pair_lines(listed, theirs.activities, pairs):
                say(line)
            if unpaired:
                _look_closer(theirs, reads, listed, pairs, say, progress)
            else:
                recorded = sorted(
                    (one for one in workouts if not one.manual),
                    key=lambda one: one.start,
                    reverse=True,
                )
                _walk_files(
                    _FileWalk(theirs.client, reads, pairs, theirs.timezone),
                    recorded[:files],
                    say,
                    progress,
                )
        if not unpaired:
            say("Daily values, in days:")
            _daily_values(reads, theirs.wellness, period, say, progress)
    except _Stopped as why:
        stopped = str(why)
    say(f"Requests sent to Garmin after the one for the token: {reads.requests}")
    limited = stopped is not None and stopped.startswith("rate_limited")
    say(f"A rate limit came: {'yes' if limited else 'no'}")
    if stopped is not None:
        say(f"Stopped early: {stopped}")
        return 1
    say("Ran through")
    return 0


def _walk_files(
    walk: _FileWalk, workouts: Sequence[ListedActivity], say: Say, progress: TextIO
) -> None:
    try:
        for done, workout in enumerate(workouts, start=1):
            walk.one(workout)
            _show(progress, "files", done, len(workouts))
    finally:
        # Also when the run ends here: what was counted so far is still said.
        print(file=progress)
        say(f"Files of the newest {len(workouts)} recorded workouts:")
        for line in walk.tally.lines():
            say(line)


# --- the command line ------------------------------------------------------------------------


def _one_or_more(text: str) -> int:
    if not (text.isascii() and text.isdigit()) or int(text) < 1:
        raise argparse.ArgumentTypeError("must be a whole number, 1 or more")
    return int(text)


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """The command line; a mistyped one raises SystemExit(2) after argparse says why."""
    parser = argparse.ArgumentParser(
        prog="python -m app.ingestion.garmin_check",
        description="Check Garmin's data against Intervals.icu's. Reads only, counts only.",
    )
    parser.add_argument("--env-file", type=Path, help="a file that sets INTERVALS_API_KEY")
    parser.add_argument(
        "--days", type=_one_or_more, default=DAYS, help=f"how many days back, {DAYS} unless said"
    )
    parser.add_argument(
        "--files",
        type=_one_or_more,
        help=f"the files of how many workouts, {FILES} unless said",
    )
    parser.add_argument(
        "--unpaired",
        action="store_true",
        help="look closer at the workouts Intervals.icu seems not to hold, instead",
    )
    args = parser.parse_args(argv)
    if args.unpaired and args.files is not None:
        parser.error("--files cannot be given with --unpaired")
    if args.files is None:
        args.files = FILES
    return args


def main(
    argv: Sequence[str] | None = None,
    *,
    connect: Connect | None = None,
    read_key: Callable[[], SecretStr | None] | None = None,
    open_reads: OpenGarmin | None = None,
    clock: probe.Clock = probe._now,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    say = probe._Out(out if out is not None else sys.stdout)
    try:
        args = _parse(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    intervals_key = probe.key_from(args.env_file, say)
    if intervals_key is None:
        return 2
    # The three are looked up when called, so that a test can take their place.
    key = (read_key if read_key is not None else garmin_key)()
    if key is None:
        say(NO_GARMIN_KEY)
        return 2
    make = connect if connect is not None else connect_to_intervals
    with make(intervals_key.get_secret_value()) as client:
        return run(
            client,
            key,
            open_reads=open_reads if open_reads is not None else open_garmin,
            now=clock,
            days=args.days,
            files=args.files,
            unpaired=args.unpaired,
            say=say,
            progress=err if err is not None else sys.stderr,
        )


if __name__ == "__main__":
    raise SystemExit(main())
