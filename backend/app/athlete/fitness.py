"""Daily load, fitness, fatigue and form (spec 8.6).

Fitness and fatigue are running averages of the daily load that lean toward
recent days: fitness slowly, over about six weeks, and fatigue quickly, over
about one. Form is what is left when fatigue is taken from fitness.

A pure function of the activities' loads. Where the spec left a choice open,
it was made by measuring which variant gives Intervals.icu's daily values
(spec 8.8); each is marked below.
"""

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

# The time constants of the two averages, in days. Defaults (spec 8).
FITNESS_DAYS = 42
FATIGUE_DAYS = 7

# How much of an activity's load counts toward fitness, by Intervals.icu type;
# every type not named here counts in full. All of it counts toward fatigue.
#
# Matched to Intervals.icu, whose own default this is: strength work tires, but
# it is not endurance training. With weight training counted in full, our
# fitness left theirs by more than 1.0 around each such session; without it,
# it stayed within 0.11 on every day of a year. A default (spec 8).
FITNESS_SHARE = {"WeightTraining": 0.0}

# Ramp is how far fitness moved over this many days.
RAMP_DAYS = 7

# The series that sums every sport.
ALL_SPORTS = "all"


@dataclass(frozen=True)
class ActivityLoad:
    """What the series needs to know about one activity that counts."""

    day: date
    # bike, run, swim or other, and Intervals.icu's finer type.
    sport: str
    type: str
    load: float


@dataclass(frozen=True)
class Day:
    day: date
    # A sport, or ALL_SPORTS.
    sport: str
    # The day's load, and the part of it that counts toward fitness.
    load: float
    fitness_load: float
    fitness: float
    fatigue: float
    form: float


def averaged(previous: float, load: float, days: int) -> float:
    """One day's step of a running average of daily load over `days` days (spec 8.6).

    The day's own load is part of that day's value, and the step is
    1 - e^(-1/days) of the gap (matched to Intervals.icu, below). The planner
    steps a week's planned loads with it too, so that a projected fitness is
    the same formula as a measured one.
    """
    return previous + (load - previous) * (1 - math.exp(-1 / days))


def daily_series(activities: Iterable[ActivityLoad], *, last_day: date) -> list[Day]:
    """One row per day and per series, from the first activity's day to `last_day`.

    There is a series for every sport that has an activity, and one for all of
    them together. All start on the same day, from zero, and a day without an
    activity has a load of zero.

    Matched to Intervals.icu: a day's own load is part of that day's fitness
    and fatigue, and each step is 1 - e^(-1/days) of the gap, not 1/days.
    Form is fitness minus fatigue of the same day; Intervals.icu offers no
    form value to match that against.
    """
    loads: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    fitness_loads: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    for activity in activities:
        if activity.day > last_day:
            continue
        counted = activity.load * FITNESS_SHARE.get(activity.type, 1.0)
        for sport in (ALL_SPORTS, activity.sport):
            loads[sport][activity.day] += activity.load
            fitness_loads[sport][activity.day] += counted
    if not loads:
        return []

    first_day = min(loads[ALL_SPORTS])
    series: list[Day] = []
    # The combined series first, then the sports by name: the same order every time.
    for sport in sorted(loads, key=lambda name: (name != ALL_SPORTS, name)):
        fitness = fatigue = 0.0
        for offset in range((last_day - first_day).days + 1):
            day = first_day + timedelta(days=offset)
            load = loads[sport].get(day, 0.0)
            fitness_load = fitness_loads[sport].get(day, 0.0)
            fitness = averaged(fitness, fitness_load, FITNESS_DAYS)
            fatigue = averaged(fatigue, load, FATIGUE_DAYS)
            series.append(
                Day(
                    day=day,
                    sport=sport,
                    load=load,
                    fitness_load=fitness_load,
                    fitness=fitness,
                    fatigue=fatigue,
                    form=fitness - fatigue,
                )
            )
    return series


def ramp(fitness: Mapping[date, float]) -> dict[date, float]:
    """How far fitness moved in the seven days up to each day of one series (spec 8.6).

    Not stored: it follows from the fitness of two days, so it is worked out
    when a series is read. A series starts from zero on its first day, so a
    day with no day a week before it is measured against zero.
    """
    return {
        day: value - fitness.get(day - timedelta(days=RAMP_DAYS), 0.0)
        for day, value in fitness.items()
    }
