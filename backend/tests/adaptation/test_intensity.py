"""The seconds in each zone from the time at each value. Every number is made up."""

import math
from collections.abc import Callable, Sequence

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.adaptation.intensity import (
    Lap,
    ZoneSeconds,
    heart_zone_seconds,
    power_zone_seconds,
    speed_zone_seconds,
    swim_zone_seconds,
)
from app.planner.zones import Zone, zone_of

Zoned = Callable[[Sequence[float], float], ZoneSeconds]

ALL: list[Zoned] = [power_zone_seconds, speed_zone_seconds, heart_zone_seconds]


def only(item: int) -> list[float]:
    """A minute at one item and nothing at the others."""
    return [0.0] * item + [60.0]


def in_zone(zone: Zone) -> ZoneSeconds:
    return ZoneSeconds(**({"low": 0.0, "moderate": 0.0, "high": 0.0} | {zone: 60.0}))


# --- the boundaries ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("watts", "zone"),
    [
        (0, "low"),
        # 75% of 200 W, included in low.
        (150, "low"),
        (151, "moderate"),
        # The FTP itself, included in moderate.
        (200, "moderate"),
        (201, "high"),
    ],
)
def test_a_power_lands_where_a_planned_step_at_it_does(watts: int, zone: Zone) -> None:
    fraction = watts / 200

    assert power_zone_seconds(only(watts), 200.0) == in_zone(zone)
    assert zone_of("ftp", (fraction, fraction)) == zone


@pytest.mark.parametrize(
    ("hundredths", "zone"),
    [
        (0, "low"),
        # 4:10 per km is 4 m/s. 88% of it is 3.52 m/s, included in low.
        (352, "low"),
        (353, "moderate"),
        # The threshold speed itself, included in moderate.
        (400, "moderate"),
        (401, "high"),
    ],
)
def test_a_speed_lands_where_a_planned_step_at_it_does(hundredths: int, zone: Zone) -> None:
    fraction = hundredths / 400

    assert speed_zone_seconds(only(hundredths), 250.0) == in_zone(zone)
    assert zone_of("threshold_pace", (fraction, fraction)) == zone


@pytest.mark.parametrize(
    ("beats", "zone"),
    [
        (143, "low"),
        # 90% of 160 bpm, included in moderate.
        (144, "moderate"),
        (159, "moderate"),
        # The LTHR itself, included in high.
        (160, "high"),
        (161, "high"),
    ],
)
def test_a_heart_rate_lands_where_a_planned_step_at_it_does(beats: int, zone: Zone) -> None:
    fraction = beats / 160

    assert heart_zone_seconds(only(beats), 160.0) == in_zone(zone)
    assert zone_of("lthr", (fraction, fraction)) == zone


@pytest.mark.parametrize(
    ("pace", "zone"),
    [
        (107.0, "low"),
        (106.5, "low"),
        # CSS + 6 s, included in moderate.
        (106.0, "moderate"),
        (105.5, "moderate"),
        # The CSS itself, included in moderate.
        (100.0, "moderate"),
        (99.5, "high"),
    ],
)
def test_a_lap_lands_where_a_planned_swim_step_at_its_pace_does(pace: float, zone: Zone) -> None:
    # 1:40 per 100 m, and a lap of 400 m.
    seconds = 4 * pace

    assert swim_zone_seconds([Lap("work", 400.0, seconds)], 100.0) == ZoneSeconds(
        **({"low": 0.0, "moderate": 0.0, "high": 0.0} | {zone: seconds})
    )
    assert zone_of("css", (pace - 100, pace - 100)) == zone


# --- laps ---------------------------------------------------------------------------------------


def test_the_laps_of_a_swim_are_added_up_and_its_rests_count_nothing() -> None:
    laps = [
        Lap("work", 400.0, 440.0),  # 1:50, low
        Lap("recovery", 0.0, 30.0),
        Lap("work", 200.0, 206.5),  # 1:43.25, moderate
        Lap("recovery", 25.0, 40.0),
        Lap("other", 100.0, 90.0),
        Lap("work", 50.0, 45.0),  # 1:30, high
        Lap("work", 100.0, 110.0),  # 1:50, low
    ]

    assert swim_zone_seconds(laps, 100.0) == ZoneSeconds(low=550.0, moderate=206.5, high=45.0)


@pytest.mark.parametrize(
    ("distance_m", "moving_seconds"),
    [
        (None, 60.0),
        (0.0, 60.0),
        (-50.0, 60.0),
        (math.nan, 60.0),
        (100.0, None),
        (100.0, 0.0),
        (100.0, -1.0),
        (100.0, math.inf),
    ],
)
def test_a_lap_without_a_distance_and_a_time_counts_nothing(
    distance_m: float | None, moving_seconds: float | None
) -> None:
    assert swim_zone_seconds([Lap("work", distance_m, moving_seconds)], 100.0).total == 0


