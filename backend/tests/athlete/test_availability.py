"""The rules of the weekly template and its limits (spec 3).

Pure functions; every time and number here is made up.
"""

import math
from datetime import date, time, timedelta

import pytest

from app.athlete.availability import (
    ENDS_BEFORE_IT_STARTS,
    NO_SPORTS,
    OVERLAP,
    TOO_MANY_WINDOWS,
    TOO_SHORT,
    WEEKDAYS,
    WEEKLY_HOURS_OUT_OF_BOUNDS,
    Weekday,
    Window,
    check_week,
    clock_text,
    clock_time,
    day_fault,
    on_day,
    ordered_sports,
    weekly_hours,
    weekly_minutes,
    windows_on,
    windows_seconds,
)
from app.athlete.inputs import Refused


def window(start: str, end: str, sports: tuple[str, ...] | None = None) -> Window:
    return Window(start=clock_time(start), end=clock_time(end), sports=sports)


def week_refusal(week: dict[Weekday, list[Window]]) -> str:
    with pytest.raises(Refused) as refused:
        check_week(week)
    return refused.value.sentence


def hours_refusal(hours: float) -> str:
    with pytest.raises(Refused) as refused:
        weekly_minutes(hours)
    return refused.value.sentence


# --- the tails ---------------------------------------------------------------------------------


def test_the_tails_are_the_agreed_words_in_lower_case() -> None:
    assert TOO_MANY_WINDOWS == "a day can have at most 4 windows"
    assert ENDS_BEFORE_IT_STARTS == "a window has to end after it starts"
    assert TOO_SHORT == "a window has to be at least 15 minutes long"
    assert NO_SPORTS == "a window that names sports has to name at least one"
    assert OVERLAP == "two windows overlap"
    assert WEEKLY_HOURS_OUT_OF_BOUNDS == (
        "The weekly hours have to be between 1 and 40, in half hours"
    )


def test_a_day_without_windows_or_with_good_ones_has_no_fault() -> None:
    assert day_fault([]) is None
    assert day_fault([window("06:00", "07:15"), window("18:30", "19:30", ("bike",))]) is None


def test_a_window_that_ends_when_it_starts_or_before_is_refused() -> None:
    assert day_fault([window("07:00", "07:00")]) == ENDS_BEFORE_IT_STARTS
    assert day_fault([window("07:00", "06:59")]) == ENDS_BEFORE_IT_STARTS
    # A window across midnight is written ending before it starts.
    assert day_fault([window("22:00", "01:00")]) == ENDS_BEFORE_IT_STARTS


def test_a_window_is_at_least_15_minutes_long() -> None:
    # 06:00 to 06:14 is 14 minutes; to 06:15, 15; to 06:16, 16.
    assert day_fault([window("06:00", "06:14")]) == TOO_SHORT
    assert day_fault([window("06:00", "06:15")]) is None
    assert day_fault([window("06:00", "06:16")]) is None


def test_the_latest_a_window_can_end_is_23_59() -> None:
    assert day_fault([window("23:44", "23:59")]) is None
    assert day_fault([window("23:45", "23:59")]) == TOO_SHORT


def test_a_window_that_names_sports_names_at_least_one() -> None:
    assert day_fault([window("06:00", "07:00", ())]) == NO_SPORTS
    # None is any sport.
    assert day_fault([window("06:00", "07:00", None)]) is None


def test_a_day_has_at_most_4_windows() -> None:
    four = [window(f"0{hour}:00", f"0{hour}:30") for hour in (1, 3, 5, 7)]
    five = [*four, window("09:00", "09:30")]

    assert day_fault(four) is None
    assert day_fault(five) == TOO_MANY_WINDOWS


def test_windows_that_touch_do_not_overlap() -> None:
    assert day_fault([window("06:00", "07:00"), window("07:00", "08:00")]) is None


def test_one_minute_of_overlap_is_refused() -> None:
    assert day_fault([window("06:00", "07:01"), window("07:00", "08:00")]) == OVERLAP


def test_two_windows_with_the_same_start_overlap() -> None:
    assert day_fault([window("06:00", "07:00"), window("06:00", "06:30")]) == OVERLAP


