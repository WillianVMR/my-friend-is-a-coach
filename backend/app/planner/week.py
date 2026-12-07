"""The week builder: a week of the outline made into planned sessions (spec 10.2, 10.3).

One pure function, `build_week`, puts together what the planner's other parts
make: the key sessions (`app.planner.sessions`), of every sport the week is
planned for (`WeekInputs.sports`, `key_cycle`), where they go
(`app.planner.schedule`), where the easy sessions of each of those sports go
and how long each is (`app.planner.fill`), where the athlete's bricks go
(`app.planner.bricks`), and the checks of a finished week
(`app.validation.week`). It writes none of their rules again. A week is
planned for the bike alone by default, and with no brick unless the athlete
picked one.

It answers a week whose every session passes the checks of spec 11.1, or a
refusal that says why there is none, in a fixed sentence with no number and
nothing of the athlete's. The same inputs give an equal answer.

The work is `weeks_by_count`, which answers the week of every count of key
sessions for a target or none, with W-RAMP judged or not; `build_week` asks it
with the week's own target and chooses between the counts.
"""

import math
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, time
from itertools import chain, pairwise
from typing import Literal

from app.athlete.availability import WEEKDAYS, Limits, Window, length_seconds
from app.athlete.preferences import Preferences
from app.athlete.week import DAYS_IN_A_WEEK
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import (
    FillTemplate,
    KeyTemplate,
    Methodology,
    PhaseName,
    Sport,
)
from app.planner.bricks import asked, brick_slots, legs
from app.planner.fill import BIKE as BIKE
from app.planner.fill import (
    LONG_SPORTS,
    STEP,
    BrickSlots,
    Slot,
    allocate,
    fill_sessions,
    furthest_behind,
    slots_by_sport,
)
from app.planner.fill import RUN as RUN
from app.planner.fill import RUN_FILL_ENVIRONMENTS as RUN_FILL_ENVIRONMENTS
from app.planner.fill import SPORTS as SPORTS
from app.planner.fill import SWIM as SWIM
from app.planner.fill import SWIM_FILL_ENVIRONMENTS as SWIM_FILL_ENVIRONMENTS
from app.planner.model import PlannedSession, PlannedWeek, Snapshot
from app.planner.outline import OutlineWeek
from app.planner.schedule import place_keys
from app.planner.sessions import anchors, fill_session, key_session
from app.planner.zones import ZONES, time_in_zones
from app.validation.violation import InvariantId, Violation
from app.validation.week import ON_THE_BOUND, WeekContext, validate_week

# What stopped the easy training from being longer.
LimitedBy = Literal["target", "hours", "windows", "distribution", "ramp"]
# Why a week has no plan.
RefusalCase = Literal[
    "no_ftp",
    "no_lthr",
    "no_threshold_pace",
    "no_css",
    "no_window_for_a_key_session",
    "key_sessions_cannot_be_placed",
    "no_week_passes",
]

# One fixed sentence a refusal, in plain English, with no number and nothing of
# the athlete's.
SENTENCES: dict[RefusalCase, str] = {
    "no_ftp": "A week cannot be planned without an FTP.",
    "no_lthr": "Easy rides outdoors and sessions by heart rate cannot be planned without an LTHR.",
    "no_threshold_pace": "A week with runs cannot be planned without a threshold pace.",
    "no_css": "A week with swims cannot be planned without a CSS.",
    "no_window_for_a_key_session": "No window of the week is long enough for a key session.",
    "key_sessions_cannot_be_placed": (
        "The week's windows cannot hold the key sessions the methodology asks for "
        "and keep its rules between them."
    ),
    "no_week_passes": "No week that the windows can hold passes the methodology's rules.",
}

# One fixed sentence for each thing that stops the easy riding (spec 10.2, "What
# stopped it"), with no number and nothing of the athlete's. `windows` is also
# what an empty week says, and what a rule about where sessions go says. The
# values were decided by the athlete on 2026-12-03; the sentences are a ruling
# of the planner of step 11 of stage 2.
LIMITED_BY: dict[LimitedBy, str] = {
    "target": "The easy riding stops at the week's target load.",
    "hours": "The easy riding stops at the weekly hours.",
    "windows": "The easy riding stops at what the windows hold.",
    "distribution": (
        "The easy riding stops where the methodology's shares of time in each zone allow no more."
    ),
    "ramp": "The easy riding stops at the most fitness may rise in a week.",
}


def _limited_by_of(subject: str, stops: str) -> dict[LimitedBy, str]:
    """The five sentences of `LIMITED_BY` said of another subject."""
    return {
        "target": f"{subject} {stops} at the week's target load.",
        "hours": f"{subject} {stops} at the weekly hours.",
        "windows": f"{subject} {stops} at what the windows hold.",
        "distribution": (
            f"{subject} {stops} where the methodology's shares of time in each zone allow no more."
        ),
        "ramp": f"{subject} {stops} at the most fitness may rise in a week.",
    }


# The same sentences for a week of one sport, of each sport, and for a week of
# several sports: a ruling of the planner of step 9 of stage 3. The bike's are
# `LIMITED_BY` itself.
_LIMITED_BY_OF_SPORT: dict[Sport, dict[LimitedBy, str]] = {
    "bike": LIMITED_BY,
    "run": _limited_by_of("The easy running", "stops"),
    "swim": _limited_by_of("The easy swimming", "stops"),
}
_LIMITED_BY_OF_SEVERAL: dict[LimitedBy, str] = _limited_by_of("The easy sessions", "stop")


