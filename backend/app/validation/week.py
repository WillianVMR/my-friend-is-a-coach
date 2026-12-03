"""The checks of one planned week: the W-* invariants of spec 11.1.

`validate_week` runs every check and returns every violation, in the order of
the table of 11.1, then by where (`app.validation.violation`). It never raises
on a week the model let through.

Every bound is read from the merged view of the week's phase (spec 9.2,
11.1); a rule that phase does not name is not checked. A comparison of floats
allows `ON_THE_BOUND`, so that a value on a bound on paper is on it in
floating point too.

The picks that settled what the spec left open were approved by the athlete
on 2026-12-03 (step 9 of stage 2); each check names the one it follows.
"""

import math
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from typing import get_args

from app.athlete.availability import Limits, Window
from app.athlete.fitness import FITNESS_DAYS, averaged
from app.methodology.loader import LoadedMethodology
from app.methodology.primitives import (
    MaxFitnessRampPerWeek,
    MaxHardDaysInRow,
    MinHoursBetweenKeySessions,
)
from app.methodology.schema import Methodology, Sport
from app.planner.model import (
    SECONDS_IN_A_DAY,
    PlannedSession,
    PlannedWeek,
)
from app.planner.zones import ZONES, time_in_zones
from app.validation.violation import Violation, Where, in_order, violation

# How far a float may be past a bound and still be on it.
ON_THE_BOUND = 1e-9

# W-CROSS in stage 2: at least this many days of the week without a key session
# (spec 10.4). The rules about runs come with runs, in stage 3.
DAYS_WITHOUT_KEY_MIN = 1

SECONDS_IN_AN_HOUR = 3_600


@dataclass(frozen=True)
class WeekContext:
    """What a week is checked against, besides the week itself.

    `windows` holds each day's windows as they hold that day, the template's
    or an override's; a day missing from it has none. `fitness_before` is the
    fitness of the day before the week (spec 8.6). `before` holds the planned
    sessions of the week before, which the checks that run across a Monday
    (W-SPACING, W-HARDROW) look back on and never report on their own.
    """

    methodology: LoadedMethodology
    windows: Mapping[date, Sequence[Window]]
    limits: Limits
    fitness_before: float
    before: Sequence[PlannedSession] = ()

    def __post_init__(self) -> None:
        if isinstance(self.fitness_before, bool) or not math.isfinite(self.fitness_before):
            raise ValueError("the fitness before the week is a finite number")


def _absolute_seconds(day: date, seconds: int) -> int:
    """Seconds from a fixed origin on the athlete's clock: plain clock arithmetic, no zone."""
    return day.toordinal() * SECONDS_IN_A_DAY + seconds


def _start(session: PlannedSession) -> int:
    return _absolute_seconds(session.day, session.start_seconds)


def _end(session: PlannedSession) -> int:
    return _absolute_seconds(session.day, session.end_seconds)


def _session_key(session: PlannedSession) -> tuple[int, int, str]:
    # Sessions in time order, the same whatever order they were given in.
    return (_start(session), _end(session), session.template_id)


def _at(week: PlannedWeek, session: PlannedSession) -> Where:
    return Where(week.week.first_day, session.day, session.start)


def _is_hard(session: PlannedSession) -> bool:
    zones = time_in_zones(session.steps)
    return zones.moderate + zones.high > 0


# --- the week ---------------------------------------------------------------------------


def _distribution(week: PlannedWeek, phase: Methodology) -> Iterator[Violation]:
    """W-DIST: each zone's share of the week's planned time within its min and max.

    Time counts by intensity, step by step, each step in the zone of the
    middle of its target range (pick 8, `app.planner.zones`). A week with no
    planned time has nothing to check. A week strictly under
    `short_week.under` is short (pick 9: a week of exactly `under` is not),
    and a zone may then miss its min or max by `short_week.tolerance` of
    time: its seconds within min x total - tolerance and max x total +
    tolerance. One violation per zone and side; measured is the share, the
    bound the min or max share.
    """
    distribution = phase.intensity_distribution
    seconds = dict.fromkeys(ZONES, 0)
    for session in week.sessions:
        in_zones = time_in_zones(session.steps)
        for zone in ZONES:
            seconds[zone] += in_zones.seconds(zone)
    total = sum(seconds.values())
    if total == 0:
        return
    tolerance = distribution.short_week.tolerance if total < distribution.short_week.under else 0
    where = Where(week.week.first_day)
    for zone in ZONES:
        bounds = getattr(distribution.zones, zone)
        if seconds[zone] < bounds.min * total - tolerance - ON_THE_BOUND:
            yield violation(
                "W-DIST",
                f"{zone}_below_min",
                where,
                measured=seconds[zone] / total,
                bound=bounds.min,
            )
        if seconds[zone] > bounds.max * total + tolerance + ON_THE_BOUND:
            yield violation(
                "W-DIST",
                f"{zone}_above_max",
                where,
                measured=seconds[zone] / total,
                bound=bounds.max,
            )


def _key_sessions(week: PlannedWeek, phase: Methodology) -> Iterator[Violation]:
    """W-KEYS: the week's key sessions within `per_week.min..max`, and per sport at most
    `per_sport_max`.

    A sport `per_sport_max` does not name may have no key session: the file's
    own check that `per_week.max` is reachable counts it as zero.
    """
    keys = [session for session in week.sessions if session.key]
    bounds = phase.key_sessions
    where = Where(week.week.first_day)
    if len(keys) < bounds.per_week.min:
        yield violation("W-KEYS", "below_min", where, measured=len(keys), bound=bounds.per_week.min)
    if len(keys) > bounds.per_week.max:
        yield violation("W-KEYS", "above_max", where, measured=len(keys), bound=bounds.per_week.max)
    sports: tuple[Sport, ...] = get_args(Sport)
    for sport in sports:
        count = sum(session.sport == sport for session in keys)
        most = bounds.per_sport_max.get(sport, 0)
        if count > most:
            yield violation("W-KEYS", f"{sport}_above_max", where, measured=count, bound=most)


