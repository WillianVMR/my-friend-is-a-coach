"""The line of an activity's route, for its page to draw (spec 4.1, 16).

The one route that asks for positions. They come from Intervals.icu at the athlete's press,
are turned into a shape by `app.adaptation.route_shape`, and are gone with the answer. The
rules:

1. **Whose.** The session's athlete's, not found as its recording is not found
   (`app.api.recording`, rule 1). A copy set aside is found, and drawn.
2. **The state.** `not_from_intervals` and `indoors` as `recording.no_route` says from the
   stored columns, with Intervals.icu asked nothing; else `none` when what it answered holds no
   line to draw: no positions, a shape of them nobody described, not as many as the times, or
   fewer than two that are a fix; else `drawn`. A failure of Intervals.icu is no state: it is
   `intervals_client`'s error, and nothing here asks a second time.
3. **What leaves** is `route_shape`'s, to the athlete's own browser alone: a place for each
   point of the charts, in whole metres from the route's own corner and, for the map, in
   degrees (D26). Nothing finer than the points, and no bounds or centre. Of a virtual road
   no degrees leave: its world has no map here, and the metres draw it.
4. **Nothing is kept.** No row is written, nothing of the answer is logged, and no database
   connection is held while Intervals.icu is asked.
5. **The charts' points.** `shares_the_points` is true only when the recording is drawn, the
   times that came with the positions are its stored time channel's, value for value, and
   both are thinned to the same points. Then point k here is point k of the charts.
6. **The climbs** are the recording's own (`recording.recording_climbs`), each as the points
   that hold its start and its top. Only when the points are shared; null otherwise, and where
   the recording has none looked for.
7. **A virtual road.** `virtual` says that the line is a road of a made-up world, such as
   Zwift's, by the stored type (`app.ingestion.sport.is_virtual`), so that the page can say it.
"""

import math
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.reads import channels
from app.adaptation.route_shape import PositionOrder, RouteShape, route_shape
from app.api.activities import NOT_FOUND
from app.api.intervals import CANNOT_ASK, intervals_client, work_of_the_session
from app.api.recording import CHANNELS_DRAWN, drawn, no_route, recording_climbs
from app.auth.session import require_session
from app.db.models import Activity
from app.ingestion.schemas import ActivityPositions
from app.ingestion.sport import Sport, is_virtual
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/activities", tags=["activities"], dependencies=[Depends(require_session)]
)

# Which half of a position Intervals.icu sends first: `data` is taken as the latitudes, after
# the service's own data model. Nobody has confirmed it (risk R797). A line in another part of
# the world than the workout, on its map, means the other one, here alone.
POSITION_ORDER: PositionOrder = "latitude_first"

# Why there is no route to draw.
NoRoute = Literal["none", "not_from_intervals", "indoors"]
NO_ROUTE: Mapping[NoRoute, str] = {
    "none": "This recording holds no positions, so there is no route to draw.",
    "not_from_intervals": "This recording did not come from Intervals.icu, so it has no route.",
    "indoors": "This workout was indoors, so it has no route.",
}


class RouteClimb(BaseModel):
    """One climb of the recording on the line: the points that hold its start and its top."""

    first_point: int
    last_point: int


class ActivityRoute(BaseModel):
    """The line of an activity's route, north up. The lists of a drawn one are as long as each
    other, a place a point, with all null or none where the route has a hole."""

    state: Literal["drawn", "none", "not_from_intervals", "indoors"]
    # Why nothing is drawn. Null when drawn.
    sentence: Sentence | None
    # What one point stands for: point k starts at k times it on the recording's clock. 1
    # unless drawn.
    point_seconds: int
    # Whole metres from the route's most western and most southern place.
    east_m: list[int | None]
    north_m: list[int | None]
    # Where each point is, to about a metre, to draw the line on a map. A longitude goes past
    # 180 on a route across that meridian. Both null on a virtual road, and unless drawn.
    latitude_deg: list[float | None] | None
    longitude_deg: list[float | None] | None
    # Whole metres from west to east and from south to north. Null unless drawn, as are the
    # two points below.
    width_m: int | None
    height_m: int | None
    # The first and the last point that hold a place: the start and the finish.
    first_point: int | None
    last_point: int | None
    # Whether point k here is point k of the recording's charts.
    shares_the_points: bool
    # In the recording's order. Null unless the points are shared, and where no climb is
    # looked for; empty where the road has none.
    climbs: list[RouteClimb] | None
    # Whether the road is a virtual one, such as Zwift's. False unless drawn.
    virtual: bool


@dataclass(frozen=True)
class _Stored:
    """What is read of the activity before Intervals.icu is asked."""

    intervals_id: str
    sport: Sport
    measured_power: bool | None
    indoor: bool | None
    virtual: bool
    # The stored channels, decoded. None when the page draws no recording of it, being refused
    # or still to be fetched.
    channels: Mapping[str, Sequence[float]] | None


