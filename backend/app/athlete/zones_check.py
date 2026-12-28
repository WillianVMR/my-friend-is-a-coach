"""How the ways to count the time in each zone differ, as counts (spec 4.3, 8.1).

    docker compose exec backend python -m app.athlete.zones_check

The measurement behind the stored time at each power and at each speed
(`app.athlete.zone_time`): whether power is read as recorded or as an average, and
whether pace needs one, is settled by how far a week's shares of high and of low time
move between the ways. Real training is health data, so it prints counts, bands of
differences and the median of a difference over weeks: never a date, a name, an id, a
watt, a pace, a heart rate, or a share of one week or one activity. A median of fewer
than `MEDIAN_WEEKS_MIN` weeks is not printed: it could be one week's own difference.

It prints which database it reads first, host and name, never a password. It opens a
read-only transaction and writes nothing.

The database it reads may be many migrations behind, so it relies only on columns that
every revision since 0006 has, and names each one: of `activity`, `id`, `athlete_id`,
`sport`, `local_date`, `indoor`, `measured_power` (the payload's `device_watts`, as the
sync stores it), `raw`, `deleted_at` and `is_canonical` (the last two are what
`Activity.counts` reads); of `activity_stream`, `activity_id`, `channel` and `data`.
Every time at a value is worked out in memory from the stored streams, whatever is
stored.

The thresholds are Intervals.icu's, read from the stored payload (`raw`) and only where
they are a JSON number: `icu_ftp`, `lthr`, and `threshold_pace` as metres per second
where it lies where a threshold speed would (`speed_check.SPEED_LIES`). The athlete's
own are not read: a copy at 0006 has no table of them, and the ways are compared on the
same threshold either way.

A week is the Calendar's (`app.athlete.week`). Its share is that of the counted seconds
of the activities compared, added up first. A week in which either side counts no time
has no share, so it is left out of that comparison, and how many were is printed. A band
holds its lower edge.
"""

import math
import statistics
import sys
import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise
from typing import TextIO

from sqlalchemy import ColumnElement, Engine, Float, and_, case, cast, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.adaptation.intensity import (
    ZoneSeconds,
    heart_zone_seconds,
    power_zone_seconds,
    speed_zone_seconds,
)
from app.athlete.grade import DESCENTS, WINDOW_M, cost_ratios
from app.athlete.heart import MAX_STEP_SECONDS, time_at_heart_rate
from app.athlete.power import sampled_once_a_second
from app.athlete.quality import is_spike
from app.athlete.speed_check import SPEED_LIES
from app.athlete.week import week_of
from app.athlete.zone_time import (
    POWER_WINDOW_SECONDS,
    SPEED_WINDOW_SECONDS,
    time_at_power,
    time_at_speed,
)
from app.auth.accounts import owner_athlete_id
from app.db.models import Activity, ActivityStream
from app.db.session import create_db_engine
from app.ingestion.encoding import decode_samples
from app.settings import Settings, get_settings

# The averages held against power, and against pace, as recorded, in seconds.
POWER_WINDOWS = (10.0, 30.0)
SPEED_WINDOW = 30.0

# The bands of a difference, in points whatever its sign: under the first edge, from
# each edge to the next, and from the last. Each band holds its lower edge.
BAND_EDGES = (1, 2, 5, 10)
BAND_NAMES = (
    f"under {BAND_EDGES[0]}",
    *(f"{a} to {b}" for a, b in pairwise(BAND_EDGES)),
    f"{BAND_EDGES[-1]} or more",
)

# The fewest weeks a median is printed for.
MEDIAN_WEEKS_MIN = 3

# Where Intervals.icu's own zone times may be in the stored record. Guesses: no payload,
# test or line of the spec knows them.
ZONE_TIMES = ("icu_zone_times", "icu_hr_zone_times", "pace_zone_times")

SPORTS = {"bike": "rides", "run": "runs", "swim": "swims", "other": "other sports"}

# Why a view leaves an activity out, in the order they are asked.
POWER_REASONS = (
    "no recording",
    "no power stream",
    "power not measured",
    "no FTP on the activity",
    "no time that counts",
)
PACE_REASONS = (
    "no recording",
    "no speed stream",
    "no threshold pace on the activity",
    "no time that counts",
)
HEART_REASONS = (
    "no recording",
    "no heart-rate stream",
    "no LTHR on the activity",
    "no time that counts",
)

