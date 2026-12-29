"""What a session takes, worked out by hand (step F1), with the numbers that ship:

under 45 min nothing; from 45 min nothing for an easy session and a small amount as an
option for a key one; from 1 h 15 min 30 to 60 g an hour; from 2 h 30 min 60 to 90 g an
hour, and beside it for a key session that some athletes take up to 120 with practice.
A mix is needed above 60 g an hour. Every session here is made up.
"""

from typing import Any

import pytest

from app.methodology.fuel.numbers import load_fuelling
from app.methodology.schema import Category, Sport
from app.planner.fuel import FuelLeg, FuelTarget, shipped, taken_an_hour, target

FILE = load_fuelling().file
HOUR = 3_600
MINUTE = 60


def of(seconds: int, category: Category = "low", sport: Sport = "bike") -> FuelTarget:
    return target(FILE, sport=sport, seconds=seconds, category=category)


def of_leg(legs: list[FuelLeg], place: int) -> FuelTarget:
    own = legs[place]
    return target(FILE, sport=own.sport, seconds=own.seconds, category=own.category, legs=legs)


def test_the_shipped_file_is_read_once() -> None:
    assert shipped() is shipped()
    assert shipped().file == FILE


@pytest.mark.parametrize(
    ("seconds", "easy", "key"),
    [
        (1, "none", "none"),
        (45 * MINUTE - 1, "none", "none"),
        (45 * MINUTE, "none", "optional"),
        (75 * MINUTE - 1, "none", "optional"),
        (75 * MINUTE, (30, 60), (30, 60)),
        (150 * MINUTE - 1, (30, 60), (30, 60)),
        (150 * MINUTE, (60, 90), (60, 90)),
        (12 * HOUR, (60, 90), (60, 90)),
    ],
)
@pytest.mark.parametrize("sport", ["bike", "run"])
def test_each_band_from_both_sides_of_its_bounds(
    sport: Sport, seconds: int, easy: object, key: object
) -> None:
    def said(category: Category) -> object:
        found = of(seconds, category, sport)
        return (
            (found.low_g_per_hour, found.high_g_per_hour) if found.kind == "range" else found.kind
        )

    assert said("low") == easy
    assert said("moderate") == said("high") == key


def test_an_easy_ride_of_an_hour_and_a_quarter() -> None:
    # 1.25 h x 30 = 37.5, a half going up, 38 g; 1.25 x 60 = 75 g. 60 is not above 60.
    assert of(75 * MINUTE) == FuelTarget(
        "range",
        low_g_per_hour=30,
        high_g_per_hour=60,
        low_g=38,
        high_g=75,
        lower_end_enough=True,
        mix_above_g_per_hour=None,
        by_brick=False,
    )


def test_a_key_ride_of_three_hours() -> None:
    # 3 h x 60 = 180 g and 3 x 90 = 270 g; 90 is above 60, so a mix. The 120 some take
    # with practice adds nothing to the totals.
    assert of(3 * HOUR, "high") == FuelTarget(
        "range",
        low_g_per_hour=60,
        high_g_per_hour=90,
        low_g=180,
        high_g=270,
        lower_end_enough=False,
        mix_above_g_per_hour=60,
        practised_up_to_g_per_hour=120,
        by_brick=False,
    )


@pytest.mark.parametrize("sport", ["bike", "run"])
def test_what_is_taken_with_practice_is_a_key_sessions_from_two_hours_and_a_half(
    sport: Sport,
) -> None:
    def said(seconds: int, category: Category) -> int | None:
        return of(seconds, category, sport).practised_up_to_g_per_hour

    assert said(150 * MINUTE - 1, "high") is None
    assert said(150 * MINUTE, "moderate") == said(150 * MINUTE, "high") == 120
    assert said(150 * MINUTE, "low") is None
    assert said(12 * HOUR, "low") is None


def test_nothing_and_an_option_carry_no_number() -> None:
    assert of(30 * MINUTE) == FuelTarget("none")
    assert of(HOUR, "moderate") == FuelTarget("optional")


