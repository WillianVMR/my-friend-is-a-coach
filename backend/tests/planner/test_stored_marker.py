"""The marker goal in a plan's copy (`app.planner.stored`, step 16 of stage 3, part 2):
`"marker"` written only for a plan made with one, read back strictly by `marker_planned`,
compared by `same_inputs`, and a test week that left its test out (`test_left_out`).

The plans are the made-up triathlete's of `tests.planner.test_plan_focus`: the reference
build week of Monday 8 February 2027, three sports, no A event. Every value is made up.
The module is imported whole: a name that starts with `test_` would be collected.
"""

import json
from dataclasses import replace
from datetime import date, time
from typing import Any

import pytest

from app.methodology.schema import PhaseName
from app.planner import stored
from app.planner.model import MarkerGoalRead
from app.planner.plan import MadePlan
from app.planner.stored import MarkerPlanned, marker_planned, parameters, same_inputs
from tests.planner.test_plan import made
from tests.planner.test_plan_focus import FTP_TEST, TESTS, ftp_goal, with_goal


def copy_of(goal: MarkerGoalRead | None, **changed: Any) -> dict[str, Any]:
    """The copy as a JSON column gives it back."""
    found: dict[str, Any] = json.loads(json.dumps(parameters(made(with_goal(goal, **changed)))))
    return found


# --- written -------------------------------------------------------------------------------


def test_a_plan_with_no_goal_writes_no_marker() -> None:
    assert "marker" not in copy_of(None)
    assert marker_planned(copy_of(None)) is None


def test_a_plan_with_a_goal_writes_it_with_its_test_the_hash_and_its_place() -> None:
    # The test week is the week of Wednesday 3 March, three weeks after the plan's week:
    # the plan's week takes the place 4 - 1 - 3 = 0.
    found = copy_of(ftp_goal(3))

    assert found["marker"] == {
        "marker": "ftp",
        "day": "2027-03-03",
        "focus_weeks": 8,
        "test": "bike_ftp_test_20",
        "tests_sha256": TESTS.sha256,
        "place": 0,
    }
    assert found["first_position"] == 0


@pytest.mark.parametrize(("test_in", "place"), [(0, 3), (1, 2), (2, 1), (5, 2), (9, 2)])
def test_the_place_is_counted_back_from_the_test_week(test_in: int, place: int) -> None:
    # 3 - test_in modulo 4: 3, 2, 1, -2 is 2, -6 is 2.
    assert copy_of(ftp_goal(test_in, focus_weeks=6))["marker"]["place"] == place


def test_the_goal_comes_back_from_the_copy() -> None:
    assert marker_planned(copy_of(ftp_goal(3, focus_weeks=7))) == MarkerPlanned(
        goal=MarkerGoalRead("ftp", "bike", date(2027, 3, 3), 7),
        test=FTP_TEST.id,
        tests_sha256=TESTS.sha256,
        place=0,
    )


def test_a_swim_goal_comes_back_with_the_swims_marker_and_sport() -> None:
    goal = MarkerGoalRead("css", "swim", date(2027, 3, 3), 6)
    planned = marker_planned(copy_of(goal))

    assert planned is not None
    assert (planned.goal, planned.test) == (goal, TESTS.by_marker["css"].id)


# --- compared ------------------------------------------------------------------------------


def test_the_same_goal_twice_is_the_same_plan() -> None:
    assert same_inputs(copy_of(ftp_goal(3)), copy_of(ftp_goal(3)))


def test_a_plan_with_a_goal_is_not_the_plan_without_one() -> None:
    assert not same_inputs(copy_of(ftp_goal(3)), copy_of(None))


def changed_marker(**changed: Any) -> dict[str, Any]:
    one = copy_of(ftp_goal(3))
    return dict(one, marker=dict(one["marker"], **changed))


@pytest.mark.parametrize(
    "changed",
    [
        {"day": "2027-03-04"},
        {"focus_weeks": 7},
        {"tests_sha256": "0" * 64},
        {"test": "another_test"},
        {"marker": "css"},
        {"place": 1},
    ],
)
def test_copies_that_differ_by_the_goal_are_not_the_same(changed: dict[str, Any]) -> None:
    # Every other field kept: only the marker differs.
    assert not same_inputs(copy_of(ftp_goal(3)), changed_marker(**changed))