_CHANNELS = ("time", "power", "heart_rate", "distance", "altitude", "speed")

Channels = dict[str, list[float]]
# One activity's zones two ways, on its day.
Pair = tuple[date, ZoneSeconds, ZoneSeconds]


@dataclass
class ViewCounts:
    """How many activities one view counts, and why it leaves out the others."""

    counted: int = 0
    left_out: Counter[str] = field(default_factory=Counter)


@dataclass
class Differences:
    """How far one share moves, week by week, in points."""

    # Week by week; only their bands and their median are printed.
    points: list[float] = field(default_factory=list)

    @property
    def bands(self) -> list[int]:
        counts = [0] * len(BAND_NAMES)
        for difference in self.points:
            # Rounded so that a difference on an edge on paper is on it here too.
            size = round(abs(difference), 9)
            counts[sum(size >= edge for edge in BAND_EDGES)] += 1
        return counts

    @property
    def median(self) -> float | None:
        if len(self.points) < MEDIAN_WEEKS_MIN:
            return None
        return statistics.median(self.points)


@dataclass
class WeeksCompared:
    """The weekly shares of the same activities counted two ways: the second less the first."""

    activities: int = 0
    weeks: int = 0
    # Weeks in which either way counts no time, so there is no share to compare.
    left_out: int = 0
    high: Differences = field(default_factory=Differences)
    low: Differences = field(default_factory=Differences)


@dataclass
class ZonesReport:
    activities: Counter[str] = field(default_factory=Counter)
    power: ViewCounts = field(default_factory=ViewCounts)
    pace: ViewCounts = field(default_factory=ViewCounts)
    heart: dict[str, ViewCounts] = field(
        default_factory=lambda: {sport: ViewCounts() for sport in SPORTS}
    )
    # By window: the average less as recorded.
    power_averaged: dict[float, WeeksCompared] = field(
        default_factory=lambda: {window: WeeksCompared() for window in POWER_WINDOWS}
    )
    rides_with_power: int = 0
    uneven: int = 0
    with_spike: int = 0
    with_pause: int = 0
    runs_without_speed: int = 0
    runs_with_profile: int = 0
    grade_adjusted: WeeksCompared = field(default_factory=WeeksCompared)
    speed_averaged: WeeksCompared = field(default_factory=WeeksCompared)
    heart_against_power: WeeksCompared = field(default_factory=WeeksCompared)
    heart_against_pace: WeeksCompared = field(default_factory=WeeksCompared)
    # Of the activities whose record holds each name as a JSON array: by sport, and how
    # many of the arrays are empty.
    zone_times: dict[str, Counter[str]] = field(
        default_factory=lambda: {name: Counter() for name in ZONE_TIMES}
    )
    zone_times_empty: Counter[str] = field(default_factory=Counter)


def compare_weeks(pairs: Iterable[Pair]) -> WeeksCompared:
    """The weekly high and low shares of the second of each pair less those of the first."""
    compared = WeeksCompared()
    weeks: dict[date, tuple[ZoneSeconds, ZoneSeconds]] = {}
    nothing = ZoneSeconds(low=0.0, moderate=0.0, high=0.0)
    for day, first, second in pairs:
        compared.activities += 1
        monday = week_of(day).first_day
        so_far = weeks.get(monday, (nothing, nothing))
        weeks[monday] = (_added(so_far[0], first), _added(so_far[1], second))
    for _, (first, second) in sorted(weeks.items()):
        if first.total <= 0 or second.total <= 0:
            compared.left_out += 1
            continue
        compared.weeks += 1
        compared.high.points.append(100 * (second.high / second.total - first.high / first.total))
        compared.low.points.append(100 * (second.low / second.total - first.low / first.total))
    return compared


@dataclass
class _Pairs:
    """What `measure` gathers for the comparisons, one item an activity compared."""

    power: dict[float, list[Pair]] = field(
        default_factory=lambda: {window: [] for window in POWER_WINDOWS}
    )
    grade: list[Pair] = field(default_factory=list)
    speed: list[Pair] = field(default_factory=list)
    heart_power: list[Pair] = field(default_factory=list)
    heart_pace: list[Pair] = field(default_factory=list)


