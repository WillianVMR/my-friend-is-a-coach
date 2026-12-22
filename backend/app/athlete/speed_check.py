"""Critical speed's threshold pace next to Intervals.icu's, as counts (spec 8.3, 8.8).

    docker compose exec backend python -m app.athlete.speed_check

The measurement of step A2 of stage 5. Which efforts feed the fit of critical speed
(`app.athlete.critical_speed.WAYS`) is settled by how often each way gives a fit and
how its proposal stands against the threshold pace Intervals.icu used. Real runs are
health data, so the measurement prints counts only: never a pace, a date, a name, an
id or a distance of one run.

It prints which database it reads first, host and name, never a password. It opens a
read-only transaction and writes nothing.

The database it reads may be many migrations behind (the local copy it is run on was
at 0006, and holds no stored curve of a run), so it relies only on columns that every
revision since 0006 has, and names each one: of `activity`, `id`, `athlete_id`, `sport`,
`local_date`, `indoor`, `raw`, `deleted_at` and `is_canonical` (the last two are what
`Activity.counts` reads); of `activity_stream`, `activity_id`, `channel` and `data`.
Each run's best efforts and grade factor are worked out in memory from its stored
streams (`app.athlete.run_curve`, `app.athlete.grade`), whatever is stored.

The days are the 365 that end on the latest day of a run that counts, so a copy synced
long ago still gives a year. On each day, for each way, the fit is that of the 90 days
that end then (`assess_on`). Its proposal is held against Intervals.icu's threshold
pace of the latest run on or before that day: its payload's `threshold_pace` where it
is a JSON number, read as metres per second where it lies where a threshold speed
would (`SPEED_LIES`), as the sync and migration 0018 read it.
"""

import sys
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import pairwise
from typing import TextIO

from sqlalchemy import ColumnElement, Engine, Float, and_, case, cast, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.critical_speed import (
    FLAT_ENOUGH,
    LONGEST_AT_LEAST,
    MINIMUM_DURATIONS,
    NO_FITS,
    SHORTEST_AT_MOST,
    WAYS,
    Assessment,
    NoFit,
    RunCurves,
    Verdict,
    Way,
    assess_on,
    pace_of,
    verdict_of,
)
from app.athlete.grade import DESCENTS, WINDOW_M, grade_factor
from app.athlete.pace import THRESHOLD_PACE_HIGHEST, THRESHOLD_PACE_LOWEST
from app.athlete.run_curve import CURVE_DURATIONS, REFUSALS, Refusal, Refused, run_efforts
from app.auth.accounts import owner_athlete_id
from app.db.models import Activity, ActivityStream
from app.db.session import create_db_engine
from app.ingestion.encoding import decode_samples
from app.settings import Settings, get_settings

# How many days are assessed.
DAYS = 365

# A threshold speed in metres per second lies between the slowest and the fastest
# threshold pace the athlete may confirm (spec 3.1): from 10:00 to 2:30 per km.
SPEED_LIES = (1000 / THRESHOLD_PACE_HIGHEST, 1000 / THRESHOLD_PACE_LOWEST)

# The edges of the bands of (their pace - ours) / their pace: above zero, ours is
# faster. Each band holds its lower edge.
BAND_EDGES = (-0.10, -0.08, -0.06, -0.04, -0.02, 0.0, 0.02, 0.04, 0.06, 0.08, 0.10)

WAY_NAMES: dict[Way, str] = {
    "recorded_flat": (
        f"Recorded efforts of runs flat enough (grade factor {FLAT_ENOUGH[0]:.2f} "
        f"to {FLAT_ENOUGH[1]:.2f})"
    ),
    "flat_equivalent": "Flat-equivalent efforts of every outdoor run",
}

REFUSAL_NAMES: dict[Refusal, str] = {
    "too_few_samples": "too few samples",
    "distance_falls": "a distance that falls",
    "hole": "a hole",
}

VERDICTS: tuple[Verdict, ...] = ("faster", "in_line", "slower")

