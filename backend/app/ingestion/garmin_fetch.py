"""One run of the fetch from Garmin (spec 7.8).

`fetch_once` lists the last days' workouts, fills the daily values Intervals.icu gave none of,
takes a few of the files that are not here, and brings the numbers up to date. It holds no
database connection while Garmin is asked, sends nothing twice, and writes one row of
`garmin_fetch`, which only this module writes. All else is stored by `app.ingestion.garmin_take`
and `app.ingestion.garmin_days`. It erases and hides nothing and marks nothing as gone:
what a run could not do, a later one finds in its own list.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from sqlalchemy import Engine, func, or_, select, update
from sqlalchemy.orm import Session

from app.athlete.thresholds import today_of
from app.db.locks import try_lock
from app.db.models import Athlete, GarminFetch
from app.ingestion.garmin import ErrorKind, GarminError, GarminReads, ListedActivity
from app.ingestion.garmin_days import Filled, days_from, days_to_ask, fill_days
from app.ingestion.garmin_take import Sorted, after_taking, remember_unread, sort_out, take_file
from app.ingestion.sync import hold_the_sync_lock

# Most files asked for in one run: a default no source backs.
FILES_A_RUN = 3
# How many days are listed, today among them: a default no source backs.
LOOK_BACK_DAYS = 14
# How long after its end a workout is left to come from Intervals.icu: a default no source backs.
SETTLED_AFTER = timedelta(hours=3)
# The most one file may take: a default no source backs.
FILE_SECONDS = 30.0
# When it is too late to begin a file, on the caller's clock: a default no source backs.
NO_FILE_AFTER_SECONDS = 75.0
# On how many UTC dates Garmin may not give a file before it is given up: a default no source backs.
GIVEN_UP_AFTER_DAYS = 3
# The least time from the first of those stops to the last: a default no source backs.
GIVEN_UP_OVER = timedelta(hours=48)
# How long a run with no end keeps the next from beginning: a default no source backs.
RUNS_APART = timedelta(minutes=5)

# How a run ended. The check on `garmin_fetch.ended` holds the same.
type Ended = Literal[
    "done", "busy", "out_of_time", "rate_limited", "unauthorized", "unreachable", "other"
]


def fetch_once(
    engine: Engine,
    account_id: uuid.UUID,
    athlete_id: uuid.UUID,
    reads: GarminReads,
    *,
    now: datetime,
    elapsed: Callable[[], float],
    refused: Callable[[], None],
) -> Ended | None:
    """One run: the list, the daily values, the files, the numbers.

    None when a run began less than five minutes ago and has not ended. `elapsed` is the seconds
    since the caller began, which has its own time to keep to. `refused` is called once, when
    Garmin limits a request or refuses the token, before anything else of ours runs: a fault of
    ours after it, or a host that cuts the request, must not leave that token to be used again.
    What is not Garmin's fault leaves here, and the row then stays without an end.
    """
    before = elapsed()
    run_id = _begin(engine, account_id, now)
    if run_id is None:
        return None
    run = _Run(engine, run_id, account_id, athlete_id, reads, now, elapsed, refused)

    def end(ended: Ended, **counts: int) -> Ended:
        ended_at = now + timedelta(seconds=elapsed() - before)
        _write(engine, run_id, ended=ended, ended_at=ended_at, **counts)
        return ended

    with Session(engine) as session:
        today = today_of(session.get_one(Athlete, athlete_id), now)
    first = today - timedelta(days=LOOK_BACK_DAYS - 1)
    try:
        listed = reads.activities(first, today)
    except GarminError as error:
        return end(_refusal(run, error) or _code(error.kind))
    found = _sorted(run, listed)
    _write(engine, run_id, **_counts(found))

    ended, filled = _fill_the_days(run, first, today)
    added = 0
    if ended is None:
        ended, added = _take_the_files(run, listed, found.wanted)
    if added or filled.resting_changed:
        after_taking(engine, athlete_id, now=now)

    left = _sorted(run, listed)
    return end(
        ended, **_counts(left), waiting=len(left.wanted), added=added, days_filled=filled.days
    )


def last_fetch(session: Session, account_id: uuid.UUID) -> GarminFetch | None:
    """The account's newest run, whether it ended or not."""
    return session.scalars(
        select(GarminFetch)
        .where(GarminFetch.account_id == account_id)
        .order_by(GarminFetch.began_at.desc(), GarminFetch.id.desc())
        .limit(1)
    ).one_or_none()


