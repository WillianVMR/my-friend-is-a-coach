"""The rule of a split by sport, shared by a week's brief and the athlete's own split (events,
stage 3). Pure; shares made up."""

import math

import pytest

from app.athlete import split
from app.athlete.split import LEAST_PERCENT, SENTENCES, STEP_PERCENT, fault
from app.planner import brief


def test_the_steps_and_the_least_are_the_agreed_ones() -> None:
    assert (STEP_PERCENT, LEAST_PERCENT) == (5, 10)


def test_the_sentences_are_the_agreed_ones() -> None:
    assert SENTENCES == {
        "not_on_the_steps": "A sport's share is not on the split's steps",
        "below_the_least": "A sport's share is below the least a sport keeps",
        "not_the_whole": "The shares of the split do not add up to the whole week",
    }


def test_the_brief_reads_the_rule_from_here() -> None:
    assert brief.STEP_PERCENT is split.STEP_PERCENT
    assert brief.LEAST_PERCENT is split.LEAST_PERCENT
    assert brief.SENTENCES["split_not_in_steps"] is SENTENCES["not_on_the_steps"]
    assert brief.SENTENCES["split_share_too_small"] is SENTENCES["below_the_least"]
    assert brief.SENTENCES["split_not_whole"] is SENTENCES["not_the_whole"]


@pytest.mark.parametrize(
    "shares",
    [
        [100],
        [50, 50],
        [50, 30, 20],
        [10, 10, 80],
        [45, 35, 20],
        # A whole share written as a float is that whole number.
        [50.0, 30.0, 20.0],
    ],
)
def test_a_split_on_the_steps_that_adds_up_passes(shares: list[float]) -> None:
    assert fault(shares) is None


@pytest.mark.parametrize(
    "shares",
    [
        # 52 and 48 add up to 100, but neither is a multiple of 5.
        [52, 48],
        [50, 33, 17],
        # Not whole: 33.3 is no multiple of 5.
        [33.3, 33.3, 33.4],
        [50.5, 49.5],
        # Not finite.
        [math.nan, 50],
        [math.inf, 50],
        [-math.inf, 50],
        # True is 1 to Python, and never a share.
        [True, 95],
    ],
)
def test_a_share_off_the_steps_is_refused(shares: list[float]) -> None:
    assert fault(shares) == "not_on_the_steps"


@pytest.mark.parametrize(
    "shares",
    [
        [95, 5],
        [90, 10, 0],
        [105, -5],
        [5, 5, 90],
    ],
)
def test_a_share_below_the_least_is_refused(shares: list[float]) -> None:
    assert fault(shares) == "below_the_least"


@pytest.mark.parametrize(
    "shares",
    [
        [50, 45],
        [50, 30, 30],
        [95],
        [105],
        # No share at all adds up to nothing.
        [],
    ],
)
def test_shares_that_do_not_add_up_to_the_whole_are_refused(shares: list[float]) -> None:
    assert fault(shares) == "not_the_whole"


@pytest.mark.parametrize(
    ("shares", "found"),
    [
        # Off the steps and below the least (3 is both): the steps first.
        ([3, 97], "not_on_the_steps"),
        # Off the steps and not adding up: the steps first.
        ([52, 52], "not_on_the_steps"),
        # Below the least and not adding up (5 + 50 is 55): the least first.
        ([5, 50], "below_the_least"),
        # All three: the steps first.
        ([3, 5, 50], "not_on_the_steps"),
    ],
)
def test_the_faults_come_in_their_order(shares: list[float], found: str) -> None:
    assert fault(shares) == found


def test_the_shares_are_read_in_any_iterable() -> None:
    assert fault({"bike": 60, "run": 40}.values()) is None
    assert fault(share for share in (60, 45)) == "not_the_whole"


@pytest.mark.parametrize(
    ("named", "sports"),
    [
        (["bike"], ["bike"]),
        (["bike", "run", "swim"], ["bike", "run", "swim"]),
        # The order does not matter.
        (["swim", "bike"], ["bike", "swim"]),
        (["run", "bike"], ["bike", "run"]),
    ],
)
def test_a_split_that_names_exactly_the_sports_is_read(named: list[str], sports: list[str]) -> None:
    assert split.names_exactly([(sport, 50) for sport in named], sports)


@pytest.mark.parametrize(
    ("named", "sports"),
    [
        # A sport left out.
        (["bike", "run"], ["bike", "run", "swim"]),
        # A sport too many.
        (["bike", "run", "swim"], ["bike", "run"]),
        # Another sport.
        (["swim"], ["bike"]),
        # A sport twice, though the sports are the same.
        (["bike", "bike", "run"], ["bike", "run"]),
        # No sport.
        ([], ["bike"]),
    ],
)
def test_a_split_that_does_not_name_exactly_the_sports_is_not_read(
    named: list[str], sports: list[str]
) -> None:
    assert not split.names_exactly([(sport, 50) for sport in named], sports)
