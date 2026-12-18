"""Where a week's easy sessions go and how long each is (spec 9.2, 10.2 item 5, 10.3, 10.5).

Pure functions. `slots_by_sport` finds, for each sport the week is planned for,
the windows an easy session of it may take, each with the fill template it
would be made of and the least and most it may last, in the order they are
filled: the long ride's first, then the long run's, then a slot at a time to
the sport furthest behind its share of the week (`SHARES`, or a week brief's
split, or the athlete's own). `fill_slots` is the bike's slots of a week planned for the bike alone,
the default. `allocate` lays an amount of one sport's easy training out over
the first of its slots, as few sessions as hold it, the long one as long as it
may be, or exactly as long as a week brief asks, and the rest even.
`fill_sessions` makes the sessions. How much easy training a week gets is the
caller's. A held brick's main leg is a slot too (`Slot.after`, `Slot.brick`), and
its other legs are `Leg`s (`app.planner.bricks`).

Every length is in whole seconds and a multiple of `STEP`: easy sessions are
planned in steps of five minutes.
"""

import functools
import math
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, time
from fractions import Fraction
from types import MappingProxyType
from typing import get_args

from app.athlete.availability import WEEKDAYS, Limits, Window, length_seconds
from app.athlete.bricks import BrickKind
from app.athlete.preferences import Preferences
from app.methodology.schema import Environment, FillTemplate, Methodology, Sport
from app.planner.model import PlannedSession, Snapshot
from app.planner.schedule import free_windows, kept_brick_days
from app.planner.sessions import can_resolve, fill_session
from app.validation.week import (
    NEVER_ON_ONE_DAY,
    ON_THE_BOUND,
    after_a_long_ride,
    easy_least,
    is_long,
    long_session_sessions_min,
    long_sports,
    sessions_per_day_max,
)

# Easy sessions are planned in steps of five minutes, in seconds: defined beside
# W-EVENT, which holds a session on a lighter day to the least a slot is given
# (`easy_least`), and named here, where the builder and its callers read it.
from app.validation.week import STEP as STEP

BIKE: Sport = "bike"
RUN: Sport = "run"
SWIM: Sport = "swim"
# Every sport, in the order a week's sports are given: bike, run, swim.
SPORTS: tuple[Sport, ...] = get_args(Sport)

# Each sport's share of a week's planned time, key sessions counted in their
# sport. When fewer sports are planned, the shares of those planned are rescaled
# to add up to one (`planned_shares`); rescaling changes no comparison made here.
# Defaults the athlete has not reviewed, read from no published
# source (spec R9). A week brief's split or the athlete's own split takes their
# place when there is one (`app.planner.week.WeekInputs`); an event's format
# changes none of them (decided by the athlete on 2026-12-08).
SHARES: dict[Sport, float] = {"bike": 0.50, "run": 0.30, "swim": 0.20}
# The shares as exact fractions, so that two sports equally behind tie exactly.
_EXACT_SHARES: dict[Sport, Fraction] = {
    sport: Fraction(str(share)) for sport, share in SHARES.items()
}


def planned_shares(sports: Iterable[Sport]) -> Mapping[Sport, Fraction]:
    """The shares a week of `sports` aims at with no brief: `SHARES` of those sports,
    rescaled exactly to add up to one, in the order bike, run, swim, read-only.
    `furthest_behind` reads them, so the two cannot differ. No sport is a ValueError
    (the week brief, stage 3)."""
    given = set(sports)
    chosen = tuple(sport for sport in SPORTS if sport in given)
    if not chosen:
        raise ValueError("shares are rescaled over one sport or more")
    return _rescaled(chosen)


@functools.cache
def _rescaled(chosen: tuple[Sport, ...]) -> Mapping[Sport, Fraction]:
    # Worked out once a set of sports: the week builder asks in its innermost loops.
    total = sum((_EXACT_SHARES[sport] for sport in chosen), Fraction(0))
    return MappingProxyType({sport: _EXACT_SHARES[sport] / total for sport in chosen})


# The sports whose first easy session is the week's long one, when the sport has
# two easy sessions or more. There is never a long swim.
LONG_SPORTS: frozenset[Sport] = frozenset({"bike", "run"})

