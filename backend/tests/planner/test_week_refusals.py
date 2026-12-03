"""What the week builder refuses (`app.planner.week`): its inputs, and a week it cannot build.

The Polarized file and the usual week of `tests.planner.week_inputs` unless a
test says otherwise. Each refusal is checked with its exact sentence.
"""

import math
from pathlib import Path
from typing import Any

import pytest

from app.athlete.preferences import Preferences
from app.planner.model import Snapshot
from app.planner.week import Refusal, build_week
from tests.methodology.documents import lthr
from tests.planner.week_inputs import inputs
from tests.validation.weeks import methodology, set_rule

NO_FTP = "A week cannot be planned without an FTP."
NO_LTHR = "Easy rides outdoors and sessions by heart rate cannot be planned without an LTHR."

INDOOR_WISHES = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="trainer")


# --- the inputs ---------------------------------------------------------------------------


@pytest.mark.parametrize("level", [-1, 1.5, True, "1"])
def test_a_level_that_is_not_a_whole_number_from_zero_is_refused(level: Any) -> None:
    with pytest.raises(ValueError, match="level"):
        inputs(levels={"bike_short_intervals": level})


@pytest.mark.parametrize("fitness", [math.nan, math.inf, -math.inf, True])
def test_a_fitness_that_is_not_a_finite_number_is_refused(fitness: Any) -> None:
    with pytest.raises(ValueError, match="fitness"):
        inputs(fitness=fitness)


def test_a_level_of_zero_and_a_negative_fitness_are_accepted() -> None:
    # A fitness may be below zero on paper: it is what the caller worked out.
    given = inputs(levels={"bike_short_intervals": 0}, fitness=-1.0)

    assert given.levels == {"bike_short_intervals": 0}


# --- the thresholds -----------------------------------------------------------------------


def test_no_ftp_is_refused() -> None:
    answer = build_week(inputs(snapshot=Snapshot(ftp=None, lthr=160.0)))

    assert answer == Refusal("no_ftp", NO_FTP, ())


def test_no_ftp_comes_before_no_lthr() -> None:
    answer = build_week(inputs(snapshot=Snapshot(ftp=None, lthr=None)))

    assert answer == Refusal("no_ftp", NO_FTP, ())


def test_no_ftp_is_refused_in_a_week_of_no_planned_days() -> None:
    answer = build_week(inputs(target=0.0, planned_days=0, snapshot=Snapshot(ftp=None, lthr=160.0)))

    assert answer == Refusal("no_ftp", NO_FTP, ())


def test_no_lthr_with_easy_rides_outdoors_is_refused() -> None:
    # The usual preferences ride outdoors, and the outdoor ride is by heart rate.
    answer = build_week(inputs(snapshot=Snapshot(ftp=250.0, lthr=None)))

    assert answer == Refusal("no_lthr", NO_LTHR, ())


def test_no_lthr_with_a_key_session_by_heart_rate_is_refused(tmp_path: Path) -> None:
    # The made-up file's tempo session works by heart rate here, which only a
    # file without key_bike_power_sessions_on_trainer may say; easy rides indoors.
    def tempo_by_heart_rate(data: dict[str, Any]) -> None:
        set_rule(data, "key_bike_power_sessions_on_trainer")
        tempo = data["key_sessions"]["templates"][1]
        tempo["steps"][1]["target"] = lthr(0.85, 0.9, 0.8, 0.9)

    loaded = methodology(tmp_path, tempo_by_heart_rate)
    given = inputs(
        loaded,
        snapshot=Snapshot(ftp=250.0, lthr=None),
        preferences=INDOOR_WISHES,
        levels={},
    )

    assert build_week(given) == Refusal("no_lthr", NO_LTHR, ())