def test_overlap_is_judged_on_the_windows_ordered_by_start() -> None:
    # Sent out of order: 18:00 to 19:00, then 06:00 to 08:00, then 07:30 to
    # 09:00. Ordered by start, 07:30 begins before 08:00, when the one before
    # it ends.
    sent = [window("18:00", "19:00"), window("06:00", "08:00"), window("07:30", "09:00")]
    assert day_fault(sent) == OVERLAP
    # One inside another overlaps too.
    assert day_fault([window("06:00", "12:00"), window("07:00", "08:00")]) == OVERLAP
    # Out of order but apart, nothing overlaps.
    assert day_fault([window("18:00", "19:00"), window("06:00", "07:00")]) is None


# --- the first fault ---------------------------------------------------------------------------


def test_too_many_windows_comes_before_any_window_s_own_fault() -> None:
    five = [window("06:00", "06:01")] * 5

    assert day_fault(five) == TOO_MANY_WINDOWS


def test_each_window_is_judged_in_the_order_sent() -> None:
    # The second window sent is too short; the first sent has no sports.
    assert day_fault([window("18:00", "19:00", ()), window("06:00", "06:10")]) == NO_SPORTS
    assert day_fault([window("06:00", "06:10"), window("18:00", "19:00", ())]) == TOO_SHORT


def test_within_a_window_the_end_comes_before_the_length_and_the_sports() -> None:
    assert day_fault([window("07:00", "06:00", ())]) == ENDS_BEFORE_IT_STARTS
    assert day_fault([window("06:00", "06:10", ())]) == TOO_SHORT


def test_a_window_s_own_fault_comes_before_overlap() -> None:
    sent = [window("06:00", "08:00"), window("07:00", "09:00"), window("18:00", "18:05")]

    assert day_fault(sent) == TOO_SHORT


# --- the week ----------------------------------------------------------------------------------


def test_the_days_run_from_monday_to_sunday() -> None:
    assert WEEKDAYS == ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def test_a_fault_names_the_day_by_its_full_name() -> None:
    assert on_day("tue", OVERLAP) == "On Tuesday, two windows overlap"
    assert [on_day(day, "x") for day in WEEKDAYS] == [
        "On Monday, x",
        "On Tuesday, x",
        "On Wednesday, x",
        "On Thursday, x",
        "On Friday, x",
        "On Saturday, x",
        "On Sunday, x",
    ]


def test_a_good_week_passes() -> None:
    check_week({"mon": [window("06:00", "07:00")], "sun": []})
    check_week({})


def test_the_first_day_with_a_fault_from_monday_on_is_the_one_said() -> None:
    week: dict[Weekday, list[Window]] = {
        # Given out of order: the order of the days decides, not the order given.
        "fri": [window("06:00", "06:05")],
        "tue": [window("06:00", "08:00"), window("07:00", "09:00")],
    }

    assert week_refusal(week) == "On Tuesday, two windows overlap"


def test_every_tail_reaches_the_week_with_its_day() -> None:
    assert week_refusal({"wed": [window("06:00", "06:00")]}) == (
        "On Wednesday, a window has to end after it starts"
    )
    assert week_refusal({"sun": [window("06:00", "06:14")]}) == (
        "On Sunday, a window has to be at least 15 minutes long"
    )
    assert week_refusal({"mon": [window("06:00", "07:00", ())]}) == (
        "On Monday, a window that names sports has to name at least one"
    )
    assert week_refusal({"sat": [window(f"0{h}:00", f"0{h}:30") for h in range(1, 6)]}) == (
        "On Saturday, a day can have at most 4 windows"
    )


# --- the weekly hours --------------------------------------------------------------------------


def test_no_weekly_limit_is_none() -> None:
    assert weekly_minutes(None) is None
    assert weekly_hours(None) is None


def test_the_weekly_hours_are_kept_as_minutes() -> None:
    # 1 * 60 = 60; 7.5 * 60 = 450; 40 * 60 = 2,400.
    assert weekly_minutes(1) == 60
    assert weekly_minutes(7.5) == 450
    assert weekly_minutes(40) == 2_400


def test_minutes_are_answered_as_hours() -> None:
    # 60 / 60 = 1; 450 / 60 = 7.5; 2,400 / 60 = 40.
    assert weekly_hours(60) == 1
    assert weekly_hours(450) == 7.5
    assert weekly_hours(2_400) == 40


