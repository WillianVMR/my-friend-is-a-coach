"""How the training done was spread over the three zones, by week (spec 4.3 and 11.4).

Pure functions: no database and no clock. Two views count the same activities, by power
and pace and by heart rate, and are never added together. Within a view the seconds of
the sports are added, as a plan adds them (spec 8.1).

An activity comes with its seconds in the zones already (`app.adaptation.intensity`), or
with the reason why a view leaves it out. What the week planned and its phase's aim stand
beside what was done and nothing is judged: a plan counts a step by its target and what
was done is counted second by second, so a week done as planned may sit outside a range
it was planned inside.

Nothing is stored, for the reason `app.athlete.week` gives.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from app.adaptation.intensity import ZoneSeconds
from app.athlete.availability import SPORTS, Sport
from app.athlete.load import Source
from app.athlete.volume import FOUR
from app.athlete.week import Week
from app.methodology.schema import Distribution
from app.planner.zones import ZONES, TimeInZones, Zone

# What a figure is of: the three sports together, or one alone. In the order answered.
Scope = Literal["all", "bike", "run", "swim"]
SCOPES: tuple[Scope, ...] = ("all", *SPORTS)

# Why a view leaves an activity out. In the order answered.
Reason = Literal[
    "no_recording",
    "no_power",
    "no_pace",
    "no_laps",
    "no_heart_rate",
    "no_threshold",
    "not_worked_out",
    "nothing_counted",
]
REASONS: tuple[Reason, ...] = (
    "no_recording",
    "no_power",
    "no_pace",
    "no_laps",
    "no_heart_rate",
    "no_threshold",
    "not_worked_out",
    "nothing_counted",
)

# A scope is thin when the time counted is under this share of the time of its
# activities. No source backs it: a default the athlete has not reviewed (R9).
THIN_UNDER = 0.8

# Why a week has no aim: no plan generated it, or the methodology file its plan was made
# with has changed since or is no longer installed.
NoAimCase = Literal["no_plan", "changed", "gone"]


@dataclass(frozen=True)
class Counted:
    """An activity a view counts: its seconds in the zones, and whose threshold drew them."""

    seconds: ZoneSeconds
    source: Source


def counted_or_why(seconds: ZoneSeconds, source: Source) -> Counted | Reason:
    """An activity's seconds, or `nothing_counted` when there are none in any zone."""
    return Counted(seconds, source) if seconds.total > 0 else "nothing_counted"


@dataclass(frozen=True)
class Done:
    """What the figures need to know about one activity that counts.

    Raises ValueError when an activity of the three sports lacks a view's answer, or one
    of another sport, which is in no view, has one.
    """

    day: date
    sport: str
    # `app.athlete.week.duration`'s; None when the activity has no time.
    seconds: int | None
    power_pace: Counted | Reason | None
    heart_rate: Counted | Reason | None

    def __post_init__(self) -> None:
        in_a_view = self.sport in SPORTS
        if any((one is not None) != in_a_view for one in (self.power_pace, self.heart_rate)):
            raise ValueError("an activity of the three sports, and no other, is in both views")


@dataclass(frozen=True)
class Shares:
    """Each zone's part of the whole, as fractions."""

    low: float
    moderate: float
    high: float


def shares_of(low: float, moderate: float, high: float) -> Shares | None:
    """Each zone's seconds over the three together; None when there are none."""
    total = math.fsum((low, moderate, high))
    return None if total == 0 else Shares(low / total, moderate / total, high / total)


@dataclass(frozen=True)
class LeftOut:
    reason: Reason
    activities: int
    seconds: int


@dataclass(frozen=True)
class Figures:
    """What a view counts of one scope, and what it leaves out."""

    # Seconds in each zone.
    low: float
    moderate: float
    high: float
    # The time of every activity of the scope, counted by the view or not.
    of_seconds: int
    # The activities counted, and those of them on Intervals.icu's thresholds.
    activities: int
    on_intervals: int
    # Only the reasons that left an activity out, in the order of REASONS.
    left_out: tuple[LeftOut, ...]

    @property
    def counted_seconds(self) -> float:
        return math.fsum((self.low, self.moderate, self.high))

    @property
    def shares(self) -> Shares | None:
        return shares_of(self.low, self.moderate, self.high)

    @property
    def thin(self) -> bool:
        """Whether too little of the scope's time was counted to read its shares by.

        Never when its activities have no time.
        """
        return self.of_seconds > 0 and self.counted_seconds < THIN_UNDER * self.of_seconds


# Every scope of SCOPES, in that order, zeros where nothing was done.
View = Mapping[Scope, Figures]


@dataclass(frozen=True)
class AimZone:
    """A zone's target, min and max, as shares of the week's time."""

    zone: Zone
    target: float
    min: float
    max: float


@dataclass(frozen=True)
class Aim:
    """What a methodology's phase sets for all sports together."""

    # Low, moderate, high.
    zones: tuple[AimZone, ...]

    @property
    def marks(self) -> tuple[float, float]:
        """Where the aim's split falls on a bar of shares: after low, and after moderate."""
        low, moderate, _ = self.zones
        return low.target, math.fsum((low.target, moderate.target))


def aim_of(distribution: Distribution) -> Aim:
    """The aim a phase's distribution sets."""
    held = distribution.zones
    return Aim(
        zones=tuple(
            AimZone(zone=zone, target=one.target, min=one.min, max=one.max)
            for zone, one in zip(ZONES, (held.low, held.moderate, held.high), strict=True)
        )
    )


