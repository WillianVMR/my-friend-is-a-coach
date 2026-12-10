"""The rules of the athlete's goal: an event's state, what may be sent, the units (spec 3).

Pure functions; every name, day and number here is made up.
"""

import math
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from app.athlete.goals import (
    DAY_HAS_PASSED,
    DISTANCE_OUT_OF_BOUNDS,
    DURATION_NOT_WRITTEN,
    DURATION_OUT_OF_BOUNDS,
    FORMATS,
    LIGHT_DAYS_OUT_OF_BOUNDS,
    NAME_TOO_LONG,
    NEEDS_A_FORMAT,
    NEEDS_A_NAME,
    NEEDS_A_SIZE,
    NEEDS_EACH_LEG,
    RIDE_OUT_OF_BOUNDS,
    RUN_OUT_OF_BOUNDS,
    SPORTS,
    SWIM_DISTANCE_OUT_OF_BOUNDS,
    SWIM_OUT_OF_BOUNDS,
    TOO_FAR_AHEAD,
    Checked,
    Legs,
    LegsSent,
    Refused,
    StoredEvent,
    all_in_force,
    can_take_back,
    check,
    duration_text,
    in_force,
    last_day,
    light_days_of,
    metres,
    seconds,
    state_of,
)
from app.athlete.thresholds import today_of
from app.db.models import Athlete, Goal

TODAY = date(2026, 12, 1)


def sent(**changed: Any) -> dict[str, Any]:
    """A cycling event that passes every check, with `changed` in its place."""
    said: dict[str, Any] = {
        "name": "Made-up Gran Fondo",
        "day": date(2027, 5, 16),
        "discipline": "cycling",
        "event_format": None,
        "legs": None,
        "distance_km": 120.0,
        "duration": None,
        "priority": "A",
        "light_days": None,
    }
    said.update(changed)
    return said


def refusal(**changed: Any) -> str:
    with pytest.raises(Refused) as refused:
        check(**sent(**changed), today=TODAY)
    return refused.value.sentence


def an_event(day: date, status: str = "active") -> StoredEvent:
    return StoredEvent(status=status, event_date=day)


def a_marker_goal(day: date, status: str = "active") -> StoredEvent:
    return StoredEvent(status=status, event_date=day, type="marker")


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


def test_no_goal_is_in_force_among_none() -> None:
    assert all_in_force([], TODAY) == []


def test_every_goal_in_force_is_said_earliest_day_first() -> None:
    past = an_event(date(2026, 11, 30))
    aside = an_event(date(2027, 3, 1), "set_aside")
    may = an_event(date(2027, 5, 16))
    february = a_marker_goal(date(2027, 2, 28))
    today = an_event(TODAY)

    # Given latest day first, as the stored read gives them; the past and the
    # set-aside ones are left out, and 1 December comes before 28 February
    # before 16 May.
    assert all_in_force([may, aside, february, past, today], TODAY) == [today, february, may]
    # The day after 1 December the event of that day is past.
    assert all_in_force([may, february, today], date(2026, 12, 2)) == [february, may]


def test_goals_of_one_day_come_out_in_the_reverse_of_the_order_given() -> None:
    # The stored read gives one day's goals latest created first; reversed,
    # they come out earliest created first.
    newest, middle, oldest = (
        an_event(date(2027, 5, 16)),
        a_marker_goal(date(2027, 5, 16)),
        a_marker_goal(date(2027, 5, 16)),
    )
    later = an_event(date(2027, 6, 1))

    found = all_in_force([later, newest, middle, oldest], TODAY)
    assert [id(one) for one in found] == [id(oldest), id(middle), id(newest), id(later)]
    found = all_in_force([oldest, middle, newest, later], TODAY)
    assert [id(one) for one in found] == [id(newest), id(middle), id(oldest), id(later)]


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


def test_a_set_aside_event_cannot_be_taken_back_while_another_event_in_force_is_on_its_day() -> (
    None
):
    aside = an_event(date(2027, 3, 1), "set_aside")
    same_day = an_event(date(2027, 3, 1))

    assert not can_take_back(aside, [aside, same_day], TODAY)
    # One set aside on that day is in nobody's way.
    assert can_take_back(aside, [aside, an_event(date(2027, 3, 1), "set_aside")], TODAY)
    # A past one is in nobody's way: a day that has passed cannot be sent, so
    # no event in force and no set-aside event taken back is ever on it.
    assert can_take_back(aside, [aside, an_event(date(2026, 11, 1))], TODAY)


