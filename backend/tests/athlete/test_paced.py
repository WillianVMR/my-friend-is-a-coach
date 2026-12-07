"""The load of a run and of a swim (spec 8.5). Every activity is made up.

hours x (average speed / threshold speed)^k x 100, k = 2 for a run and 3 for
a swim; the average speed is distance / moving time, and the threshold comes
as a pace, seconds per kilometre or per 100 m.
"""

from collections.abc import Callable

import pytest

from app.athlete.paced import run_load, swim_load


def test_an_hour_at_a_runs_threshold_speed_scores_100() -> None:
    # 250 s/km is 4 m/s; an hour at 4 m/s is 14,400 m.
    assert run_load(3600, 14_400.0, 250.0) == pytest.approx(100.0)


def test_an_hour_at_a_swims_css_scores_100() -> None:
    # 100 s/100 m is 1 m/s; an hour at 1 m/s is 3,600 m.
    assert swim_load(3600, 3600.0, 100.0) == pytest.approx(100.0)


def test_half_an_hour_faster_than_a_runs_threshold() -> None:
    # 1.1 x 4 m/s over 1,800 s is 7,920 m: 0.5 x 1.1^2 x 100 = 60.5.
    assert run_load(1800, 7920.0, 250.0) == pytest.approx(0.5 * 1.21 * 100)


def test_half_an_hour_faster_than_a_swims_css() -> None:
    # 1.1 x 1 m/s over 1,800 s is 1,980 m: 0.5 x 1.1^3 x 100 = 66.55.
    assert swim_load(1800, 1980.0, 100.0) == pytest.approx(0.5 * 1.331 * 100)


def test_slower_than_threshold_scores_less_than_its_hours() -> None:
    # A run at 3 m/s for 2 h against 4 m/s: 2 x (3 / 4)^2 x 100 = 112.5.
    assert run_load(7200, 21_600.0, 250.0) == pytest.approx(112.5)
    # A swim at 0.8 m/s for 45 min against 1 m/s: 0.75 x 0.8^3 x 100 = 38.4.
    assert swim_load(2700, 2160.0, 100.0) == pytest.approx(38.4)


def test_a_css_on_a_half_second() -> None:
    # 100.5 s/100 m; 1,800 m in 1,809 s is exactly that speed: 1809 / 3600 x 100.
    assert swim_load(1809, 1800.0, 100.5) == pytest.approx(1809 / 3600 * 100)


@pytest.mark.parametrize("formula", [run_load, swim_load])
@pytest.mark.parametrize(
    ("moving_seconds", "distance_m", "pace"),
    [
        pytest.param(None, 3600.0, 100.0, id="no moving time"),
        pytest.param(0, 3600.0, 100.0, id="a moving time of zero"),
        pytest.param(-60, 3600.0, 100.0, id="a moving time below zero"),
        pytest.param(3600, None, 100.0, id="no distance"),
        pytest.param(3600, 0.0, 100.0, id="a distance of zero"),
        pytest.param(3600, -10.0, 100.0, id="a distance below zero"),
        pytest.param(3600, 3600.0, None, id="no threshold"),
        pytest.param(3600, 3600.0, 0.0, id="a threshold of zero"),
        pytest.param(3600, 3600.0, -100.0, id="a threshold below zero"),
    ],
)
def test_without_what_it_needs_there_is_no_load(
    formula: Callable[[int | None, float | None, float | None], float | None],
    moving_seconds: int | None,
    distance_m: float | None,
    pace: float | None,
) -> None:
    assert formula(moving_seconds, distance_m, pace) is None