def measure(session: Session, athlete_id: uuid.UUID | None) -> ZonesReport:
    """Count, over the athlete's activities that count, what the report prints."""
    report = ZonesReport()
    pairs = _Pairs()
    rows = session.execute(
        select(
            Activity.id,
            Activity.sport,
            Activity.local_date,
            Activity.indoor,
            Activity.measured_power,
            _a_json_number("icu_ftp"),
            _a_json_number("threshold_pace"),
            _a_json_number("lthr"),
            *(_a_json_array_length(name) for name in ZONE_TIMES),
        ).where(and_(Activity.athlete_id == athlete_id, Activity.counts))
    ).all()
    for activity_id, sport, day, indoor, measured, ftp, speed_sent, lthr, *lengths in rows:
        report.activities[sport] += 1
        for name, length in zip(ZONE_TIMES, lengths, strict=True):
            if length is not None:
                report.zone_times[name][sport] += 1
                report.zone_times_empty[name] += length == 0

        channels = _channels(session, activity_id)
        heart = _heart(report.heart[sport], channels, lthr)
        if sport == "bike":
            power = _power(report, pairs, day, channels, measured=measured is True, ftp=ftp)
            if heart is not None and power is not None:
                pairs.heart_power.append((day, power, heart))
        elif sport == "run":
            pace = _pace(report, pairs, day, channels, indoor=indoor is True, speed_sent=speed_sent)
            if heart is not None and pace is not None:
                pairs.heart_pace.append((day, pace, heart))

    report.power_averaged = {window: compare_weeks(pairs.power[window]) for window in POWER_WINDOWS}
    report.grade_adjusted = compare_weeks(pairs.grade)
    report.speed_averaged = compare_weeks(pairs.speed)
    report.heart_against_power = compare_weeks(pairs.heart_power)
    report.heart_against_pace = compare_weeks(pairs.heart_pace)
    return report


def _heart(counts: ViewCounts, channels: Channels, lthr: float | None) -> ZoneSeconds | None:
    """One activity's zones by heart rate, or None, counted under the first reason that applies."""
    if "time" not in channels:
        counts.left_out["no recording"] += 1
        return None
    if "heart_rate" not in channels:
        counts.left_out["no heart-rate stream"] += 1
        return None
    if lthr is None or lthr <= 0:
        counts.left_out["no LTHR on the activity"] += 1
        return None
    time_at = time_at_heart_rate(channels["time"], channels["heart_rate"], channels.get("distance"))
    return _counted(counts, heart_zone_seconds(time_at, lthr))


def _power(
    report: ZonesReport,
    pairs: _Pairs,
    day: date,
    channels: Channels,
    *,
    measured: bool,
    ftp: float | None,
) -> ZoneSeconds | None:
    """One ride's zones by power as the pass will read it, or None; `pairs` gains each window."""
    counts = report.power
    if "time" not in channels:
        counts.left_out["no recording"] += 1
        return None
    if "power" not in channels:
        counts.left_out["no power stream"] += 1
        return None
    if not measured:
        counts.left_out["power not measured"] += 1
        return None
    time, power = channels["time"], channels["power"]
    report.rides_with_power += 1
    report.uneven += not sampled_once_a_second(time)
    report.with_spike += any(is_spike(watts) for watts in power)
    report.with_pause += _holds_a_pause(time)
    if ftp is None or ftp <= 0:
        counts.left_out["no FTP on the activity"] += 1
        return None

    def zones(window: float | None) -> ZoneSeconds:
        time_at = time_at_power(time, power, channels.get("distance"), window_seconds=window)
        return power_zone_seconds(time_at, ftp)

    counted = _counted(counts, zones(POWER_WINDOW_SECONDS))
    if counted is not None:
        recorded = zones(None)
        for window in POWER_WINDOWS:
            pairs.power[window].append((day, recorded, zones(window)))
    return counted


