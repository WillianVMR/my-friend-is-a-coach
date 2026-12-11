"""The checks of one planned week: the W-* and S-* invariants of spec 11.1.

`validate_week` runs every check and returns every violation, in the order of
the table of 11.1, then by where (`app.validation.violation`). It never raises
on a week the model let through.

Every bound is read from the merged view of the week's phase (spec 9.2,
11.1); a rule that phase does not name is not checked. A comparison of floats
allows `ON_THE_BOUND`, so that a value on a bound on paper is on it in
floating point too.

What the spec left open was settled on 2026-12-03 (step 9 of stage 2), and
spec 11.1 says each check, and which points the athlete decided.
"""

import math
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from typing import get_args

from app.athlete.availability import Limits, Window
from app.athlete.bricks import kind_of
from app.athlete.fitness import FITNESS_DAYS, averaged
from app.methodology.loader import LoadedMethodology
from app.methodology.primitives import (
    KeyBikePowerSessionsOnTrainer,
    MaxFitnessRampPerWeek,
    MaxHardDaysInRow,
    MaxSessionsPerDay,
    MinHoursBetweenKeySessions,
)
from app.methodology.schema import FillTemplate, Methodology, Sport
from app.planner.doubles import double_days, is_threshold
from app.planner.events import after_an_a_event, event_days, keys_given_up, light_days
from app.planner.model import (
    SECONDS_IN_A_DAY,
    Anchor,
    EventDay,
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    PlannedWeek,
    flat_steps,
)
from app.planner.shares import shares_against
from app.planner.targets import hr_ceiling_beats, resolve, seconds_by_distance
from app.planner.zones import ZONES, TimeInZones, time_in_zones

# How far a float may be past a bound and still be on it: defined beside what a
# violation holds, and named here too, where the checks and their callers read it.
from app.validation.violation import ON_THE_BOUND as ON_THE_BOUND
from app.validation.violation import StepPlace, Violation, Where, in_order, violation

# The default most sessions on a day, spec 10.4: a methodology or the athlete
# may only lower it (spec 3.3).
DEFAULT_SESSIONS_PER_DAY_MAX = 2

# W-CROSS: at least this many days of the week without a key session (spec 10.4).
DAYS_WITHOUT_KEY_MIN = 1
# W-CROSS: no key run within this many hours after a key ride, start to start
# (spec 10.4). A default of the spec; no methodology file tightens it yet.
KEY_RUN_AFTER_KEY_RIDE_HOURS_MIN = 24
# W-CROSS: the sports that never share a day (spec 10.4 read literally, bricks
# aside): a day holds a ride or a run, not both; only a swim may share a day with
# either. The week builder plans its easy sessions by it too.
NEVER_ON_ONE_DAY: frozenset[Sport] = frozenset({"bike", "run"})

# The sane bounds of a resolved target (S-TARGET), both ends included. 2,000 W
# and 30 bpm are the numbers the stream checks of spec 7.4 use for a power and
# a heart rate no rider produces; 1 W and 250 bpm close the ranges.
WATTS_MIN = 1
WATTS_MAX = 2_000
BEATS_MIN = 30
BEATS_MAX = 250
# A run's pace in seconds per kilometre, from 2:00/km to 20:00/km, and a swim's
# in seconds per 100 m, from 0:40 to 10:00. Defaults with no source: a ruling
# of step 6 of stage 3, which the athlete approved with the step's plan on
# 2026-12-06 and has not reviewed as numbers (R9).
RUN_PACE_MIN = 120
RUN_PACE_MAX = 1_200
SWIM_PACE_MIN = 40
SWIM_PACE_MAX = 600


@dataclass(frozen=True)
class _TargetBounds:
    """What S-TARGET reads by anchor: the word its cases are named by, and the sane bounds."""

    word: str
    least: int
    most: int


_TARGET_BOUNDS: dict[Anchor, _TargetBounds] = {
    "ftp": _TargetBounds("watts", WATTS_MIN, WATTS_MAX),
    "lthr": _TargetBounds("beats", BEATS_MIN, BEATS_MAX),
    "threshold_pace": _TargetBounds("run_pace", RUN_PACE_MIN, RUN_PACE_MAX),
    "css": _TargetBounds("swim_pace", SWIM_PACE_MIN, SWIM_PACE_MAX),
}


def target_bounds(anchor: Anchor) -> tuple[int, int]:
    """The sane bounds of a resolved target against `anchor`, both ends included: the least
    and the most S-TARGET holds a resolved number to (`_TARGET_BOUNDS`). The coach's
    written sessions are refused outside them (`app.planner.written`), from this one
    table."""
    bounds = _TARGET_BOUNDS[anchor]
    return bounds.least, bounds.most


SECONDS_IN_AN_HOUR = 3_600
DAYS_IN_A_WEEK = 7
SECONDS_IN_A_MINUTE = 60

# Easy sessions are planned in steps of five minutes, in seconds. The week
# builder plans by it (`app.planner.fill`, which names it too), and W-EVENT reads
# the least the builder gives a slot (`easy_least`).
STEP = 300


def easy_least(template: FillTemplate) -> int:
    """The least the week builder gives a slot of the fill template: its `duration.min`
    rounded up to a `STEP`.

    The builder's slots take it (`app.planner.fill._fit`), and W-EVENT holds a
    session on a lighter day to it: one function, so the two cannot differ.
    """
    return math.ceil(template.duration.min / STEP) * STEP


