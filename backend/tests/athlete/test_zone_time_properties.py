"""Properties of the time at each power and at each speed. Every recording is drawn."""

import math
from dataclasses import dataclass
from itertools import accumulate

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.athlete.heart import MAX_STEP_SECONDS, counted_seconds
from app.athlete.quality import POWER_CEILING_WATTS
from app.athlete.zone_time import SPEED_CEILING, time_at_power, time_at_speed

NAN = math.nan

WINDOWS = st.sampled_from([None, 5.0, 10.0, 30.0])

# Every way a sample may be no power or no speed.
UNUSABLE_POWER = [NAN, -5.0, POWER_CEILING_WATTS + 500]
UNUSABLE_SPEED = [NAN, -0.5, SPEED_CEILING + 5]


@dataclass(frozen=True)
class Recording:
    times: list[float]
    distance: list[float] | None
    power: list[float]
    speed: list[float]


@st.composite
def recordings(draw: st.DrawFn, *, usable: bool) -> Recording:
    """A recording with uneven steps, pauses, steps back and stops.

    With `usable` every power and every speed is one; without, some are not, and some
    samples have no time or no distance.
    """
    n = draw(st.integers(0, 60))

    def channel(values: st.SearchStrategy[float]) -> list[float]:
        return draw(st.lists(values, min_size=n, max_size=n))

    steps = channel(st.sampled_from([1.0, 1.0, 1.0, 0.0, 2.5, 10.0, 10.5, 60.0, -3.0]))
    times = list(accumulate(steps))
    power = st.integers(0, 600).map(float)
    speed = st.integers(0, 700).map(lambda hundredths: hundredths / 100)
    if not usable:
        power = power | st.sampled_from(UNUSABLE_POWER)
        speed = speed | st.sampled_from(UNUSABLE_SPEED)
        times = [NAN if lost else time for time, lost in zip(times, channel(LOST), strict=True)]
    distance = None
    if draw(st.booleans()):
        distance = list(accumulate(channel(st.sampled_from([3.0, 5.0, 0.0]))))
        if not usable:
            distance = [NAN if lost else d for d, lost in zip(distance, channel(LOST), strict=True)]
    return Recording(times, distance, channel(power), channel(speed))


LOST = st.sampled_from([0.0] * 9 + [1.0])


def by_the_definition(times: list[float], values: list[float], window: float) -> list[float]:
    """Each sample's average by a scan back from it; NaN for a sample with none."""
    averages = []
    for i, now in enumerate(times):
        held: list[float] = []
        later = now
        for k in range(i, -1, -1):
            if not math.isfinite(now):
                break
            if not math.isfinite(times[k]):
                continue
            if not 0 <= later - times[k] <= MAX_STEP_SECONDS or times[k] <= now - window:
                break
            later = times[k]
            if 0 <= values[k] <= POWER_CEILING_WATTS:
                held.append(values[k])
        averages.append(sum(held) / len(held) if held else NAN)
    return averages


@given(recordings(usable=False), WINDOWS)
def test_no_more_time_than_counts(made: Recording, window: float | None) -> None:
    counts = sum(counted_seconds(made.times, made.distance, len(made.times)))

    power = time_at_power(made.times, made.power, made.distance, window_seconds=window)
    speed = time_at_speed(made.times, made.speed, made.distance, ratios=None, window_seconds=window)

    assert sum(power) <= counts + 1e-9
    assert sum(speed) <= counts + 1e-9


@given(recordings(usable=True), WINDOWS)
def test_every_second_that_counts_is_in_when_every_sample_is_usable(
    made: Recording, window: float | None
) -> None:
    # With no window, and with any: a window never changes which seconds count.
    counts = sum(counted_seconds(made.times, made.distance, len(made.times)))

    power = time_at_power(made.times, made.power, made.distance, window_seconds=window)
    speed = time_at_speed(made.times, made.speed, made.distance, ratios=None, window_seconds=window)

    assert sum(power) == pytest.approx(counts, abs=1e-9)
    assert sum(speed) == pytest.approx(counts, abs=1e-9)


@given(recordings(usable=False), WINDOWS)
def test_ratios_of_one_change_nothing(made: Recording, window: float | None) -> None:
    ones = [1.0] * len(made.times)

    assert time_at_speed(
        made.times, made.speed, made.distance, ratios=ones, window_seconds=window
    ) == time_at_speed(made.times, made.speed, made.distance, ratios=None, window_seconds=window)


@given(recordings(usable=False), st.sampled_from([5.0, 10.0, 30.0]))
def test_the_moving_average_is_the_one_of_the_definition(made: Recording, window: float) -> None:
    # The averages by a scan, then read as recorded, give the same list.
    averages = by_the_definition(made.times, made.power, window)

    assert time_at_power(
        made.times, made.power, made.distance, window_seconds=window
    ) == time_at_power(made.times, averages, made.distance, window_seconds=None)
