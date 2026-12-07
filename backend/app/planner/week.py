"""The week builder: a week of the outline made into planned sessions (spec 10.2, 10.3).

One pure function, `build_week`, puts together what the planner's other parts
make: the key sessions (`app.planner.sessions`), of every sport the week is
planned for (`WeekInputs.sports`, `key_cycle`), where they go
(`app.planner.schedule`), where the easy rides go and how long each is
(`app.planner.fill`), and the checks of a finished week
(`app.validation.week`). It writes none of their rules again. The easy
sessions are rides alone so far, whatever sports the week is planned for.

It answers a week whose every session passes the checks of spec 11.1, or a
refusal that says why there is none, in a fixed sentence with no number and
nothing of the athlete's. The same inputs give an equal answer.

The work is `weeks_by_count`, which answers the week of every count of key
sessions for a target or none, with W-RAMP judged or not; `build_week` asks it
with the week's own target and chooses between the counts.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time
from itertools import pairwise
from typing import Literal, get_args

from app.athlete.availability import Limits, Window, length_seconds
from app.athlete.preferences import Preferences
from app.athlete.week import DAYS_IN_A_WEEK
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import (
    Environment,
    FillTemplate,
    KeyTemplate,
    Methodology,
    PhaseName,
    Sport,
)
from app.planner.fill import STEP, Slot, allocate, fill_sessions, fill_slots
from app.planner.model import PlannedSession, PlannedWeek, Snapshot
from app.planner.outline import OutlineWeek
from app.planner.schedule import place_keys
from app.planner.sessions import anchors, fill_session, key_session
from app.planner.zones import ZONES, time_in_zones
from app.validation.violation import InvariantId, Violation
from app.validation.week import ON_THE_BOUND, WeekContext, validate_week

# What stopped the easy riding from being five minutes longer.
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

# The sport of stage 2's key sessions and easy rides, and the sport a week is
# planned for unless told otherwise.
BIKE: Sport = "bike"
RUN: Sport = "run"
SWIM: Sport = "swim"
# Every sport, in the order a week's sports are given: bike, run, swim.
SPORTS: tuple[Sport, ...] = get_args(Sport)

# The environments of the easy runs and swims a week cannot do without. A run
# goes outdoors first and on the treadmill where the outdoor template does not
# fit, so both are needed; a swim goes to the pool alone, since open water is
# not planned yet.
RUN_FILL_ENVIRONMENTS: frozenset[Environment] = frozenset({"outdoor", "treadmill"})
SWIM_FILL_ENVIRONMENTS: frozenset[Environment] = frozenset({"pool"})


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
    stopped the easy riding from being longer, judged on the next amount the
    slots can lay out (spec 10.2 item 5). `above_target` says that the week's
    load is over its target: no amount of easy riding within the target passed
    the checks for the chosen count of key sessions, and the week planned is the
    key sessions alone, or with the first amount from the top up that passes,
    the target not looked at (`_count_week`).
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
    needed: one that cannot be resolved is simply not used (`fill_slots` passes
    it over).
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

# What a finding of the checks says stopped the easy riding (spec 11.1): any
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


@dataclass(frozen=True)
class _Easy:
    """The easy riding of one count of key sessions, as placed (spec 10.2 item 5).

    Amounts are searched from the top down within the target, no easy riding
    being tried even above it; when none passes, from the top up with the
    target not looked at, and the first that passes is planned, even above the
    target (`_count_week`). With every easy ride of one template the load grows
    with the amount, so no amount below the top is over the target and that
    first one is the least easy riding that passes. With two easy-ride
    templates of different load a second in one week, an amount below the top
    can be over the target: it is skipped on the way down and not tried again,
    so less easy riding that passes can exist.
    """

    inputs: WeekInputs
    phase_name: PhaseName
    context: WeekContext
    keys: tuple[PlannedSession, ...]
    slots: tuple[Slot, ...]
    target: float | None
    judge_ramp: bool
    long_share: float | None

    @property
    def key_seconds(self) -> int:
        return sum(one.seconds for one in self.keys)

    @property
    def key_load(self) -> float:
        return math.fsum(one.load for one in self.keys)

    @property
    def room(self) -> int:
        """What the slots hold: their mosts, added up."""
        return sum(one.most for one in self.slots)

    @property
    def hours_most(self) -> int | None:
        """The athlete's most of weekly hours, in seconds, or None."""
        minutes = self.inputs.limits.weekly_minutes_max
        return None if minutes is None else minutes * 60

    def sessions(self, seconds: int) -> tuple[PlannedSession, ...] | None:
        """The week's sessions with `seconds` of easy riding, or None when the slots cannot
        lay it out."""
        if seconds == 0:
            return self.keys
        lengths = allocate(
            self.slots,
            seconds,
            other_sessions=len(self.keys),
            other_seconds=self.key_seconds,
            long_share=self.long_share,
        )
        if lengths is None:
            return None
        return (*self.keys, *fill_sessions(self.slots, lengths, self.inputs.snapshot))

    def week(self, sessions: Iterable[PlannedSession]) -> PlannedWeek:
        return PlannedWeek(self.inputs.week.week, self.phase_name, _in_order(sessions))

    def over_target(self, load: float) -> bool:
        return self.target is not None and load > self.target + ON_THE_BOUND

    def found(self, sessions: Iterable[PlannedSession]) -> list[Violation]:
        return _found(self.week(sessions), self.context, self.judge_ramp)

    def top(self) -> int:
        """The most easy riding searched: the lowest of what the slots hold, the weekly hours
        less the key sessions' time, and what the target leaves of load over the lowest load
        a second of the slots' templates, rounded up to a step; then rounded down to a step,
        and never under 0.

        Every easy ride holds one steady step, so its load grows in proportion to
        its length, and no amount above the target's part can be within the
        target: that part is rounded up so as never to fall under what the target
        allows.
        """
        bounds = [self.room]
        hours = self.hours_most
        if hours is not None:
            bounds.append(hours - self.key_seconds)
        if self.target is not None and self.slots:
            monday = self.inputs.week.week.first_day
            per_second = min(
                fill_session(
                    one.template, 3_600, day=monday, start=_MADE_AT, snapshot=self.inputs.snapshot
                ).load
                / 3_600
                for one in self.slots
            )
            bounds.append(_up((self.target - self.key_load) / per_second))
        return max(_down(min(bounds)), 0)

    def passes(
        self, seconds: int, *, within_target: bool = True
    ) -> tuple[PlannedSession, ...] | None:
        """The week's sessions with `seconds` of easy riding when that attempt passes, or
        None.

        It passes when the slots lay it out (no easy riding needs none), its load
        is at most the target when `within_target` (no easy riding is tried even
        above it), and the checks find nothing.
        """
        sessions = self.sessions(seconds)
        if sessions is None:
            return None
        if (
            within_target
            and seconds > 0
            and self.over_target(math.fsum(one.load for one in sessions))
        ):
            return None
        if self.found(sessions):
            return None
        return sessions

    def limited_by(self, seconds: int) -> LimitedBy:
        """What stopped the easy riding at `seconds`, judged on the next amount above it,
        going up by `STEP` to what the slots hold, that the slots lay out.

        With none: `windows`. Otherwise the first that holds of that amount:
        `hours` (over the athlete's most of weekly hours), `target` (its load over
        the target), and then what the checks find first in it, in the table's
        order (`_LIMITED_BY`, `windows` for any other invariant). An amount the
        slots cannot lay out, below a ride's least or between one ride at its most
        and two at their leasts, says nothing of what stopped the week.
        """
        more = seconds + STEP
        sessions = None
        while more <= self.room:
            sessions = self.sessions(more)
            if sessions is not None:
                break
            more += STEP
        if sessions is None:
            return "windows"
        hours = self.hours_most
        if hours is not None and self.key_seconds + more > hours:
            return "hours"
        if self.over_target(math.fsum(one.load for one in sessions)):
            return "target"
        for one in self.found(sessions):
            return _LIMITED_BY.get(one.invariant, "windows")
        # Cannot happen. The amount judged lays out and is above `seconds`. If it
        # is at most the top, `seconds` was found from the top down, which tried
        # that amount first and saw it fail: its load was over the target or the
        # checks found something, and one of those is named above. If it is
        # above the top (always so when `seconds` was found from the top up, at
        # the top or above it) and at most what the slots hold, the top is below
        # what the slots hold, so the weekly hours or the target set it, and any
        # amount past the top breaks that bound (`top`).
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
) -> CountWeek:
    """The week of one count of key sessions (spec 10.2 items 4 and 5, 10.3)."""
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
    )
    if placed is None:
        return CountWeek(count=count, keys=keys, placed=None, built=None, broken=())
    long = phase.fill_sessions.long_session.get(BIKE)
    easy = _Easy(
        inputs=inputs,
        phase_name=phase_name,
        context=context,
        keys=placed,
        slots=fill_slots(
            phase=phase,
            days=days,
            windows=context.windows,
            keys=placed,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
        ),
        target=target,
        judge_ramp=judge_ramp,
        long_share=long.max_share_of_week if long is not None else None,
    )
    top = easy.top()
    # From the top down within the target; then, when nothing passes, from the
    # top up to what the slots hold with the target not looked at: the first
    # amount that makes the key sessions pass the checks, the least that does
    # when every easy ride is of one template (`_Easy`).
    tries = [
        *((seconds, True) for seconds in range(top, -1, -STEP)),
        *((seconds, False) for seconds in range(top, easy.room + 1, STEP)),
    ]
    for seconds, within_target in tries:
        sessions = easy.passes(seconds, within_target=within_target)
        if sessions is None:
            continue
        load = math.fsum(one.load for one in sessions)
        built = BuiltWeek(
            week=easy.week(sessions),
            load=load,
            limited_by=easy.limited_by(seconds),
            above_target=easy.over_target(load),
        )
        return CountWeek(count=count, keys=keys, placed=placed, built=built, broken=())
    fullest = easy.sessions(top)
    if fullest is None:
        fullest = placed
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
    5. Easy riding (`_Easy`): an amount of it, a multiple of `STEP`, gives the
       week of the key sessions and the rides `allocate` and `fill_sessions`
       make of it. Amounts are tried from the top (`_Easy.top`) down by
       `STEP`, and the first that passes (`_Easy.passes`) is the count's week.
       When none passes, down to none, amounts are tried from the top up by
       `STEP` to what the slots hold, the target not looked at, and the first
       that passes is the count's week, marked above its target when its load
       is over it. With every easy ride of one template that is the lightest
       week of the count that passes the checks; with two templates of
       different load a second, a lighter one can exist (`_Easy`).
    6. What stopped it (`_Easy.limited_by`).

    When that finds nothing too, the count has no week, and `broken` names
    what the checks found in the attempt at the top, or with no easy riding
    when the slots cannot lay the top out; it is never empty (`CountWeek`).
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
    return tuple(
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
        )
        for count in _counts(phase, inputs.week.planned_days, inputs.sports)
    )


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
    - they were placed and no amount of easy riding passed: `no_week_passes`,
      with the invariants its attempt at the top broke, or its key sessions
      alone when the slots cannot lay the top out.

    A week within its target comes before any week above it. When every
    count's week is above its target, the one of the lowest load is chosen, a
    tie within `TIED` going to fewer key sessions: usually, but not by rule,
    the fewest key sessions. The answer says that the week is above its target
    (`BuiltWeek.above_target`).

    A week of no planned days is built with no session (spec 10.2): only no
    key session and no easy riding are left, and the checks find nothing in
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
