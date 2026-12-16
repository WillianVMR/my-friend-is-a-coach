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
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from app.athlete.availability import Weekday, Window, windows_on
from app.athlete.fitness import FATIGUE_DAYS, averaged
from app.athlete.week import DAYS_IN_A_WEEK, Week, week_of
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, NamedFormat, Sport
from app.planner.distance import planned_phase
from app.planner.fill import SPORTS
from app.planner.model import MarkerGoalRead
from app.planner.outline import fitness_after, step_cycle, weeks_counted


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


def week_span(week: Week) -> tuple[date, date]:
    """The days the events near `week` are read over: the Monday before it to the Sunday
    after it (step 15 of stage 3, part 2; a ruling of the checker of 2026-12-09, events
    read one week either side). The first day and the last, both included."""
    _a_whole_week(week)
    return (
        week.first_day - timedelta(days=DAYS_IN_A_WEEK),
        week.last_day + timedelta(days=DAYS_IN_A_WEEK),
    )


def events_span(
    week: Week, event_day: date | None, goal: MarkerGoalRead | None = None
) -> tuple[date, date]:
    """The days a plan from `week` reads events over: the Monday before its first week to
    the Sunday after the last week of its outline, both included (step 15 of stage 3,
    part 2; a ruling of the checker of 2026-12-09).

    `event_day` is the day of the A event the outline counts back from, None for a
    base. `goal` is the marker goal the plan reads, None for none (step 16 of stage
    3, part 2). How many weeks the outline runs is the outline's own count
    (`weeks_counted`): up to the event's week, with or without a goal beside it (step
    17 of stage 3, part 2: the outline beside an event is the event's), up to the
    goal's test week with a goal and no event, or `WEEKS_WITHOUT_EVENT` weeks. An event
    is read by its day, whatever its priority and whether or not it has passed.
    """
    _a_whole_week(week)
    last = week_of(week.first_day + timedelta(weeks=weeks_counted(week, event_day, goal) - 1))
    return week_span(week)[0], week_span(last)[1]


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
    set_in_a_brief: Collection[date] = (),
) -> float:
    """The heaviest of the `weeks` whole weeks just before `week` (spec 10.2 item 2, R31).

    Decided by the athlete on 2026-12-04. Each week's load is the sum, by
    `math.fsum`, of its seven days' `counted_load`, so a week under way adds
    what was done in its first days and what is planned in its later ones.
    `weeks` is a whole number from 1; anything else is a `ValueError`.

    A load set in a brief carries the progression on (decided by the athlete
    on 2026-12-08): `set_in_a_brief` holds the Mondays of the build weeks whose
    load was set in a brief, and the weeks are looked back on from the nearest
    and stop with the first of them whose Monday is there, that week included.
    """
    return reference_week(
        week,
        weeks=weeks,
        done=done,
        series_last_day=series_last_day,
        planned=planned,
        set_in_a_brief=set_in_a_brief,
    ).load


@dataclass(frozen=True)
class ReferenceWeek:
    """The reference load and the Monday of the week it comes from."""

    load: float
    monday: date


def reference_week(
    week: Week,
    *,
    weeks: int,
    done: Mapping[date, float],
    series_last_day: date | None,
    planned: Mapping[date, float],
    set_in_a_brief: Collection[date] = (),
) -> ReferenceWeek:
    """`reference_load`, with the Monday of the week it comes from (step 5 of stage 4).

    The load is `reference_load`'s, which answers it from here. Of weeks of the same
    load, the nearest to `week` is named, since the look-back starts there (decided by
    the writer of step 5, not by its plan). Refused as `reference_load` refuses.
    """
    if not isinstance(weeks, int) or isinstance(weeks, bool) or weeks < 1:
        raise ValueError("the weeks looked back on are a whole number from one")
    _a_whole_week(week)
    looked_at = []
    for back in range(1, weeks + 1):
        earlier = week_of(week.first_day - timedelta(days=DAYS_IN_A_WEEK * back))
        looked_at.append(
            ReferenceWeek(
                load=math.fsum(
                    counted_load(day, done=done, series_last_day=series_last_day, planned=planned)
                    for day in earlier.days
                ),
                monday=earlier.first_day,
            )
        )
        if earlier.first_day in set_in_a_brief:
            break
    # `max` keeps the first of equal loads: the nearest week.
    return max(looked_at, key=lambda one: one.load)


def _planned(sports: Sequence[Sport]) -> None:
    # A ruling of step 9 of stage 3: a sport named twice would be added twice.
    if len(sports) == 0 or len(set(sports)) != len(sports) or any(s not in SPORTS for s in sports):
        raise ValueError("the planned sports are one or more of bike, run and swim, each once")


