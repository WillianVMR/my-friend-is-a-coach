"""The rules of the athlete's preferences for planning (spec 3). Pure functions; days made up."""

import pytest

from app.athlete.inputs import Refused
from app.athlete.preferences import SAME_DAY, check


def test_the_sentence_is_the_agreed_one() -> None:
    assert SAME_DAY == "The long ride and the rest day cannot be the same day"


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