def _pace(
    report: ZonesReport,
    pairs: _Pairs,
    day: date,
    channels: Channels,
    *,
    indoor: bool,
    speed_sent: float | None,
) -> ZoneSeconds | None:
    """One run's zones by pace as the pass will read it, or None; `pairs` gains each way.

    A run whose `indoor` is not known counts as outdoors, as for the grade factor.
    """
    counts = report.pace
    ratios: list[float] | None = None
    if not indoor and all(name in channels for name in ("time", "distance", "altitude")):
        ratios = cost_ratios(
            channels["time"],
            channels["distance"],
            channels["altitude"],
            descents=DESCENTS,
            window_m=WINDOW_M,
        )
    report.runs_with_profile += ratios is not None
    report.runs_without_speed += "time" not in channels or "speed" not in channels
    if "time" not in channels:
        counts.left_out["no recording"] += 1
        return None
    if "speed" not in channels:
        counts.left_out["no speed stream"] += 1
        return None
    slowest, fastest = SPEED_LIES
    if speed_sent is None or not slowest <= speed_sent <= fastest:
        counts.left_out["no threshold pace on the activity"] += 1
        return None
    threshold_pace = 1000 / speed_sent

    def zones(ratios: Sequence[float] | None, window: float | None) -> ZoneSeconds:
        time_at = time_at_speed(
            channels["time"],
            channels["speed"],
            channels.get("distance"),
            ratios=ratios,
            window_seconds=window,
        )
        return speed_zone_seconds(time_at, threshold_pace)

    counted = _counted(counts, zones(ratios, SPEED_WINDOW_SECONDS))
    if counted is not None:
        recorded = zones(None, None)
        pairs.speed.append((day, recorded, zones(None, SPEED_WINDOW)))
        if ratios is not None:
            pairs.grade.append((day, recorded, zones(ratios, None)))
    return counted


def _counted(counts: ViewCounts, zones: ZoneSeconds) -> ZoneSeconds | None:
    if zones.total <= 0:
        counts.left_out["no time that counts"] += 1
        return None
    counts.counted += 1
    return zones


def _holds_a_pause(times: Sequence[float]) -> bool:
    """Whether two samples in a row, of those with a time, are further apart than a step counts."""
    known = [at for at in times if math.isfinite(at)]
    return any(later - earlier > MAX_STEP_SECONDS for earlier, later in pairwise(known))


def _added(one: ZoneSeconds, other: ZoneSeconds) -> ZoneSeconds:
    return ZoneSeconds(
        low=one.low + other.low,
        moderate=one.moderate + other.moderate,
        high=one.high + other.high,
    )


def run_check(engine: Engine, *, out: TextIO) -> ZonesReport:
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


