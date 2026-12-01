"""Backfill a development database from Intervals.icu, start to finish.

    docker compose exec backend python -m app.ingestion.backfill
    docker compose exec backend python -m app.ingestion.backfill --months 6

Through Compose it works on the local database whatever `.env` says. It first
prints which database it works on. Needs INTERVALS_API_KEY.

It does what the service offers as `POST /sync/backfill` followed by
`POST /sync/streams` until nothing is pending (spec 7.2): summaries, streams,
our own numbers, each activity's load, then the daily series of load and
fitness. It is as safe to run again. The deployed service has no shell:
there, the two calls are the way.

Like the connection check, it reports counts only, never a person's name or a
measurement.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import TextIO

from sqlalchemy import Engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.compute import ModelAlreadyRunning, compute_missing
from app.athlete.daily import rebuild_daily_load
from app.db.session import create_db_engine
from app.ingestion.dedup import count_duplicates
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.streams import BATCH_ACTIVITIES, StreamsAlreadyRunning, fetch_missing_streams
from app.ingestion.sync import (
    BACKFILL_MONTHS,
    SyncAlreadyRunning,
    TooManyDeletions,
    run_backfill,
)
from app.settings import Settings, get_settings


def backfill_to_the_end(
    engine: Engine,
    client: IntervalsClient,
    *,
    clock: Callable[[], datetime],
    out: TextIO,
    months: int = BACKFILL_MONTHS,
    confirm_deletions: bool = False,
    batch_activities: int = BATCH_ACTIVITIES,
) -> None:
    result = run_backfill(
        engine, client, now=clock(), months=months, confirm_deletions=confirm_deletions
    )
    print(
        f"Last {months} months: {result.activities_created} activities new, "
        f"{result.activities_updated} changed, {result.activities_unchanged} unchanged, "
        f"{result.activities_deleted} marked deleted; "
        f"{result.stubs_skipped} without data (Strava import)",
        file=out,
    )
    print(
        f"Wellness: {result.wellness_created} days new, {result.wellness_updated} changed, "
        f"{result.wellness_unchanged} unchanged",
        file=out,
    )
    with Session(engine) as session:
        print(f"Copies of another activity, set aside: {count_duplicates(session)}", file=out)

    while True:
        batch = fetch_missing_streams(engine, client, now=clock(), max_activities=batch_activities)
        print(
            f"Streams: {batch.fetched} activities read, {batch.failed} refused, "
            f"{batch.pending} waiting",
            file=out,
        )
        # The second test cannot happen while this is the only batch running;
        # it is there so that nothing can make this loop spin.
        if batch.pending == 0 or batch.fetched + batch.failed == 0:
            break

    # Our own numbers, for every activity that has streams (spec 8).
    while True:
        numbers = compute_missing(engine)
        print(
            f"Numbers: {numbers.computed} activities computed, {numbers.pending} waiting", file=out
        )
        if numbers.pending == 0 or numbers.computed == 0:
            break

    # Each activity's load, from the numbers above and the FTP of its day.
    loads = rebuild_activity_loads(engine)
    print(f"Loads: {loads} activities written", file=out)

    # Load, fitness, fatigue and form per day, which follow from all of the above.
    daily = rebuild_daily_load(engine, now=clock())
    print(f"Daily load: {daily.days} days, {daily.written} rows written", file=out)


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description="Backfill a development database.")
    parser.add_argument("--months", type=int, default=BACKFILL_MONTHS)
    parser.add_argument(
        "--confirm-deletions",
        action="store_true",
        help="mark activities deleted even when much of the stored history is missing",
    )
    arguments = parser.parse_args(argv)

    settings = settings or get_settings()
    # Host and database name only: the URL also holds a password.
    target = make_url(settings.database_url.get_secret_value())
    print(f"Database: {target.database} on {target.host}", flush=True)

    engine = create_db_engine(settings)
    try:
        with IntervalsClient.from_settings(settings) as client:
            backfill_to_the_end(
                engine,
                client,
                clock=lambda: datetime.now(UTC),
                out=sys.stdout,
                months=arguments.months,
                confirm_deletions=arguments.confirm_deletions,
            )
    except TooManyDeletions as refusal:
        print(
            f"Backfill stopped: {refusal}. Nothing was changed. If they really are gone, "
            "run it again with --confirm-deletions.",
            file=sys.stderr,
        )
        return 1
    except SyncAlreadyRunning, StreamsAlreadyRunning, ModelAlreadyRunning:
        print("Backfill stopped: the same work is already running elsewhere", file=sys.stderr)
        return 1
    except IntervalsError as error:
        # What was stored before the failure stays; running it again carries on.
        print(f"Backfill stopped: {error}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