@dataclass(frozen=True)
class _Run:
    """What every part of one run works with."""

    engine: Engine
    id: uuid.UUID
    account_id: uuid.UUID
    athlete_id: uuid.UUID
    reads: GarminReads
    now: datetime
    elapsed: Callable[[], float]
    refused: Callable[[], None]


def _begin(engine: Engine, account_id: uuid.UUID, now: datetime) -> uuid.UUID | None:
    """Write down a run about to be made; its id, or None when another is under way."""
    with Session(engine) as session, session.begin():
        if not try_lock(session, "garmin-fetch", account_id):
            return None
        last = last_fetch(session, account_id)
        if last is not None and last.ended is None and now - last.began_at < RUNS_APART:
            return None
        row = GarminFetch(account_id=account_id, began_at=now)
        session.add(row)
        session.flush()
        return row.id


def _write(engine: Engine, run_id: uuid.UUID, **values: object) -> None:
    with Session(engine) as session, session.begin():
        session.execute(update(GarminFetch).where(GarminFetch.id == run_id).values(**values))


def _sorted(run: _Run, listed: Sequence[ListedActivity]) -> Sorted:
    with Session(run.engine) as session:
        return sort_out(session, run.athlete_id, listed, now=run.now)


def _counts(found: Sorted) -> dict[str, int]:
    return {
        "listed": len(found.wanted) + found.here_already + found.from_garmin + found.unread,
        "here_already": found.here_already,
        "from_garmin": found.from_garmin,
        "unread": found.unread,
    }


def _code(kind: ErrorKind) -> Ended:
    return "other" if kind == "too_large" else kind


def _refusal(run: _Run, error: GarminError) -> Ended | None:
    """The code of a limit or of a token refused, once the caller was told; None for another."""
    if error.kind == "rate_limited" or error.kind == "unauthorized":
        run.refused()
        return error.kind
    return None


def _fill_the_days(run: _Run, first: date, last: date) -> tuple[Ended | None, Filled]:
    """Fill the daily values that are missing. A code when Garmin wants nothing more asked.

    Any other failed read, and a sync that is running, leave the days to a later run.
    """
    nothing = Filled(days=0, resting_changed=False)
    with Session(run.engine) as session:
        days = days_to_ask(session, run.athlete_id, first, last)
    if not days:
        return None, nothing
    span = days[0], days[-1]
    try:
        told = days_from(
            run.reads.sleep(*span), run.reads.hrv(*span), run.reads.summary_resting(*span)
        )
    except GarminError as error:
        return _refusal(run, error), nothing
    with Session(run.engine) as session, session.begin():
        if not hold_the_sync_lock(session, run.athlete_id):
            return None, nothing
        athlete = session.get_one(Athlete, run.athlete_id)
        return None, fill_days(session, athlete, told, now=run.now)


