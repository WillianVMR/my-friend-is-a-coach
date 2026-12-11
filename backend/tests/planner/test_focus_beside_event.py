"""The rules of a marker goal beside an A event (step 17 of stage 3, part 2, rulings 1, 2, 4
and 5): which goal a plan with an A event reads, which of its weeks have the focus, and
in which the test is asked.

Every day is made up. Monday 4 January 2027 starts week 0 (`tests.planner.outlines`).
The goal below has its day on Wednesday 24 February 2027, in week 7, its test week, and
a block of 6 weeks, weeks 2 to 7.
"""

from datetime import date, timedelta

import pytest

from app.methodology.schema import PhaseName
from app.planner import focus
from app.planner.model import MarkerGoalRead
from tests.planner.outlines import monday, sunday, week

TEST_WEDNESDAY = date(2027, 2, 24)
PHASES: tuple[PhaseName, ...] = ("base", "build", "peak", "taper")


def goal(day: date = TEST_WEDNESDAY, focus_weeks: int = 6) -> MarkerGoalRead:
    return MarkerGoalRead("ftp", "bike", day, focus_weeks)


# --- which goal a plan with an A event reads ------------------------------------------------


@pytest.mark.parametrize(
    "event_day",
    [
        # The event in the test week itself, on its Monday, its Wednesday or its Sunday.
        monday(7),
        TEST_WEDNESDAY,
        sunday(7),
        # Any later week.
        monday(8),
        sunday(20),
    ],
)
def test_a_goal_whose_test_week_is_not_after_the_events_week_is_read(event_day: date) -> None:
    assert focus.read_beside_event(goal(), event_day)


@pytest.mark.parametrize("event_day", [sunday(6), monday(6), monday(0)])
def test_a_goal_whose_test_week_is_after_the_events_week_waits_for_the_event(
    event_day: date,
) -> None:
    assert not focus.read_beside_event(goal(), event_day)


def test_reading_beside_an_event_looks_at_weeks_not_days() -> None:
    # The goal's day is the test week's Sunday and the event its Monday: the same week.
    assert focus.read_beside_event(goal(sunday(7)), monday(7))


# --- which weeks have the focus -------------------------------------------------------------


@pytest.mark.parametrize("phase", PHASES)
def test_with_no_event_the_focus_is_focus_of_whatever_the_phase(phase: PhaseName) -> None:
    for n in range(-1, 10):
        assert focus.focus_beside_event(goal(), week(n), phase, None) == focus.focus_of(
            goal(), week(n)
        )


@pytest.mark.parametrize("phase", ["base", "build"])
def test_a_week_of_the_block_in_a_base_or_a_build_has_the_focus(phase: PhaseName) -> None:
    # The event is on Sunday of week 12, after the block.
    event_day = sunday(12)

    assert focus.focus_beside_event(goal(), week(1), phase, event_day) is None  # before the block
    assert focus.focus_beside_event(goal(), week(2), phase, event_day) == "bike"
    assert focus.focus_beside_event(goal(), week(7), phase, event_day) == "bike"  # the test week
    assert focus.focus_beside_event(goal(), week(8), phase, event_day) is None  # after


@pytest.mark.parametrize("phase", ["peak", "taper"])
def test_a_week_of_the_block_in_a_peak_or_a_taper_has_no_focus(phase: PhaseName) -> None:
    for n in range(2, 8):
        assert focus.focus_beside_event(goal(), week(n), phase, sunday(12)) is None


@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("weekday", range(7))
def test_the_events_own_week_has_no_focus(phase: PhaseName, weekday: int) -> None:
    # The event in week 5, in the block, on any of its days; the weeks before keep the focus.
    event_day = monday(5) + timedelta(days=weekday)

    assert focus.focus_beside_event(goal(), week(5), phase, event_day) is None
    expected = "bike" if phase in ("base", "build") else None
    assert focus.focus_beside_event(goal(), week(4), phase, event_day) == expected


def test_the_focus_is_the_goals_sport_beside_an_event() -> None:
    swim = MarkerGoalRead("css", "swim", TEST_WEDNESDAY, 6)

    assert focus.focus_beside_event(swim, week(3), "build", sunday(12)) == "swim"


# --- in which week the test is asked --------------------------------------------------------


@pytest.mark.parametrize("phase", PHASES)
def test_with_no_event_the_test_is_asked_in_the_test_week_whatever_the_phase(
    phase: PhaseName,
) -> None:
    assert [n for n in range(-1, 10) if focus.asks_test(goal(), week(n), phase, None)] == [7]


@pytest.mark.parametrize("phase", ["base", "build"])
def test_beside_an_event_the_test_is_asked_in_a_base_or_build_test_week(
    phase: PhaseName,
) -> None:
    asked = [n for n in range(-1, 10) if focus.asks_test(goal(), week(n), phase, sunday(12))]

    assert asked == [7]


@pytest.mark.parametrize("phase", ["peak", "taper"])
def test_a_test_week_in_a_peak_or_a_taper_asks_no_test(phase: PhaseName) -> None:
    assert not focus.asks_test(goal(), week(7), phase, sunday(12))


@pytest.mark.parametrize("phase", PHASES)
def test_a_test_week_that_is_the_events_week_asks_no_test(phase: PhaseName) -> None:
    assert not focus.asks_test(goal(), week(7), phase, TEST_WEDNESDAY)
    assert not focus.asks_test(goal(), week(7), phase, sunday(7))


# --- the sentence ---------------------------------------------------------------------------


def test_the_sentence_of_a_test_in_the_last_weeks_is_fixed_and_holds_no_number() -> None:
    assert focus.TEST_IN_LAST_WEEKS == (
        "The test was left out: its week is in the last weeks before your event."
    )
    assert not any(character.isdigit() for character in focus.TEST_IN_LAST_WEEKS)
    assert focus.TEST_IN_LAST_WEEKS != focus.TEST_LEFT_OUT