def loads_done(
    sports: Sequence[Sport], by_sport: Mapping[Sport, Mapping[date, float]]
) -> dict[date, float]:
    """The load done on each day for a plan of `sports`, from the loads done by sport.

    Decided by the athlete on 2026-12-07 (R31, step 9 of stage 3): fitness and
    the reference load of a plan come from the daily series of the sports it
    is planned for, added up; for the bike alone that is the bike's series, the
    rule of 2026-12-04. Every day any planned sport's loads name is in the
    answer, in order of day, with the `math.fsum` of the planned sports' loads
    on it; a planned sport that `by_sport` does not name, or that has nothing
    on a day, adds nothing. A sport not planned is not read. The answer is
    what `counted_load` and `reference_load` take as `done`.

    `sports` are one or more of bike, run and swim, each once; anything else
    is a `ValueError` (a ruling: a sport named twice would count twice).
    """
    _planned(sports)
    by_day: dict[date, list[float]] = {}
    for sport in sports:
        for day, load in by_sport.get(sport, {}).items():
            by_day.setdefault(day, []).append(_from_zero(load, "a load done"))
    return {day: math.fsum(by_day[day]) for day in sorted(by_day)}


def fitness_of(sports: Sequence[Sport], by_sport: Mapping[Sport, float]) -> float:
    """The fitness a plan of `sports` starts from: the `math.fsum` of their fitness.

    Decided by the athlete on 2026-12-07 with `loads_done`: a plan's fitness is
    that of the planned sports' loads added up. Adding each sport's fitness
    gives exactly that, because fitness (spec 8.6) is a running average of the
    daily loads whose every step, `averaged`, is linear in the fitness before
    it and the day's load: from the same start, the fitness of loads added up
    is the sum of each one's fitness (a property holds it with `fitness_after`).
    Every sport's daily series starts on the same day, from zero
    (`app.athlete.fitness.daily_series`), so the series of each sport, as
    stored, are enough.

    A planned sport that `by_sport` does not name adds 0.0; a sport not
    planned is not read. `sports` are refused as in `loads_done`.
    """
    return _added_up(sports, by_sport, "a fitness")


def fatigue_of(sports: Sequence[Sport], by_sport: Mapping[Sport, float]) -> float:
    """The fatigue of a plan of `sports`: the `math.fsum` of their fatigue, as `fitness_of`.

    What an edited week is checked against (step 11 of stage 3) reads the
    fatigue of the day before the week exactly as Generate reads the fitness.
    Fatigue is a running average of the whole daily load (spec 8.6) by the same
    linear step, `averaged`, so the fatigue of the planned sports' loads added
    up is the sum of each one's, for the reason `fitness_of` gives.
    """
    return _added_up(sports, by_sport, "a fatigue")


def _added_up(sports: Sequence[Sport], by_sport: Mapping[Sport, float], what: str) -> float:
    _planned(sports)
    return math.fsum(_from_zero(by_sport.get(sport, 0.0), what) for sport in sports)


def reads_run_lthr(
    methodology: LoadedMethodology,
    sports: Collection[Sport],
    distance: NamedFormat | None = None,
) -> bool:
    """Whether a plan of `sports` on `methodology` reads the run's LTHR (spec 9.5).

    Decided with the plan of the Norwegian step of stage 3 (2026-12-08): true
    when the run is planned and, in some phase, a key template of the run has a
    heart rate ceiling, the one thing of a plan the run's LTHR is read for. A
    phase that names its own key templates replaces them all (`phases.merge`),
    so every phase's merged view is looked at, as `ready.missing` does for the
    bike's LTHR. Whether the LTHR is confirmed does not matter here: without it
    the week is still made, and the ceiling's beats are None. The key templates
    looked at are those a plan of `distance` takes (`planned_phase`; long distance,
    stage 3), None by default.
    """
    if "run" not in sports:
        return False
    return any(
        template.sport == "run" and template.hr_ceiling is not None
        for name in PHASE_NAMES
        for template in planned_phase(methodology, name, distance).key_sessions.templates
    )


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
    return _carried(
        fitness,
        from_day=from_day,
        to_day=to_day,
        planned=planned,
        after=fitness_after,
        what="the fitness",
    )


def _fatigue_after(fatigue: float, loads: Sequence[float]) -> float:
    for load in loads:
        fatigue = averaged(fatigue, load, FATIGUE_DAYS)
    return fatigue


def fatigue_carried(
    fatigue: float, *, from_day: date, to_day: date, planned: Mapping[date, float]
) -> float:
    """Fatigue on `to_day`, carried from `fatigue` on `from_day` over what is planned, as
    `fitness_carried` carries fitness, each day stepped by `averaged` over
    `FATIGUE_DAYS` (spec 8.6; step 11 of stage 3)."""
    return _carried(
        fatigue,
        from_day=from_day,
        to_day=to_day,
        planned=planned,
        after=_fatigue_after,
        what="the fatigue",
    )


def _carried(
    value: float,
    *,
    from_day: date,
    to_day: date,
    planned: Mapping[date, float],
    after: Callable[[float, Sequence[float]], float],
    what: str,
) -> float:
    _from_zero(value, what)
    if from_day > to_day:
        raise ValueError(
            f"{what.removeprefix('the ')} is carried from a day to the same day or a later one"
        )
    days = (to_day - from_day).days
    loads = [
        _from_zero(planned.get(from_day + timedelta(days=offset), 0.0), "a planned load")
        for offset in range(1, days + 1)
    ]
    return after(value, loads)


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
