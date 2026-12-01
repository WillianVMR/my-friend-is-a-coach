"""The detail of one completed activity (spec 4.1 and 16).

Reads only, and only stored columns: never the payload, which is large and
holds more than a page shows. Every number is one the passes after a sync
stored (spec 8.9); nothing is worked out here.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION
from app.athlete.load import Source, load_brought
from app.auth.session import require_session
from app.db.models import Activity, Athlete
from app.db.session import get_session
from app.ingestion.sport import Sport

router = APIRouter(
    prefix="/api/v1/activities", tags=["activities"], dependencies=[Depends(require_session)]
)

# A fixed sentence: the frontend repeats it to the athlete.
NOT_FOUND = "No such activity. It may be gone from Intervals.icu"


class ActivityCopy(BaseModel):
    """Another recording of the same workout (spec 7.3)."""

    id: uuid.UUID
    start_time: datetime
    type: str
    name: str | None
    device: str | None
    # Whether this is the recording that counts.
    counts: bool


class ActivityDetail(BaseModel):
    """One completed activity, as its own page shows it."""

    id: uuid.UUID
    # The activity's id at Intervals.icu, to find it there.
    intervals_id: str
    # The athlete's time zone, to write the start in.
    timezone: str
    start_time: datetime
    # The day on the athlete's calendar, which is where the Calendar shows it.
    day: date
    sport: Sport
    # Intervals.icu's finer name: VirtualRide, OpenWaterSwim, WeightTraining, ...
    type: str
    name: str | None
    # Null where Intervals.icu does not say.
    indoor: bool | None
    device: str | None
    moving_seconds: int | None
    elapsed_seconds: int | None
    distance_m: float | None
    average_heartrate: int | None
    # Only power that was measured: an estimate is not a measurement (decision D3).
    average_watts: int | None
    # Ours, when the current formulas produced it, and Intervals.icu's own to
    # set beside it. Theirs too only for measured power.
    normalized_watts: float | None
    intervals_normalized_watts: int | None
    # The load the daily series counts for this activity, and whose number it
    # is (spec 8.9). Intervals.icu's own stands beside it either way.
    load: float | None
    load_source: Source | None
    intervals_load: int | None
    # The FTP our load was worked out with: the one Intervals.icu held for the
    # day, until thresholds are kept here (spec 8.5). Null with a load that is
    # not ours: Intervals.icu holds an FTP for every ride, used for it or not.
    ftp: int | None
    # False for a copy that is set aside because another recording counts.
    counts: bool
    # Shared by the recordings of one workout; null for an activity with no copy.
    duplicate_group: uuid.UUID | None
    # The other recordings of the same workout: the one that counts first,
    # then in the order they started.
    copies: list[ActivityCopy]


@router.get("/{activity_id}", responses={404: {"description": "No such activity is stored"}})
def get_activity(
    activity_id: uuid.UUID,
    session: Session = Depends(get_session),  # noqa: B008
) -> ActivityDetail:
    """One activity with its numbers and the other recordings of the same workout.

    An activity that is gone from Intervals.icu is not found, like one that was
    never stored: it is kept, but shown nowhere.
    """
    found = session.execute(
        select(
            Athlete.timezone,
            Activity.athlete_id,
            Activity.id,
            Activity.intervals_id,
            Activity.start_time,
            Activity.local_date,
            Activity.sport,
            Activity.type,
            Activity.name,
            Activity.indoor,
            Activity.measured_power,
            Activity.device_name,
            Activity.moving_seconds,
            Activity.elapsed_seconds,
            Activity.distance_m,
            Activity.average_heartrate,
            Activity.average_watts,
            Activity.normalized_watts,
            Activity.intervals_weighted_watts,
            Activity.load,
            Activity.model_version,
            Activity.intervals_load,
            Activity.intervals_ftp,
            Activity.is_canonical,
            Activity.dedup_group_id,
        )
        .join(Athlete, Athlete.id == Activity.athlete_id)
        .where(Activity.id == activity_id, Activity.deleted_at.is_(None))
    ).one_or_none()
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    stored: dict[str, Any] = found._asdict()

    measured = stored["measured_power"] is True
    current = stored["model_version"] == MODEL_VERSION
    brought = load_brought(
        ours=stored["load"],
        model_version=stored["model_version"],
        intervals=stored["intervals_load"],
    )
    return ActivityDetail(
        id=stored["id"],
        intervals_id=stored["intervals_id"],
        timezone=stored["timezone"],
        # The same instant whatever time zone the database session answers in.
        start_time=stored["start_time"].astimezone(UTC),
        day=stored["local_date"],
        sport=cast(Sport, stored["sport"]),
        type=stored["type"],
        name=stored["name"],
        indoor=stored["indoor"],
        device=stored["device_name"],
        moving_seconds=stored["moving_seconds"],
        elapsed_seconds=stored["elapsed_seconds"],
        distance_m=stored["distance_m"],
        average_heartrate=stored["average_heartrate"],
        average_watts=stored["average_watts"] if measured else None,
        normalized_watts=stored["normalized_watts"] if current else None,
        intervals_normalized_watts=stored["intervals_weighted_watts"] if measured else None,
        load=brought.load if brought else None,
        load_source=brought.source if brought else None,
        intervals_load=stored["intervals_load"],
        ftp=stored["intervals_ftp"] if brought and brought.source == "ours" else None,
        counts=stored["is_canonical"],
        duplicate_group=stored["dedup_group_id"],
        copies=_copies(session, stored),
    )


def _copies(session: Session, stored: dict[str, Any]) -> list[ActivityCopy]:
    """The other recordings in the activity's group that are still at Intervals.icu."""
    if stored["dedup_group_id"] is None:
        return []
    return [
        ActivityCopy(
            id=id,
            start_time=start_time.astimezone(UTC),
            type=kind,
            name=name,
            device=device,
            counts=counts,
        )
        for id, start_time, kind, name, device, counts in session.execute(
            select(
                Activity.id,
                Activity.start_time,
                Activity.type,
                Activity.name,
                Activity.device_name,
                Activity.is_canonical,
            )
            .where(
                Activity.athlete_id == stored["athlete_id"],
                Activity.dedup_group_id == stored["dedup_group_id"],
                Activity.id != stored["id"],
                Activity.deleted_at.is_(None),
            )
            .order_by(Activity.is_canonical.desc(), Activity.start_time, Activity.id)
        )
    ]
