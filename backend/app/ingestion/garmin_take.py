"""Take a workout from Garmin, only when it is not here with its recording (spec 7.8).

`sort_out` counts what became of the workouts Garmin lists, and `wanted` answers which of
them are worth their download, by the same rule. `take_file` stores what one file recorded,
and `after_taking` brings the numbers up to date once a run's files are in. Nothing here asks
Garmin for anything (`app.ingestion.garmin`).
"""

import logging
import uuid
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import Engine, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.compute import ModelAlreadyRunning, compute_missing
from app.athlete.daily import rebuild_daily_load
from app.db.models import Activity, Athlete, GarminUnread
from app.ingestion import reading
from app.ingestion.dedup import MAX_START_GAP, mark_duplicates, share_enough
from app.ingestion.fit import NotAnActivityFile
from app.ingestion.garmin import ListedActivity
from app.ingestion.origin import GARMIN
from app.ingestion.recordings import store_recording
from app.ingestion.streams import without_recording
from app.ingestion.sync import hold_the_sync_lock

logger = logging.getLogger("app.ingestion")

# What Garmin's name for the change from one sport to the next holds. Its names for these legs
# are not confirmed (**Verify**): `app.ingestion.garmin_check` counts the legs by type.
_TRANSITION = "transition"

# Why a workout cannot become an activity: the reader's reasons, and the fetch's own.
# `reader_fault` is a fault of ours, not of the file; `not_answered` a file Garmin never gave.
type Unread = Literal[
    "no_file",
    "not_fit",
    "damaged",
    "not_an_activity",
    "no_recording",
    "too_large",
    "not_one_file",
    "in_the_future",
    "reader_fault",
    "not_answered",
]
# What became of a file. `busy`: a sync is running, and nothing was written or remembered.
type Taken = Literal["stored", "busy"] | Unread


@dataclass(frozen=True)
class Sorted:
    """What became of the workouts of a list, each in one place."""

    # The ids to download, newest first.
    wanted: tuple[int, ...]
    # Covered by stored training that holds its recording, or may.
    here_already: int
    # Taken before, hidden or not.
    from_garmin: int
    # Remembered as ones that cannot be read.
    unread: int


def wanted(
    session: Session, athlete_id: uuid.UUID, listed: Sequence[ListedActivity], *, now: datetime
) -> list[int]:
    """The ids of the workouts to download, newest first: what `sort_out` says is wanted.

    One that is here without its recording is among them.
    """
    return list(sort_out(session, athlete_id, listed, now=now).wanted)


def sort_out(
    session: Session, athlete_id: uuid.UUID, listed: Sequence[ListedActivity], *, now: datetime
) -> Sorted:
    """Which workouts to download, and how many of the others are here or cannot be.

    Never a leg's: the file of the whole workout holds them all. One taken before is left
    out, hidden or not, and so is one whose file could not be read, and one that a stored
    activity covers: it shares enough of its time, or starts with it and shares some. An
    activity marked deleted covers nothing, and neither does one known to hold no recording,
    since Garmin's file has what it lacks. One whose recording was not asked for yet covers.

    A leg, a workout typed by hand, one with no length and one that starts too far ahead are
    in no count.
    """
    workouts = {
        one.garmin_id: one
        for one in listed
        if one.parent_id is None
        and not one.manual
        and one.elapsed_seconds
        and one.start <= now + reading.AHEAD
    }
    taken, unread = _known(session, athlete_id, list(workouts))
    candidates = [one for one in workouts.values() if one.garmin_id not in taken | unread]
    if not candidates:
        return Sorted((), 0, len(taken), len(unread))
    legs: dict[int, list[ListedActivity]] = {}
    for one in listed:
        # Our reader drops transitions and Intervals.icu holds none: no use waiting for one.
        if (
            one.parent_id is not None
            and one.elapsed_seconds
            and _TRANSITION not in one.type_key.lower()
        ):
            legs.setdefault(one.parent_id, []).append(one)
    # A leg covers less than the whole: with every leg here so is the workout, while a long
    # ride alone would cover most of a workout whose short run is missing.
    parts = {one.garmin_id: legs.get(one.garmin_id) or [one] for one in candidates}
    covered = _covered(session, athlete_id, [part for each in parts.values() for part in each])
    missing = tuple(
        one.garmin_id
        for one in sorted(candidates, key=lambda one: (one.start, one.garmin_id), reverse=True)
        if not all(covered(part) for part in parts[one.garmin_id])
    )
    return Sorted(missing, len(candidates) - len(missing), len(taken), len(unread))


def _known(
    session: Session, athlete_id: uuid.UUID, garmin_ids: Sequence[int]
) -> tuple[set[int], set[int]]:
    """Those already taken, hidden or not, and of the others those that cannot be read."""
    # The id before the colon, whole: 12 is not 123.
    named = func.split_part(Activity.origin_id, ":", 1)
    found = session.scalars(
        select(named).where(
            Activity.athlete_id == athlete_id,
            Activity.origin == GARMIN,
            named.in_([str(one) for one in garmin_ids]),
        )
    )
    remembered = session.scalars(
        select(GarminUnread.garmin_id).where(
            GarminUnread.athlete_id == athlete_id, GarminUnread.garmin_id.in_(garmin_ids)
        )
    )
    taken = {int(one) for one in found}
    return taken, set(remembered) - taken


