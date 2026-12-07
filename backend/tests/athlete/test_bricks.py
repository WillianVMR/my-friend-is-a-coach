"""The kinds of brick and their main leg (the athlete, 2026-12-07, the brick step of stage 3)."""

from typing import get_args

import pytest

from app.athlete.bricks import BRICKS, BrickKind, kind_of, main_leg
from app.methodology.schema import Sport


def test_there_are_four_kinds_each_with_its_legs_in_race_order() -> None:
    assert BRICKS == {
        "bike_run": ("bike", "run"),
        "swim_bike": ("swim", "bike"),
        "swim_run": ("swim", "run"),
        "swim_bike_run": ("swim", "bike", "run"),
    }
    assert tuple(BRICKS) == get_args(BrickKind)


@pytest.mark.parametrize(
    ("kind", "main"),
    [("bike_run", "bike"), ("swim_bike", "bike"), ("swim_run", "run"), ("swim_bike_run", "bike")],
)
def test_the_main_leg_is_the_bike_when_there_is_one_else_the_run(
    kind: BrickKind, main: Sport
) -> None:
    assert main_leg(kind) == main


@pytest.mark.parametrize("kind", get_args(BrickKind))
def test_each_kinds_legs_are_that_kind(kind: BrickKind) -> None:
    assert kind_of(BRICKS[kind]) == kind
    assert kind_of(list(BRICKS[kind])) == kind


@pytest.mark.parametrize(
    "sports",
    [
        (),
        ("bike",),
        ("run", "bike"),
        ("bike", "swim"),
        ("run", "swim"),
        ("bike", "bike"),
        ("swim", "run", "bike"),
        ("bike", "run", "swim"),
        ("swim", "bike", "run", "run"),
    ],
)
def test_no_other_order_or_set_of_sports_is_a_kind(sports: tuple[Sport, ...]) -> None:
    assert kind_of(sports) is None
