"""The pure rules of what Generate reads (`app.planner.reads`).

Every day, load, fitness and window here is made up. Monday 4 January 2027 is
the first day of the weeks the tests count from.
"""

import math
from datetime import date, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.athlete.availability import Weekday, Window
from app.athlete.week import Week, week_of
from app.methodology.schema import Sport
from app.planner.model import MarkerGoalRead
from app.planner.outline import fitness_after
from app.planner.reads import (
    asked_week,
    counted_load,
    cycle_weeks,
    events_span,
    fatigue_carried,
    fatigue_of,
    fitness_carried,
    fitness_of,
    loads_done,
    next_week,
    reference_load,
    reference_week,
    week_span,
    week_windows,
)
from tests.planner.week_inputs import polarized
from tests.strategies import loads_by_sport
from tests.validation.weeks import methodology

MONDAY = date(2027, 1, 4)


def day(offset: int) -> date:
    """The day `offset` days after Monday 4 January 2027."""
    return MONDAY + timedelta(days=offset)


# --- the days events are read over --------------------------------------------------------


def test_the_events_near_a_week_are_read_from_the_monday_before_to_the_sunday_after() -> None:
    # Monday 4 January 2027: from Monday 28 December 2026 to Sunday 17 January 2027.
    assert week_span(week_of(MONDAY)) == (date(2026, 12, 28), date(2027, 1, 17))


def test_a_base_plan_reads_events_over_its_eight_weeks_and_one_either_side() -> None:
    # Eight weeks from 4 January end on Sunday 28 February; one more is 7 March.
    assert events_span(week_of(MONDAY), None) == (date(2026, 12, 28), date(2027, 3, 7))


def test_a_plan_for_an_a_event_reads_events_up_to_the_sunday_after_the_events_week() -> None:
    # Wednesday 20 January is in the third week (18 to 24 January): up to 31 January.
    assert events_span(week_of(MONDAY), date(2027, 1, 20)) == (
        date(2026, 12, 28),
        date(2027, 1, 31),
    )
    # On the first week's Sunday: one week, so to the Sunday after it.
    assert events_span(week_of(MONDAY), day(6)) == (date(2026, 12, 28), date(2027, 1, 17))


def test_a_plan_for_a_marker_goal_reads_events_up_to_the_sunday_after_its_test_week() -> None:
    # A goal whose day, Wednesday 3 February, names the week of 1 to 7 February, the fifth
    # from 4 January: up to Sunday 14 February, whatever its block.
    for weeks in (6, 8):
        goal = MarkerGoalRead("ftp", "bike", date(2027, 2, 3), weeks)
        assert events_span(week_of(MONDAY), None, goal) == (
            date(2026, 12, 28),
            date(2027, 2, 14),
        )
    # A goal whose test week is the plan's week: one week, so to the Sunday after it.
    assert events_span(week_of(MONDAY), None, MarkerGoalRead("css", "swim", day(6), 6)) == (
        date(2026, 12, 28),
        date(2027, 1, 17),
    )


def test_a_plan_for_an_a_event_and_a_goal_reads_events_up_to_the_sunday_after_the_event() -> None:
    # Step 17 of stage 3, part 2: beside an A event the outline is the event's, so a goal
    # whose test week (1 to 7 February) is before the event's week (15 to 21 February)
    # changes nothing: up to Sunday 28 February, as without the goal.
    goal = MarkerGoalRead("ftp", "bike", date(2027, 2, 3), 6)
    assert events_span(week_of(MONDAY), date(2027, 2, 21), goal) == (
        date(2026, 12, 28),
        date(2027, 2, 28),
    )
    assert events_span(week_of(MONDAY), date(2027, 2, 21), goal) == events_span(
        week_of(MONDAY), date(2027, 2, 21)
    )


def test_the_days_events_are_read_over_are_counted_from_a_whole_week() -> None:
    with pytest.raises(ValueError, match="Monday"):
        week_span(Week(first_day=day(1), last_day=day(7)))
    with pytest.raises(ValueError, match="Monday"):
        events_span(Week(first_day=day(1), last_day=day(7)), None)


# --- next_week ---------------------------------------------------------------------------


@pytest.mark.parametrize("offset", [1, 2, 3, 4, 5, 6])
def test_from_a_tuesday_to_a_sunday_the_week_is_the_coming_mondays(offset: int) -> None:
    # Tuesday 5 to Sunday 10 January: the coming Monday is 11 January.
    assert next_week(day(offset), set()) == week_of(day(7))
    # Whatever is planned.
    assert next_week(day(offset), {day(0), day(7)}) == week_of(day(7))