def after_a_long_ride(day: date, long_ride_days: Collection[date]) -> bool:
    """Whether `day` is the calendar day after one of `long_ride_days`: where W-CROSS
    allows no long run (spec 10.4). The week builder leaves such a day to other
    sessions when it chooses where the long run goes."""
    return day - timedelta(days=1) in long_ride_days


def long_key_ids(phase: Methodology) -> frozenset[str]:
    """The ids of the phase's key templates marked `long` (long distance, stage 3): a key
    session of one of them is its sport's long session of the week (`is_long`). Empty for
    a phase that marks none, as every phase of the three shipped files."""
    return frozenset(one.id for one in phase.key_sessions.templates if one.long)


def is_long(session: PlannedSession, long_ids: Collection[str]) -> bool:
    """Whether the session is its sport's long session of the week: an easy session whose
    reason is `long`, or a key session of a template marked long (`long_key_ids`; long
    distance, stage 3). The one reading of "the long session" that W-CROSS and the week
    builder share; with `long_ids` empty, a session whose reason is `long`, as before."""
    return session.reason == "long" or (session.key and session.template_id in long_ids)


def long_sports(sessions: Iterable[PlannedSession], long_ids: Collection[str]) -> frozenset[Sport]:
    """The sports of the sessions that are their sport's long session (`is_long`)."""
    return frozenset(one.sport for one in sessions if is_long(one, long_ids))


def long_session_sessions_min(share: float) -> int:
    """The fewest sessions of a sport for which W-LONG checks a long session's share.

    With n sessions the longest is at least the week's time over n, so no week
    of fewer than 1 / share sessions could keep every session within the share,
    however even (spec 11.1). The allowance keeps a share whose inverse is
    whole on paper, such as 0.25, at that whole number in floating point too.
    """
    return math.ceil(1 / share - ON_THE_BOUND)


@dataclass(frozen=True)
class WeekContext:
    """What a week is checked against, besides the week itself.

    `windows` holds each day's windows as they hold that day, the template's
    or an override's; a day missing from it has none. `fitness_before` is the
    fitness of the day before the week (spec 8.6). `before` holds the planned
    sessions of the week before, which the checks that run across a Monday
    (W-SPACING, W-HARDROW, W-CROSS) look back on and never report on their own. A
    session of `before` dated on or after the week's Monday is not of the week
    before and is ignored (spec 11.1). `planned_days` is how many of the week's
    days, from its Monday, the plan plans: seven, except in the week of an
    event, which plans only the days before it (spec 10.2). A week of fewer is
    not held to the least of key sessions (W-KEYS), and no other check reads it.
    `events` are the events near the week, by their day (`EventDay`, step 15 of
    stage 3, part 2), which W-KEYS, W-HARDROW and W-EVENT read through
    `app.planner.events`; with none every check is what it was before them.
    """

    methodology: LoadedMethodology
    windows: Mapping[date, Sequence[Window]]
    limits: Limits
    fitness_before: float
    before: Sequence[PlannedSession] = ()
    planned_days: int = 7
    events: tuple[EventDay, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.fitness_before, bool) or not math.isfinite(self.fitness_before):
            raise ValueError("the fitness before the week is a finite number")
        if (
            not isinstance(self.planned_days, int)
            or isinstance(self.planned_days, bool)
            or not 0 <= self.planned_days <= DAYS_IN_A_WEEK
        ):
            raise ValueError("the planned days are a whole number from 0 to 7")
        if not isinstance(self.events, tuple) or not all(
            isinstance(one, EventDay) for one in self.events
        ):
            raise ValueError("the events are a tuple of EventDay")


def _absolute_seconds(day: date, seconds: int) -> int:
    """Seconds from a fixed origin on the athlete's clock: plain clock arithmetic, no zone."""
    return day.toordinal() * SECONDS_IN_A_DAY + seconds


def _start(session: PlannedSession) -> int:
    return _absolute_seconds(session.day, session.start_seconds)


def _end(session: PlannedSession) -> int:
    return _absolute_seconds(session.day, session.end_seconds)


def _session_key(session: PlannedSession) -> tuple[int, int, str]:
    # Sessions in time order, the same whatever order they were given in. A session
    # the coach wrote has no template id and sorts as the empty one.
    return (_start(session), _end(session), session.template_id or "")


def _at(week: PlannedWeek, session: PlannedSession) -> Where:
    return Where(week.week.first_day, session.day, session.start)


def _is_hard(session: PlannedSession) -> bool:
    zones = time_in_zones(session.steps)
    return zones.moderate + zones.high > 0


# --- the week ---------------------------------------------------------------------------


def _distribution(week: PlannedWeek, phase: Methodology) -> Iterator[Violation]:
    """W-DIST: each zone's share of the week's planned time within its min and max.

    Time counts by intensity, step by step, each step in the zone of the
    middle of its target range (spec 8.1, `app.planner.zones`). A week with
    no planned time has nothing to check. A week strictly under
    `short_week.under` is short (spec 11.1: a week of exactly `under` is not),
    and a zone may then miss its min or max by `short_week.tolerance` of
    time: its seconds within min x total - tolerance and max x total +
    tolerance. One violation per zone and side; measured is the share, the
    bound the min or max share.

    Whether a zone is within is asked of `app.planner.shares.shares_against`,
    which the screens ask too, so that there is one rule (a ruling of step 12).
    """
    seconds = dict.fromkeys(ZONES, 0)
    for session in week.sessions:
        in_zones = time_in_zones(session.steps)
        for zone in ZONES:
            seconds[zone] += in_zones.seconds(zone)
    shares = shares_against(
        TimeInZones(low=seconds["low"], moderate=seconds["moderate"], high=seconds["high"]),
        phase.intensity_distribution,
    )
    if shares is None:
        return
    where = Where(week.week.first_day)
    for one in shares:
        if one.below_min:
            yield violation(
                "W-DIST", f"{one.zone}_below_min", where, measured=one.share, bound=one.min
            )
        if one.above_max:
            yield violation(
                "W-DIST", f"{one.zone}_above_max", where, measured=one.share, bound=one.max
            )


