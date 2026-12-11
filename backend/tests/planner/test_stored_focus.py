"""A stored week's focus and test, read from its plan's copy (`app.planner.stored`, step 17
of stage 3, part 2, rulings 2, 4, 5 and 13): `focus_read`, `test_sentence` and
`test_left_out` with the week's stored phase and the copy's A event.

The plans are those of `tests.planner.test_plan_focus_event`: the made-up triathlete on
the Polarized file with her A event on Sunday 28 March 2027 (the week of 22 March), whose
taper is the weeks of 15 and 22 March and whose build runs from 25 January to 14 March;
and, with no event, those of `tests.planner.test_plan_focus`. Every value expected is
worked out by hand beside its test. The module is imported whole where a name starts
with `test_`: it would be collected.
"""

import json
from datetime import date
from typing import Any

import pytest

from app.athlete.week import week_of
from app.methodology.schema import PhaseName
from app.planner import focus, stored
from app.planner.model import MarkerGoalRead
from app.planner.stored import FocusRead, focus_read, marker_planned, parameters
from tests.planner import test_plan_focus as no_event
from tests.planner.test_plan import made
from tests.planner.test_plan_focus_event import (
    FEBRUARY_8,
    FTP_TEST,
    MARCH_15,
    MARCH_22,
    ftp_goal,
    inputs_of,
)

PHASES: tuple[PhaseName, ...] = ("base", "build", "peak", "taper")


def copy_beside_event(monday: date, goal: MarkerGoalRead) -> dict[str, Any]:
    """The copy of the plan of the week from `monday` with the A event and `goal`, as a
    JSON column gives it back."""
    found: dict[str, Any] = json.loads(json.dumps(parameters(made(inputs_of(monday, goal)))))
    return found


# --- beside an A event ----------------------------------------------------------------------


def test_a_focus_week_in_the_build_has_the_focus_and_no_test() -> None:
    # The test week of 8 March, a block of 8 weeks from 18 January: the week of 8 February
    # is in the block and a build week, not the test week.
    goal = ftp_goal(date(2027, 3, 10))
    copy = copy_beside_event(FEBRUARY_8, goal)

    read = focus_read(copy, week_of(FEBRUARY_8), "build")

    assert read == FocusRead(
        planned=marker_planned(copy),  # type: ignore[arg-type]
        focus="bike",
        test_week=False,
        test_asked=False,
    )
    assert stored.test_sentence(read, left_out=False) is None
    assert stored.test_sentence(read, left_out=True) is None


@pytest.mark.parametrize("phase", ["base", "build"])
def test_a_week_of_the_block_has_the_focus_only_in_a_base_or_a_build(phase: PhaseName) -> None:
    goal = ftp_goal(date(2027, 3, 10))
    copy = copy_beside_event(FEBRUARY_8, goal)

    found = focus_read(copy, week_of(FEBRUARY_8), phase)
    assert found is not None
    assert found.focus == "bike"


@pytest.mark.parametrize("phase", ["peak", "taper"])
def test_a_week_of_the_block_in_a_peak_or_a_taper_has_no_focus(phase: PhaseName) -> None:
    goal = ftp_goal(date(2027, 3, 10))
    copy = copy_beside_event(FEBRUARY_8, goal)

    found = focus_read(copy, week_of(FEBRUARY_8), phase)
    assert found is not None
    assert found.focus is None