def test_on_a_monday_not_planned_the_week_is_this_one() -> None:
    assert next_week(MONDAY, set()) == week_of(MONDAY)
    # A plan of another week does not count.
    assert next_week(MONDAY, {day(-7)}) == week_of(MONDAY)


def test_on_a_monday_already_planned_the_week_is_the_next() -> None:
    assert next_week(MONDAY, {MONDAY}) == week_of(day(7))


def test_on_a_monday_whose_next_week_is_planned_too_it_is_still_the_next() -> None:
    # Never further ahead than the week after this one.
    assert next_week(MONDAY, {MONDAY, day(7), day(14)}) == week_of(day(7))


def test_on_a_sunday_the_week_starts_the_next_day() -> None:
    sunday = day(6)

    assert next_week(sunday, set()).first_day == sunday + timedelta(days=1)


# --- asked_week ----------------------------------------------------------------------------

WEDNESDAY = day(2)


def test_on_a_wednesday_the_coming_monday_is_that_week_planned_or_not() -> None:
    # Wednesday 6 January: the coming Monday is 11 January, day(7).
    assert asked_week(WEDNESDAY, set(), day(7)) == week_of(day(7))
    assert asked_week(WEDNESDAY, {day(7)}, day(7)) == week_of(day(7))
    assert asked_week(WEDNESDAY, {day(0), day(7), day(14)}, day(7)) == week_of(day(7))


@pytest.mark.parametrize(
    "asked",
    [
        day(0),  # this week's Monday, a week under way
        day(14),  # the Monday after the coming one
        day(8),  # Tuesday 12 January, not a Monday
        day(-7),  # a Monday gone by
    ],
)
def test_on_a_wednesday_any_other_day_is_no_week(asked: date) -> None:
    assert asked_week(WEDNESDAY, set(), asked) is None
    assert asked_week(WEDNESDAY, {day(0), day(7)}, asked) is None


def test_on_a_monday_not_planned_today_is_this_week_and_never_the_next() -> None:
    assert asked_week(MONDAY, set(), MONDAY) == week_of(MONDAY)
    # Next Monday is not what Generate makes while this week is not planned.
    assert asked_week(MONDAY, set(), day(7)) is None
    assert asked_week(MONDAY, {day(7)}, day(7)) is None


def test_on_a_monday_planned_today_is_still_this_week() -> None:
    # The same request again, after it planned this week, means the same week.
    assert asked_week(MONDAY, {MONDAY}, MONDAY) == week_of(MONDAY)


def test_on_a_monday_planned_next_monday_is_the_next_week_planned_or_not() -> None:
    assert asked_week(MONDAY, {MONDAY}, day(7)) == week_of(day(7))
    assert asked_week(MONDAY, {MONDAY, day(7)}, day(7)) == week_of(day(7))


def test_on_a_monday_planned_the_monday_after_next_is_no_week() -> None:
    assert asked_week(MONDAY, {MONDAY}, day(14)) is None
    assert asked_week(MONDAY, {MONDAY, day(7), day(14)}, day(14)) is None


# --- counted_load --------------------------------------------------------------------------

# The series reaches Wednesday 6 January.
SERIES_LAST_DAY = day(2)
DONE = {day(1): 50.0, day(2): 60.0, day(3): 999.0}
PLANNED = {day(0): 30.0, day(2): 70.0, day(3): 80.0}


def counted(on: date, series_last_day: date | None = SERIES_LAST_DAY) -> float:
    return counted_load(on, done=DONE, series_last_day=series_last_day, planned=PLANNED)


def test_a_day_before_the_series_last_day_counts_with_what_was_done() -> None:
    assert counted(day(1)) == 50.0
    # Planned and not done: what was done, nothing.
    assert counted(day(0)) == 0.0


def test_the_series_last_day_counts_with_what_was_done() -> None:
    assert counted(day(2)) == 60.0


def test_a_day_after_the_series_last_day_counts_as_planned() -> None:
    # The 999.0 done that day is not in the series yet.
    assert counted(day(3)) == 80.0
    assert counted(day(4)) == 0.0


def test_without_a_series_every_day_counts_as_planned() -> None:
    assert counted(day(0), None) == 30.0
    assert counted(day(1), None) == 0.0
    assert counted(day(3), None) == 80.0


