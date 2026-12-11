"""The outline with a marker goal: base weeks, a focus block and a test week in a recovery
place (step 16 of stage 3, part 2).

Every number is made up and every outline starts on Monday 4 January 2027, week 0
(`tests.planner.outlines`). The shipped Polarized file has a cycle of 3 build weeks
and 1 recovery week, so with the test week at index T, week i has the place
(3 - (T - i)) mod 4, and places 0 to 2 are build weeks, place 3 a recovery week.
The reference load is 300 and the fitness 60, so the ramp's most stays above every
week's progression (each test says so by `set_by`), and the progression sets every
target, worked out by the file's own step cycle.
"""

from datetime import date, timedelta
from pathlib import Path

import pytest

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.primitives import StepCycle
from app.planner.model import EventDay, MarkerGoalRead
from app.planner.outline import (
    OutlineInputs,
    PlanPhase,
    build_outline,
    first_week,
    step_cycle,
    weeks_counted,
)
from app.validation.outline import validate_outline
from tests.planner.outlines import inputs, loaded, monday, no_ramp, sunday, week

POLARIZED = load_file(INSTALLED_DIR / "polarized_80_20.yaml")
REFERENCE = 300.0
FITNESS = 60.0


def cycle() -> StepCycle:
    return step_cycle(POLARIZED.phase("base"))


def goal_on(day: date, weeks: int = 8, marker: str = "ftp") -> MarkerGoalRead:
    sport = {"ftp": "bike", "threshold_pace": "run", "css": "swim"}[marker]
    return MarkerGoalRead(marker, sport, day, weeks)  # type: ignore[arg-type]


def with_goal(goal: MarkerGoalRead, methodology: LoadedMethodology = POLARIZED) -> OutlineInputs:
    return OutlineInputs(
        methodology=methodology,
        first_week=week(0),
        event_day=None,
        reference_load=REFERENCE,
        fitness=FITNESS,
        goal=goal,
    )


def loads_of(kinds: list[str]) -> list[float]:
    """The progression's loads of weeks of these kinds, from the reference load."""
    found: list[float] = []
    last_build = REFERENCE
    for kind in kinds:
        if kind == "build":
            last_build = cycle().next_build_load(last_build)
            found.append(last_build)
        else:
            found.append(cycle().recovery_load(last_build))
    return found


B, R = "build", "recovery"


# --- worked by hand ------------------------------------------------------------------------