# The environments of the easy runs and swims, in the order they are tried: a
# run outdoors, and on the treadmill only where no outdoor template fits; a
# swim in the pool alone, since open water is not planned yet. A ride goes
# where the athlete prefers first, then the other way (`fill_templates`).
RUN_FILL_ENVIRONMENTS: tuple[Environment, ...] = ("outdoor", "treadmill")
SWIM_FILL_ENVIRONMENTS: tuple[Environment, ...] = ("pool",)


@dataclass(frozen=True)
class Slot:
    """A window an easy session may take: its day, the template it would be made of, and
    the least and most it may last there, in seconds and multiples of `STEP`.

    `after` is how many seconds after its window's start the session starts, and
    `brick` its place among the legs of its day's brick, or None for a session
    that is no leg. Every slot but a brick's main leg starts when its window
    starts and is no leg (`app.planner.bricks`).
    """

    day: date
    window: Window
    template: FillTemplate
    least: int
    most: int
    after: int = 0
    brick: int | None = None


@dataclass(frozen=True)
class Leg:
    """A leg of a brick that is not its main one: its sport, the template it is made of,
    how long it lasts (the template's least rounded up to `STEP`) and its place among the
    brick's legs, from 1."""

    sport: Sport
    template: FillTemplate
    seconds: int
    brick: int


@dataclass(frozen=True)
class BrickSlots:
    """A brick of a day as the week builder plans it (`app.planner.bricks.brick_slots`):
    its main leg as a slot, of its window, and its other legs, those before the main leg
    and those after it, in race order."""

    day: date
    kind: BrickKind
    main: Slot
    before: tuple[Leg, ...]
    after: tuple[Leg, ...]

    @property
    def sport(self) -> Sport:
        """The main leg's sport."""
        return self.main.template.sport

    @property
    def legs(self) -> tuple[Leg, ...]:
        """The legs that are not the main one, in race order."""
        return (*self.before, *self.after)


def furthest_behind(
    seconds: Mapping[Sport, int],
    among: Iterable[Sport],
    shares: Mapping[Sport, Fraction] | None = None,
) -> Sport:
    """Of `among`, the sport furthest behind its share of the week: the lowest of its
    `seconds` over its share, a tie going to the earlier in the order bike, run, swim.
    `among` holds at least one sport, or ValueError.

    The shares are `SHARES` rescaled over `among` (`planned_shares`), which changes no
    comparison, unless `shares` gives them: a week brief's split
    (`app.planner.brief.shares`; the week brief, stage 3) or the athlete's own
    (`WeekInputs.shares`; events, stage 3). A sport of `among` that
    `shares` does not name, or names with a share that is not above 0, is a
    ValueError: the caller's fault, which the brief's check refuses first.
    """
    candidates = list(among)
    if shares is not None:
        of_sport: Mapping[Sport, Fraction] = shares
    else:
        # With no sport, `min` below says the sequence is empty.
        of_sport = planned_shares(candidates) if candidates else {}
    if shares is not None and any(
        sport not in shares or not shares[sport] > 0 for sport in candidates
    ):
        raise ValueError("a split gives every sport of the week a share above 0")
    return min(
        candidates,
        key=lambda sport: (
            Fraction(seconds.get(sport, 0)) / of_sport[sport],
            SPORTS.index(sport),
        ),
    )


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60 + moment.second


def _up(seconds: int) -> int:
    return math.ceil(seconds / STEP) * STEP


def _down(seconds: int) -> int:
    return seconds // STEP * STEP


def fill_templates(
    phase: Methodology, preferences: Preferences, snapshot: Snapshot, sport: Sport = BIKE
) -> list[FillTemplate]:
    """The phase's fill templates of the sport that the snapshot can resolve, in the order
    they are tried.

    A ride: those of the environment the athlete prefers first, then the others,
    each group in the file's order. A run or a swim: by the environments of
    `RUN_FILL_ENVIRONMENTS` or `SWIM_FILL_ENVIRONMENTS`, in that order, each
    group in the file's order; any other environment is not used.
    """
    usable = [
        one
        for one in phase.fill_sessions.templates
        if one.sport == sport and can_resolve(one, snapshot)
    ]
    if sport == BIKE:
        preferred = [one for one in usable if one.environment == preferences.easy_rides]
        return preferred + [one for one in usable if one.environment != preferences.easy_rides]
    environments = RUN_FILL_ENVIRONMENTS if sport == RUN else SWIM_FILL_ENVIRONMENTS
    return [one for environment in environments for one in usable if one.environment == environment]