def limited_by_sentence(case: LimitedBy, sports: Sequence[Sport]) -> str:
    """The fixed sentence of what stopped the easy training of a week planned for `sports`:
    for one sport, `LIMITED_BY`'s sentence said of easy riding, running or swimming; for
    several, of the easy sessions. No sport is a ValueError."""
    if not sports:
        raise ValueError("a week is planned for one sport or more")
    if len(sports) == 1:
        return _LIMITED_BY_OF_SPORT[sports[0]][case]
    return _LIMITED_BY_OF_SEVERAL[case]


def _in_sport_order(sports: object) -> bool:
    """Whether `sports` is a tuple of one or more of `SPORTS`, each once, in that order."""
    if not isinstance(sports, tuple) or not sports:
        return False
    if not all(isinstance(one, str) and one in SPORTS for one in sports):
        return False
    places = [SPORTS.index(one) for one in sports]
    return all(earlier < later for earlier, later in pairwise(places))


@dataclass(frozen=True)
class WeekInputs:
    """What a week is built from.

    `windows` holds each day's windows as they hold that day; only those of the
    week's planned days are read. `snapshot` holds the thresholds in force on
    every day of the week. `levels` gives, by key template id, the index of the
    level the template stands at; a template it does not name stands at its
    first, and a level past the template's last is its last. `fitness_before`
    is fitness on the day before the week (spec 8.6), and `before` the planned
    sessions of the week before. `sports` are the sports the week is planned
    for: one or more of bike, run and swim, each once, in that order; the bike
    alone unless told otherwise.
    """

    methodology: LoadedMethodology
    week: OutlineWeek
    windows: Mapping[date, Sequence[Window]]
    limits: Limits
    preferences: Preferences
    snapshot: Snapshot
    levels: Mapping[str, int]
    fitness_before: float
    before: Sequence[PlannedSession] = ()
    sports: tuple[Sport, ...] = (BIKE,)

    def __post_init__(self) -> None:
        if not _in_sport_order(self.sports):
            raise ValueError(
                "a week's sports are one or more of bike, run and swim, each once, in that order"
            )
        for level in self.levels.values():
            # True is an int to Python, and never a level.
            if not isinstance(level, int) or isinstance(level, bool) or level < 0:
                raise ValueError("a template's level is a whole number from 0")
        fitness = self.fitness_before
        if (
            not isinstance(fitness, int | float)
            or isinstance(fitness, bool)
            or not math.isfinite(fitness)
        ):
            raise ValueError("the fitness before the week is a finite number")


@dataclass(frozen=True)
class BuiltWeek:
    """A week built: its sessions in order of day and start, and what they come to.

    `load` is the sum of its sessions' planned loads. `limited_by` says what
    stopped the easy training from being longer, judged on the next state of
    the easy training (`_Easy`), for the bike alone the next amount of easy
    riding the slots can lay out (spec 10.2 item 5). `above_target` says that
    the week's load is over its target: no state of the easy training within
    the target passed the checks for the chosen count of key sessions, and the
    week planned is the key sessions alone, or with the first state from the
    top up that passes, the target not looked at (`_count_week`).
    """

    week: PlannedWeek
    load: float
    limited_by: LimitedBy
    above_target: bool


@dataclass(frozen=True)
class Refusal:
    """Why a week has no plan, in a fixed sentence (`SENTENCES`).

    `broken` names, for `no_week_passes`, the invariants the fullest attempt
    broke, each once, in the order of the table of spec 11.1; it is empty for
    any other case.
    """

    case: RefusalCase
    sentence: str
    broken: tuple[InvariantId, ...]


def _refusal(case: RefusalCase, broken: tuple[InvariantId, ...] = ()) -> Refusal:
    return Refusal(case=case, sentence=SENTENCES[case], broken=broken)


@dataclass(frozen=True)
class CountWeek:
    """What one count of key sessions came to.

    `keys` are the key sessions of the count as made, before they are placed;
    `placed` the same sessions where they go, or None when they cannot all be
    placed; `built` the week of the count, or None when there is none.
    `broken` names, when the sessions were placed and no week passed, the
    invariants the attempt at the top broke when the slots lay the top out,
    and otherwise those of the key sessions alone, each once, in the order of
    the table of spec 11.1; it is empty otherwise. It is never empty for
    sessions placed with no week: had the checks found nothing in that
    attempt, the search with the target not looked at would have passed it
    (`_count_week`).
    """

    count: int
    keys: tuple[PlannedSession, ...]
    placed: tuple[PlannedSession, ...] | None
    built: BuiltWeek | None
    broken: tuple[InvariantId, ...]


def _needed_fill(template: FillTemplate, preferences: Preferences) -> bool:
    """Whether a week planned for the template's sport cannot do without the fill template."""
    if template.sport == BIKE:
        return template.environment == preferences.easy_rides
    if template.sport == RUN:
        return template.environment in RUN_FILL_ENVIRONMENTS
    return template.environment in SWIM_FILL_ENVIRONMENTS


def needed_templates(
    phase: Methodology, preferences: Preferences, sports: Sequence[Sport] = (BIKE,)
) -> tuple[KeyTemplate | FillTemplate, ...]:
    """The templates a week of the phase planned for `sports` cannot do without, whose
    thresholds it needs.

    Every key template of the phase whose sport is planned, in the file's order;
    then the fill templates of the planned sports, in the file's order: of the
    bike, those of the environment the athlete prefers; of the run, those of
    `RUN_FILL_ENVIRONMENTS`, every one; of the swim, those of
    `SWIM_FILL_ENVIRONMENTS`, the pool. A ride of the other environment is not
    needed: one that cannot be resolved is simply not used (`slots_by_sport`
    passes it over).
    """
    return (
        *(one for one in phase.key_sessions.templates if one.sport in sports),
        *(
            one
            for one in phase.fill_sessions.templates
            if one.sport in sports and _needed_fill(one, preferences)
        ),
    )