@dataclass(frozen=True)
class WeekPlan:
    """What a generated week's sessions that stand plan in the zones, and its aim."""

    by_sport: Mapping[Sport, TimeInZones]
    aim: Aim | Literal["changed", "gone"]


# The scopes with planned time alone, in the order of SCOPES.
Planned = Mapping[Scope, TimeInZones]


@dataclass(frozen=True)
class OtherSports:
    """The activities of any other sport: in no view."""

    activities: int
    seconds: int


@dataclass(frozen=True)
class WeekDistribution:
    week: Week
    other: OtherSports
    power_pace: View
    heart_rate: View
    planned: Planned
    aim: Aim | NoAimCase
    # The week's activities: what `four_weeks` counts again as one, so that its seconds
    # are the sum of the activities' and not of sums. In the order they came, which
    # changes no figure and so is not compared.
    done: tuple[Done, ...] = field(compare=False, repr=False)


@dataclass(frozen=True)
class FourWeeks:
    """A week and the three before it, added up."""

    power_pace: View
    heart_rate: View
    planned: Planned
    # The one aim the four weeks share; None when one has none or two differ.
    aim: Aim | None


def by_week(
    weeks: Sequence[Week], done: Iterable[Done], plans: Mapping[date, WeekPlan]
) -> list[WeekDistribution]:
    """What each of the weeks holds, in the order given, one with nothing included.

    `plans` holds the generated weeks by their Monday. An activity on a day outside every
    week given is left out.
    """
    week_of_day = {day: week for week in weeks for day in week.days}
    held: dict[Week, list[Done]] = {week: [] for week in weeks}
    for one in done:
        week = week_of_day.get(one.day)
        if week is not None:
            held[week].append(one)
    found = []
    for week in weeks:
        plan = plans.get(week.first_day)
        others = [one for one in held[week] if one.sport not in SPORTS]
        found.append(
            WeekDistribution(
                week=week,
                other=OtherSports(activities=len(others), seconds=_time(others)),
                power_pace=_power_pace(held[week]),
                heart_rate=_heart_rate(held[week]),
                planned=_planned([] if plan is None else [plan.by_sport]),
                aim="no_plan" if plan is None else plan.aim,
                done=tuple(held[week]),
            )
        )
    return found


def four_weeks(found: Sequence[WeekDistribution], index: int) -> FourWeeks:
    """`found[index]` and the three weeks before it added up.

    The shares and whether it is thin are of the sums, never an average of the weeks'.
    Raises ValueError when there are not three weeks before.
    """
    if index < FOUR - 1:
        raise ValueError("four weeks need the three weeks before")
    four = [found[index - back] for back in range(FOUR)]
    done = [one for week in four for one in week.done]
    aim = four[0].aim
    return FourWeeks(
        power_pace=_power_pace(done),
        heart_rate=_heart_rate(done),
        planned=_planned([week.planned for week in four]),
        aim=aim if isinstance(aim, Aim) and all(week.aim == aim for week in four) else None,
    )


def sports_present(found: Iterable[WeekDistribution]) -> list[Sport]:
    """The three sports with at least one activity in any of the weeks, in order."""
    present = {one.sport for week in found for one in week.done}
    return [sport for sport in SPORTS if sport in present]


def _time(done: Iterable[Done]) -> int:
    return sum(one.seconds or 0 for one in done)


def _power_pace(done: Iterable[Done]) -> View:
    return _view([(one, one.power_pace) for one in done if one.power_pace is not None])


def _heart_rate(done: Iterable[Done]) -> View:
    return _view([(one, one.heart_rate) for one in done if one.heart_rate is not None])


def _view(read: Sequence[tuple[Done, Counted | Reason]]) -> View:
    """Each scope's figures, from the activities of the three sports as one view reads them."""
    return {
        scope: _figures([one for one in read if scope in ("all", one[0].sport)]) for scope in SCOPES
    }


def _figures(read: Sequence[tuple[Done, Counted | Reason]]) -> Figures:
    counted = [answer for _, answer in read if isinstance(answer, Counted)]
    why: dict[Reason, list[Done]] = {}
    for one, answer in read:
        if not isinstance(answer, Counted):
            why.setdefault(answer, []).append(one)
    return Figures(
        # The same total in whatever order the activities come.
        low=math.fsum(one.seconds.low for one in counted),
        moderate=math.fsum(one.seconds.moderate for one in counted),
        high=math.fsum(one.seconds.high for one in counted),
        of_seconds=_time(one for one, _ in read),
        activities=len(counted),
        on_intervals=sum(one.source == "intervals" for one in counted),
        left_out=tuple(
            LeftOut(reason=reason, activities=len(why[reason]), seconds=_time(why[reason]))
            for reason in REASONS
            if reason in why
        ),
    )


def _planned(each: Iterable[Mapping[Sport, TimeInZones] | Planned]) -> Planned:
    """The planned seconds of every sport added up, by scope; a scope with none left out."""
    by_sport = [{sport: held[sport] for sport in SPORTS if sport in held} for held in each]
    of_scope: dict[Scope, list[TimeInZones]] = {
        "all": [one for held in by_sport for one in held.values()],
        **{sport: [held[sport] for held in by_sport if sport in held] for sport in SPORTS},
    }
    added = {
        scope: TimeInZones(
            low=sum(one.low for one in parts),
            moderate=sum(one.moderate for one in parts),
            high=sum(one.high for one in parts),
        )
        for scope, parts in of_scope.items()
    }
    return {scope: added[scope] for scope in SCOPES if added[scope].total > 0}
