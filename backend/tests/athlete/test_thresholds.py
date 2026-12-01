"""Which threshold holds on a day, and what may be confirmed (spec 3.1 and 6).

Pure functions; every value here is made up.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from app.athlete.thresholds import (
    BOUNDS,
    Confirmed,
    Kind,
    Refused,
    check,
    held_at_intervals,
    in_force,
    timeline,
)
from app.ingestion.schemas import SportSettings

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)
TODAY = date(2026, 12, 1)


def a_value(value: float, valid_from: str, *, later_by: int = 0) -> Confirmed:
    return Confirmed(
        value=value,
        valid_from=date.fromisoformat(valid_from),
        source="manual",
        confirmed_at=NOW + timedelta(minutes=later_by),
    )


# --- which value holds ------------------------------------------------------------------------


def test_nothing_holds_before_anything_was_confirmed() -> None:
    assert in_force([], TODAY) is None
    assert timeline([]) == []


def test_a_value_holds_from_its_day_on_and_not_before() -> None:
    value = a_value(250, "2026-11-10")

    assert in_force([value], date(2026, 11, 9)) is None
    assert in_force([value], date(2026, 11, 10)) == value
    assert in_force([value], TODAY) == value


def test_the_value_with_the_latest_day_not_after_the_day_asked_holds() -> None:
    autumn, winter = a_value(240, "2026-09-01"), a_value(250, "2026-11-10")

    assert in_force([autumn, winter], date(2026, 10, 15)) == autumn
    assert in_force([autumn, winter], date(2026, 11, 10)) == winter


def test_a_value_confirmed_later_for_an_earlier_day_does_not_reach_past_the_next_one() -> None:
    # Confirmed in this order: today's first, then one for the months before it.
    winter, autumn = a_value(250, "2026-11-10"), a_value(240, "2026-09-01", later_by=5)

    assert in_force([winter, autumn], date(2026, 10, 15)) == autumn
    assert in_force([winter, autumn], TODAY) == winter


def test_of_two_values_for_the_same_day_the_one_confirmed_last_holds() -> None:
    typed, corrected = a_value(250, "2026-11-10"), a_value(255, "2026-11-10", later_by=5)

    assert in_force([typed, corrected], TODAY) == corrected


def test_two_values_confirmed_at_the_same_moment_are_told_apart_by_their_order() -> None:
    # The rows come in the order they were confirmed, which is all there is to go by.
    first, second = a_value(250, "2026-11-10"), a_value(255, "2026-11-10")

    assert in_force([first, second], TODAY) == second


def test_the_timeline_is_every_value_that_holds_on_some_day_newest_first() -> None:
    autumn = a_value(240, "2026-09-01")
    typed = a_value(250, "2026-11-10", later_by=1)
    corrected = a_value(255, "2026-11-10", later_by=2)

    # The value that was corrected never holds, so it is not on the timeline.
    assert timeline([autumn, typed, corrected]) == [corrected, autumn]


# --- what may be confirmed --------------------------------------------------------------------


def refusal(kind: Kind, value: float, **given: Any) -> str | None:
    given.setdefault("valid_from", TODAY)
    given.setdefault("today", TODAY)
    try:
        check(kind, value, **given)
    except Refused as refused:
        return refused.sentence
    return None


@pytest.mark.parametrize(
    ("kind", "sentence"),
    [
        ("ftp", "An FTP is between 50 and 600 watts"),
        ("lthr", "An LTHR is between 80 and 220 beats per minute"),
        ("max_hr", "A maximum heart rate is between 100 and 240 beats per minute"),
    ],
)
def test_a_value_outside_what_its_kind_can_be_is_refused(kind: Kind, sentence: str) -> None:
    bounds = BOUNDS[kind]

    assert refusal(kind, bounds.lowest) is None
    assert refusal(kind, bounds.highest) is None
    assert refusal(kind, bounds.lowest - 1) == sentence
    assert refusal(kind, bounds.highest + 1) == sentence


@pytest.mark.parametrize(
    ("kind", "sentence"),
    [
        ("ftp", "An FTP is a whole number of watts"),
        ("lthr", "An LTHR is a whole number of beats per minute"),
        ("max_hr", "A maximum heart rate is a whole number of beats per minute"),
    ],
)
def test_a_value_that_is_not_a_whole_number_is_refused(kind: Kind, sentence: str) -> None:
    assert refusal(kind, 150.5) == sentence
    assert refusal(kind, 150.0) is None


def test_a_value_cannot_hold_from_a_day_that_is_still_to_come() -> None:
    tomorrow = TODAY + timedelta(days=1)

    assert refusal("ftp", 250, valid_from=TODAY) is None
    assert refusal("ftp", 250, valid_from=date(2025, 1, 1)) is None
    assert (
        refusal("ftp", 250, valid_from=tomorrow)
        == "A threshold cannot hold from a day that is still to come"
    )


def test_an_lthr_has_to_be_below_the_maximum_heart_rate_of_that_day() -> None:
    sentence = "The LTHR has to be below the maximum heart rate that holds on that day"

    assert refusal("lthr", 165, max_hr=188) is None
    assert refusal("lthr", 188, max_hr=188) == sentence
    assert refusal("lthr", 190, max_hr=188) == sentence
    # With no maximum confirmed there is nothing to hold it against.
    assert refusal("lthr", 190) is None


def test_a_maximum_heart_rate_has_to_be_above_the_lthr_of_that_day() -> None:
    sentence = "The maximum heart rate has to be above the LTHR that holds on that day"

    assert refusal("max_hr", 188, lthr=165) is None
    assert refusal("max_hr", 165, lthr=165) == sentence
    assert refusal("max_hr", 160, lthr=165) == sentence
    assert refusal("max_hr", 160) is None


def test_an_ftp_is_not_held_against_the_heart_rates() -> None:
    assert refusal("ftp", 150, lthr=165, max_hr=188) is None


# --- what Intervals.icu holds -----------------------------------------------------------------


def settings(**values: Any) -> SportSettings:
    values.setdefault("types", ["Ride", "VirtualRide"])
    return SportSettings.model_validate(values)


def test_the_bikes_thresholds_are_read_from_the_settings_for_rides() -> None:
    held = held_at_intervals(
        [
            settings(types=["Run"], ftp=None, lthr=172, max_hr=192),
            settings(ftp=250, lthr=165, max_hr=188),
        ]
    )

    assert held.values == {"ftp": 250, "lthr": 165, "max_hr": 188}
    assert held.indoor_ftp is False


def test_the_ftp_for_the_trainer_is_taken_where_intervals_icu_keeps_one() -> None:
    # Power is only prescribed on the trainer (decision D3).
    held = held_at_intervals([settings(ftp=250, indoor_ftp=245)])

    assert held.values == {"ftp": 245}
    assert held.indoor_ftp is True


@pytest.mark.parametrize("unset", [None, 0])
def test_what_intervals_icu_does_not_hold_is_left_out(unset: int | None) -> None:
    held = held_at_intervals([settings(ftp=250, indoor_ftp=unset, lthr=unset, max_hr=unset)])

    assert held.values == {"ftp": 250}
    assert held.indoor_ftp is False


def test_an_account_with_no_settings_for_rides_holds_nothing() -> None:
    held = held_at_intervals([settings(types=["Run"], lthr=172), settings(types=["Swim"])])

    assert held.values == {}
    assert held.indoor_ftp is False


def test_of_several_settings_for_bikes_those_for_the_trainer_are_read() -> None:
    held = held_at_intervals(
        [
            settings(types=["MountainBikeRide"], ftp=230),
            settings(types=["Ride"], ftp=250),
            settings(types=["VirtualRide"], ftp=245),
        ]
    )

    assert held.values == {"ftp": 245}


def test_without_settings_for_the_trainer_those_for_the_road_are_read() -> None:
    held = held_at_intervals(
        [settings(types=["GravelRide"], ftp=230), settings(types=["Ride"], ftp=250)]
    )

    assert held.values == {"ftp": 250}