def needs_lthr(
    phase: Methodology, preferences: Preferences, sports: Sequence[Sport] = (BIKE,)
) -> bool:
    """Whether a template a week of the phase planned for `sports` needs has a target
    anchored on the LTHR.

    The one rule of what needs an LTHR: the week builder refuses a week by it
    (`_thresholds`), and what Generate still misses reads it too
    (`app.planner.ready`, for the bike alone). It does not depend on whether an
    FTP holds.
    """
    return any("lthr" in anchors(one) for one in needed_templates(phase, preferences, sports))


def _thresholds(phase: Methodology, inputs: WeekInputs) -> Refusal | None:
    """The refusal for a threshold the week cannot be planned without, or None.

    The first that holds, in this order:

    1. The bike is planned and there is no FTP: `no_ftp`, whatever else, since
       key sessions of the bike are by power (spec 10.5).
    2. The bike is planned, there is no LTHR, and a template the week needs
       (`needed_templates`) has a target by heart rate (`needs_lthr`): `no_lthr`.
    3. The run is planned, there is no threshold pace, and a template the week
       needs has a target against it: `no_threshold_pace`.
    4. The swim is planned, there is no CSS, and a template the week needs has
       a target against it: `no_css`.

    A week planned without the bike needs no FTP. A template's targets are
    against its own sport's anchors (`ANCHORS` of the schema), so a threshold
    of a sport not planned is never asked for.
    """
    snapshot = inputs.snapshot
    sports = inputs.sports
    needed = needed_templates(phase, inputs.preferences, sports)
    if BIKE in sports and snapshot.ftp is None:
        return _refusal("no_ftp")
    if BIKE in sports and snapshot.lthr is None and needs_lthr(phase, inputs.preferences, sports):
        return _refusal("no_lthr")
    if (
        RUN in sports
        and snapshot.threshold_pace is None
        and any("threshold_pace" in anchors(one) for one in needed)
    ):
        return _refusal("no_threshold_pace")
    if SWIM in sports and snapshot.css is None and any("css" in anchors(one) for one in needed):
        return _refusal("no_css")
    return None


# Two distances from the phase's shares, or two loads, this close are tied, as
# a value this close past a bound is on it (`ON_THE_BOUND`).
TIED = 1e-9

# Where a key session is made before it is placed: `place_keys` reads only what
# the session is, never its day and start.
_MADE_AT = time(0, 0)

# What a finding of the checks says stopped the easy training (spec 11.1): any
# invariant not named here is about where the sessions go, which the windows
# decide.
_LIMITED_BY: dict[InvariantId, LimitedBy] = {
    "W-HOURS": "hours",
    "W-DIST": "distribution",
    "W-RAMP": "ramp",
}


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60 + moment.second


def _in_order(sessions: Iterable[PlannedSession]) -> tuple[PlannedSession, ...]:
    """Sessions in order of day and start."""
    return tuple(sorted(sessions, key=lambda one: (one.day, _seconds(one.start))))


def _up(seconds: float) -> int:
    return math.ceil(seconds / STEP) * STEP


def _down(seconds: int) -> int:
    return seconds // STEP * STEP


def _cycle_sports(phase: Methodology, sports: Sequence[Sport]) -> tuple[Sport, ...]:
    """The planned sports, in the order bike, run, swim, that have a key template in the phase."""
    held = {one.sport for one in phase.key_sessions.templates}
    return tuple(one for one in SPORTS if one in sports and one in held)


def key_cycle(phase: Methodology, sports: Sequence[Sport]) -> tuple[KeyTemplate, ...]:
    """The key templates of the planned sports as one cycle, which the weeks take in turn.

    Each planned sport, in the order bike, run, swim, that has at least one key
    template in the phase, with its templates in the file's order. The cycle is
    made of rounds: round r holds, for each of those sports in order, its
    template number r mod (how many it has); there are as many rounds as the
    least common multiple of the sports' counts of templates, so a sport with
    fewer templates than another repeats them. For one sport the cycle is its
    templates in the file's order; with no sport that has a key template, it
    is empty.
    """
    of_sport = {
        sport: [one for one in phase.key_sessions.templates if one.sport == sport]
        for sport in _cycle_sports(phase, sports)
    }
    if not of_sport:
        return ()
    rounds = math.lcm(*(len(templates) for templates in of_sport.values()))
    return tuple(
        templates[r % len(templates)] for r in range(rounds) for templates in of_sport.values()
    )


def _counts(phase: Methodology, planned_days: int, sports: Sequence[Sport]) -> list[int]:
    """The counts of key sessions tried, from the most down to the least.

    The most is the lower of `per_week.max` and the sum of `per_sport_max` over
    the sports of the cycle (`key_cycle`), a sport it does not name counting 0;
    the least is `per_week.min`, or 0 in a week of fewer than seven planned
    days, which W-KEYS does not hold to its least (spec 11.1). When the most is
    under the least, only the most. For the bike alone, the most is the lower
    of `per_week.max` and the bike's `per_sport_max`.
    """
    bounds = phase.key_sessions
    reachable = sum(bounds.per_sport_max.get(one, 0) for one in _cycle_sports(phase, sports))
    most = min(bounds.per_week.max, reachable)
    least = bounds.per_week.min if planned_days == DAYS_IN_A_WEEK else 0
    if most < least:
        return [most]
    return list(range(most, least - 1, -1))


