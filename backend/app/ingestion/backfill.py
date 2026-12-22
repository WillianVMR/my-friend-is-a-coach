"""Backfill a development database from Intervals.icu, start to finish.

    docker compose exec backend python -m app.ingestion.backfill
    docker compose exec backend python -m app.ingestion.backfill --months 6

Through Compose it works on the local database whatever `.env` says. It first
prints which database it works on. Needs INTERVALS_API_KEY.

It does what the service offers as `POST /sync/backfill` followed by
`POST /sync/streams` until nothing is pending (spec 7.2): summaries, streams,
the laps of pool swims, our own numbers, each activity's load, then the daily series of load and
fitness. It is as safe to run again. The deployed service has no shell:
there, the two calls are the way.

It marks nothing as deleted that it was not told to accept. When stored
activities are missing from Intervals.icu it stops, changes nothing, and says
how many; if they really are gone, run it again with that number:

    docker compose exec backend python -m app.ingestion.backfill --accept-deletions 3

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
from app.auth.accounts import owner_athlete_id
from app.db.session import create_db_engine
from app.ingestion.dedup import count_duplicates
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.ingestion.laps import LapsAlreadyRunning, fetch_missing_laps
from app.ingestion.streams import BATCH_ACTIVITIES, StreamsAlreadyRunning, fetch_missing_streams
from app.ingestion.sync import (
    BACKFILL_MONTHS,
    AnotherAthletesKey,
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
    accept_deletions: int = 0,
    batch_activities: int = BATCH_ACTIVITIES,
) -> None:
    """The whole of it for the owner's athlete, whose key the environment's is."""
    with Session(engine) as session:
        whose = owner_athlete_id(session)
    done = run_backfill(
        engine, client, whose, now=clock(), months=months, accept_deletions=accept_deletions
    )
    athlete_id, result = done.athlete_id, done.result
    print(
        f"Last {months} months: {result.activities_created} activities new, "
        f"{result.activities_updated} changed, {result.activities_unchanged} unchanged, "
        f"{result.activities_deleted} marked deleted; "
        f"{result.stubs_skipped} without data, "
        f"{result.garmin_stubs} of them from Garmin Connect",
        file=out,
    )
    print(
        f"Wellness: {result.wellness_created} days new, {result.wellness_updated} changed, "
        f"{result.wellness_unchanged} unchanged",
        file=out,
    )
    with Session(engine) as session:
        print(
            f"Copies of another activity, set aside: {count_duplicates(session, athlete_id)}",
            file=out,
        )

    while True:
        batch = fetch_missing_streams(
            engine, client, athlete_id, now=clock(), max_activities=batch_activities
        )
        print(
            f"Streams: {batch.fetched} activities read, {batch.failed} refused, "
            f"{batch.pending} waiting",
            file=out,
        )
        # The second test cannot happen while this is the only batch running;
        # it is there so that nothing can make this loop spin.
        if batch.pending == 0 or batch.fetched + batch.failed == 0:
            break

    # The laps of pool swims (spec 7.2), as the streams.
    while True:
        laps = fetch_missing_laps(
            engine, client, athlete_id, now=clock(), max_activities=batch_activities
        )
        print(
            f"Laps: {laps.fetched} pool swims read, {laps.failed} refused, {laps.pending} waiting",
            file=out,
        )
        if laps.pending == 0 or laps.fetched + laps.failed == 0:
            break

    # Our own numbers, for every activity that has streams (spec 8).
    while True:
        numbers = compute_missing(engine, athlete_id)
        print(
            f"Numbers: {numbers.computed} activities computed, {numbers.pending} waiting", file=out
        )
        if numbers.pending == 0 or numbers.computed == 0:
            break

    # Each activity's load, from the numbers above and the FTP of its day.
    loads = rebuild_activity_loads(engine, athlete_id)
    print(f"Loads: {loads} activities written", file=out)

    # Load, fitness, fatigue and form per day, which follow from all of the above.
    daily = rebuild_daily_load(engine, athlete_id, now=clock())
    print(f"Daily load: {daily.days} days, {daily.written} rows written", file=out)


def _not_negative(text: str) -> int:
    number = int(text)
    if number < 0:
        raise argparse.ArgumentTypeError(f"{number} is less than 0")
    return number


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description="Backfill a development database.")
    parser.add_argument("--months", type=int, default=BACKFILL_MONTHS)
    parser.add_argument(
        "--accept-deletions",
        type=_not_negative,
        default=0,
        metavar="N",
        help="mark as deleted up to N stored activities missing from Intervals.icu; "
        "with more missing, or without this, it changes nothing and says how many",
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
                accept_deletions=arguments.accept_deletions,
            )
    except TooManyDeletions as refusal:
        # Counts only: the days it carries stay off a terminal that may be pasted.
        print(
            f"Backfill stopped: {refusal}. Nothing was changed. If they really are gone, "
            f"run it again with --accept-deletions {refusal.gone}.",
            file=sys.stderr,
        )
        return 1
    except AnotherAthletesKey as refusal:
        print(f"Backfill stopped: {refusal}. Nothing was changed.", file=sys.stderr)
        return 1
    except SyncAlreadyRunning, StreamsAlreadyRunning, LapsAlreadyRunning, ModelAlreadyRunning:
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