def _key_sessions(
    week: PlannedWeek, phase: Methodology, planned_days: int, events: Sequence[EventDay]
) -> Iterator[Violation]:
    """W-KEYS: the week's key sessions within `per_week.min..max`, and per sport at most
    `per_sport_max`.

    A sport `per_sport_max` does not name may have no key session: the file's
    own check that `per_week.max` is reachable counts it as zero. A week that
    plans fewer than seven days, the week of an event, is not held to the
    least: an event on a Monday makes a week of no session, and that is no
    fault. The most holds in every week.

    For a phase whose file plans double threshold days (`app.planner.doubles`),
    a double day counts once in the week's key sessions, for `below_min` and
    `above_max` alike, and once for each sport it holds in that sport's count,
    for `<sport>_above_max`: a day of two rides is one ride, a day of a swim and
    a run is one swim and one run (double-threshold days of stage 3). A phase
    without the block counts every key session, as before.

    The overall count is the week's key sessions and the B and C events on its
    days, each of which stands for a key session (`keys_given_up`; the athlete,
    2026-12-08, step 15 of stage 3): `below_min` and `above_max` read it, and it
    is their measured. An A event is not counted. The per sport counts read no
    event: an event is of no one sport here. `above_max` is reported only when
    the week holds a key session: a week whose events alone are above the most
    has nothing it could give up (a ruling of the checker, 2026-12-09).

    A week that comes after an A event (`after_an_a_event`, whatever its kind) needs
    no key session and is not held to the least: it holds easy sessions only, and a
    key session there is W-EVENT's `key_after_a_event` (the athlete's answer of
    2026-12-10, step 17 of stage 3). The most and the per sport counts hold as before.
    """
    keys = [session for session in week.sessions if session.key]
    doubles = double_days(week.sessions, phase)
    # A double day's second session is taken out of the count; of a day of two
    # sports, its sport is counted back in below.
    seconds = {id(second) for _, second in doubles.values()}
    counted = [session for session in keys if id(session) not in seconds]
    by_sport = [session.sport for session in counted] + [
        second.sport for first, second in doubles.values() if second.sport != first.sport
    ]
    count = len(counted) + keys_given_up(events, week.week.days)
    bounds = phase.key_sessions
    where = Where(week.week.first_day)
    if (
        planned_days == DAYS_IN_A_WEEK
        and not after_an_a_event(events, week.week)
        and count < bounds.per_week.min
    ):
        yield violation("W-KEYS", "below_min", where, measured=count, bound=bounds.per_week.min)
    if keys and count > bounds.per_week.max:
        yield violation("W-KEYS", "above_max", where, measured=count, bound=bounds.per_week.max)
    sports: tuple[Sport, ...] = get_args(Sport)
    for sport in sports:
        count_of_sport = by_sport.count(sport)
        most = bounds.per_sport_max.get(sport, 0)
        if count_of_sport > most:
            yield violation(
                "W-KEYS", f"{sport}_above_max", where, measured=count_of_sport, bound=most
            )


def _spacing(
    week: PlannedWeek, phase: Methodology, before: Sequence[PlannedSession]
) -> Iterator[Violation]:
    """W-SPACING: at least `min_hours_between_key_sessions` between neighbouring key sessions.

    Spec 11.1: the key sessions of the week before and of the week, in time
    order; between each pair of neighbours, start to start on the athlete's
    clock, plain clock arithmetic with no time zone. The violation is at the
    later session; a pair wholly in the week before is not reported.

    For a phase whose file plans double threshold days (`app.planner.doubles`),
    the second session of every double day, of the week and of the week before,
    is taken out before the pairs are made: a double day is one unit, measured
    from the start of its first session both ways, and its second session is in
    no pair and never the place of a violation (double-threshold days of stage
    3). A day of more than two key sessions, or of two that are not both
    threshold, is no double day, and each of its key sessions stays in the
    pairs. A phase without the block pairs every key session, as before.
    """
    rule = phase.constraint(MinHoursBetweenKeySessions)
    if rule is None:
        return
    seconds = {
        id(second)
        for _, second in (
            *double_days(week.sessions, phase).values(),
            *double_days(before, phase).values(),
        )
    }
    in_week = [
        (session, True) for session in week.sessions if session.key and id(session) not in seconds
    ]
    looked_back = [
        (session, False) for session in before if session.key and id(session) not in seconds
    ]
    ordered = sorted(in_week + looked_back, key=lambda pair: _session_key(pair[0]))
    for (earlier, _), (later, later_in_week) in pairwise(ordered):
        hours = (_start(later) - _start(earlier)) / SECONDS_IN_AN_HOUR
        if later_in_week and hours < rule.value - ON_THE_BOUND:
            yield violation(
                "W-SPACING", "too_close", _at(week, later), measured=hours, bound=rule.value
            )