def _choose(
    cycle: Sequence[KeyTemplate], first: int, count: int, per_sport_max: Mapping[Sport, int]
) -> list[KeyTemplate]:
    """The `count` templates of a week: the cycle walked from `first`, wrapping round, a
    template taken when its sport is still under its `per_sport_max` among those taken.

    `count` never exceeds what the sports of the cycle may hold (`_counts`), and
    each lap of the cycle takes one of every sport still under its most, so
    `count` laps are always enough. With one sport nothing is skipped: the
    templates from `first` on, wrapping round. No template or a count of 0
    chooses nothing.
    """
    chosen: list[KeyTemplate] = []
    taken: dict[Sport, int] = {}
    for at in range(len(cycle) * count):
        if len(chosen) == count:
            break
        template = cycle[(first + at) % len(cycle)]
        if taken.get(template.sport, 0) < per_sport_max.get(template.sport, 0):
            chosen.append(template)
            taken[template.sport] = taken.get(template.sport, 0) + 1
    return chosen


def _first_after(cycle: Sequence[KeyTemplate], before: Sequence[PlannedSession]) -> int:
    """The index of the cycle (`key_cycle`) the week's key sessions start from, going on
    from the week before.

    A cycle of one sport: the template after that of the week before's last key
    session, the latest by day and start of the key sessions of `before` whose
    template is in the cycle, wrapping round to the first; with none, the first.

    A cycle of several sports: P is every index of the cycle whose template is
    that of a key session of `before`, and an end is an index of P whose next
    (wrapping round) is not in P. With exactly one end, the week before took a
    run of places of the cycle, and this week starts at the place after it.
    With no end (P empty, or the whole cycle) or several, the place after the
    first index of the template of the latest key session of `before` by day
    and start whose template is in the cycle; with none, the first. The latest
    by day is not the rule here, because a week's sessions are placed hardest
    first (`place_keys`), not in the cycle's order: the latest by day may be the
    first of its two places, and the next week would repeat a template.
    """
    ids = [one.id for one in cycle]
    keys = [one for one in before if one.key and one.template_id in ids]
    if len({one.sport for one in cycle}) > 1:
        held = {one.template_id for one in keys}
        places = {at for at, one in enumerate(ids) if one in held}
        ends = [at for at in sorted(places) if (at + 1) % len(ids) not in places]
        if len(ends) == 1:
            return (ends[0] + 1) % len(ids)
    last = max(keys, key=lambda one: (one.day, _seconds(one.start)), default=None)
    if last is None:
        return 0
    return (ids.index(last.template_id) + 1) % len(ids)


def _level(template: KeyTemplate, levels: Mapping[str, int]) -> int | None:
    """The template's level: `levels`'s, its first when not named, its last when past it."""
    if template.levels is None:
        return None
    return min(levels.get(template.id, 0), len(template.levels) - 1)


def _found(week: PlannedWeek, context: WeekContext, judge_ramp: bool) -> list[Violation]:
    """What the checks find in a week, W-RAMP left out when it is not judged."""
    return [one for one in validate_week(week, context) if judge_ramp or one.invariant != "W-RAMP"]


def _each_once(found: Iterable[Violation]) -> tuple[InvariantId, ...]:
    """The invariants of violations already in the table's order, each once."""
    named: list[InvariantId] = []
    for one in found:
        if one.invariant not in named:
            named.append(one.invariant)
    return tuple(named)


# A state of the easy training: an amount of easy seconds for each sport that has
# slots, in the order of `_Easy.sports`.
State = tuple[int, ...]