def test_a_changed_day_in_another_test_week_makes_another_plan() -> None:
    assert not same_inputs(copy_of(ftp_goal(3)), copy_of(ftp_goal(4)))


def test_a_changed_tests_file_makes_another_plan() -> None:
    other = copy_of(ftp_goal(3), tests_sha256="f" * 64)
    assert not same_inputs(copy_of(ftp_goal(3)), other)


# --- read back strictly ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("marker", "message"),
    [
        ("ftp", "exactly the keys"),
        ([], "exactly the keys"),
        ({}, "exactly the keys"),
    ],
)
def test_a_marker_that_is_not_a_mapping_of_its_keys_is_refused(marker: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        marker_planned({"marker": marker})


def test_a_marker_with_a_key_too_many_or_missing_is_refused() -> None:
    one = copy_of(ftp_goal(3))["marker"]
    with pytest.raises(ValueError, match="exactly the keys"):
        marker_planned({"marker": dict(one, more=1)})
    with pytest.raises(ValueError, match="exactly the keys"):
        marker_planned({"marker": {key: value for key, value in one.items() if key != "place"}})


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ({"marker": "lthr"}, "raises ftp, threshold_pace or css"),
        ({"marker": None}, "raises ftp, threshold_pace or css"),
        ({"day": 20270303}, "day is stored as ISO text"),
        ({"day": "3 March 2027"}, "day is stored as ISO text"),
        ({"day": "2027-3-3"}, "day is stored as ISO text"),
        ({"focus_weeks": 8.0}, "whole number"),
        ({"focus_weeks": True}, "whole number"),
        ({"focus_weeks": 0}, "whole number of weeks from 1"),
        ({"test": ""}, "test is stored as its id"),
        ({"test": None}, "test is stored as its id"),
        ({"tests_sha256": "abc"}, "64 hex digits"),
        ({"tests_sha256": "A" * 64}, "64 hex digits"),
        ({"tests_sha256": None}, "64 hex digits"),
        ({"place": 1.0}, "whole number"),
        ({"place": -1}, "from 0"),
        ({"place": "0"}, "whole number"),
    ],
)
def test_a_marker_of_a_shape_parameters_does_not_write_is_refused(
    changed: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        marker_planned(changed_marker(**changed))


# --- a test left out ------------------------------------------------------------------------


# The week's phase as stored: a copy with no A event asks its test whatever the phase
# (step 17 of stage 3, part 2), so the tests here name one.
PHASE: PhaseName = "build"


def a_test_week_plan() -> MadePlan:
    return made(with_goal(ftp_goal(0)))


def test_a_test_week_that_holds_its_test_left_nothing_out() -> None:
    plan = a_test_week_plan()
    copy = parameters(plan)

    assert not stored.test_left_out(copy, date(2027, 2, 8), PHASE, plan.built.week.sessions)


def test_a_test_week_without_its_test_left_it_out() -> None:
    plan = a_test_week_plan()
    copy = parameters(plan)
    without = [one for one in plan.built.week.sessions if one.template_id != FTP_TEST.id]

    assert stored.test_left_out(copy, date(2027, 2, 8), PHASE, without)
    assert stored.test_left_out(copy, date(2027, 2, 8), PHASE, [])


def test_a_week_that_is_not_the_test_week_left_no_test_out() -> None:
    plan = made(with_goal(ftp_goal(3)))
    copy = parameters(plan)

    # Its own week, before the test week, holds no test and left none out.
    assert not stored.test_left_out(copy, date(2027, 2, 8), PHASE, plan.built.week.sessions)
    # Asked of the test week's Monday, the same copy says the test is not held.
    assert stored.test_left_out(copy, date(2027, 3, 1), PHASE, plan.built.week.sessions)


def test_a_copy_with_no_goal_left_no_test_out() -> None:
    plan = made(with_goal(None))
    assert not stored.test_left_out(parameters(plan), date(2027, 2, 8), PHASE, [])


def test_a_test_moved_to_another_day_is_still_held() -> None:
    plan = a_test_week_plan()
    moved = [
        replace(one, day=date(2027, 2, 9), start=time(18))
        if one.template_id == FTP_TEST.id
        else one
        for one in plan.built.week.sessions
    ]
    assert not stored.test_left_out(parameters(plan), date(2027, 2, 8), PHASE, moved)
