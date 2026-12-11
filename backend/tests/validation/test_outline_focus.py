"""The checks of an outline with a focus block: P-PHASES lets a base with a focus follow a
base without one, and B-FOCUS holds the block to the end of the plan and to a recovery
week (step 16 of stage 3, part 2).

Every outline is made by hand, on the made-up file of `tests.planner.outlines`
(2 build weeks, then 1 recovery week, a recovery week at least every 3 weeks).
"""

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.methodology.loader import LoadedMethodology
from app.planner.outline import Outline, PlanPhase
from app.validation.outline import validate_outline
from app.validation.violation import INVARIANTS, Where, case_of
from tests.planner.outlines import loaded, monday, no_ramp, outline, outline_week, sunday


def on(day: date) -> Where:
    """Where a phase starts: the day, in its week."""
    return Where(day - timedelta(days=day.weekday()), day)


def found(made: Outline, methodology: LoadedMethodology) -> list[tuple[Any, ...]]:
    """Every violation as (invariant, case, where), in the validator's order."""
    return [
        (one.invariant, one.case, one.where) for one in validate_outline(made, methodology, 40.0)
    ]


def four_weeks(*kinds: str) -> tuple[Any, ...]:
    return tuple(outline_week(n, "base", kind) for n, kind in enumerate(kinds))  # type: ignore[arg-type]


# --- the table -----------------------------------------------------------------------------


def test_b_focus_stands_after_b_taper_with_two_cases_of_no_number() -> None:
    ids = [one.id for one in INVARIANTS]
    assert ids.index("B-FOCUS") == ids.index("B-TAPER") + 1
    assert ids.index("P-PHASES") == ids.index("B-FOCUS") + 1
    assert next(one.scope for one in INVARIANTS if one.id == "B-FOCUS") == "block"
    assert case_of("B-FOCUS", "not_last_phase").unit is None
    assert case_of("B-FOCUS", "last_week_not_recovery").unit is None
    assert case_of("B-FOCUS", "not_last_phase").sentence == (
        "This phase with a focus is not the plan's last phase, and a focus block ends the plan."
    )
    assert case_of("B-FOCUS", "last_week_not_recovery").sentence == (
        "The last week of this phase with a focus is not a recovery week, and the test week is one."
    )


# --- what passes ---------------------------------------------------------------------------


def test_a_base_then_a_base_with_a_focus_ending_in_a_recovery_week_passes(
    tmp_path: Path,
) -> None:
    made = outline(
        (
            PlanPhase("base", monday(0), sunday(0)),
            PlanPhase("base", monday(1), sunday(3), "bike"),
        ),
        *four_weeks("recovery", "build", "build", "recovery"),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == []


def test_one_base_with_a_focus_ending_in_a_recovery_week_passes(tmp_path: Path) -> None:
    made = outline(
        (PlanPhase("base", monday(0), sunday(3), "run"),),
        *four_weeks("recovery", "build", "build", "recovery"),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == []


# --- P-PHASES ------------------------------------------------------------------------------


def test_a_base_without_a_focus_after_one_with_is_in_order_but_the_focus_is_not_last(
    tmp_path: Path,
) -> None:
    made = outline(
        (
            PlanPhase("base", monday(0), sunday(1), "bike"),
            PlanPhase("base", monday(2), sunday(3)),
        ),
        *four_weeks("build", "recovery", "build", "recovery"),
    )

    # Step 17 of stage 3, part 2: a phase split where its focus ends is in order. With
    # no event the first phase is not the last; its last week, week 1, is a recovery week.
    assert found(made, loaded(tmp_path, no_ramp)) == [
        ("B-FOCUS", "not_last_phase", on(monday(0))),
    ]


def test_two_bases_with_a_focus_are_out_of_order(tmp_path: Path) -> None:
    made = outline(
        (
            PlanPhase("base", monday(0), sunday(1), "bike"),
            PlanPhase("base", monday(2), sunday(3), "bike"),
        ),
        *four_weeks("build", "recovery", "build", "recovery"),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [
        ("B-FOCUS", "not_last_phase", on(monday(0))),
        ("P-PHASES", "out_of_order", on(monday(2))),
    ]


def test_two_bases_without_a_focus_stay_out_of_order(tmp_path: Path) -> None:
    made = outline(
        (PlanPhase("base", monday(0), sunday(1)), PlanPhase("base", monday(2), sunday(3))),
        *four_weeks("build", "recovery", "build", "recovery"),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [("P-PHASES", "out_of_order", on(monday(2)))]


def test_a_build_after_a_base_with_a_focus_is_in_order_but_the_focus_is_not_last(
    tmp_path: Path,
) -> None:
    made = outline(
        (
            PlanPhase("base", monday(0), sunday(1), "swim"),
            PlanPhase("build", monday(2), sunday(3)),
        ),
        outline_week(0, "base", "build"),
        outline_week(1, "base", "recovery"),
        outline_week(2, "build", "build"),
        outline_week(3, "build", "recovery"),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [
        ("B-FOCUS", "not_last_phase", on(monday(0))),
    ]


# --- B-FOCUS -------------------------------------------------------------------------------


def test_a_focus_whose_last_week_is_a_build_week_fails_at_that_monday(tmp_path: Path) -> None:
    made = outline(
        (
            PlanPhase("base", monday(0), sunday(1)),
            PlanPhase("base", monday(2), sunday(3), "bike"),
        ),
        *four_weeks("build", "recovery", "build", "build"),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [
        ("B-FOCUS", "last_week_not_recovery", Where(monday(3))),
    ]


def test_a_focus_not_last_and_ending_in_a_build_week_fails_both_ways(tmp_path: Path) -> None:
    made = outline(
        (
            PlanPhase("base", monday(0), sunday(1), "bike"),
            PlanPhase("build", monday(2), sunday(3)),
        ),
        outline_week(0, "base", "recovery"),
        outline_week(1, "base", "build"),
        outline_week(2, "build", "build"),
        outline_week(3, "build", "recovery"),
    )

    # In the order of the cases' places: the phase's first day, then week 1's Monday.
    assert found(made, loaded(tmp_path, no_ramp)) == [
        ("B-FOCUS", "not_last_phase", on(monday(0))),
        ("B-FOCUS", "last_week_not_recovery", Where(monday(1))),
    ]


def test_a_phase_without_a_focus_is_not_judged_by_b_focus(tmp_path: Path) -> None:
    made = outline(
        (PlanPhase("base", monday(0), sunday(3)),),
        *four_weeks("build", "build", "recovery", "build"),
    )

    assert [one for one in found(made, loaded(tmp_path, no_ramp)) if one[0] == "B-FOCUS"] == []