def _spacing(
    week: PlannedWeek, phase: Methodology, before: Sequence[PlannedSession]
) -> Iterator[Violation]:
    """W-SPACING: at least `min_hours_between_key_sessions` between neighbouring key sessions.

    Pick 10: the key sessions of the week before and of the week, in time
    order; between each pair of neighbours, start to start on the athlete's
    clock, plain clock arithmetic with no time zone. The violation is at the
    later session; a pair wholly in the week before is not reported.
    """
    rule = phase.constraint(MinHoursBetweenKeySessions)
    if rule is None:
        return
    in_week = [(session, True) for session in week.sessions if session.key]
    looked_back = [(session, False) for session in before if session.key]
    ordered = sorted(in_week + looked_back, key=lambda pair: _session_key(pair[0]))
    for (earlier, _), (later, later_in_week) in pairwise(ordered):
        hours = (_start(later) - _start(earlier)) / SECONDS_IN_AN_HOUR
        if later_in_week and hours < rule.value - ON_THE_BOUND:
            yield violation(
                "W-SPACING", "too_close", _at(week, later), measured=hours, bound=rule.value
            )


def _hard_days(
    week: PlannedWeek, phase: Methodology, before: Sequence[PlannedSession]
) -> Iterator[Violation]:
    """W-HARDROW: at most `max_hard_days_in_row` hard calendar days in a row.

    Pick 11: a day is hard when a session on it has any second in moderate or
    high, key or not. Runs of hard days run across the week before and the
    week. A run longer than the most is reported once, at its first day in the
    week beyond the most; measured is the run's length, as far as the two
    weeks show it.
    """
    rule = phase.constraint(MaxHardDaysInRow)
    if rule is None:
        return
    hard = {session.day for session in (*before, *week.sessions) if _is_hard(session)}
    one_day = timedelta(days=1)
    for first in sorted(hard):
        if first - one_day in hard:
            continue  # not the start of a run
        run = [first]
        while run[-1] + one_day in hard:
            run.append(run[-1] + one_day)
        beyond = [
            day for day in run[rule.value :] if week.week.first_day <= day <= week.week.last_day
        ]
        if beyond:
            yield violation(
                "W-HARDROW",
                "too_many_in_row",
                Where(week.week.first_day, beyond[0]),
                measured=len(run),
                bound=rule.value,
            )


def _ramp(week: PlannedWeek, phase: Methodology, fitness_before: float) -> Iterator[Violation]:
    """W-RAMP: the week's projected gain of fitness at most `max_fitness_ramp_per_week`.

    Pick 12: from the fitness of the day before, step through the week's seven
    days with spec 8.6's formula, each day's load the sum of its sessions'
    planned `load`; the gain is the fitness after Sunday minus the fitness
    before.
    """
    rule = phase.constraint(MaxFitnessRampPerWeek)
    if rule is None:
        return
    loads: dict[date, list[float]] = defaultdict(list)
    for session in week.sessions:
        loads[session.day].append(session.load)
    fitness = fitness_before
    for day in week.week.days:
        fitness = averaged(fitness, math.fsum(loads.get(day, [])), FITNESS_DAYS)
    gain = fitness - fitness_before
    if gain > rule.value + ON_THE_BOUND:
        yield violation(
            "W-RAMP", "above_max", Where(week.week.first_day), measured=gain, bound=rule.value
        )


def _hours(week: PlannedWeek, limits: Limits) -> Iterator[Violation]:
    """W-HOURS: the week's planned time at most the athlete's weekly most, when they set one.

    measured and bound in hours.
    """
    if limits.weekly_minutes_max is None:
        return
    seconds = sum(session.seconds for session in week.sessions)
    if seconds > limits.weekly_minutes_max * 60:
        yield violation(
            "W-HOURS",
            "above_max",
            Where(week.week.first_day),
            measured=seconds / SECONDS_IN_AN_HOUR,
            bound=limits.weekly_minutes_max / 60,
        )


def _cross_sport(week: PlannedWeek) -> Iterator[Violation]:
    """W-CROSS: in stage 2, at least one of the week's seven days has no key session.

    Pick 14: the rules about runs of spec 10.4 come with runs, in stage 3.
    Checked always, whatever the methodology names.
    """
    with_key = {session.day for session in week.sessions if session.key}
    without = sum(day not in with_key for day in week.week.days)
    if without < DAYS_WITHOUT_KEY_MIN:
        yield violation(
            "W-CROSS",
            "no_day_without_key",
            Where(week.week.first_day),
            measured=without,
            bound=DAYS_WITHOUT_KEY_MIN,
        )


def validate_week(week: PlannedWeek, context: WeekContext) -> list[Violation]:
    """Every W-* violation of the week, in the order of the table of 11.1, then by where."""
    phase = context.methodology.phase(week.phase)
    found = [
        *_distribution(week, phase),
        *_key_sessions(week, phase),
        *_spacing(week, phase, context.before),
        *_hard_days(week, phase, context.before),
        *_ramp(week, phase, context.fitness_before),
        *_hours(week, context.limits),
        *_cross_sport(week),
    ]
    return in_order(found)