@dataclass(frozen=True)
class _Easy:
    """The easy training of one count of key sessions, as placed (spec 10.2 item 5).

    Each sport's amounts are the multiples of `STEP`, from `STEP` to what its
    slots hold, that `allocate` lays out over its slots. The states of the
    easy training are a fixed walk: the first is no easy session at all; from
    a state, among the sports that have an amount above their current one, the
    sport furthest behind its share (`furthest_behind`, its seconds being its
    key sessions' and its current easy seconds) moves up to its next amount.
    The walk ends when no sport has a next amount, and a state's total of easy
    seconds grows along it. For one sport, as the bike alone by default, the
    states are no easy riding and every amount of it the slots lay out.

    States are searched from the top down within the target, no easy session
    being tried even above it; when none passes, from the top up with the
    target not looked at, and the first that passes is planned, even above the
    target (`_count_week`). With every easy session of one template the load
    grows with the total, so no state below the top is over the target and
    that first one is the least easy training that passes. With templates of
    different load a second in one week, a state below the top can be over the
    target: it is skipped on the way down and not tried again, so less easy
    training that passes can exist.

    `bricks` are the week's held bricks (`app.planner.bricks`), none by
    default. Their main legs are slots like any other; their other legs are
    sessions outside the state, like the key sessions but not key: time and
    load of their sport wherever the key sessions count. A state that gives a
    brick's main leg no length leaves the brick with a leg missing, which
    S-BRICK finds, so a held brick is whole in every week built.
    """

    inputs: WeekInputs
    phase_name: PhaseName
    context: WeekContext
    keys: tuple[PlannedSession, ...]
    slots: Mapping[Sport, tuple[Slot, ...]]
    target: float | None
    judge_ramp: bool
    long_shares: Mapping[Sport, float | None]
    bricks: tuple[BrickSlots, ...] = ()
    _lengths: dict[tuple[Sport, int], tuple[int, ...] | None] = field(
        default_factory=dict, compare=False, repr=False
    )
    _walk: list[State] = field(default_factory=list, compare=False, repr=False)

    @property
    def sports(self) -> tuple[Sport, ...]:
        """The sports that have slots, in the order bike, run, swim."""
        return tuple(one for one in SPORTS if self.slots.get(one))

    @property
    def key_seconds(self) -> int:
        return sum(one.seconds for one in self.keys)

    @property
    def key_load(self) -> float:
        return math.fsum(one.load for one in self.keys)

    @property
    def legs_seconds(self) -> int:
        """The time of the held bricks' legs that are not their main one."""
        return sum(leg.seconds for brick in self.bricks for leg in brick.legs)

    def legs_seconds_of(self, sport: Sport) -> int:
        return sum(leg.seconds for brick in self.bricks for leg in brick.legs if leg.sport == sport)

    def legs_of(self, sport: Sport) -> int:
        """How many legs of the sport, not main ones, the held bricks hold."""
        return sum(leg.sport == sport for brick in self.bricks for leg in brick.legs)

    @property
    def room(self) -> int:
        """What the slots of every sport hold: their mosts, added up."""
        return sum(one.most for slots in self.slots.values() for one in slots)

    def room_of(self, sport: Sport) -> int:
        return sum(one.most for one in self.slots[sport])

    @property
    def hours_most(self) -> int | None:
        """The athlete's most of weekly hours, in seconds, or None."""
        minutes = self.inputs.limits.weekly_minutes_max
        return None if minutes is None else minutes * 60

    def lengths(self, sport: Sport, seconds: int) -> tuple[int, ...] | None:
        """The lengths `allocate` gives `seconds` of the sport over its slots, or None when
        they cannot lay it out; the sport's key sessions and its bricks' legs that are not
        main ones are its other sessions, and a held brick's main slot is always among
        those laid out (`at_least`)."""
        if (sport, seconds) not in self._lengths:
            of_sport = [one for one in self.keys if one.sport == sport]
            slots = self.slots[sport]
            self._lengths[(sport, seconds)] = allocate(
                slots,
                seconds,
                other_sessions=len(of_sport) + self.legs_of(sport),
                other_seconds=sum(one.seconds for one in of_sport) + self.legs_seconds_of(sport),
                long_share=self.long_shares.get(sport),
                at_least=1
                + max((at for at, one in enumerate(slots) if one.brick is not None), default=0),
            )
        return self._lengths[(sport, seconds)]

    def next_amount(self, sport: Sport, seconds: int) -> int | None:
        """The sport's least amount above `seconds`, or None."""
        more = seconds + STEP
        while more <= self.room_of(sport):
            if self.lengths(sport, more) is not None:
                return more
            more += STEP
        return None

    def after(self, state: State) -> State | None:
        """The state the walk takes after `state`, or None at its end."""
        sports = self.sports
        nexts = {
            sport: self.next_amount(sport, amount)
            for sport, amount in zip(sports, state, strict=True)
        }
        able = [sport for sport in sports if nexts[sport] is not None]
        if not able:
            return None
        seconds = {
            sport: amount
            + sum(one.seconds for one in self.keys if one.sport == sport)
            + self.legs_seconds_of(sport)
            for sport, amount in zip(sports, state, strict=True)
        }
        moving = furthest_behind(seconds, able)
        return tuple(
            nexts[sport] or 0 if sport == moving else amount
            for sport, amount in zip(sports, state, strict=True)
        )

    def _walked(self, upto: int | None) -> list[State]:
        """The walk from its first state, as far as the first state past `upto` seconds
        (None: to its end)."""
        walk = self._walk
        if not walk:
            walk.append((0,) * len(self.sports))
        while upto is None or sum(walk[-1]) <= upto:
            following = self.after(walk[-1])
            if following is None:
                break
            walk.append(following)
        return walk

    def down(self, top: int) -> Iterator[State]:
        """The states whose total is at most `top`, the highest total first.

        For one sport or none, the amounts from `top` down that the slots lay
        out, and none: the same states, found without walking from none.
        """
        if len(self.sports) <= 1:
            for seconds in range(top, 0, -STEP):
                if self.lengths(self.sports[0], seconds) is not None:
                    yield (seconds,)
            yield (0,) * len(self.sports)
            return
        yield from reversed([one for one in self._walked(top) if sum(one) <= top])

    def up(self, top: int) -> Iterator[State]:
        """The states whose total is at least `top`, the lowest total first."""
        if len(self.sports) <= 1:
            if top == 0:
                yield (0,) * len(self.sports)
            for seconds in range(max(top, STEP), self.room + 1, STEP):
                if self.lengths(self.sports[0], seconds) is not None:
                    yield (seconds,)
            return
        for one in self._walked(None):
            if sum(one) >= top:
                yield one

    def at(self, seconds: int) -> State | None:
        """The state whose total is `seconds`, or None when there is none."""
        if len(self.sports) <= 1:
            if seconds == 0:
                return (0,) * len(self.sports)
            return (seconds,) if self.lengths(self.sports[0], seconds) is not None else None
        return next((one for one in self._walked(seconds) if sum(one) == seconds), None)

    def sessions(self, state: State) -> tuple[PlannedSession, ...]:
        """The week's sessions in a state: the key sessions, then each sport's easy sessions
        in its slots' order, then each held brick's legs that are not its main one, those
        after the main leg starting when it ends in this state."""
        easy: list[PlannedSession] = []
        laid: dict[Sport, tuple[int, ...]] = {}
        for sport, seconds in zip(self.sports, state, strict=True):
            if seconds == 0:
                continue
            lengths = self.lengths(sport, seconds)
            if lengths is None:
                # Cannot happen: a state holds only amounts the slots lay out.
                raise ValueError("a state holds only amounts the slots lay out")
            laid[sport] = lengths
            easy.extend(
                fill_sessions(
                    self.slots[sport],
                    lengths,
                    self.inputs.snapshot,
                    can_be_long=sport in LONG_SPORTS,
                )
            )
        of_bricks: list[PlannedSession] = []
        for brick in self.bricks:
            lengths = laid.get(brick.sport, ())
            slots = self.slots.get(brick.sport, ())
            # A held brick's main slot is always among its sport's slots
            # (`slots_by_sport`); were it not, the brick would lack its main leg.
            at = slots.index(brick.main) if brick.main in slots else len(lengths)
            main_seconds = lengths[at] if at < len(lengths) else None
            of_bricks.extend(legs(brick, main_seconds, self.inputs.snapshot))
        return (*self.keys, *easy, *of_bricks)

    def week(self, sessions: Iterable[PlannedSession]) -> PlannedWeek:
        return PlannedWeek(self.inputs.week.week, self.phase_name, _in_order(sessions))

    def over_target(self, load: float) -> bool:
        return self.target is not None and load > self.target + ON_THE_BOUND

    def found(self, sessions: Iterable[PlannedSession]) -> list[Violation]:
        return _found(self.week(sessions), self.context, self.judge_ramp)

    def top(self) -> int:
        """The most easy training searched: the lowest of what the slots hold, the weekly
        hours less the time of the key sessions and of the bricks' legs that are not main
        ones, and what the target leaves of load, less theirs, over the lowest load a second
        of the slots' templates, rounded up to a step; then rounded down to a step, and never
        under 0.

        Every easy session holds one steady step, so its load grows in
        proportion to its length, and no total above the target's part can be
        within the target: that part is rounded up so as never to fall under
        what the target allows.
        """
        bounds = [self.room]
        hours = self.hours_most
        if hours is not None:
            bounds.append(hours - self.key_seconds - self.legs_seconds)
        every = [one for slots in self.slots.values() for one in slots]
        if self.target is not None and every:
            outside = [
                *self.keys,
                *(one for brick in self.bricks for one in legs(brick, None, self.inputs.snapshot)),
            ]
            monday = self.inputs.week.week.first_day
            per_second = min(
                fill_session(
                    one.template, 3_600, day=monday, start=_MADE_AT, snapshot=self.inputs.snapshot
                ).load
                / 3_600
                for one in every
            )
            bounds.append(_up((self.target - math.fsum(one.load for one in outside)) / per_second))
        return max(_down(min(bounds)), 0)

    def passes(
        self, state: State, *, within_target: bool = True
    ) -> tuple[PlannedSession, ...] | None:
        """The week's sessions in a state when that attempt passes, or None.

        It passes when its load is at most the target when `within_target` (no
        easy session is tried even above it), and the checks find nothing.
        """
        sessions = self.sessions(state)
        if (
            within_target
            and sum(state) > 0
            and self.over_target(math.fsum(one.load for one in sessions))
        ):
            return None
        if self.found(sessions):
            return None
        return sessions

    def limited_by(self, state: State) -> LimitedBy:
        """What stopped the easy training at `state`, judged on the next state of the walk
        (`after`): for one sport, the next amount above it, going up by `STEP` to what the
        slots hold, that the slots lay out.

        With none: `windows`. Otherwise the first that holds of that state:
        `hours` (over the athlete's most of weekly hours), `target` (its load over
        the target), and then what the checks find first in it, in the table's
        order (`_LIMITED_BY`, `windows` for any other invariant). An amount the
        slots cannot lay out, below a session's least or between one session at
        its most and two at their leasts, is no state and says nothing of what
        stopped the week.
        """
        following = self.after(state)
        if following is None:
            return "windows"
        sessions = self.sessions(following)
        hours = self.hours_most
        if hours is not None and self.key_seconds + self.legs_seconds + sum(following) > hours:
            return "hours"
        if self.over_target(math.fsum(one.load for one in sessions)):
            return "target"
        for one in self.found(sessions):
            return _LIMITED_BY.get(one.invariant, "windows")
        # Cannot happen. The state judged is the next after `state`, so its
        # total is higher. If it is at most the top, `state` was found from the
        # top down, which tried that state first and saw it fail: its load was
        # over the target or the checks found something, and one of those is
        # named above. If it is above the top (always so when `state` was found
        # from the top up, at the top or above it) and at most what the slots
        # hold, the top is below what the slots hold, so the weekly hours or the
        # target set it, and any total past the top breaks that bound (`top`).
        return "windows"


