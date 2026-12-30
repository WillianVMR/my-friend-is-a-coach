"""Fetch the streams of activities that do not have them yet (spec 6 and 7.2).

A batch works for one athlete, the one it is handed. It takes one activity at a
time, each in its own transaction: memory stays flat whatever the length of the
history (spec 5.4), and a batch that is cut off, by an error or by the host
restarting, loses only the activity it was working on. What is left to do is
read from the activity rows, so there is no cursor to keep.

A batch is bounded in activities and in time, because the host may cut a long
request (spec 5.4). The caller repeats it until nothing is pending.
"""

import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, Engine, and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.locks import try_lock
from app.db.models import Activity, ActivityStream
from app.ingestion import schemas
from app.ingestion.encoding import encode_samples
from app.ingestion.intervals import IntervalsClient, IntervalsRequestError
from app.ingestion.origin import INTERVALS

# The streams that are kept, by Intervals.icu's name and by ours (spec 6).
# Everything else is left behind on purpose: nothing uses torque or temperature,
# and positions show where the athlete lives and trains.
CHANNELS = {
    "time": "time",
    "watts": "power",
    "heartrate": "heart_rate",
    "cadence": "cadence",
    "velocity_smooth": "speed",
    "distance": "distance",
    "altitude": "altitude",
}

BATCH_ACTIVITIES = 50
BATCH_SECONDS = 20.0

_LOCK_NAME = "intervals-streams"


@dataclass(frozen=True)
class StreamsResult:
    # Activities whose streams were read, including those that have none.
    fetched: int = 0
    # Activities whose streams Intervals.icu refused; see Activity.streams_error.
    failed: int = 0
    # Activities still waiting after this batch.
    pending: int = 0


class StreamsAlreadyRunning(Exception):
    """Another batch is fetching the same athlete's streams."""


def fetch_missing_streams(
    engine: Engine,
    client: IntervalsClient,
    athlete_id: uuid.UUID | None,
    *,
    now: datetime,
    max_activities: int = BATCH_ACTIVITIES,
    max_seconds: float = BATCH_SECONDS,
    monotonic: Callable[[], float] = time.monotonic,
) -> StreamsResult:
    """Fetch one athlete's streams, newest activity first, until the batch is full or none is left.

    None, before the first sync made an athlete, has nothing to fetch.

    A failure that is not about one activity (network, key, rate limit) ends
    the batch by raising; the activities done before it stay done.
    """
    started = monotonic()
    fetched = failed = 0
    while fetched + failed < max_activities:
        # At least one activity per batch, however slow the first one was.
        if fetched + failed > 0 and monotonic() - started >= max_seconds:
            break
        with Session(engine) as session, session.begin():
            # Held for this one activity, and released by PostgreSQL itself if
            # the process dies. Two batches never work on the same activity.
            if not try_lock(session, _LOCK_NAME, athlete_id):
                raise StreamsAlreadyRunning
            activity = session.scalars(
                select(Activity)
                .where(Activity.athlete_id == athlete_id, *to_fetch())
                .order_by(Activity.start_time.desc(), Activity.id.desc())
                .limit(1)
            ).one_or_none()
            # The query asks for Intervals.icu's alone, which have an id there; said
            # again for the type checker.
            if activity is None or activity.intervals_id is None:
                break
            try:
                streams = client.get_activity_streams(activity.intervals_id, types=list(CHANNELS))
            except IntervalsRequestError as error:
                # Refused for this activity alone. Remember the status, never
                # anything the reply said, and move on to the next one.
                activity.streams_error = f"HTTP {error.status_code}"
                failed += 1
                continue
            _store(session, activity, streams)
            activity.streams_fetched_at = now
            # Whatever was computed from the old streams is due again.
            activity.model_version = None
            fetched += 1

    with Session(engine) as session:
        return StreamsResult(
            fetched=fetched, failed=failed, pending=count_pending(session, athlete_id)
        )


def count_pending(session: Session, athlete_id: uuid.UUID | None) -> int:
    """How many of the athlete's activities are still waiting for their streams."""
    return session.scalars(
        select(func.count())
        .select_from(Activity)
        .where(Activity.athlete_id == athlete_id, *to_fetch())
    ).one()


def count_refused(session: Session, athlete_id: uuid.UUID | None) -> int:
    """How many of the athlete's activities had their streams refused by Intervals.icu."""
    return session.scalars(
        select(func.count())
        .select_from(Activity)
        .where(
            Activity.athlete_id == athlete_id,
            Activity.origin == INTERVALS,
            Activity.deleted_at.is_(None),
            Activity.streams_error.is_not(None),
        )
    ).one()


def to_fetch() -> tuple[ColumnElement[bool], ...]:
    """Still to fetch, of whichever athlete: an activity of Intervals.icu, its streams not
    read yet, and not refused."""
    return (
        Activity.origin == INTERVALS,
        Activity.deleted_at.is_(None),
        Activity.streams_fetched_at.is_(None),
        Activity.streams_error.is_(None),
    )


def without_recording() -> ColumnElement[bool]:
    """Known to hold no recording: its streams were refused, or were read and none is stored.

    One not asked for yet is not known to hold none. A refusal counts whatever older samples
    are still stored. The page of an activity tells the same two states apart, `refused` and
    `none` (`app.api.recording`); its `none` also takes in a recording with nothing to draw.
    """
    stored = select(ActivityStream.id).where(ActivityStream.activity_id == Activity.id)
    return or_(
        Activity.streams_error.is_not(None),
        and_(Activity.streams_fetched_at.is_not(None), ~stored.correlate(Activity).exists()),
    )


def _store(session: Session, activity: Activity, streams: list[schemas.ActivityStream]) -> None:
    """Make the stored channels of one activity agree with what was fetched."""
    store_channels(
        session,
        activity,
        {
            CHANNELS[stream.type]: stream.data
            for stream in streams
            if stream.type in CHANNELS and stream.data
        },
    )


def store_channels(
    session: Session, activity: Activity, channels: Mapping[str, Sequence[float | None]]
) -> None:
    """Make the stored channels of one activity these, by our names of `CHANNELS`.

    A channel without a single sample is not stored. When none is worth storing, what was
    given says nothing about the recording: what is stored stays (spec 7.2). One channel
    missing among others is an edit, and goes.
    """
    given = {
        channel: samples
        for channel, samples in channels.items()
        if any(sample is not None for sample in samples)
    }
    if not given:
        return
    stored = {
        row.channel: row
        for row in session.scalars(
            select(ActivityStream).where(ActivityStream.activity_id == activity.id)
        )
    }
    for channel, samples in given.items():
        data = encode_samples(samples)
        row = stored.pop(channel, None)
        if row is None:
            session.add(
                ActivityStream(
                    activity_id=activity.id, channel=channel, sample_count=len(samples), data=data
                )
            )
        elif row.data != data:
            row.sample_count = len(samples)
            row.data = data
    # Channels the activity no longer has.
    for row in stored.values():
        session.delete(row)