NO_FIT_NAMES: dict[NoFit, str] = {
    "no_efforts": "no run with efforts in its 90 days",
    "too_few_durations": f"fewer than {MINIMUM_DURATIONS} durations",
    "shortest_too_long": f"the shortest longer than {SHORTEST_AT_MOST} s",
    "longest_too_short": f"the longest shorter than {LONGEST_AT_LEAST} s",
    "not_above_zero": "a critical speed of zero or less",
}

_CHANNELS = ("time", "distance", "altitude")


@dataclass
class WayCounts:
    days_with_fit: int = 0
    # The days without a fit, by why (`app.athlete.critical_speed.fit_or_why`).
    no_fit: Counter[NoFit] = field(default_factory=Counter)
    # Of those days, where Intervals.icu's threshold pace of the day stands.
    theirs_a_speed: int = 0
    theirs_not_a_speed: int = 0
    theirs_none: int = 0
    bands: list[int] = field(default_factory=lambda: [0] * (len(BAND_EDGES) + 1))
    verdicts: Counter[Verdict] = field(default_factory=Counter)


@dataclass
class SpeedReport:
    runs: int = 0
    outdoors: int = 0
    with_time_and_distance: int = 0
    refused: Counter[Refusal] = field(default_factory=Counter)
    with_efforts: int = 0
    with_flat_efforts: int = 0
    flat_enough: int = 0
    # Of the runs with efforts, how many hold a value at each duration, in each form.
    recorded_at: Counter[int] = field(default_factory=Counter)
    flat_at: Counter[int] = field(default_factory=Counter)
    # Of the runs with efforts, those whose day is one of the days assessed.
    efforts_in_days: int = 0
    days: int = 0
    ways: dict[Way, WayCounts] = field(default_factory=lambda: {way: WayCounts() for way in WAYS})


@dataclass(frozen=True)
class _Run:
    day: date
    # Intervals.icu's threshold pace as sent, where it is a JSON number.
    threshold: float | None


def measure(session: Session, athlete_id: uuid.UUID | None) -> SpeedReport:
    """Count, over the athlete's runs that count, what the report prints."""
    report = SpeedReport()
    rows = session.execute(
        select(
            Activity.id,
            Activity.indoor,
            Activity.local_date,
            _a_json_number("threshold_pace"),
        )
        .where(and_(Activity.athlete_id == athlete_id, Activity.counts, Activity.sport == "run"))
        .order_by(
            Activity.local_date, Activity.raw["start_date_local"].astext.nulls_first(), Activity.id
        )
    ).all()
    runs: list[_Run] = []
    curves: list[RunCurves] = []
    for activity_id, indoor, day, threshold in rows:
        report.runs += 1
        runs.append(_Run(day=day, threshold=threshold))
        if indoor:
            continue
        report.outdoors += 1
        channels = _channels(session, activity_id)
        if "time" not in channels or "distance" not in channels:
            continue
        report.with_time_and_distance += 1
        altitude = channels.get("altitude")
        found = run_efforts(channels["time"], channels["distance"], altitude)
        if isinstance(found, Refused):
            report.refused[found.reason] += 1
            continue
        if not found.recorded:
            continue
        report.with_efforts += 1
        report.with_flat_efforts += found.flat is not None
        # One count for each duration a run holds, never its distance.
        report.recorded_at.update(list(found.recorded))
        report.flat_at.update(list(found.flat or {}))
        factor = (
            None
            if altitude is None
            else grade_factor(
                channels["time"],
                channels["distance"],
                altitude,
                descents=DESCENTS,
                window_m=WINDOW_M,
            )
        )
        low, high = FLAT_ENOUGH
        report.flat_enough += factor is not None and low <= factor <= high
        curves.append(RunCurves(day, indoor, factor, found.recorded, found.flat))

    if not runs:
        return report
    last = runs[-1].day
    report.days = DAYS
    report.efforts_in_days = sum(
        last - timedelta(days=DAYS - 1) <= curve.day <= last for curve in curves
    )
    latest = 0
    for offset in range(DAYS - 1, -1, -1):
        today = last - timedelta(days=offset)
        while latest < len(runs) and runs[latest].day <= today:
            latest += 1
        theirs = runs[latest - 1].threshold if latest > 0 else None
        for way in WAYS:
            _count_day(report.ways[way], assess_on(way, curves, today, None), theirs)
    return report