@pytest.mark.parametrize("css", [0.0, -1.0, math.nan, math.inf])
def test_a_css_that_is_none_is_refused(css: float) -> None:
    with pytest.raises(ValueError, match="threshold"):
        swim_zone_seconds([], css)


# --- the sums ----------------------------------------------------------------------------------


def test_the_seconds_of_a_zone_are_added_up() -> None:
    time_at = [0.0] * 251
    time_at[0], time_at[100], time_at[150] = 5.0, 600.0, 300.0
    time_at[180], time_at[200] = 120.0, 60.5
    time_at[250] = 30.0

    seconds = power_zone_seconds(time_at, 200.0)

    assert seconds == ZoneSeconds(low=905.0, moderate=180.5, high=30.0)
    assert seconds.total == 1115.5


@pytest.mark.parametrize("zoned", ALL)
def test_no_time_is_no_seconds(zoned: Zoned) -> None:
    assert zoned([], 200.0) == ZoneSeconds(low=0.0, moderate=0.0, high=0.0)
    assert zoned([], 200.0).total == 0.0


@pytest.mark.parametrize("zoned", ALL)
@pytest.mark.parametrize("threshold", [0.0, -1.0, math.nan, math.inf])
def test_a_threshold_that_is_none_is_refused(zoned: Zoned, threshold: float) -> None:
    # With no time at all too, so what is wrong shows whatever the recording.
    with pytest.raises(ValueError, match="threshold"):
        zoned([], threshold)


# --- properties --------------------------------------------------------------------------------


@st.composite
def times_at(draw: st.DrawFn, top: int) -> list[float]:
    """A time at each value: a few items up to `top` with half a second to an hour each."""
    items = draw(st.dictionaries(st.integers(0, top), st.integers(1, 7200), max_size=12))
    time_at = [0.0] * (max(items, default=-1) + 1)
    for item, halves in items.items():
        time_at[item] = halves / 2
    return time_at


@given(times_at(600), st.integers(80, 400))
def test_the_zones_of_a_power_add_up(time_at: list[float], ftp: int) -> None:
    assert power_zone_seconds(time_at, ftp).total == pytest.approx(sum(time_at), abs=1e-9)


@given(times_at(700), st.integers(170, 480))
def test_the_zones_of_a_speed_add_up(time_at: list[float], pace: int) -> None:
    assert speed_zone_seconds(time_at, pace).total == pytest.approx(sum(time_at), abs=1e-9)


@given(times_at(220), st.integers(120, 200))
def test_the_zones_of_a_heart_rate_add_up(time_at: list[float], lthr: int) -> None:
    assert heart_zone_seconds(time_at, lthr).total == pytest.approx(sum(time_at), abs=1e-9)


def no_higher(after: ZoneSeconds, before: ZoneSeconds) -> bool:
    """Whether no time moved to a higher zone."""
    return after.high <= before.high and after.low >= before.low


@given(times_at(600), st.integers(80, 400), st.integers(0, 100))
def test_a_higher_ftp_moves_no_time_to_a_higher_zone(
    time_at: list[float], ftp: int, more: int
) -> None:
    assert no_higher(power_zone_seconds(time_at, ftp + more), power_zone_seconds(time_at, ftp))


@given(times_at(700), st.integers(270, 480), st.integers(0, 100))
def test_a_faster_threshold_pace_moves_no_time_to_a_higher_zone(
    time_at: list[float], pace: int, faster: int
) -> None:
    assert no_higher(speed_zone_seconds(time_at, pace - faster), speed_zone_seconds(time_at, pace))


@given(times_at(220), st.integers(120, 200), st.integers(0, 30))
def test_a_higher_lthr_moves_no_time_to_a_higher_zone(
    time_at: list[float], lthr: int, more: int
) -> None:
    assert no_higher(heart_zone_seconds(time_at, lthr + more), heart_zone_seconds(time_at, lthr))


@given(
    st.lists(st.tuples(st.integers(1, 60), st.integers(80, 300)), max_size=12),
    st.integers(60, 180),
    st.integers(0, 60),
)
def test_a_faster_css_moves_no_lap_to_a_higher_zone_and_the_laps_add_up(
    swum: list[tuple[int, int]], css: int, faster: int
) -> None:
    """Laps of 25 m to 1,500 m, each at a pace of halves of a second per 100 m."""
    laps = [Lap("work", 25.0 * lengths, 0.25 * lengths * pace / 2) for lengths, pace in swum]
    before = swim_zone_seconds(laps, css + faster)

    assert before.total == sum(lap.moving_seconds or 0 for lap in laps)
    assert no_higher(swim_zone_seconds(laps, css), before)