@pytest.mark.parametrize("seconds", [1, HOUR, 5 * HOUR])
@pytest.mark.parametrize("category", ["low", "high"])
def test_a_swim_has_no_target(seconds: int, category: Category) -> None:
    assert of(seconds, category, "swim") == FuelTarget("not_in_water")


def test_a_bricks_legs_add_up_across_a_bound() -> None:
    # 1 h + 20 min = 1 h 20 min, over 1 h 15 min: 30 to 60 g an hour. Alone, each easy
    # leg takes nothing. The ride's hour is 30 and 60 g; the run's third of one 10 and 20.
    legs = [FuelLeg("bike", HOUR, "low"), FuelLeg("run", 20 * MINUTE, "low")]
    assert of(HOUR).kind == of(20 * MINUTE).kind == "none"

    for place, low_g, high_g in ((0, 30, 60), (1, 10, 20)):
        assert of_leg(legs, place) == FuelTarget(
            "range",
            low_g_per_hour=30,
            high_g_per_hour=60,
            low_g=low_g,
            high_g=high_g,
            lower_end_enough=True,
            by_brick=True,
        )


def test_a_swim_leg_counts_for_the_brick_and_takes_nothing_itself() -> None:
    # 30 + 60 min = 1 h 30 min: the ride takes 30 to 60 g an hour, alone nothing.
    legs = [FuelLeg("swim", 30 * MINUTE, "low"), FuelLeg("bike", HOUR, "low")]

    assert of_leg(legs, 0) == FuelTarget("not_in_water")
    ride = of_leg(legs, 1)
    assert (ride.kind, ride.low_g, ride.high_g, ride.by_brick) == ("range", 30, 60, True)


@pytest.mark.parametrize("category", ["moderate", "high"])
def test_a_key_leg_makes_the_brick_key(category: Category) -> None:
    # 40 + 20 min = 1 h: optional for a key brick, nothing for an easy one.
    easy = [FuelLeg("bike", 40 * MINUTE, "low"), FuelLeg("run", 20 * MINUTE, "low")]
    key = [FuelLeg("bike", 40 * MINUTE, category), FuelLeg("run", 20 * MINUTE, "low")]
    assert [of_leg(easy, place) for place in (0, 1)] == [FuelTarget("none", by_brick=True)] * 2
    assert [of_leg(key, place) for place in (0, 1)] == [FuelTarget("optional", by_brick=True)] * 2

    # And of a longer one, the lower end is not said to be enough on its easy leg.
    longer = [FuelLeg("bike", 2 * HOUR, category), FuelLeg("run", 20 * MINUTE, "low")]
    assert of_leg(longer, 1).lower_end_enough is False


def test_a_brick_says_what_is_taken_with_practice_by_its_whole_column() -> None:
    # 2 h 10 min + 20 min = 2 h 30 min. With a key ride both legs are read in the key
    # column, the easy run too; with both easy neither says it. A minute less, 2 h 29 min,
    # is the band before.
    def said(ride: int, category: Category) -> list[int | None]:
        legs = [FuelLeg("bike", ride, category), FuelLeg("run", 20 * MINUTE, "low")]
        return [of_leg(legs, place).practised_up_to_g_per_hour for place in (0, 1)]

    assert said(130 * MINUTE, "high") == [120, 120]
    assert said(130 * MINUTE, "low") == [None, None]
    assert said(129 * MINUTE, "high") == [None, None]


def test_a_half_gram_goes_up() -> None:
    # A run leg of 11 min in a brick of 1 h 31 min: 30 x 11 / 60 = 5.5, 6 g; 60 x 11 / 60
    # = 11 g. One of 10 min 50 s: 30 x 650 / 3600 = 5.42, 5 g; 10.83, 11 g.
    ride = FuelLeg("bike", 80 * MINUTE, "low")
    half = of_leg([ride, FuelLeg("run", 11 * MINUTE, "low")], 1)
    under = of_leg([ride, FuelLeg("run", 650, "low")], 1)

    assert (half.low_g, half.high_g) == (6, 11)
    assert (under.low_g, under.high_g) == (5, 11)