def test_a_day_neither_mapping_names_counts_nothing() -> None:
    assert counted(day(-10)) == 0.0
    assert counted(day(10)) == 0.0


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf, True])
def test_a_load_read_that_is_not_a_finite_number_from_zero_is_refused(bad: Any) -> None:
    with pytest.raises(ValueError, match="load"):
        counted_load(day(1), done={day(1): bad}, series_last_day=day(2), planned={})
    with pytest.raises(ValueError, match="load"):
        counted_load(day(3), done={}, series_last_day=day(2), planned={day(3): bad})


def test_a_load_not_read_is_not_judged() -> None:
    # The done day after the series and the planned day before it are not read.
    answer = counted_load(
        day(3), done={day(3): -1.0}, series_last_day=day(2), planned={day(3): 5.0}
    )
    assert answer == 5.0
    answer = counted_load(
        day(1), done={day(1): 5.0}, series_last_day=day(2), planned={day(1): math.nan}
    )
    assert answer == 5.0


# --- reference_load ------------------------------------------------------------------------

# The week planned: from Monday 1 February. The four before it start on 4, 11,
# 18 and 25 January, and the series reaches Sunday 31 January.
FEBRUARY = day(28)
DONE_FOUR_WEEKS = {
    # 100 + 100 + 100 + 100 = 400
    day(0): 100.0,
    day(1): 100.0,
    day(3): 100.0,
    day(5): 100.0,
    # 200 + 224 = 424
    day(7): 200.0,
    day(12): 224.0,
    # 400 + 49 = 449
    day(15): 400.0,
    day(20): 49.0,
    # 146 + 146 = 292
    day(22): 146.0,
    day(27): 146.0,
    # The week of 28 December: 1,000, outside four weeks.
    day(-3): 1000.0,
}


def reference(weeks: int) -> float:
    return reference_load(
        week_of(FEBRUARY), weeks=weeks, done=DONE_FOUR_WEEKS, series_last_day=day(27), planned={}
    )


def test_the_heaviest_of_the_weeks_before_is_the_reference() -> None:
    # Weeks of 400, 424, 449 and 292: the heaviest is 449.
    assert reference(4) == 449.0


def test_one_week_reads_the_week_just_before() -> None:
    # The week of 25 January: 292.
    assert reference(1) == 292.0
    # The weeks of 18 and 25 January: 449 and 292.
    assert reference(2) == 449.0


def test_a_week_outside_those_asked_for_is_not_read() -> None:
    # The 1,000 of the week of 28 December is the fifth week back.
    assert reference(4) == 449.0
    # Five weeks reach it.
    assert reference(5) == 1000.0


# A load set in a brief carries the progression on (decided by the athlete on
# 2026-12-08): the weeks back are 25 January (292), 18 January (449), 11
# January (424), 4 January (400) and 28 December (1,000).


def from_a_brief(weeks: int, *mondays: date) -> float:
    return reference_load(
        week_of(FEBRUARY),
        weeks=weeks,
        done=DONE_FOUR_WEEKS,
        series_last_day=day(27),
        planned={},
        set_in_a_brief=mondays,
    )


def test_a_week_set_in_a_brief_just_before_is_the_only_one_looked_back_on() -> None:
    # 25 January alone: 292, not 1,000.
    assert from_a_brief(5, day(21)) == 292.0


def test_a_week_set_in_a_brief_two_back_stops_the_look_back_there() -> None:
    # 25 and 18 January: 292 and 449.
    assert from_a_brief(5, day(14)) == 449.0


def test_a_week_set_in_a_brief_furthest_back_is_looked_back_on() -> None:
    # Every week of the five, 28 December included: 1,000.
    assert from_a_brief(5, day(-7)) == 1000.0


def test_a_week_set_in_a_brief_beyond_the_weeks_looked_at_changes_nothing() -> None:
    # 28 December is the fifth week back; four are looked at: 449.
    assert from_a_brief(4, day(-7)) == 449.0
    assert from_a_brief(4, day(-14), day(35)) == 449.0


def test_of_two_weeks_set_in_a_brief_the_nearer_stops_the_look_back() -> None:
    # 18 and 4 January: the look-back stops at 18 January, 292 and 449.
    assert from_a_brief(5, day(0), day(14)) == 449.0
    # 25 and 11 January: it stops at 25 January, 292.
    assert from_a_brief(5, day(7), day(21)) == 292.0