def test_a_test_week_in_the_build_asks_its_test() -> None:
    # The test week of 8 February, a block of 6 weeks: a build week of the event's cycle.
    goal = ftp_goal(date(2027, 2, 10), focus_weeks=6)
    plan = made(inputs_of(FEBRUARY_8, goal))
    copy = json.loads(json.dumps(parameters(plan)))
    sessions = plan.built.week.sessions

    read = focus_read(copy, week_of(FEBRUARY_8), "build")

    assert read is not None
    assert (read.focus, read.test_week, read.test_asked) == ("bike", True, True)
    # The week holds the test: nothing left out, nothing said.
    assert any(one.template_id == FTP_TEST.id for one in sessions)
    assert not stored.test_left_out(copy, FEBRUARY_8, "build", sessions)
    assert stored.test_sentence(read, left_out=False) is None
    # Without the test the week left it out, and says so with the sentence of step 16.
    without = [one for one in sessions if one.template_id != FTP_TEST.id]
    assert stored.test_left_out(copy, FEBRUARY_8, "build", without)
    assert stored.test_sentence(read, left_out=True) == focus.TEST_LEFT_OUT


def test_a_test_week_in_the_taper_asks_no_test_and_says_the_last_weeks() -> None:
    # The test week of 15 March, the taper's first week; its block of 8 weeks from 25
    # January.
    goal = ftp_goal(date(2027, 3, 17))
    copy = copy_beside_event(MARCH_15, goal)

    read = focus_read(copy, week_of(MARCH_15), "taper")

    assert read is not None
    assert (read.focus, read.test_week, read.test_asked) == (None, True, False)
    # Not asked, so not left out, whatever the sessions; the week says the last weeks.
    assert not stored.test_left_out(copy, MARCH_15, "taper", [])
    assert stored.test_sentence(read, left_out=False) == focus.TEST_IN_LAST_WEEKS
    assert stored.test_sentence(read, left_out=True) == focus.TEST_IN_LAST_WEEKS
    # The same copy, read for a build week of the block, gives that week the focus.
    earlier = focus_read(copy, week_of(FEBRUARY_8), "build")
    assert earlier is not None
    assert (earlier.focus, earlier.test_week, earlier.test_asked) == ("bike", False, False)


@pytest.mark.parametrize("phase", PHASES)
def test_a_test_week_that_is_the_events_week_asks_no_test_whatever_its_phase(
    phase: PhaseName,
) -> None:
    # The test week of 22 March holds the event's day, Sunday the 28th.
    goal = ftp_goal(date(2027, 3, 24))
    copy = copy_beside_event(MARCH_22, goal)

    read = focus_read(copy, week_of(MARCH_22), phase)

    assert read is not None
    assert (read.focus, read.test_week, read.test_asked) == (None, True, False)
    assert stored.test_sentence(read, left_out=False) == focus.TEST_IN_LAST_WEEKS
    assert not stored.test_left_out(copy, MARCH_22, phase, [])


# --- with no A event: exactly as before -----------------------------------------------------


@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("test_in", [0, 3, 9])
def test_with_no_event_the_phase_changes_nothing(phase: PhaseName, test_in: int) -> None:
    # The plans of `test_plan_focus`, of the week of 8 February: the test week that week,
    # three weeks after, or nine weeks after (outside a block of 8).
    goal = no_event.ftp_goal(test_in)
    copy = json.loads(json.dumps(parameters(made(no_event.with_goal(goal)))))
    week = week_of(FEBRUARY_8)

    read = focus_read(copy, week, phase)

    assert read is not None
    assert read.focus == focus.focus_of(goal, week)
    assert read.test_week == read.test_asked == focus.holds_test(goal, week)
    if read.test_week:
        assert stored.test_sentence(read, left_out=True) == focus.TEST_LEFT_OUT
    assert stored.test_sentence(read, left_out=False) is None


def test_a_copy_that_read_no_goal_reads_nothing() -> None:
    copy = json.loads(json.dumps(parameters(made(inputs_of(FEBRUARY_8, None)))))

    assert focus_read(copy, week_of(FEBRUARY_8), "build") is None
    assert stored.test_sentence(None, left_out=True) is None
    assert not stored.test_left_out(copy, FEBRUARY_8, "build", [])


def test_the_sentence_of_the_last_weeks_holds_no_digit() -> None:
    assert not any(character.isdigit() for character in focus.TEST_IN_LAST_WEEKS)