def _double_days(week: PlannedWeek, phase: Methodology) -> Iterator[Violation]:
    """W-DOUBLE: the week's days of two or more key sessions, for a phase that plans
    double threshold days (double-threshold days of stage 3, spec 9.5, R77).

    Checked only when the phase's file has a `double_days` block; otherwise it
    finds nothing. Only the week's own days are judged: a double day of the week
    before is never reported. A double day is what `app.planner.doubles` says it
    is, a day of exactly two key sessions, both threshold. Five cases:

    - `more_than_two`: a day holds more than two key sessions. Placed at the
      day's third key session in time order and at each after it; measured is
      the day's key sessions, the bound two.
    - `not_threshold`: a day holds exactly two key sessions and one is not a
      threshold session. Placed at each of the day's key sessions that is not
      one; no number.
    - `above_first_level`: a session of a double day has a level above its
      template's first, a level index above 0. Placed at that session; no
      number.
    - `too_soon_after_first`: on a double day the second session starts less
      than `hours_between_min` hours after the first ends, on the athlete's
      clock with no time zone. Placed at the second session; measured is those
      hours, the bound `hours_between_min`.
    - `too_many_days`: the week holds more double days than `per_week_max`.
      Placed at the week; measured is the week's double days, the bound
      `per_week_max`.
    """
    block = phase.key_sessions.double_days
    if block is None:
        return
    keys: dict[date, list[PlannedSession]] = defaultdict(list)
    for session in sorted(week.sessions, key=_session_key):
        if session.key:
            keys[session.day].append(session)
    for day in sorted(keys):
        of_day = keys[day]
        if len(of_day) > 2:
            for session in of_day[2:]:
                yield violation(
                    "W-DOUBLE",
                    "more_than_two",
                    _at(week, session),
                    measured=len(of_day),
                    bound=2,
                )
        elif len(of_day) == 2:
            for session in of_day:
                if not is_threshold(session):
                    yield violation("W-DOUBLE", "not_threshold", _at(week, session))
    doubles = double_days(week.sessions, phase)
    for first, second in doubles.values():
        for session in (first, second):
            if session.level is not None and session.level > 0:
                yield violation("W-DOUBLE", "above_first_level", _at(week, session))
        hours = (_start(second) - _end(first)) / SECONDS_IN_AN_HOUR
        if hours < block.hours_between_min - ON_THE_BOUND:
            yield violation(
                "W-DOUBLE",
                "too_soon_after_first",
                _at(week, second),
                measured=hours,
                bound=block.hours_between_min,
            )
    if len(doubles) > block.per_week_max:
        yield violation(
            "W-DOUBLE",
            "too_many_days",
            Where(week.week.first_day),
            measured=len(doubles),
            bound=block.per_week_max,
        )


def _hard_days(
    week: PlannedWeek,
    phase: Methodology,
    before: Sequence[PlannedSession],
    events: Sequence[EventDay],
) -> Iterator[Violation]:
    """W-HARDROW: at most `max_hard_days_in_row` hard calendar days in a row.

    Spec 11.1: a day is hard when a session on it has any second in moderate or
    high, key or not. Runs of hard days run across the week before and the
    week. The day of every event, A, B or C, is a hard day too, before the
    week, in it or after it (`event_days`; the athlete, 2026-12-08, step 15 of
    stage 3).

    A run longer than the most is reported once:

    1. at its first day in the week, beyond the most counted from the run's
       first day, that holds a hard session;
    2. when there is none, at its last day in the week that holds a hard
       session;
    3. when the run holds no hard session in the week, it is not reported:
       nothing in the week could change it.

    Without events every hard day holds a hard session, and every one is in
    the week before or the week, so a run that reaches the week reaches it
    before its days beyond the most end: rule 1 is the rule of stage 2, and
    rules 2 and 3 never report anything. Measured is the run's length, as far
    as the two weeks and the events show it. A run that holds an event's day
    is `too_many_beside_event`, any other `too_many_in_row`.
    """
    rule = phase.constraint(MaxHardDaysInRow)
    if rule is None:
        return
    with_session = {session.day for session in (*before, *week.sessions) if _is_hard(session)}
    of_events = event_days(events)
    hard = with_session | of_events
    one_day = timedelta(days=1)
    for first in sorted(hard):
        if first - one_day in hard:
            continue  # not the start of a run
        run = [first]
        while run[-1] + one_day in hard:
            run.append(run[-1] + one_day)
        if len(run) <= rule.value:
            continue
        in_week = [
            day
            for day in run
            if week.week.first_day <= day <= week.week.last_day and day in with_session
        ]
        beyond = [day for day in in_week if day in run[rule.value :]]
        if beyond:
            at = beyond[0]
        elif in_week:
            at = in_week[-1]
        else:
            continue
        beside_event = any(day in of_events for day in run)
        yield violation(
            "W-HARDROW",
            "too_many_beside_event" if beside_event else "too_many_in_row",
            Where(week.week.first_day, at),
            measured=len(run),
            bound=rule.value,
        )