def print_report(report: ZonesReport, out: TextIO) -> None:
    """The report as plain text, each line readable without the code."""

    def say(line: str) -> None:
        print(line, file=out)

    rides, runs = report.activities["bike"], report.activities["run"]
    every = sum(report.activities.values())
    say(f"Activities that count: {every} ({_by_sport(report.activities)})")

    say(
        "1. What each view can count, on Intervals.icu's thresholds. "
        "An activity left out is under the first reason that applies."
    )
    _say_view(out, "Rides", "power", report.power, rides, POWER_REASONS)
    _say_view(out, "Runs", "pace", report.pace, runs, PACE_REASONS)
    for sport, name in SPORTS.items():
        held = report.activities[sport]
        _say_view(out, name.capitalize(), "heart rate", report.heart[sport], held, HEART_REASONS)

    say(
        "2. Power averaged over a window, against power as recorded. "
        "Differences are in points of a week's counted time, averaged less recorded."
    )
    # The same rides and weeks whatever the window: an average leaves no counted time out.
    say(f"  Rides compared: {_compared(report.power_averaged[POWER_WINDOWS[0]])}")
    for window, compared in report.power_averaged.items():
        _say_shares(out, compared, _way(window))

    say("3. How rides with measured power are recorded.")
    say(f"  Rides with a time and a measured power stream: {report.rides_with_power}")
    say(f"  Of those, recorded at uneven steps: {report.uneven}")
    say(f"  Of those, holding a power spike: {report.with_spike}")
    say(f"  Of those, holding a pause (a step over {MAX_STEP_SECONDS:.0f} s): {report.with_pause}")

    say(
        "4. Pace of runs, against pace as recorded. "
        "Differences are in points of a week's counted time, the other way less recorded."
    )
    say(
        "  Runs with no speed stream, those with no recording included: "
        f"{report.runs_without_speed} of {runs}"
    )
    say(f"  Runs not indoors with an altitude profile: {report.runs_with_profile}")
    say(f"  Runs compared, grade-adjusted: {_compared(report.grade_adjusted)}")
    _say_shares(out, report.grade_adjusted, "grade-adjusted")
    say(f"  Runs compared, {_way(SPEED_WINDOW)}: {_compared(report.speed_averaged)}")
    _say_shares(out, report.speed_averaged, _way(SPEED_WINDOW))

    say(
        "5. Heart rate against the other view, over the activities both count. Differences "
        "are in points of a week's counted time, heart rate less the other view."
    )
    for sports, view, read, compared in (
        ("Rides", "power", _way(POWER_WINDOW_SECONDS), report.heart_against_power),
        (
            "Runs",
            "pace",
            f"{_way(SPEED_WINDOW_SECONDS)}, grade-adjusted where there is a profile",
            report.heart_against_pace,
        ),
    ):
        say(f"  {sports} compared, heart rate against {view} ({read}): {_compared(compared)}")
        say(
            f"  Weeks by how far the high share differs, heart rate against {view}: "
            f"{_spread(compared.high)}"
        )

    say(
        "6. Intervals.icu's own zone times in the stored record. "
        "The three names are guesses: nothing in this repository has seen them."
    )
    for name, held_by in report.zone_times.items():
        say(
            f"  Activities whose record holds {name} as a list: {sum(held_by.values())} of "
            f"{every} ({_by_sport(held_by)}); of those, an empty list: "
            f"{report.zone_times_empty[name]}"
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


def _say_view(
    out: TextIO, sports: str, view: str, counts: ViewCounts, of: int, reasons: Sequence[str]
) -> None:
    print(f"  {sports} counted by {view}: {counts.counted} of {of}", file=out)
    why = ", ".join(f"{reason}: {counts.left_out[reason]}" for reason in reasons)
    print(f"  {sports} left out by {view}: {why}", file=out)


def _say_shares(out: TextIO, compared: WeeksCompared, way: str) -> None:
    for share, differences in (("high", compared.high), ("low", compared.low)):
        print(
            f"  Weeks by how far the {share} share moves, {way}: {_spread(differences)}", file=out
        )


def _compared(compared: WeeksCompared) -> str:
    return (
        f"{compared.activities}, in {compared.weeks} weeks; weeks left out because a side "
        f"counts no time: {compared.left_out}"
    )


def _spread(differences: Differences) -> str:
    bands = ", ".join(
        f"{name}: {count}" for name, count in zip(BAND_NAMES, differences.bands, strict=True)
    )
    if differences.median is None:
        return f"{bands}; median not said, under {MEDIAN_WEEKS_MIN} weeks"
    # Adding 0 makes a small negative median that rounds to 0 print as +0.0.
    return f"{bands}; median {round(differences.median, 1) + 0.0:+.1f}"


def _by_sport(counts: Counter[str]) -> str:
    return ", ".join(f"{name} {counts[sport]}" for sport, name in SPORTS.items())


def _way(window: float | None) -> str:
    return "as recorded" if window is None else f"{window:.0f} s average"


def _a_json_number(name: str) -> ColumnElement[float | None]:
    """A field of the stored payload as a number, or null where it is no JSON number."""
    return case(
        (func.jsonb_typeof(Activity.raw[name]) == "number", cast(Activity.raw[name].astext, Float)),
        else_=None,
    )


def _a_json_array_length(name: str) -> ColumnElement[int | None]:
    """How many items a field of the stored payload holds, or null where it is no JSON array."""
    return case(
        (
            func.jsonb_typeof(Activity.raw[name]) == "array",
            func.jsonb_array_length(Activity.raw[name]),
        ),
        else_=None,
    )


def _channels(session: Session, activity_id: object) -> Channels:
    return {
        channel: decode_samples(data)
        for channel, data in session.execute(
            select(ActivityStream.channel, ActivityStream.data).where(
                ActivityStream.activity_id == activity_id,
                ActivityStream.channel.in_(_CHANNELS),
            )
        )
    }


if __name__ == "__main__":
    sys.exit(main())
