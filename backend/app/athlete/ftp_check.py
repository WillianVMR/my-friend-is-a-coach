"""How the FTP from shorter efforts would have stood over a year, as counts (step A5 of stage 5).

    docker compose exec backend python -m app.athlete.ftp_check

The numbers of the estimate from shorter efforts (`app.athlete.ftp`) were accepted by
the athlete on 2026-12-21, as built. This measures them on a database's stored curves,
the way spec 8.2's counts of 2026-12-01 were taken: each of the last 365 days with its
own 90 days, the best efforts of the rides of those days. It prints counts and
aggregates only, never a watt, a day or a ride: real rides are health data.

It reads, and writes nothing: one read-only transaction. It first prints the host and
the name of the database it reads. It asks nothing of Intervals.icu.

A local copy may stand at migration 0006, so it relies only on columns that exist
there, each named: `activity` (id, athlete_id, sport, local_date, indoor, deleted_at,
is_canonical, intervals_ftp, raw) and `activity_curve` (activity_id, kind,
durations, best_values). So it reads every stored power curve, of whatever formula
version, and the FTP in use on a day is the latest trainer ride's `intervals_ftp` on or
before it, the rides of a day ordered by the start Intervals.icu gave
(`raw.start_date_local`).
"""

import math
import sys
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import TextIO

from sqlalchemy import Engine, and_, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.orm import Session
from sqlalchemy.sql import column, table

from app.athlete.compute import POWER_CURVE
from app.athlete.curve import RideCurve, best_efforts, windows
from app.athlete.ftp import MARGIN_PERCENT, assess, estimate, shorter_estimate
from app.auth.accounts import owner_athlete_id
from app.db.session import create_db_engine
from app.settings import Settings, get_settings

# The days measured: today and the 364 before it.
DAYS = 365

# The bands of critical power over the best 20 minutes: steps of 0.02 from 0.90 to 1.10,
# each holding its lower end, worked out as fiftieths so that an edge is a whole number.
BAND_STEPS = 50
BAND_LOWEST = 45  # 0.90
BAND_HIGHEST = 55  # 1.10
BELOW_BANDS = "below 0.90"
ABOVE_BANDS = "1.10 and above"

# The tables as migration 0006 has them, with only the columns read. Not the models,
# which hold columns a copy at 0006 does not.
_activity = table(
    "activity",
    column("id"),
    column("athlete_id"),
    column("sport"),
    column("local_date"),
    column("indoor"),
    column("deleted_at"),
    column("is_canonical"),
    column("intervals_ftp"),
    column("raw", JSONB),
)
_curve = table(
    "activity_curve",
    column("activity_id"),
    column("kind"),
    column("durations"),
    column("best_values"),
)


@dataclass(frozen=True)
class Ride:
    """What the measure needs of one bike ride that counts."""

    day: date
    # Intervals.icu's local start, as text; orders the rides of a day. None when absent.
    start: str | None
    indoor: bool
    # Intervals.icu's FTP on the ride; None when it has none.
    intervals_ftp: int | None
    # The ride's stored power curve, watts by seconds; None when it has none.
    best: Mapping[int, float] | None


def band_names() -> list[str]:
    """Every band, in order, as the measure prints them."""
    inner = [
        f"{step / BAND_STEPS:.2f} to {(step + 1) / BAND_STEPS:.2f}"
        for step in range(BAND_LOWEST, BAND_HIGHEST)
    ]
    return [BELOW_BANDS, *inner, ABOVE_BANDS]


def band_of(critical_power: float, twenty_minutes: float) -> str:
    """The band of critical power over the best 20 minutes, each band holding its lower end."""
    step = math.floor(critical_power * BAND_STEPS / twenty_minutes)
    if step < BAND_LOWEST:
        return BELOW_BANDS
    if step >= BAND_HIGHEST:
        return ABOVE_BANDS
    return f"{step / BAND_STEPS:.2f} to {(step + 1) / BAND_STEPS:.2f}"


@dataclass
class Measured:
    """The counts of the measure, over `days` days."""

    days: int = 0
    # Days with a 20-minute estimate; with a fit that may stand alone; with both; with
    # the second only.
    twenty: int = 0
    shorter: int = 0
    both: int = 0
    only_shorter: int = 0
    # Where both exist: days by the band of critical power over the best 20 minutes.
    bands: dict[str, int] = field(default_factory=lambda: dict.fromkeys(band_names(), 0))
    # Days with no FTP in use: no trainer ride with one on or before the day.
    no_ftp: int = 0
    # Days the second estimate stands more than the margin above the FTP in use.
    shorter_above: int = 0
    # Days the rules propose, on each estimate, against the FTP in use.
    proposed_twenty: int = 0
    proposed_shorter: int = 0