def _covered(
    session: Session, athlete_id: uuid.UUID, parts: Sequence[ListedActivity]
) -> Callable[[ListedActivity], bool]:
    """Whether a stored activity covers one of these, whatever its sport.

    It shares enough of its time, or starts within `MAX_START_GAP` of it and shares some. One
    known to hold no recording covers nothing (`streams.without_recording`).
    """
    # Nothing that starts further from them than the longest of them lasts can cover one.
    reach = max(timedelta(seconds=one.elapsed_seconds or 0) for one in parts) + MAX_START_GAP
    stored = session.execute(
        select(Activity.start_time, Activity.elapsed_seconds, Activity.moving_seconds).where(
            Activity.athlete_id == athlete_id,
            Activity.deleted_at.is_(None),
            ~without_recording(),
            Activity.start_time >= min(one.start for one in parts) - reach,
            Activity.start_time <= max(one.start for one in parts) + reach,
        )
    ).all()

    def covered(part: ListedActivity) -> bool:
        part_seconds = part.elapsed_seconds or 0
        part_end = part.start + timedelta(seconds=part_seconds)
        for start, elapsed, moving in stored:
            seconds = elapsed or moving
            # The length in Garmin's list is not always the file's, so one that starts with a
            # stored one is the same whatever the lengths. Of 5 workouts with no match in 90
            # days (2026-12-23), 4 (3 pool swims, 1 run) were stored ones that started within
            # 5 minutes, with lengths 20% or more apart; 1 was truly missing.
            if abs(start - part.start) <= MAX_START_GAP and (
                # With no length there is only when it started to go by.
                not seconds
                or min(start + timedelta(seconds=seconds), part_end) > max(start, part.start)
            ):
                return True
            if seconds and share_enough(start, seconds, part.start, part_seconds):
                return True
        return False

    return covered


def take_file(
    engine: Engine, athlete_id: uuid.UUID, garmin_id: int, data: bytes | None, *, now: datetime
) -> Taken:
    """Store what the file of one workout recorded, one activity a sport, and mark the copies.

    `data` is the file as Garmin sent it. The whole file is stored or none of it, and the same
    file twice writes nothing. One that cannot become an activity is remembered. The caller
    runs `after_taking` once when its files are in.

    None is for a caller that is sure the workout has no file: it is given up at once. The fetch
    never passes it, since an address of Garmin's that changed would answer 404 for every file:
    it gives one up by a rule of its own (`app.ingestion.garmin_fetch`).
    """
    if data is None:
        return _remembered(engine, athlete_id, garmin_id, "no_file", now)
    with Session(engine) as session:
        timezone = session.scalars(select(Athlete.timezone).where(Athlete.id == athlete_id)).one()
    fault: str | None = None
    try:
        _, recordings = reading.read_file(data, timezone)
    except NotAnActivityFile as refused:
        return _remembered(engine, athlete_id, garmin_id, refused.reason, now)
    except MemoryError:
        # The server's trouble, not the file's: the workout is still wanted.
        raise
    except Exception as error:
        fault = type(error).__name__
    # Out here, so that what the reader raised, which may hold what the athlete trained, is not
    # carried along by a failure to remember. A file it breaks on would stop every fetch at the
    # same workout.
    if fault is not None:
        logger.error("The file of a Garmin workout could not be read: %s", fault)
        return _remembered(engine, athlete_id, garmin_id, "reader_fault", now)
    if any(recording.start > now + reading.AHEAD for recording in recordings):
        return _remembered(engine, athlete_id, garmin_id, "in_the_future", now)
    with Session(engine) as session, session.begin():
        # As for an upload: a reconciliation would mark the copies from what it read before.
        if not hold_the_sync_lock(session, athlete_id):
            return "busy"
        athlete = session.get_one(Athlete, athlete_id)
        created = [
            store_recording(
                session,
                athlete,
                recording,
                origin=GARMIN,
                origin_id=f"{garmin_id}:{place}",
                now=now,
            )[1]
            for place, recording in enumerate(recordings, start=1)
        ]
        if any(created):
            session.flush()
            mark_duplicates(session, athlete_id)
    return "stored"


def _remembered(
    engine: Engine, athlete_id: uuid.UUID, garmin_id: int, reason: Unread, now: datetime
) -> Unread:
    with Session(engine) as session, session.begin():
        remember_unread(session, athlete_id, garmin_id, reason, now=now)
    return reason


def remember_unread(
    session: Session, athlete_id: uuid.UUID, garmin_id: int, reason: Unread, *, now: datetime
) -> None:
    """Remember a workout as one not to download again, a file never received among them.

    One remembered already stays as it was. The caller owns the transaction.
    """
    session.execute(
        insert(GarminUnread)
        .values(athlete_id=athlete_id, garmin_id=garmin_id, reason=reason, tried_at=now)
        .on_conflict_do_nothing(index_elements=["athlete_id", "garmin_id"])
    )


def after_taking(engine: Engine, athlete_id: uuid.UUID, *, now: datetime) -> None:
    """One bounded batch of our numbers, then the loads and the daily series that follow.

    Once after a run's files, as after a sync. What the batch leaves, or another that is
    running, the next one works out.
    """
    with suppress(ModelAlreadyRunning):
        compute_missing(engine, athlete_id)
    rebuild_activity_loads(engine, athlete_id)
    rebuild_daily_load(engine, athlete_id, now=now)
