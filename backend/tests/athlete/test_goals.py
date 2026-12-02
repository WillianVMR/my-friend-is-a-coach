"""The rules of the athlete's goal: an event's state, what may be sent, the units (spec 3).

Pure functions; every name, day and number here is made up.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from app.athlete.goals import (
    DAY_HAS_PASSED,
    DISTANCE_OUT_OF_BOUNDS,
    DURATION_NOT_WRITTEN,
    DURATION_OUT_OF_BOUNDS,
    NAME_TOO_LONG,
    NEEDS_A_NAME,
    NEEDS_A_SIZE,
    TOO_FAR_AHEAD,
    Checked,
    Refused,
    StoredEvent,
    can_take_back,
    check,
    duration_text,
    in_force,
    last_day,
    metres,
    seconds,
    state_of,
)
from app.athlete.thresholds import today_of
from app.db.models import Athlete

TODAY = date(2026, 12, 1)


def sent(**changed: Any) -> dict[str, Any]:
    """A cycling event that passes every check, with `changed` in its place."""
    said: dict[str, Any] = {
        "name": "Made-up Gran Fondo",
        "day": date(2027, 5, 16),
        "distance_km": 120.0,
        "duration": None,
        "priority": "A",
    }
    said.update(changed)
    return said


def refusal(**changed: Any) -> str:
    with pytest.raises(Refused) as refused:
        check(**sent(**changed), today=TODAY)
    return refused.value.sentence


def an_event(day: date, status: str = "active") -> StoredEvent:
    return StoredEvent(status=status, event_date=day)


# --- the state of an event --------------------------------------------------------------------


def test_an_event_is_in_force_until_its_day_is_over() -> None:
    day = date(2027, 5, 16)

    assert state_of("active", day, today=day - timedelta(days=1)) == "in_force"
    # On its day it is still in force: it is the day it was trained for.
    assert state_of("active", day, today=day) == "in_force"
    assert state_of("active", day, today=day + timedelta(days=1)) == "past"


def test_a_set_aside_event_is_set_aside_whatever_its_day() -> None:
    day = date(2027, 5, 16)

    for today in (day - timedelta(days=1), day, day + timedelta(days=1)):
        assert state_of("set_aside", day, today=today) == "set_aside"


def test_no_event_is_in_force_among_none() -> None:
    assert in_force([], TODAY) is None


def test_the_event_in_force_is_the_active_one_whose_day_has_not_passed() -> None:
    past = an_event(date(2026, 11, 30))
    aside = an_event(date(2027, 3, 1), "set_aside")
    coming = an_event(date(2027, 5, 16))

    assert in_force([past, aside, coming], TODAY) == coming
    assert in_force([past, aside], TODAY) is None
    # On the event's day it is still the one in force; the day after, none is.
    assert in_force([coming], date(2027, 5, 16)) == coming
    assert in_force([coming], date(2027, 5, 17)) is None


def test_of_several_in_force_the_last_given_is_the_one() -> None:
    # The application never stores two, but a read must still pick one.
    first, second = an_event(date(2027, 5, 16)), an_event(date(2027, 6, 1))

    assert in_force([first, second], TODAY) == second


def test_a_set_aside_event_may_be_taken_back_while_its_day_is_to_come_and_none_is_in_force() -> (
    None
):
    aside = an_event(date(2027, 3, 1), "set_aside")

    assert can_take_back(aside, [aside], TODAY)
    # On its day too: it would be in force again.
    assert can_take_back(aside, [aside], date(2027, 3, 1))


def test_a_set_aside_event_whose_day_has_passed_cannot_be_taken_back() -> None:
    aside = an_event(date(2027, 3, 1), "set_aside")

    assert not can_take_back(aside, [aside], date(2027, 3, 2))


def test_a_set_aside_event_cannot_be_taken_back_while_another_is_in_force() -> None:
    aside = an_event(date(2027, 3, 1), "set_aside")
    other = an_event(date(2027, 5, 16))

    assert not can_take_back(aside, [aside, other], TODAY)
    # A past one is in nobody's way.
    assert can_take_back(aside, [aside, an_event(date(2026, 11, 1))], TODAY)


def test_only_a_set_aside_event_is_taken_back() -> None:
    active = an_event(date(2027, 5, 16))
    past = an_event(date(2026, 11, 1))

    assert not can_take_back(active, [active], TODAY)
    assert not can_take_back(past, [past], TODAY)


# --- today and the last day -------------------------------------------------------------------


def test_the_last_day_is_730_days_after_today() -> None:
    # 2026-12-01 + 365 days = 2027-12-01; 2028 is a leap year, so + 366 more
    # = 2028-12-01 is 731 days, and 730 days is the day before it.
    assert last_day(TODAY) == date(2028, 11, 30)


def test_today_is_taken_on_the_athletes_calendar() -> None:
    athlete = Athlete(name="Test Athlete", timezone="America/Sao_Paulo")
    # Half past one at night on 2 December in UTC is half past ten on the
    # evening of 1 December in Sao Paulo, three hours behind.
    now = datetime(2026, 12, 2, 1, 30, tzinfo=UTC)
    today = today_of(athlete, now)

    assert today == date(2026, 12, 1)
    # So an event on 1 December has not passed there, though it has in UTC,
    assert check(**sent(day=date(2026, 12, 1)), today=today).day == date(2026, 12, 1)
    assert state_of("active", date(2026, 12, 1), today=today) == "in_force"
    # and the last day is counted from that day, not from 2 December.
    assert last_day(today) == date(2028, 11, 30)
    assert refusal(day=date(2028, 12, 1)) == TOO_FAR_AHEAD


# --- what is checked --------------------------------------------------------------------------


def test_what_passes_is_kept_in_the_stored_units() -> None:
    assert check(**sent(name="  Made-up Fondo  ", duration="5:30"), today=TODAY) == Checked(
        name="Made-up Fondo",
        day=date(2027, 5, 16),
        distance_m=120_000,
        # 5 * 3600 + 30 * 60 = 19,800.
        duration_s=19_800,
        priority="A",
    )


def test_an_event_needs_a_name() -> None:
    assert refusal(name="") == NEEDS_A_NAME
    # Spaces alone are no name: the name is trimmed first.
    assert refusal(name="   ") == NEEDS_A_NAME
    assert check(**sent(name="X"), today=TODAY).name == "X"


def test_a_name_has_at_most_80_characters_after_trimming() -> None:
    assert check(**sent(name="a" * 80), today=TODAY).name == "a" * 80
    assert check(**sent(name=" " + "a" * 80 + " "), today=TODAY).name == "a" * 80
    assert check(**sent(name="a" * 79), today=TODAY).name == "a" * 79
    assert refusal(name="a" * 81) == NAME_TOO_LONG


def test_the_day_is_from_today_to_730_days_ahead_both_included() -> None:
    assert refusal(day=TODAY - timedelta(days=1)) == DAY_HAS_PASSED
    assert check(**sent(day=TODAY), today=TODAY).day == TODAY
    assert check(**sent(day=TODAY + timedelta(days=1)), today=TODAY).day == TODAY + timedelta(
        days=1
    )
    assert check(**sent(day=date(2028, 11, 29)), today=TODAY).day == date(2028, 11, 29)
    assert check(**sent(day=date(2028, 11, 30)), today=TODAY).day == date(2028, 11, 30)
    assert refusal(day=date(2028, 12, 1)) == TOO_FAR_AHEAD


def test_an_event_needs_a_distance_or_a_duration() -> None:
    assert refusal(distance_km=None, duration=None) == NEEDS_A_SIZE
    assert check(**sent(distance_km=None, duration="3:00"), today=TODAY).duration_s == 10_800
    assert check(**sent(distance_km=80.0, duration=None), today=TODAY).distance_m == 80_000


def test_both_a_distance_and_a_duration_are_kept() -> None:
    checked = check(**sent(distance_km=100.0, duration="4:15"), today=TODAY)

    # 4 * 3600 + 15 * 60 = 15,300.
    assert (checked.distance_m, checked.duration_s) == (100_000, 15_300)


def test_the_distance_is_from_1_to_1000_km_as_sent() -> None:
    assert refusal(distance_km=0.999) == DISTANCE_OUT_OF_BOUNDS
    # 0.9996 km would round to 1,000 m, but the bound is held to what was sent.
    assert refusal(distance_km=0.9996) == DISTANCE_OUT_OF_BOUNDS
    assert refusal(distance_km=0.0) == DISTANCE_OUT_OF_BOUNDS
    assert refusal(distance_km=-5.0) == DISTANCE_OUT_OF_BOUNDS
    assert check(**sent(distance_km=1.0), today=TODAY).distance_m == 1_000
    assert check(**sent(distance_km=1.001), today=TODAY).distance_m == 1_001
    assert check(**sent(distance_km=999.999), today=TODAY).distance_m == 999_999
    assert check(**sent(distance_km=1000.0), today=TODAY).distance_m == 1_000_000
    assert refusal(distance_km=1000.001) == DISTANCE_OUT_OF_BOUNDS


def test_a_duration_is_written_as_hours_and_minutes() -> None:
    for wrong in ("5:60", "abc", "", "5", "5:3", "530", "5:30:00", "123:00", "-1:30", "5 :30"):
        assert refusal(duration=wrong) == DURATION_NOT_WRITTEN, wrong
    # Only the digits 0 to 9: another script's digits are no hours.
    assert refusal(duration=chr(0x0665) + ":30") == DURATION_NOT_WRITTEN
    assert check(**sent(duration="05:30"), today=TODAY).duration_s == 19_800


def test_a_duration_is_trimmed_like_the_name() -> None:
    # 5 * 3600 + 30 * 60 = 19,800 seconds.
    for spaced in (" 5:30", "5:30 ", " 5:30 ", "\t5:30\n"):
        assert check(**sent(duration=spaced), today=TODAY).duration_s == 19_800, spaced
    # Spaces only are still not hours and minutes.
    for blank in (" ", "   "):
        assert refusal(duration=blank) == DURATION_NOT_WRITTEN


def test_the_duration_is_from_0_10_to_48_00() -> None:
    assert refusal(duration="0:09") == DURATION_OUT_OF_BOUNDS
    assert refusal(duration="0:00") == DURATION_OUT_OF_BOUNDS
    # 10 * 60 = 600 seconds.
    assert check(**sent(duration="0:10"), today=TODAY).duration_s == 600
    assert check(**sent(duration="0:11"), today=TODAY).duration_s == 660
    # 47 * 3600 + 59 * 60 = 172,740.
    assert check(**sent(duration="47:59"), today=TODAY).duration_s == 172_740
    # 48 * 3600 = 172,800.
    assert check(**sent(duration="48:00"), today=TODAY).duration_s == 172_800
    assert refusal(duration="48:01") == DURATION_OUT_OF_BOUNDS
    assert refusal(duration="99:59") == DURATION_OUT_OF_BOUNDS


@pytest.mark.parametrize(
    ("changed", "sentence"),
    [
        # Every field wrong at once: the name is said first.
        (
            {
                "name": " ",
                "day": TODAY - timedelta(days=1),
                "distance_km": None,
                "duration": None,
            },
            NEEDS_A_NAME,
        ),
        ({"name": "a" * 81, "day": TODAY - timedelta(days=1)}, NAME_TOO_LONG),
        ({"day": TODAY - timedelta(days=1), "distance_km": None, "duration": None}, DAY_HAS_PASSED),
        ({"day": date(2028, 12, 1), "distance_km": None, "duration": None}, TOO_FAR_AHEAD),
        ({"day": date(2028, 12, 1), "distance_km": 0.5}, TOO_FAR_AHEAD),
        ({"distance_km": 0.5, "duration": "abc"}, DISTANCE_OUT_OF_BOUNDS),
        ({"distance_km": 2000.0, "duration": "0:05"}, DISTANCE_OUT_OF_BOUNDS),
        ({"distance_km": None, "duration": "5:60"}, DURATION_NOT_WRITTEN),
        ({"distance_km": 50.0, "duration": "49:00"}, DURATION_OUT_OF_BOUNDS),
    ],
)
def test_the_first_fault_in_order_is_the_one_said(changed: dict[str, Any], sentence: str) -> None:
    assert refusal(**changed) == sentence


def test_the_sentences_are_in_the_sheets_order_and_hold_no_full_stop() -> None:
    sentences = [
        NEEDS_A_NAME,
        NAME_TOO_LONG,
        DAY_HAS_PASSED,
        TOO_FAR_AHEAD,
        NEEDS_A_SIZE,
        DISTANCE_OUT_OF_BOUNDS,
        DURATION_NOT_WRITTEN,
        DURATION_OUT_OF_BOUNDS,
    ]

    assert sentences == [
        "An event needs a name",
        "An event's name can have at most 80 characters",
        "An event cannot be on a day that has passed",
        "An event can be at most two years ahead",
        "An event needs a distance or a duration",
        "The distance has to be between 1 and 1,000 km",
        "A duration is written as hours and minutes, like 5:30",
        "The duration has to be between 0:10 and 48:00",
    ]


# --- units ------------------------------------------------------------------------------------


def test_kilometres_become_whole_metres() -> None:
    assert metres(42.195) == 42_195
    assert metres(1.0) == 1_000
    assert metres(100.0) == 100_000
    # 21.0975 * 1000 = 21,097.5, halfway: Python's round takes the even
    # neighbour, 21,098. Half a metre either way changes no plan.
    assert metres(21.0975) == 21_098
    assert metres(1.0004) == 1_000
    assert metres(1.0006) == 1_001


def test_a_duration_text_becomes_seconds() -> None:
    assert seconds("5:30") == 19_800
    assert seconds("12:00") == 43_200
    assert seconds("0:45") == 2_700
    assert seconds("05:30") == 19_800
    assert seconds("5:60") is None
    assert seconds("abc") is None


def test_seconds_become_hours_and_two_digits_of_minutes() -> None:
    assert duration_text(19_800) == "5:30"
    assert duration_text(43_200) == "12:00"
    assert duration_text(2_700) == "0:45"
    assert duration_text(600) == "0:10"
    assert duration_text(172_800) == "48:00"
    # Back and forth gives the same.
    for text in ("0:10", "1:05", "5:30", "12:00", "47:59", "48:00"):
        stored = seconds(text)
        assert stored is not None
        assert duration_text(stored) == text
