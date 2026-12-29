"""Store a recording read from a file as an activity (spec 6 and 7.6).

What a file says goes into the same columns, samples and laps as an activity of
Intervals.icu's, so everything after it, from the numbers to the copies, works alike.
What only Intervals.icu gives stays empty. The file, its name and the positions in it are
never kept.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Activity, Athlete
from app.ingestion.fit import Recording
from app.ingestion.laps import replace_laps
from app.ingestion.origin import Origin
from app.ingestion.sport import is_pool_swim
from app.ingestion.streams import store_channels


def store_recording(
    session: Session,
    athlete: Athlete,
    recording: Recording,
    *,
    origin: Origin,
    origin_id: str,
    now: datetime,
) -> tuple[Activity, bool]:
    """The athlete's activity of this recording, and whether it is new.

    One already stored under the same `origin_id` is given back untouched. The caller owns
    the transaction and the sync lock, and marks the copies afterwards.
    """
    known = session.scalars(
        select(Activity).where(
            Activity.athlete_id == athlete.id,
            Activity.origin == origin,
            Activity.origin_id == origin_id,
        )
    ).one_or_none()
    if known is not None:
        return known, False
    in_a_pool = is_pool_swim(recording.type)
    activity = Activity(
        athlete_id=athlete.id,
        origin=origin,
        origin_id=origin_id,
        sport=recording.sport,
        type=recording.type,
        start_time=recording.start,
        local_date=recording.local_date,
        moving_seconds=recording.moving_seconds,
        elapsed_seconds=recording.elapsed_seconds,
        distance_m=recording.distance_m,
        average_watts=recording.average_watts,
        average_heartrate=recording.average_heart_rate,
        # The weather's temperature stays empty: no file has one.
        average_temp=recording.average_temp_c,
        average_altitude=recording.average_altitude_m,
        indoor=recording.indoor,
        measured_power=recording.measured_power,
        device_name=recording.device,
        pool_length_m=recording.pool_length_m,
        # When it arrived, where the rules for copies look for it (`app.ingestion.dedup`).
        raw={"created": now.isoformat()},
        # Read, so there is nothing to ask anyone for.
        streams_fetched_at=now,
        laps_fetched_at=now if in_a_pool else None,
    )
    session.add(activity)
    # Its samples and laps name it by its id.
    session.flush()
    store_channels(session, activity, recording.channels)
    replace_laps(
        session,
        activity,
        [
            (
                lap.kind,
                lap.distance_m,
                _whole(lap.moving_seconds),
                _whole(lap.elapsed_seconds),
                lap.first_sample,
                lap.last_sample,
            )
            for lap in recording.laps
        ],
    )
    return activity, True


def _whole(seconds: float | None) -> float | None:
    return None if seconds is None else round(seconds)
