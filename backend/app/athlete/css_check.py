"""The swim's CSS from laps next to the CSS in force, as counts (spec 8.3, 8.4, 8.8).

    docker compose exec backend python -m app.athlete.css_check

The measurement of step A4 of stage 5, for after the deploy. The local copy of the
athlete's history holds no laps: they are fetched by step A3's pass, which the local
copy never ran, so nothing real was measured before the step was built (R414), and
this command is for a database that holds laps. The guards and the margin it measures
were accepted by the athlete on 2026-12-21, as built, unmeasured: they are the writer's
own arithmetic, with no published source, and this is where they first meet real
swims. Real swims are health data, so it
prints counts only: never a time, a pace, a date, a name, an id or a distance of one
swim.

It prints which database it reads first, host and name, never a password. It opens a
read-only transaction and writes nothing.

The days are the 365 that end on the latest day of a pool swim that counts. On each
day the estimate is that of the 90 days that end then (`css_laps.assess_on`), held
against the CSS in force on that day, as the athlete confirmed it.
"""

import sys
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta
from itertools import pairwise
from typing import TextIO

from sqlalchemy import Engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.critical_speed import Verdict
from app.athlete.css_laps import (
    LONG_M,
    NO_FITS,
    SHORT_M,
    WORK,
    Assessment,
    NoFit,
    SwimLap,
    assess_on,
    counts_as,
)
from app.athlete.thresholds import confirmed, in_force
from app.auth.accounts import owner_athlete_id
from app.db.models import Activity, ActivityLap
from app.db.session import create_db_engine
from app.ingestion.sport import POOL_SWIM
from app.settings import Settings, get_settings

# How many days are assessed.
DAYS = 365

# The edges of the bands of (ours - in force) / in force: below zero, ours is faster.
# Each band holds its lower edge.
BAND_EDGES = (-0.10, -0.08, -0.06, -0.04, -0.02, 0.0, 0.02, 0.04, 0.06, 0.08, 0.10)

VERDICTS: tuple[Verdict, ...] = ("candidate", "faster", "in_line", "slower")

NO_FIT_NAMES: dict[NoFit, str] = {
    "no_400": "no 400 m lap",
    "no_200": "no 200 m lap",
    "too_alike": "the two too alike",
    "not_slower": "a CSS not slower than the 400's pace",
    "too_far_apart": "the two too far apart",
    "out_of_bounds": "a CSS outside its bounds",
}


@dataclass
class CssReport:
    swims: int = 0
    with_laps: int = 0
    waiting: int = 0
    refused: int = 0
    work_laps: int = 0
    # Work laps that count at each distance (`css_laps.counts_as`).
    long_laps: int = 0
    short_laps: int = 0
    days: int = 0
    days_with_css: int = 0
    no_fit: Counter[NoFit] = field(default_factory=Counter)
    verdicts: Counter[Verdict] = field(default_factory=Counter)
    bands: list[int] = field(default_factory=lambda: [0] * (len(BAND_EDGES) + 1))


def measure(session: Session, athlete_id: uuid.UUID | None) -> CssReport:
    """Count, over the athlete's pool swims of Intervals.icu's that count, what the report prints:
    an upload's laps are never read for the CSS (`app.athlete.css_laps`)."""
    report = CssReport()
    swims = session.execute(
        select(Activity.local_date, Activity.laps_fetched_at, Activity.laps_error).where(
            Activity.athlete_id == athlete_id,
            Activity.intervals_id.is_not(None),
            Activity.counts,
            Activity.type == POOL_SWIM,
        )
    ).all()
    if not swims:
        return report
    for _, fetched_at, error in swims:
        report.swims += 1
        report.with_laps += fetched_at is not None
        report.refused += error is not None
        report.waiting += fetched_at is None and error is None
    laps = [
        SwimLap(day=day, pool_length_m=pool, kind=kind, distance_m=distance, moving_seconds=moving)
        for day, pool, kind, distance, moving in session.execute(
            select(
                Activity.local_date,
                Activity.pool_length_m,
                ActivityLap.kind,
                ActivityLap.distance_m,
                ActivityLap.moving_seconds,
            )
            .join(ActivityLap, ActivityLap.activity_id == Activity.id)
            .where(
                Activity.athlete_id == athlete_id,
                Activity.intervals_id.is_not(None),
                Activity.counts,
                Activity.type == POOL_SWIM,
                ActivityLap.kind == WORK,
            )
        )
    ]
    report.work_laps = len(laps)
    report.long_laps = sum(counts_as(lap, LONG_M) for lap in laps)
    report.short_laps = sum(counts_as(lap, SHORT_M) for lap in laps)

    held = confirmed(session, athlete_id, "swim")["css"] if athlete_id is not None else []
    last = max(day for day, _, _ in swims)
    report.days = DAYS
    for offset in range(DAYS - 1, -1, -1):
        today = last - timedelta(days=offset)
        value = in_force(held, today)
        _count_day(report, assess_on(laps, today, value.value if value else None))
    return report


def _count_day(report: CssReport, assessment: Assessment) -> None:
    if assessment.no_fit is not None:
        report.no_fit[assessment.no_fit] += 1
        return
    report.days_with_css += 1
    report.verdicts[assessment.verdict] += 1
    if assessment.share is not None:
        report.bands[_band(assessment.share)] += 1


def run_check(engine: Engine, *, out: TextIO) -> CssReport:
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


def print_report(report: CssReport, out: TextIO) -> None:
    print(f"Pool swims that count: {report.swims}", file=out)
    print(
        f"  laps read: {report.with_laps}, waiting: {report.waiting}, refused: {report.refused}",
        file=out,
    )
    print(f"  work laps: {report.work_laps}", file=out)
    print(
        f"    of those, counting as exactly 400 m: {report.long_laps},"
        f" as exactly 200 m: {report.short_laps}",
        file=out,
    )
    print(f"Days assessed, ending on the latest day of a pool swim: {report.days}", file=out)
    print(f"  a CSS stands on {report.days_with_css} of {report.days} days", file=out)
    why = ", ".join(f"{NO_FIT_NAMES[case]}: {report.no_fit[case]}" for case in NO_FITS)
    print(f"  days without a CSS, under the first reason that applies: {why}", file=out)
    verdicts = ", ".join(f"{verdict}: {report.verdicts[verdict]}" for verdict in VERDICTS)
    print(f"  verdicts against the CSS in force of the day: {verdicts}", file=out)
    bands = ", ".join(f"{name}: {n}" for name, n in zip(_band_names(), report.bands, strict=True))
    print(f"  (ours - in force) / in force, ours faster below 0: {bands}", file=out)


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


if __name__ == "__main__":
    sys.exit(main())
