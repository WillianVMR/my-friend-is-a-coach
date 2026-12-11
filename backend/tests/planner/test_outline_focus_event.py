"""The outline with a marker goal beside an A event (step 17 of stage 3, part 2, rulings 2,
3 and 6), and a week's phase and kind in an event's cycle without an outline
(`cycle_week`, ruling 10).

Every number is made up and every outline starts on Monday 4 January 2027, week 0
(`tests.planner.outlines`). The shipped Polarized file has a build of 7 weeks, no peak
and a taper of 2, and a cycle of 3 build weeks and 1 recovery week. With the A event on
Sunday 28 March 2027, week 11, the outline has 12 weeks: the taper weeks 10 and 11, the
build weeks 3 to 9, the base weeks 0 to 2. Week i before the taper is 10 - i weeks
before it, so its place is (3 - (10 - i)) mod 4 = (i + 1) mod 4, and place 3 is a
recovery week: weeks 2 and 6 are recovery weeks, every other before the taper a build
week.
"""

from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.athlete.week import Week
from app.methodology.loader import INSTALLED_DIR, load_file
from app.methodology.schema import PhaseName
from app.planner import focus
from app.planner.model import MarkerGoalRead
from app.planner.outline import (
    CycleWeek,
    OutlineInputs,
    PlanPhase,
    WeekKind,
    build_outline,
    cycle_week,
    first_week,
    weeks_counted,
)
from app.validation.outline import validate_outline
from tests.planner.outlines import four_phases, loaded, monday, sunday, week

POLARIZED = load_file(INSTALLED_DIR / "polarized_80_20.yaml")
EVENT = sunday(11)
B: WeekKind = "build"
R: WeekKind = "recovery"
T: WeekKind = "taper"
KINDS = [B, B, R, B, B, B, R, B, B, B, T, T]


def goal_on(day: date, weeks: int, marker: str = "ftp") -> MarkerGoalRead:
    sport = {"ftp": "bike", "threshold_pace": "run", "css": "swim"}[marker]
    return MarkerGoalRead(marker, sport, day, weeks)  # type: ignore[arg-type]


def beside(goal: MarkerGoalRead | None) -> OutlineInputs:
    return OutlineInputs(
        methodology=POLARIZED,
        first_week=week(0),
        event_day=EVENT,
        reference_load=300.0,
        fitness=60.0,
        goal=goal,
    )


# --- the outline ---------------------------------------------------------------------------


def test_a_block_in_the_base_and_the_build_splits_both_phases() -> None:
    # Test week 6 (Wednesday 17 February 2027), a block of 6: weeks 1 to 6, in the base
    # (1, 2) and the build (3 to 6).
    built = build_outline(beside(goal_on(monday(6) + timedelta(days=2), 6)))

    assert built.phases == (
        PlanPhase("base", monday(0), sunday(0)),
        PlanPhase("base", monday(1), sunday(2), "bike"),
        PlanPhase("build", monday(3), sunday(6), "bike"),
        PlanPhase("build", monday(7), sunday(9)),
        PlanPhase("taper", monday(10), EVENT),
    )
    assert [one.kind for one in built.weeks] == KINDS
    assert built.event_day == EVENT
    assert validate_outline(built, POLARIZED, 60.0) == []


def test_a_test_week_in_the_taper_leaves_the_taper_without_a_focus() -> None:
    # Test week 10, a block of 8: weeks 3 to 10; week 10 is a taper week.
    goal = goal_on(monday(10), 8)
    built = build_outline(beside(goal))

    assert built.phases == (
        PlanPhase("base", monday(0), sunday(2)),
        PlanPhase("build", monday(3), sunday(9), "bike"),
        PlanPhase("taper", monday(10), EVENT),
    )
    assert not focus.asks_test(goal, week(10), "taper", EVENT)
    assert validate_outline(built, POLARIZED, 60.0) == []


def test_a_test_week_that_is_the_events_week_has_the_focus_only_before_the_taper() -> None:
    # Test week 11, the event's, a block of 6: weeks 6 to 11; 10 and 11 are taper weeks.
    built = build_outline(beside(goal_on(EVENT, 6, "css")))

    assert built.phases == (
        PlanPhase("base", monday(0), sunday(2)),
        PlanPhase("build", monday(3), sunday(5)),
        PlanPhase("build", monday(6), sunday(9), "swim"),
        PlanPhase("taper", monday(10), EVENT),
    )
    assert validate_outline(built, POLARIZED, 60.0) == []


