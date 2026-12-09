"""The rules of the athlete's preferences for planning (spec 3). Pure functions; days made up."""

import math

import pytest

from app.athlete.availability import Sport, Weekday
from app.athlete.bricks import BrickKind
from app.athlete.inputs import PLANNING_DEFAULTS, Refused
from app.athlete.preferences import (
    BRICK_ON_LONG_RIDE_DAY,
    BRICK_ON_LONG_RUN_DAY,
    BRICK_ON_REST_DAY,
    DEFAULTS,
    DOUBLE_ON_BRICK_DAY,
    DOUBLE_ON_LONG_RIDE_DAY,
    DOUBLE_ON_LONG_RUN_DAY,
    DOUBLE_ON_REST_DAY,
    LONG_RUN_AFTER_LONG_RIDE,
    LONG_RUN_ON_LONG_RIDE_DAY,
    LONG_RUN_ON_REST_DAY,
    SAME_DAY,
    SPLIT_BELOW_THE_LEAST,
    SPLIT_NOT_THE_WHOLE,
    SPLIT_OFF_THE_STEPS,
    Preferences,
    check,
    doubles_in_order,
    in_sport_order,
    in_weekday_order,
)
from app.athlete.split import SENTENCES as SPLIT_SENTENCES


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


def test_the_split_sentences_are_the_rules_own() -> None:
    assert SPLIT_OFF_THE_STEPS == "A sport's share is not on the split's steps"
    assert SPLIT_BELOW_THE_LEAST == "A sport's share is below the least a sport keeps"
    assert SPLIT_NOT_THE_WHOLE == "The shares of the split do not add up to the whole week"
    assert SPLIT_OFF_THE_STEPS is SPLIT_SENTENCES["not_on_the_steps"]
    assert SPLIT_BELOW_THE_LEAST is SPLIT_SENTENCES["below_the_least"]
    assert SPLIT_NOT_THE_WHOLE is SPLIT_SENTENCES["not_the_whole"]


def test_there_is_no_split_by_default() -> None:
    assert DEFAULTS.split is None
    assert PLANNING_DEFAULTS["split"] is None
    assert Preferences(long_ride_day=None, rest_day=None, easy_rides="trainer").split is None


def test_a_split_is_put_in_sport_order() -> None:
    assert in_sport_order([("swim", 20), ("bike", 50), ("run", 30)]) == (
        ("bike", 50),
        ("run", 30),
        ("swim", 20),
    )
    assert in_sport_order([("swim", 40), ("run", 60)]) == (("run", 60), ("swim", 40))
    assert in_sport_order([]) == ()


@pytest.mark.parametrize(
    "split",
    [
        None,
        [("bike", 100)],
        [("bike", 50), ("run", 30), ("swim", 20)],
        [("run", 10), ("swim", 90)],
        # Any sport, whatever is practiced: the sports are not read.
        [("swim", 100)],
        [("bike", 45.0), ("run", 55.0)],
    ],
)
def test_a_split_on_the_steps_that_adds_up_passes(
    split: list[tuple[Sport, float]] | None,
) -> None:
    check(long_ride_day="sat", rest_day="mon", long_run_day="thu", split=split)


@pytest.mark.parametrize(
    ("split", "sentence"),
    [
        ([("bike", 52), ("run", 48)], SPLIT_OFF_THE_STEPS),
        ([("bike", 33.3), ("run", 33.3), ("swim", 33.4)], SPLIT_OFF_THE_STEPS),
        ([("bike", math.nan), ("run", 50)], SPLIT_OFF_THE_STEPS),
        ([("bike", math.inf), ("run", 50)], SPLIT_OFF_THE_STEPS),
        ([("bike", 95), ("run", 5)], SPLIT_BELOW_THE_LEAST),
        ([("bike", 90), ("run", 10), ("swim", 0)], SPLIT_BELOW_THE_LEAST),
        ([("bike", 50), ("run", 45)], SPLIT_NOT_THE_WHOLE),
        ([("bike", 60), ("run", 30), ("swim", 20)], SPLIT_NOT_THE_WHOLE),
        # An empty split is not no split: it adds up to nothing.
        ([], SPLIT_NOT_THE_WHOLE),
    ],
)
def test_a_split_that_breaks_the_rule_is_refused(
    split: list[tuple[Sport, float]], sentence: str
) -> None:
    with pytest.raises(Refused) as refused:
        check(long_ride_day="sat", rest_day="mon", split=split)

    assert refused.value.sentence == sentence


