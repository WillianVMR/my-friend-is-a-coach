"""Properties of a recording thinned for a chart (`app.adaptation.thinned`), over made-up
recordings with pauses and missing samples."""

import itertools
import math

from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.measured import laid, on_seconds
from app.adaptation.thinned import POINTS, Thinned, moments, thin

NAN = math.nan

# Mostly the steps a watch records at, sometimes a pause.
STEPS = st.one_of(st.integers(1, 10), st.integers(1, 10), st.integers(1, 10), st.integers(11, 3600))
READINGS = st.one_of(st.floats(-500, 2_000), st.floats(-500, 2_000), st.just(NAN))

Recording = tuple[list[float], dict[str, list[float]]]


@st.composite
def recordings(draw: st.DrawFn) -> Recording:
    """A time channel that starts at 0, and two channels as long; at times empty."""
    count = draw(st.integers(0, 80))
    time: list[float] = []
    if count:
        steps = draw(st.lists(STEPS, min_size=count - 1, max_size=count - 1))
        time = [float(moment) for moment in itertools.accumulate(steps, initial=0)]
    return time, {
        name: draw(st.lists(READINGS, min_size=count, max_size=count))
        for name in ("watts", "altitude")
    }


POINT_COUNTS = st.one_of(st.just(POINTS), st.integers(1, 600))


def readings_by_point(
    time: list[float], samples: list[float], thinned: Thinned
) -> list[list[float]]:
    """The readings of each point, found the slow way: every second asked of every point."""
    seconds = list(zip(moments(time), laid(samples, on_seconds(time)), strict=True))
    return [
        [
            one
            for moment, one in seconds
            if start <= moment < start + thinned.point_seconds and not math.isnan(one)
        ]
        for start in thinned.seconds
    ]


@given(recordings(), POINT_COUNTS)
def test_never_more_points_than_asked_and_no_longer_than_needed(
    recording: Recording, points: int
) -> None:
    time, channels = recording
    thinned = thin(time, channels, points=points)
    assert len(thinned.seconds) <= points
    assert thinned.seconds == tuple(
        index * thinned.point_seconds for index in range(len(thinned.seconds))
    )
    if thinned.point_seconds > 1:
        # Points one second shorter would have been too many.
        end = int(max(moments(time))) + 1
        assert math.ceil(end / (thinned.point_seconds - 1)) > points


@given(recordings(), POINT_COUNTS)
def test_everything_is_as_long_as_the_points(recording: Recording, points: int) -> None:
    time, channels = recording
    thinned = thin(time, channels, points=points)
    assert list(thinned.channels) == list(channels)
    for channel in thinned.channels.values():
        lengths = {len(channel.mean), len(channel.highest), len(channel.last)}
        assert lengths == {len(thinned.seconds)}


@given(recordings(), POINT_COUNTS)
def test_the_highest_reading_is_never_lost(recording: Recording, points: int) -> None:
    time, channels = recording
    thinned = thin(time, channels, points=points)
    for name, samples in channels.items():
        readings = [one for one in samples if not math.isnan(one)]
        highest = [one for one in thinned.channels[name].highest if one is not None]
        assert max(highest, default=None) == max(readings, default=None)


@given(recordings(), POINT_COUNTS)
def test_a_point_is_within_its_own_readings(recording: Recording, points: int) -> None:
    time, channels = recording
    thinned = thin(time, channels, points=points)
    for name, samples in channels.items():
        channel = thinned.channels[name]
        for mean, highest, last, readings in zip(
            channel.mean,
            channel.highest,
            channel.last,
            readings_by_point(time, samples, thinned),
            strict=True,
        ):
            if not readings:
                assert (mean, highest, last) == (None, None, None)
                continue
            assert mean is not None
            assert min(readings) - 1e-9 <= mean <= max(readings) + 1e-9
            assert highest == max(readings)
            # Time only goes forwards here, so the latest is the last in the recording.
            assert last == readings[-1]


@given(recordings(), POINT_COUNTS)
def test_the_same_recording_gives_the_same_points(recording: Recording, points: int) -> None:
    time, channels = recording
    assert thin(time, channels, points=points) == thin(time, channels, points=points)


@given(st.lists(READINGS, max_size=120))
def test_a_short_recording_every_second_is_the_channel_itself(samples: list[float]) -> None:
    time = [float(second) for second in range(len(samples))]
    thinned = thin(time, {"watts": samples})
    assert thinned.point_seconds == 1
    expected = tuple(None if math.isnan(one) else one for one in samples)
    assert thinned.channels["watts"].mean == expected