def _count_week(
    count: int,
    *,
    inputs: WeekInputs,
    phase: Methodology,
    context: WeekContext,
    days: Sequence[date],
    cycle: Sequence[KeyTemplate],
    first: int,
    target: float | None,
    judge_ramp: bool,
    bricks: Sequence[BrickSlots] = (),
) -> CountWeek:
    """The week of one count of key sessions (spec 10.2 items 4 and 5, 10.3).

    `bricks` are the week's bricks that have a window, none by default: their
    days are wishes to the placement of the key sessions, and a brick whose day
    took a key session is left out of this count's week; the others are held.
    """
    phase_name = inputs.week.phase
    monday = inputs.week.week.first_day
    chosen = _choose(cycle, first, count, phase.key_sessions.per_sport_max)
    keys = tuple(
        key_session(
            one, _level(one, inputs.levels), day=monday, start=_MADE_AT, snapshot=inputs.snapshot
        )
        for one in chosen
    )
    placed = place_keys(
        keys,
        week=inputs.week.week,
        phase=phase_name,
        context=context,
        preferences=inputs.preferences,
        sports=inputs.sports,
        brick_days=[WEEKDAYS[one.day.weekday()] for one in bricks],
    )
    if placed is None:
        return CountWeek(count=count, keys=keys, placed=None, built=None, broken=())
    key_days = {one.day for one in placed}
    held = tuple(one for one in bricks if one.day not in key_days)
    long_session = phase.fill_sessions.long_session
    easy = _Easy(
        inputs=inputs,
        phase_name=phase_name,
        context=context,
        keys=placed,
        slots=slots_by_sport(
            phase=phase,
            days=days,
            windows=context.windows,
            keys=placed,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            sports=inputs.sports,
            # Only the week before is looked back on, as the checks do.
            before=[one for one in inputs.before if one.day < monday],
            bricks=held,
        ),
        target=target,
        judge_ramp=judge_ramp,
        long_shares={
            sport: long_session[sport].max_share_of_week if sport in long_session else None
            for sport in inputs.sports
        },
        bricks=held,
    )
    top = easy.top()
    # From the top down within the target; then, when nothing passes, from the
    # top up to what the slots hold with the target not looked at: the first
    # state that makes the key sessions pass the checks, the least that does
    # when every easy session is of one template (`_Easy`).
    tries = chain(
        ((state, True) for state in easy.down(top)),
        ((state, False) for state in easy.up(top)),
    )
    for state, within_target in tries:
        sessions = easy.passes(state, within_target=within_target)
        if sessions is None:
            continue
        load = math.fsum(one.load for one in sessions)
        built = BuiltWeek(
            week=easy.week(sessions),
            load=load,
            limited_by=easy.limited_by(state),
            above_target=easy.over_target(load),
        )
        return CountWeek(count=count, keys=keys, placed=placed, built=built, broken=())
    at_top = easy.at(top)
    # With no easy session when no state has the top's total: the key sessions,
    # and the held bricks' legs that are not main ones.
    fullest = easy.sessions((0,) * len(easy.sports) if at_top is None else at_top)
    return CountWeek(
        count=count,
        keys=keys,
        placed=placed,
        built=None,
        broken=_each_once(easy.found(fullest)),
    )