def test_a_set_aside_event_is_taken_back_beside_goals_in_force_on_other_days() -> None:
    # Step 17 of stage 3: several goals may be in force.
    aside = an_event(date(2027, 3, 1), "set_aside")
    others = [an_event(date(2027, 5, 16)), a_marker_goal(date(2027, 2, 28))]

    assert can_take_back(aside, [aside, *others], TODAY)


def test_a_marker_goal_holds_no_day_and_is_held_by_none() -> None:
    aside_event = an_event(date(2027, 3, 1), "set_aside")
    aside_marker = a_marker_goal(date(2027, 3, 1), "set_aside")
    marker = a_marker_goal(date(2027, 3, 1))
    event = an_event(date(2027, 3, 1))

    # A marker goal in force on the event's day is not in its way.
    assert can_take_back(aside_event, [aside_event, marker], TODAY)
    # A set-aside marker goal comes back beside an event or a marker goal of its day.
    assert can_take_back(aside_marker, [aside_marker, event, marker], TODAY)
    # And while its day is to come only.
    assert not can_take_back(aside_marker, [aside_marker], date(2027, 3, 2))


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
        discipline="cycling",
        sports=("bike",),
        format=None,
        legs=None,
        distance_m=120_000,
        # 5 * 3600 + 30 * 60 = 19,800.
        duration_s=19_800,
        priority="A",
        light_days=None,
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
        (
            {"distance_km": 50.0, "duration": "49:00", "priority": "B", "light_days": 6},
            DURATION_OUT_OF_BOUNDS,
        ),
        ({"priority": "B", "light_days": 6}, LIGHT_DAYS_OUT_OF_BOUNDS),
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
        NEEDS_A_FORMAT,
        NEEDS_EACH_LEG,
        SWIM_OUT_OF_BOUNDS,
        RIDE_OUT_OF_BOUNDS,
        RUN_OUT_OF_BOUNDS,
        NEEDS_A_SIZE,
        SWIM_DISTANCE_OUT_OF_BOUNDS,
        DISTANCE_OUT_OF_BOUNDS,
        DURATION_NOT_WRITTEN,
        DURATION_OUT_OF_BOUNDS,
        LIGHT_DAYS_OUT_OF_BOUNDS,
    ]

    assert sentences == [
        "An event needs a name",
        "An event's name can have at most 80 characters",
        "An event cannot be on a day that has passed",
        "An event can be at most two years ahead",
        "A triathlon needs a format",
        "A custom triathlon needs the distance of each leg",
        "The swim has to be between 0.1 and 100 km",
        "The ride has to be between 1 and 1,000 km",
        "The run has to be between 1 and 1,000 km",
        "An event needs a distance or a duration",
        "The distance of a swim has to be between 0.1 and 100 km",
        "The distance has to be between 1 and 1,000 km",
        "A duration is written as hours and minutes, like 5:30",
        "The duration has to be between 0:10 and 48:00",
        "A B event has 3, 4 or 5 lighter days before it",
    ]


# --- every discipline -------------------------------------------------------------------------


def triathlon(**changed: Any) -> dict[str, Any]:
    """An Olympic triathlon that passes every check, with `changed` in its place."""
    said = sent(
        name="Made-up Lake Triathlon",
        discipline="triathlon",
        event_format="olympic",
        legs=None,
        distance_km=None,
        duration=None,
    )
    said.update(changed)
    return said


def custom(swim_km: float | None, bike_km: float | None, run_km: float | None) -> LegsSent:
    return LegsSent(swim_km=swim_km, bike_km=bike_km, run_km=run_km)


def tri_refusal(**changed: Any) -> str:
    with pytest.raises(Refused) as refused:
        check(**triathlon(**changed), today=TODAY)
    return refused.value.sentence


def test_the_server_sets_the_sports_of_each_discipline_in_the_order_bike_run_swim() -> None:
    assert SPORTS == {
        "cycling": ("bike",),
        "running": ("run",),
        "swimming": ("swim",),
        "triathlon": ("bike", "run", "swim"),
    }
    for discipline, sports in (
        ("cycling", ("bike",)),
        ("running", ("run",)),
        ("swimming", ("swim",)),
    ):
        checked = check(**sent(discipline=discipline, distance_km=10.0), today=TODAY)
        assert (checked.discipline, checked.sports) == (discipline, sports)
    assert check(**triathlon(), today=TODAY).sports == ("bike", "run", "swim")


