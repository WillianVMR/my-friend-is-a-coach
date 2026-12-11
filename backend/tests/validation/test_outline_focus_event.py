"""The checks of an outline with a focus beside an A event (step 17 of stage 3, part 2,
ruling 6 and the checker's ruling R-a): P-PHASES lets a phase be split where a focus
begins or ends, and B-FOCUS, with an event, holds only that no phase with a focus holds
the event's day.

Every outline is made by hand, on the made-up file of `tests.planner.outlines`
(2 build weeks, then 1 recovery week, a recovery week at least every 3 weeks), with no
ramp, and an event on Sunday of week 3 unless a test says otherwise: week 3 plans six
days.
"""

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.methodology.loader import LoadedMethodology
from app.planner.outline import Outline, OutlineWeek, PlanPhase
from app.validation.outline import validate_outline
from app.validation.violation import CASES, Where, case_of
from tests.planner.outlines import loaded, monday, no_ramp, outline, outline_week, sunday

EVENT = sunday(3)


def on(day: date) -> Where:
    """Where a phase starts: the day, in its week."""
    return Where(day - timedelta(days=day.weekday()), day)


def found(made: Outline, methodology: LoadedMethodology) -> list[tuple[Any, ...]]:
    """Every violation as (invariant, case, where), in the validator's order."""
    return [
        (one.invariant, one.case, one.where) for one in validate_outline(made, methodology, 40.0)
    ]


def weeks(*rows: tuple[str, str]) -> tuple[OutlineWeek, ...]:
    """Weeks 0 on, each (phase, kind); the event's week, week 3, plans the six days before
    the event's Sunday."""
    return tuple(
        outline_week(n, phase, kind, planned_days=6 if n == 3 else 7)  # type: ignore[arg-type]
        for n, (phase, kind) in enumerate(rows)
    )


def with_event(phases: tuple[PlanPhase, ...], *made: OutlineWeek) -> Outline:
    return outline(phases, *made, event_day=EVENT)


BASE_THEN_BUILD = (
    ("base", "build"),
    ("base", "recovery"),
    ("base", "build"),
    ("build", "recovery"),
)


# --- the table -----------------------------------------------------------------------------


def test_b_focus_has_a_third_case_of_no_number_for_an_event() -> None:
    assert [one.name for one in CASES if one.invariant == "B-FOCUS"] == [
        "not_last_phase",
        "last_week_not_recovery",
        "holds_event",
    ]
    assert case_of("B-FOCUS", "holds_event").unit is None
    assert case_of("B-FOCUS", "holds_event").sentence == (
        "This phase with a focus holds the event's day, and the event's own week has no focus."
    )


# --- P-PHASES ------------------------------------------------------------------------------


def test_a_plain_base_a_base_with_a_focus_a_plain_base_then_a_build_passes(
    tmp_path: Path,
) -> None:
    made = with_event(
        (
            PlanPhase("base", monday(0), sunday(0)),
            PlanPhase("base", monday(1), sunday(1), "bike"),
            PlanPhase("base", monday(2), sunday(2)),
            PlanPhase("build", monday(3), EVENT),
        ),
        *weeks(*BASE_THEN_BUILD),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == []


def test_a_build_split_where_its_focus_ends_passes(tmp_path: Path) -> None:
    made = with_event(
        (
            PlanPhase("base", monday(0), sunday(0)),
            PlanPhase("build", monday(1), sunday(2), "run"),
            PlanPhase("build", monday(3), EVENT),
        ),
        *weeks(("base", "build"), ("build", "recovery"), ("build", "build"), ("build", "recovery")),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == []


def test_two_plain_bases_in_a_row_beside_an_event_stay_out_of_order(tmp_path: Path) -> None:
    made = with_event(
        (
            PlanPhase("base", monday(0), sunday(0)),
            PlanPhase("base", monday(1), sunday(2)),
            PlanPhase("build", monday(3), EVENT),
        ),
        *weeks(*BASE_THEN_BUILD),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [("P-PHASES", "out_of_order", on(monday(1)))]


def test_two_builds_with_a_focus_in_a_row_are_out_of_order(tmp_path: Path) -> None:
    made = with_event(
        (
            PlanPhase("base", monday(0), sunday(0)),
            PlanPhase("build", monday(1), sunday(1), "bike"),
            PlanPhase("build", monday(2), sunday(2), "bike"),
            PlanPhase("build", monday(3), EVENT),
        ),
        *weeks(("base", "build"), ("build", "recovery"), ("build", "build"), ("build", "recovery")),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [("P-PHASES", "out_of_order", on(monday(2)))]


def test_a_base_with_a_focus_after_a_build_is_still_out_of_order(tmp_path: Path) -> None:
    made = with_event(
        (
            PlanPhase("build", monday(0), sunday(1)),
            PlanPhase("base", monday(2), sunday(2), "bike"),
            PlanPhase("build", monday(3), EVENT),
        ),
        *weeks(("build", "build"), ("build", "recovery"), ("base", "build"), ("build", "recovery")),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [("P-PHASES", "out_of_order", on(monday(2)))]


# --- B-FOCUS beside an event ---------------------------------------------------------------


def test_beside_an_event_a_focus_need_not_be_last_nor_end_in_a_recovery_week(
    tmp_path: Path,
) -> None:
    # The base with the focus is not the last phase, and its last week, week 2, is a build
    # week: with no event both would be reported (`not_last_phase`, `last_week_not_recovery`).
    made = with_event(
        (
            PlanPhase("base", monday(0), sunday(0)),
            PlanPhase("base", monday(1), sunday(2), "bike"),
            PlanPhase("build", monday(3), EVENT),
        ),
        *weeks(*BASE_THEN_BUILD),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == []


def test_a_focus_that_holds_the_events_day_fails_at_its_first_day(tmp_path: Path) -> None:
    made = with_event(
        (
            PlanPhase("base", monday(0), sunday(2)),
            PlanPhase("build", monday(3), EVENT, "swim"),
        ),
        *weeks(*BASE_THEN_BUILD),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [
        ("B-FOCUS", "holds_event", on(monday(3))),
    ]


def test_a_focus_over_the_whole_plan_holds_the_events_day(tmp_path: Path) -> None:
    made = with_event(
        (PlanPhase("base", monday(0), EVENT, "bike"),),
        *weeks(("base", "build"), ("base", "recovery"), ("base", "build"), ("base", "recovery")),
    )

    assert found(made, loaded(tmp_path, no_ramp)) == [
        ("B-FOCUS", "holds_event", on(monday(0))),
    ]


def test_with_no_event_holds_event_is_never_reported(tmp_path: Path) -> None:
    made = outline(
        (PlanPhase("base", monday(0), sunday(3), "bike"),),
        *(outline_week(n, "base", kind) for n, kind in enumerate(["build", "recovery"] * 2)),  # type: ignore[arg-type]
    )

    assert found(made, loaded(tmp_path, no_ramp)) == []