def test_a_running_week_adds_what_was_done_and_what_is_planned() -> None:
    # Planning the week of 8 February; the week of 1 February runs, the series
    # reaching Wednesday 3 February. Done: 60 on Monday, 90 on Wednesday, and
    # 500 on Friday that the series does not hold yet. Planned: 40 on
    # Wednesday (done counts there), 70 on Thursday, 120 on Saturday.
    # 60 + 90 + 70 + 120 = 340.
    done = {day(28): 60.0, day(30): 90.0, day(32): 500.0}
    planned = {day(30): 40.0, day(31): 70.0, day(33): 120.0}

    answer = reference_load(
        week_of(day(35)), weeks=1, done=done, series_last_day=day(30), planned=planned
    )

    assert answer == 340.0


def test_without_a_series_the_weeks_before_count_as_planned() -> None:
    # 300 done on 25 January is not counted; 50 + 25 = 75 planned is.
    answer = reference_load(
        week_of(FEBRUARY),
        weeks=1,
        done={day(21): 300.0},
        series_last_day=None,
        planned={day(22): 50.0, day(26): 25.0},
    )

    assert answer == 75.0


def test_nothing_done_and_nothing_planned_is_a_reference_of_zero() -> None:
    assert (
        reference_load(week_of(FEBRUARY), weeks=4, done={}, series_last_day=None, planned={}) == 0.0
    )


@pytest.mark.parametrize("weeks", [0, -1, 1.5, True])
def test_weeks_that_are_not_a_whole_number_from_one_are_refused(weeks: Any) -> None:
    with pytest.raises(ValueError, match="weeks"):
        reference_load(week_of(FEBRUARY), weeks=weeks, done={}, series_last_day=None, planned={})


def test_a_week_that_is_not_monday_to_sunday_is_refused() -> None:
    with pytest.raises(ValueError, match="Monday"):
        reference_load(Week(day(1), day(7)), weeks=1, done={}, series_last_day=None, planned={})


# --- reference_week (step 5 of stage 4) ----------------------------------------------------


# Every case of `reference_load`'s tests above, as (week, weeks, done, series_last_day,
# planned, set_in_a_brief), with the Monday of the week the reference comes from, worked
# out by hand from the loads written beside each test.
REFERENCE_CASES: list[
    tuple[Week, int, dict[date, float], date | None, dict[date, float], tuple[date, ...], date]
] = [
    (week_of(FEBRUARY), 4, DONE_FOUR_WEEKS, day(27), {}, (), day(14)),
    (week_of(FEBRUARY), 1, DONE_FOUR_WEEKS, day(27), {}, (), day(21)),
    (week_of(FEBRUARY), 2, DONE_FOUR_WEEKS, day(27), {}, (), day(14)),
    (week_of(FEBRUARY), 5, DONE_FOUR_WEEKS, day(27), {}, (), day(-7)),
    (week_of(FEBRUARY), 5, DONE_FOUR_WEEKS, day(27), {}, (day(21),), day(21)),
    (week_of(FEBRUARY), 5, DONE_FOUR_WEEKS, day(27), {}, (day(14),), day(14)),
    (week_of(FEBRUARY), 5, DONE_FOUR_WEEKS, day(27), {}, (day(-7),), day(-7)),
    (week_of(FEBRUARY), 4, DONE_FOUR_WEEKS, day(27), {}, (day(-7),), day(14)),
    (week_of(FEBRUARY), 4, DONE_FOUR_WEEKS, day(27), {}, (day(-14), day(35)), day(14)),
    (week_of(FEBRUARY), 5, DONE_FOUR_WEEKS, day(27), {}, (day(0), day(14)), day(14)),
    (week_of(FEBRUARY), 5, DONE_FOUR_WEEKS, day(27), {}, (day(7), day(21)), day(21)),
    (
        week_of(day(35)),
        1,
        {day(28): 60.0, day(30): 90.0, day(32): 500.0},
        day(30),
        {day(30): 40.0, day(31): 70.0, day(33): 120.0},
        (),
        day(28),
    ),
    (week_of(FEBRUARY), 1, {day(21): 300.0}, None, {day(22): 50.0, day(26): 25.0}, (), day(21)),
    # Nothing done and nothing planned: four weeks of 0, the nearest named.
    (week_of(FEBRUARY), 4, {}, None, {}, (), day(21)),
]


