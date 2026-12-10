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
from app.methodology.threshold_tests import load_threshold_tests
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


# --- the place of a week, counted back from the test week ----------------------------------


@pytest.mark.parametrize(
    ("n", "place"),
    [
        # The test week, week 7, takes the last place of a cycle of four, 3.
        (7, 3),
        (6, 2),
        (5, 1),
        (4, 0),
        (3, 3),
        (1, 1),
        # Week 0 is seven weeks before: 3 - 7 = -4, which is 0 modulo 4.
        (0, 0),
        # After the test week the places go on from it: 3 + 1 = 4, 0 modulo 4.
        (8, 0),
        (9, 1),
    ],
)
def test_a_weeks_place_is_counted_back_from_the_test_week(n: int, place: int) -> None:
    assert focus.place_of(goal(), week(n), 4) == place


@pytest.mark.parametrize("day", [TEST_MONDAY, TEST_SUNDAY])
def test_the_place_reads_the_test_week_not_the_day(day: date) -> None:
    # A cycle of three: week 5 is two weeks before the test week, 3 - 1 - 2 = 0.
    assert focus.place_of(goal(day), week(5), 3) == 0
    assert focus.place_of(goal(day), week(7), 3) == 2


# --- the share of a count, and the order of the week's templates ---------------------------


@pytest.mark.parametrize(
    ("count", "focus_most", "others_most", "shared"),
    [
        # Half, rounded up, to the focus sport, the rest to the others.
        (0, 2, 2, (0, 0)),
        (1, 2, 2, (1, 0)),
        (2, 2, 2, (1, 1)),
        (3, 2, 2, (2, 1)),
        (4, 2, 2, (2, 2)),
        # The focus sport's most holds it: one at the most, the others take the rest.
        (2, 1, 2, (1, 1)),
        (3, 1, 2, (1, 2)),
        # What the others cannot hold goes back to the focus sport, up to its most.
        (3, 3, 1, (2, 1)),
        (4, 3, 1, (3, 1)),
        (3, 2, 0, (2, 0)),
        # A focus sport whose most is 0: the others take all they may.
        (2, 0, 3, (0, 2)),
    ],
)
def test_a_count_is_shared_half_to_the_focus_sport_within_each_sides_most(
    count: int, focus_most: int, others_most: int, shared: tuple[int, int]
) -> None:
    assert focus.focus_counts(count, focus_most, others_most) == shared


def test_the_two_sides_take_the_places_in_turn_the_focus_sports_first() -> None:
    assert focus.alternated(["f1", "f2"], ["o1", "o2"]) == ["f1", "o1", "f2", "o2"]
    assert focus.alternated(["f1", "f2"], ["o1"]) == ["f1", "o1", "f2"]
    # What is left of the longer at the end.
    assert focus.alternated(["f1"], ["o1", "o2", "o3"]) == ["f1", "o1", "o2", "o3"]
    assert focus.alternated([], ["o1"]) == ["o1"]
    assert focus.alternated([], []) == []


# --- the test left out, and the test held --------------------------------------------------


def test_the_sentence_of_a_test_left_out_holds_no_number() -> None:
    assert not any(character.isdigit() for character in focus.TEST_LEFT_OUT)
    assert focus.TEST_LEFT_OUT.startswith("The test was left out")
    assert focus.TEST_LEFT_OUT.endswith(".")


def test_a_test_is_held_when_a_session_has_its_id() -> None:
    tests = load_threshold_tests().by_marker
    ftp, css = tests["ftp"], tests["css"]

    class Named:
        def __init__(self, template_id: str) -> None:
            self.template_id = template_id

    week = [Named("bike_long_intervals"), Named(ftp.id)]
    assert focus.test_held(week, ftp)
    assert not focus.test_held(week, css)
    assert not focus.test_held([], ftp)
