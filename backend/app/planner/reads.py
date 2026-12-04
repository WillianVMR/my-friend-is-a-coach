"""What Generate reads to plan a week, as pure rules (spec 10.1, 10.2; R31).

Functions of their arguments only: no table, no clock, no request. Whoever
calls them reads the stored loads, fitness and windows and passes them in.

The athlete decided these rules on 2026-12-04, at the plan of step 11 of
stage 2, except where a function says otherwise: each function says who
decided what and when. A point that is the planner's of that step, not the
athlete's, is marked "a ruling".

Loads and fitness are finite numbers from zero, as in `app.planner.outline`:
one that is read and is anything else is a `ValueError`. A load in a mapping
that the rule never reads is not judged.
"""

import math
from collections.abc import Collection, Mapping, Sequence
from datetime import date, timedelta

from app.athlete.availability import Weekday, Window, windows_on
from app.athlete.week import DAYS_IN_A_WEEK, Week, week_of
from app.methodology.loader import LoadedMethodology
from app.planner.outline import fitness_after, step_cycle


def _from_zero(value: float, what: str) -> float:
    # True and False are numbers to Python, and never a load or a fitness.
    if (
        not isinstance(value, int | float)
        or isinstance(value, bool)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(f"{what} is a finite number from zero")
    return value


def _a_whole_week(week: Week) -> None:
    # A ruling: what counts back from a week is given a week of the Calendar.
    if week != week_of(week.first_day):
        raise ValueError("a week runs from a Monday to the Sunday after it")


def next_week(today: date, planned: Collection[date]) -> Week:
    """The week Generate makes; `planned` holds the Mondays of the weeks already generated.

    Decided by the athlete on 2026-12-04. From a Tuesday to a Sunday it is the
    week from the coming Monday, whatever is planned: a week already under way
    is not planned. On a Monday it is this week, unless this week already has a
    generated week, and then the next one. Never further ahead: a Monday whose
    next week is planned too still answers the next week.
    """
    this_week = week_of(today)
    if today == this_week.first_day and this_week.first_day not in planned:
        return this_week
    return week_of(this_week.first_day + timedelta(days=DAYS_IN_A_WEEK))


def asked_week(today: date, planned: Collection[date], asked: date) -> Week | None:
    """The week Generate makes for a request that names the Monday `asked`, or None.

    A ruling of step 11: a request names the week it means, and that week is
    `next_week` as it stands with `asked` left out of `planned`, when its first
    day is `asked`; otherwise there is none. So a request means the same week
    before it was carried out and after: on a Monday whose week it planned,
    the same request names this week again, not the next one.
    """
    week = next_week(today, [monday for monday in planned if monday != asked])
    return week if week.first_day == asked else None


def counted_load(
    day: date,
    *,
    done: Mapping[date, float],
    series_last_day: date | None,
    planned: Mapping[date, float],
) -> float:
    """The load a day counts with: what was done while the series holds it, else what is planned.

    Decided by the athlete on 2026-12-04. A day up to `series_last_day`, the
    last day of the daily series, counts with the load done on it, 0.0 for a
    day `done` does not name. A day after it, or any day when there is no
    series (None), is not in the series yet and counts with what is planned
    on it, 0.0 where nothing is.
    """
    if series_last_day is not None and day <= series_last_day:
        return _from_zero(done.get(day, 0.0), "a load done")
    return _from_zero(planned.get(day, 0.0), "a planned load")


def reference_load(
    week: Week,
    *,
    weeks: int,
    done: Mapping[date, float],
    series_last_day: date | None,
    planned: Mapping[date, float],
) -> float:
    """The heaviest of the `weeks` whole weeks just before `week` (spec 10.2 item 2, R31).

    Decided by the athlete on 2026-12-04. Each week's load is the sum, by
    `math.fsum`, of its seven days' `counted_load`, so a week under way adds
    what was done in its first days and what is planned in its later ones.
    `weeks` is a whole number from 1; anything else is a `ValueError`.
    """
    if not isinstance(weeks, int) or isinstance(weeks, bool) or weeks < 1:
        raise ValueError("the weeks looked back on are a whole number from one")
    _a_whole_week(week)
    loads = []
    for back in range(1, weeks + 1):
        earlier = week_of(week.first_day - timedelta(days=DAYS_IN_A_WEEK * back))
        loads.append(
            math.fsum(
                counted_load(day, done=done, series_last_day=series_last_day, planned=planned)
                for day in earlier.days
            )
        )
    return max(loads)


def cycle_weeks(methodology: LoadedMethodology) -> int:
    """How many weeks `reference_load` looks back: one whole step cycle of the base phase.

    Decided by the athlete on 2026-12-04: the build weeks plus the recovery
    weeks of the base phase's step cycle, whose lengths the base, the build and
    the peak share (spec 9.2), so the heaviest week of the last cycle is read.
    4 for the Polarized file.
    """
    cycle = step_cycle(methodology.phase("base")).params
    return cycle.build_weeks + cycle.recovery_weeks


def fitness_carried(
    fitness: float, *, from_day: date, to_day: date, planned: Mapping[date, float]
) -> float:
    """Fitness on `to_day`, carried from `fitness` on `from_day` over what is planned (spec 8.6).

    Decided by the athlete on 2026-12-04. Each day after `from_day` up to
    `to_day` is stepped by the formula of spec 8.6 (`fitness_after`) with the
    load planned on it, 0.0 where nothing is. The same day answers `fitness`;
    a `from_day` after `to_day` is a `ValueError`.
    """
    _from_zero(fitness, "the fitness")
    if from_day > to_day:
        raise ValueError("fitness is carried from a day to the same day or a later one")
    days = (to_day - from_day).days
    loads = [
        _from_zero(planned.get(from_day + timedelta(days=offset), 0.0), "a planned load")
        for offset in range(1, days + 1)
    ]
    return fitness_after(fitness, loads)


def week_windows(
    week: Week,
    *,
    template: Mapping[Weekday, Sequence[Window]],
    overrides: Mapping[date, Sequence[Window]],
    closed: Collection[date] = (),
) -> dict[date, tuple[Window, ...]]:
    """Each of the week's seven days, Monday first, with the windows that hold on it.

    A day's windows are `windows_on`'s: its own when it has them, otherwise the
    weekly template's (spec 3.3). A day in `closed`, the day of a B or C event,
    has none: whatever builds the week gives it no windows (spec 3.2). Both
    rules were decided by the athlete on 2026-12-03; that Generate reads the
    week's windows this way is a ruling of the planner of step 11.
    """
    return {day: () if day in closed else windows_on(day, template, overrides) for day in week.days}