@pytest.mark.parametrize(
    ("split", "sentence"),
    [
        # Off the steps and below the least (3 is both): the steps first.
        ([("bike", 3), ("run", 97)], SPLIT_OFF_THE_STEPS),
        # Off the steps and not adding up: the steps first.
        ([("bike", 52), ("run", 52)], SPLIT_OFF_THE_STEPS),
        # Below the least and not adding up (5 and 50 are 55): the least first.
        ([("bike", 5), ("run", 50)], SPLIT_BELOW_THE_LEAST),
    ],
)
def test_the_split_refusals_come_in_their_order(
    split: list[tuple[Sport, float]], sentence: str
) -> None:
    with pytest.raises(Refused) as refused:
        check(long_ride_day=None, rest_day=None, split=split)

    assert refused.value.sentence == sentence


@pytest.mark.parametrize(
    ("long_ride_day", "rest_day", "long_run_day", "bricks", "sentence"),
    [
        # Every rule of the days before the split's.
        ("sat", "sat", None, [], SAME_DAY),
        ("sat", "mon", "sun", [], LONG_RUN_AFTER_LONG_RIDE),
        # And every brick's: the last of them, on the long run's day, included.
        ("sat", "mon", "thu", [("mon", "bike_run")], BRICK_ON_REST_DAY),
        ("sat", "mon", "thu", [("thu", "bike_run")], BRICK_ON_LONG_RUN_DAY),
    ],
)
def test_the_split_refusals_come_after_the_bricks(
    long_ride_day: Weekday,
    rest_day: Weekday,
    long_run_day: Weekday | None,
    bricks: list[tuple[Weekday, BrickKind]],
    sentence: str,
) -> None:
    # A split that breaks every rule of its own.
    with pytest.raises(Refused) as refused:
        check(
            long_ride_day=long_ride_day,
            rest_day=rest_day,
            long_run_day=long_run_day,
            bricks=bricks,
            split=[("bike", 3), ("run", 5)],
        )

    assert refused.value.sentence == sentence


# --- the double threshold days ------------------------------------------------------------


def test_the_double_day_sentences_are_the_agreed_ones() -> None:
    assert DOUBLE_ON_REST_DAY == "A double threshold day cannot be on the rest day"
    assert DOUBLE_ON_LONG_RIDE_DAY == "A double threshold day cannot be on the long ride's day"
    assert DOUBLE_ON_LONG_RUN_DAY == "A double threshold day cannot be on the long run's day"
    assert DOUBLE_ON_BRICK_DAY == "A double threshold day cannot be on a brick's day"


def test_there_are_no_double_days_by_default() -> None:
    assert DEFAULTS.doubles == ()
    assert PLANNING_DEFAULTS["double_days"] == []
    assert Preferences(long_ride_day=None, rest_day=None, easy_rides="trainer").doubles == ()


def test_double_days_are_put_in_weekday_order_a_day_twice_once() -> None:
    assert doubles_in_order(["sun", "tue", "fri", "tue"]) == ("tue", "fri", "sun")
    assert doubles_in_order(["mon", "mon"]) == ("mon",)
    assert doubles_in_order([]) == ()


@pytest.mark.parametrize(
    ("long_ride_day", "rest_day", "long_run_day", "bricks", "doubles"),
    [
        ("sat", "mon", "thu", [], ["tue"]),
        ("sat", "mon", "thu", [("sun", "bike_run")], ["tue", "fri"]),
        # Named twice, a day is that day once.
        ("sat", "mon", "thu", [], ["wed", "wed"]),
        # Without any day said, a double threshold day may be on any day, every
        # day of the week among them: no file's most is counted here.
        (None, None, None, [], ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]),
        # The day before and the day after the long days are none of them.
        ("sat", "mon", "wed", [], ["fri", "sun", "tue", "thu"]),
        ("sat", "mon", "thu", [("tue", "swim_bike")], []),
    ],
)
def test_double_days_on_days_that_go_with_the_others_pass(
    long_ride_day: Weekday | None,
    rest_day: Weekday | None,
    long_run_day: Weekday | None,
    bricks: list[tuple[Weekday, BrickKind]],
    doubles: list[Weekday],
) -> None:
    check(
        long_ride_day=long_ride_day,
        rest_day=rest_day,
        long_run_day=long_run_day,
        bricks=bricks,
        doubles=doubles,
    )