def _ramp(week: PlannedWeek, phase: Methodology, fitness_before: float) -> Iterator[Violation]:
    """W-RAMP: the week's projected gain of fitness at most `max_fitness_ramp_per_week`.

    Spec 11.1: from the fitness of the day before, step through the week's seven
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


def _cross_sport(
    week: PlannedWeek, before: Sequence[PlannedSession], phase: Methodology
) -> Iterator[Violation]:
    """W-CROSS: the cross-sport rules of spec 10.4, checked always, whatever the
    methodology names. Four cases:

    - `no_day_without_key`: at least one of the week's seven days has no key
      session. Measured is the days without one, the bound
      `DAYS_WITHOUT_KEY_MIN`; placed at the week.
    - `key_run_after_key_ride`: a key run starts at least
      `KEY_RUN_AFTER_KEY_RIDE_HOURS_MIN` hours after the start of the latest key
      ride that starts at or before it, start to start on the athlete's clock with
      no time zone, as W-SPACING measures. The key rides of the week before are
      looked back on; only a run of the week is reported, each once. Measured is
      those hours; placed at the run.
    - `long_run_after_long_ride`: a long run is not on the calendar day after a
      day with a long ride, a long ride on the Sunday of the week before
      included. No number; placed at the long run. The rule is unchanged by
      bricks: it reads only a run whose reason is `long`, so a brick's run that
      is not the week's long run is not held by it (the brick step of stage 3,
      as the athlete approved its plan on 2026-12-07). A key session of a
      template the week's phase marks `long` is its sport's long session too
      (`is_long`, long distance, stage 3), a session of the week before read by
      the week's own phase: a phase that marks none is judged as before.
    - `ride_and_run_same_day`: no day of the week holds both a ride and a run;
      only a swim may share a day with either (spec 10.4 read literally,
      approved by the athlete on 2026-12-07). A brick is the exception, as the
      athlete approved with the plan of the brick step that day: a day whose
      rides and runs are all legs of its brick (`brick` set) is not reported;
      one with a ride or a run that is no leg is. Whether the legs make a brick
      is S-BRICK's. No number; placed at the day, once.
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
    in_week = sorted(week.sessions, key=_session_key)
    every = [*before, *in_week]
    key_ride_starts = sorted(
        _start(session) for session in every if session.sport == "bike" and session.key
    )
    long_ids = long_key_ids(phase)
    long_ride_days = {
        session.day for session in every if session.sport == "bike" and is_long(session, long_ids)
    }
    for run in in_week:
        if run.sport != "run":
            continue
        if run.key:
            earlier = [start for start in key_ride_starts if start <= _start(run)]
            if earlier:
                hours = (_start(run) - earlier[-1]) / SECONDS_IN_AN_HOUR
                if hours < KEY_RUN_AFTER_KEY_RIDE_HOURS_MIN - ON_THE_BOUND:
                    yield violation(
                        "W-CROSS",
                        "key_run_after_key_ride",
                        _at(week, run),
                        measured=hours,
                        bound=KEY_RUN_AFTER_KEY_RIDE_HOURS_MIN,
                    )
        if is_long(run, long_ids) and after_a_long_ride(run.day, long_ride_days):
            yield violation("W-CROSS", "long_run_after_long_ride", _at(week, run))
    sports_of: dict[date, set[Sport]] = defaultdict(set)
    not_legs: dict[date, set[Sport]] = defaultdict(set)
    for session in in_week:
        sports_of[session.day].add(session.sport)
        if session.brick is None:
            not_legs[session.day].add(session.sport)
    for day in week.week.days:
        all_legs = not (not_legs[day] & NEVER_ON_ONE_DAY)
        if NEVER_ON_ONE_DAY.issubset(sports_of[day]) and not all_legs:
            yield violation("W-CROSS", "ride_and_run_same_day", Where(week.week.first_day, day))


def _long_session(week: PlannedWeek, phase: Methodology) -> Iterator[Violation]:
    """W-LONG: no session that is not a key session above its sport's `max_share_of_week`.

    For each sport the phase names in `fill_sessions.long_session`, over the
    week's sessions of that sport: each one that is not a key session lasts at
    most share x their total seconds. Checked only when the week has at least
    `long_session_sessions_min(share)` sessions of the sport, since with fewer
    no week could meet it. Each session above it is reported, in time order;
    measured is its share of the sport's time, the bound the share.
    """
    for sport, long in phase.fill_sessions.long_session.items():
        of_sport = sorted(
            (session for session in week.sessions if session.sport == sport), key=_session_key
        )
        share = long.max_share_of_week
        if len(of_sport) < long_session_sessions_min(share):
            continue
        total = sum(session.seconds for session in of_sport)
        for session in of_sport:
            if not session.key and session.seconds > share * total + ON_THE_BOUND:
                yield violation(
                    "W-LONG",
                    "above_max",
                    _at(week, session),
                    measured=session.seconds / total,
                    bound=share,
                )


def _lighter_days(
    week: PlannedWeek, phase: Methodology, events: Collection[EventDay]
) -> Iterator[Violation]:
    """W-EVENT: the lighter days before a B event hold no key session, no brick and no
    session longer than its easy template's least (step 15 of stage 3, decided by the
    athlete on 2026-12-08).

    For every session of the week on a lighter day (`light_days`):

    - a key session is `key_on_light_day`, at the session;
    - a leg of a brick (`brick` set) makes its day `brick_on_light_day`, once a
      day, at the day's first leg by start; a key leg is still
      `key_on_light_day`'s too, and no leg is held to a length;
    - any other session is `longer_than_least` when it lasts longer than the
      least the builder gives a slot of its template (`easy_least`), the fill
      template of the week's phase with its id, sport and environment.
      Measured is its seconds, the bound that least, whole seconds compared
      exactly. A session of no such template, which neither the builder nor an
      edit makes (both make every session that is not key from one), or one the
      coach wrote (step C4 of the coach), is held to nothing here, as S-LENGTH
      holds it to nothing.

    The first two have no number, as S-BRICK's `key_leg`. A session on a B or a
    C event's own day is S-WINDOW's (its day has no window), never W-EVENT's.
    """
    lighter = light_days(events)
    if not lighter:
        return
    templates = {(one.id, one.sport, one.environment): one for one in phase.fill_sessions.templates}
    with_a_leg: set[date] = set()
    for session in sorted(week.sessions, key=_session_key):
        if session.day not in lighter:
            continue
        if session.key:
            yield violation("W-EVENT", "key_on_light_day", _at(week, session))
        if session.brick is not None:
            if session.day not in with_a_leg:
                with_a_leg.add(session.day)
                yield violation("W-EVENT", "brick_on_light_day", _at(week, session))
            continue
        if session.key or session.template_id is None:
            continue
        template = templates.get((session.template_id, session.sport, session.environment))
        if template is None:
            continue
        least = easy_least(template)
        if session.seconds > least:
            yield violation(
                "W-EVENT",
                "longer_than_least",
                _at(week, session),
                measured=session.seconds,
                bound=least,
            )


