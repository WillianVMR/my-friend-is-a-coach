"""Properties of the decoupling of a steady ride. Every recording is drawn."""

import math
from dataclasses import dataclass, replace
from itertools import accumulate

from hypothesis import given
from hypothesis import strategies as st

from app.athlete.decoupling import DEFAULTS, Limits, NotMeasured, Steady, assess

NAN = math.nan
WARM_UP = DEFAULTS.warm_up_seconds
KEPT = DEFAULTS.kept_seconds_min

# Limits as they are, and ones a short recording can pass, so that every rule is reached.
LIMITS = st.sampled_from(
    [
        Limits(warm_up_seconds=5, kept_seconds_min=10),
        Limits(0, 0, 1.0, math.inf, math.inf),
        DEFAULTS,
    ]
)


@dataclass(frozen=True)
class Recording:
    time: list[float]
    power: list[float]
    heart_rate: list[float]
    flagged: list[tuple[float, float]]


@st.composite
def recordings(draw: st.DrawFn) -> Recording:
    """A recording of a few blocks, with uneven steps, pauses, steps back, times that are
    lost and values that are no reading."""
    time_steps: list[float] = []
    power: list[float] = []
    heart_rate: list[float] = []
    for _ in range(draw(st.integers(0, 6))):
        count = draw(st.sampled_from([30, 5, 1, 900]))
        time_steps += [draw(st.sampled_from([1.0, 1.0, 2.5, 10.0, 60.0, 0.0, -3.0]))] * count
        power += [draw(st.sampled_from([200.0, 205.0, 0.0, 450.0, 2500.0, -5.0, NAN]))] * count
        heart_rate += [draw(st.sampled_from([140.0, 147.0, 30.0, 29.0, 0.0, NAN]))] * count
    time = list(accumulate(time_steps))
    for lost in draw(st.lists(st.integers(0, 40), max_size=3)):
        if lost < len(time):
            time[lost] = NAN
    starts = draw(st.lists(st.integers(0, 3000), max_size=2))
    return Recording(time, power, heart_rate, [(one, one + 10.0) for one in starts])


@given(recordings(), LIMITS)
def test_any_recording_has_an_answer_and_the_same_one_twice(one: Recording, limits: Limits) -> None:
    first = assess(one.time, one.power, one.heart_rate, flagged=one.flagged, limits=limits)
    again = assess(one.time, one.power, one.heart_rate, flagged=one.flagged, limits=limits)

    assert first == again
    if isinstance(first, NotMeasured):
        assert first.case in ("holes", "too_short", "not_steady")
    else:
        assert math.isfinite(first.decoupling_percent)
        assert first.starts_at < first.ends_at


@given(recordings(), LIMITS)
def test_a_cool_down_of_nothing_answers_what_none_said_does(one: Recording, limits: Limits) -> None:
    found = assess(one.time, one.power, one.heart_rate, flagged=one.flagged, limits=limits)
    of_nothing = replace(limits, cool_down_seconds=0)

    assert found == assess(
        one.time, one.power, one.heart_rate, flagged=one.flagged, limits=of_nothing
    )


@given(recordings(), LIMITS, st.integers(1, 1000))
def test_a_cool_down_is_the_recording_stopped_that_much_earlier(
    one: Recording, limits: Limits, cool_down: int
) -> None:
    """At one sample a second, so that a sample left off the end is a second."""
    time = [float(second) for second in range(len(one.time))]
    left = max(len(time) - cool_down, 0)

    assert assess(
        time,
        one.power,
        one.heart_rate,
        flagged=one.flagged,
        limits=replace(limits, cool_down_seconds=cool_down),
    ) == assess(
        time[:left], one.power[:left], one.heart_rate[:left], flagged=one.flagged, limits=limits
    )


WATTS = st.integers(1, 2000).map(float) | st.integers(10, 20000).map(lambda tenths: tenths / 10)
BEATS = st.integers(30, 220).map(float) | st.integers(300, 2200).map(lambda tenths: tenths / 10)
LONG_ENOUGH = st.integers(WARM_UP + KEPT, WARM_UP + KEPT + 700)


@given(WATTS, BEATS, LONG_ENOUGH)
def test_a_constant_ride_has_a_decoupling_of_zero(watts: float, beats: float, ride: int) -> None:
    found = assess([float(s) for s in range(ride)], [watts] * ride, [beats] * ride)

    assert isinstance(found, Steady)
    assert found.decoupling_percent == 0


@given(
    WATTS,
    st.integers(40, 150).map(float),
    st.integers(101, 140).map(lambda hundredths: hundredths / 100),
    LONG_ENOUGH,
)
def test_a_heart_rate_scaled_up_in_the_second_half_is_above_zero(
    watts: float, beats: float, scale: float, ride: int
) -> None:
    """By a factor f the ratio falls to 1/f of itself."""
    half = (ride - WARM_UP) // 2
    heart_rate = [beats] * (ride - half) + [beats * scale] * half
    found = assess([float(s) for s in range(ride)], [watts] * ride, heart_rate)

    assert isinstance(found, Steady)
    assert found.decoupling_percent > 0
    assert math.isclose(found.decoupling_percent, (1 - 1 / scale) * 100, rel_tol=1e-6)