def weeks_by_count(
    inputs: WeekInputs, *, target: float | None, judge_ramp: bool, first: int | None
) -> Refusal | tuple[CountWeek, ...]:
    """The week of every count of key sessions the week's phase allows, from the most down;
    or a refusal for a threshold the week cannot be planned without.

    `target` is the most load the week may carry, or None for no target.
    `judge_ramp` says whether W-RAMP is among the checks a week must pass.
    `first` is the index, in the cycle of the key templates of the week's
    sports (`key_cycle`), of the template the week's key sessions start from,
    or None to go on from the week before (`_first_after`). `build_week` asks
    with the week's target, W-RAMP judged and None; another caller may ask for
    the heaviest week whatever the target and the fitness.

    0. Only the week's first `planned_days` days are planned, and only their
       windows are read; every bound comes from the merged view of its phase.
    1. Thresholds (`_thresholds`).
    2. The counts (`_counts`).
    3. For a count k: k templates of the cycle, walked from `first` on,
       wrapping round, a template skipped when its sport already has its
       `per_sport_max` (`_choose`); each at its level (`_level`), made by
       `key_session`. For the bike alone, the bike's templates in the file's
       order, k of them from `first` on.
    4. They are placed by `place_keys`; a count whose sessions cannot all be
       placed has no week.
    5. Easy training (`_Easy`): the slots of each planned sport
       (`slots_by_sport`), and the states of a walk over the sports, each an
       amount of each sport's easy training, a multiple of `STEP`, which gives
       the week of the key sessions and the sessions `allocate` and
       `fill_sessions` make of each amount. For the bike alone the states are
       the amounts of easy riding the slots lay out. States are tried from the
       top (`_Easy.top`) down by their totals, and the first that passes
       (`_Easy.passes`) is the count's week. When none passes, down to none,
       states are tried from the top up to what the slots hold, the target not
       looked at, and the first that passes is the count's week, marked above
       its target when its load is over it. With every easy session of one
       template that is the lightest week of the count that passes the checks;
       with templates of different load a second, a lighter one can exist
       (`_Easy`).
    6. What stopped it (`_Easy.limited_by`).

    When that finds nothing too, the count has no week, and `broken` names
    what the checks found in the attempt at the top, the state whose total is
    the top, or with no easy session when no state has that total; it is
    never empty (`CountWeek`).

    Bricks (the brick step of stage 3): the bricks asked in the week
    (`app.planner.bricks.asked`) that have a window (`brick_slots`) are worked
    with in every count. When no count has a week, the earliest of them is
    left out and every count is worked again, and so on, until a count has a
    week or no brick is left: the last try is exactly the week without
    bricks. A brick without a window changes nothing, so it is left out at
    once. Generate never refuses because of a brick.
    """
    phase = inputs.methodology.phase(inputs.week.phase)
    refused = _thresholds(phase, inputs)
    if refused is not None:
        return refused
    days = inputs.week.week.days[: inputs.week.planned_days]
    context = WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in days},
        limits=inputs.limits,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        planned_days=inputs.week.planned_days,
    )
    cycle = key_cycle(phase, inputs.sports)
    if first is None:
        first = _first_after(cycle, inputs.before)
    elif isinstance(first, bool) or not 0 <= first < len(cycle):
        raise ValueError("the first template is the index of one of the phase's key templates")
    preferences = inputs.preferences
    bricks = [
        found
        for day, kind in asked(
            preferences.bricks,
            inputs.week.week,
            inputs.week.planned_days,
            preferences.rest_day,
            inputs.sports,
        )
        if (
            found := brick_slots(
                day,
                kind,
                context.windows.get(day, ()),
                phase=phase,
                preferences=preferences,
                snapshot=inputs.snapshot,
            )
        )
        is not None
    ]
    counts = _counts(phase, inputs.week.planned_days, inputs.sports)
    while True:
        weeks = tuple(
            _count_week(
                count,
                inputs=inputs,
                phase=phase,
                context=context,
                days=days,
                cycle=cycle,
                first=first,
                target=target,
                judge_ramp=judge_ramp,
                bricks=bricks,
            )
            for count in counts
        )
        if not bricks or any(one.built is not None for one in weeks):
            return weeks
        # The earliest brick is left out, and the week is worked again.
        bricks = bricks[1:]