def test_the_legs_hold_the_session_itself() -> None:
    with pytest.raises(ValueError, match="hold the session itself"):
        target(
            FILE,
            sport="bike",
            seconds=HOUR,
            category="low",
            legs=[FuelLeg("run", HOUR, "low")],
        )


RANGE: dict[str, Any] = {
    "kind": "range",
    "low_g_per_hour": 60,
    "high_g_per_hour": 90,
    "low_g": 120,
    "high_g": 180,
}
WITH_A_MIX = {**RANGE, "mix_above_g_per_hour": 60}


@pytest.mark.parametrize(
    ("given", "why"),
    [
        ({"kind": "plenty"}, "kind is"),
        ({"kind": "none", "low_g": 1}, "only a range carries a number"),
        ({"kind": "optional", "high_g_per_hour": 30}, "only a range carries a number"),
        ({"kind": "none", "mix_above_g_per_hour": 60}, "only a range carries a number"),
        ({"kind": "none", "lower_end_enough": True}, "only a range has a lower end"),
        ({"kind": "not_in_water", "by_brick": True}, "no brick's"),
        ({**RANGE, "low_g_per_hour": None}, "both its ends"),
        ({**RANGE, "high_g": None}, "both its ends"),
        ({**RANGE, "low_g_per_hour": 0}, "not above its high end"),
        ({**RANGE, "low_g_per_hour": 91}, "not above its high end"),
        ({**RANGE, "low_g": 181}, "not above its high end"),
        ({**RANGE, "high_g_per_hour": 91}, "most a range may reach"),
        ({**RANGE, "mix_above_g_per_hour": 90}, "reaches above it"),
        ({"kind": "none", "practised_up_to_g_per_hour": 120}, "only a range carries a number"),
        ({"kind": "optional", "practised_up_to_g_per_hour": 120}, "only a range carries a number"),
        (
            {"kind": "not_in_water", "practised_up_to_g_per_hour": 120},
            "only a range carries a number",
        ),
        (
            {**WITH_A_MIX, "practised_up_to_g_per_hour": 120, "lower_end_enough": True},
            "where the lower end is enough",
        ),
        ({**RANGE, "practised_up_to_g_per_hour": 120}, "taken as a mix"),
        ({**WITH_A_MIX, "practised_up_to_g_per_hour": 90}, "above the range, within its limit"),
        ({**WITH_A_MIX, "practised_up_to_g_per_hour": 121}, "above the range, within its limit"),
    ],
)
def test_a_target_that_cannot_be_is_refused(given: dict[str, Any], why: str) -> None:
    assert FuelTarget(**RANGE).kind == "range"
    assert FuelTarget(**WITH_A_MIX, practised_up_to_g_per_hour=91).kind == "range"
    assert FuelTarget(**WITH_A_MIX, practised_up_to_g_per_hour=120).kind == "range"
    with pytest.raises(ValueError, match=why):
        FuelTarget(**given)


# --- what was taken, an hour -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("grams", "seconds", "an_hour"),
    [
        (90, 90 * MINUTE, 60),  # 90 / 1.5 h
        (80, HOUR, 80),
        (100, 3 * HOUR, 33),  # 33.3
        (200, 3 * HOUR, 67),  # 66.7
        (61, 2 * HOUR, 31),  # 30.5, a half going up
        (25, 10 * HOUR, 3),  # 2.5, a half going up
        (0, HOUR, 0),
        (2000, 1, 7_200_000),
    ],
)
def test_the_grams_an_hour_of_what_was_taken(grams: int, seconds: int, an_hour: int) -> None:
    assert taken_an_hour(grams, seconds) == an_hour


@pytest.mark.parametrize(
    ("grams", "seconds"), [(None, HOUR), (80, None), (None, None), (80, 0), (80, -1), (0, 0)]
)
def test_without_grams_or_a_time_there_is_no_rate(grams: int | None, seconds: int | None) -> None:
    assert taken_an_hour(grams, seconds) is None