def _after_an_a_event(week: PlannedWeek, events: Collection[EventDay]) -> Iterator[Violation]:
    """W-EVENT: the week after an A event holds no key session (the athlete's answer of
    2026-12-10, step 17 of stage 3).

    In a week that comes after an A event (`after_an_a_event`, whatever its kind, a
    taper week included), every key session is `key_after_a_event`, at the session,
    with no number; a marker goal's test is a key session here too. Any other week
    finds nothing.

    W-DIST is not loosened for such a week: a week of easy sessions only stops
    where the shares of time in the zones stop it, under 4 h on the Polarized
    file, short of its recovery load (the athlete, 2026-12-10: "Accept the
    lighter week").
    """
    if not after_an_a_event(events, week.week):
        return
    for session in sorted(week.sessions, key=_session_key):
        if session.key:
            yield violation("W-EVENT", "key_after_a_event", _at(week, session))


# --- sessions, days and steps -----------------------------------------------------------


def _window_key(window: Window) -> tuple[int, int]:
    return (
        window.start.hour * 3_600 + window.start.minute * 60 + window.start.second,
        window.end.hour * 3_600 + window.end.minute * 60 + window.end.second,
    )


def _inside(window: Window, session: PlannedSession) -> bool:
    """S-WINDOW's rule of inside: the window's start at or before the session's start, and
    the session's end at or before the window's end. S-BRICK reads it too."""
    start, end = _window_key(window)
    return start <= session.start_seconds and session.end_seconds <= end


def _windows(week: PlannedWeek, windows: Mapping[date, Sequence[Window]]) -> Iterator[Violation]:
    """S-WINDOW: each session inside one window of its day that allows its sport; one
    session a window; no two sessions overlapping.

    Inside: the window's start at or before the session's start, and the
    session's end at or before the window's end, so a session that ends when
    its window ends is inside, one across two windows that touch is in
    neither, and one that passes midnight is in none. A window with `sports`
    None allows any sport. In each window the sessions after the first by
    start are reported, but for the legs of a brick: a leg (`brick` set) after
    only legs in its window is not reported, so the legs of a day's brick may
    share a window with each other, while a session that is no leg sharing a
    window with a leg, and two that are no leg, are still reported (the brick
    step of stage 3, as the athlete approved its plan on 2026-12-07). Two
    sessions that overlap in time are reported at the later, in windows or out
    of them, legs too; one that ends when the next starts does not overlap it.
    """
    sessions = sorted(week.sessions, key=_session_key)
    held: dict[tuple[date, tuple[int, int]], list[PlannedSession]] = defaultdict(list)
    for session in sessions:
        day_windows = sorted(windows.get(session.day, ()), key=_window_key)
        if not day_windows:
            yield violation("S-WINDOW", "no_window_that_day", _at(week, session))
            continue
        around = [one for one in day_windows if _inside(one, session)]
        if not around:
            yield violation("S-WINDOW", "outside_window", _at(week, session))
            continue
        allowing = [one for one in around if one.sports is None or session.sport in one.sports]
        if not allowing:
            yield violation("S-WINDOW", "sport_not_allowed", _at(week, session))
            continue
        held[(session.day, _window_key(allowing[0]))].append(session)
    for in_window in held.values():
        for index, session in enumerate(in_window[1:], start=1):
            legs_only = session.brick is not None and all(
                one.brick is not None for one in in_window[:index]
            )
            if not legs_only:
                yield violation("S-WINDOW", "window_shared", _at(week, session))
    latest_end: int | None = None
    for session in sessions:
        if latest_end is not None and _start(session) < latest_end:
            yield violation("S-WINDOW", "overlap", _at(week, session))
        latest_end = _end(session) if latest_end is None else max(latest_end, _end(session))


