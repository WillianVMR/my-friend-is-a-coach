"""The plan reads a marker goal (step 16 of stage 3, part 2): `PlanInputs.goal`, `.test` and
`.tests_sha256`, the outline counted back from the test week, a week's focus and its test.

The inputs are the reference build week's of `tests.planner.test_plan` (Monday 8
February 2027), planned for the bike, the run and the swim with every threshold, its
A event taken away: a made-up triathlete. The Polarized file's cycle is 3 build weeks
and 1 recovery week, 4 places. Every day is made up.
"""

from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import pytest

from app.methodology.threshold_tests import load_threshold_tests
from app.planner import focus
from app.planner.model import MarkerGoalRead
from app.planner.outline import PlanPhase
from app.planner.plan import Before, PlanInputs, brief_reading, first_position, title_of
from app.validation.outline import validate_outline
from app.validation.week import WeekContext, validate_week
from tests.planner.templates import template_of
from tests.planner.test_plan import BUILD_MONDAY, EVENT, made, sports_inputs

TESTS = load_threshold_tests()
FTP_TEST = TESTS.by_marker["ftp"]


# The Wednesday of the week `n` weeks after the plan's week.
def wednesday(n: int) -> date:
    return BUILD_MONDAY + timedelta(weeks=n, days=2)


def ftp_goal(test_in: int, focus_weeks: int = 8) -> MarkerGoalRead:
    return MarkerGoalRead("ftp", "bike", wednesday(test_in), focus_weeks)


def with_goal(goal: MarkerGoalRead | None, **changed: Any) -> PlanInputs:
    base = replace(sports_inputs(), event=None, before=None)
    if goal is None:
        return replace(base, **changed)
    given: dict[str, Any] = {
        "goal": goal,
        "test": TESTS.by_marker[goal.marker],
        "tests_sha256": TESTS.sha256,
    }
    return replace(base, **(given | changed))


# --- the inputs ----------------------------------------------------------------------------


def test_a_plan_reads_no_goal_by_default() -> None:
    inputs = with_goal(None)
    assert (inputs.goal, inputs.test, inputs.tests_sha256) == (None, None, None)


def test_a_goal_whose_test_week_is_after_the_a_events_week_is_refused() -> None:
    # Step 17 of stage 3, part 2, ruling 1: the A event of Sunday 28 March is in the week
    # of 22 March, six weeks after 8 February; a test week seven weeks after waits for it.
    with pytest.raises(ValueError, match="not after its A event's week"):
        with_goal(ftp_goal(7), event=EVENT)


@pytest.mark.parametrize("test_in", [3, 6])
def test_a_goal_whose_test_week_is_not_after_the_a_events_week_is_taken(test_in: int) -> None:
    # Before part 2 of step 17 any goal beside an A event was refused; one whose test week
    # is the event's week, six weeks on, is taken too.
    assert with_goal(ftp_goal(test_in), event=EVENT).goal == ftp_goal(test_in)


def test_a_goal_of_a_sport_not_planned_is_refused() -> None:
    with pytest.raises(ValueError, match="one of its sports"):
        with_goal(ftp_goal(3), sports=("run", "swim"))


def test_a_goal_whose_test_week_is_before_the_plans_week_is_refused() -> None:
    with pytest.raises(ValueError, match="not before its week"):
        with_goal(ftp_goal(-1))


def test_a_goal_whose_test_week_is_the_plans_week_is_taken() -> None:
    assert with_goal(ftp_goal(0)).goal == ftp_goal(0)


@pytest.mark.parametrize(
    "missing",
    [{"test": None}, {"tests_sha256": None}, {"tests_sha256": ""}, {"test": "bike_ftp_test_20"}],
)
def test_a_goal_without_its_test_or_the_hash_is_refused(missing: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="comes with its threshold test and the tests' hash"):
        with_goal(ftp_goal(3), **missing)


@pytest.mark.parametrize("alone", [{"test": FTP_TEST}, {"tests_sha256": TESTS.sha256}])
def test_a_test_or_a_hash_without_a_goal_is_refused(alone: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="come only with a marker goal"):
        with_goal(None, **alone)


def test_a_test_of_another_marker_is_refused() -> None:
    with pytest.raises(ValueError, match="of its marker goal's marker"):
        with_goal(ftp_goal(3), test=TESTS.by_marker["css"])


def test_with_a_goal_the_first_position_is_zero() -> None:
    inputs = with_goal(ftp_goal(3), before=Before(plan="an earlier plan", position=1, sessions=()))
    assert first_position(inputs) == 0


# --- the plan with a goal --------------------------------------------------------------------