def test_a_block_that_began_before_the_first_week_has_the_focus_from_it() -> None:
    # Test week 2, a block of 8: weeks -5 to 2, cut short at its start.
    built = build_outline(beside(goal_on(sunday(2), 8, "threshold_pace")))

    assert built.phases == (
        PlanPhase("base", monday(0), sunday(2), "run"),
        PlanPhase("build", monday(3), sunday(9)),
        PlanPhase("taper", monday(10), EVENT),
    )
    assert validate_outline(built, POLARIZED, 60.0) == []


@pytest.mark.parametrize(
    "goal",
    [
        goal_on(monday(6), 6),
        goal_on(monday(10), 8),
        goal_on(EVENT, 6),
        goal_on(sunday(0), 6),
    ],
)
def test_the_goal_changes_no_week_of_the_events_outline(goal: MarkerGoalRead) -> None:
    # Ruling 3: the cycle, every kind, target and set_by are the event's, as without a goal.
    with_goal = build_outline(beside(goal))
    without = build_outline(beside(None))

    assert with_goal.weeks == without.weeks
    assert [one.kind for one in with_goal.weeks] == KINDS
    assert first_week(beside(goal)) == first_week(beside(None))


def test_beside_an_event_the_weeks_run_to_the_event_not_to_the_test_week() -> None:
    assert weeks_counted(week(0), EVENT, goal_on(monday(6), 6)) == 12
    assert len(build_outline(beside(goal_on(monday(6), 6))).weeks) == 12


def test_a_goal_beside_an_event_with_a_brief_keeps_the_briefs_first_week() -> None:
    asked = replace(beside(goal_on(monday(6), 6)), first_target=250.0)

    assert build_outline(asked).weeks == build_outline(replace(asked, goal=None)).weeks


def test_a_goal_whose_test_week_is_the_events_week_is_taken() -> None:
    # The event on the test week's Monday: the week plans no day, and is a taper week.
    inputs = replace(beside(goal_on(sunday(11), 6)), event_day=monday(11))

    built = build_outline(inputs)
    assert built.phases[-1] == PlanPhase("taper", monday(10), monday(11))


def test_a_goal_whose_test_week_is_after_the_events_week_is_refused() -> None:
    with pytest.raises(ValueError, match="test week is not after the A event's week"):
        beside(goal_on(monday(12), 6))


# --- a week's phase and kind in an event's cycle -------------------------------------------


@pytest.mark.parametrize(
    ("n", "phase", "kind"),
    [
        (0, "base", B),
        (2, "base", R),
        (3, "build", B),
        (6, "build", R),
        (9, "build", B),
        (10, "taper", T),
        (11, "taper", T),
        # Before any outline's first week: still the base, by its place (-5 + 1) mod 4 = 0.
        (-5, "base", B),
        (-6, "base", R),
    ],
)
def test_a_weeks_phase_and_kind_are_counted_back_from_the_event(
    n: int, phase: PhaseName, kind: WeekKind
) -> None:
    assert cycle_week(POLARIZED, EVENT, week(n)) == CycleWeek(phase, kind)


def test_the_cycle_week_reads_the_events_week_not_its_day() -> None:
    assert cycle_week(POLARIZED, monday(11), week(6)) == CycleWeek("build", R)


def test_a_file_with_a_peak_counts_its_weeks_back_from_the_event(tmp_path: Path) -> None:
    # Build 3, peak 2, taper 2, a cycle of 2 build weeks and 1 recovery week; the event on
    # Sunday of week 9: taper 8 and 9, peak 6 and 7, build 3 to 5, base 0 to 2. Week i
    # before the taper is 8 - i weeks before it: place (2 - (8 - i)) mod 3 = i mod 3, and
    # place 2 is a recovery week.
    methodology = loaded(tmp_path, four_phases)
    found = [cycle_week(methodology, sunday(9), week(n)) for n in range(10)]

    assert found == [
        CycleWeek("base", B),
        CycleWeek("base", B),
        CycleWeek("base", R),
        CycleWeek("build", B),
        CycleWeek("build", B),
        CycleWeek("build", R),
        CycleWeek("peak", B),
        CycleWeek("peak", B),
        CycleWeek("taper", T),
        CycleWeek("taper", T),
    ]


def test_a_week_after_the_events_week_is_refused() -> None:
    with pytest.raises(ValueError, match="not after the event's week"):
        cycle_week(POLARIZED, EVENT, week(12))


def test_a_week_that_is_not_a_whole_week_is_refused() -> None:
    with pytest.raises(ValueError, match="from a Monday"):
        cycle_week(POLARIZED, EVENT, Week(monday(0) + timedelta(days=1), sunday(0)))
