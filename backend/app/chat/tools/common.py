"""What the coach's tools share (spec 15; step C1 of the coach).

A tool reads; one may draft (the draft of a week's brief, step C3 of the
coach); none stores. A tool reads what a screen reads: it calls the public read
of a route module (`app.api.*`), or the planner's own draft of a week, and
selects and renames the fields of its answer. It works out no number
(decisions D1 and D2). Units are in the field
names, as the number check reads them (`app.chat.numbers`): watts, beats per
minute, seconds per kilometre, seconds per 100 m, seconds and metres.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.api.athlete import NO_ATHLETE
from app.api.planned import SessionDouble
from app.chat.tool import ToolContext, ToolRefusal
from app.db.models import Athlete

# What a threshold, or a target, is set against.
Anchor = Literal["ftp", "threshold_pace", "css", "lthr", "max_hr"]


class NoArguments(BaseModel):
    """A tool that takes nothing."""

    model_config = ConfigDict(extra="forbid")


class DoublePlace(BaseModel):
    """A session's place in a double threshold day, as the screens say it: 1 or 2 in time
    order, of the day's two (double-threshold days, stage 3)."""

    session: int
    sessions: int


def double_place(double: SessionDouble | None) -> DoublePlace | None:
    """The place the screens' read answers (`app.api.planned.double_of`), renamed and
    never worked out again."""
    if double is None:
        return None
    return DoublePlace(session=double.session, sessions=double.sessions)


class DoubleDayLeftOut(BaseModel):
    """A double threshold day the athlete wished of a week that the week does not hold,
    with the planner's fixed sentence."""

    # The weekday, as mon to sun.
    day: str
    sentence: str


def by_unit[T](anchor: Anchor, value: T, prefix: str) -> dict[str, T | None]:
    """A value put in the field of its anchor's unit, the other three null: an FTP in
    watts, a heart rate in beats per minute, a threshold pace in seconds per kilometre and a
    CSS in seconds per 100 m. The value is passed on as it is."""
    unit = {
        "ftp": "watts",
        "lthr": "bpm",
        "max_hr": "bpm",
        "threshold_pace": "s_per_km",
        "css": "s_per_100m",
    }[anchor]
    return {
        f"{prefix}_{one}": value if one == unit else None
        for one in ("watts", "bpm", "s_per_km", "s_per_100m")
    }


def the_athlete(context: ToolContext) -> Athlete:
    """The athlete of the conversation. Before the first sync there is none, and every tool
    refuses with one fixed sentence."""
    athlete = context.session.get(Athlete, context.athlete_id)
    if athlete is None:
        raise ToolRefusal(NO_ATHLETE)
    return athlete