def _distance(week: PlannedWeek, phase: Methodology) -> float:
    """How far the week's shares of time in the three zones are from the phase's targets:
    the sum over low, moderate and high of |share - target| (spec 9.2, 11.1). A week of no
    planned time is as far as can be."""
    in_zones = [time_in_zones(one.steps) for one in week.sessions]
    total = sum(one.total for one in in_zones)
    if total == 0:
        return math.inf
    targets = phase.intensity_distribution.zones
    return math.fsum(
        abs(sum(one.seconds(zone) for one in in_zones) / total - getattr(targets, zone).target)
        for zone in ZONES
    )


def _chosen(weeks: Sequence[BuiltWeek], phase: Methodology) -> BuiltWeek:
    """The week chosen among the counts' weeks, given from the most key sessions down.

    Weeks within the target come before any week above it. Among them, the
    nearest the phase's shares (`_distance`), a tie within `TIED` going to more
    key sessions. When every week is above the target, the lowest load, a tie
    going to fewer key sessions.
    """
    within = [one for one in weeks if not one.above_target]
    if within:
        best, nearest = within[0], _distance(within[0].week, phase)
        for one in within[1:]:
            distance = _distance(one.week, phase)
            if distance < nearest - TIED:
                best, nearest = one, distance
        return best
    fewer_first = list(reversed(weeks))
    best = fewer_first[0]
    for one in fewer_first[1:]:
        if one.load < best.load - TIED:
            best = one
    return best


def _no_week(least: CountWeek, windows: Mapping[date, Sequence[Window]]) -> Refusal:
    """Why no count has a week, from the least count tried (spec 10.3).

    For key sessions not placed: `no_window_for_a_key_session` when none of
    them has, on a planned day, a window that allows its sport and is at least
    as long as it; otherwise `key_sessions_cannot_be_placed`.
    """
    if least.placed is None:
        long_enough = any(
            length_seconds(one) >= key.seconds
            for key in least.keys
            for of_day in windows.values()
            for one in of_day
            if one.sports is None or key.sport in one.sports
        )
        return _refusal(
            "key_sessions_cannot_be_placed" if long_enough else "no_window_for_a_key_session"
        )
    return _refusal("no_week_passes", least.broken)


def build_week(inputs: WeekInputs) -> BuiltWeek | Refusal:
    """The week of the outline made into planned sessions, or why it cannot be.

    Pure, and it never raises on inputs its constructors accepted. The week of
    every count of key sessions is worked out by `weeks_by_count`, with the
    week's target and W-RAMP judged, going on from the week before. Of the
    counts that have a week, one is chosen (`_chosen`); its sessions are in
    order of day and start. When none has a week, the least count tried says
    why (`_no_week`):

    - its key sessions could not be placed, and none of them has a window of
      a planned day that allows its sport and is as long as it:
      `no_window_for_a_key_session`;
    - they could not be placed otherwise: `key_sessions_cannot_be_placed`;
    - they were placed and no state of the easy training passed:
      `no_week_passes`, with the invariants its attempt at the top broke, or
      its key sessions alone when no state has the top's total.

    A week within its target comes before any week above it. When every
    count's week is above its target, the one of the lowest load is chosen, a
    tie within `TIED` going to fewer key sessions: usually, but not by rule,
    the fewest key sessions. The answer says that the week is above its target
    (`BuiltWeek.above_target`).

    A week of no planned days is built with no session (spec 10.2): only no
    key session and no easy session are left, and the checks find nothing in
    an empty week.
    """
    answer = weeks_by_count(inputs, target=inputs.week.target_load, judge_ramp=True, first=None)
    if isinstance(answer, Refusal):
        return answer
    weeks = [one.built for one in answer if one.built is not None]
    if weeks:
        return _chosen(weeks, inputs.methodology.phase(inputs.week.phase))
    days = inputs.week.week.days[: inputs.week.planned_days]
    return _no_week(answer[-1], {day: inputs.windows.get(day, ()) for day in days})
