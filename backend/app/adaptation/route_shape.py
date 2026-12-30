"""The shape of an activity's route: its positions as metres on a plane, for a line with no
map, and as degrees, for one on a map.

A pure function: no database, no client and no clock. `route_shape` takes the samples'
times and positions and gives the line on the points of the activity's charts. The rules:

1. **A fix** is a sample's position whose latitude is from -90 to 90 and whose longitude is
   from -180 to 180. One beyond them, or with a half that is no finite number, cannot be,
   and is a sample with no fix; so is one with a half missing. So too is a position that is
   exactly 0 and 0, -0.0 included: a device or the service may write it where it had no fix,
   it is a point in the open sea, and one such pair would stretch the whole shape. That is a
   default the athlete has not reviewed (R801). One half of 0 beside another number is a fix.
   Which half is the latitude is the caller's to say, always: nothing here assumes it.
2. **Fewer than two fixes** are no shape, and the answer is None. So is a recording whose
   fixes are all on samples with no place on the clock (`app.adaptation.thinned`, rule 4).
3. **The plane** has its corner at the lowest latitude and the lowest longitude among the
   fixes, so every value is 0 or more. In radians, a fix is `EARTH_RADIUS_M` times its
   latitude less the lowest to the north, and `EARTH_RADIUS_M` times the cosine of the
   middle latitude times its longitude less the lowest to the east. The middle latitude is
   the mean of the lowest and the highest. When the longitudes span more than 180 degrees
   the route is read as crossing the 180th meridian: the negative ones are moved up by 360
   first.
4. **The points** are those of the charts: east and north are thinned by the recording's
   own function (`thinned.thin`), and a point takes the last fix inside it, as
   `ThinnedChannel.last` gives it, and is empty when it holds none. A sample has both
   halves or neither, so a point's east and north are always of the same sample.
5. **Rounding** to whole metres is `nearest_whole`'s, after the thinning. The extents are
   the plane's, over every fix, so a point's values are never more than them.
6. **Degrees** are those of the point's own fix, the sample the metres are of, to
   `DEGREE_DECIMALS` decimals. A longitude is as rule 3 reads it, so on a route across the
   180th meridian it goes past 180 and the line stays in one piece.
7. **Only the points say where it is**: the answer holds no corner, no bounds, no centre, no
   middle latitude and no scale, so that whoever leaves the degrees out (a virtual road,
   `app.api.route`) has a shape with no place. An error names no value.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, get_args

from app.adaptation.thinned import POINTS, thin
from app.planner.targets import nearest_whole

# The Earth's mean radius, (2a + b) / 3 of the WGS 84 ellipsoid, in metres.
EARTH_RADIUS_M = 6_371_008.8
# A hundred-thousandth of a degree is 1.1 m to the north, and no more to the east.
DEGREE_DECIMALS = 5

# Which half of a position is the latitude.
PositionOrder = Literal["latitude_first", "longitude_first"]
# A sample's position as it came: None without one, and a half that is missing as None too.
type Halves = tuple[float | None, float | None] | None


@dataclass(frozen=True)
class RouteShape:
    """A route's line, one place a point: in whole metres from its own south-west corner, and
    in degrees."""

    # What one point stands for, and where each starts, exactly as `thin` gives them.
    point_seconds: int
    seconds: tuple[int, ...]
    # Whole metres, and None where the point holds no fix, as are its degrees.
    east_m: tuple[int | None, ...]
    north_m: tuple[int | None, ...]
    latitude_deg: tuple[float | None, ...]
    longitude_deg: tuple[float | None, ...]
    # The plane's extents.
    width_m: int
    height_m: int
    # The first and the last point that hold a fix, as indexes: the start and the finish.
    first_point: int
    last_point: int


def route_shape(
    time: Sequence[float],
    positions: Sequence[Halves],
    *,
    order: PositionOrder,
    points: int = POINTS,
) -> RouteShape | None:
    """The route as at most `points` places on a plane, None when there is no line to draw.

    Raises a ValueError for an order that is neither of the two, for positions that are not as
    many as the times, and, where there are two fixes to thin, for `points` below 1.
    """
    if order not in get_args(PositionOrder):
        raise ValueError("a position's latitude is its first half or its second")
    if len(positions) != len(time):
        raise ValueError("an activity has as many positions as times")

    # Each sample's latitude and longitude, None where it has no fix (rule 1).
    fixes = [_fix(position, order) for position in positions]
    latitudes = [fix[0] for fix in fixes if fix is not None]
    longitudes = [fix[1] for fix in fixes if fix is not None]
    if len(latitudes) < 2:
        return None

    if max(longitudes) - min(longitudes) > 180:
        fixes = [None if fix is None else (fix[0], _moved_up(fix[1])) for fix in fixes]
        longitudes = [_moved_up(longitude) for longitude in longitudes]

    south, north = min(latitudes), max(latitudes)
    west, east = min(longitudes), max(longitudes)
    east_scale = EARTH_RADIUS_M * math.cos(math.radians((south + north) / 2))

    def metres_north(latitude: float) -> float:
        return EARTH_RADIUS_M * math.radians(latitude - south)

    def metres_east(longitude: float) -> float:
        return east_scale * math.radians(longitude - west)

    thinned = thin(
        time,
        {
            "east": [math.nan if fix is None else metres_east(fix[1]) for fix in fixes],
            "north": [math.nan if fix is None else metres_north(fix[0]) for fix in fixes],
            "latitude": [math.nan if fix is None else fix[0] for fix in fixes],
            "longitude": [math.nan if fix is None else fix[1] for fix in fixes],
        },
        points=points,
    )
    east_m = _whole(thinned.channels["east"].last)
    north_m = _whole(thinned.channels["north"].last)
    held = [index for index, value in enumerate(east_m) if value is not None]
    if not held:
        return None
    return RouteShape(
        point_seconds=thinned.point_seconds,
        seconds=thinned.seconds,
        east_m=east_m,
        north_m=north_m,
        latitude_deg=_degrees(thinned.channels["latitude"].last),
        longitude_deg=_degrees(thinned.channels["longitude"].last),
        width_m=nearest_whole(metres_east(east)),
        height_m=nearest_whole(metres_north(north)),
        first_point=held[0],
        last_point=held[-1],
    )


def _fix(position: Halves, order: PositionOrder) -> tuple[float, float] | None:
    """A sample's latitude and longitude, None when it has no fix (rule 1)."""
    if position is None:
        return None
    first, second = position
    # -0.0 is 0 too.
    if first is None or second is None or (first == 0 and second == 0):
        return None
    latitude, longitude = (first, second) if order == "latitude_first" else (second, first)
    # Neither comparison holds for NaN or for an infinite half.
    if abs(latitude) <= 90 and abs(longitude) <= 180:
        return latitude, longitude
    return None


def _moved_up(longitude: float) -> float:
    """A longitude on a route across the 180th meridian (rule 3)."""
    return longitude + 360 if longitude < 0 else longitude


def _whole(values: Sequence[float | None]) -> tuple[int | None, ...]:
    return tuple(None if value is None else nearest_whole(value) for value in values)


def _degrees(values: Sequence[float | None]) -> tuple[float | None, ...]:
    # Adding 0 turns a negative zero into 0.
    return tuple(None if value is None else round(value, DEGREE_DECIMALS) + 0.0 for value in values)