def _fit(room: int, templates: Sequence[FillTemplate]) -> tuple[FillTemplate, int, int] | None:
    """The first template that fits `room` seconds, with its least and most there; None when
    none does.

    A template fits when its least, rounded up to a step (`easy_least`, which
    W-EVENT reads too), is at most the lower of `room` and its most, rounded down
    to a step. A slot (`_slot`) and a brick's main leg (`app.planner.bricks`)
    both ask it.
    """
    for template in templates:
        least = easy_least(template)
        most = _down(min(room, template.duration.max))
        if least <= most:
            return template, least, most
    return None


def _slot(day: date, window: Window, templates: Sequence[FillTemplate]) -> Slot | None:
    """The window as a slot of the first template that fits it (`_fit`), or None when none
    does."""
    found = _fit(length_seconds(window), templates)
    if found is None:
        return None
    template, least, most = found
    return Slot(day=day, window=window, template=template, least=least, most=most)


def later(moment: time, seconds: int) -> time:
    """The time `seconds` after `moment` on the same day; `moment` itself for 0."""
    if seconds == 0:
        return moment
    total = _seconds(moment) + seconds
    return time(total // 3_600, total % 3_600 // 60, total % 60)


def _largest(slot: Slot) -> tuple[int, int, int]:
    """The order of slots: the largest most first, then the earliest day, then the earliest
    start."""
    return (-slot.most, slot.day.toordinal(), _seconds(slot.window.start))


def _allows(window: Window, sport: Sport) -> bool:
    """Whether the window allows the sport: a window naming no sports allows any."""
    return window.sports is None or sport in window.sports


def _candidates(
    *,
    sport: Sport,
    phase: Methodology,
    days: Sequence[date],
    windows: Mapping[date, Sequence[Window]],
    keys: Sequence[PlannedSession],
    preferences: Preferences,
    snapshot: Snapshot,
) -> list[Slot]:
    """Every window of `days` an easy session of the sport may take, were it free: not on
    the rest day, holding no key session (a key session sits in the window of its day
    that starts when it starts), allowing the sport, and fitted by one of the sport's
    templates (`fill_templates`, `_slot`). Days in order, a day's windows as given."""
    templates = fill_templates(phase, preferences, snapshot, sport)
    found: list[Slot] = []
    if not templates:
        return found
    for day in days:
        if WEEKDAYS[day.weekday()] == preferences.rest_day:
            continue
        starts = {_seconds(one.start) for one in keys if one.day == day}
        for window in windows.get(day, ()):
            if not _allows(window, sport) or _seconds(window.start) in starts:
                continue
            slot = _slot(day, window, templates)
            if slot is not None:
                found.append(slot)
    return found


def _long_one(
    options: Sequence[Slot],
    days: Sequence[date],
    long_day: str | None,
    key_days: Collection[date],
    lighter: Collection[date] = (),
) -> Slot:
    """The long session's slot among `options`, which are not empty: the largest
    (`_largest`) on the long session's day when that day is planned and has one;
    otherwise the largest of all, and among equals one on a day without a key session
    before one on a day with one.

    A lighter day before a B event (`lighter`, none by default; step 15 of stage 3)
    is never the long session's day: the long session's day that is a lighter day
    counts as a day with no slot, and a slot on a lighter day is among the options
    only when every option is on one."""
    away = [one for one in options if one.day not in lighter] or list(options)
    long_days = [day for day in days if WEEKDAYS[day.weekday()] == long_day and day not in lighter]
    on_long_day = [one for one in away if one.day in long_days]
    if on_long_day:
        return min(on_long_day, key=_largest)
    return min(away, key=lambda one: (-one.most, one.day in key_days, *_largest(one)[1:]))


class _Taking:
    """What the slots taken so far leave: the windows taken, how many sessions each day
    holds and of which sports, and each sport's seconds."""

    def __init__(
        self,
        keys: Sequence[PlannedSession],
        most_a_day: int,
        legs: Sequence[Leg] = (),
    ) -> None:
        self.most_a_day = most_a_day
        self.windows: set[tuple[date, int]] = set()
        self.held: dict[date, int] = defaultdict(int)
        self.sports_on: dict[date, set[Sport]] = defaultdict(set)
        self.seconds: dict[Sport, int] = defaultdict(int)
        self.taken: dict[Sport, list[Slot]] = defaultdict(list)
        for one in keys:
            self.held[one.day] += 1
            self.sports_on[one.day].add(one.sport)
            self.seconds[one.sport] += one.seconds
        # A brick's legs that are not its main one are time of their sport, and are
        # neither counted on their day nor among its sports: the day is the brick's.
        for leg in legs:
            self.seconds[leg.sport] += leg.seconds

    def available(self, slot: Slot, sport: Sport) -> bool:
        """Whether the sport may still take the slot: its window is not taken, its day
        holds fewer than the most sessions, and no session on it is of a sport that never
        shares a day with this one (W-CROSS, `NEVER_ON_ONE_DAY`)."""
        if (slot.day, _seconds(slot.window.start)) in self.windows:
            return False
        if self.held[slot.day] >= self.most_a_day:
            return False
        apart = NEVER_ON_ONE_DAY - {sport} if sport in NEVER_ON_ONE_DAY else frozenset()
        return not apart & self.sports_on[slot.day]

    def take(self, slot: Slot, sport: Sport) -> None:
        self.windows.add((slot.day, _seconds(slot.window.start)))
        self.held[slot.day] += 1
        self.sports_on[slot.day].add(sport)
        self.seconds[sport] += slot.most
        self.taken[sport].append(slot)


def slots_by_sport(
    *,
    phase: Methodology,
    days: Sequence[date],
    windows: Mapping[date, Sequence[Window]],
    keys: Sequence[PlannedSession],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
    sports: Sequence[Sport],
    before: Sequence[PlannedSession] = (),
    bricks: Sequence[BrickSlots] = (),
    shares: Mapping[Sport, Fraction] | None = None,
    lighter: Collection[date] = (),
    kept: Sequence[PlannedSession] = (),
    long_ids: Collection[str] = frozenset(),
) -> dict[Sport, tuple[Slot, ...]]:
    """For each sport of `sports`, the windows of the week an easy session of it may take,
    in the order they are filled; an empty tuple for a sport that has none.

    `phase` is the merged view of the week's phase, `days` the week's planned
    days in order, `keys` its key sessions as placed, of every sport, and
    `before` the sessions of the week before. Only the windows of `days` are
    read.

    A candidate of a sport is a window that is not on the athlete's rest day,
    holds no key session (a key session sits in the window of its day that
    starts when it starts), allows the sport (a window naming no sports allows
    any) and that one of the sport's templates fits (`fill_templates`, `_slot`).
    The rest day is a wish (spec 3.4): it gives way to a key session that fits
    nowhere else, never to an easy session.

    Slots are handed out one at a time, and a candidate is available while its
    window is not taken, its day holds fewer than `sessions_per_day_max`
    sessions, key sessions and slots of every sport counted (spec 3.3), and,
    for a ride or a run, its day holds no run or ride (W-CROSS,
    `NEVER_ON_ONE_DAY`): only a swim shares a day with either. In this order:

    1. The long ride's slot, when the bike is planned and has a candidate: the
       largest (`_largest`) of the long ride's day when that day is planned and
       has one; otherwise the largest of all, and among equals one on a day
       without a key session before one on a day with one (`_long_one`).
    2. The long run's slot, when the run is planned and has a candidate left:
       the same rule with the long run's day, leaving out the days after a
       long ride (`after_a_long_ride`): the day of step 1's slot, and of a long
       ride of `before`. When that leaves none, all the run's candidates left:
       the validator then refuses the weeks that break the rule.
    3. Then, while a planned sport has a candidate available, the sport
       furthest behind its share (`furthest_behind`, its seconds being its key
       sessions' and the most of each slot it took) takes the first of its
       available candidates in this order: a window no other planned sport may
       take before one another may; then one on a day that holds no session
       yet, key or slot, before one on a day that holds one; then `_largest`.

    `bricks` are the week's held bricks (`app.planner.bricks`), none by default:
    each asked, with a window, on a day that holds no key session. A held
    brick's day is closed: none of its windows is a candidate of any sport but
    the brick's main slot, which is a candidate of the main leg's sport alone.
    Its other legs count as time of their sport (in `furthest_behind`), but are
    not sessions of their day. Steps 1 and 2 run over the candidates as they
    are, so a brick on the long ride's day makes its main leg the long ride's
    slot. Between steps 2 and 3, each held brick's main slot not taken yet is
    taken by its sport, bricks in day order.

    `shares` are the shares `furthest_behind` reads in step 3, `SHARES` unless
    given: a week brief's split (the week brief, stage 3) or the athlete's own
    (events, stage 3).

    `lighter` are the lighter days before a B event (`app.planner.events.light_days`;
    step 15 of stage 3), none by default. A candidate on a lighter day lasts
    exactly its least: its most is its least (`easy_least`, which W-EVENT holds it
    to). A lighter day is never the long ride's nor the long run's day: in steps 1
    and 2 it counts as a day with no candidate, and a candidate on one is taken
    only when the sport has no other (`_long_one`); it is then not called the long
    session, and none of the sport's easy sessions that week is (the week builder's
    `_Easy.sessions` passes `fill_sessions` no `can_be_long`). Whether a lighter day holds a
    session at all is the caller's walk to decide, as for any day.

    `kept` are the week's kept sessions, none by default (step 14 of stage 3):
    sessions already placed that the builder may not move. A window one of them
    takes is no candidate (`app.planner.schedule.free_windows`), a day that
    holds a kept leg of a brick is closed, and each counts as the key sessions
    do: a session of its day, its sport on that day, its time of its sport, its
    day a day with a session for the long sessions' ties. A sport whose kept
    sessions hold one with the reason `long` gets no long slot (step 1 or 2 is
    not run for it), and a kept long ride's day is a long ride's day for the
    long run's rule (`after_a_long_ride`). With none, nothing changes.

    `long_ids` are the ids of the week's key templates marked `long`
    (`app.validation.week.long_key_ids`; long distance, stage 3), none by
    default. Whether a sport's long session is held already, and which days
    hold a long ride, is read by one reading (`is_long`, `long_sports`) over the
    kept sessions and the key sessions as placed: a key session of a template
    marked long is its sport's long session, as a kept long one is, so its
    sport gets no long slot, and a long key ride's day is a long ride's day for
    the long run's rule. With none, a key session is never long, and nothing
    changes.

    For the bike alone, the default, that is the long ride's slot, then the
    largest of each day that has neither a key session nor the long ride's
    slot, then every slot left, each part by `_largest`; a day keeps as many of
    its slots as its most of sessions leaves, the largest first (spec 10.3: the
    long session on the longest window, honouring the preferred day, and the
    rest spread across the week). Only a tie looks at the key sessions for a
    long session: a larger window on a key session's day still wins over a
    smaller one on a free day.
    """
    planned = [sport for sport in SPORTS if sport in sports]
    closed = {one.day for one in bricks} | kept_brick_days(kept)
    windows = free_windows(windows, kept)
    candidates = {
        sport: [
            replace(one, most=one.least) if one.day in lighter else one
            for one in _candidates(
                sport=sport,
                phase=phase,
                days=days,
                windows=windows,
                keys=keys,
                preferences=preferences,
                snapshot=snapshot,
            )
            if one.day not in closed
        ]
        for sport in planned
    }
    for brick in bricks:
        if brick.sport in candidates:
            candidates[brick.sport] = sorted(
                (*candidates[brick.sport], brick.main), key=lambda one: one.day
            )
    taking = _Taking(
        (*keys, *kept),
        sessions_per_day_max(phase, limits),
        [leg for brick in bricks for leg in brick.legs],
    )
    key_days = {one.day for one in (*keys, *kept)}
    long_kept = long_sports((*keys, *kept), long_ids)

    def open_to(sport: Sport) -> list[Slot]:
        return [one for one in candidates[sport] if taking.available(one, sport)]

    long_ride_days = {
        one.day for one in (*before, *kept, *keys) if one.sport == BIKE and is_long(one, long_ids)
    }
    if BIKE in candidates and BIKE not in long_kept:
        options = open_to(BIKE)
        if options:
            long_ride = _long_one(options, days, preferences.long_ride_day, key_days, lighter)
            taking.take(long_ride, BIKE)
            long_ride_days.add(long_ride.day)
    if RUN in candidates and RUN not in long_kept:
        options = open_to(RUN)
        if options:
            apart = [one for one in options if not after_a_long_ride(one.day, long_ride_days)]
            long_run = _long_one(
                apart or options, days, preferences.long_run_day, key_days, lighter
            )
            taking.take(long_run, RUN)
    for brick in sorted(bricks, key=lambda one: one.day):
        if brick.sport in candidates and taking.available(brick.main, brick.sport):
            taking.take(brick.main, brick.sport)

    while True:
        open_now = {sport: open_to(sport) for sport in planned}
        able = [sport for sport in planned if open_now[sport]]
        if not able:
            break
        sport = furthest_behind(taking.seconds, able, shares)
        others = [one for one in planned if one != sport]

        def order(slot: Slot, others: Sequence[Sport] = others) -> tuple[bool, bool, int, int, int]:
            shared = any(_allows(slot.window, one) for one in others)
            return (shared, taking.held[slot.day] > 0, *_largest(slot))

        taking.take(min(open_now[sport], key=order), sport)
    return {sport: tuple(taking.taken[sport]) for sport in planned}


def fill_slots(
    *,
    phase: Methodology,
    days: Sequence[date],
    windows: Mapping[date, Sequence[Window]],
    keys: Sequence[PlannedSession],
    limits: Limits,
    preferences: Preferences,
    snapshot: Snapshot,
) -> tuple[Slot, ...]:
    """Every window of a week planned for the bike alone, the default, that an easy ride
    may take, in the order they are filled: `slots_by_sport`'s slots of the bike.

    `phase` is the merged view of the week's phase, `days` the week's planned
    days in order, and `keys` its key sessions as placed. Only the windows of
    `days` are read.

    A window is a slot when it allows the bike (a window naming no sports
    allows any), holds no key session (a key session sits in the window of its
    day that starts when it starts), is not on the athlete's rest day, and one
    of the templates fits it (`fill_templates`, `_slot`). The rest day is a wish
    (spec 3.4): it gives way to a key session that fits nowhere else, never to
    an easy ride. A day holds at most `sessions_per_day_max` sessions, key
    sessions included (spec 3.3): of its slots it keeps as many as that leaves,
    the largest most first and the earliest start among equals.

    The order: first the long ride's slot, the largest of the long ride's day
    when that day is planned and has one (the earliest start among equals),
    otherwise the largest of all, and among equals a slot on a day without a
    key session before one on a day with a key session; then the largest of
    each day that has neither a key session nor the long ride's slot; then
    every slot left. Each part takes the largest most first, then the earliest
    day, then the earliest start (spec 10.3: the long session on the longest
    window, honouring the preferred day, and the rest spread across the week).
    Only a tie looks at the key sessions for the long ride: a larger window on
    a key session's day still wins over a smaller one on a free day.
    """
    return slots_by_sport(
        phase=phase,
        days=days,
        windows=windows,
        keys=keys,
        limits=limits,
        preferences=preferences,
        snapshot=snapshot,
        sports=(BIKE,),
    )[BIKE]


def _longest_allowed(share: float, total: int) -> int:
    """The longest easy session, a multiple of `STEP`, that W-LONG allows in a week of
    `total` seconds of the sport: share x total, rounded down to a step.

    W-LONG refuses a session of more than share x total with its allowance of
    `ON_THE_BOUND` (spec 11.1), and this asks the same question of each step, so
    a product on a step on paper that falls a hair under it in floating point
    (0.7 x 21,000 is 14,699.999999999998) is the step, as W-LONG takes it.
    """
    longest = _down(int(share * total))
    while not longest + STEP > share * total + ON_THE_BOUND:
        longest += STEP
    while longest > share * total + ON_THE_BOUND:
        longest -= STEP
    return longest


def _lay_out(
    slots: Sequence[Slot], seconds: int, cap: int | None, asked: int | None = None
) -> tuple[int, ...] | None:
    """The lengths of all of `slots` for `seconds`, each at most `cap` when there is one; None
    when they cannot hold it. With `asked`, the first slot lasts exactly that, and None
    when it is outside the first slot's least and most there."""
    mosts = [one.most if cap is None else min(one.most, cap) for one in slots]
    leasts = [one.least for one in slots]
    if any(most < least for most, least in zip(mosts, leasts, strict=True)):
        return None
    if asked is None:
        first = min(mosts[0], seconds - sum(leasts[1:]))
    elif not leasts[0] <= asked <= mosts[0]:
        return None
    else:
        first = asked
    if first < leasts[0]:
        return None
    rest = leasts[1:]
    left = seconds - first - sum(rest)
    if left < 0:
        # Only with `asked`: the other slots' leasts do not fit what it leaves.
        return None
    while left > 0:
        under = [at for at in range(len(rest)) if rest[at] < mosts[at + 1]]
        if not under:
            return None
        # The shortest session still under its most, the earlier among equals.
        shortest = min(under, key=lambda at: (rest[at], at))
        rest[shortest] += STEP
        left -= STEP
    return (first, *rest)


def allocate(
    slots: Sequence[Slot],
    seconds: int,
    *,
    other_sessions: int,
    other_seconds: int,
    long_share: float | None,
    at_least: int = 1,
    first: int | None = None,
) -> tuple[int, ...] | None:
    """The lengths of the first n slots, in order, for the fewest n from `at_least` that
    hold `seconds`; None when no n does. The lengths sum to `seconds`.

    The slots are of one sport, the bike's for the easy rides. `seconds` is a
    positive multiple of `STEP`, or ValueError. `other_sessions` and
    `other_seconds` are the week's other sessions of that sport, its key
    sessions, and their time; `long_share` is the phase's long session share
    for that sport, or None. `at_least`, 1 by default, is the fewest slots
    tried: a held brick's main leg is one of them whenever the sport has easy
    time.

    For each n from `at_least`: when the week's `other_sessions + n` sessions are enough
    for W-LONG to check the share (`long_session_sessions_min`), no session may
    be longer than the share of the week's `other_seconds + seconds`, rounded
    down to a step (`_longest_allowed`), so each slot's most is the lower of its
    own and that; a slot whose most falls under its least fails this n. The
    first slot, the long ride or run, takes as much as it may: the lower of its
    most and `seconds` less the other slots' leasts, and fails this n under its
    own least. The others start at their leasts, and what is left is handed out
    a step at a time, each to the shortest session still under its most, the
    earlier among equals; what cannot be handed out fails this n.

    `first`, None by default, is the length a week brief asks of the long
    session (the week brief, stage 3): the first slot then lasts exactly that,
    and an n fails when `first` is under the first slot's least, over its most
    or over what W-LONG allows there when it checks the share, or when what it
    leaves cannot be laid over the other slots as above. With one slot, the
    amount must be `first` itself. `first` is a positive multiple of `STEP`, or
    ValueError.
    """
    if not isinstance(seconds, int) or isinstance(seconds, bool) or seconds <= 0:
        raise ValueError("an amount of easy riding is a positive multiple of 300 seconds")
    if seconds % STEP:
        raise ValueError("an amount of easy riding is a positive multiple of 300 seconds")
    if first is not None and (
        not isinstance(first, int) or isinstance(first, bool) or first <= 0 or first % STEP
    ):
        raise ValueError("a long session asked lasts a positive multiple of 300 seconds")
    total = other_seconds + seconds
    for n in range(at_least, len(slots) + 1):
        checked = long_share is not None and other_sessions + n >= long_session_sessions_min(
            long_share
        )
        cap = _longest_allowed(long_share, total) if checked and long_share is not None else None
        found = _lay_out(slots[:n], seconds, cap, first)
        if found is not None:
            return found
    return None


def fill_sessions(
    slots: Sequence[Slot],
    lengths: Sequence[int],
    snapshot: Snapshot,
    *,
    can_be_long: bool = True,
    kept_easy: int = 0,
) -> tuple[PlannedSession, ...]:
    """One easy session a length, in the slots' order: on the slot's day, starting when its
    window starts (spec 10.3) and its `after` seconds later, of the slot's template
    (`fill_session`), its place in a brick the slot's `brick`.

    The slots are of one sport. With `can_be_long`, as for the bike and the run
    (`LONG_SPORTS`), the first is the week's long ride or run when there are at
    least two; a week's only easy session of the sport is not called its long
    one. Without it, as for the swim, or for a bike or a run whose first slot is
    on a lighter day before a B event (the caller's to say), none is long. More
    lengths than slots is a ValueError.

    `kept_easy` is how many easy sessions of the sport the week already holds as
    kept sessions (step 14 of stage 3), none by default: they count with the
    lengths laid, so that the first slot is the long session when the week holds
    at least two easy sessions of the sport (a ruling of step 14 of stage 3). With
    none, the sessions are exactly as before.
    """
    if len(lengths) > len(slots):
        raise ValueError("there is one slot for each length, and there are more lengths")
    return tuple(
        fill_session(
            slot.template,
            length,
            day=slot.day,
            start=later(slot.window.start, slot.after),
            snapshot=snapshot,
            long=can_be_long and at == 0 and len(lengths) + kept_easy >= 2,
            brick=slot.brick,
        )
        for at, (slot, length) in enumerate(zip(slots, lengths, strict=False))
    )