@router.get(
    "/{activity_id}/route",
    responses={**CANNOT_ASK, 404: {"description": "No such activity is stored"}},
)
def get_route(activity_id: uuid.UUID, request: Request) -> ActivityRoute:
    """The line of one activity's route, in metres and in degrees, or why there is none. Asks
    Intervals.icu for the positions each time and keeps nothing of them."""
    work = work_of_the_session(request)
    found = None
    if work.athlete_id is not None:
        with Session(request.app.state.engine) as session:
            found = _stored(session, activity_id, work.athlete_id)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if not isinstance(found, _Stored):
        return _not_drawn(found)
    with intervals_client(request, work.key) as client:
        answer = client.get_activity_positions(found.intervals_id)
    return _route(found, answer)


def _stored(
    session: Session, activity_id: uuid.UUID, athlete_id: uuid.UUID
) -> _Stored | Literal["not_from_intervals", "indoors"] | None:
    """What the activity is, or why it can have no route; None when it is not found."""
    row = session.execute(
        select(
            Activity.origin,
            Activity.intervals_id,
            Activity.type,
            Activity.sport,
            Activity.measured_power,
            Activity.indoor,
            Activity.streams_error,
            Activity.streams_fetched_at,
        ).where(
            Activity.id == activity_id,
            Activity.athlete_id == athlete_id,
            Activity.deleted_at.is_(None),
        )
    ).one_or_none()
    if row is None:
        return None
    why_not = no_route(origin=row.origin, activity_type=row.type, indoor=row.indoor)
    if why_not is not None:
        return why_not
    fetched = row.streams_error is None and row.streams_fetched_at is not None
    return _Stored(
        intervals_id=row.intervals_id,
        sport=row.sport,
        measured_power=row.measured_power,
        indoor=row.indoor,
        virtual=is_virtual(row.type),
        channels=channels(session, activity_id, CHANNELS_DRAWN) if fetched else None,
    )


def _route(stored: _Stored, answer: ActivityPositions) -> ActivityRoute:
    """The answer for the positions that came, the pure part of the work."""
    if len(answer.positions) != len(answer.times):
        return _not_drawn("none")
    time = [math.nan if one is None else one for one in answer.times]
    shape = route_shape(time, answer.positions, order=POSITION_ORDER)
    if shape is None:
        return _not_drawn("none")
    shared = _shares_the_points(stored, time, shape)
    return ActivityRoute(
        state="drawn",
        sentence=None,
        point_seconds=shape.point_seconds,
        east_m=list(shape.east_m),
        north_m=list(shape.north_m),
        latitude_deg=None if stored.virtual else list(shape.latitude_deg),
        longitude_deg=None if stored.virtual else list(shape.longitude_deg),
        width_m=shape.width_m,
        height_m=shape.height_m,
        first_point=shape.first_point,
        last_point=shape.last_point,
        shares_the_points=shared,
        climbs=_climbs(stored, shape) if shared else None,
        virtual=stored.virtual,
    )


def _shares_the_points(stored: _Stored, time: Sequence[float], shape: RouteShape) -> bool:
    """Whether the line is on the points of the recording's charts (rule 5)."""
    if stored.channels is None or list(stored.channels.get("time", ())) != list(time):
        return False
    charts = drawn(
        stored.channels,
        sport=stored.sport,
        measured_power=stored.measured_power,
        indoor=stored.indoor,
    )
    return (
        charts is not None
        and charts.point_seconds == shape.point_seconds
        and charts.seconds == list(shape.seconds)
    )


def _climbs(stored: _Stored, shape: RouteShape) -> list[RouteClimb] | None:
    """The recording's climbs as points of the line (rule 6)."""
    found = recording_climbs(
        stored.channels or {},
        sport=stored.sport,
        measured_power=stored.measured_power,
        indoor=stored.indoor,
        # Only says which climbs a flag touches, which is not answered here.
        flagged=(),
    )
    if found is None:
        return None
    last = len(shape.seconds) - 1
    return [
        RouteClimb(
            first_point=min(one.starts_at // shape.point_seconds, last),
            last_point=min(one.ends_at // shape.point_seconds, last),
        )
        for one in found.climbs
    ]


def _not_drawn(state: NoRoute) -> ActivityRoute:
    return ActivityRoute(
        state=state,
        sentence=NO_ROUTE[state],
        point_seconds=1,
        east_m=[],
        north_m=[],
        latitude_deg=None,
        longitude_deg=None,
        width_m=None,
        height_m=None,
        first_point=None,
        last_point=None,
        shares_the_points=False,
        climbs=None,
        virtual=False,
    )