def _bricks(week: PlannedWeek, windows: Mapping[date, Sequence[Window]]) -> Iterator[Violation]:
    """S-BRICK: a day's brick is legs back to back in one window, in race order, alone.

    The brick step of stage 3, as the athlete approved its plan on 2026-12-07
    (`app.athlete.bricks`). A day with at least one session whose `brick` is
    set has a brick: its legs are those sessions, in order of their place. Six
    cases, none with a number:

    - `legs_misnumbered`: the places are not 1 to n, each once, with n at least
      two. Placed at the day. When it is found, the two cases that read the
      legs' order, `unknown_kind` and `not_back_to_back`, are not checked on
      that day; the others are.
    - `unknown_kind`: the legs' sports, in order of place, are no kind of
      `BRICKS` (`kind_of`). Placed at the day.
    - `not_back_to_back`: a leg after the first does not start exactly when the
      leg before it ends, on the athlete's clock: no transition time is planned.
      Placed at that leg.
    - `key_leg`: a leg is a key session. Placed at the leg.
    - `not_one_window`: no window of the day holds every leg, by S-WINDOW's rule
      of inside (`_inside`). Placed at the day. A day with no window is
      S-WINDOW's to report (`no_window_that_day`), and not reported here.
    - `not_alone`: the day holds a session that is no leg. Placed at the day,
      once.
    """
    first_day = week.week.first_day
    for day in week.week.days:
        of_day = sorted((one for one in week.sessions if one.day == day), key=_session_key)
        legs = sorted(
            (one for one in of_day if one.brick is not None),
            key=lambda one: (one.brick or 0, _session_key(one)),
        )
        if not legs:
            continue
        at_day = Where(first_day, day)
        places = [one.brick for one in legs]
        misnumbered = len(legs) < 2 or places != list(range(1, len(legs) + 1))
        if misnumbered:
            yield violation("S-BRICK", "legs_misnumbered", at_day)
        else:
            if kind_of([one.sport for one in legs]) is None:
                yield violation("S-BRICK", "unknown_kind", at_day)
            for earlier, later in pairwise(legs):
                if _start(later) != _end(earlier):
                    yield violation("S-BRICK", "not_back_to_back", _at(week, later))
        for one in legs:
            if one.key:
                yield violation("S-BRICK", "key_leg", _at(week, one))
        day_windows = windows.get(day, ())
        if day_windows and not any(
            all(_inside(window, one) for one in legs) for window in day_windows
        ):
            yield violation("S-BRICK", "not_one_window", at_day)
        if len(legs) < len(of_day):
            yield violation("S-BRICK", "not_alone", at_day)


def sessions_per_day_max(phase: Methodology, limits: Limits) -> int:
    """The most sessions a day may hold: the lowest of the athlete's limit, the phase's
    `max_sessions_per_day` when it names one, and the default of spec 10.4, two
    (spec 3.3). S-DAYMAX holds a day to it, and the week builder plans by it.
    """
    rule = phase.constraint(MaxSessionsPerDay)
    limits_of_a_day = [limits.max_sessions_per_day, DEFAULT_SESSIONS_PER_DAY_MAX]
    if rule is not None:
        limits_of_a_day.append(rule.value)
    return min(limits_of_a_day)


def _day_max(week: PlannedWeek, phase: Methodology, limits: Limits) -> Iterator[Violation]:
    """S-DAYMAX: sessions on a day at most `sessions_per_day_max`.

    A day's brick counts as one session: the day's count is its sessions that
    are no leg, plus one when it has any leg (`brick` set), as the athlete
    approved with the plan of the brick step of stage 3 on 2026-12-07.
    """
    most = sessions_per_day_max(phase, limits)
    per_day: dict[date, int] = defaultdict(int)
    with_legs: set[date] = set()
    for session in week.sessions:
        if session.brick is None:
            per_day[session.day] += 1
        elif session.day not in with_legs:
            with_legs.add(session.day)
            per_day[session.day] += 1
    for day in week.week.days:
        if per_day[day] > most:
            yield violation(
                "S-DAYMAX",
                "above_max",
                Where(week.week.first_day, day),
                measured=per_day[day],
                bound=most,
            )


def _environment(week: PlannedWeek, phase: Methodology) -> Iterator[Violation]:
    """S-ENV: key bike sessions above low on the trainer by power; outdoor rides by heart rate.

    With `key_bike_power_sessions_on_trainer` named: a key bike session whose
    category is not low is on the trainer, and every step of it is against
    FTP. Always (spec 10.5, D3): every step of an outdoor bike session is
    against LTHR.
    """
    on_trainer = phase.constraint(KeyBikePowerSessionsOnTrainer) is not None
    for session in sorted(week.sessions, key=_session_key):
        steps = flat_steps(session.steps)
        if session.sport != "bike":
            continue
        if on_trainer and session.key and session.category != "low":
            if session.environment != "trainer":
                yield violation("S-ENV", "key_not_on_trainer", _at(week, session))
            if any(one.anchor != "ftp" for one in steps):
                yield violation("S-ENV", "key_not_by_power", _at(week, session))
        if session.environment == "outdoor" and any(one.anchor != "lthr" for one in steps):
            yield violation("S-ENV", "outdoor_not_by_heart_rate", _at(week, session))


def _length(week: PlannedWeek, phase: Methodology) -> Iterator[Violation]:
    """S-LENGTH: a session of one of the phase's fill templates lasts within its `duration`.

    A session whose `template_id` is the id of a fill template of the week's
    phase lasts at least the template's `duration.min` and at most its
    `duration.max`, whole seconds compared exactly, both ends included (spec
    9.2, 11.1). Any other session, a key session, one made by hand or one the
    coach wrote (no template id), is not checked. Measured is the session's
    length, the bound the least or most, both in minutes.
    """
    templates = {template.id: template for template in phase.fill_sessions.templates}
    for session in sorted(week.sessions, key=_session_key):
        template = None if session.template_id is None else templates.get(session.template_id)
        if template is None:
            continue
        least, most = template.duration.min, template.duration.max
        if session.seconds < least:
            yield violation(
                "S-LENGTH",
                "below_min",
                _at(week, session),
                measured=session.seconds / SECONDS_IN_A_MINUTE,
                bound=least / SECONDS_IN_A_MINUTE,
            )
        if session.seconds > most:
            yield violation(
                "S-LENGTH",
                "above_max",
                _at(week, session),
                measured=session.seconds / SECONDS_IN_A_MINUTE,
                bound=most / SECONDS_IN_A_MINUTE,
            )