@pytest.mark.parametrize(
    ("week", "weeks", "done", "series_last_day", "planned", "set_in_a_brief", "monday"),
    REFERENCE_CASES,
)
def test_the_reference_week_gives_the_reference_load_and_the_week_it_comes_from(
    week: Week,
    weeks: int,
    done: dict[date, float],
    series_last_day: date | None,
    planned: dict[date, float],
    set_in_a_brief: tuple[date, ...],
    monday: date,
) -> None:
    found = reference_week(
        week,
        weeks=weeks,
        done=done,
        series_last_day=series_last_day,
        planned=planned,
        set_in_a_brief=set_in_a_brief,
    )
    assert found.load == reference_load(
        week,
        weeks=weeks,
        done=done,
        series_last_day=series_last_day,
        planned=planned,
        set_in_a_brief=set_in_a_brief,
    )
    assert found.monday == monday


def test_of_two_weeks_of_the_same_load_the_nearer_is_named() -> None:
    # 18 and 25 January both 100: 25 January, the nearer.
    found = reference_week(
        week_of(FEBRUARY),
        weeks=2,
        done={day(14): 100.0, day(21): 100.0},
        series_last_day=day(27),
        planned={},
    )
    assert (found.load, found.monday) == (100.0, day(21))


@pytest.mark.parametrize("weeks", [0, -1, 1.5, True])
def test_the_reference_week_refuses_what_the_reference_load_refuses(weeks: Any) -> None:
    with pytest.raises(ValueError, match="weeks"):
        reference_week(week_of(FEBRUARY), weeks=weeks, done={}, series_last_day=None, planned={})
    with pytest.raises(ValueError, match="Monday"):
        reference_week(Week(day(1), day(7)), weeks=1, done={}, series_last_day=None, planned={})


# --- cycle_weeks ---------------------------------------------------------------------------


def test_the_polarized_file_looks_back_four_weeks() -> None:
    # Its step cycle: 3 build weeks and 1 recovery week, 3 + 1 = 4.
    assert cycle_weeks(polarized()) == 4


def test_the_made_up_file_looks_back_three_weeks(tmp_path: Path) -> None:
    # Its step cycle: 2 build weeks and 1 recovery week, 2 + 1 = 3.
    assert cycle_weeks(methodology(tmp_path)) == 3


# --- fitness_carried -----------------------------------------------------------------------

# 1 - e^(-1/42), the step of fitness (spec 8.6): about 0.0235283.
STEP = 1 - math.exp(-1 / 42)


def test_one_day_with_a_load_is_one_step_of_the_formula() -> None:
    # From 40 on Sunday 3 January, 82 planned on Monday:
    # 40 + (82 - 40) x 0.0235283 = 40 + 0.988189 = about 40.98819.
    answer = fitness_carried(40.0, from_day=day(-1), to_day=day(0), planned={day(0): 82.0})

    assert answer == pytest.approx(40.0 + (82.0 - 40.0) * STEP, abs=1e-12)
    assert answer == pytest.approx(40.98819, abs=1e-5)


def test_several_days_with_a_day_of_no_plan_between() -> None:
    # From 40 on Sunday: 82 on Monday, nothing on Tuesday, 60 on Wednesday.
    # The loads on Sunday and on Thursday are outside the days carried.
    monday = 40.0 + (82.0 - 40.0) * STEP
    tuesday = monday + (0.0 - monday) * STEP
    wednesday = tuesday + (60.0 - tuesday) * STEP
    planned = {day(-1): 500.0, day(0): 82.0, day(2): 60.0, day(3): 500.0}

    answer = fitness_carried(40.0, from_day=day(-1), to_day=day(2), planned=planned)

    assert answer == pytest.approx(wednesday, abs=1e-12)


def test_the_same_day_is_the_fitness_given() -> None:
    assert fitness_carried(40.0, from_day=day(0), to_day=day(0), planned={day(0): 82.0}) == 40.0


def test_a_from_day_after_the_to_day_is_refused() -> None:
    with pytest.raises(ValueError, match="day"):
        fitness_carried(40.0, from_day=day(1), to_day=day(0), planned={})


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf, True])
def test_a_fitness_that_is_not_a_finite_number_from_zero_is_refused(bad: Any) -> None:
    with pytest.raises(ValueError, match="fitness"):
        fitness_carried(bad, from_day=day(0), to_day=day(1), planned={})


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf])
def test_a_planned_load_carried_that_is_not_a_finite_number_from_zero_is_refused(
    bad: float,
) -> None:
    with pytest.raises(ValueError, match="load"):
        fitness_carried(40.0, from_day=day(0), to_day=day(1), planned={day(1): bad})


