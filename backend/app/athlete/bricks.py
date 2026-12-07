"""Bricks: transition sessions, legs of different sports back to back in one window.

The athlete decided on 2026-12-07, approving the plan of the brick step of
stage 3, that there are four kinds, in race order: bike then run, swim then
bike, swim then run, and swim then bike then run. Each leg starts when the leg
before it ends, with no transition time planned, and each leg is an ordinary
session of its sport. One leg is the main one: the bike when the brick has
one, else the run; it may be the week's long ride or long run, and a brick's
other legs never are the long session. A day holds at most one brick, and a
brick day holds the brick alone.

Pure: no table, no clock. The plan in memory marks a leg by its place
(`app.planner.model.PlannedSession.brick`) and the validator judges a brick
by these kinds (`S-BRICK`, `app.validation.week`).
"""

from collections.abc import Sequence
from typing import Literal

from app.methodology.schema import Sport

BrickKind = Literal["bike_run", "swim_bike", "swim_run", "swim_bike_run"]

# Each kind's legs in the order they are done: race order (the athlete, 2026-12-07).
BRICKS: dict[BrickKind, tuple[Sport, ...]] = {
    "bike_run": ("bike", "run"),
    "swim_bike": ("swim", "bike"),
    "swim_run": ("swim", "run"),
    "swim_bike_run": ("swim", "bike", "run"),
}


def main_leg(kind: BrickKind) -> Sport:
    """The brick's main leg: the bike when the kind has one, else the run (a ruling
    approved by the athlete with the plan of the brick step, 2026-12-07)."""
    return "bike" if "bike" in BRICKS[kind] else "run"


def kind_of(sports: Sequence[Sport]) -> BrickKind | None:
    """The kind whose legs are exactly these sports in this order, or None when no kind is."""
    given = tuple(sports)
    for kind, legs in BRICKS.items():
        if legs == given:
            return kind
    return None