def ftp_in_use(rides: Sequence[Ride], day: date) -> int | None:
    """The latest trainer ride's FTP on or before `day`, the rides of a day by their start."""
    held: tuple[date, str, int] | None = None
    for ride in rides:
        if not ride.indoor or ride.intervals_ftp is None or ride.intervals_ftp <= 0:
            continue
        if ride.day > day:
            continue
        key = (ride.day, ride.start or "", ride.intervals_ftp)
        if held is None or key[:2] >= held[:2]:
            held = key
    return held[2] if held is not None else None


def measure(rides: Sequence[Ride], today: date) -> Measured:
    """The counts over the `DAYS` days that end `today`, each with its own 90 days."""
    found = Measured()
    curves = [ride for ride in rides if ride.best is not None]
    for back in range(DAYS - 1, -1, -1):
        day = today - timedelta(days=back)
        period = windows(day)[0]
        efforts = best_efforts(
            RideCurve(day=ride.day, best=ride.best)
            for ride in curves
            if ride.best is not None and period.holds(ride.day)
        )
        first = estimate(efforts)
        second = shorter_estimate(efforts)
        ftp = ftp_in_use(rides, day)
        found.days += 1
        found.twenty += first is not None
        found.shorter += second is not None
        found.both += first is not None and second is not None
        found.only_shorter += first is None and second is not None
        if first is not None and second is not None:
            # The cross-check's critical power is the same fit's.
            found.bands[band_of(second.critical_power, first.effort.watts)] += 1
        if ftp is None:
            found.no_ftp += 1
            continue
        assessment = assess(efforts, ftp)
        if second is not None:
            # More than the margin above, decided as `assess` decides it.
            found.shorter_above += _above(second.value, ftp)
        if assessment.verdict == "proposed":
            if assessment.basis == "twenty_minutes":
                found.proposed_twenty += 1
            else:
                found.proposed_shorter += 1
    return found


def _above(value: int, ftp: int) -> bool:
    return 100 * (value - ftp) > MARGIN_PERCENT * ftp


def read_rides(connection: Connection, athlete_id: uuid.UUID | None) -> list[Ride]:
    """The athlete's bike rides that count, with their power curves where stored. Named columns of
    migration 0006 only."""
    start = _activity.c.raw["start_date_local"].astext
    rows = connection.execute(
        select(
            _activity.c.local_date,
            start,
            _activity.c.indoor,
            _activity.c.intervals_ftp,
            _curve.c.durations,
            _curve.c.best_values,
        )
        .select_from(
            _activity.outerjoin(
                _curve,
                and_(_curve.c.activity_id == _activity.c.id, _curve.c.kind == POWER_CURVE),
            )
        )
        .where(
            _activity.c.athlete_id == athlete_id,
            _activity.c.sport == "bike",
            _activity.c.is_canonical.is_(True),
            _activity.c.deleted_at.is_(None),
        )
    )
    return [
        Ride(
            day=day,
            start=started,
            indoor=bool(indoor),
            intervals_ftp=ftp,
            best=dict(zip(durations, best_values, strict=True)) if durations is not None else None,
        )
        for day, started, indoor, ftp, durations, best_values in rows
    ]


def run_measure(engine: Engine, *, today: date, out: TextIO) -> Measured:
    """Print the counts of the owner's athlete, and answer them. `main` has printed the
    database first."""
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        with Session(connection) as session:
            athlete_id = owner_athlete_id(session)
            rides = read_rides(connection, athlete_id)
        connection.rollback()
    found = measure(rides, today)
    _print(found, rides, out)
    return found


def _print(found: Measured, rides: Iterable[Ride], out: TextIO) -> None:
    with_curve = sum(1 for ride in rides if ride.best is not None)
    lines = [
        f"Rides with a power curve: {with_curve}",
        f"Days measured, each with its own 90 days: {found.days}",
        f"Days with a 20-minute estimate: {found.twenty}",
        f"Days with a fit that may stand alone: {found.shorter}",
        f"Days with both: {found.both}",
        f"Days with the estimate from shorter efforts only: {found.only_shorter}",
        "Days with both, by critical power over the best 20 minutes:",
        *(f"  {name}: {count}" for name, count in found.bands.items()),
        f"Days with no FTP in use: {found.no_ftp}",
        f"Days the estimate from shorter efforts stands above the FTP in use by the margin:"
        f" {found.shorter_above}",
        f"Days proposed on the best 20 minutes: {found.proposed_twenty}",
        f"Days proposed on shorter efforts: {found.proposed_shorter}",
    ]
    for line in lines:
        print(line, file=out)


def main(*, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    # Host and database name only, before connecting: the URL also holds a password.
    target = make_url(settings.database_url.get_secret_value())
    print(f"Database: {target.database} on {target.host}", flush=True)
    engine = create_db_engine(settings)
    try:
        run_measure(engine, today=date.today(), out=sys.stdout)
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
