"""The rules of the overrides of single days (spec 3).

Pure functions; every day, time and sport here is made up.
"""

from datetime import date, time
from typing import Any

import pytest

from app.athlete.availability import (
    ENDS_BEFORE_IT_STARTS,
    NO_SPORTS,
    OVERLAP,
    OVERRIDE_DAY_HAS_PASSED,
    OVERRIDE_DAYS_AHEAD,
    OVERRIDE_TOO_FAR_AHEAD,
    TOO_MANY_WINDOWS,
    TOO_SHORT,
    Window,
    check_override,
    check_override_day,
    clock_time,
    from_stored,
    on_its_own,
    override_last_day,
    to_stored,
)
from app.athlete.inputs import Refused

TODAY = date(2026, 12, 1)
# 2026-12-01 + 365 days: the 365 days from 2026-12-01 to 2027-12-01 hold no
# 29 February (2027 is no leap year), so a year on is exactly 365 days.
LAST_DAY = date(2027, 12, 1)


def window(start: str, end: str, sports: tuple[str, ...] | None = None) -> Window:
    return Window(start=clock_time(start), end=clock_time(end), sports=sports)


GOOD = [window("06:00", "07:00"), window("18:00", "19:30", ("bike",))]


def refusal(day: date, windows: list[Window], today: date = TODAY) -> str:
    with pytest.raises(Refused) as refused:
        check_override(day, windows, today=today)
    return refused.value.sentence


def day_refusal(day: date, today: date = TODAY) -> str:
    with pytest.raises(Refused) as refused:
        check_override_day(day, today=today)
    return refused.value.sentence


# --- the sentences -----------------------------------------------------------------------------


def test_the_sentences_are_the_agreed_words() -> None:
    assert OVERRIDE_DAY_HAS_PASSED == "A day that has passed cannot be changed"
    assert OVERRIDE_TOO_FAR_AHEAD == "A day can be set at most 365 days ahead"
    assert OVERRIDE_DAYS_AHEAD == 365


def test_every_tail_stands_on_its_own_with_a_capital_and_nothing_in_front() -> None:
    assert [
        on_its_own(tail)
        for tail in (TOO_MANY_WINDOWS, ENDS_BEFORE_IT_STARTS, TOO_SHORT, NO_SPORTS, OVERLAP)
    ] == [
        "A day can have at most 4 windows",
        "A window has to end after it starts",
        "A window has to be at least 15 minutes long",
        "A window that names sports has to name at least one",
        "Two windows overlap",
    ]


@pytest.mark.parametrize(
    ("windows", "sentence"),
    [
        ([window(f"0{hour}:00", f"0{hour}:30") for hour in range(1, 6)], TOO_MANY_WINDOWS),
        ([window("07:00", "07:00")], ENDS_BEFORE_IT_STARTS),
        # Across midnight: 22:00 to 01:00 ends before it starts.
        ([window("22:00", "01:00")], ENDS_BEFORE_IT_STARTS),
        # 06:00 to 06:14 is 14 minutes.
        ([window("06:00", "06:14")], TOO_SHORT),
        ([window("06:00", "07:00", ())], NO_SPORTS),
        # One minute of overlap, sent out of order.
        ([window("07:00", "08:00"), window("06:00", "07:01")], OVERLAP),
    ],
)
def test_every_tail_reaches_an_override_capitalised(windows: list[Window], sentence: str) -> None:
    assert refusal(TODAY, windows) == sentence[0].upper() + sentence[1:]


# --- the days ----------------------------------------------------------------------------------


def test_the_last_day_is_365_days_after_today() -> None:
    assert override_last_day(TODAY) == LAST_DAY


def test_the_last_day_crossing_a_29_february_is_the_29th() -> None:
    # 2027-03-01 + 365 days: from 2027-03-01 to 2028-03-01 is 366 days, for
    # 2028-02-29 lies between, so 365 days on is the day before, 2028-02-29.
    assert override_last_day(date(2027, 3, 1)) == date(2028, 2, 29)


