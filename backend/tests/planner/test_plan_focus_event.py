"""The plan reads a marker goal beside an A event (step 17 of stage 3, part 2, rulings 1 to
8): a week's focus and its test by `focus.focus_beside_event` and `focus.asks_test`, the
brief's limits and the copy's `"marker"`.

The inputs are the reference cyclist's of `tests.planner.test_plan` for a given week,
with her A event of Sunday 28 March 2027 (the week of 22 March), planned for the bike,
the run and the swim with every threshold: a made-up triathlete. On the Polarized file
(a build of 7 weeks, no peak, a taper of 2, a cycle of 3 build weeks and 1 recovery
week) the taper is the weeks of 15 and 22 March and the build the 7 weeks before, from
25 January to Sunday 14 March. The week of 8 February is 5 weeks before the taper:
place (3 - 5) mod 4 = 2, a build week, and the week of 15 February place 3, a recovery
week. The Polarized file asks 1 or 2 key sessions a week, at most 2 of the bike and 1
each of the run and the swim. Every day is made up.
"""

import json
from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from app.methodology.threshold_tests import load_threshold_tests
from app.planner import focus
from app.planner.model import MarkerGoalRead
from app.planner.outline import PlanPhase
from app.planner.plan import Before, PlanInputs, brief_reading, first_position
from app.planner.stored import MarkerPlanned, marker_planned, parameters
from app.validation.outline import validate_outline
from tests.planner.templates import template_of
from tests.planner.test_plan import EVENT, EVERY, EVERY_THRESHOLD, made, reference_inputs

TESTS = load_threshold_tests()
FTP_TEST = TESTS.by_marker["ftp"]

FEBRUARY_8 = date(2027, 2, 8)
MARCH_15 = date(2027, 3, 15)
MARCH_22 = date(2027, 3, 22)


def inputs_of(monday: date, goal: MarkerGoalRead | None, **changed: Any) -> PlanInputs:
    """The reference inputs of the week from `monday`, with the A event, three sports and
    every threshold, and `goal` with its test and the tests' hash."""
    base = replace(reference_inputs(monday), sports=EVERY, snapshot=EVERY_THRESHOLD)
    if goal is None:
        return replace(base, **changed)
    given: dict[str, Any] = {
        "goal": goal,
        "test": TESTS.by_marker[goal.marker],
        "tests_sha256": TESTS.sha256,
    }
    return replace(base, **(given | changed))


def ftp_goal(day: date, focus_weeks: int = 8) -> MarkerGoalRead:
    return MarkerGoalRead("ftp", "bike", day, focus_weeks)


def keys_of(inputs: PlanInputs) -> list[tuple[str, str]]:
    return [(one.sport, template_of(one)) for one in made(inputs).built.week.sessions if one.key]


# --- the inputs ----------------------------------------------------------------------------


def test_a_goal_beside_an_a_event_takes_the_first_position_zero() -> None:
    inputs = inputs_of(
        FEBRUARY_8,
        ftp_goal(date(2027, 3, 10)),
        before=Before(plan="an earlier plan", position=1, sessions=()),
    )
    assert first_position(inputs) == 0


def test_a_goal_whose_test_week_is_after_the_events_week_is_refused() -> None:
    # The test week of 29 March is the week after the event's.
    with pytest.raises(ValueError, match="not after its A event's week"):
        inputs_of(FEBRUARY_8, ftp_goal(date(2027, 3, 31)))


def test_the_other_refusals_of_a_goal_stand_beside_an_event() -> None:
    with pytest.raises(ValueError, match="one of its sports"):
        inputs_of(FEBRUARY_8, ftp_goal(date(2027, 3, 10)), sports=("run", "swim"))
    with pytest.raises(ValueError, match="comes with its threshold test"):
        inputs_of(FEBRUARY_8, ftp_goal(date(2027, 3, 10)), test=None)


# --- a focus week in the build ---------------------------------------------------------------


def test_a_week_of_the_block_in_the_build_has_the_focus() -> None:
    # The test week of 8 March, a block of 8 weeks from 18 January: every build week of the
    # outline is in the block, so the build from 8 February to 14 March has the bike's
    # focus and the taper none. The week is a build week, as without the goal.
    goal = ftp_goal(date(2027, 3, 10))
    with_goal = made(inputs_of(FEBRUARY_8, goal))
    without = made(inputs_of(FEBRUARY_8, None))

    assert with_goal.outline.phases == (
        PlanPhase("build", FEBRUARY_8, date(2027, 3, 14), "bike"),
        PlanPhase("taper", MARCH_15, date(2027, 3, 28)),
    )
    assert with_goal.outline.weeks == without.outline.weeks
    assert with_goal.outline.weeks[0].kind == "build"
    assert focus.focus_beside_event(goal, with_goal.inputs.week, "build", EVENT.day) == "bike"
    assert (
        validate_outline(with_goal.outline, with_goal.inputs.methodology, with_goal.inputs.fitness)
        == []
    )


