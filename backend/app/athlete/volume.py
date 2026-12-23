"""How much was trained, by week and sport (spec 4.3).

Pure functions: no database and no clock. A week here is the Calendar's week to
the last bit: its time and load are added up by `app.athlete.week.summarize`, and
so are each sport's.

Nothing is stored, for the reason `app.athlete.week` gives.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from app.athlete import week as calendar_week
from app.athlete.load import Brought
from app.athlete.week import Week, summarize

Sport = Literal["bike", "run", "swim", "other"]

# The order the sports are answered in.
IN_ORDER: tuple[Sport, ...] = ("bike", "run", "swim", "other")

# "Four weeks": a week and the three before it.
FOUR = 4


@dataclass(frozen=True)
class Done:
    """What the sums need to know about one activity that counts."""

    day: date
    sport: str
    # `app.athlete.week.duration`'s; None when the activity has no time.
    seconds: int | None
    # `app.athlete.load.load_brought`'s; None when it brings no load.
    brought: Brought | None


@dataclass(frozen=True)
class Amount:
    activities: int
    seconds: int
    load: float


@dataclass(frozen=True)
class WeekVolume:
    week: Week
    total: Amount
    # Every sport of IN_ORDER, in that order, zeros where there is none.
    by_sport: Mapping[Sport, Amount]
    # Every load brought in the week, by sport: what `four_weeks` adds up, so that
    # its load is the sum of the loads and not of sums already rounded. In the
    # order the activities came, which changes no sum and so is not compared.
    loads: Mapping[Sport, tuple[float, ...]] = field(compare=False, repr=False)


@dataclass(frozen=True)
class Averaged:
    """An average per week."""

    seconds: int
    load: float


@dataclass(frozen=True)
class FourWeeks:
    total: Averaged
    # Every sport of IN_ORDER, in that order, zeros where there is none.
    by_sport: Mapping[Sport, Averaged]


def by_week(weeks: Sequence[Week], done: Iterable[Done]) -> list[WeekVolume]:
    """What each of the weeks adds up to, in the order given, one with nothing included.

    An activity on a day outside every week given is left out, and one of a sport
    that is none of the four counts as `other`.
    """
    week_of_day = {day: week for week in weeks for day in week.days}
    held: dict[Week, dict[Sport, list[Done]]] = {
        week: {sport: [] for sport in IN_ORDER} for week in weeks
    }
    for one in done:
        week = week_of_day.get(one.day)
        if week is not None:
            held[week][_sport(one.sport)].append(one)
    return [
        WeekVolume(
            week=week,
            total=_amount(week, [one for sport in IN_ORDER for one in held[week][sport]]),
            by_sport={sport: _amount(week, held[week][sport]) for sport in IN_ORDER},
            loads={
                sport: tuple(
                    one.brought.load for one in held[week][sport] if one.brought is not None
                )
                for sport in IN_ORDER
            },
        )
        for week in weeks
    ]


def four_weeks(volumes: Sequence[WeekVolume], index: int) -> FourWeeks:
    """The average per week of `volumes[index]` and the three before it.

    A week with nothing counts as one of the four. Raises ValueError when there are
    not three weeks before.
    """
    if index < FOUR - 1:
        raise ValueError("four weeks need the three weeks before")
    four = [volumes[index - back] for back in range(FOUR)]
    return FourWeeks(
        total=_averaged(
            [volume.total for volume in four],
            [load for volume in four for loads in volume.loads.values() for load in loads],
        ),
        by_sport={
            sport: _averaged(
                [volume.by_sport[sport] for volume in four],
                [load for volume in four for load in volume.loads[sport]],
            )
            for sport in IN_ORDER
        },
    )


def sports_present(volumes: Iterable[WeekVolume]) -> list[Sport]:
    """The sports with at least one activity in any of the weeks, in order."""
    found = {
        sport
        for volume in volumes
        for sport, amount in volume.by_sport.items()
        if amount.activities > 0
    }
    return [sport for sport in IN_ORDER if sport in found]


def _sport(name: str) -> Sport:
    return name if name in IN_ORDER else "other"


def _amount(week: Week, done: Iterable[Done]) -> Amount:
    summary = summarize(
        week, [calendar_week.Done(seconds=one.seconds, brought=one.brought) for one in done], {}
    )
    return Amount(activities=summary.activities, seconds=summary.seconds, load=summary.load)


def _averaged(amounts: Iterable[Amount], loads: Iterable[float]) -> Averaged:
    seconds = sum(amount.seconds for amount in amounts)
    # Whole seconds, a half going up.
    return Averaged(seconds=(seconds + FOUR // 2) // FOUR, load=math.fsum(loads) / FOUR)
