"""Our grade factor next to Intervals.icu's grade-adjusted pace, as counts (spec 8.3, 8.8).

    docker compose exec backend python -m app.athlete.grade_check

The measurement of step A1 of stage 5. How a descent counts and over how many
metres a slope is read (`app.athlete.grade`) are settled by how often each of the
nine variants gives the grade-adjusted pace Intervals.icu gives for the same runs.
Real runs are health data, so the measurement runs against a database and prints
counts and aggregates only: never a date, a name, an id, a pace, a distance or a
load of one run.

It prints which database it reads first, host and name, never a password. It opens
a read-only transaction and writes nothing.

The database it reads may be many migrations behind (the local copy it is run on
was at 0006), so it relies only on columns that every revision since 0006 has, and
names each one: of `activity`, `id`, `sport`, `indoor`, `moving_seconds`,
`distance_m`, `raw`, `deleted_at` and `is_canonical` (the last two are what
`Activity.counts` reads); of `activity_stream`, `activity_id`, `channel` and
`data`. Intervals.icu's `gap`, `threshold_pace` and `pace_load` are read from the
stored payload (`raw`), each only where it is a JSON number, as the sync and
migrations 0018 and 0037 read them, never from the columns they later fill. Each
factor is worked out in memory from the stored streams, whatever factor is stored.

Intervals.icu's `gap` is read as a speed in metres per second (`GAP_READ_AS`), the
unit of the other speeds of the same record. That is a Verify (spec 7.1): the facts
about its unit are printed first, as counts, to say whether the reading holds.
"""

import math
import statistics
import sys
import uuid
from dataclasses import dataclass, field
from itertools import pairwise
from typing import TextIO

from sqlalchemy import ColumnElement, Engine, Float, and_, case, cast, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.check import LOAD_POINTS, LOAD_SHARE, Agreement, paced_comparison_load
from app.athlete.grade import DESCENT_WAYS, WINDOWS_M, Descents, grade_factor
from app.auth.accounts import owner_athlete_id
from app.db.models import Activity, ActivityStream
from app.db.session import create_db_engine
from app.ingestion.encoding import decode_samples
from app.settings import Settings, get_settings

# Agreement of our grade-adjusted pace with Intervals.icu's, as shares.
CLOSE = 0.02
NEAR = 0.05

# The unit `gap` is read in for the comparison (a Verify, spec 7.1).
GAP_READ_AS = "metres per second"

# A value of `gap` lies where a unit would put it when, read in that unit, it is a
# speed within this ratio of the run's own average speed (distance / moving time).
UNIT_RATIO = (0.75, 1.0 / 0.75)

# The bands of the factor: below the first, up to each, above the last.
FACTOR_BANDS = (0.98, 1.02, 1.05, 1.10)

_CHANNELS = ("time", "distance", "altitude")

Variant = tuple[Descents, int]
VARIANTS: tuple[Variant, ...] = tuple(
    (descents, window) for descents in DESCENT_WAYS for window in WINDOWS_M
)


@dataclass
class VariantCounts:
    compared: int = 0
    within_close: int = 0
    within_near: int = 0
    # Ours over theirs, run by run; only their median is printed.
    ratios: list[float] = field(default_factory=list)
    # How many factors lie in each band of `FACTOR_BANDS`, the last above it.
    bands: list[int] = field(default_factory=lambda: [0] * (len(FACTOR_BANDS) + 1))

    @property
    def median(self) -> float | None:
        return statistics.median(self.ratios) if self.ratios else None


@dataclass
class GradeReport:
    runs: int = 0
    outdoors: int = 0
    with_streams: int = 0
    with_altitude_and_distance: int = 0
    with_gap: int = 0
    # Of the runs with a gap, a moving time and a distance: where its value lies.
    gap_placed: int = 0
    gap_as_speed: int = 0
    gap_as_seconds_per_km: int = 0
    gap_as_minutes_per_km: int = 0
    variants: dict[Variant, VariantCounts] = field(
        default_factory=lambda: {variant: VariantCounts() for variant in VARIANTS}
    )
    with_pace_load: int = 0
    pace_load_on_distance: Agreement = field(default_factory=lambda: Agreement(0, 0))
    pace_load_on_their_factor: Agreement = field(default_factory=lambda: Agreement(0, 0))


