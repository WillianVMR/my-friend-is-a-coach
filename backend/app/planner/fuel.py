"""How much carbohydrate to take during a planned session (step F1).

`target` answers it from the session's sport, planned length and category, and
the file's numbers (`app.methodology.fuel.numbers`), which the athlete has not
accepted yet:

- a swim has no target, whatever its length, a leg of a brick too;
- the band is that of the session's planned length, or for a leg of a brick of
  all its legs' lengths added up, a swim leg's too;
- the column is `key` for a category moderate or high, or for a leg of a brick
  when any leg's is; else `easy`, for which a range's lower end is enough;
- a range's totals are its grams an hour over this session's own planned time, a
  leg's own and not the brick's, each to the nearest whole gram, a half going up
  (`app.planner.targets.nearest_whole`);
- beside a range, how much some athletes take with practice comes from the same
  column, where the file has it, and never where the lower end is enough.

`taken_an_hour` says what was taken during a workout as grams an hour (step F2). It is set
beside the target and judged against nothing.

Both are worked out when asked and stored nowhere. Pure: no table, no clock.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from typing import Literal, get_args

from app.methodology.fuel.numbers import (
    PRACTISED_MOST_G_PER_HOUR,
    RANGE_MOST_G_PER_HOUR,
    FuellingNumbers,
    LoadedFuelling,
    band_of,
    load_fuelling,
)
from app.methodology.schema import Category, Sport
from app.planner.targets import nearest_whole

FuelKind = Literal["none", "optional", "range", "not_in_water"]

SECONDS_IN_AN_HOUR = 3_600


@dataclass(frozen=True)
class FuelLeg:
    """A leg of a brick, as far as its fuel goes."""

    sport: Sport
    seconds: int
    category: Category


@dataclass(frozen=True)
class FuelTarget:
    """What a session takes.

    For a `range`: its ends in grams an hour as the file gives them, the same ends
    over the session's own time in whole grams, whether the lower end is enough (every
    leg's category is low), when the range reaches above it, the grams an hour above
    which a mix of glucose and fructose is needed, and where the file has it, the grams an
    hour of such a mix that some athletes take with practice, above the range. None of them
    for any other kind.
    `by_brick` says that the whole brick's length and legs chose it.
    """

    kind: FuelKind
    low_g_per_hour: int | None = None
    high_g_per_hour: int | None = None
    low_g: int | None = None
    high_g: int | None = None
    lower_end_enough: bool = False
    mix_above_g_per_hour: int | None = None
    practised_up_to_g_per_hour: int | None = None
    by_brick: bool = False

    def __post_init__(self) -> None:
        if self.kind not in get_args(FuelKind):
            raise ValueError("a target's kind is none, optional, range or not_in_water")
        if self.kind == "not_in_water" and self.by_brick:
            raise ValueError("a swim's target is no brick's")
        low, high = self.low_g_per_hour, self.high_g_per_hour
        mix_above, practised = self.mix_above_g_per_hour, self.practised_up_to_g_per_hour
        numbers = (low, high, self.low_g, self.high_g, mix_above, practised)
        if self.kind != "range":
            if any(one is not None for one in numbers):
                raise ValueError("only a range carries a number")
            if self.lower_end_enough:
                raise ValueError("only a range has a lower end")
            return
        if low is None or high is None or self.low_g is None or self.high_g is None:
            raise ValueError("a range has both its ends, an hour and in all")
        if not 1 <= low <= high or not 0 <= self.low_g <= self.high_g:
            raise ValueError("a range's low end is not above its high end")
        if high > RANGE_MOST_G_PER_HOUR:
            raise ValueError("a range is never above the most a range may reach")
        if mix_above is not None and mix_above >= high:
            raise ValueError("a mix is needed only by a range that reaches above it")
        if practised is None:
            return
        if self.lower_end_enough:
            raise ValueError(
                "what is taken with practice is not said where the lower end is enough"
            )
        if mix_above is None:
            raise ValueError("what is taken with practice is taken as a mix")
        if not high < practised <= PRACTISED_MOST_G_PER_HOUR:
            raise ValueError("what is taken with practice is above the range, within its limit")


@cache
def shipped() -> LoadedFuelling:
    """The file that ships, read once."""
    return load_fuelling()


def target(
    numbers: FuellingNumbers,
    *,
    sport: Sport,
    seconds: int,
    category: Category,
    legs: Sequence[FuelLeg] | None = None,
) -> FuelTarget:
    """What a session of `sport`, planned to last `seconds`, of `category`, takes.

    `legs` are all the legs of its brick, the session itself included, when it is a leg
    of one; a ValueError when they do not hold it.
    """
    own = FuelLeg(sport, seconds, category)
    if legs is not None and own not in legs:
        raise ValueError("a brick's legs hold the session itself")
    if sport == "swim":
        return FuelTarget("not_in_water")
    whole = (own,) if legs is None else tuple(legs)
    band = band_of(numbers.bands, sum(leg.seconds for leg in whole))
    easy = all(leg.category == "low" for leg in whole)
    take = band.easy if easy else band.key
    by_brick = legs is not None
    low, high = take.low_g_per_hour, take.high_g_per_hour
    if low is None or high is None:
        # A loaded file's `none` and `optional` carry no number, and its ranges both.
        return FuelTarget(take.kind, by_brick=by_brick)
    mix_above = numbers.mix_above_g_per_hour.value
    practised = take.practised_up_to_g_per_hour
    return FuelTarget(
        "range",
        low_g_per_hour=low,
        high_g_per_hour=high,
        low_g=nearest_whole(low * seconds / SECONDS_IN_AN_HOUR),
        high_g=nearest_whole(high * seconds / SECONDS_IN_AN_HOUR),
        lower_end_enough=easy,
        mix_above_g_per_hour=mix_above if high > mix_above else None,
        practised_up_to_g_per_hour=None if practised is None else practised.value,
        by_brick=by_brick,
    )


def taken_an_hour(grams: int | None, moving_seconds: int | None) -> int | None:
    """The grams an hour that `grams` taken over a workout's moving time make, to the nearest
    whole gram, a half going up as a target's; None without either, or with no time."""
    if grams is None or moving_seconds is None or moving_seconds <= 0:
        return None
    return nearest_whole(grams * SECONDS_IN_AN_HOUR / moving_seconds)