def test_a_block_of_eight_weeks_from_the_first_week_is_one_phase_with_the_focus() -> None:
    # Test week 7 (Wednesday 24 February 2027); the block is weeks 0 to 7.
    built = build_outline(with_goal(goal_on(date(2027, 2, 24))))

    assert built.event_day is None
    assert built.phases == (PlanPhase("base", monday(0), sunday(7), "bike"),)
    assert [one.week for one in built.weeks] == [week(n) for n in range(8)]
    # T = 7: places 0, 1, 2, 3, 0, 1, 2, 3.
    kinds = [B, B, B, R, B, B, B, R]
    assert [one.kind for one in built.weeks] == kinds
    assert {(one.phase, one.planned_days, one.set_by) for one in built.weeks} == {
        ("base", 7, "progression")
    }
    expected = loads_of(kinds)
    # The first two by hand: 300 x 1.06 and 318 x 1.06; the test week 0.65 of week 6.
    assert expected[0] == pytest.approx(318.0)
    assert expected[1] == pytest.approx(337.08)
    assert expected[7] == pytest.approx(0.65 * 300 * 1.06**6)
    assert [one.target_load for one in built.weeks] == pytest.approx(expected)
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_a_block_of_six_weeks_whose_test_week_is_the_sixth_starts_on_a_build_week() -> None:
    # Test week 5 (Monday 8 February 2027); the block of 6 is weeks 0 to 5.
    built = build_outline(with_goal(goal_on(monday(5), 6)))

    assert built.phases == (PlanPhase("base", monday(0), sunday(5), "bike"),)
    # T = 5: places 2, 3, 0, 1, 2, 3.
    kinds = [B, R, B, B, B, R]
    assert [one.kind for one in built.weeks] == kinds
    expected = loads_of(kinds)
    # By hand: week 0 is 300 x 1.06 = 318; week 1, a recovery week, 0.65 x 318 = 206.7;
    # the test week 0.65 x 300 x 1.06^4.
    assert expected[:2] == pytest.approx([318.0, 206.7])
    assert expected[5] == pytest.approx(0.65 * 300 * 1.06**4)
    assert [one.target_load for one in built.weeks] == pytest.approx(expected)
    assert {one.set_by for one in built.weeks} == {"progression"}
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_a_goal_twelve_weeks_ahead_has_a_plain_base_then_the_block() -> None:
    # Test week 11 (Sunday 28 March 2027), a block of 8: weeks 4 to 11.
    built = build_outline(with_goal(goal_on(sunday(11), 8)))

    assert len(built.weeks) == 12
    assert built.phases == (
        PlanPhase("base", monday(0), sunday(3)),
        PlanPhase("base", monday(4), sunday(11), "bike"),
    )
    # T = 11: places 0, 1, 2, 3, ... counted back from the twelfth week.
    kinds = [B, B, B, R] * 3
    assert [one.kind for one in built.weeks] == kinds
    assert {one.phase for one in built.weeks} == {"base"}
    expected = loads_of(kinds)
    assert expected[:2] == pytest.approx([318.0, 337.08])
    assert expected[11] == pytest.approx(0.65 * 300 * 1.06**9)
    assert [one.target_load for one in built.weeks] == pytest.approx(expected)
    assert {one.set_by for one in built.weeks} == {"progression"}
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_a_test_week_that_is_the_first_week_is_one_recovery_week() -> None:
    # The goal's day is the first week's Sunday; its block began 7 weeks before.
    built = build_outline(with_goal(goal_on(sunday(0), 8)))

    assert built.phases == (PlanPhase("base", monday(0), sunday(0), "bike"),)
    assert [one.kind for one in built.weeks] == [R]
    # 0.65 x 300: a recovery week eases the reference load.
    assert built.weeks[0].target_load == pytest.approx(195.0)
    assert built.weeks[0].target_load == pytest.approx(cycle().recovery_load(REFERENCE))
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_a_block_that_began_before_the_first_week_is_the_focus_from_the_first_week() -> None:
    # Test week 4, a block of 8 weeks: weeks -3 to 4, cut short at its start.
    built = build_outline(with_goal(goal_on(monday(4) + timedelta(days=3), 8)))

    assert built.phases == (PlanPhase("base", monday(0), sunday(4), "bike"),)
    # T = 4: places 3, 0, 1, 2, 3.
    kinds = [R, B, B, B, R]
    assert [one.kind for one in built.weeks] == kinds
    expected = loads_of(kinds)
    # By hand: week 0 is 0.65 x 300 = 195; week 1 is 300 x 1.06 = 318.
    assert expected[:2] == pytest.approx([195.0, 318.0])
    assert expected[4] == pytest.approx(0.65 * 300 * 1.06**3)
    assert [one.target_load for one in built.weeks] == pytest.approx(expected)
    assert {one.set_by for one in built.weeks} == {"progression"}
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_the_focus_is_the_goals_sport() -> None:
    built = build_outline(with_goal(goal_on(sunday(11), 6, "css")))

    assert built.phases == (
        PlanPhase("base", monday(0), sunday(5)),
        PlanPhase("base", monday(6), sunday(11), "swim"),
    )


def test_a_cycle_of_two_build_weeks_puts_the_test_week_in_its_recovery_place(
    tmp_path: Path,
) -> None:
    # The made-up file: 2 build weeks, 1 recovery week. T = 4: week i has the place
    # (2 - (4 - i)) mod 3, so places 1, 2, 0, 1, 2, and place 2 is the recovery week.
    methodology = loaded(tmp_path, no_ramp)
    built = build_outline(with_goal(goal_on(monday(4), 6), methodology))

    assert [one.kind for one in built.weeks] == [B, R, B, B, R]
    assert validate_outline(built, methodology, FITNESS) == []


# --- the first week and a brief's load -----------------------------------------------------


def test_first_week_reads_the_goal_like_the_outline() -> None:
    goal = goal_on(monday(5), 6)
    first = first_week(with_goal(goal))
    built = build_outline(with_goal(goal))

    # Week 0 has place 2, a build week.
    assert first.kind == "build"
    assert (first.kind, first.planned_days, first.target, first.set_by) == (
        built.weeks[0].kind,
        built.weeks[0].planned_days,
        built.weeks[0].target_load,
        built.weeks[0].set_by,
    )
    assert first.most is not None


def test_a_brief_sets_the_first_weeks_load_with_a_goal_as_without_one() -> None:
    goal = goal_on(monday(5), 6)
    asked = OutlineInputs(
        methodology=POLARIZED,
        first_week=week(0),
        event_day=None,
        reference_load=REFERENCE,
        fitness=FITNESS,
        first_target=250.0,
        goal=goal,
    )
    built = build_outline(asked)

    assert (built.weeks[0].target_load, built.weeks[0].set_by) == (250.0, "brief")
    # Week 1, a recovery week, eases the first week's load as cut: 0.65 x 250.
    assert built.weeks[1].kind == R
    assert built.weeks[1].target_load == pytest.approx(162.5)
    assert validate_outline(built, POLARIZED, FITNESS) == []


