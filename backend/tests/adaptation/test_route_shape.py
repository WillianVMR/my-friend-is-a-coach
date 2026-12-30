"""The shape of a route, the rules of `app.adaptation.route_shape`.

Every position is invented: tiny values beside latitude 0 and longitude 0, or round numbers
where a rule needs them. No position of a recording belongs here, nor a number worked out
from one.

Each expected number is worked out by hand. One thousandth of a degree is
6,371,008.8 x 0.001 x pi / 180 = 111.195 m to the north, and as much to the east beside
the equator, where the cosine of the middle latitude is 1 to eight decimals. So 0.001,
0.002, 0.003, 0.004 and 0.005 degrees are 111.195, 222.390, 333.585, 444.780 and 555.975 m:
111, 222, 334, 445 and 556 whole metres.
"""

import dataclasses
import itertools
import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.route_shape import RouteShape, route_shape
from app.adaptation.thinned import POINTS, thin

Position = tuple[float | None, float | None] | None


def swapped(positions: list[Position]) -> list[Position]:
    return [None if position is None else (position[1], position[0]) for position in positions]


# A route by hand (rules 1, 3 and 5).

# Two thousandths north, four east, one back south. The corner is (0.001, 0.002).
SMALL: list[Position] = [(0.001, 0.002), (0.003, 0.002), (0.003, 0.006), (0.002, 0.006)]
SMALL_SHAPE = RouteShape(
    point_seconds=1,
    seconds=(0, 1, 2, 3),
    east_m=(0, 0, 445, 445),
    north_m=(0, 222, 222, 111),
    latitude_deg=(0.001, 0.003, 0.003, 0.002),
    longitude_deg=(0.002, 0.002, 0.006, 0.006),
    width_m=445,
    height_m=222,
    first_point=0,
    last_point=3,
)
FOUR_SECONDS = [0.0, 1.0, 2.0, 3.0]


def test_a_small_route_with_the_latitude_first() -> None:
    assert route_shape(FOUR_SECONDS, SMALL, order="latitude_first") == SMALL_SHAPE


def test_the_same_route_with_the_longitude_first() -> None:
    assert route_shape(FOUR_SECONDS, swapped(SMALL), order="longitude_first") == SMALL_SHAPE


def test_the_other_order_is_another_shape() -> None:
    # The halves read the wrong way round lie the route on its side.
    shape = route_shape(FOUR_SECONDS, SMALL, order="longitude_first")
    assert shape is not None
    assert (shape.width_m, shape.height_m) == (222, 445)
    assert (shape.latitude_deg, shape.longitude_deg) == (
        SMALL_SHAPE.longitude_deg,
        SMALL_SHAPE.latitude_deg,
    )


def test_the_order_has_no_default() -> None:
    with pytest.raises(TypeError):
        route_shape(FOUR_SECONDS, SMALL)  # type: ignore[call-arg]


def test_an_order_that_is_neither_is_refused() -> None:
    with pytest.raises(ValueError, match="its first half or its second"):
        route_shape(FOUR_SECONDS, SMALL, order="latitude")  # type: ignore[arg-type]


def test_a_route_south_and_west_of_zero_is_0_or_more() -> None:
    # The corner is (-0.003, -0.002): 0.002 to the north, 0.001 to the east.
    shape = route_shape([0.0, 1.0], [(-0.003, -0.001), (-0.001, -0.002)], order="latitude_first")
    assert shape is not None
    assert shape.east_m == (111, 0)
    assert shape.north_m == (0, 222)


def test_a_degree_east_is_half_as_long_at_60_degrees() -> None:
    # The middle latitude is 60, whose cosine is one half: 0.01 degrees east is
    # 1,111.951 / 2 = 555.975 m, and 0.02 north is 2,223.902 m.
    shape = route_shape([0.0, 1.0], [(59.99, 0.0), (60.01, 0.01)], order="latitude_first")
    assert shape is not None
    assert (shape.width_m, shape.height_m) == (556, 2224)
    assert shape.east_m == (0, 556)
    assert shape.north_m == (0, 2224)


def test_a_route_that_does_not_move_is_a_place_at_the_corner() -> None:
    shape = route_shape([0.0, 1.0], [(0.001, 0.001), (0.001, 0.001)], order="latitude_first")
    assert shape is not None
    assert shape.east_m == shape.north_m == (0, 0)
    assert (shape.width_m, shape.height_m) == (0, 0)


