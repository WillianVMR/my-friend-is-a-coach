"""A run's best efforts, from the definition, on made-up runs (spec 8.3)."""

import math

import pytest

from app.athlete.grade import DESCENTS, WINDOW_M, grade_factor
from app.athlete.run_curve import (
    CURVE_DURATIONS,
    HOLE_LIMIT_SECONDS,
    Refused,
    RunEfforts,
    run_efforts,
)

# Minetti's curve at a 10% slope, up and down, over the flat (`app.athlete.grade`).
UP_010 = 5.968214 / 3.6


def efforts(
    time: list[float], distance: list[float], altitude: list[float] | None = None
) -> RunEfforts:
    found = run_efforts(time, distance, altitude)
    assert isinstance(found, RunEfforts)
    return found


def even(seconds: int, speed: float, step: int = 1) -> tuple[list[float], list[float]]:
    time = [float(s) for s in range(0, seconds + 1, step)]
    return time, [speed * s for s in time]


def test_an_even_run_covers_its_speed_times_each_duration() -> None:
    time, distance = even(1800, 4.0)

    found = efforts(time, distance, [100.0] * len(time))

    assert list(found.recorded) == list(CURVE_DURATIONS)
    assert found.recorded == pytest.approx({d: 4.0 * d for d in CURVE_DURATIONS})
    # On the flat the two forms are the same.
    assert found.flat == pytest.approx(found.recorded)


def test_an_even_run_sampled_unevenly_gives_what_it_gives_sampled_each_second() -> None:
    time = [0.0, 1.0, 4.0, 9.0, 10.0, 16.0, 17.0]
    while time[-1] < 1800:
        time.append(time[-1] + (3 if len(time) % 2 else 7))
    distance = [3.5 * t for t in time]

    found = efforts(time, distance)

    span = math.floor(time[-1])
    assert found.recorded == pytest.approx({d: 3.5 * d for d in CURVE_DURATIONS if d <= span})


def test_a_faster_stretch_inside_a_slow_run_holds_the_short_bests() -> None:
    # Ten minutes at 2.5 m/s, five at 4 m/s, fifteen at 2.5 m/s.
    speeds = [2.5] * 600 + [4.0] * 300 + [2.5] * 900
    distance = [0.0]
    for speed in speeds:
        distance.append(distance[-1] + speed)
    time = [float(s) for s in range(len(distance))]

    found = efforts(time, distance)

    assert found.recorded[180] == pytest.approx(4.0 * 180)
    assert found.recorded[300] == pytest.approx(4.0 * 300)
    assert found.recorded[360] == pytest.approx(4.0 * 300 + 2.5 * 60)
    assert found.recorded[600] == pytest.approx(4.0 * 300 + 2.5 * 300)
    assert found.recorded[1800] == pytest.approx(distance[-1])


def test_a_stop_is_time_that_passes_so_an_effort_across_it_is_slower() -> None:
    # Ten minutes at 3 m/s, two minutes stopped with the watch paused (no samples),
    # ten minutes at 3 m/s.
    before = [float(s) for s in range(601)]
    after = [float(s) for s in range(720, 1321)]
    time = before + after
    distance = [3.0 * s for s in before] + [1800.0 + 3.0 * (s - 720) for s in after]

    found = efforts(time, distance)

    assert found.recorded[600] == pytest.approx(1800.0)
    # Fifteen minutes hold at most 780 s of running and the 120 s of the stop.
    assert found.recorded[900] == pytest.approx(3.0 * 780)
    assert found.recorded[1200] == pytest.approx(3.0 * 1080)
    # The run lasted 22 minutes on the clock: 25 and 30 minutes are beyond it.
    assert max(found.recorded) == 1200
    assert 1500 not in found.recorded


def test_a_stop_recorded_with_the_watch_on_counts_the_same() -> None:
    time = [float(s) for s in range(1322)]
    distance = [3.0 * min(s, 600) + 3.0 * max(0, s - 720) for s in range(1322)]

    found = efforts(time, distance)

    assert found.recorded[900] == pytest.approx(3.0 * 780)


def test_a_hill_both_ways_is_worth_more_climbing_and_less_coming_down() -> None:
    # Ten minutes at 3 m/s up a 10% slope, ten minutes back down it.
    time = [float(s) for s in range(1201)]
    distance = [3.0 * s for s in range(1201)]
    altitude = [100.0 + 0.3 * min(s, 1200 - s) for s in range(1201)]

    found = efforts(time, distance, altitude)

    assert found.recorded[300] == pytest.approx(900.0)
    assert found.flat is not None
    # A window of climbing only, away from the top.
    assert found.flat[180] == pytest.approx(540.0 * UP_010)
    assert found.flat[300] == pytest.approx(900.0 * UP_010)
    # The whole run: its flat-equivalent distance over its distance is its grade factor.
    factor = grade_factor(time, distance, altitude, descents=DESCENTS, window_m=WINDOW_M)
    assert factor is not None
    assert found.flat[1200] == pytest.approx(3600.0 * factor)
    assert found.flat[1200] < found.flat[600] + 1800.0