# --- fatigue_carried (step 11 of stage 3) --------------------------------------------------

# 1 - e^(-1/7), the step of fatigue (spec 8.6): about 0.1331221.
FATIGUE_STEP = 1 - math.exp(-1 / 7)


def test_fatigue_is_carried_a_day_at_a_time_by_its_own_step() -> None:
    # From 50 on Sunday: 82 on Monday, nothing on Tuesday, 60 on Wednesday:
    # 50 + 32 x 0.1331221 = 54.259907; 54.259907 x 0.8668779 = 47.036714;
    # 47.036714 + 12.963286 x 0.1331221 = 48.762414.
    monday = 50.0 + (82.0 - 50.0) * FATIGUE_STEP
    tuesday = monday + (0.0 - monday) * FATIGUE_STEP
    wednesday = tuesday + (60.0 - tuesday) * FATIGUE_STEP
    planned = {day(-1): 500.0, day(0): 82.0, day(2): 60.0, day(3): 500.0}

    answer = fatigue_carried(50.0, from_day=day(-1), to_day=day(2), planned=planned)

    assert answer == pytest.approx(wednesday, abs=1e-12)
    assert answer == pytest.approx(48.762414, abs=1e-5)


def test_the_same_day_is_the_fatigue_given() -> None:
    assert fatigue_carried(50.0, from_day=day(0), to_day=day(0), planned={day(0): 82.0}) == 50.0


def test_fatigue_from_a_day_after_the_to_day_is_refused() -> None:
    with pytest.raises(ValueError, match="fatigue is carried from a day"):
        fatigue_carried(50.0, from_day=day(1), to_day=day(0), planned={})


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf, True])
def test_a_fatigue_that_is_not_a_finite_number_from_zero_is_refused(bad: Any) -> None:
    with pytest.raises(ValueError, match="fatigue"):
        fatigue_carried(bad, from_day=day(0), to_day=day(1), planned={})
    with pytest.raises(ValueError, match="fatigue"):
        fatigue_of(("bike", "run"), {"bike": 42.5, "run": bad})


def test_the_fatigue_of_three_sports_is_their_sum() -> None:
    # 42.5 + 20 + 7.25 = 69.75; a planned sport with none adds nothing, one not
    # planned is not read.
    assert fatigue_of(("bike", "run", "swim"), FITNESS) == 69.75
    assert fatigue_of(("bike", "run"), {"bike": 42.5, "swim": math.nan}) == 42.5
    with pytest.raises(ValueError, match="each once"):
        fatigue_of(("bike", "bike"), FITNESS)


# --- week_windows ---------------------------------------------------------------------------


def window(start: int, end: int, *sports: str) -> Window:
    return Window(start=time(start, 0), end=time(end, 0), sports=sports or None)


TEMPLATE: dict[Weekday, list[Window]] = {
    "mon": [window(6, 7)],
    "tue": [window(18, 19, "bike")],
    "sat": [window(8, 11)],
    "sun": [window(8, 10)],
}


def test_each_day_of_the_week_has_the_windows_that_hold_on_it() -> None:
    # Tuesday's own day empties it; Wednesday has one of its own; Thursday and
    # Friday are not in the template; Sunday is closed for a B or C event.
    overrides = {day(1): [], day(2): [window(12, 13, "run")]}

    answer = week_windows(week_of(MONDAY), template=TEMPLATE, overrides=overrides, closed={day(6)})

    assert answer == {
        day(0): (window(6, 7),),
        day(1): (),
        day(2): (window(12, 13, "run"),),
        day(3): (),
        day(4): (),
        day(5): (window(8, 11),),
        day(6): (),
    }
    assert list(answer) == week_of(MONDAY).days


def test_with_nothing_closed_every_day_has_its_templates_windows() -> None:
    answer = week_windows(week_of(MONDAY), template=TEMPLATE, overrides={})

    assert answer[day(6)] == (window(8, 10),)
    assert answer[day(1)] == (window(18, 19, "bike"),)


# --- properties ---------------------------------------------------------------------------