def test_degrees_are_rounded_to_five_decimals_and_never_to_a_negative_zero() -> None:
    shape = route_shape(
        [0.0, 1.0], [(-0.000004, 12.3456789), (1.234564, -7.000016)], order="latitude_first"
    )
    assert shape is not None
    assert shape.latitude_deg == (0.0, 1.23456)
    assert math.copysign(1.0, shape.latitude_deg[0] or 0.0) == 1.0
    assert shape.longitude_deg == (12.34568, -7.00002)


# Samples with no fix (rules 1 and 2).


def test_holes_at_the_start_inside_and_at_the_end() -> None:
    shape = route_shape(
        [0.0, 1.0, 2.0, 3.0, 4.0],
        [None, (0.0, 0.001), None, (0.001, 0.003), None],
        order="latitude_first",
    )
    assert shape is not None
    assert shape.east_m == (None, 0, None, 222, None)
    assert shape.north_m == (None, 0, None, 111, None)
    assert shape.latitude_deg == (None, 0.0, None, 0.001, None)
    assert shape.longitude_deg == (None, 0.001, None, 0.003, None)
    assert (shape.first_point, shape.last_point) == (1, 3)


@pytest.mark.parametrize("positions", [[], [None, None], [None, (0.001, 0.001)]])
def test_fewer_than_two_fixes_are_no_shape(positions: list[Position]) -> None:
    time = [float(second) for second in range(len(positions))]
    assert route_shape(time, positions, order="latitude_first") is None


CANNOT_BE = [
    (90.1, 0.0),
    (-90.1, 0.0),
    (0.0, 180.1),
    (0.0, -180.1),
    (math.nan, 0.0),
    (0.0, math.nan),
    (math.inf, 0.0),
    (0.0, -math.inf),
    # A half that is missing.
    (None, 0.001),
    (0.001, None),
    (None, None),
    # Both halves 0: what a device writes with no fix.
    (0.0, 0.0),
    (-0.0, 0.0),
    (0.0, -0.0),
    (0, 0),
]


@pytest.mark.parametrize("fault", CANNOT_BE)
def test_a_fix_that_cannot_be_is_an_empty_sample(fault: Position) -> None:
    around: list[Position] = [(0.0, 0.001), None, (0.001, 0.003)]
    time = [0.0, 1.0, 2.0]
    with_fault: list[Position] = [around[0], fault, around[2]]
    shape = route_shape(time, with_fault, order="latitude_first")
    assert shape is not None
    assert shape == route_shape(time, around, order="latitude_first")
    assert shape.east_m == (0, None, 222)
    # It does not count towards the two either.
    assert route_shape(time, [None, fault, around[2]], order="latitude_first") is None


@pytest.mark.parametrize("nothing", [(0.0, 0.0), (-0.0, -0.0)])
def test_a_route_of_nothing_but_0_and_0_is_no_shape(nothing: Position) -> None:
    assert route_shape(FOUR_SECONDS, [nothing] * 4, order="latitude_first") is None


def test_0_beside_another_number_is_a_fix() -> None:
    # The corner is (0, 0), which no sample has: the first is 0.002 to the east of it and the
    # second 0.001 to the north.
    shape = route_shape([0.0, 1.0], [(0.0, 0.002), (0.001, 0.0)], order="latitude_first")
    assert shape is not None
    assert shape.east_m == (222, 0)
    assert shape.north_m == (0, 111)


def test_a_longitude_beyond_90_is_a_fix_and_a_latitude_there_is_not() -> None:
    positions: list[Position] = [(0.0, 100.0), (0.001, 100.0)]
    assert route_shape([0.0, 1.0], positions, order="latitude_first") is not None
    assert route_shape([0.0, 1.0], positions, order="longitude_first") is None


@pytest.mark.parametrize("time", [[math.nan, math.nan], [-2.0, -1.0]])
def test_fixes_with_no_place_on_the_clock_are_no_shape(time: list[float]) -> None:
    assert route_shape(time, [(0.0, 0.001), (0.001, 0.001)], order="latitude_first") is None


# The points (rule 4).

STAIRS: list[Position] = [(index * 0.001, 0.001) for index in range(5)]