def test_a_run_without_an_altitude_profile_has_no_flat_equivalent_form() -> None:
    time, distance = even(600, 3.0)

    assert efforts(time, distance).flat is None
    assert efforts(time, distance, [math.nan] * len(time)).flat is None
    # A profile shorter than one window of the slope.
    assert efforts(time, distance, [100.0, 100.0]).flat is None


def test_a_sample_without_an_altitude_counts_its_steps_as_flat() -> None:
    time = [float(s) for s in range(601)]
    distance = [3.0 * s for s in range(601)]
    altitude = [100.0 + 0.3 * s if s >= 300 else math.nan for s in range(601)]

    found = efforts(time, distance, altitude)

    assert found.flat is not None
    assert found.flat[180] == pytest.approx(540.0 * UP_010)
    factor = grade_factor(time, distance, altitude, descents=DESCENTS, window_m=WINDOW_M)
    assert factor is not None
    assert found.flat[600] == pytest.approx(1800.0 * factor)


def test_a_short_hole_is_a_straight_line_across_it() -> None:
    time, distance = even(900, 3.0)
    gone = set(range(301, 301 + int(HOLE_LIMIT_SECONDS) - 1))
    kept = [k for k in range(len(time)) if k not in gone]

    found = efforts([time[k] for k in kept], [distance[k] for k in kept])

    assert found.recorded == pytest.approx({d: 3.0 * d for d in CURVE_DURATIONS if d <= 900})


def test_a_hole_longer_than_the_limit_refuses_the_recording() -> None:
    time, distance = even(900, 3.0)
    gone = set(range(301, 301 + int(HOLE_LIMIT_SECONDS) + 1))
    kept = [k for k in range(len(time)) if k not in gone]

    assert run_efforts([time[k] for k in kept], [distance[k] for k in kept]) == Refused("hole")


def test_missing_samples_are_left_out_and_may_make_a_hole() -> None:
    time, distance = even(900, 3.0)
    short = [math.nan if 300 < k < 320 else d for k, d in enumerate(distance)]
    long = [math.nan if 300 < k < 340 else d for k, d in enumerate(distance)]

    assert efforts(time, short).recorded[900] == pytest.approx(2700.0)
    assert run_efforts(time, long) == Refused("hole")


def test_a_distance_that_falls_refuses_the_recording_and_rounding_does_not() -> None:
    time, distance = even(600, 3.0)
    fallen = list(distance)
    fallen[300] = distance[299] - 2.0
    jitter = list(distance)
    jitter[300] = distance[299] - 0.5

    assert run_efforts(time, fallen) == Refused("distance_falls")
    assert efforts(time, jitter).recorded[600] == pytest.approx(1800.0)


@pytest.mark.parametrize(
    ("time", "distance"),
    [
        ([], []),
        ([0.0], [0.0]),
        ([0.0, 1.0, 2.0], [math.nan, 3.0, math.nan]),
        ([0.0, 0.0, 0.0], [0.0, 3.0, 6.0]),
    ],
)
def test_fewer_than_two_samples_refuse_the_recording(
    time: list[float], distance: list[float]
) -> None:
    assert run_efforts(time, distance) == Refused("too_few_samples")


def test_a_run_shorter_than_a_duration_has_no_value_there() -> None:
    time, distance = even(250, 3.0)

    found = efforts(time, distance, [100.0] * len(time))

    assert found.recorded == pytest.approx({180: 540.0, 240: 720.0})
    assert efforts(*even(179, 3.0)).recorded == {}


def test_a_run_as_a_watch_records_it_reaches_thirty_minutes_and_gives_a_fit() -> None:
    # Made up the way a watch records: the clock starts late, the distance is missing
    # for the first samples, the steps are 1 to 4 s, and a 40 s stop is paused.
    time, distance, moved = [], [], 0.0
    t = 7.0
    while t < 7.0 + 2700:
        time.append(t)
        distance.append(moved if t > 12 else math.nan)
        step = 1.0 + (len(time) % 4)
        if 1200 <= t < 1200 + step:
            step = 40.0
        else:
            moved += 3.2 * step
        t += step

    from datetime import date

    from app.athlete.critical_speed import RunEffort, assess

    found = efforts(time, distance, [50.0] * len(time))

    assert list(found.recorded) == list(CURVE_DURATIONS)
    day = date(2026, 6, 30)
    assessed = assess([RunEffort(s, m, day) for s, m in found.recorded.items()], 330)
    assert assessed.no_fit is None
    # 3.2 m/s is 312.5 s/km. The 25 and 30-minute efforts cannot avoid the stop, which
    # lowers them, so the line is a little less steep: 320 s/km.
    assert found.recorded[1200] == pytest.approx(3.2 * 1200)
    assert found.recorded[1800] == pytest.approx(3.2 * 1760)
    assert assessed.pace == 320