def test_the_named_formats_have_the_standard_legs_in_whole_metres() -> None:
    assert {
        "sprint": Legs(swim_m=750, bike_m=20_000, run_m=5_000),
        "olympic": Legs(swim_m=1_500, bike_m=40_000, run_m=10_000),
        "half": Legs(swim_m=1_900, bike_m=90_000, run_m=21_100),
        "full": Legs(swim_m=3_800, bike_m=180_000, run_m=42_200),
    } == FORMATS
    assert list(FORMATS) == ["sprint", "olympic", "half", "full"]


@pytest.mark.parametrize(
    ("event_format", "legs", "distance_m"),
    [
        # 750 + 20,000 + 5,000 = 25,750.
        ("sprint", Legs(750, 20_000, 5_000), 25_750),
        # 1,500 + 40,000 + 10,000 = 51,500.
        ("olympic", Legs(1_500, 40_000, 10_000), 51_500),
        # 1,900 + 90,000 + 21,100 = 113,000.
        ("half", Legs(1_900, 90_000, 21_100), 113_000),
        # 3,800 + 180,000 + 42,200 = 226,000.
        ("full", Legs(3_800, 180_000, 42_200), 226_000),
    ],
)
def test_a_named_triathlon_keeps_its_formats_legs_and_their_sum(
    event_format: str, legs: Legs, distance_m: int
) -> None:
    checked = check(**triathlon(event_format=event_format), today=TODAY)

    assert (checked.format, checked.legs, checked.distance_m) == (event_format, legs, distance_m)
    # No duration is needed: the legs are its size.
    assert checked.duration_s is None


def test_a_named_triathlon_reads_neither_the_legs_nor_the_distance_sent() -> None:
    checked = check(**triathlon(legs=custom(2.0, 50.0, 12.0), distance_km=5000.0), today=TODAY)

    assert (checked.legs, checked.distance_m) == (Legs(1_500, 40_000, 10_000), 51_500)
    # Legs out of every bound are not read either.
    assert check(**triathlon(legs=custom(-1.0, math.nan, None)), today=TODAY).distance_m == 51_500


def test_a_custom_triathlon_keeps_the_legs_sent_in_whole_metres_and_their_sum() -> None:
    checked = check(
        **triathlon(event_format="custom", legs=custom(1.2, 56.5, 13.05), distance_km=math.nan),
        today=TODAY,
    )

    # 1,200 + 56,500 + 13,050 = 70,750; the distance sent, not even a number, is not read.
    assert (checked.format, checked.legs, checked.distance_m) == (
        "custom",
        Legs(swim_m=1_200, bike_m=56_500, run_m=13_050),
        70_750,
    )


def test_a_triathlon_keeps_a_duration_when_one_is_sent() -> None:
    # 2 * 3600 + 45 * 60 = 9,900.
    assert check(**triathlon(duration="2:45"), today=TODAY).duration_s == 9_900


def test_a_single_sport_event_reads_neither_a_format_nor_legs() -> None:
    for discipline in ("cycling", "running", "swimming"):
        checked = check(
            **sent(
                discipline=discipline,
                event_format="olympic",
                legs=custom(1.5, 40.0, 10.0),
                distance_km=10.0,
            ),
            today=TODAY,
        )
        assert (checked.format, checked.legs, checked.distance_m) == (None, None, 10_000)


def test_a_triathlon_needs_a_format() -> None:
    assert tri_refusal(event_format=None) == NEEDS_A_FORMAT
    # Legs alone are no format.
    assert tri_refusal(event_format=None, legs=custom(1.5, 40.0, 10.0)) == NEEDS_A_FORMAT


def test_a_custom_triathlon_needs_each_leg() -> None:
    for legs in (
        None,
        custom(None, 40.0, 10.0),
        custom(1.5, None, 10.0),
        custom(1.5, 40.0, None),
        custom(None, None, None),
    ):
        assert tri_refusal(event_format="custom", legs=legs) == NEEDS_EACH_LEG, legs