def run_check(engine: Engine, *, out: TextIO) -> SpeedReport:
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


def print_report(report: SpeedReport, out: TextIO) -> None:
    print(f"Runs that count: {report.runs}", file=out)
    print(f"  not indoors: {report.outdoors}", file=out)
    print(
        f"  of those, with a time and a distance stream: {report.with_time_and_distance}", file=out
    )
    refused = ", ".join(f"{REFUSAL_NAMES[r]}: {report.refused[r]}" for r in REFUSALS)
    print(f"  of those, refused: {refused}", file=out)
    print(f"  with efforts of 3 minutes or longer: {report.with_efforts}", file=out)
    print(f"    of those, with flat-equivalent efforts: {report.with_flat_efforts}", file=out)
    print(f"    of those, flat enough: {report.flat_enough}", file=out)
    for name, held in (("as recorded", report.recorded_at), ("flat-equivalent", report.flat_at)):
        at = ", ".join(f"{d} s: {held[d]}" for d in CURVE_DURATIONS)
        print(f"    of those, holding a value at each duration, {name}: {at}", file=out)
    print(f"Days assessed, ending on the latest day of a run: {report.days}", file=out)
    print(f"  runs with efforts on one of them: {report.efforts_in_days}", file=out)
    names = _band_names()
    for way in WAYS:
        counts = report.ways[way]
        print(f"{WAY_NAMES[way]}:", file=out)
        print(f"  a fit stands on {counts.days_with_fit} of {report.days} days", file=out)
        why = ", ".join(f"{NO_FIT_NAMES[case]}: {counts.no_fit[case]}" for case in NO_FITS)
        print(f"  days without a fit, under the first reason that applies: {why}", file=out)
        print(
            f"  Intervals.icu's threshold pace of the day's latest run: a speed "
            f"{counts.theirs_a_speed}, not where a speed lies {counts.theirs_not_a_speed}, "
            f"none {counts.theirs_none}",
            file=out,
        )
        bands = ", ".join(f"{name}: {n}" for name, n in zip(names, counts.bands, strict=True))
        print(f"  (theirs - ours) / theirs, ours faster above 0: {bands}", file=out)
        verdicts = ", ".join(f"{verdict}: {counts.verdicts[verdict]}" for verdict in VERDICTS)
        print(f"  verdicts against theirs to the whole second: {verdicts}", file=out)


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


def _count_day(counts: WayCounts, assessment: Assessment, theirs: float | None) -> None:
    """Count one day of one way, against Intervals.icu's threshold of the day."""
    if assessment.no_fit is not None:
        counts.no_fit[assessment.no_fit] += 1
        return
    if assessment.pace is None:
        return
    counts.days_with_fit += 1
    if theirs is None:
        counts.theirs_none += 1
        return
    low, high = SPEED_LIES
    if not low <= theirs <= high:
        counts.theirs_not_a_speed += 1
        return
    counts.theirs_a_speed += 1
    their_pace = 1000 / theirs
    counts.bands[_band((their_pace - assessment.pace) / their_pace)] += 1
    # Their pace to the whole second as ours is, a half going to the slower.
    counts.verdicts[verdict_of(assessment.pace, pace_of(theirs))] += 1


def _band(share: float) -> int:
    for index, edge in enumerate(BAND_EDGES):
        if share < edge:
            return index
    return len(BAND_EDGES)


def _band_names() -> list[str]:
    first, *_, last = BAND_EDGES
    names = [f"below {first:+.0%}"]
    names += [f"{a:+.0%} to {b:+.0%}" for a, b in pairwise(BAND_EDGES)]
    names.append(f"{last:+.0%} and above")
    return names


def _a_json_number(name: str) -> ColumnElement[float | None]:
    """A field of the stored payload as a number, or null where it is no JSON number."""
    return case(
        (func.jsonb_typeof(Activity.raw[name]) == "number", cast(Activity.raw[name].astext, Float)),
        else_=None,
    )


def _channels(session: Session, activity_id: object) -> dict[str, list[float]]:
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
