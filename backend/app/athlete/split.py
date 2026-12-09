"""What a split by sport may be: each sport's share of a week's planned time, in whole
percent (spec 10.2, events, stage 3).

One rule for the two places a split is said: a week's brief
(`app.planner.brief`) and the athlete's own standing split
(`app.athlete.preferences`), so the two cannot disagree. Whether the athlete's
own split is read for some sports (`names_exactly`) is said here too, so that
the Preferences screen and the planner cannot disagree; the brief holds its
split against the week's sports with its own case.

Pure: no table, no clock.
"""

import math
from collections.abc import Iterable
from typing import Literal

# A share of the split is a multiple of this many percent, and a planned sport
# keeps at least the second. Rulings approved with the plan, read from no
# published source (spec R9).
STEP_PERCENT = 5
LEAST_PERCENT = 10

SplitFault = Literal["not_on_the_steps", "below_the_least", "not_the_whole"]

# One fixed sentence a fault, in the order `fault` tries them, with no number,
# nothing of the athlete's and no full stop.
SENTENCES: dict[SplitFault, str] = {
    "not_on_the_steps": "A sport's share is not on the split's steps",
    "below_the_least": "A sport's share is below the least a sport keeps",
    "not_the_whole": "The shares of the split do not add up to the whole week",
}


def _on_the_steps(share: object) -> bool:
    # True and False are ints to Python, and never a share. A float is on the
    # steps only when it is finite and whole, as 50.0 is.
    if isinstance(share, bool):
        return False
    if isinstance(share, int):
        return share % STEP_PERCENT == 0
    if isinstance(share, float):
        return math.isfinite(share) and share.is_integer() and int(share) % STEP_PERCENT == 0
    return False


def fault(shares: Iterable[float]) -> SplitFault | None:
    """The first fault of a split's shares, or None, in this order: a share not on the
    steps (not a multiple of `STEP_PERCENT`, which a share that is not a whole number or
    not finite never is); a share below `LEAST_PERCENT`; the shares not adding up to
    100, which no shares at all do not."""
    given = list(shares)
    if not all(_on_the_steps(share) for share in given):
        return "not_on_the_steps"
    if any(share < LEAST_PERCENT for share in given):
        return "below_the_least"
    if sum(given) != 100:
        return "not_the_whole"
    return None


def names_exactly(split: Iterable[tuple[str, object]], sports: Iterable[str]) -> bool:
    """Whether a split, as pairs of a sport and its share, names exactly `sports`: each
    of them once and no other, in any order. The athlete's own split is read for a plan,
    and said to be read on the screen, only when it names exactly the plan's sports, or
    the profile's (events, stage 3)."""
    named = [sport for sport, _ in split]
    return len(named) == len(set(named)) and set(named) == set(sports)