def test_a_focus_week_is_a_base_week_with_the_focus_counted_back_from_the_test_week() -> None:
    # The test week is three weeks after 8 February, the week of 1 March; the block of
    # eight weeks began on 11 January, before the plan's week, so one phase: a base with
    # the bike's focus from 8 February to Sunday 7 March. Four weeks, placed 3 - 3 = 0,
    # 1, 2 and 3: three build weeks, then the test week, a recovery week.
    plan = made(with_goal(ftp_goal(3)))

    assert plan.first_position == 0
    assert plan.outline.phases == (PlanPhase("base", BUILD_MONDAY, date(2027, 3, 7), "bike"),)
    assert [one.kind for one in plan.outline.weeks] == ["build", "build", "build", "recovery"]
    assert {one.phase for one in plan.outline.weeks} == {"base"}
    assert validate_outline(plan.outline, plan.inputs.methodology, plan.inputs.fitness) == []
    assert all(one.template_id != FTP_TEST.id for one in plan.built.week.sessions)


def test_a_focus_week_leans_its_key_sessions_to_the_focus_sport() -> None:
    # The reference week before holds two key rides, the long intervals then, last, the
    # short. With no focus the cycle of the three sports goes on after the short
    # intervals: the run's short intervals, then the swim's. With the bike's focus the
    # bike's own rotation goes on from the short intervals: the long intervals, a ride.
    before = sports_inputs().before
    assert before is not None
    assert [one.template_id for one in before.sessions if one.key] == [
        "bike_long_intervals",
        "bike_short_intervals",
    ]

    def keys(goal: MarkerGoalRead | None) -> list[tuple[str, str]]:
        plan = made(with_goal(goal, before=before))
        return [(one.sport, template_of(one)) for one in plan.built.week.sessions if one.key]

    assert keys(None) == [("run", "run_short_intervals"), ("swim", "swim_short_intervals")]
    assert keys(ftp_goal(3)) == [("bike", "bike_long_intervals")]


def test_a_week_before_the_block_has_no_focus_and_the_block_is_its_own_phase() -> None:
    # The test week is nine weeks after 8 February, the week of 12 April; a block of six
    # weeks begins on 8 March. Ten weeks: a plain base from 8 February to 7 March, then a
    # base with the bike's focus from 8 March to Sunday 18 April. The first week's place
    # is 3 - 9 = -6, 2 modulo 4: a build week, the last before a recovery week.
    plan = made(with_goal(ftp_goal(9, focus_weeks=6)))

    assert plan.outline.phases == (
        PlanPhase("base", BUILD_MONDAY, date(2027, 3, 7)),
        PlanPhase("base", date(2027, 3, 8), date(2027, 4, 18), "bike"),
    )
    assert [one.kind for one in plan.outline.weeks[:3]] == ["build", "recovery", "build"]
    assert plan.outline.weeks[-1].kind == "recovery"
    assert validate_outline(plan.outline, plan.inputs.methodology, plan.inputs.fitness) == []
    assert focus.focus_of(ftp_goal(9, focus_weeks=6), plan.inputs.week) is None


def test_the_test_week_holds_the_test_as_its_one_key_session() -> None:
    # The test week is the plan's week: one week, place 3, a recovery week.
    inputs = with_goal(ftp_goal(0))
    plan = made(inputs)

    assert [one.kind for one in plan.outline.weeks] == ["recovery"]
    keys = [one for one in plan.built.week.sessions if one.key]
    assert [one.template_id for one in keys] == [FTP_TEST.id]
    assert keys[0].sport == "bike"
    assert keys[0].environment == FTP_TEST.environment
    context = WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in inputs.week.days},
        limits=inputs.limits,
        fitness_before=inputs.fitness,
        before=(),
        planned_days=plan.outline.weeks[0].planned_days,
    )
    assert validate_week(plan.built.week, context) == []
    # The brief's limits say the week holds the test: no key session to name.
    limits = brief_reading(inputs).limits
    assert limits.test is True


def test_the_test_session_is_titled_with_the_tests_name() -> None:
    plan = made(with_goal(ftp_goal(0)))
    test = next(one for one in plan.built.week.sessions if one.template_id == FTP_TEST.id)

    assert title_of(plan.inputs.methodology, test, TESTS) == FTP_TEST.name
    # Without the tests, a test session has no title, as any id the file does not have.
    with pytest.raises(ValueError, match="no template of the session's id"):
        title_of(plan.inputs.methodology, test)


def test_a_session_of_the_file_is_titled_by_the_file_whatever_the_tests() -> None:
    plan = made(with_goal(None))
    one = plan.built.week.sessions[0]

    assert title_of(plan.inputs.methodology, one, TESTS) == title_of(plan.inputs.methodology, one)


def test_a_week_not_of_the_block_is_built_as_with_no_goal() -> None:
    # Ten weeks to the test week: the first week is not of the block, so it has no focus
    # and no test; its place, 2, is a build week, the kind a plan with no goal and no week
    # before gives its first week (place 0), so the week is the same.
    with_one = made(with_goal(ftp_goal(9, focus_weeks=6)))
    without = made(with_goal(None))

    assert with_one.outline.weeks[0] == without.outline.weeks[0]
    assert with_one.built == without.built
