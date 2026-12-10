"""A marker goal as the planner reads it, and the goal's rules for the planner (step 16 of
stage 3, part 2).

Every day is made up. Monday 4 January 2027 starts week 0; a goal whose day is in
the week of Monday 22 February 2027 has that week, week 7, as its test week.
"""

from datetime import date, datetime

import pytest

from app.athlete.markers import MARKERS
from app.athlete.week import week_of
from app.methodology.schema import Sport
from app.planner import focus
from app.planner.model import MarkerGoalRead
from tests.planner.outlines import monday, week

# Monday, Wednesday and Sunday of week 7, the test week of the goals below.
TEST_MONDAY = date(2027, 2, 22)
TEST_WEDNESDAY = date(2027, 2, 24)
TEST_SUNDAY = date(2027, 2, 28)

BIKE: tuple[Sport, ...] = ("bike",)


def goal(day: date = TEST_WEDNESDAY, focus_weeks: int = 8) -> MarkerGoalRead:
    return MarkerGoalRead("ftp", "bike", day, focus_weeks)


# --- MarkerGoalRead ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("marker", "sport"), [("ftp", "bike"), ("threshold_pace", "run"), ("css", "swim")]
)
def test_a_marker_goal_holds_each_marker_with_its_sport(marker: str, sport: str) -> None:
    read = MarkerGoalRead(marker, sport, TEST_WEDNESDAY, 6)  # type: ignore[arg-type]

    assert (read.marker, read.sport, read.day, read.focus_weeks) == (
        marker,
        sport,
        TEST_WEDNESDAY,
        6,
    )


def test_the_pairs_are_the_goals_own() -> None:
    assert MARKERS == {"ftp": "bike", "threshold_pace": "run", "css": "swim"}


@pytest.mark.parametrize("marker", ["lthr", "max_hr", "FTP", "", None, 1])
def test_a_marker_that_is_none_of_the_three_is_refused(marker: object) -> None:
    with pytest.raises(ValueError, match="marker is ftp, threshold_pace or css"):
        MarkerGoalRead(marker, "bike", TEST_WEDNESDAY, 8)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("marker", "sport"),
    [("ftp", "run"), ("ftp", "swim"), ("threshold_pace", "bike"), ("css", "run"), ("css", "x")],
)
def test_a_sport_that_is_not_its_markers_is_refused(marker: str, sport: str) -> None:
    with pytest.raises(ValueError, match="sport is its marker's"):
        MarkerGoalRead(marker, sport, TEST_WEDNESDAY, 8)  # type: ignore[arg-type]


@pytest.mark.parametrize("weeks", [0, -1, 1.0, 8.0, True, False, "8", None])
def test_a_block_that_is_not_a_whole_number_from_one_is_refused(weeks: object) -> None:
    with pytest.raises(ValueError, match="whole number of weeks from 1"):
        MarkerGoalRead("ftp", "bike", TEST_WEDNESDAY, weeks)  # type: ignore[arg-type]


def test_a_block_of_one_week_is_held() -> None:
    # The goal's own rule holds it to 6 to 8 weeks; the planner's read only to a
    # whole number from 1.
    assert MarkerGoalRead("ftp", "bike", TEST_WEDNESDAY, 1).focus_weeks == 1


@pytest.mark.parametrize("day", ["2027-02-24", None, 20270224, datetime(2027, 2, 24, 9, 0)])
def test_a_day_that_is_not_a_date_is_refused(day: object) -> None:
    with pytest.raises(ValueError, match="day is a date"):
        MarkerGoalRead("ftp", "bike", day, 8)  # type: ignore[arg-type]


# --- the test week and the block -----------------------------------------------------------


@pytest.mark.parametrize("day", [TEST_MONDAY, TEST_WEDNESDAY, TEST_SUNDAY])
def test_the_test_week_is_the_week_that_holds_the_goals_day(day: date) -> None:
    assert focus.test_week(goal(day)) == week(7)
    assert focus.test_week(goal(day)) == week_of(TEST_MONDAY)


@pytest.mark.parametrize(
    ("weeks", "first_day"),
    [
        # 8 weeks end with week 7: weeks 0 to 7.
        (8, date(2027, 1, 4)),
        # 7 weeks: weeks 1 to 7.
        (7, date(2027, 1, 11)),
        # 6 weeks: weeks 2 to 7.
        (6, date(2027, 1, 18)),
        # 1 week: the test week alone.
        (1, TEST_MONDAY),
    ],
)
@pytest.mark.parametrize("day", [TEST_MONDAY, TEST_WEDNESDAY, TEST_SUNDAY])
def test_the_block_begins_on_the_monday_so_many_weeks_before_the_test_week(
    weeks: int, first_day: date, day: date
) -> None:
    assert focus.block_first_day(goal(day, weeks)) == first_day


# --- whether a plan reads the goal ---------------------------------------------------------


@pytest.mark.parametrize("n", [0, 3, 7])
def test_a_plan_of_the_goals_sport_reads_it_up_to_its_test_week(n: int) -> None:
    assert focus.read_for(goal(), week(n), BIKE)
    assert focus.read_for(goal(), week(n), ("bike", "run", "swim"))


def test_a_plan_whose_week_is_after_the_test_week_does_not_read_it() -> None:
    assert not focus.read_for(goal(TEST_SUNDAY), week(8), BIKE)


@pytest.mark.parametrize("sports", [(), ("run",), ("swim",), ("run", "swim")])
def test_a_plan_without_the_goals_sport_does_not_read_it(sports: tuple[str, ...]) -> None:
    assert not focus.read_for(goal(), week(0), sports)  # type: ignore[arg-type]


def test_a_swim_goal_is_read_by_a_plan_with_the_swim() -> None:
    swim = MarkerGoalRead("css", "swim", TEST_MONDAY, 6)

    assert focus.read_for(swim, week(7), ("bike", "swim"))
    assert not focus.read_for(swim, week(7), ("bike", "run"))


# --- the focus and the test ----------------------------------------------------------------


@pytest.mark.parametrize("day", [TEST_MONDAY, TEST_WEDNESDAY, TEST_SUNDAY])
def test_the_focus_is_on_the_weeks_of_the_block_and_nowhere_else(day: date) -> None:
    # A block of 6 weeks: weeks 2 to 7.
    six = goal(day, 6)

    assert focus.focus_of(six, week(1)) is None  # the week before the block
    assert focus.focus_of(six, week(2)) == "bike"  # the block's first week
    assert focus.focus_of(six, week(5)) == "bike"
    assert focus.focus_of(six, week(7)) == "bike"  # the test week
    assert focus.focus_of(six, week(8)) is None  # the week after


def test_the_focus_is_the_goals_sport() -> None:
    run = MarkerGoalRead("threshold_pace", "run", TEST_WEDNESDAY, 8)

    assert focus.focus_of(run, week(0)) == "run"
    assert focus.focus_of(run, week_of(monday(-1))) is None


@pytest.mark.parametrize("day", [TEST_MONDAY, TEST_WEDNESDAY, TEST_SUNDAY])
def test_only_the_test_week_holds_the_test(day: date) -> None:
    assert [n for n in range(-1, 10) if focus.holds_test(goal(day), week(n))] == [7]