def test_a_custom_swim_leg_is_from_0_1_to_100_km_as_sent() -> None:
    def swim(km: float) -> str | int:
        try:
            checked = check(
                **triathlon(event_format="custom", legs=custom(km, 40.0, 10.0)), today=TODAY
            )
        except Refused as refused:
            return refused.sentence
        assert checked.legs is not None
        return checked.legs.swim_m

    assert swim(0.0999) == SWIM_OUT_OF_BOUNDS
    # 0.09996 km would round to 100 m, but the bound is held to what was sent.
    assert swim(0.09996) == SWIM_OUT_OF_BOUNDS
    assert swim(0.0) == SWIM_OUT_OF_BOUNDS
    assert swim(0.1) == 100
    assert swim(100.0) == 100_000
    assert swim(100.001) == SWIM_OUT_OF_BOUNDS
    for wrong in (math.nan, math.inf, -math.inf):
        assert swim(wrong) == SWIM_OUT_OF_BOUNDS


def test_a_custom_ride_and_run_leg_are_from_1_to_1000_km_as_sent() -> None:
    def legs(bike_km: float, run_km: float) -> str | Legs | None:
        try:
            checked = check(
                **triathlon(event_format="custom", legs=custom(1.5, bike_km, run_km)), today=TODAY
            )
        except Refused as refused:
            return refused.sentence
        return checked.legs

    assert legs(0.9996, 10.0) == RIDE_OUT_OF_BOUNDS
    assert legs(1000.001, 10.0) == RIDE_OUT_OF_BOUNDS
    assert legs(40.0, 0.9996) == RUN_OUT_OF_BOUNDS
    assert legs(40.0, 1000.001) == RUN_OUT_OF_BOUNDS
    assert legs(1.0, 1.0) == Legs(1_500, 1_000, 1_000)
    assert legs(1000.0, 1000.0) == Legs(1_500, 1_000_000, 1_000_000)
    for wrong in (math.nan, math.inf, -math.inf):
        assert legs(wrong, 10.0) == RIDE_OUT_OF_BOUNDS
        assert legs(40.0, wrong) == RUN_OUT_OF_BOUNDS


def test_a_swimming_events_distance_is_from_0_1_to_100_km_as_sent() -> None:
    def swim(**changed: Any) -> str:
        return refusal(discipline="swimming", **changed)

    assert swim(distance_km=0.0999) == SWIM_DISTANCE_OUT_OF_BOUNDS
    assert swim(distance_km=0.09996) == SWIM_DISTANCE_OUT_OF_BOUNDS
    assert swim(distance_km=100.001) == SWIM_DISTANCE_OUT_OF_BOUNDS
    for wrong in (math.nan, math.inf, -math.inf):
        assert swim(distance_km=wrong) == SWIM_DISTANCE_OUT_OF_BOUNDS
    for km, stored in ((0.1, 100), (0.75, 750), (3.8, 3_800), (100.0, 100_000)):
        checked = check(**sent(discipline="swimming", distance_km=km), today=TODAY)
        assert checked.distance_m == stored, km
    # A duration alone will do, as for any single sport.
    assert (
        check(
            **sent(discipline="swimming", distance_km=None, duration="1:00"), today=TODAY
        ).duration_s
        == 3_600
    )
    assert swim(distance_km=None, duration=None) == NEEDS_A_SIZE


def test_a_running_events_distance_is_from_1_to_1000_km_as_cyclings() -> None:
    assert refusal(discipline="running", distance_km=0.9996) == DISTANCE_OUT_OF_BOUNDS
    assert refusal(discipline="running", distance_km=1000.001) == DISTANCE_OUT_OF_BOUNDS
    assert refusal(discipline="running", distance_km=math.nan) == DISTANCE_OUT_OF_BOUNDS
    # A swim's half kilometre is too short a run.
    assert refusal(discipline="running", distance_km=0.5) == DISTANCE_OUT_OF_BOUNDS
    assert check(**sent(discipline="running", distance_km=42.195), today=TODAY).distance_m == (
        42_195
    )
    assert refusal(discipline="running", distance_km=None, duration=None) == NEEDS_A_SIZE


# Each pair of neighbouring faults, in the order of spec 3.2, sent together: the
# earlier one is said. A pair of faults of one field (a name empty and too long, a
# duration not written and out of bounds) or that rule each other out (no format and
# a custom leg missing; no size and a distance out of bounds; no size and a duration
# not written) cannot be sent together and is left out.
PAST = TODAY - timedelta(days=1)
FAR = date(2028, 12, 1)