def test_a_day_is_from_today_to_the_last_day_both_included() -> None:
    # At the bounds and just inside.
    for day in (TODAY, date(2026, 12, 2), date(2027, 11, 30), LAST_DAY):
        check_override(day, GOOD, today=TODAY)
    # Just outside.
    assert refusal(date(2026, 11, 30), GOOD) == "A day that has passed cannot be changed"
    assert refusal(date(2027, 12, 2), GOOD) == "A day can be set at most 365 days ahead"
    # Far outside.
    assert refusal(date(2020, 1, 1), GOOD) == "A day that has passed cannot be changed"
    assert refusal(date(2030, 1, 1), GOOD) == "A day can be set at most 365 days ahead"


def test_a_day_crossing_a_29_february_may_be_that_29th_and_not_the_day_after() -> None:
    today = date(2027, 3, 1)

    check_override(date(2028, 2, 29), GOOD, today=today)
    assert refusal(date(2028, 3, 1), GOOD, today=today) == OVERRIDE_TOO_FAR_AHEAD


def test_a_day_not_available_is_an_empty_list() -> None:
    check_override(TODAY, [], today=TODAY)
    check_override(LAST_DAY, [], today=TODAY)


def test_a_passed_day_is_said_before_the_windows() -> None:
    assert refusal(date(2026, 11, 30), [window("07:00", "06:00")]) == OVERRIDE_DAY_HAS_PASSED


def test_a_day_too_far_ahead_is_said_before_the_windows() -> None:
    assert refusal(date(2027, 12, 2), [window("07:00", "06:00")]) == OVERRIDE_TOO_FAR_AHEAD


def test_within_the_windows_the_first_fault_of_the_rule_is_said() -> None:
    # Too many windows comes before any window's own fault.
    assert refusal(TODAY, [window("07:00", "06:00")] * 5) == "A day can have at most 4 windows"
    # Each window in the order sent, before the overlap.
    assert (
        refusal(
            TODAY,
            [window("06:00", "08:00"), window("07:00", "09:00"), window("18:00", "19:00", ())],
        )
        == "A window that names sports has to name at least one"
    )


def test_giving_a_day_back_is_refused_only_for_a_day_that_has_passed() -> None:
    assert day_refusal(date(2026, 11, 30)) == OVERRIDE_DAY_HAS_PASSED
    for day in (TODAY, LAST_DAY, date(2027, 12, 2), date(2030, 1, 1)):
        check_override_day(day, today=TODAY)


# --- what is stored ----------------------------------------------------------------------------


def test_windows_are_stored_by_start_with_their_sports_bike_run_swim() -> None:
    sent = [
        window("18:00", "19:30", ("swim", "bike")),
        window("06:00", "07:00"),
        window("12:00", "13:00", ("run", "swim", "bike")),
    ]

    assert to_stored(sent) == [
        {"start": "06:00", "end": "07:00", "sports": None},
        {"start": "12:00", "end": "13:00", "sports": ["bike", "run", "swim"]},
        {"start": "18:00", "end": "19:30", "sports": ["bike", "swim"]},
    ]


def test_a_day_not_available_is_stored_as_an_empty_list() -> None:
    assert to_stored([]) == []
    assert from_stored([]) == []


def test_the_same_windows_in_another_order_are_stored_the_same() -> None:
    assert to_stored([window("18:00", "19:00", ("run", "bike")), window("06:00", "07:00")]) == (
        to_stored([window("06:00", "07:00"), window("18:00", "19:00", ("bike", "run"))])
    )


def test_what_is_stored_reads_back_as_windows_by_start() -> None:
    stored: list[dict[str, Any]] = [
        {"start": "18:00", "end": "19:30", "sports": ["swim", "bike"]},
        {"start": "06:00", "end": "07:00", "sports": None},
    ]

    assert from_stored(stored) == [
        Window(start=time(6, 0), end=time(7, 0), sports=None),
        Window(start=time(18, 0), end=time(19, 30), sports=("bike", "swim")),
    ]


def test_windows_go_round_through_what_is_stored() -> None:
    assert from_stored(to_stored(GOOD)) == GOOD