def test_the_weekly_hours_are_from_1_to_40_in_half_hours() -> None:
    for hours in (0.5, 0, 40.5, 7.25, 1.1, -1):
        assert hours_refusal(hours) == WEEKLY_HOURS_OUT_OF_BOUNDS
    for hours in (1, 1.5, 39.5, 40):
        # Twice each is a whole number, so the minutes are too.
        assert weekly_minutes(hours) == hours * 60


def test_what_is_not_a_number_is_refused() -> None:
    for hours in (math.nan, math.inf, -math.inf):
        assert hours_refusal(hours) == WEEKLY_HOURS_OUT_OF_BOUNDS


# --- sports, times and lengths -----------------------------------------------------------------


def test_sports_are_ordered_bike_run_swim() -> None:
    assert ordered_sports(["swim", "bike"]) == ["bike", "swim"]
    assert ordered_sports(["swim", "run", "bike"]) == ["bike", "run", "swim"]
    assert ordered_sports(["run"]) == ["run"]
    assert ordered_sports([]) == []
    # Any sport stays any sport.
    assert ordered_sports(None) is None


def test_all_three_sports_named_stay_named() -> None:
    assert ordered_sports(["run", "swim", "bike"]) == ["bike", "run", "swim"]


def test_times_are_read_and_written_as_hours_and_minutes() -> None:
    assert clock_time("06:05") == time(6, 5)
    assert clock_time("23:59") == time(23, 59)
    assert clock_text(time(6, 5)) == "06:05"
    assert clock_text(time(0, 0)) == "00:00"


def test_the_windows_add_up_to_the_seconds_of_their_lengths() -> None:
    # 06:00 to 07:15 is 75 minutes, 4,500 s; 18:30 to 19:30 is 60, 3,600 s:
    # 4,500 + 3,600 = 8,100.
    assert windows_seconds([window("06:00", "07:15"), window("18:30", "19:30")]) == 8_100
    # 00:00 to 23:59 is 1,439 minutes: 86,340 s.
    assert windows_seconds([window("00:00", "23:59")]) == 86_340
    assert windows_seconds([]) == 0


# --- the windows that hold on a day ----------------------------------------------------------

# Monday 4 January 2027 and the days after it; every window is made up.
A_MONDAY = date(2027, 1, 4)
A_TUESDAY = A_MONDAY + timedelta(days=1)
A_SATURDAY = A_MONDAY + timedelta(days=5)

TEMPLATE: dict[Weekday, list[Window]] = {
    "mon": [window("06:00", "07:00")],
    "tue": [window("18:00", "19:30", ("bike",)), window("20:00", "21:00")],
    "sat": [],
}


def test_a_day_without_an_override_has_its_weekdays_windows() -> None:
    assert windows_on(A_MONDAY, TEMPLATE, {}) == (window("06:00", "07:00"),)
    assert windows_on(A_TUESDAY, TEMPLATE, {}) == (
        window("18:00", "19:30", ("bike",)),
        window("20:00", "21:00"),
    )
    # The same weekday a week on.
    assert windows_on(A_MONDAY + timedelta(days=7), TEMPLATE, {}) == (window("06:00", "07:00"),)


def test_an_override_replaces_the_template_on_its_day_only() -> None:
    overrides = {A_MONDAY: [window("12:00", "13:00", ("run",))]}

    assert windows_on(A_MONDAY, TEMPLATE, overrides) == (window("12:00", "13:00", ("run",)),)
    assert windows_on(A_MONDAY + timedelta(days=7), TEMPLATE, overrides) == (
        window("06:00", "07:00"),
    )


def test_an_empty_override_is_a_day_without_windows() -> None:
    assert windows_on(A_TUESDAY, TEMPLATE, {A_TUESDAY: []}) == ()


def test_an_override_gives_windows_to_a_day_the_template_leaves_empty() -> None:
    assert windows_on(A_SATURDAY, TEMPLATE, {A_SATURDAY: [window("08:00", "11:00")]}) == (
        window("08:00", "11:00"),
    )


def test_a_weekday_the_template_does_not_name_has_no_windows() -> None:
    # Wednesday is not in the template; Saturday is, with no windows.
    assert windows_on(A_MONDAY + timedelta(days=2), TEMPLATE, {}) == ()
    assert windows_on(A_SATURDAY, TEMPLATE, {}) == ()
