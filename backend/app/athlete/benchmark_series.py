"""The series of a benchmark ride: its FTP and its watts, kept for as long as it runs
(step B2).

A benchmark (`app.methodology.benchmark_rides`) is ridden at the same watts every time, so
that heart rate at one power can be compared over months. The athlete starts a series; it
keeps the bike's FTP in force that day and the watts the steady part has on it, and every
ride of the series is made on that FTP, whatever the athlete's FTP is by then. The watts are
stored once, when it starts: the ride's file may change after, and then no ride is added to
the series, whose watts stay what was ridden. A changed FTP ends no series: it is only said.

A row is added when a series starts and ended when the athlete ends it or starts another.
Nothing else of it is ever changed, and none is deleted. One series at most is open for an
athlete and a benchmark, which the table holds too.

What is said of a series beside its row is worked out when read and stored nowhere, by the
pure functions below. The functions at the end read and write rows: every write locks the
athlete's row first, and the caller owns the transaction. A refusal is a fixed sentence
with no number and no full stop.
"""

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.inputs import Refused as Refused
from app.athlete.inputs import lock_athlete
from app.athlete.thresholds import BIKE, confirmed, in_force
from app.db.models import Athlete, BenchmarkSeries
from app.methodology.benchmark_rides import Benchmark, LoadedBenchmarks
from app.planner.model import Snapshot
from app.planner.targets import resolve

NO_FTP = "Confirm your FTP before you start a series"
NO_SERIES = "No series is running"

# What a screen says beside the button, before it is pressed.
NO_FTP_SENTENCE = f"{NO_FTP}."

RIDE_CHANGED_NOTE = (
    "The benchmark ride's numbers changed since this series was started."
    " Start a new series to add one."
)
FTP_MOVED_NOTE = (
    "Your FTP has changed since this series was started. The series keeps its watts;"
    " start a new one only if you want to compare from today's FTP."
)


# --- worked out when read ---------------------------------------------------------------------


def watts(benchmark: Benchmark, ftp: int) -> int:
    """The watts of the benchmark's steady step on `ftp`, whole (`app.planner.targets.resolve`)."""
    target = benchmark.steady.target
    resolved = resolve(target.anchor, target.range, Snapshot(ftp=ftp, lthr=None))
    if resolved is None:
        # The file's targets are all against FTP.
        raise ValueError("a benchmark's steady step is against ftp")
    # One value in the file, so both ends are the same.
    return resolved[0]


def ftp_moved(series: BenchmarkSeries, ftp_today: int | None) -> bool:
    """Whether the FTP in force today is not the series'. None in force counts as moved."""
    return series.ftp != ftp_today


def ride_changed(series: BenchmarkSeries, ride_sha256: str) -> bool:
    """Whether the benchmark's ride, as installed, is not the one the series was started with
    (`LoadedBenchmarks.ride_sha256`)."""
    return series.ride_sha256 != ride_sha256


def takes_a_ride(series: BenchmarkSeries, ride_sha256: str) -> bool:
    """Whether a ride of the series may be added to a week."""
    return series.ended_on is None and not ride_changed(series, ride_sha256)


def note(series: BenchmarkSeries, *, ftp_today: int | None, ride_sha256: str) -> str | None:
    """The one thing to say of an open series: that its ride changed, before that its FTP
    did. None for an ended one, and when neither is true."""
    if series.ended_on is not None:
        return None
    if ride_changed(series, ride_sha256):
        return RIDE_CHANGED_NOTE
    return FTP_MOVED_NOTE if ftp_moved(series, ftp_today) else None


# --- the rows ---------------------------------------------------------------------------------


def ftp_in_force(session: Session, athlete_id: uuid.UUID, today: date) -> int | None:
    """The bike's FTP in force today, or None."""
    held = in_force(confirmed(session, athlete_id, BIKE)["ftp"], today)
    # A confirmed FTP is always a whole number of watts (`app.athlete.thresholds.check`).
    return None if held is None else int(held.value)


def series(session: Session, athlete_id: uuid.UUID) -> Sequence[BenchmarkSeries]:
    """Every series of the athlete, newest first."""
    return session.scalars(
        select(BenchmarkSeries)
        .where(BenchmarkSeries.athlete_id == athlete_id)
        # Ids are UUIDv7, which follow the clock: they tell apart two of one day.
        .order_by(BenchmarkSeries.started_on.desc(), BenchmarkSeries.id.desc())
    ).all()


def open_series(
    session: Session, athlete_id: uuid.UUID, benchmark: Benchmark
) -> BenchmarkSeries | None:
    """The athlete's open series of the benchmark, or None."""
    return session.scalars(
        select(BenchmarkSeries).where(
            BenchmarkSeries.athlete_id == athlete_id,
            BenchmarkSeries.benchmark_id == benchmark.id,
            BenchmarkSeries.ended_on.is_(None),
        )
    ).one_or_none()


def ride_offered(
    session: Session, athlete_id: uuid.UUID, loaded: LoadedBenchmarks
) -> tuple[Benchmark, int] | None:
    """The loaded benchmark and the FTP its rides are made on, when a ride of the athlete's
    open series may be added to a week (`takes_a_ride`); None otherwise."""
    running = open_series(session, athlete_id, loaded.ride)
    if running is None or not takes_a_ride(running, loaded.ride_sha256):
        return None
    return loaded.ride, running.ftp


def start(
    session: Session, athlete: Athlete, benchmark: Benchmark, today: date, *, ride_sha256: str
) -> BenchmarkSeries:
    """Start a series on the bike's FTP in force today, ending the one that is open.

    `ride_sha256` is the hash of `benchmark` as loaded (`LoadedBenchmarks.ride_sha256`). An open
    series with that FTP and that hash is answered as it is, and nothing is written, so the
    same press twice stores one. Raises Refused, having written nothing, with no FTP in force.
    """
    lock_athlete(session, athlete)
    ftp = ftp_in_force(session, athlete.id, today)
    if ftp is None:
        raise Refused(NO_FTP)
    running = open_series(session, athlete.id, benchmark)
    if running is not None:
        if (running.ftp, running.ride_sha256) == (ftp, ride_sha256):
            return running
        _end(running, today)
        # Before the new row: the table takes one open series at a time.
        session.flush()
    started = BenchmarkSeries(
        athlete_id=athlete.id,
        benchmark_id=benchmark.id,
        ftp=ftp,
        steady_w=watts(benchmark, ftp),
        ride_sha256=ride_sha256,
        started_on=today,
    )
    session.add(started)
    session.flush()
    return started


def end(session: Session, athlete: Athlete, benchmark: Benchmark, today: date) -> None:
    """End the open series today. Raises Refused, having written nothing, when none is open."""
    lock_athlete(session, athlete)
    running = open_series(session, athlete.id, benchmark)
    if running is None:
        raise Refused(NO_SERIES)
    _end(running, today)


def _end(running: BenchmarkSeries, today: date) -> None:
    # Never before it started: a time zone changed since can put today a day back.
    running.ended_on = max(today, running.started_on)
