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

A week may come with a brief (`WeekInputs.brief`, `app.planner.brief`; the week
brief, stage 3): its days, bricks, split, key sessions and long sessions, each
read only when it is set, take the place of what the builder would choose. A
week with no brief, or with a brief that sets nothing, is built exactly as
before.

A week may hold kept sessions (`WeekInputs.kept`, step 14 of stage 3): sessions
of the week already there that stay exactly as they are, which the builder
plans around. A kept session is a session already placed that the builder may
not move: it is counted wherever the placed key sessions are, for windows, days,
sports of a day, seconds and load, key or not. Every week judged holds the kept
sessions, and a violation counts only when its invariant, case and where are not
among those of the week of the kept sessions alone (`_baseline`, a ruling
approved with the plan, R5). A week with no kept session is built exactly as
before.

A week may be asked for double threshold days (`WeekInputs.doubles`;
double-threshold days, stage 3): two threshold sessions on a day the athlete
named, on a phase whose file plans them (`app.planner.doubles`). They are placed
before the key sessions and the week is built around them; a double day that
cannot be held is left out and the week is worked again, the last try being the
week without them. A week with none wished is built exactly as before.

A week may lean to one sport and hold a threshold test (`WeekInputs.focus`,
`WeekInputs.test`; step 16 of stage 3, part 2): a week of a marker goal's focus
block chooses about half its key sessions in the goal's sport, and the goal's
test week holds the test as its one key session, as late in the week as the
rules allow; a test that cannot be held is left out, and the week is worked again
without it. The day before the test is a light day for the builder's own sessions
(the eve, `_eve`; the athlete's decision of 2026-12-10): its easy sessions last
their least, it is no long session's day and holds no brick; a week the light eve
leaves with no week is worked again without it. A week with neither is built
exactly as before.

A key template marked `long` (long distance, stage 3) is, in a week that takes it,
its sport's long session of that week: it wishes its sport's long day
(`app.planner.schedule.place_keys`), its sport gets no easy session called long
(`_Easy.long_kept`, `slots_by_sport`), it gives way where the athlete already said
what the sport's long session is (`_instead_of_long`), and a count that cannot hold
it is tried again with the sport's next template not marked long (`_with_bricks`).
Whether a session is its sport's long one is `app.validation.week.is_long`, which
W-CROSS reads too. A week whose phase marks no template is built exactly as before.

A week may aim at a load a brief asked above the most (`WeekInputs.load_as_typed`;
decided by the athlete on 2026-12-11): it is built with W-RAMP not judged, and what
W-RAMP finds of the week chosen is answered as its warnings (`BuiltWeek.warnings`),
never as a fault of the engine. Every other rule is judged as for any week. A week not
so asked is built exactly as before.

A week may be asked for the benchmark ride (`WeekInputs.benchmark`; step B4, the
athlete's approval of 2026-12-30): while a benchmark series runs, a recovery week
holds the ride by itself, in place of that much easy riding
(`app.planner.benchmarks`). The ride is placed before the key sessions, on the latest
day that takes it, and the week is built around it; a day that gives no week within
its target, with the ride held rightly and as many key sessions as the week without
it, gives way to the day before, and the last try is exactly the week without the
ride. A week not asked for one is built exactly as before.
"""

import math
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, time, timedelta
from fractions import Fraction
from itertools import chain, pairwise
from typing import Literal

from app.athlete.availability import WEEKDAYS, Limits, Weekday, Window, length_seconds
from app.athlete.bricks import BRICKS, BrickKind
from app.athlete.preferences import Preferences
from app.athlete.week import DAYS_IN_A_WEEK
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import (
    FillTemplate,
    KeyTemplate,
    Methodology,
    NamedFormat,
    PhaseName,
    Sport,
)
from app.methodology.threshold_tests import ThresholdTest
from app.planner import benchmarks
from app.planner.bricks import asked, brick_slots, legs
from app.planner.brief import WeekBrief, narrowed
from app.planner.brief import shares as brief_shares
from app.planner.distance import hold_distance, planned_phase
from app.planner.doubles import DoubleDay, asked_days, planned_doubles
from app.planner.events import (
    after_an_a_event,
    closed_days,
    event_days,
    keys_given_up,
    light_days,
)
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
from app.planner.focus import alternated, focus_counts
from app.planner.model import EventDay, PlannedSession, PlannedWeek, Snapshot
from app.planner.outline import OutlineWeek
from app.planner.schedule import Finding, finding, free_windows, place_keys
from app.planner.sessions import anchors, can_make_test, fill_session, key_session, test_session
from app.planner.zones import ZONES, time_in_zones
from app.validation.violation import InvariantId, Violation
from app.validation.week import (
    ON_THE_BOUND,
    WeekContext,
    long_key_ids,
    long_sports,
    sessions_per_day_max,
    validate_week,
)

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
    "long_session_does_not_fit",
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
    # Said only of a week whose brief asks a long session (the week brief, stage 3).
    "long_session_does_not_fit": "The long session asked does not fit this week.",
    "no_week_passes": "No week that the windows can hold passes the methodology's rules.",
}


def _limited_by_of(training: str) -> dict[LimitedBy, str]:
    """One fixed sentence for each thing that stops the easy `training` (spec 10.2, "What
    stopped it"), with no number and nothing of the athlete's. `windows` is also what an
    empty week says, and what a rule about where sessions go says. The values were
    decided by the athlete on 2026-12-03; the words are of the plain-words pass of
    2026-12-22."""
    return {
        "target": f"More {training} would take the week over its target load.",
        "hours": f"More {training} would take the week over your weekly hours.",
        "windows": f"No more {training} fits in your availability windows.",
        "distribution": (
            f"More {training} would break the methodology's shares of time in each zone."
        ),
        "ramp": f"More {training} would raise fitness faster than the methodology allows.",
    }


LIMITED_BY: dict[LimitedBy, str] = _limited_by_of("easy riding")
# The same sentences for a week of one sport, of each sport, and for a week of
# several sports: a ruling of the planner of step 9 of stage 3. The bike's are
# `LIMITED_BY` itself.
_LIMITED_BY_OF_SPORT: dict[Sport, dict[LimitedBy, str]] = {
    "bike": LIMITED_BY,
    "run": _limited_by_of("easy running"),
    "swim": _limited_by_of("easy swimming"),
}
_LIMITED_BY_OF_SEVERAL: dict[LimitedBy, str] = _limited_by_of("easy training")


def limited_by_sentence(case: LimitedBy, sports: Sequence[Sport]) -> str:
    """The fixed sentence of what stopped the easy training of a week planned for `sports`:
    for one sport, `LIMITED_BY`'s sentence said of easy riding, running or swimming; for
    several, of easy training. No sport is a ValueError."""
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

    `brief` is the week's brief (`app.planner.brief.WeekBrief`; the week brief,
    stage 3), None by default: what it sets takes the place of what the builder
    would choose, and a field it leaves None is chosen as without a brief. Its
    caller checks it first (`app.planner.brief.check`); what no checked brief can
    ask is refused here with a ValueError: a split that does not name exactly the
    week's sports or gives one a share of 0, a key session that is not a key
    template of the week's phase, is of a sport not planned or asks a level its
    template does not have, and a long session of a sport not planned, with no
    long session or no easy template in the phase, or not a multiple of `STEP`.
    Its load is not read here: the outline's target carries it.

    `kept` are sessions of the week that are there already and stay exactly as
    they are (step 14 of stage 3), none by default: a tuple of
    `PlannedSession`, each on a day of the week, or a ValueError. They may lie
    on any day of the week, the days after the planned ones included, inside a
    window or not, and may break rules. The week built holds every one of them
    untouched and the sessions the builder adds around them.

    `shares` is the athlete's own split (events, stage 3) as exact fractions by
    sport, None by default: the shares a sport is furthest behind by when the
    brief sets no split, in place of `SHARES` (`planned_shares`). A brief's split
    comes first, then `shares`, then `SHARES`. Shares that do not name exactly the
    week's sports, hold one that is not a `Fraction` above 0, or do not add up to
    1 exactly are a ValueError.

    `events` are the events near the week, by their day (`EventDay`, step 15 of
    stage 3, part 2), none by default: the week is checked against them
    (`WeekContext.events`), its count of key sessions gives up one for each B and
    C event on its days (`_counts`), no key session and no brick goes on a lighter
    day, and an easy session there lasts its least (`slots_by_sport`). The day of
    a B or a C event is closed by the caller, as the store closes it: windows on
    it, or events that are not a tuple of `EventDay`, are a ValueError. With no
    event, or only events far from the week, it is built exactly as before them.

    `doubles` are the weekdays wished for double threshold days in this week
    (double-threshold days, stage 3), none by default: in weekday order, each
    once, or a ValueError. Whoever fills it decides in which weeks; the builder
    takes it as given and reads it only on a phase whose file has a
    `double_days` block (`weeks_by_count`).

    `focus` is the sport the week's key sessions lean to (step 16 of stage 3,
    part 2), None by default: a sport of `sports`, or a ValueError. `test` is
    the threshold test the week holds (`app.methodology.threshold_tests`), None
    by default: of a sport of `sports`, and with a `focus` only of that sport
    (a test week is a week of its focus block), or a ValueError. Whoever fills
    them reads the marker goal (`app.planner.focus`); the builder takes them as
    given (`weeks_by_count`).

    `distance` is the plan's distance (long distance, stage 3), a named triathlon
    format or None, None by default, or a ValueError: the week reads the key
    templates of the phase that a plan of that distance takes
    (`app.planner.distance.planned_phase`), for its cycle, its counts, a brief's
    key sessions, its double days and the thresholds it needs. With None, on a
    file whose key templates carry no distance, it is built exactly as before.

    `load_as_typed` says that the week's target is a load a brief asked, the
    athlete's or the coach's, above the most the methodology would ask (decided by the athlete on
    2026-12-11; `app.planner.brief.load_as_typed`), False by default: W-RAMP is then
    not among the checks a week must pass, and what it finds of the week built is its
    warnings (`BuiltWeek.warnings`). Whoever fills it decides; the builder takes it
    as given. With False the week is built exactly as before.

    `benchmark` is the benchmark ride the week is asked to hold (step B4; the
    athlete's approval of 2026-12-30), None by default: the ride and the FTP of its
    series in whole watts (`app.planner.benchmarks.Asked`), held as an editing's is
    (a shipped benchmark, an FTP that is a whole number above zero), and asked only
    with the bike among `sports` and with no `test`, or a ValueError. Whoever fills
    it decides in which weeks (`app.planner.benchmarks.wished`: a recovery week
    while a series runs); the builder takes it as given and tries it on the week's
    days, the latest first (`weeks_by_count`, the benchmark's try). A week that
    cannot hold it is the week built without it. With None the week is built exactly
    as before.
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
    brief: WeekBrief | None = None
    kept: tuple[PlannedSession, ...] = ()
    shares: Mapping[Sport, Fraction] | None = None
    events: tuple[EventDay, ...] = ()
    doubles: tuple[Weekday, ...] = ()
    focus: Sport | None = None
    test: ThresholdTest | None = None
    distance: NamedFormat | None = None
    load_as_typed: bool = False
    benchmark: benchmarks.Asked | None = None

    def __post_init__(self) -> None:
        hold_distance(self.distance)
        if not isinstance(self.load_as_typed, bool):
            raise ValueError("whether a week's load is taken as typed is true or false")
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
        if self.brief is not None:
            if not isinstance(self.brief, WeekBrief):
                raise ValueError("a week's brief is a WeekBrief")
            _hold_to_the_week(self.brief, self)
        if not isinstance(self.kept, tuple):
            raise ValueError("a week's kept sessions are a tuple")
        week = self.week.week
        for one in self.kept:
            if not isinstance(one, PlannedSession):
                raise ValueError("a week's kept session is a PlannedSession")
            if not week.first_day <= one.day <= week.last_day:
                raise ValueError("a week's kept session is on a day of the week")
        if self.shares is not None:
            _hold_shares(self.shares, self.sports)
        hold_events(self.events, self.windows)
        if not _in_weekday_order(self.doubles):
            raise ValueError("a week's double days are weekdays in weekday order, each once")
        if self.focus is not None and self.focus not in self.sports:
            raise ValueError("a week's focus is one of its sports")
        if self.test is not None:
            if not isinstance(self.test, ThresholdTest):
                raise ValueError("a week's test is a ThresholdTest")
            if self.test.sport not in self.sports:
                raise ValueError("a week's test is of one of its sports")
            if self.focus is not None and self.test.sport != self.focus:
                raise ValueError("a week's test is of its focus, when it has one")
        benchmarks.hold_benchmark(self.benchmark, self.sports)
        if self.benchmark is not None and self.test is not None:
            # A test week never holds the ride (the athlete's approval of 2026-12-30).
            raise ValueError("a week is asked for the benchmark ride or for a test, never both")


def hold_events(events: object, windows: Mapping[date, Sequence[Window]]) -> None:
    """Refuse, with a ValueError, events that are not a tuple of `EventDay`, and windows on
    the day of a B or a C event (`closed_days`), which the caller closes
    (`WeekInputs.events`, `app.planner.plan.PlanInputs.events`)."""
    if not isinstance(events, tuple) or not all(isinstance(one, EventDay) for one in events):
        raise ValueError("the events are a tuple of EventDay")
    if any(windows.get(day) for day in closed_days(events)):
        raise ValueError("the day of a B or a C event has no window")


def _in_weekday_order(days: object) -> bool:
    """Whether `days` is a tuple of weekdays, each once, in weekday order."""
    if not isinstance(days, tuple):
        return False
    if not all(isinstance(one, str) and one in WEEKDAYS for one in days):
        return False
    places = [WEEKDAYS.index(one) for one in days]
    return all(earlier < later for earlier, later in pairwise(places))


def _hold_shares(shares: Mapping[Sport, Fraction], sports: tuple[Sport, ...]) -> None:
    """Refuse, with a ValueError, shares of the athlete's own split that no week can read
    (`WeekInputs.shares`)."""
    if not isinstance(shares, Mapping) or set(shares) != set(sports):
        raise ValueError("the athlete's shares name every sport of the week, and no other")
    if not all(isinstance(share, Fraction) and share > 0 for share in shares.values()):
        raise ValueError("the athlete's shares are fractions above 0")
    if sum(shares.values(), Fraction(0)) != 1:
        raise ValueError("the athlete's shares add up to 1")


def _hold_to_the_week(brief: WeekBrief, inputs: WeekInputs) -> None:
    """Refuse, with a ValueError, what a brief that passed its check against the week cannot
    ask (`WeekInputs`)."""
    phase = planned_phase(inputs.methodology, inputs.week.phase, inputs.distance)
    if brief.split is not None:
        if set(brief.split) != set(inputs.sports):
            raise ValueError("a brief's split names every sport of the week, and no other")
        if any(share <= 0 for share in brief.split.values()):
            raise ValueError("a brief's split gives every sport of the week a share above 0")
    if brief.keys is not None:
        by_id = {one.id: one for one in phase.key_sessions.templates}
        for choice in brief.keys:
            template = by_id.get(choice.template)
            if template is None:
                raise ValueError("a key session asked is a key template of the week's phase")
            if template.sport not in inputs.sports:
                raise ValueError("a key session asked is of a sport the week is planned for")
            if choice.level is not None and (
                template.levels is None or choice.level >= len(template.levels)
            ):
                raise ValueError("a key session's level asked is one of its template's levels")
    if brief.long is not None:
        for sport, seconds in brief.long.items():
            if (
                sport not in inputs.sports
                or sport not in LONG_SPORTS
                or not any(one.sport == sport for one in phase.fill_sessions.templates)
            ):
                raise ValueError("a long session asked is of a planned sport that has one")
            if seconds % STEP:
                raise ValueError("a long session asked lasts a multiple of 300 seconds")
    if brief.keys is not None and brief.long is not None:
        by_id = {one.id: one for one in phase.key_sessions.templates}
        if any(
            by_id[one.template].long and by_id[one.template].sport in brief.long
            for one in brief.keys
        ):
            raise ValueError(
                "a brief asks no long key session beside a long session's length of its sport"
            )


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

    `warnings` are the violations of W-RAMP the week holds when its load is its
    brief's as typed (`WeekInputs.load_as_typed`; decided by the athlete on
    2026-12-11), in the validator's order: a manual choice, stored with the week as
    warnings (spec 11.1, D15). Empty for every other week, which passes W-RAMP.
    """

    week: PlannedWeek
    load: float
    limited_by: LimitedBy
    above_target: bool
    warnings: tuple[Violation, ...] = ()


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
    `long_fits` is False when the sessions were placed and a long session the
    week's brief asks could not be laid out in any state of the easy training
    (`_Easy.start`; the week brief, stage 3): the count then has no week and
    nothing else was tried. It is True otherwise, and always without a brief
    that asks a long session. `broken` names, when the sessions were placed,
    the long session fits and no week passed, the invariants the attempt at
    the top broke when the slots lay the top out, and otherwise those of the
    lowest state (`_Easy.start`: the key sessions alone, or with the long
    session asked), each once, in the order of the table of spec 11.1; it is empty otherwise. It is
    never empty for sessions placed with no week when the long session fits:
    had the checks found nothing in that attempt, the search with the target
    not looked at would have passed it (`_count_week`).
    """

    count: int
    keys: tuple[PlannedSession, ...]
    placed: tuple[PlannedSession, ...] | None
    built: BuiltWeek | None
    broken: tuple[InvariantId, ...]
    long_fits: bool = True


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


def _counts(
    phase: Methodology,
    planned_days: int,
    sports: Sequence[Sport],
    given_up: int = 0,
    after_a_event: bool = False,
) -> list[int]:
    """The counts of key sessions tried, from the most down to the least.

    The most is the lower of `per_week.max` and the sum of `per_sport_max` over
    the sports of the cycle (`key_cycle`), a sport it does not name counting 0;
    the least is `per_week.min`, or 0 in a week of fewer than seven planned
    days, which W-KEYS does not hold to its least (spec 11.1). Both are lowered
    by `given_up`, the key sessions the B and C events on the week's days stand
    for (`keys_given_up`; step 15 of stage 3), never below 0. When the most is
    under the least, only the most. For the bike alone, the most is the lower
    of `per_week.max` and the bike's `per_sport_max`. In a week that comes after
    an A event (`after_a_event`, `app.planner.events.after_an_a_event`; the
    athlete's answer of 2026-12-10, step 17 of stage 3: "No key session that
    week") the most and the least are 0: only the count of none. Such a week
    holds easy sessions only and stops where W-DIST stops it, under 4 h on the
    Polarized file, short of its recovery load; it says so by its `limited_by`,
    and no check is loosened for it (the athlete, 2026-12-10: "Accept the
    lighter week"). The next week's key sessions start the rotation again from
    its first template, as after any week with no key session (`_first_after`;
    the athlete, 2026-12-10: "Accept the restart").
    """
    if after_a_event:
        return [0]
    bounds = phase.key_sessions
    reachable = sum(bounds.per_sport_max.get(one, 0) for one in _cycle_sports(phase, sports))
    most = max(min(bounds.per_week.max, reachable) - given_up, 0)
    least = max((bounds.per_week.min if planned_days == DAYS_IN_A_WEEK else 0) - given_up, 0)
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


def _choose_beside(
    cycle: Sequence[KeyTemplate],
    first: int,
    count: int,
    per_sport_max: Mapping[Sport, int],
    beside: Mapping[Sport, int],
) -> list[KeyTemplate]:
    """The `count` single key sessions of a week that holds double days (R3 of
    double-threshold days, stage 3): `beside` counts, for each sport, the double days
    that hold it, each once, toward its `per_sport_max`.

    The first is the next template of category `high` in the cycle walked from
    `first`, wrapping round, whose sport is still under its most; then the cycle is
    walked from `first` as `_choose` walks it, that high template passed over, each
    template taken while its sport is under its most. With no such high template, the
    walk alone. A count of 0 or no template chooses nothing.
    """
    chosen: list[KeyTemplate] = []
    if count == 0 or not cycle:
        return chosen
    taken = Counter(beside)
    high: str | None = None
    for at in range(len(cycle)):
        template = cycle[(first + at) % len(cycle)]
        if template.category == "high" and taken[template.sport] < per_sport_max.get(
            template.sport, 0
        ):
            chosen.append(template)
            taken[template.sport] += 1
            high = template.id
            break
    for at in range(len(cycle) * count):
        if len(chosen) == count:
            break
        template = cycle[(first + at) % len(cycle)]
        if template.id == high:
            continue
        if taken[template.sport] < per_sport_max.get(template.sport, 0):
            chosen.append(template)
            taken[template.sport] += 1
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
    if last is None or last.template_id is None:
        return 0
    return (ids.index(last.template_id) + 1) % len(ids)


def _focus_chosen(
    phase: Methodology,
    sports: Sequence[Sport],
    focus: Sport | None,
    before: Sequence[PlannedSession],
    count: int,
) -> list[KeyTemplate] | None:
    """The `count` templates of a week that leans to `focus` (step 16 of stage 3, part 2;
    the athlete's picks 1 and 4, rulings 6 and 7), or None when the focus changes nothing.

    It changes nothing with no focus, when the phase has no key template of the
    focus sport, or when the focus sport is the only sport of the cycle
    (`_cycle_sports`): the caller then chooses as without one. Otherwise there
    are two rotations, each by the rules of a week without a focus: the focus
    sport's cycle (`key_cycle` of it alone) carried on from the week before by
    `_first_after` over that cycle, and the other sports' cycle carried on by
    `_first_after` over that one. The count is shared out by `focus_counts`,
    each side's templates are those `_choose` walks from its own first, and they
    take the week's places in turn, the focus sport's first (`alternated`).
    """
    if focus is None:
        return None
    of_cycle = _cycle_sports(phase, sports)
    if focus not in of_cycle or of_cycle == (focus,):
        return None
    others = tuple(one for one in of_cycle if one != focus)
    most = phase.key_sessions.per_sport_max
    of_focus, of_others = focus_counts(
        count, most.get(focus, 0), sum(most.get(one, 0) for one in others)
    )
    focus_cycle = key_cycle(phase, (focus,))
    others_cycle = key_cycle(phase, others)
    return alternated(
        _choose(focus_cycle, _first_after(focus_cycle, before), of_focus, most),
        _choose(others_cycle, _first_after(others_cycle, before), of_others, most),
    )


def level_of(template: KeyTemplate, levels: Mapping[str, int]) -> int | None:
    """The template's level: `levels`'s, its first when not named, its last when past it.

    Public since the week brief (stage 3): the brief's reading on the API says the
    level a template would be planned at by this rule rather than repeat it."""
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

    A week brief (the week brief, stage 3) changes two things. Its split gives
    the shares `furthest_behind` reads (`shares`: the brief's split, else the
    athlete's own, else `SHARES` when None). A long
    session it asks of a sport (`long`) makes the sport's first slot last
    exactly that in every amount (`allocate`'s `first`), and the sport never
    stands at no easy time: its lowest amount is the least its slots lay out
    with that first slot, and the walk's first state (`start`) holds it, as it
    holds 0 for every other sport. That state takes the place of no easy
    session wherever it is used below. When a sport with a long session asked
    has no slot, or no amount lays its long session out, there is no state
    (`start` is None) and the count has no week.

    States are searched from the top down within the target, the first state
    of the walk being tried even above it; when none passes, from the top up
    with the target not looked at, and the first that passes is planned, even
    above the target (`_count_week`). With every easy session of one template the load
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

    The lighter days before a B event (`light_days` of the week's events; step 15
    of stage 3) hold slots that last exactly their least (`slots_by_sport`), and
    a long session a brief asks of a sport whose first slot is on one is laid out
    by no amount: there is then no state, as for a long session that fits no slot.
    A sport whose first slot is on a lighter day, which happens only when every
    slot of it is on one, has no long session that week: its easy sessions are
    all `fill` (`sessions`, ruling 18 of step 15 of stage 3), with the same slots
    and lengths as otherwise. `eve` is the eve of the week's test (`_eve`; step 16
    of stage 3, part 2), None by default, a lighter day like those for every rule
    here: the days are read in one place, `lighter` (`_lighter`).

    `keys` are the key sessions as placed and then the week's kept sessions
    (`WeekInputs.kept`, step 14 of stage 3): a kept session counts wherever a
    placed key session does, its time of its sport, its load of the week, a
    session of its sport for `allocate`, so that `allocate`'s comparison for
    W-LONG is the validator's own with the kept sessions in the week. A sport
    whose kept sessions hold one with the reason `long` gets no easy session
    called long (`long_kept`). What the checks find counts only beyond
    `baseline`, what the week of the kept sessions alone breaks, by invariant,
    case and where (`_baseline`); for none kept it is empty.

    `long_ids` are the ids of the phase's key templates marked `long` (long
    distance, stage 3), none by default: a key session of one, placed or kept, is
    its sport's long session as a kept long one is (`long_kept`), so the sport gets
    no easy session called long and its easy sessions are sized as with a kept
    long one.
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
    shares: Mapping[Sport, Fraction] | None = None
    long: Mapping[Sport, int] = field(default_factory=dict)
    baseline: frozenset[Finding] = frozenset()
    eve: date | None = None
    long_ids: frozenset[str] = frozenset()
    _lengths: dict[tuple[Sport, int], tuple[int, ...] | None] = field(
        default_factory=dict, compare=False, repr=False
    )
    _walk: list[State] = field(default_factory=list, compare=False, repr=False)
    _start: list[State | None] = field(default_factory=list, compare=False, repr=False)

    @property
    def sports(self) -> tuple[Sport, ...]:
        """The sports that have slots, in the order bike, run, swim."""
        return tuple(one for one in SPORTS if self.slots.get(one))

    @property
    def lighter(self) -> frozenset[date]:
        """The days lighter for the week's easy training (`_lighter`): the lighter days
        before a B event, and the eve of the week's test when there is one (`eve`)."""
        return _lighter(self.inputs, self.eve)

    @property
    def key_seconds(self) -> int:
        return sum(one.seconds for one in self.keys)

    @property
    def long_kept(self) -> frozenset[Sport]:
        """The sports whose long session the key and kept sessions hold already
        (`long_sports`): a kept session whose reason is `long`, or a key session, placed or
        kept, of a template marked long (`long_ids`). With none marked, a placed key
        session's reason is `key`, so only a kept one is here."""
        return long_sports(self.keys, self.long_ids)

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
        main ones are its other sessions, a held brick's main slot is always among
        those laid out (`at_least`), and the first slot lasts the long session asked of
        the sport, when there is one (`first`)."""
        if (sport, seconds) not in self._lengths:
            of_sport = [one for one in self.keys if one.sport == sport]
            slots = self.slots[sport]
            if sport in self.long and slots and slots[0].day in self.lighter:
                # A long session asked never lands on a lighter day (step 15 of stage
                # 3): with the sport's first slot on one, no amount lays it out.
                self._lengths[(sport, seconds)] = None
                return None
            self._lengths[(sport, seconds)] = allocate(
                slots,
                seconds,
                other_sessions=len(of_sport) + self.legs_of(sport),
                other_seconds=sum(one.seconds for one in of_sport) + self.legs_seconds_of(sport),
                long_share=self.long_shares.get(sport),
                at_least=1
                + max((at for at, one in enumerate(slots) if one.brick is not None), default=0),
                first=self.long.get(sport),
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

    @property
    def start(self) -> State | None:
        """The walk's first state: 0 for each sport, but for a sport whose long session a
        brief asks, its least amount (`next_amount` from 0); None when such a sport has no
        slot or no amount."""
        if not self._start:
            amounts: list[int] = []
            found: State | None = None
            if all(sport in self.sports for sport in self.long):
                for sport in self.sports:
                    least = self.next_amount(sport, 0) if sport in self.long else 0
                    if least is None:
                        break
                    amounts.append(least)
                else:
                    found = tuple(amounts)
            self._start.append(found)
        return self._start[0]

    def first(self) -> State:
        """`start`, which the caller has seen is a state."""
        start = self.start
        if start is None:
            # Cannot happen: `_count_week` asks for states only when there is one.
            raise ValueError("the easy training has a first state")
        return start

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
        moving = furthest_behind(seconds, able, self.shares)
        return tuple(
            nexts[sport] or 0 if sport == moving else amount
            for sport, amount in zip(sports, state, strict=True)
        )

    def _walked(self, upto: int | None) -> list[State]:
        """The walk from its first state, as far as the first state past `upto` seconds
        (None: to its end)."""
        walk = self._walk
        if not walk:
            walk.append(self.first())
        while upto is None or sum(walk[-1]) <= upto:
            following = self.after(walk[-1])
            if following is None:
                break
            walk.append(following)
        return walk

    def down(self, top: int) -> Iterator[State]:
        """The states whose total is at most `top`, the highest total first.

        For one sport or none, the amounts from `top` down that the slots lay
        out, and none unless a long session is asked: the same states, found
        without walking from the first.
        """
        if len(self.sports) <= 1:
            for seconds in range(top, 0, -STEP):
                if self.lengths(self.sports[0], seconds) is not None:
                    yield (seconds,)
            if self.first() == (0,) * len(self.sports):
                yield (0,) * len(self.sports)
            return
        yield from reversed([one for one in self._walked(top) if sum(one) <= top])

    def up(self, top: int) -> Iterator[State]:
        """The states whose total is at least `top`, the lowest total first."""
        if len(self.sports) <= 1:
            if top == 0 and self.first() == (0,) * len(self.sports):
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
                return (0,) * len(self.sports) if self.first() == (0,) * len(self.sports) else None
            return (seconds,) if self.lengths(self.sports[0], seconds) is not None else None
        return next((one for one in self._walked(seconds) if sum(one) == seconds), None)

    def sessions(self, state: State) -> tuple[PlannedSession, ...]:
        """The week's sessions in a state: the key sessions, then each sport's easy sessions
        in its slots' order, then each held brick's legs that are not its main one, those
        after the main leg starting when it ends in this state."""
        easy: list[PlannedSession] = []
        laid: dict[Sport, tuple[int, ...]] = {}
        lighter = self.lighter
        for sport, seconds in zip(self.sports, state, strict=True):
            if seconds == 0:
                continue
            lengths = self.lengths(sport, seconds)
            if lengths is None:
                # Cannot happen: a state holds only amounts the slots lay out.
                raise ValueError("a state holds only amounts the slots lay out")
            laid[sport] = lengths
            slots = self.slots[sport]
            easy.extend(
                fill_sessions(
                    slots,
                    lengths,
                    self.inputs.snapshot,
                    # A session on a lighter day is never the week's long one (ruling
                    # 18 of step 15 of stage 3): with the sport's first slot on one,
                    # every easy session of the sport is `fill`.
                    can_be_long=sport in LONG_SPORTS
                    and sport not in self.long_kept
                    and slots[0].day not in lighter,
                    kept_easy=sum(1 for one in self.keys if one.sport == sport and not one.key),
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
        """What the checks find in the week of `sessions`, beyond `baseline`. This holds for
        the rules of the whole week too (W-DIST, W-HOURS, W-RAMP and the others): a kept
        session that breaks one is planned around and keeps its violation (spec 12.3), and
        the caller stores and shows every violation of the week made."""
        found = _found(self.week(sessions), self.context, self.judge_ramp)
        if not self.baseline:
            return found
        return [one for one in found if finding(one) not in self.baseline]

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

        It passes when its load is at most the target when `within_target` (the
        walk's first state, no easy session without a long session asked, is
        tried even above it), and the checks find nothing.
        """
        sessions = self.sessions(state)
        if (
            within_target
            and state != self.first()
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
    chosen: Sequence[tuple[KeyTemplate, int | None]],
    target: float | None,
    judge_ramp: bool,
    bricks: Sequence[BrickSlots] = (),
    baseline: frozenset[Finding] = frozenset(),
    doubles: Sequence[DoubleDay] = (),
    test: PlannedSession | None = None,
    light_eve: bool = False,
    ride: PlannedSession | None = None,
) -> CountWeek:
    """The week of one count of key sessions (spec 10.2 items 4 and 5, 10.3).

    `chosen` are the count's key templates, each with its level. `bricks` are
    the week's bricks that have a window, none by default: their days are
    wishes to the placement of the key sessions, and a brick whose day took a
    key session is left out of this count's week; the others are held.

    With a brief (the week brief, stage 3), its split gives the shares of the
    slots and of the walk, else the athlete's own (`WeekInputs.shares`), and its
    long sessions their first slots' lengths (`_Easy`). When a long session
    asked cannot be laid out, the count has no week (`CountWeek.long_fits`).

    The week's kept sessions (`WeekInputs.kept`, step 14 of stage 3) are placed
    already: `chosen` holds only the key sessions to add, and the kept ones are
    in every week judged, with `baseline` what they break alone (`_baseline`).
    A long session the brief asks of a sport whose kept sessions hold its long
    one is not read.

    `doubles` are the double days of the try (double-threshold days, stage 3),
    none by default: their sessions are placed already, as kept sessions are, so
    the key sessions go around them (`place_keys`, which takes them with the kept
    ones and holds every day of a key session to one: R4), their days are closed
    to every other session (no window of theirs is an easy slot) and they count
    wherever placed key sessions do (`slots_by_sport`, `_Easy`). Unlike kept
    sessions they are judged: `baseline` is of the kept sessions alone, and a week
    with a double day passes every check as any built week does. With none, as
    before.

    `test` is the session of the week's threshold test (`test_session`; step 16
    of stage 3, part 2), None by default: one more key session, after those of
    `chosen`, and the key sessions are then placed as late in the week as the
    rules allow (`place_keys` with `latest_first`, the athlete's pick 2). With
    none, as before.

    `light_eve` (step 16 of stage 3, part 2; the athlete's decision of
    2026-12-10), False by default: the eve of the week's test, placed or kept
    (`_eve`, known once the key sessions are placed), is a lighter day for the
    easy training (`_lighter`, read by `slots_by_sport` and `_Easy`), and a brick
    on it is not held in this count's week, as a brick on a key session's day is
    not. With no test in the week there is no eve, and nothing changes.

    On a phase that marks a key template `long` (long distance, stage 3), a key
    session of one wishes its sport's long day (`place_keys`), and its sport, like
    one whose kept sessions hold its long one, gets no long slot and no easy session
    called long (`slots_by_sport`, `_Easy`); a long brief's length of a sport whose
    kept sessions hold a long key session is not read either.

    `ride` is the benchmark ride of the try (`app.planner.benchmarks.ride_of`; step
    B4, the athlete's approval of 2026-12-30), None by default: a session placed
    already, on its day and at its start, as a try's double days' sessions are, and
    judged as they are (`baseline` is of the kept sessions alone, so nothing of the
    ride is excused). It counts wherever placed sessions do: its time is bike time
    for the shares, the weekly hours and `allocate`'s comparison for W-LONG, its load
    is the week's, and it is an easy ride the week holds already, as a kept easy ride
    is, so the bike's first slot is the long ride's whenever the slots lay out
    another ride (`_Easy.sessions`); the ride itself is never called long (the
    checker's ruling D). Its day holds nothing else (ruling B): it is closed to the
    key sessions (`place_keys`' `closed_days`) and none of its windows is an easy
    slot. The day before it is closed to the key sessions alone (the athlete's pick
    2, ruling C), and is made lighter in no other way. With none, as before.
    """
    phase_name = inputs.week.phase
    kept = inputs.kept
    monday = inputs.week.week.first_day
    keys = tuple(
        key_session(one, level, day=monday, start=_MADE_AT, snapshot=inputs.snapshot)
        for one, level in chosen
    )
    if test is not None:
        keys = (*keys, test)
    of_doubles = tuple(one for double in doubles for one in double.sessions)
    double_dates = {double.day for double in doubles}
    # The try's sessions placed before the search, and judged: its double days' and its
    # benchmark ride (step B4). The days that hold nothing else: the double days and
    # the ride's. With no ride, the double days' alone, as before.
    beside = of_doubles if ride is None else (*of_doubles, ride)
    alone = double_dates if ride is None else {*double_dates, ride.day}
    long_ids = long_key_ids(phase)
    placed = place_keys(
        keys,
        week=inputs.week.week,
        phase=phase_name,
        context=context,
        preferences=inputs.preferences,
        sports=inputs.sports,
        brick_days=[WEEKDAYS[one.day.weekday()] for one in bricks],
        kept=(*kept, *beside),
        baseline=baseline,
        latest_first=test is not None,
        long_ids=long_ids,
        # No key session on the ride's day nor on the day before it (step B4).
        closed_days=() if ride is None else (ride.day, benchmarks.eve_of(ride.day)),
    )
    if placed is None:
        return CountWeek(count=count, keys=keys, placed=None, built=None, broken=())
    key_days = {one.day for one in placed}
    eve = _eve(inputs, (*placed, *kept), days) if light_eve else None
    held = tuple(one for one in bricks if one.day not in key_days and one.day != eve)
    long_session = phase.fill_sessions.long_session
    brief = inputs.brief
    # The one place the week's split is decided: the brief's, else the athlete's own
    # (`WeekInputs.shares`), else None, which `furthest_behind` reads as `SHARES`.
    shares = inputs.shares if brief is None or brief.split is None else brief_shares(brief.split)
    long_kept = long_sports(kept, long_ids)
    easy = _Easy(
        inputs=inputs,
        phase_name=phase_name,
        context=context,
        keys=(*placed, *beside, *kept),
        slots=slots_by_sport(
            phase=phase,
            days=days,
            # A double day holds nothing else, and neither does the benchmark ride's
            # day: none of its windows is an easy slot.
            windows=context.windows
            if not alone
            else {day: () if day in alone else of_day for day, of_day in context.windows.items()},
            keys=(*placed, *beside),
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            sports=inputs.sports,
            # Only the week before is looked back on, as the checks do.
            before=[one for one in inputs.before if one.day < monday],
            bricks=held,
            shares=shares,
            lighter=_lighter(inputs, eve),
            kept=kept,
            long_ids=long_ids,
        ),
        target=target,
        judge_ramp=judge_ramp,
        long_shares={
            sport: long_session[sport].max_share_of_week if sport in long_session else None
            for sport in inputs.sports
        },
        bricks=held,
        shares=shares,
        long={}
        if brief is None or brief.long is None
        else {sport: seconds for sport, seconds in brief.long.items() if sport not in long_kept},
        baseline=baseline,
        eve=eve,
        long_ids=long_ids,
    )
    if easy.start is None:
        return CountWeek(
            count=count, keys=keys, placed=placed, built=None, broken=(), long_fits=False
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
    # In the walk's first state when no state has the top's total: the key
    # sessions, the held bricks' legs that are not main ones, and the long
    # session asked, when there is one.
    fullest = easy.sessions(easy.first() if at_top is None else at_top)
    return CountWeek(
        count=count,
        keys=keys,
        placed=placed,
        built=None,
        broken=_each_once(easy.found(fullest)),
    )


def _eve(
    inputs: WeekInputs, sessions: Iterable[PlannedSession], days: Collection[date]
) -> date | None:
    """The eve of the week's test (step 16 of stage 3, part 2; the athlete's decision of
    2026-12-10): the day before the day of the session among `sessions` that is the
    week's test (`WeekInputs.test`, known by its id), when that day is one of the week's
    planned days `days`; None with no test, no session of it, or a test on the week's
    first planned day. The one place the eve is found."""
    test = inputs.test
    if test is None:
        return None
    held = [one.day for one in sessions if one.template_id == test.id]
    if not held:
        return None
    eve = min(held) - timedelta(days=1)
    return eve if eve in days else None


def _lighter(inputs: WeekInputs, eve: date | None = None) -> frozenset[date]:
    """The days lighter for the week's easy training: the lighter days before a B event
    (`app.planner.events.light_days`), and the eve of the week's test (`_eve`) when it is
    given. The one place the builder reads them: on each, an easy session lasts its least
    and no session is the long one (`slots_by_sport`, `_Easy`). With no eve, the events'
    alone."""
    lighter = light_days(inputs.events)
    return lighter if eve is None else lighter | {eve}


def _windows_of(inputs: WeekInputs) -> Mapping[date, Sequence[Window]]:
    """The windows the week is built and judged with: the athlete's, or, when its brief
    names days, those the brief's days leave (`app.planner.brief.narrowed`; the week
    brief, stage 3). The one place they are worked out."""
    brief = inputs.brief
    if brief is None or brief.days is None:
        return inputs.windows
    return narrowed(inputs.windows, brief.days, inputs.sports)


def _bricks_wished(inputs: WeekInputs) -> Sequence[tuple[Weekday, BrickKind]]:
    """The bricks the week is asked to hold, before `asked` looks at them: its brief's when
    it sets them (the week brief, stage 3), the preferences' otherwise. The one place the
    builder reads either."""
    brief = inputs.brief
    if brief is not None and brief.bricks is not None:
        return brief.bricks
    return inputs.preferences.bricks


def _asked_keys(
    phase: Methodology, inputs: WeekInputs
) -> dict[int, list[tuple[KeyTemplate, int | None]]] | None:
    """The one count of the key sessions the week's brief asks, with its templates and
    levels in the brief's order, or None when the brief does not set them (the week
    brief, stage 3).

    Each template is the key template of the phase with the id asked, at the
    level asked, or at `level_of` when the brief asks none. The constructor of
    `WeekInputs` has refused an id the phase does not have.
    """
    brief = inputs.brief
    if brief is None or brief.keys is None:
        return None
    by_id = {one.id: one for one in phase.key_sessions.templates}
    chosen = [
        (
            by_id[one.template],
            level_of(by_id[one.template], inputs.levels) if one.level is None else one.level,
        )
        for one in brief.keys
    ]
    return {len(chosen): chosen}


def _baseline(inputs: WeekInputs, context: WeekContext) -> frozenset[Finding]:
    """What the checks find in the week of the kept sessions alone, in the week's own
    context, as (invariant, case, where): the violations a week built around them may
    have and still pass (a ruling approved with the plan, R5; step 14 of stage 3). Empty
    with no kept session."""
    if not inputs.kept:
        return frozenset()
    alone = PlannedWeek(inputs.week.week, inputs.week.phase, _in_order(inputs.kept))
    return frozenset(finding(one) for one in validate_week(alone, context))


Chosen = list[tuple[KeyTemplate, int | None]]


def _less_kept(
    by_count: Mapping[int, Chosen],
    kept_keys: Sequence[PlannedSession],
    per_sport_max: Mapping[Sport, int],
    beside: Mapping[Sport, int] | None = None,
    doubles: int = 0,
) -> dict[int, Chosen]:
    """The key sessions each count adds beside the kept key sessions (a ruling approved with
    the plan, R6; step 14 of stage 3). Each count includes the kept ones.

    For each count, its templates as chosen without kept sessions; then, for each kept
    key session, one of them of the same template id is dropped, one for one; then
    templates are dropped from the end until at most the count less the kept key
    sessions remain, never below none. `per_sport_max` counts the kept key sessions of a
    sport: before that last cut, a template is dropped whose sport, its kept key
    sessions and the templates before it counted, already holds its most.

    Two rulings of step 14 of stage 3: the template dropped for a kept session is the
    first of that id, which matters only when a brief asks one template twice at two
    levels; and the most of a sport is held by dropping its later templates, so that a
    count does not add a key session the week could not hold (W-KEYS) while a template
    of another sport fits.

    With double days (double-threshold days, stage 3), `doubles` of them, each count
    includes them too: `beside` counts each double day once for each sport it holds,
    with the kept key sessions, toward `per_sport_max`, and the templates are cut to the
    count less the kept key sessions and the double days. With none, as above.

    Two counts that come to the same templates are the same week, and only the first,
    the higher count, is kept, so that it is built once: the weeks built from them would
    be equal, so which of them `_chosen` takes changes nothing.
    """
    found: dict[int, Chosen] = {}
    for count, chosen in by_count.items():
        left = list(chosen)
        for one in kept_keys:
            at = next(
                (at for at, (template, _) in enumerate(left) if template.id == one.template_id),
                None,
            )
            if at is not None:
                del left[at]
        taken = Counter(one.sport for one in kept_keys)
        taken.update(beside or {})
        within: Chosen = []
        for template, level in left:
            if taken[template.sport] < per_sport_max.get(template.sport, 0):
                within.append((template, level))
                taken[template.sport] += 1
        within = within[: max(count - len(kept_keys) - doubles, 0)]
        if within not in found.values():
            found[count] = within
    return found


def _context(inputs: WeekInputs) -> WeekContext:
    """What the week is checked against: the windows of its planned days as its brief
    leaves them (`_windows_of`), the limits, the fitness before it, the week before, its
    planned days and its events."""
    days = inputs.week.week.days[: inputs.week.planned_days]
    windows = _windows_of(inputs)
    return WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(windows.get(day, ())) for day in days},
        limits=inputs.limits,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        planned_days=inputs.week.planned_days,
        events=inputs.events,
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
    2. The counts (`_counts`), one key session fewer, most and least, for each
       B and C event on the week's days (step 15 of stage 3); in a week that
       comes after an A event (`after_an_a_event`) only the count of none (step
       17 of stage 3), so no try holds a key session, a double day or a test.
    3. For a count k: k templates of the cycle, walked from `first` on,
       wrapping round, a template skipped when its sport already has its
       `per_sport_max` (`_choose`), or, in a week with a focus, those of
       `_focus_chosen`; each at its level (`level_of`), made by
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
    the top, or in the walk's first state when no state has that total; it is
    never empty (`CountWeek`).

    Bricks (the brick step of stage 3): the bricks asked in the week
    (`app.planner.bricks.asked`) that have a window (`brick_slots`) are worked
    with in every count. When no count has a week, the earliest of them is
    left out and every count is worked again, and so on, until a count has a
    week or no brick is left: the last try is exactly the week without
    bricks. A brick without a window changes nothing, so it is left out at
    once. Generate never refuses because of a brick.

    The week's brief (`WeekInputs.brief`; the week brief, stage 3), each field
    read only when it is set:

    - `days`: the week is built and judged with the windows its days leave
      (`_windows_of`), wherever the windows are read: the checks, the key
      sessions' places, the slots and the bricks' windows.
    - `bricks`: the bricks asked are those of the brief in place of the
      preferences' (`_bricks_wished`), through `asked` as before; the empty
      tuple asks for none.
    - `split`: the shares a sport is furthest behind by, in the slots and in
      the walk (`_count_week`, `_Easy`). Without it, the athlete's own split
      (`WeekInputs.shares`) when there is one, else `SHARES`.
    - `keys`: one count, of exactly the key sessions asked, each at the level
      asked or, when it asks none, at its level (`level_of`), in place of the
      counts and the cycle (`_asked_keys`); `first` is not read. The empty
      tuple is a week with no key session.
    - `long`: the first slot of a sport it names lasts exactly the seconds
      asked, and the sport always has easy time; a count where no amount lays
      it out has no week (`CountWeek.long_fits`).

    The week's kept sessions (`WeekInputs.kept`, step 14 of stage 3), each
    rule read only when there is one:

    - each count, and the one count the brief asks, includes the kept key
      sessions: its templates lose those of the kept ones and are cut to the
      count less them (`_less_kept`);
    - a brick asked on a day that holds a kept session is left out before any
      count is tried;
    - the key sessions and the easy sessions go around the kept ones, which
      count as placed sessions (`place_keys`, `slots_by_sport`, `_Easy`), and
      a week passes when the checks find nothing beyond what the kept sessions
      break alone (`_baseline`); `broken` names only what is beyond it.

    Double threshold days (`WeekInputs.doubles`; double-threshold days, stage 3),
    read only on a phase whose file has a `double_days` block:

    - the days tried are `app.planner.doubles.asked_days` (R1: planned, not the
      rest day, no kept session, no brick asked, no key sessions named in the
      brief, room for two sessions a day, at most `per_week_max`), and what each
      holds is `planned_doubles` (R2), worked out once: a day with no pair is
      left out at once;
    - the tries (R3): all those double days, then without the earliest, and so
      on to none, each the whole procedure above (every count, the bricks' loop
      inside it); a later try keeps the other days' pairs as worked out, not
      worked out again. A try with double days is answered only when one of
      its counts has a week within its target (`BuiltWeek.above_target`
      false); a try whose weeks are all above the target gives way to the next,
      as one with no week does, since a double day is held only in a week within
      its target (the numbers the athlete accepted say a week too small for two
      double days gets one). The last, with no double day, is answered whatever
      it holds, and is exactly the week without them;
    - in a try, a count is of key days: k less the double days single key
      sessions (`_counts_beside`, `_choose_beside`, the first of them of category
      `high`), and a count below the double days is not tried. The double days'
      sessions are placed before the search and judged, not taken into the
      baseline (`_count_week`).

    A wished day the week does not hold is said by `app.planner.doubles.left_out`.
    Nothing here refuses because of a double day.

    A focus (`WeekInputs.focus`; step 16 of stage 3, part 2): in step 3, when the
    brief names no key session, each count's templates are those of a week that
    leans to the focus sport (`_focus_chosen`, `_templates_of`); a brief's key
    sessions win over it, and a try with double days chooses as without it
    (`_counts_beside`, ruling 14). Kept key sessions are taken out of the counts
    chosen with the focus as of those chosen without (`_less_kept`). `first` with
    a focus is a ValueError: only the ceilings give one, and they read no focus.

    A test (`WeekInputs.test`; step 16 of stage 3, part 2), when the snapshot can
    make it (`can_make_test`) and no kept session is the test (its template the
    test's id): first a try with the test alone as the one key session added
    (`test_session`, one count of 1), beside the kept sessions, with no double
    day, the bricks worked as in any try, the key sessions placed as late in the
    week as the rules allow (`place_keys` with `latest_first`). That try is the
    answer when one of its weeks is built, above its target or not. Otherwise,
    and when the test cannot be made or a kept session is it, the week is worked
    exactly as without a test: the test's sentence is
    `app.planner.focus.TEST_LEFT_OUT`, and nothing here refuses because of a test.
    In a week that comes after an A event the test is not tried (step 17 of stage 3).

    The eve of the test (`_eve`, the athlete's decision of 2026-12-10): the test's
    try is made first with the light eve (`_count_week`'s `light_eve`: the test
    placed, then the eve known, then the easy training laid out with it lighter, a
    brick on it not held), then, when that has no week, exactly as before, then
    the week without a test: the test matters more than its eve. A kept test's
    week is worked as without a test with the light eve of the kept test, then,
    when that has no week, exactly as before. Nothing here refuses because of the
    eve, and a week whose inputs name no test has none.

    A key template marked `long` (long distance, stage 3), read only on a phase that
    marks one, is its sport's long session in a week that takes it:

    - L1: it wishes its sport's long day; `place_keys` tries it there before the
      passes, and places it as any key session where it cannot be there;
    - L2: its sport gets no easy session called long, as with a kept long one
      (`long_sports`, read by `slots_by_sport` and `_Easy`);
    - L3: inside each try of the bricks, a sport whose long session the kept
      sessions or the try's double days hold, whose length the brief sets, or that
      a brick of the try on its long day holds a leg of, takes no long key
      template, nor a second one: it gives way to the sport's next template not
      marked long, or to none (`_instead_of_long`);
    - L4: a count that still holds one and has no week is worked again with each
      replaced so, before the count is given up (`_with_bricks`);
    - L5: a key session of it is its sport's long session for the rule of a long
      run after a long ride, in the slots and in W-CROSS alike (`is_long`).

    The tries nest: the double days outside, then the bricks, then each count, then
    L4 for that count. A phase that marks none is worked exactly as before.

    The benchmark ride (`WeekInputs.benchmark`; step B4, the athlete's approval of
    2026-12-30 and the checker's rulings A to D), read only when the week is asked
    for one and no kept session is a benchmark ride already:

    - first the week is worked exactly as without a benchmark, every try above. When
      that is a refusal, or no count of it has a week, it is the answer: the ride
      never makes a week where there was none;
    - the days tried are `app.planner.benchmarks.days_tried`, the latest first: a
      planned day that is not the rest day, holds no kept session and no brick
      asked, is no event's day and no lighter day before a B event, whose eve holds
      no kept key session and none of the week before, and that has a window which
      takes the bike and is as long as the ride. The ride starts when the earliest
      such window of the day starts;
    - a day's try is the whole procedure above with the ride made (`ride_of`: on the
      week's thresholds with the FTP of its series) and placed on that day before
      anything else: the double days' tries, which take neither its day nor its eve,
      the bricks' loop inside each, every count, L4 for it. The ride is judged as a
      try's double days' sessions are, not taken into the baseline; its day is
      closed to every other session, its eve to the key sessions, and its time is
      easy time of the bike (`_count_week`'s `ride`);
    - a day's try is the answer only with the counts whose week is built, within its
      target (`BuiltWeek.above_target` false), holds the ride rightly
      (`app.planner.benchmarks.held`: the one ride, no key session on its day or the
      day before) and holds no fewer key sessions than the week `_chosen` takes of
      the week worked without the ride (ruling A: the ride takes the place of easy
      riding, never of a key session). Only those counts are answered; a day with
      none gives way to the day before it;
    - when no day has one, the answer is the week worked without the ride, the very
      answer of the first step: today's week byte for byte.

    A week asked for the ride that does not hold it is said by
    `app.planner.benchmarks.left_out`. Nothing here refuses because of a benchmark.
    The benchmark's try is outside every other: the ride's day, then the double days,
    the bricks, each count, L4. A week not asked for one is worked exactly as before.

    The phase is read as a plan of the week's distance reads it
    (`planned_phase`): its key templates are the plan's group alone.
    """
    if first is not None and inputs.focus is not None:
        raise ValueError("a week with a focus goes on from the week before: it takes no first")
    phase = planned_phase(inputs.methodology, inputs.week.phase, inputs.distance)
    refused = _thresholds(phase, inputs)
    if refused is not None:
        return refused
    kept = inputs.kept
    days = inputs.week.week.days[: inputs.week.planned_days]
    context = _context(inputs)
    by_count = _asked_keys(phase, inputs)
    cycle: tuple[KeyTemplate, ...] = ()
    if by_count is None:
        cycle = key_cycle(phase, inputs.sports)
        if first is None:
            first = _first_after(cycle, inputs.before)
        elif isinstance(first, bool) or not 0 <= first < len(cycle):
            raise ValueError("the first template is the index of one of the phase's key templates")
        by_count = {
            count: [
                (one, level_of(one, inputs.levels))
                for one in _templates_of(phase, inputs, cycle, first, count)
            ]
            for count in _counts(
                phase,
                inputs.week.planned_days,
                inputs.sports,
                keys_given_up(inputs.events, inputs.week.week.days),
                after_an_a_event(inputs.events, inputs.week.week),
            )
        }
    kept_keys = [one for one in kept if one.key]
    if kept_keys:
        by_count = _less_kept(by_count, kept_keys, phase.key_sessions.per_sport_max)
    baseline = _baseline(inputs, context)
    kept_days = {one.day for one in kept}
    preferences = inputs.preferences
    bricks_asked = asked(
        _bricks_wished(inputs),
        inputs.week.week,
        inputs.week.planned_days,
        preferences.rest_day,
        inputs.sports,
        inputs.events,
    )
    bricks = [
        found
        for day, kind in bricks_asked
        # A brick asked on a day that holds a kept session is left out before any
        # count is tried (step 14 of stage 3).
        if day not in kept_days
        and (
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
    test = inputs.test
    if (
        test is not None
        # The week after an A event holds no key session (the athlete's answer of
        # 2026-12-10, step 17 of stage 3): the test is not tried, and is left out.
        and not after_an_a_event(inputs.events, inputs.week.week)
        and can_make_test(test, inputs.snapshot)
        and not any(one.template_id == test.id for one in kept)
    ):
        # The test's try (step 16 of stage 3, part 2; picks 2 and 4, rulings 4 and 14):
        # one count, the test alone, beside the kept sessions, no double day, the
        # bricks as in any try, placed as late as the rules allow. It is the answer
        # when it has a week, above its target or not; otherwise the week is worked
        # below as without a test. It is tried first with the light eve (the
        # athlete's decision of 2026-12-10), then exactly as before: the test
        # matters more than its eve.
        made = test_session(
            test,
            day=inputs.week.week.first_day,
            start=_MADE_AT,
            snapshot=inputs.snapshot,
        )
        for light_eve in (True, False):
            tried = _with_bricks(
                {1: []},
                bricks,
                inputs=inputs,
                phase=phase,
                context=context,
                days=days,
                target=target,
                judge_ramp=judge_ramp,
                baseline=baseline,
                doubles=(),
                test=made,
                light_eve=light_eve,
            )
            if any(one.built is not None for one in tried):
                return tried

    def worked(ride: PlannedSession | None) -> tuple[CountWeek, ...]:
        """The week with no test added, around the benchmark ride of a try or, with
        None, exactly as before the ride (step B4)."""
        # Without a test added: the week of a test that cannot be made or held is worked
        # exactly as before. A kept session that is the test (ruling 14): the week is
        # worked as without a test, first with the light eve of the kept test, then
        # exactly as before.
        tries = (True, False) if _eve(inputs, kept, days) is not None else (False,)
        for light_eve in tries:
            weeks = _without_a_test(
                inputs,
                phase=phase,
                context=context,
                days=days,
                target=target,
                judge_ramp=judge_ramp,
                baseline=baseline,
                by_count=by_count,
                cycle=cycle,
                first=first,
                kept_keys=kept_keys,
                bricks=bricks,
                bricks_asked=bricks_asked,
                light_eve=light_eve,
                ride=ride,
            )
            if not light_eve or any(one.built is not None for one in weeks):
                return weeks
        # Cannot happen: the last try has no light eve and returns.
        raise ValueError("the last try has no light eve")

    plain = worked(None)
    asked_for = inputs.benchmark
    if asked_for is None or benchmarks.rides(kept):
        # No benchmark asked, or the week holds the ride already as a kept session: the
        # week of today's code.
        return plain
    without = [one.built for one in plain if one.built is not None]
    if not without:
        # No week without the ride, so none with it: the same refusal as today.
        return plain
    # The benchmark's try (step B4; the athlete's approval of 2026-12-30): the week
    # around the ride on each day that may hold it, the latest first (pick 2). A day's
    # try is the answer with its counts whose week is within its target, holds the ride
    # rightly and holds no fewer key sessions than the week chosen without the ride
    # (the checker's ruling A); a day with none gives way to the day before it, and
    # with no day left the answer is the week worked without the ride (pick 3).
    least = _key_sessions(_chosen(without, inputs.methodology.phase(inputs.week.phase)))
    monday = inputs.week.week.first_day
    length = benchmarks.ride_of(asked_for, inputs.snapshot, day=monday, start=_MADE_AT).seconds
    for day, start in benchmarks.days_tried(
        length,
        week=inputs.week.week,
        planned_days=inputs.week.planned_days,
        rest_day=preferences.rest_day,
        windows=context.windows,
        kept_days=kept_days,
        brick_days={day for day, _ in bricks_asked},
        event_days=event_days(inputs.events),
        light_days=_lighter(inputs),
        key_days={one.day for one in (*kept, *inputs.before) if one.key},
    ):
        ride = benchmarks.ride_of(asked_for, inputs.snapshot, day=day, start=start)
        answered = tuple(
            one
            for one in worked(ride)
            if one.built is not None
            and not one.built.above_target
            and benchmarks.held(one.built.week.sessions, inputs.before)
            and _key_sessions(one.built) >= least
        )
        if answered:
            return answered
    return plain


def _key_sessions(built: BuiltWeek) -> int:
    """How many key sessions a built week holds, the kept ones and a double day's two
    included: what the benchmark's try compares (`weeks_by_count`, ruling A of step B4)."""
    return sum(1 for one in built.week.sessions if one.key)


def _without_a_test(
    inputs: WeekInputs,
    *,
    phase: Methodology,
    context: WeekContext,
    days: Sequence[date],
    target: float | None,
    judge_ramp: bool,
    baseline: frozenset[Finding],
    by_count: Mapping[int, Chosen],
    cycle: Sequence[KeyTemplate],
    first: int | None,
    kept_keys: Sequence[PlannedSession],
    bricks: Sequence[BrickSlots],
    bricks_asked: Collection[tuple[date, BrickKind]],
    light_eve: bool,
    ride: PlannedSession | None = None,
) -> tuple[CountWeek, ...]:
    """The weeks of `weeks_by_count` with no test added: the tries of double days, all of
    them, then without the earliest, down to none (R3 of double-threshold days).
    `light_eve` is handed to every count (`_count_week`): it changes something only for
    a kept session that is the week's test. `ride` is the benchmark ride of the try
    (step B4), None by default, handed to every count too: its day, which holds nothing
    else, and the day before it, which holds no key session, are no double day's."""
    preferences = inputs.preferences
    kept_days = {one.day for one in inputs.kept}
    if ride is not None:
        kept_days |= {ride.day, benchmarks.eve_of(ride.day)}
    planned = planned_doubles(
        asked_days(
            inputs.doubles,
            week=inputs.week.week,
            planned_days=inputs.week.planned_days,
            rest_day=preferences.rest_day,
            kept_days=kept_days,
            brick_days={day for day, _ in bricks_asked},
            phase=phase,
            keys_named=inputs.brief is not None and inputs.brief.keys is not None,
            most_a_day=sessions_per_day_max(phase, inputs.limits),
            event_days=event_days(inputs.events),
            light_days=_lighter(inputs),
        ),
        windows=context.windows,
        sports=inputs.sports,
        phase=phase,
        snapshot=inputs.snapshot,
        before=inputs.before,
    )
    # The tries of double days (R3): all of them, then without the earliest, and so
    # on; the last, with none, is the week of today's code. A try with double days is
    # answered only with a week within its target (the checker's ruling, piece 6).
    for at in range(len(planned) + 1):
        doubles = planned[at:]
        counts = by_count
        if doubles:
            counts = _counts_beside(
                doubles,
                inputs=inputs,
                phase=phase,
                cycle=cycle,
                first=first or 0,
                kept_keys=kept_keys,
            )
        weeks = _with_bricks(
            counts,
            bricks,
            inputs=inputs,
            phase=phase,
            context=context,
            days=days,
            target=target,
            judge_ramp=judge_ramp,
            baseline=baseline,
            doubles=doubles,
            light_eve=light_eve,
            ride=ride,
        )
        if not doubles or any(
            one.built is not None and not one.built.above_target for one in weeks
        ):
            return weeks
    # Cannot happen: the last try has no double day and returns.
    raise ValueError("the last try has no double day")


def _templates_of(
    phase: Methodology, inputs: WeekInputs, cycle: Sequence[KeyTemplate], first: int, count: int
) -> list[KeyTemplate]:
    """The templates of a count when the brief names no key session: those of a week that
    leans to the week's focus (`_focus_chosen`), or, when the focus changes nothing, the
    cycle walked from `first` (`_choose`). The one place a count's templates are chosen
    outside a try with double days."""
    leaning = _focus_chosen(phase, inputs.sports, inputs.focus, inputs.before, count)
    if leaning is not None:
        return leaning
    return _choose(cycle, first, count, phase.key_sessions.per_sport_max)


def _counts_beside(
    doubles: Sequence[DoubleDay],
    *,
    inputs: WeekInputs,
    phase: Methodology,
    cycle: Sequence[KeyTemplate],
    first: int,
    kept_keys: Sequence[PlannedSession],
) -> dict[int, Chosen]:
    """The single key sessions of each count of key days tried beside `doubles` (R3 of
    double-threshold days, stage 3).

    A count is of key days, as W-KEYS counts them: a count k of `_counts` adds k less
    the double days single key sessions (`_choose_beside`, each at its level), and a
    count below the double days is not tried. Each double day counts once for each
    sport it holds toward `per_sport_max`. With kept key sessions, each count includes
    them too (`_less_kept`). Two counts that come to the same templates are built once,
    as the higher.
    """
    bounds = phase.key_sessions
    beside = Counter(sport for one in doubles for sport in one.sports)
    found: dict[int, Chosen] = {}
    given_up = keys_given_up(inputs.events, inputs.week.week.days)
    after = after_an_a_event(inputs.events, inputs.week.week)
    for count in _counts(phase, inputs.week.planned_days, inputs.sports, given_up, after):
        if count < len(doubles):
            continue
        chosen = [
            (one, level_of(one, inputs.levels))
            for one in _choose_beside(
                cycle, first, count - len(doubles), bounds.per_sport_max, beside
            )
        ]
        if chosen not in found.values():
            found[count] = chosen
    if kept_keys:
        found = _less_kept(found, kept_keys, bounds.per_sport_max, beside, len(doubles))
    return found


def _next_not_long(template: KeyTemplate, templates: Sequence[KeyTemplate]) -> KeyTemplate | None:
    """The template of the same sport after `template` in `templates`, the phase's key
    templates as the plan takes them, wrapping round, that is not marked `long`; None when
    the sport has none. A sport's templates stand in the cycle in the file's order
    (`key_cycle`), so this is its next one in the cycle's order too."""
    of_sport = [one for one in templates if one.sport == template.sport]
    at = next(index for index, one in enumerate(of_sport) if one.id == template.id)
    for step in range(1, len(of_sport)):
        one = of_sport[(at + step) % len(of_sport)]
        if not one.long:
            return one
    return None


def _instead_of_long(
    chosen: Sequence[tuple[KeyTemplate, int | None]],
    templates: Sequence[KeyTemplate],
    said: Iterable[Sport],
    levels: Mapping[str, int],
) -> Chosen:
    """The templates of a count with a sport's long key template given way (L3 and L4 of
    long distance, stage 3).

    In the order chosen, a template marked `long` stays when its sport is not among
    `said`, the sports whose long session the week already holds or the athlete
    already said, and no earlier template chosen is its sport's long one: so a week
    holds at most one long key session a sport. Any other template marked long is
    replaced by its sport's next template not marked long (`_next_not_long`), at its
    level (`level_of`), or dropped when the sport has none: the sport then takes no
    key session by that turn. A template not marked long always stays, as it was.
    """
    held = set(said)
    found: Chosen = []
    for template, level in chosen:
        if not template.long:
            found.append((template, level))
        elif template.sport not in held:
            held.add(template.sport)
            found.append((template, level))
        elif (instead := _next_not_long(template, templates)) is not None:
            found.append((instead, level_of(instead, levels)))
    return found


def _said_by_bricks(
    bricks: Sequence[BrickSlots], preferences: Preferences, sports: Sequence[Sport]
) -> set[Sport]:
    """The sports whose long session the athlete said is a brick's leg (L3 (b) of long
    distance, stage 3): the bike when a brick of the try is on the long ride's day and
    holds a ride, the run when one is on the long run's day and holds a run, each only
    when its sport is planned."""
    said: set[Sport] = set()
    for brick in bricks:
        weekday = WEEKDAYS[brick.day.weekday()]
        held = BRICKS[brick.kind]
        if BIKE in sports and weekday == preferences.long_ride_day and BIKE in held:
            said.add(BIKE)
        if RUN in sports and weekday == preferences.long_run_day and RUN in held:
            said.add(RUN)
    return said


def _with_bricks(
    by_count: Mapping[int, Chosen],
    bricks: Sequence[BrickSlots],
    *,
    inputs: WeekInputs,
    phase: Methodology,
    context: WeekContext,
    days: Sequence[date],
    target: float | None,
    judge_ramp: bool,
    baseline: frozenset[Finding],
    doubles: Sequence[DoubleDay],
    test: PlannedSession | None = None,
    light_eve: bool = False,
    ride: PlannedSession | None = None,
) -> tuple[CountWeek, ...]:
    """The week of every count, with the bricks: when no count has a week, the earliest
    brick is left out and every count is worked again, until a count has a week or no
    brick is left (`weeks_by_count`). `test`, `light_eve` and `ride`, the benchmark ride
    of the try (step B4), are handed to every count (`_count_week`).

    On a phase that marks a key template `long` (long distance, stage 3), in each try
    of the bricks: a sport whose long session the week already holds or the athlete
    already said takes no long key template (`_instead_of_long`, L3): its kept
    sessions or the try's double days hold its long one (`long_sports`), the brief
    sets its long session's length, or a brick of the try is on its long day and holds
    a leg of it (`_said_by_bricks`). Two counts that then come to the same templates
    are built once, as the higher. A count that still holds a long key template and
    has no week is worked again with every long template replaced by its sport's next
    template not marked long (L4), and that week, when it has one, is the count's.
    A phase that marks none is worked exactly as before.
    """
    long_ids = long_key_ids(phase)
    templates = phase.key_sessions.templates
    brief = inputs.brief
    fixed: set[Sport] = set(
        long_sports(
            (*inputs.kept, *(one for double in doubles for one in double.sessions)), long_ids
        )
    )
    if brief is not None and brief.long is not None:
        fixed.update(brief.long)

    def week_of(count: int, chosen: Chosen) -> CountWeek:
        found = _count_week(
            count,
            inputs=inputs,
            phase=phase,
            context=context,
            days=days,
            chosen=chosen,
            target=target,
            judge_ramp=judge_ramp,
            bricks=bricks,
            baseline=baseline,
            doubles=doubles,
            test=test,
            light_eve=light_eve,
            ride=ride,
        )
        if found.built is not None or not any(template.long for template, _ in chosen):
            return found
        # L4: the count again with each long key template given way.
        again = _instead_of_long(chosen, templates, LONG_SPORTS, inputs.levels)
        second = week_of(count, again)
        return second if second.built is not None else found

    while True:
        counts = by_count
        if long_ids:
            said = fixed | _said_by_bricks(bricks, inputs.preferences, inputs.sports)
            counts = {}
            for count, chosen in by_count.items():
                given_way = _instead_of_long(chosen, templates, said, inputs.levels)
                if given_way not in counts.values():
                    counts[count] = given_way
        weeks = tuple(week_of(count, chosen) for count, chosen in counts.items())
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
    as long as it; otherwise `key_sessions_cannot_be_placed`. For key sessions
    placed and a long session asked that no state lays out:
    `long_session_does_not_fit` (the week brief, stage 3). Otherwise
    `no_week_passes`.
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
    if not least.long_fits:
        return _refusal("long_session_does_not_fit")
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
    - they were placed and the long session the week's brief asks could not
      be laid out (the week brief, stage 3): `long_session_does_not_fit`;
    - they were placed and no state of the easy training passed:
      `no_week_passes`, with the invariants its attempt at the top broke, or
      the walk's first state's when no state has the top's total.

    The windows of the week are those its brief's days leave (`_windows_of`),
    for the refusals too.

    A week within its target comes before any week above it. When every
    count's week is above its target, the one of the lowest load is chosen, a
    tie within `TIED` going to fewer key sessions: usually, but not by rule,
    the fewest key sessions. The answer says that the week is above its target
    (`BuiltWeek.above_target`).

    A week of no planned days is built with no session (spec 10.2): only no
    key session and no easy session are left, and the checks find nothing in
    an empty week.

    With kept sessions (`WeekInputs.kept`, step 14 of stage 3) the week holds
    each of them untouched, judged as `weeks_by_count` says; a week whose kept
    sessions alone are over its target is built like any week that can only be
    above it, and says so. The refusals are the same, the windows a kept
    session takes left out of those `_no_week` reads.

    A week whose load is its brief's as typed (`WeekInputs.load_as_typed`; decided
    by the athlete on 2026-12-11) is worked out with W-RAMP not judged, and the
    week chosen answers what W-RAMP finds of it as its `warnings`.
    """
    typed = inputs.load_as_typed
    answer = weeks_by_count(
        inputs, target=inputs.week.target_load, judge_ramp=not typed, first=None
    )
    if isinstance(answer, Refusal):
        return answer
    weeks = [one.built for one in answer if one.built is not None]
    if weeks:
        chosen = _chosen(weeks, inputs.methodology.phase(inputs.week.phase))
        if not typed:
            return chosen
        found = validate_week(chosen.week, _context(inputs))
        return replace(chosen, warnings=tuple(one for one in found if one.invariant == "W-RAMP"))
    days = inputs.week.week.days[: inputs.week.planned_days]
    windows = free_windows(_windows_of(inputs), inputs.kept)
    return _no_week(answer[-1], {day: windows.get(day, ()) for day in days})