def test_uneven_steps_and_a_pause() -> None:
    # The samples stand for 0 to 4, 5 to 7, 8 alone (a pause of 92 s), 100 to 102, and 103.
    # The clock ends at 104, so 52 points are of 2 seconds. Point 2 holds the seconds 4 and
    # 5, and takes the later one's fix; the points 5 to 49 are in the pause.
    shape = route_shape([0.0, 5.0, 8.0, 100.0, 103.0], STAIRS, order="latitude_first", points=52)
    assert shape is not None
    assert shape.point_seconds == 2
    assert shape.seconds == tuple(range(0, 104, 2))
    assert shape.north_m == (0, 0, 111, 111, 222, *[None] * 45, 334, 445)
    assert shape.east_m == (0, 0, 0, 0, 0, *[None] * 45, 0, 0)
    assert (shape.first_point, shape.last_point) == (0, 51)


def test_a_point_takes_its_last_fix_not_its_last_sample() -> None:
    # Points of 2 seconds: the first holds two fixes, the second a fix and then a hole. The
    # highest latitude, 0.004, is in no point, and the extent still holds it.
    shape = route_shape(
        FOUR_SECONDS,
        [(0.004, 0.0), (0.001, 0.0), (0.0, 0.002), None],
        order="latitude_first",
        points=2,
    )
    assert shape is not None
    assert shape.north_m == (111, 0)
    assert shape.east_m == (0, 222)
    assert (shape.latitude_deg, shape.longitude_deg) == ((0.001, 0.0), (0.0, 0.002))
    assert (shape.width_m, shape.height_m) == (222, 445)


def test_more_samples_than_points() -> None:
    # 601 seconds are 301 points of 2 seconds, each taking its second sample, 2j + 1, and
    # the last the sample 600 alone. A sample is 0.0001 degrees, 11.119508 m, after the one
    # before: 1, 201, 599 and 600 of them are 11.12, 2,235.02, 6,660.59 and 6,671.70 m.
    time = [float(second) for second in range(601)]
    shape = route_shape(time, [(one * 0.0001, 0.001) for one in time], order="latitude_first")
    assert shape is not None
    assert shape.point_seconds == 2
    assert len(shape.north_m) == 301
    assert [shape.north_m[index] for index in (0, 100, 299, 300)] == [11, 2235, 6661, 6672]
    assert shape.height_m == 6672


def test_a_points_east_and_north_are_of_the_same_sample() -> None:
    # Each fix is as far east as north, so a point that mixed two samples would show it. The
    # time goes back once, and some samples have half a fix, which is none.
    fixes: list[Position] = [(index * 0.001, index * 0.001) for index in range(1, 13)]
    fixes[3] = (0.003, math.nan)
    fixes[6] = (math.nan, 0.006)
    fixes[9] = None
    time = [0.0, 1.0, 2.0, 3.0, 5.0, 4.0, 6.0, 7.0, 30.0, 31.0, 32.0, 33.0]
    for points in range(1, 40):
        shape = route_shape(time, fixes, order="latitude_first", points=points)
        assert shape is not None
        assert shape.east_m == shape.north_m
        assert shape.latitude_deg == shape.longitude_deg


# The plane's far places (rule 3).


@pytest.mark.parametrize(
    ("longitudes", "east", "in_one_piece"),
    [
        ((179.99, -179.99), (0, 2224), (179.99, 180.01)),
        ((-179.99, 179.99), (2224, 0), (180.01, 179.99)),
    ],
)
def test_across_the_180th_meridian(
    longitudes: tuple[float, float], east: tuple[int, int], in_one_piece: tuple[float, float]
) -> None:
    # 0.02 degrees apart at the equator, 2,223.90 m, and not once around the Earth: neither in
    # metres nor in degrees, which go past 180.
    positions: list[Position] = [(0.0, longitude) for longitude in longitudes]
    shape = route_shape([0.0, 1.0], positions, order="latitude_first")
    assert shape is not None
    assert shape.east_m == east
    assert shape.width_m == 2224
    assert shape.longitude_deg == in_one_piece


@pytest.mark.parametrize("latitude", [89.9, 90.0, -89.9, -90.0])
def test_near_a_pole_every_value_is_0_or_more(latitude: float) -> None:
    positions: list[Position] = [(latitude, 0.0), (latitude, 120.0), (latitude, -120.0)]
    shape = route_shape([0.0, 1.0, 2.0], positions, order="latitude_first")
    assert shape is not None
    assert shape.north_m == (0, 0, 0)
    assert all(east is not None and 0 <= east <= shape.width_m for east in shape.east_m)


# What is refused, and what is answered (rule 6).


@pytest.mark.parametrize("count", [0, 1, 3])
def test_positions_that_are_not_as_many_as_the_times_are_refused(count: int) -> None:
    positions: list[Position] = [(0.001, 0.001)] * count
    with pytest.raises(ValueError, match="as many positions as times"):
        route_shape([0.0, 1.0], positions, order="latitude_first")


