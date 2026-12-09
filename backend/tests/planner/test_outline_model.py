"""What an outline's inputs and its parts refuse: nonsense, with ValueError.

Every number is made up.
"""

import math
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from app.athlete.week import Week
from app.methodology.loader import LoadedMethodology
from app.methodology.primitives import Taper
from app.planner.outline import Outline, OutlineInputs, OutlineWeek, PlanPhase
from tests.methodology.test_schema import a_taper
from tests.planner.outlines import (
    FIRST,
    inputs,
    loaded,
    monday,
    outline_week,
    phase,
    sunday,
    week,
)

# --- refusals ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"reference_load": -1.0}, "reference load"),
        ({"reference_load": math.nan}, "reference load"),
        ({"reference_load": math.inf}, "reference load"),
        ({"reference_load": True}, "reference load"),
        ({"fitness": -0.5}, "fitness"),
        ({"fitness": math.nan}, "fitness"),
        ({"fitness": False}, "fitness"),
        ({"ceilings": {"base": -1.0}}, "ceiling"),
        ({"ceilings": {"build": math.inf}}, "ceiling"),
        ({"ceilings": {"peak": math.nan}}, "ceiling"),
        ({"ceilings": {"taper": True}}, "ceiling"),
        ({"ceilings": {"base": 100.0, "taper": "a lot"}}, "ceiling"),
        ({"ceilings": {"rest": 100.0}}, "ceiling is for a phase"),
        ({"ceilings": {"base": 100.0, "Base": 100.0}}, "ceiling is for a phase"),
        ({"first_position": -1}, "first_position"),
        ({"first_position": 3}, "first_position"),  # the cycle has places 0, 1 and 2
        ({"first_position": True}, "first_position"),
        ({"first_position": 1.0}, "first_position"),
        ({"event_day": FIRST - timedelta(days=1)}, "before the first week"),
        ({"event_day": sunday(3), "first_position": 1}, "first_position"),
        ({"first_target": -1.0}, "first week's target"),
        ({"first_target": math.nan}, "first week's target"),
        ({"first_target": math.inf}, "first week's target"),
        ({"first_target": True}, "first week's target"),
        ({"first_target": "a lot"}, "first week's target"),
    ],
)
def test_inputs_out_of_range_are_refused(
    tmp_path: Path, changes: dict[str, Any], message: str
) -> None:
    methodology = loaded(tmp_path)
    given: dict[str, Any] = {
        "methodology": methodology,
        "first_week": week(0),
        "event_day": None,
        "reference_load": 100.0,
        "fitness": 40.0,
        **changes,
    }

    with pytest.raises(ValueError, match=message):
        OutlineInputs(**given)


def test_a_first_target_of_none_or_from_zero_is_accepted(tmp_path: Path) -> None:
    methodology = loaded(tmp_path)

    assert inputs(methodology).first_target is None
    for target in (0.0, 0, 250.5):
        given = OutlineInputs(
            methodology=methodology,
            first_week=week(0),
            event_day=None,
            reference_load=100.0,
            fitness=40.0,
            first_target=target,
        )
        assert given.first_target == target


def test_ceilings_of_every_phase_from_zero_and_none_are_accepted(tmp_path: Path) -> None:
    methodology = loaded(tmp_path)

    assert inputs(methodology).ceilings == {}
    assert inputs(
        methodology, ceilings={"base": 0.0, "build": 1, "peak": 2.5, "taper": 300.0}
    ).ceilings == {"base": 0.0, "build": 1, "peak": 2.5, "taper": 300.0}


def test_a_first_week_that_does_not_run_monday_to_sunday_is_refused(tmp_path: Path) -> None:
    tuesday = FIRST + timedelta(days=1)
    with pytest.raises(ValueError, match="Monday"):
        OutlineInputs(
            methodology=loaded(tmp_path),
            first_week=Week(tuesday, tuesday + timedelta(days=6)),
            event_day=None,
            reference_load=100.0,
            fitness=40.0,
        )


def test_a_methodology_whose_base_does_not_load_by_a_step_cycle_is_refused(
    tmp_path: Path,
) -> None:
    # Only a hand-made methodology can be so: loading refuses such a file.
    methodology = loaded(tmp_path)
    taper = Taper.model_validate(a_taper([0.75, 0.5]))
    progression = methodology.methodology.progression.model_copy(update={"weekly_load": taper})
    wrong = LoadedMethodology(
        methodology=methodology.methodology.model_copy(update={"progression": progression}),
        sha256=methodology.sha256,
        file_name=methodology.file_name,
    )

    with pytest.raises(ValueError, match="step cycle"):
        inputs(wrong)


# --- the outline's own refusals ---------------------------------------------------------