def test_a_goal_with_events_weighs_their_weeks_as_without_a_goal() -> None:
    # A C event on Saturday of week 2 weighs nothing: week 2 aims at 6/7 of its plain target.
    goal = goal_on(monday(5), 6)
    plain = build_outline(with_goal(goal))
    weighed = build_outline(
        OutlineInputs(
            methodology=POLARIZED,
            first_week=week(0),
            event_day=None,
            reference_load=REFERENCE,
            fitness=FITNESS,
            events=(EventDay(monday(2) + timedelta(days=5), "C"),),
            goal=goal,
        )
    )

    assert weighed.weeks[2].target_load == pytest.approx(plain.weeks[2].target_load * 6 / 7)
    assert [one.kind for one in weighed.weeks] == [one.kind for one in plain.weeks]


# --- weeks_counted -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("day", "count"),
    [(sunday(0), 1), (monday(5), 6), (monday(7) + timedelta(days=2), 8), (sunday(11), 12)],
)
def test_weeks_counted_runs_through_the_test_week(day: date, count: int) -> None:
    assert weeks_counted(week(0), None, goal_on(day)) == count


def test_weeks_counted_without_a_goal_answers_as_before() -> None:
    assert weeks_counted(week(0), None) == 8
    assert weeks_counted(week(0), sunday(11)) == 12
    assert weeks_counted(week(0), None, None) == 8


# --- what the inputs refuse ----------------------------------------------------------------


def test_a_goal_whose_test_week_is_after_the_a_events_week_is_refused() -> None:
    # Step 17 of stage 3, part 2, ruling 1: a goal beside an A event is read only when its
    # test week is not after the event's week; the test week 11 comes after the week 5.
    with pytest.raises(ValueError, match="test week is not after the A event's week"):
        OutlineInputs(
            methodology=POLARIZED,
            first_week=week(0),
            event_day=sunday(5),
            reference_load=REFERENCE,
            fitness=FITNESS,
            goal=goal_on(monday(11)),
        )


def test_a_goal_whose_test_week_is_before_the_first_week_is_refused() -> None:
    with pytest.raises(ValueError, match="test week is not before the first week"):
        with_goal(goal_on(sunday(-1)))


def test_a_goal_with_a_first_position_is_refused() -> None:
    with pytest.raises(ValueError, match="first_position is 0"):
        OutlineInputs(
            methodology=POLARIZED,
            first_week=week(0),
            event_day=None,
            reference_load=REFERENCE,
            fitness=FITNESS,
            first_position=1,
            goal=goal_on(sunday(5)),
        )


def test_a_goal_that_is_not_a_marker_goal_read_is_refused() -> None:
    with pytest.raises(ValueError, match="the goal is a MarkerGoalRead"):
        with_goal(sunday(5))  # type: ignore[arg-type]


def test_inputs_without_a_goal_have_none() -> None:
    assert inputs(POLARIZED).goal is None


# --- a phase's focus -----------------------------------------------------------------------


@pytest.mark.parametrize("sport", ["bike", "run", "swim"])
def test_a_base_phase_may_have_a_focus(sport: str) -> None:
    assert PlanPhase("base", monday(0), sunday(0), sport).focus == sport  # type: ignore[arg-type]


def test_a_phase_has_no_focus_by_default() -> None:
    assert PlanPhase("base", monday(0), sunday(0)).focus is None


@pytest.mark.parametrize("focus", ["ride", "", "Bike", 1])
def test_a_focus_that_is_not_a_sport_is_refused(focus: object) -> None:
    with pytest.raises(ValueError, match="focus is a sport"):
        PlanPhase("base", monday(0), sunday(0), focus)  # type: ignore[arg-type]


def test_a_build_phase_may_have_a_focus() -> None:
    # Step 17 of stage 3, part 2, ruling 6: beside an A event a build week may have it.
    assert PlanPhase("build", monday(0), sunday(0), "run").focus == "run"


@pytest.mark.parametrize("name", ["peak", "taper"])
def test_a_focus_on_a_peak_or_a_taper_phase_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="only a base or a build phase has a focus"):
        PlanPhase(name, monday(0), sunday(0), "bike")  # type: ignore[arg-type]