def _take_the_files(
    run: _Run, listed: Sequence[ListedActivity], wanted: Sequence[int]
) -> tuple[Ended, int]:
    """Take the files that are due, a few at most. How the run ends, and how many were stored.

    One too large is remembered at once. A limit or a refused token ends the run, and holds
    nothing against the file. Any other answer that gives no file ends the files and is written
    down as a stop at that one (`_stop_at`), which one such day by itself never gives up: a day
    on which Garmin refuses every file loses none. A fault of ours at the storing is a stop too,
    never counted against the file, and leaves here.
    """
    added = 0
    for asked, garmin_id in enumerate(_due(run, listed, wanted)):
        if asked == FILES_A_RUN:
            break
        if run.elapsed() >= NO_FILE_AFTER_SECONDS:
            return "out_of_time", added
        try:
            data = run.reads.activity_file(garmin_id, within=FILE_SECONDS)
        except GarminError as error:
            if (ended := _refusal(run, error)) is not None:
                return ended, added
            if error.kind != "too_large":
                _stop_at(run, garmin_id, "not_answered")
                return "unreachable", added
            with Session(run.engine) as session, session.begin():
                remember_unread(session, run.athlete_id, garmin_id, "too_large", now=run.now)
            continue
        if data is None:
            # A 404: an address of Garmin's that changed would answer it for every file.
            _stop_at(run, garmin_id, "no_file")
            return "unreachable", added
        try:
            taken = take_file(run.engine, run.athlete_id, garmin_id, data, now=run.now)
        except MemoryError:
            # The server's trouble: nothing is held against the file.
            raise
        except Exception:
            # A fault of ours: the file goes last next time, and is never given up for it.
            with Session(run.engine) as session, session.begin():
                _mark_the_stop(session, run, garmin_id)
            raise
        if taken == "busy":
            return "busy", added
        # Any other answer is a file that cannot be read, which `take_file` remembered.
        if taken == "stored":
            added += 1
    return "done", added


def _due(run: _Run, listed: Sequence[ListedActivity], wanted: Sequence[int]) -> list[int]:
    """The wanted workouts that ended long enough ago, newest first.

    Those an earlier run stopped at go last, the one stopped at longest ago first, so that they
    take turns and none keeps a good file back.
    """
    ends = {
        one.garmin_id: one.start + timedelta(seconds=one.elapsed_seconds or 0) for one in listed
    }
    due = [one for one in wanted if ends[one] + SETTLED_AFTER <= run.now]
    with Session(run.engine) as session:
        found = session.execute(
            select(GarminFetch.stopped_at, func.max(GarminFetch.began_at).label("last"))
            .where(
                GarminFetch.account_id == run.account_id,
                GarminFetch.stopped_at.in_(due),
                GarminFetch.began_at >= run.now - timedelta(days=LOOK_BACK_DAYS),
            )
            .group_by(GarminFetch.stopped_at)
        )
        stopped = {row.stopped_at: row.last for row in found}
    return [one for one in due if one not in stopped] + sorted(
        (one for one in due if one in stopped), key=lambda one: stopped[one]
    )


def _mark_the_stop(session: Session, run: _Run, garmin_id: int) -> None:
    session.execute(
        update(GarminFetch).where(GarminFetch.id == run.id).values(stopped_at=garmin_id)
    )


def _stop_at(run: _Run, garmin_id: int, reason: Literal["no_file", "not_answered"]) -> None:
    """Write down the file Garmin did not give, and give it up once that was on enough days, far
    enough apart: three dates can lie within 27 hours, and giving up is for good.

    `reason` is what this last answer makes of it, and what is remembered when it is given up.
    Of the earlier runs only those that ended `unreachable` count: one a fault of ours stopped
    at the file has no end.
    """
    with Session(run.engine) as session, session.begin():
        _mark_the_stop(session, run, garmin_id)
        began = session.scalars(
            select(GarminFetch.began_at).where(
                GarminFetch.account_id == run.account_id,
                GarminFetch.stopped_at == garmin_id,
                or_(GarminFetch.id == run.id, GarminFetch.ended == "unreachable"),
            )
        ).all()
        dates = {at.astimezone(UTC).date() for at in began}
        if len(dates) >= GIVEN_UP_AFTER_DAYS and run.now - min(began) >= GIVEN_UP_OVER:
            remember_unread(session, run.athlete_id, garmin_id, reason, now=run.now)