def test_a_phase_refuses_a_name_and_days_upside_down() -> None:
    with pytest.raises(ValueError, match="phase is"):
        PlanPhase("rest", monday(0), sunday(0))  # type: ignore[arg-type]  # what is tested
    with pytest.raises(ValueError, match="ends on or after"):
        PlanPhase("base", sunday(0), monday(0))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"week": Week(monday(0), sunday(0) + timedelta(days=1))}, "Monday"),
        ({"phase": "rest"}, "phase"),
        ({"kind": "rest"}, "kind"),
        ({"planned_days": -1}, "planned days"),
        ({"planned_days": 8}, "planned days"),
        ({"planned_days": True}, "planned days"),
        ({"target_load": -1.0}, "target"),
        ({"target_load": math.nan}, "target"),
        ({"target_load": True}, "target"),
        ({"planned_days": 0, "target_load": 1.0}, "no planned days"),
        ({"set_by": "chance"}, "set by"),
        ({"weights": [1.0] * 7}, "weights"),
        ({"weights": (1.0,) * 6}, "weights"),
        ({"weights": (1.0,) * 8}, "weights"),
        ({"weights": (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.5)}, "weights"),
        ({"weights": (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, -0.5)}, "weights"),
        ({"weights": (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, math.nan)}, "weights"),
        ({"weights": (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, True)}, "weights"),
        ({"weights": (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, "1")}, "weights"),
        # Six planned days: Sunday is not planned and weighs nothing.
        ({"planned_days": 6, "weights": (1.0,) * 7}, "not planned weighs nothing"),
        ({"weights": (0.0,) * 7, "target_load": 1.0}, "weigh nothing aims at no load"),
    ],
)
def test_an_outline_week_refuses_nonsense(changes: dict[str, Any], message: str) -> None:
    given: dict[str, Any] = {
        "week": week(0),
        "phase": "base",
        "kind": "build",
        "planned_days": 7,
        "target_load": 100.0,
        "set_by": "progression",
        **changes,
    }

    with pytest.raises(ValueError, match=message):
        OutlineWeek(**given)


def test_an_outline_week_takes_weights_within_their_bounds() -> None:
    given = (1.0, 1.0, 0.45, 0.45, 0.45, 0.0, 1.0)

    assert OutlineWeek(week(0), "base", "build", 7, 62.0, "progression", given).weights == given
    assert OutlineWeek(week(0), "base", "build", 7, 0.0, "progression", (0.0,) * 7).weights == (
        (0.0,) * 7
    )
    assert OutlineWeek(week(0), "base", "build", 7, 100.0, "progression").weights is None


@pytest.mark.parametrize("events", [[], "none", (None,), (1,)])
def test_an_outline_refuses_events_that_are_not_a_tuple_of_events(
    tmp_path: Path, events: Any
) -> None:
    with pytest.raises(ValueError, match="tuple of EventDay"):
        OutlineInputs(**{**vars(inputs(loaded(tmp_path))), "events": events})


def test_an_outline_refuses_no_weeks() -> None:
    with pytest.raises(ValueError, match="at least one week"):
        Outline(phases=(), weeks=(), event_day=None)


def test_an_outline_refuses_weeks_that_do_not_follow_one_another() -> None:
    with pytest.raises(ValueError, match="follow one another"):
        Outline(phases=(), weeks=(outline_week(0), outline_week(2)), event_day=None)
    with pytest.raises(ValueError, match="follow one another"):
        Outline(phases=(), weeks=(outline_week(1), outline_week(0)), event_day=None)


def test_an_outline_refuses_an_event_outside_its_last_week() -> None:
    with pytest.raises(ValueError, match="last week"):
        Outline(
            phases=(),
            weeks=(outline_week(0), outline_week(1)),
            event_day=sunday(0),
        )
    with pytest.raises(ValueError, match="last week"):
        Outline(phases=(), weeks=(outline_week(0),), event_day=monday(1))


def test_an_outline_refuses_planned_days_that_are_not_the_days_before_the_event() -> None:
    # An event on Sunday leaves six days, not seven.
    with pytest.raises(ValueError, match="planned days"):
        Outline(phases=(), weeks=(outline_week(0),), event_day=sunday(0))
    # Without an event, every week has seven.
    with pytest.raises(ValueError, match="planned days"):
        Outline(phases=(), weeks=(outline_week(0, planned_days=6),), event_day=None)
    # A week before the last has seven.
    with pytest.raises(ValueError, match="planned days"):
        Outline(
            phases=(),
            weeks=(outline_week(0, planned_days=6), outline_week(1, planned_days=6)),
            event_day=sunday(1),
        )


def test_a_hand_made_outline_with_its_days_right_is_accepted() -> None:
    made = Outline(
        phases=(phase("base", monday(0), sunday(1)),),
        weeks=(outline_week(0), outline_week(1, planned_days=6)),
        event_day=sunday(1),
    )

    assert made.weeks[1].planned_days == 6