def test_fewer_points_than_one_are_refused() -> None:
    with pytest.raises(ValueError, match="at least one point"):
        route_shape(FOUR_SECONDS, SMALL, order="latitude_first", points=0)


def test_only_the_two_lists_of_degrees_say_where_it_is() -> None:
    assert [field.name for field in dataclasses.fields(RouteShape)] == [
        "point_seconds",
        "seconds",
        "east_m",
        "north_m",
        "latitude_deg",
        "longitude_deg",
        "width_m",
        "height_m",
        "first_point",
        "last_point",
    ]


# Properties. A latitude is a whole number of thousandths of a degree from -20 to 20, so the
# metres to the north are whole multiples of 111.195 m, none of them within a centimetre of a
# half: the noise of an addition of floats cannot move one. A longitude is as many and a half,
# so that it is never 0 and no fix of the grid is exactly 0 and 0, which is none.

THOUSANDTHS = st.integers(-20, 20)
FIXES = st.tuples(THOUSANDTHS, THOUSANDTHS)
STEPS = st.one_of(st.integers(1, 10), st.integers(1, 10), st.integers(11, 200))
POINT_COUNTS = st.one_of(st.just(POINTS), st.integers(1, 40))

Grid = list[tuple[int, int] | None]


@st.composite
def routes(draw: st.DrawFn) -> tuple[list[float], Grid]:
    """The times from 0, with pauses, and a fix or none for each; at times empty."""
    grid = draw(st.lists(st.one_of(FIXES, FIXES, FIXES, st.none()), max_size=30))
    steps = draw(st.lists(STEPS, min_size=len(grid), max_size=len(grid)))
    times = list(itertools.accumulate(steps, initial=0))[: len(grid)]
    return [float(moment) for moment in times], grid


def in_degrees(grid: Grid, *, north: int = 0) -> list[Position]:
    """The fixes with the latitude first, moved north by so many thousandths."""
    return [
        None if one is None else ((one[0] + north) / 1000, (one[1] + 0.5) / 1000) for one in grid
    ]


@given(routes(), POINT_COUNTS)
def test_every_value_is_from_0_to_its_extent_on_the_charts_points(
    route: tuple[list[float], Grid], points: int
) -> None:
    time, grid = route
    shape = route_shape(time, in_degrees(grid), order="latitude_first", points=points)
    if sum(one is not None for one in grid) < 2:
        assert shape is None
        return
    assert shape is not None
    charts = thin(time, {}, points=points)
    assert (shape.point_seconds, shape.seconds) == (charts.point_seconds, charts.seconds)
    assert len(shape.east_m) == len(shape.north_m) == len(shape.seconds)
    held = []
    south = min(one[0] for one in grid if one is not None) / 1000
    for index, (east, north, latitude, longitude) in enumerate(
        zip(shape.east_m, shape.north_m, shape.latitude_deg, shape.longitude_deg, strict=True)
    ):
        assert (east is None) == (north is None) == (latitude is None) == (longitude is None)
        if east is not None and north is not None and latitude is not None:
            held.append(index)
            # The same fix in both: a degree is 111,195 m, and each is rounded.
            assert abs((latitude - south) * 111_195 - north) < 1
            assert 0 <= east <= shape.width_m
            assert 0 <= north <= shape.height_m
    assert (shape.first_point, shape.last_point) == (held[0], held[-1])


@given(routes(), POINT_COUNTS)
def test_the_same_input_gives_an_equal_shape_in_either_order(
    route: tuple[list[float], Grid], points: int
) -> None:
    time, grid = route
    positions = in_degrees(grid)
    shape = route_shape(time, positions, order="latitude_first", points=points)
    assert route_shape(time, positions, order="latitude_first", points=points) == shape
    assert route_shape(time, swapped(positions), order="longitude_first", points=points) == shape


@given(routes(), POINT_COUNTS, st.integers(-1000, 1000))
def test_a_route_moved_north_or_south_is_the_same_from_south_to_north(
    route: tuple[list[float], Grid], points: int, moved: int
) -> None:
    time, grid = route
    here = route_shape(time, in_degrees(grid), order="latitude_first", points=points)
    there = route_shape(time, in_degrees(grid, north=moved), order="latitude_first", points=points)
    if here is None or there is None:
        assert here is there is None
        return
    assert there.north_m == here.north_m
    assert there.height_m == here.height_m