@given(
    st.dates(date(2020, 1, 1), date(2035, 12, 31)),
    st.sets(st.integers(-3, 3)),
)
def test_next_week_starts_on_a_monday_from_today_to_seven_days_on(
    today: date, weeks_planned: set[int]
) -> None:
    this_monday = week_of(today).first_day
    planned = {this_monday + timedelta(weeks=n) for n in weeks_planned}

    week = next_week(today, planned)

    assert week == week_of(week.first_day)
    assert week.first_day.weekday() == 0
    assert today <= week.first_day <= today + timedelta(days=7)


@given(
    st.dates(date(2020, 1, 1), date(2035, 12, 31)),
    st.sets(st.integers(-3, 3)),
    st.integers(-21, 21),
)
def test_a_request_means_the_same_week_before_and_after_it_was_carried_out(
    today: date, weeks_planned: set[int], offset: int
) -> None:
    this_monday = week_of(today).first_day
    planned = {this_monday + timedelta(weeks=n) for n in weeks_planned}
    made = next_week(today, planned)
    asked = made.first_day + timedelta(days=offset)

    before = asked_week(today, planned, asked)
    after = asked_week(today, planned | {made.first_day}, asked)

    if offset == 0:
        # The week Generate makes now is asked by its Monday, and once it is
        # planned its Monday still names it.
        assert before == made
        assert after == made
    elif before is not None:
        # Any other day names a week only on a Monday whose week is planned:
        # it is that week, asked again.
        assert asked == today
        assert today in planned
        assert before == week_of(today)


LOADS = st.dictionaries(
    st.integers(-56, -1).map(lambda offset: FEBRUARY + timedelta(days=offset)),
    st.floats(0, 500, allow_nan=False),
)


@given(
    LOADS,
    LOADS,
    st.none() | st.integers(-56, 0).map(lambda offset: FEBRUARY + timedelta(days=offset)),
    st.integers(1, 8),
)
def test_the_reference_load_is_never_below_any_one_of_its_weeks(
    done: dict[date, float], planned: dict[date, float], series_last_day: date | None, weeks: int
) -> None:
    answer = reference_load(
        week_of(FEBRUARY), weeks=weeks, done=done, series_last_day=series_last_day, planned=planned
    )

    for back in range(1, weeks + 1):
        week = week_of(FEBRUARY - timedelta(weeks=back))
        load = math.fsum(
            counted_load(one, done=done, series_last_day=series_last_day, planned=planned)
            for one in week.days
        )
        assert answer >= load


@given(st.floats(0, 200, allow_nan=False), st.integers(0, 60))
def test_fitness_carried_with_no_planned_load_never_rises(fitness: float, days: int) -> None:
    answer = fitness_carried(fitness, from_day=MONDAY, to_day=day(days), planned={})

    assert answer <= fitness


# --- the loads and the fitness of the planned sports (step 9 of stage 3, R31) ---------------

BY_SPORT: dict[Sport, dict[date, float]] = {
    "bike": {day(0): 50.0, day(1): 40.0},
    "run": {day(1): 30.0, day(2): 20.5},
    "swim": {day(2): 10.0, day(3): 15.0},
}
FITNESS: dict[Sport, float] = {"bike": 42.5, "run": 20.0, "swim": 7.25}


def test_the_bike_alone_gives_back_the_bikes_own_loads() -> None:
    assert loads_done(("bike",), BY_SPORT) == {day(0): 50.0, day(1): 40.0}


def test_the_loads_of_three_sports_are_added_day_by_day() -> None:
    # Monday 50 (bike); Tuesday 40 + 30 = 70; Wednesday 20.5 + 10 = 30.5;
    # Thursday 15 (swim).
    answer = loads_done(("bike", "run", "swim"), BY_SPORT)

    assert answer == {day(0): 50.0, day(1): 70.0, day(2): 30.5, day(3): 15.0}
    assert list(answer) == [day(0), day(1), day(2), day(3)]


def test_a_sport_not_planned_adds_nothing_and_is_not_read() -> None:
    # The run's -1 would be refused if it were read: the bike and the swim do
    # not read it. Monday 50; Tuesday 40; Wednesday 10; Thursday 15.
    with_a_bad_run = {**BY_SPORT, "run": {day(1): -1.0, day(5): math.nan}}

    assert loads_done(("bike", "swim"), with_a_bad_run) == {
        day(0): 50.0,
        day(1): 40.0,
        day(2): 10.0,
        day(3): 15.0,
    }


def test_a_planned_sport_with_no_loads_adds_nothing() -> None:
    assert loads_done(("bike", "run"), {"bike": {day(0): 50.0}}) == {day(0): 50.0}
    assert loads_done(("swim",), {}) == {}