def _placed_steps(session: PlannedSession) -> Iterator[tuple[StepPlace, PlannedStep]]:
    """Each step once with its place: a repeat's steps by the repeat's place and their own."""
    for index, item in enumerate(session.steps):
        if isinstance(item, PlannedRepeat):
            for inner, one in enumerate(item.steps):
                yield (index, inner), one
        else:
            yield (index,), item


def _targets(week: PlannedWeek) -> Iterator[Violation]:
    """S-TARGET: each step's target derived from its session's snapshot and inside sane bounds.

    Spec 11.1: the snapshot holds the step's anchor's threshold; each resolved
    end equals what `app.planner.targets.resolve` gives; and the resolved
    numbers lie within the sane bounds of the anchor (`_TARGET_BOUNDS`):
    `WATTS_MIN..WATTS_MAX` for FTP, `BEATS_MIN..BEATS_MAX` for LTHR,
    `RUN_PACE_MIN..RUN_PACE_MAX` seconds per kilometre for threshold pace and
    `SWIM_PACE_MIN..SWIM_PACE_MAX` seconds per 100 m for CSS, checked whether
    or not the snapshot holds the threshold. A pace's smaller number is its
    faster end, so below the least is faster than the fastest.

    A swim step by distance, when the snapshot holds a CSS, lasts the seconds
    its metres take at its pace (`app.planner.targets.seconds_by_distance`);
    without a CSS, `threshold_missing` says all there is. A step inside a
    repeat is checked once, by its place.

    A step with a heart rate ceiling (spec 9.5; the Norwegian step of stage 3),
    after the step's own checks: its beats are what
    `app.planner.targets.hr_ceiling_beats` gives for the session's sport and
    snapshot, None with None (`hr_ceiling_not_derived`), and a number of them
    lies within `BEATS_MIN..BEATS_MAX`, the sane bounds of a heart rate target
    (`hr_ceiling_below_min`, `hr_ceiling_above_max`). A ceiling with no beats
    against a snapshot without that LTHR is no violation.
    """
    for session in sorted(week.sessions, key=_session_key):
        for place, one in _placed_steps(session):
            where = Where(week.week.first_day, session.day, session.start, place)
            bounds = _TARGET_BOUNDS[one.anchor]
            unit = bounds.word
            derived = resolve(one.anchor, one.range, session.snapshot)
            low, high = one.resolved
            if derived is None:
                yield violation("S-TARGET", "threshold_missing", where)
            else:
                if low != derived[0]:
                    yield violation(
                        "S-TARGET", f"low_{unit}_not_derived", where, measured=low, bound=derived[0]
                    )
                if high != derived[1]:
                    yield violation(
                        "S-TARGET",
                        f"high_{unit}_not_derived",
                        where,
                        measured=high,
                        bound=derived[1],
                    )
            if low < bounds.least:
                yield violation(
                    "S-TARGET", f"{unit}_below_min", where, measured=low, bound=bounds.least
                )
            if high > bounds.most:
                yield violation(
                    "S-TARGET", f"{unit}_above_max", where, measured=high, bound=bounds.most
                )
            css = session.snapshot.css
            if one.metres is not None and css is not None:
                takes = seconds_by_distance(one.metres, one.range, css)
                if one.seconds != takes:
                    yield violation(
                        "S-TARGET", "seconds_not_derived", where, measured=one.seconds, bound=takes
                    )
            if one.hr_ceiling is not None:
                yield from _hr_ceiling(session, one.hr_ceiling, where)


def _hr_ceiling(
    session: PlannedSession, ceiling: PlannedHrCeiling, where: Where
) -> Iterator[Violation]:
    """S-TARGET of one step's heart rate ceiling: derived from the snapshot, within bounds."""
    beats = ceiling.beats
    derived = hr_ceiling_beats(session.sport, ceiling.below_lthr, session.snapshot)
    if beats != derived:
        both = beats is not None and derived is not None
        yield violation(
            "S-TARGET",
            "hr_ceiling_not_derived",
            where,
            measured=beats if both else None,
            bound=derived if both else None,
        )
    if beats is not None and beats < BEATS_MIN:
        yield violation("S-TARGET", "hr_ceiling_below_min", where, measured=beats, bound=BEATS_MIN)
    if beats is not None and beats > BEATS_MAX:
        yield violation("S-TARGET", "hr_ceiling_above_max", where, measured=beats, bound=BEATS_MAX)


def validate_week(week: PlannedWeek, context: WeekContext) -> list[Violation]:
    """Every W-* and S-* violation of the week, in the order of the table of 11.1, then by where."""
    phase = context.methodology.phase(week.phase)
    # Only the week before is looked back on (spec 11.1).
    before = [session for session in context.before if session.day < week.week.first_day]
    found = [
        *_distribution(week, phase),
        *_key_sessions(week, phase, context.planned_days, context.events),
        *_spacing(week, phase, before),
        *_double_days(week, phase),
        *_hard_days(week, phase, before, context.events),
        *_ramp(week, phase, context.fitness_before),
        *_hours(week, context.limits),
        *_cross_sport(week, before, phase),
        *_long_session(week, phase),
        *_lighter_days(week, phase, context.events),
        *_after_an_a_event(week, context.events),
        *_windows(week, context.windows),
        *_bricks(week, context.windows),
        *_day_max(week, phase, context.limits),
        *_environment(week, phase),
        *_length(week, phase),
        *_targets(week),
    ]
    return in_order(found)
