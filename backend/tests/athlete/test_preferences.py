"""The rules of the athlete's preferences for planning (spec 3). Pure functions; days made up."""

import pytest

from app.athlete.availability import Weekday
from app.athlete.inputs import PLANNING_DEFAULTS, Refused
from app.athlete.preferences import (
    DEFAULTS,
    LONG_RUN_AFTER_LONG_RIDE,
    LONG_RUN_ON_LONG_RIDE_DAY,
    LONG_RUN_ON_REST_DAY,
    SAME_DAY,
    Preferences,
    check,
)


def test_the_sentences_are_the_agreed_ones() -> None:
    assert SAME_DAY == "The long ride and the rest day cannot be the same day"
    assert LONG_RUN_ON_REST_DAY == "The long run and the rest day cannot be the same day"
    assert LONG_RUN_ON_LONG_RIDE_DAY == "The long run and the long ride cannot be the same day"
    assert LONG_RUN_AFTER_LONG_RIDE == "The long run cannot be the day after the long ride"


def test_the_defaults_have_no_day_and_easy_rides_on_the_trainer() -> None:
    assert (
        Preferences(long_ride_day=None, rest_day=None, easy_rides="trainer", long_run_day=None)
        == DEFAULTS
    )
    assert PLANNING_DEFAULTS["long_run_day"] is None
    # Said without one, there is no long-run day.
    assert (
        Preferences(long_ride_day="sat", rest_day=None, easy_rides="trainer").long_run_day is None
    )


def test_the_long_ride_and_the_rest_day_are_different_days() -> None:
    with pytest.raises(Refused) as refused:
        check(long_ride_day="sat", rest_day="sat")

    assert refused.value.sentence == SAME_DAY


def test_different_days_or_none_said_pass() -> None:
    check(long_ride_day="sat", rest_day="mon")
    check(long_ride_day="sat", rest_day=None)
    check(long_ride_day=None, rest_day="mon")
    # No preference for either is not the same day.
    check(long_ride_day=None, rest_day=None)


@pytest.mark.parametrize(
    ("long_ride_day", "rest_day", "long_run_day"),
    [
        ("sat", "mon", "thu"),
        # Two days after the long ride, and the day before it.
        ("sat", "mon", "tue"),
        ("sat", "mon", "fri"),
        ("sat", None, "wed"),
        (None, "mon", "sun"),
        (None, None, "mon"),
        ("sat", "mon", None),
    ],
)
def test_a_long_run_on_a_day_that_goes_with_the_others_passes(
    long_ride_day: Weekday | None, rest_day: Weekday | None, long_run_day: Weekday | None
) -> None:
    check(long_ride_day=long_ride_day, rest_day=rest_day, long_run_day=long_run_day)


def test_the_long_run_and_the_rest_day_are_different_days() -> None:
    with pytest.raises(Refused) as refused:
        check(long_ride_day="sat", rest_day="wed", long_run_day="wed")

    assert refused.value.sentence == LONG_RUN_ON_REST_DAY


def test_the_long_run_and_the_long_ride_are_different_days() -> None:
    with pytest.raises(Refused) as refused:
        check(long_ride_day="sat", rest_day="mon", long_run_day="sat")

    assert refused.value.sentence == LONG_RUN_ON_LONG_RIDE_DAY


@pytest.mark.parametrize(
    ("long_ride_day", "long_run_day"),
    [("sat", "sun"), ("wed", "thu"), ("sun", "mon")],
)
def test_the_long_run_is_not_the_day_after_the_long_ride(
    long_ride_day: Weekday, long_run_day: Weekday
) -> None:
    # Sunday's day after is Monday.
    with pytest.raises(Refused) as refused:
        check(long_ride_day=long_ride_day, rest_day=None, long_run_day=long_run_day)

    assert refused.value.sentence == LONG_RUN_AFTER_LONG_RIDE


@pytest.mark.parametrize(
    ("long_ride_day", "rest_day", "long_run_day", "sentence"),
    [
        # Every rule broken at once: the long ride's and the rest day's first.
        ("sat", "sat", "sat", SAME_DAY),
        ("sat", "sat", "sun", SAME_DAY),
        # On the rest day and the day after the long ride: the rest day's first.
        ("sat", "sun", "sun", LONG_RUN_ON_REST_DAY),
        # On the long ride's day, which is no rest day.
        ("sat", "mon", "sat", LONG_RUN_ON_LONG_RIDE_DAY),
        ("sat", "mon", "sun", LONG_RUN_AFTER_LONG_RIDE),
    ],
)
def test_the_refusals_come_in_their_order(
    long_ride_day: Weekday, rest_day: Weekday, long_run_day: Weekday, sentence: str
) -> None:
    with pytest.raises(Refused) as refused:
        check(long_ride_day=long_ride_day, rest_day=rest_day, long_run_day=long_run_day)

    assert refused.value.sentence == sentence