def measure(session: Session, athlete_id: uuid.UUID | None) -> GradeReport:
    """Count, over the athlete's runs that count, what the report prints."""
    report = GradeReport()
    on_distance = [0, 0]
    on_their_factor = [0, 0]
    gap_sent = _a_json_number("gap")
    threshold_sent = _a_json_number("threshold_pace")
    pace_load_sent = _a_json_number("pace_load")
    rows = session.execute(
        select(
            Activity.id,
            Activity.indoor,
            Activity.moving_seconds,
            Activity.distance_m,
            threshold_sent,
            pace_load_sent,
            gap_sent,
        ).where(and_(Activity.athlete_id == athlete_id, Activity.counts, Activity.sport == "run"))
    ).all()
    for activity_id, indoor, moving, distance, threshold, pace_load, their_gap in rows:
        report.runs += 1
        speed = _average_speed(moving, distance)
        if their_gap is not None:
            report.with_gap += 1
            if speed is not None:
                _place_gap(report, their_gap, speed)
        their_factor = (
            their_gap / speed
            if speed is not None and their_gap is not None and their_gap > 0
            else None
        )

        if threshold is not None and threshold > 0 and pace_load is not None:
            report.with_pace_load += 1
            _count_load(on_distance, moving, distance, threshold, pace_load)
            if their_factor is not None and distance is not None:
                _count_load(on_their_factor, moving, distance * their_factor, threshold, pace_load)

        if indoor:
            continue
        report.outdoors += 1
        channels = _channels(session, activity_id)
        if "time" not in channels:
            continue
        report.with_streams += 1
        if "distance" not in channels or "altitude" not in channels:
            continue
        report.with_altitude_and_distance += 1
        for (descents, window), counts in report.variants.items():
            factor = grade_factor(
                channels["time"],
                channels["distance"],
                channels["altitude"],
                descents=descents,
                window_m=window,
            )
            if factor is None:
                continue
            counts.bands[_band(factor)] += 1
            if speed is None or their_gap is None or their_gap <= 0:
                continue
            ratio = speed * factor / their_gap
            counts.compared += 1
            counts.ratios.append(ratio)
            counts.within_close += abs(ratio - 1) <= CLOSE
            counts.within_near += abs(ratio - 1) <= NEAR

    report.pace_load_on_distance = Agreement(*on_distance)
    report.pace_load_on_their_factor = Agreement(*on_their_factor)
    return report


def run_check(engine: Engine, *, out: TextIO) -> GradeReport:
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


def print_report(report: GradeReport, out: TextIO) -> None:
    print(f"Runs that count: {report.runs}", file=out)
    print(f"  not indoors: {report.outdoors}", file=out)
    print(f"  of those, with streams: {report.with_streams}", file=out)
    print(f"  of those, with altitude and distance: {report.with_altitude_and_distance}", file=out)
    print(f"Runs with a gap in the payload: {report.with_gap}", file=out)
    print(
        f"  with a moving time and a distance: {report.gap_placed}; lying where "
        f"a speed in m/s would: {report.gap_as_speed}, "
        f"seconds per km would: {report.gap_as_seconds_per_km}, "
        f"minutes per km would: {report.gap_as_minutes_per_km}",
        file=out,
    )
    print(
        f"Grade-adjusted pace, ours against Intervals.icu's gap read in {GAP_READ_AS}:",
        file=out,
    )
    for (descents, window), counts in report.variants.items():
        median = "none" if counts.median is None else f"{counts.median:.3f}"
        print(
            f"  {descents}, {window} m: within {CLOSE:.0%} "
            f"{Agreement(counts.compared, counts.within_close)}, within {NEAR:.0%} "
            f"{Agreement(counts.compared, counts.within_near)}, median of ours over theirs "
            f"{median}",
            file=out,
        )
    print("Grade factors by band:", file=out)
    low, *_, high = FACTOR_BANDS
    names = [
        f"below {low:.2f}",
        *(f"{a:.2f} to {b:.2f}" for a, b in pairwise(FACTOR_BANDS)),
        f"above {high:.2f}",
    ]
    for (descents, window), counts in report.variants.items():
        bands = ", ".join(f"{name}: {n}" for name, n in zip(names, counts.bands, strict=True))
        print(f"  {descents}, {window} m: {bands}", file=out)
    print(
        f"Runs with Intervals.icu's pace load and threshold pace: {report.with_pace_load}",
        file=out,
    )
    print(
        f"  the formula on the recorded distance agrees: {report.pace_load_on_distance}", file=out
    )
    print(
        f"  the formula on the distance x Intervals.icu's own factor agrees: "
        f"{report.pace_load_on_their_factor}",
        file=out,
    )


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


def _a_json_number(name: str) -> ColumnElement[float | None]:
    """A field of the stored payload as a number, or null where it is no JSON number."""
    return case(
        (func.jsonb_typeof(Activity.raw[name]) == "number", cast(Activity.raw[name].astext, Float)),
        else_=None,
    )


def _average_speed(moving: int | None, distance: float | None) -> float | None:
    if moving is None or moving <= 0 or distance is None or distance <= 0:
        return None
    return distance / moving


def _place_gap(report: GradeReport, gap: float, speed: float) -> None:
    """Count where one value of `gap` lies, against the run's own average speed."""
    report.gap_placed += 1
    if not math.isfinite(gap) or gap <= 0:
        return
    report.gap_as_speed += _near(gap, speed)
    report.gap_as_seconds_per_km += _near(1000 / gap, speed)
    report.gap_as_minutes_per_km += _near(1000 / (60 * gap), speed)


def _near(read_as_speed: float, speed: float) -> bool:
    low, high = UNIT_RATIO
    return low <= read_as_speed / speed <= high


def _count_load(
    counted: list[int],
    moving: int | None,
    distance: float | None,
    threshold: float,
    theirs: float,
) -> None:
    worked_out = paced_comparison_load("run", moving, distance, threshold)
    if worked_out is None:
        return
    ours, _ = worked_out
    counted[0] += 1
    counted[1] += abs(ours - theirs) <= max(LOAD_POINTS, LOAD_SHARE * theirs)


def _band(factor: float) -> int:
    for index, edge in enumerate(FACTOR_BANDS):
        if factor < edge if index == 0 else factor <= edge:
            return index
    return len(FACTOR_BANDS)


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