@pytest.mark.parametrize(
    ("body", "sentence"),
    [
        # The name, then the day.
        (sent(name=" ", day=PAST), NEEDS_A_NAME),
        (sent(name="a" * 81, day=PAST), NAME_TOO_LONG),
        # The day passed, then too far: one day cannot be both, so the day passed with
        # the fault after too far, and too far with it.
        (sent(day=PAST, distance_km=None, duration=None), DAY_HAS_PASSED),
        # Too far, then a triathlon's format or another discipline's size.
        (triathlon(day=FAR, event_format=None), TOO_FAR_AHEAD),
        (sent(day=FAR, distance_km=None, duration=None), TOO_FAR_AHEAD),
        # A triathlon's: a leg missing, then the swim, the ride, the run, the duration.
        (triathlon(event_format="custom", legs=custom(0.01, None, 10.0)), NEEDS_EACH_LEG),
        (triathlon(event_format="custom", legs=custom(0.01, 0.5, 10.0)), SWIM_OUT_OF_BOUNDS),
        (triathlon(event_format="custom", legs=custom(1.5, 0.5, 0.5)), RIDE_OUT_OF_BOUNDS),
        (
            triathlon(event_format="custom", legs=custom(1.5, 40.0, 0.5), duration="abc"),
            RUN_OUT_OF_BOUNDS,
        ),
        # No format, then the duration (a named format has no leg to be at fault).
        (triathlon(event_format=None, duration="abc"), NEEDS_A_FORMAT),
        # Another discipline's: the distance, then the duration.
        (
            sent(discipline="swimming", distance_km=150.0, duration="abc"),
            SWIM_DISTANCE_OUT_OF_BOUNDS,
        ),
        (sent(discipline="running", distance_km=0.5, duration="abc"), DISTANCE_OUT_OF_BOUNDS),
        (sent(distance_km=0.5, duration="abc"), DISTANCE_OUT_OF_BOUNDS),
        (sent(distance_km=None, duration="5:60"), DURATION_NOT_WRITTEN),
        # The duration, then a B event's lighter days, the last of all.
        (triathlon(duration="49:00", priority="B", light_days=2), DURATION_OUT_OF_BOUNDS),
        (sent(priority="B", light_days=2), LIGHT_DAYS_OUT_OF_BOUNDS),
    ],
)
def test_of_two_neighbouring_faults_the_earlier_is_said(
    body: dict[str, Any], sentence: str
) -> None:
    with pytest.raises(Refused) as refused:
        check(**body, today=TODAY)

    assert refused.value.sentence == sentence


# --- a B event's lighter days ----------------------------------------------------------------


@pytest.mark.parametrize("light_days", [3, 4, 5])
def test_a_b_event_keeps_3_4_or_5_lighter_days(light_days: int) -> None:
    assert check(**sent(priority="B", light_days=light_days), today=TODAY).light_days == light_days


def test_a_b_event_with_none_said_has_3_lighter_days() -> None:
    assert check(**sent(priority="B", light_days=None), today=TODAY).light_days == 3
    assert check(**triathlon(priority="B"), today=TODAY).light_days == 3


@pytest.mark.parametrize("light_days", [-1, 0, 1, 2, 6, 7, 100, True, False])
def test_a_b_event_refuses_any_other_number_of_lighter_days(light_days: int) -> None:
    assert refusal(priority="B", light_days=light_days) == LIGHT_DAYS_OUT_OF_BOUNDS


@pytest.mark.parametrize("priority", ["A", "C"])
@pytest.mark.parametrize("light_days", [None, 3, 5, 0, 6, -1, True])
def test_an_a_or_a_c_event_reads_no_lighter_days(priority: str, light_days: int | None) -> None:
    checked = check(**sent(priority=priority, light_days=light_days), today=TODAY)

    assert checked.light_days is None


@pytest.mark.parametrize(
    ("priority", "stored", "light_days"),
    [
        ("B", 3, 3),
        ("B", 4, 4),
        ("B", 5, 5),
        # A B event stored before the lighter days were kept: the default.
        ("B", None, 3),
        ("A", None, 0),
        ("C", None, 0),
        # The table holds none on an A or a C event; were one there, it is not read.
        ("A", 4, 0),
        ("C", 5, 0),
        # A base or a marker has no priority.
        (None, None, 0),
    ],
)
def test_light_days_of_says_how_many_lighter_days_an_event_has(
    priority: str | None, stored: int | None, light_days: int
) -> None:
    assert light_days_of(Goal(priority=priority, light_days=stored)) == light_days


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