def test_the_loads_added_are_what_the_reference_load_takes_as_done() -> None:
    # The week of 4 January 2027 is the one before 11 January: 50 + 70 + 30.5 +
    # 15 = 165.5 done, the series reaching its Sunday.
    done = loads_done(("bike", "run", "swim"), BY_SPORT)

    assert (
        reference_load(week_of(day(7)), weeks=1, done=done, series_last_day=day(6), planned={})
        == 165.5
    )


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf, True])
def test_a_load_of_a_planned_sport_that_is_not_a_finite_number_from_zero_is_refused(
    bad: Any,
) -> None:
    with pytest.raises(ValueError, match="load"):
        loads_done(("bike", "run"), {**BY_SPORT, "run": {day(1): bad}})


def test_the_bike_alone_gives_back_the_bikes_own_fitness() -> None:
    assert fitness_of(("bike",), FITNESS) == 42.5


def test_the_fitness_of_three_sports_is_their_sum() -> None:
    # 42.5 + 20 + 7.25 = 69.75; the bike and the swim, 42.5 + 7.25 = 49.75.
    assert fitness_of(("bike", "run", "swim"), FITNESS) == 69.75
    assert fitness_of(("bike", "swim"), FITNESS) == 49.75


def test_a_planned_sport_without_a_fitness_adds_nothing_and_one_not_planned_is_not_read() -> None:
    # The swim's NaN is not read for the bike and the run; the run has none: 42.5.
    assert fitness_of(("bike", "run"), {"bike": 42.5, "swim": math.nan}) == 42.5
    assert fitness_of(("run",), {}) == 0.0


@pytest.mark.parametrize("bad", [-1.0, math.nan, math.inf, True])
def test_a_fitness_of_a_planned_sport_that_is_not_a_finite_number_from_zero_is_refused(
    bad: Any,
) -> None:
    with pytest.raises(ValueError, match="fitness"):
        fitness_of(("bike", "run"), {"bike": 42.5, "run": bad})


@pytest.mark.parametrize("sports", [(), ("bike", "bike"), ("ski",)])
def test_sports_that_are_not_one_or_more_each_once_are_refused(sports: Any) -> None:
    with pytest.raises(ValueError, match="each once"):
        loads_done(sports, BY_SPORT)
    with pytest.raises(ValueError, match="each once"):
        fitness_of(sports, FITNESS)


@given(loads_by_sport())
def test_the_fitness_of_the_loads_added_is_the_sum_of_each_sports_fitness(
    drawn: tuple[tuple[Sport, ...], dict[Sport, dict[date, float]]],
) -> None:
    # Fitness from 0, stepped by the application's own step (`fitness_after`)
    # over every day: of the loads added up by `loads_done`, and of each sport
    # alone, added up by `fitness_of`. Every sport has a load on every day drawn.
    sports, by_sport = drawn
    added = loads_done(sports, by_sport)
    days = sorted(added)

    together = fitness_after(0.0, [added[one] for one in days])
    each = {sport: fitness_after(0.0, [by_sport[sport][one] for one in days]) for sport in sports}

    assert math.isclose(together, fitness_of(sports, each), rel_tol=0.0, abs_tol=1e-9)


@given(
    LOADS,
    LOADS,
    st.none() | st.integers(-56, 0).map(lambda offset: FEBRUARY + timedelta(days=offset)),
    st.integers(1, 8),
    st.sets(st.integers(1, 8).map(lambda back: FEBRUARY - timedelta(weeks=back))),
)
def test_the_reference_week_is_the_reference_load_and_names_a_week_of_that_load(
    done: dict[date, float],
    planned: dict[date, float],
    series_last_day: date | None,
    weeks: int,
    set_in_a_brief: set[date],
) -> None:
    found = reference_week(
        week_of(FEBRUARY),
        weeks=weeks,
        done=done,
        series_last_day=series_last_day,
        planned=planned,
        set_in_a_brief=set_in_a_brief,
    )

    assert found.load == reference_load(
        week_of(FEBRUARY),
        weeks=weeks,
        done=done,
        series_last_day=series_last_day,
        planned=planned,
        set_in_a_brief=set_in_a_brief,
    )
    assert FEBRUARY - timedelta(weeks=weeks) <= found.monday < FEBRUARY
    assert found.load == math.fsum(
        counted_load(one, done=done, series_last_day=series_last_day, planned=planned)
        for one in week_of(found.monday).days
    )
