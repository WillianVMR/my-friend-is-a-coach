"""The rules of the athlete's preferences for planning (spec 3). Pure functions; days made up."""

import pytest

from app.athlete.availability import Weekday
from app.athlete.bricks import BrickKind
from app.athlete.inputs import PLANNING_DEFAULTS, Refused
from app.athlete.preferences import (
    BRICK_ON_LONG_RIDE_DAY,
    BRICK_ON_LONG_RUN_DAY,
    BRICK_ON_REST_DAY,
    DEFAULTS,
    LONG_RUN_AFTER_LONG_RIDE,
    LONG_RUN_ON_LONG_RIDE_DAY,
    LONG_RUN_ON_REST_DAY,
    SAME_DAY,
    Preferences,
    check,
    in_weekday_order,
)


def test_the_sentences_are_the_agreed_ones() -> None:
    assert SAME_DAY == "The long ride and the rest day cannot be the same day"
    assert LONG_RUN_ON_REST_DAY == "The long run and the rest day cannot be the same day"
    assert LONG_RUN_ON_LONG_RIDE_DAY == "The long run and the long ride cannot be the same day"
    assert LONG_RUN_AFTER_LONG_RIDE == "The long run cannot be the day after the long ride"
    assert BRICK_ON_REST_DAY == "A brick cannot be on the rest day"
    assert BRICK_ON_LONG_RIDE_DAY == "A brick on the long ride's day must have a ride in it"
    assert BRICK_ON_LONG_RUN_DAY == "A brick on the long run's day must be a swim and then a run"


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
    # Nor any brick.
    assert DEFAULTS.bricks == ()
    assert PLANNING_DEFAULTS["bricks"] == {}
    assert Preferences(long_ride_day="sat", rest_day=None, easy_rides="trainer").bricks == ()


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


def test_bricks_are_put_in_weekday_order() -> None:
    assert in_weekday_order([("sun", "swim_run"), ("mon", "bike_run"), ("thu", "swim_bike")]) == (
        ("mon", "bike_run"),
        ("thu", "swim_bike"),
        ("sun", "swim_run"),
    )
    assert in_weekday_order([]) == ()


@pytest.mark.parametrize(
    ("long_ride_day", "rest_day", "long_run_day", "bricks"),
    [
        ("sat", "mon", "thu", [("sat", "bike_run")]),
        ("sat", "mon", "thu", [("sat", "swim_bike"), ("tue", "swim_bike_run")]),
        ("sat", "mon", "thu", [("thu", "swim_run")]),
        # Every kind on a day that is none of the three.
        (
            "sat",
            "mon",
            "thu",
            [("tue", "bike_run"), ("wed", "swim_bike"), ("fri", "swim_run")],
        ),
        ("sat", "mon", None, [("sun", "swim_bike_run")]),
        # Without any day said, a brick may be on any day; before there was a long
        # run's day, the brick rules ran all the same.
        (None, None, None, [(day, "swim_run") for day in ("mon", "tue", "wed", "sun")]),
        (None, "mon", None, [("tue", "bike_run")]),
        ("sat", "mon", "thu", []),
    ],
)
def test_bricks_on_days_that_go_with_the_others_pass(
    long_ride_day: Weekday | None,
    rest_day: Weekday | None,
    long_run_day: Weekday | None,
    bricks: list[tuple[Weekday, BrickKind]],
) -> None:
    check(
        long_ride_day=long_ride_day,
        rest_day=rest_day,
        long_run_day=long_run_day,
        bricks=bricks,
    )


@pytest.mark.parametrize("kind", ["bike_run", "swim_bike", "swim_run", "swim_bike_run"])
def test_a_brick_is_not_on_the_rest_day(kind: BrickKind) -> None:
    # Even with no long run's day said: the brick rules run after it.
    with pytest.raises(Refused) as refused:
        check(long_ride_day=None, rest_day="mon", bricks=[("mon", kind)])

    assert refused.value.sentence == BRICK_ON_REST_DAY


def test_a_brick_on_the_long_rides_day_has_a_ride() -> None:
    with pytest.raises(Refused) as refused:
        check(long_ride_day="sat", rest_day=None, bricks=[("sat", "swim_run")])

    assert refused.value.sentence == BRICK_ON_LONG_RIDE_DAY


@pytest.mark.parametrize("kind", ["bike_run", "swim_bike", "swim_bike_run"])
def test_a_brick_on_the_long_runs_day_is_a_swim_and_then_a_run(kind: BrickKind) -> None:
    with pytest.raises(Refused) as refused:
        check(long_ride_day=None, rest_day=None, long_run_day="thu", bricks=[("thu", kind)])

    assert refused.value.sentence == BRICK_ON_LONG_RUN_DAY


@pytest.mark.parametrize(
    ("long_ride_day", "rest_day", "long_run_day", "bricks", "sentence"),
    [
        # Every rule of the long run before any brick's.
        ("sat", "sat", None, [("sat", "swim_run")], SAME_DAY),
        ("sat", "mon", "mon", [("mon", "bike_run")], LONG_RUN_ON_REST_DAY),
        ("sat", "mon", "sat", [("sat", "swim_run")], LONG_RUN_ON_LONG_RIDE_DAY),
        ("sat", "mon", "sun", [("mon", "bike_run")], LONG_RUN_AFTER_LONG_RIDE),
        # Among the bricks, rule first, then weekday order: a brick on the rest day
        # comes before one on the long ride's day, whatever their days.
        (
            "sat",
            "sun",
            "thu",
            [("sat", "swim_run"), ("sun", "bike_run")],
            BRICK_ON_REST_DAY,
        ),
        (
            "sat",
            "mon",
            "thu",
            [("thu", "bike_run"), ("sat", "swim_run")],
            BRICK_ON_LONG_RIDE_DAY,
        ),
        # Sent in any order, the bricks are judged the same.
        (
            "sat",
            "mon",
            "thu",
            [("sat", "swim_run"), ("thu", "bike_run"), ("mon", "swim_bike")],
            BRICK_ON_REST_DAY,
        ),
    ],
)
def test_the_brick_refusals_come_after_the_others_in_their_order(
    long_ride_day: Weekday,
    rest_day: Weekday,
    long_run_day: Weekday | None,
    bricks: list[tuple[Weekday, BrickKind]],
    sentence: str,
) -> None:
    with pytest.raises(Refused) as refused:
        check(
            long_ride_day=long_ride_day,
            rest_day=rest_day,
            long_run_day=long_run_day,
            bricks=bricks,
        )

    assert refused.value.sentence == sentence
