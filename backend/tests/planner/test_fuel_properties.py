"""Properties of what a session takes (step F1), over made-up sessions and bricks, with
the numbers that ship. The cases worked out by hand are in `test_fuel.py`."""

from hypothesis import given
from hypothesis import strategies as st

from app.methodology.schema import Category, Sport
from app.planner.fuel import FuelLeg, FuelTarget, shipped, target

FILE = shipped().file
SPORTS: st.SearchStrategy[Sport] = st.sampled_from(["bike", "run", "swim"])
ON_LAND: st.SearchStrategy[Sport] = st.sampled_from(["bike", "run"])
CATEGORIES: st.SearchStrategy[Category] = st.sampled_from(["low", "moderate", "high"])
SECONDS = st.integers(1, 12 * 3_600)
LEGS = st.lists(st.builds(FuelLeg, SPORTS, SECONDS, CATEGORIES), min_size=1, max_size=3)


def of(legs: list[FuelLeg]) -> FuelTarget:
    """The first of `legs`: a session alone when it is the only one, else a brick's leg."""
    own = legs[0]
    return target(
        FILE,
        sport=own.sport,
        seconds=own.seconds,
        category=own.category,
        legs=legs if len(legs) > 1 else None,
    )


@given(LEGS)
def test_no_range_is_ever_above_the_most_a_range_may_reach(legs: list[FuelLeg]) -> None:
    found = of(legs)

    for one in (found.low_g_per_hour, found.high_g_per_hour):
        assert one is None or one <= min(FILE.range_most_g_per_hour.value, 90)
    if found.high_g is not None:
        # Over its own time, to the nearest gram.
        assert found.high_g <= 90 * legs[0].seconds / 3_600 + 0.501


@given(LEGS)
def test_what_is_taken_with_practice_stands_above_a_key_range_of_a_mix(
    legs: list[FuelLeg],
) -> None:
    found = of(legs)

    # The shipped file has it for the longest band's key column alone, and gives 120.
    said = (
        legs[0].sport != "swim"
        and sum(leg.seconds for leg in legs) >= 9_000
        and any(leg.category != "low" for leg in legs)
    )
    assert found.practised_up_to_g_per_hour == (120 if said else None)
    if said:
        assert (found.kind, found.lower_end_enough) == ("range", False)
        assert found.mix_above_g_per_hour is not None
        assert found.high_g_per_hour is not None
        assert found.mix_above_g_per_hour < found.high_g_per_hour < 120


@given(LEGS)
def test_the_same_session_has_the_same_answer(legs: list[FuelLeg]) -> None:
    assert of(legs) == of(list(legs))


@given(ON_LAND, CATEGORIES, SECONDS, SECONDS)
def test_a_longer_session_never_gets_a_lower_range(
    sport: Sport, category: Category, one: int, other: int
) -> None:
    shorter, longer = (of([FuelLeg(sport, length, category)]) for length in sorted((one, other)))

    order = ("none", "optional", "range")
    assert order.index(shorter.kind) <= order.index(longer.kind)
    for name in (
        "low_g_per_hour",
        "high_g_per_hour",
        "low_g",
        "high_g",
        "practised_up_to_g_per_hour",
    ):
        assert (getattr(shorter, name) or 0) <= (getattr(longer, name) or 0)


@given(LEGS)
def test_a_swim_and_only_a_swim_has_no_target(legs: list[FuelLeg]) -> None:
    found = of(legs)

    assert (found.kind == "not_in_water") == (legs[0].sport == "swim")
    if legs[0].sport == "swim":
        assert found == FuelTarget("not_in_water")
    else:
        assert found.by_brick == (len(legs) > 1)