@pytest.mark.parametrize(
    ("long_ride_day", "rest_day", "long_run_day", "bricks", "doubles", "sentence"),
    [
        ("sat", "mon", "thu", [], ["mon"], DOUBLE_ON_REST_DAY),
        (None, "mon", None, [], ["mon"], DOUBLE_ON_REST_DAY),
        ("sat", "mon", "thu", [], ["sat"], DOUBLE_ON_LONG_RIDE_DAY),
        ("sat", None, None, [], ["sat"], DOUBLE_ON_LONG_RIDE_DAY),
        ("sat", "mon", "thu", [], ["thu"], DOUBLE_ON_LONG_RUN_DAY),
        (None, None, "thu", [], ["thu"], DOUBLE_ON_LONG_RUN_DAY),
        ("sat", "mon", "thu", [("tue", "bike_run")], ["tue"], DOUBLE_ON_BRICK_DAY),
        (None, None, None, [("fri", "swim_run")], ["wed", "fri"], DOUBLE_ON_BRICK_DAY),
    ],
)
def test_a_double_day_on_a_day_taken_is_refused(
    long_ride_day: Weekday | None,
    rest_day: Weekday | None,
    long_run_day: Weekday | None,
    bricks: list[tuple[Weekday, BrickKind]],
    doubles: list[Weekday],
    sentence: str,
) -> None:
    with pytest.raises(Refused) as refused:
        check(
            long_ride_day=long_ride_day,
            rest_day=rest_day,
            long_run_day=long_run_day,
            bricks=bricks,
            doubles=doubles,
        )

    assert refused.value.sentence == sentence


@pytest.mark.parametrize(
    ("bricks", "doubles", "sentence"),
    [
        # The long ride on Saturday, the rest day on Monday, the long run on
        # Thursday. Pair by pair, each rule on every double day before the next,
        # whatever order the days are sent in: the rest day's before the long
        # ride's,
        ([], ["sat", "mon"], DOUBLE_ON_REST_DAY),
        # before the long run's,
        ([], ["thu", "mon"], DOUBLE_ON_REST_DAY),
        # before a brick's;
        ([("tue", "bike_run")], ["tue", "mon"], DOUBLE_ON_REST_DAY),
        # the long ride's before the long run's,
        ([], ["thu", "sat"], DOUBLE_ON_LONG_RIDE_DAY),
        # before a brick's;
        ([("tue", "bike_run")], ["tue", "sat"], DOUBLE_ON_LONG_RIDE_DAY),
        # the long run's before a brick's.
        ([("tue", "bike_run")], ["tue", "thu"], DOUBLE_ON_LONG_RUN_DAY),
        # Every rule of the bricks before any double day's, their last among them.
        ([("mon", "bike_run")], ["mon"], BRICK_ON_REST_DAY),
        ([("thu", "bike_run")], ["mon"], BRICK_ON_LONG_RUN_DAY),
        ([("thu", "bike_run")], ["thu"], BRICK_ON_LONG_RUN_DAY),
    ],
)
def test_the_double_day_refusals_come_after_the_bricks_in_their_order(
    bricks: list[tuple[Weekday, BrickKind]], doubles: list[Weekday], sentence: str
) -> None:
    with pytest.raises(Refused) as refused:
        check(
            long_ride_day="sat",
            rest_day="mon",
            long_run_day="thu",
            bricks=bricks,
            doubles=doubles,
        )

    assert refused.value.sentence == sentence


@pytest.mark.parametrize(
    ("bricks", "doubles", "sentence"),
    [
        ([], ["mon"], DOUBLE_ON_REST_DAY),
        ([], ["sat"], DOUBLE_ON_LONG_RIDE_DAY),
        ([], ["thu"], DOUBLE_ON_LONG_RUN_DAY),
        # The last of the double days' rules before the split's first.
        ([("tue", "bike_run")], ["tue"], DOUBLE_ON_BRICK_DAY),
    ],
)
def test_the_split_refusals_come_after_the_double_days(
    bricks: list[tuple[Weekday, BrickKind]], doubles: list[Weekday], sentence: str
) -> None:
    # A split off the steps, the split's first refusal.
    with pytest.raises(Refused) as refused:
        check(
            long_ride_day="sat",
            rest_day="mon",
            long_run_day="thu",
            bricks=bricks,
            doubles=doubles,
            split=[("bike", 3), ("run", 97)],
        )

    assert refused.value.sentence == sentence