def test_a_focus_week_leans_its_key_sessions_to_the_bike() -> None:
    # Without the goal the week takes the run's and the swim's short intervals, the three
    # sports' cycle going on after the week before's two key rides. With the bike's focus
    # its one key session goes to the focus sport: of 1, half rounded up, 1, within the
    # bike's most of 2; the bike's rotation goes on from the week before's last key ride,
    # the short intervals, to the long intervals.
    goal = ftp_goal(date(2027, 3, 10))

    assert keys_of(inputs_of(FEBRUARY_8, None)) == [
        ("run", "run_short_intervals"),
        ("swim", "swim_short_intervals"),
    ]
    assert keys_of(inputs_of(FEBRUARY_8, goal)) == [("bike", "bike_long_intervals")]
    assert brief_reading(inputs_of(FEBRUARY_8, goal)).limits.test is False


# --- the test week in the build --------------------------------------------------------------


def test_a_test_week_that_is_a_build_week_holds_the_test_as_its_one_key_session() -> None:
    # Ruling 3: the cycle is the event's, so the test week of 8 February is a build week
    # (place 2), and still holds the test. A block of 6 weeks ending with it: its focus
    # is the first week alone, which is split off the build.
    goal = ftp_goal(date(2027, 2, 10), focus_weeks=6)
    inputs = inputs_of(FEBRUARY_8, goal)
    plan = made(inputs)

    assert plan.outline.phases == (
        PlanPhase("build", FEBRUARY_8, date(2027, 2, 14), "bike"),
        PlanPhase("build", date(2027, 2, 15), date(2027, 3, 14)),
        PlanPhase("taper", MARCH_15, date(2027, 3, 28)),
    )
    assert plan.outline.weeks[0].kind == "build"
    assert keys_of(inputs) == [("bike", FTP_TEST.id)]
    assert focus.asks_test(goal, inputs.week, "build", EVENT.day)
    # The brief's limits say the week holds the test: no key session to name.
    assert brief_reading(inputs).limits.test is True


# --- the test week in the last weeks ---------------------------------------------------------


@pytest.mark.parametrize(
    ("monday", "day"),
    [
        # A taper week: the test week of 15 March.
        (MARCH_15, date(2027, 3, 17)),
        # The event's own week, 22 March: the goal is read, its test week not after it.
        (MARCH_22, date(2027, 3, 24)),
    ],
)
def test_a_test_week_in_the_last_weeks_asks_no_test_and_has_no_focus(
    monday: date, day: date
) -> None:
    goal = ftp_goal(day)
    with_goal = made(inputs_of(monday, goal))
    without = made(inputs_of(monday, None))

    assert focus.holds_test(goal, with_goal.inputs.week)
    assert focus.focus_beside_event(goal, with_goal.inputs.week, "taper", EVENT.day) is None
    assert all(one.focus is None for one in with_goal.outline.phases)
    assert all(one.template_id != FTP_TEST.id for one in with_goal.built.week.sessions)
    # No focus and no test: the week is the week without the goal.
    assert with_goal.built == without.built
    assert brief_reading(inputs_of(monday, goal)).limits.test is False


# --- the copy -------------------------------------------------------------------------------


def test_the_copy_of_a_plan_with_an_event_and_a_goal_keeps_no_place() -> None:
    # Ruling 7: the places are the event's, so `place` is null.
    goal = ftp_goal(date(2027, 3, 10), focus_weeks=7)
    copy = json.loads(json.dumps(parameters(made(inputs_of(FEBRUARY_8, goal)))))

    assert copy["event"] == {"name": EVENT.name, "day": "2027-03-28"}
    assert copy["marker"] == {
        "marker": "ftp",
        "day": "2027-03-10",
        "focus_weeks": 7,
        "test": FTP_TEST.id,
        "tests_sha256": TESTS.sha256,
        "place": None,
    }
    assert copy["first_position"] == 0
    assert marker_planned(copy) == MarkerPlanned(
        goal=goal, test=FTP_TEST.id, tests_sha256=TESTS.sha256, place=None
    )


def test_a_copy_with_an_event_and_a_place_or_without_one_and_none_is_refused() -> None:
    copy = json.loads(
        json.dumps(parameters(made(inputs_of(FEBRUARY_8, ftp_goal(date(2027, 3, 10))))))
    )

    with pytest.raises(ValueError, match="keeps no place"):
        marker_planned(dict(copy, marker=dict(copy["marker"], place=0)))
    with pytest.raises(ValueError, match="whole number"):
        marker_planned(dict(copy, event=None))
