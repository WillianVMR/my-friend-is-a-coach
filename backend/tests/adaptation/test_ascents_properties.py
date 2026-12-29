"""Properties of the climbs of a recording (`app.adaptation.ascents`), over made-up roads
with noise, stops, jumps of the distance and missing samples."""

import itertools
import math
from dataclasses import dataclass
from itertools import pairwise

from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.ascents import MIN_GRADIENT, MIN_LENGTH_M, WINDOW_M, ascents
from app.athlete import grade

NAN = math.nan

# A hair past a bound is on it.
CLOSE = 1e-6

UPHILL = [0.03, 0.05, 0.08, 0.12]
SLOPES = [*UPHILL, 0.0, 0.01, -0.02, -0.06, -0.15]
# Metres from one sample to the next: standing still among them.
STRIDES = st.sampled_from([5.0, 8.0, 3.0, 0.0, 12.5, 40.0])
# Seconds from one sample to the next, at times a pause.
STEPS = st.sampled_from([1, 1, 2, 5, 10, 45])


@dataclass(frozen=True)
class Recorded:
    time: list[float]
    distance: list[float]
    altitude: list[float]


def legs_of(slopes: list[float]) -> st.SearchStrategy[list[tuple[int, float]]]:
    """A few legs of (metres, slope), of any of these slopes."""
    lengths = st.sampled_from([600, 300, 1200, 80, 2500])
    return st.lists(st.tuples(lengths, st.sampled_from(slopes)), min_size=1, max_size=6)


# Two hills or more, a descent or a flat after each, so that most roads have several climbs.
HILLS = st.lists(
    st.tuples(
        st.tuples(st.sampled_from([800, 1500, 300]), st.sampled_from(UPHILL)),
        st.tuples(st.sampled_from([600, 100, 1200]), st.sampled_from([-0.06, -0.15, 0.0])),
    ),
    min_size=2,
    max_size=4,
).map(lambda hills: list(itertools.chain.from_iterable(hills)))


@st.composite
def recordings(
    draw: st.DrawFn,
    roads: st.SearchStrategy[list[tuple[int, float]]] = legs_of(SLOPES),  # noqa: B008
    *,
    noisy: bool = True,
) -> Recorded:
    """A road of a few legs. The strides, the steps, the noise and the missing samples go
    round short lists, so that a long road costs little to draw."""
    legs = draw(roads)
    # At least one stride forward, so that the road is covered.
    strides = itertools.cycle([*draw(st.lists(STRIDES, max_size=6)), 6.0])
    steps = itertools.cycle(draw(st.lists(STEPS, min_size=1, max_size=6)))
    noise = itertools.cycle(
        draw(st.lists(st.sampled_from([0.0, 0.4, -0.4, 1.5, NAN]), min_size=1, max_size=9))
        if noisy
        else [0.0]
    )
    time, distance, height = 0, 0.0, 200.0
    made = Recorded([0.0], [0.0], [height + next(noise)])
    for metres, slope in legs:
        gone = 0.0
        while gone < metres:
            stride = next(strides)
            gone += stride
            distance += stride
            height += stride * slope
            time += next(steps)
            made.time.append(float(time))
            made.distance.append(distance)
            made.altitude.append(height + next(noise))
    return made


@given(recordings(HILLS))
def test_climbs_are_in_order_and_never_overlap(made: Recorded) -> None:
    for one, after in pairwise(ascents(made.time, made.distance, made.altitude) or ()):
        assert one.end_m <= after.start_m
        assert one.ends_at <= after.starts_at


@given(st.one_of(recordings(), recordings(HILLS)))
def test_each_meets_the_two_least_numbers(made: Recorded) -> None:
    for one in ascents(made.time, made.distance, made.altitude) or ():
        assert one.length >= MIN_LENGTH_M - CLOSE
        assert one.gradient >= MIN_GRADIENT - CLOSE
        assert one.gain > 0
        assert 0 < one.seconds <= made.time[-1] - made.time[0]


@given(st.one_of(recordings(), recordings(HILLS)))
def test_a_gain_is_the_recorded_one(made: Recorded) -> None:
    """The altitude recorded at its top less that at its start, straight between samples."""
    profile = grade.profile_of(grade.rises_of(made.time, made.distance, made.altitude), WINDOW_M)
    for one in ascents(made.time, made.distance, made.altitude) or ():
        assert profile is not None
        start, top = (grade.height_at(*profile, point) for point in (one.start_m, one.end_m))
        assert math.isclose(one.gain, top - start, abs_tol=1e-9)
        assert math.isclose(one.start_height, start, abs_tol=1e-9)


@given(st.one_of(recordings(), recordings(HILLS)))
def test_each_lies_inside_the_clock_the_road_and_its_altitudes(made: Recorded) -> None:
    known = [one for one in made.altitude if math.isfinite(one)]
    for one in ascents(made.time, made.distance, made.altitude) or ():
        assert 0 <= one.start_m < one.end_m <= made.distance[-1] + CLOSE
        assert 0 <= one.starts_at < one.ends_at <= made.time[-1]
        assert min(known) - CLOSE <= one.start_height
        assert one.top_height <= max(known) + CLOSE


@given(st.one_of(recordings(), recordings(HILLS)))
def test_the_seconds_are_no_more_than_the_clock_between_its_ends(made: Recorded) -> None:
    """From the last sample at or before its start to the first at or beyond its top."""
    samples = list(zip(made.time, made.distance, strict=True))
    for one in ascents(made.time, made.distance, made.altitude) or ():
        before = max(moment for moment, at in samples if at <= one.start_m + CLOSE)
        beyond = min(moment for moment, at in samples if at >= one.end_m - CLOSE)
        assert one.seconds <= beyond - before


@given(recordings(legs_of([0.0, -0.01, -0.06, -0.15]), noisy=False))
def test_a_road_that_never_rises_has_none(made: Recorded) -> None:
    assert not ascents(made.time, made.distance, made.altitude)


@given(recordings(legs_of(UPHILL), noisy=False))
def test_a_road_that_always_rises_is_one_climb_at_most(made: Recorded) -> None:
    """No dip and no flat: nothing ends it but the end of the road."""
    assert len(ascents(made.time, made.distance, made.altitude) or ()) <= 1


ANYTHING = st.one_of(
    st.sampled_from([NAN, math.inf, -math.inf, 0.0, -5.0]), st.floats(-5000, 5000), st.just(100.0)
)
CHANNEL = st.lists(ANYTHING, max_size=60)


@given(CHANNEL, CHANNEL, CHANNEL, CHANNEL, st.booleans())
def test_it_never_raises(
    time: list[float],
    distance: list[float],
    altitude: list[float],
    other: list[float],
    in_order: bool,
) -> None:
    """Channels of any lengths, with samples missing and distances and times that repeat or
    go backwards; often in order, so that there is a road."""
    if in_order:
        time = sorted(one for one in time if math.isfinite(one))
        distance = sorted(one for one in distance if math.isfinite(one))

    ascents(time, distance, altitude, heart_rate=other, power=other, speed=other)


@given(recordings(legs_of(UPHILL)), CHANNEL.filter(bool))
def test_it_never_raises_on_what_a_climb_held(made: Recorded, other: list[float]) -> None:
    channel = list(itertools.islice(itertools.cycle(other), len(made.time)))

    for one in (
        ascents(
            made.time,
            made.distance,
            made.altitude,
            heart_rate=channel,
            power=channel,
            speed=channel,
        )
        or ()
    ):
        assert one.heart_rate is None or one.heart_rate >= 30
