"""The week brief: what a week may be asked for, its limits and its check (the week brief,
stage 3).

Pure: no table, no clock. As decided by the athlete on 2026-12-08, a brief per
week may decide the week's load inside the engine's range, the split between
the sports, a brick or not and which kind, which sport on which day, which key
sessions and at which level, and how long the long sessions are. The engine
keeps every target, each session's steps and every rule check. Every field of a
brief is optional: one left out (None) is filled as the engine fills it today.

The load of a brief the athlete fills is taken as typed (decided by the athlete on
2026-12-11): above the most the week's methodology would ask it is not refused
but warned, unless the week aims at nothing (`above_most`, `load_as_typed`). A
brief the coach fills is still held to that most (the checker's ruling of the same
day): the coach picks numbers inside the limits the engine sets.

`WeekBrief` holds what is asked, `BriefLimits` what it is checked against, built
by `limits_of`, and `check` answers the first case of `SENTENCES` that applies,
or None, a brief of the athlete's own (`by_athlete`) let past the most of its
load. `shares`, `allowed` and `narrowed` are what the week builder reads of a
brief, and `bricks_by_default` what the plan fills a week's bricks with when its
brief does not set them (`app.planner.plan.week_brief`). `kinds_allowed`,
`keys_least`, `keys_most`, `long_bounds`, `long_lengths`, `long_key_sports` and `on_the_steps`
say what a brief may ask, for whoever fills one, and `long_planned` how long the long
session a week built holds is, the length its brief's `long` would set.
"""

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from itertools import pairwise
from typing import Literal

from app.athlete.availability import WEEKDAYS, Weekday, Window
from app.athlete.bricks import BRICKS, BrickKind, kind_of, main_leg
from app.athlete.preferences import (
    BRICK_ON_LONG_RIDE_DAY,
    BRICK_ON_LONG_RUN_DAY,
    BRICK_ON_REST_DAY,
    Preferences,
)
from app.athlete.split import LEAST_PERCENT as LEAST_PERCENT
from app.athlete.split import SENTENCES as SPLIT_SENTENCES
from app.athlete.split import STEP_PERCENT as STEP_PERCENT
from app.athlete.split import SplitFault, fault
from app.athlete.week import DAYS_IN_A_WEEK, Week
from app.methodology.schema import KeyTemplate, Methodology, Sport
from app.planner.events import after_an_a_event, keys_given_up
from app.planner.fill import LONG_SPORTS, SPORTS, STEP, _down, _up
from app.planner.model import EventDay, PlannedSession
from app.validation.week import ON_THE_BOUND, is_long

# The split's steps (`STEP_PERCENT`), the least a sport keeps (`LEAST_PERCENT`),
# their faults and sentences are `app.athlete.split`'s, which the athlete's own
# split reads too, so the brief and the preference cannot disagree. The two
# constants are imported under their own names so that whoever read them from
# here still can.

BriefCase = Literal[
    "load_above_most",
    "split_not_the_sports",
    "split_not_in_steps",
    "split_share_too_small",
    "split_not_whole",
    "brick_not_on_a_brick_day",
    "brick_sport_not_planned",
    "brick_on_rest_day",
    "brick_on_long_ride_day",
    "brick_on_long_run_day",
    "day_not_planned",
    "day_sport_not_planned",
    "day_sport_not_allowed",
    "no_such_key_session",
    "key_sport_not_planned",
    "too_many_key_sessions",
    "too_few_key_sessions",
    "too_many_of_a_sport",
    "key_has_no_levels",
    "no_such_level",
    "no_long_session",
    "long_not_a_length",
    "long_key_and_length",
]

# One fixed sentence a case, in the order `check` tries them, with no number,
# nothing of the athlete's and no full stop. The three of a brick on the rest
# day, the long ride's day and the long run's day are the preferences' own.
SENTENCES: dict[BriefCase, str] = {
    "load_above_most": "The load asked is more than this week may carry",
    "split_not_the_sports": "The split names every sport of this week's plan, and no other",
    "split_not_in_steps": SPLIT_SENTENCES["not_on_the_steps"],
    "split_share_too_small": SPLIT_SENTENCES["below_the_least"],
    "split_not_whole": SPLIT_SENTENCES["not_the_whole"],
    "brick_not_on_a_brick_day": "A brick goes only on a brick day of this week",
    "brick_sport_not_planned": "A brick has a sport that is not in this week's plan",
    "brick_on_rest_day": BRICK_ON_REST_DAY,
    "brick_on_long_ride_day": BRICK_ON_LONG_RIDE_DAY,
    "brick_on_long_run_day": BRICK_ON_LONG_RUN_DAY,
    "day_not_planned": "A day of the brief is not a planned day of this week",
    "day_sport_not_planned": "A day names a sport that is not in this week's plan",
    "day_sport_not_allowed": "A day names a sport its windows do not allow",
    "no_such_key_session": "This week's methodology has no such key session",
    "key_sport_not_planned": "A key session is of a sport that is not in this week's plan",
    "too_many_key_sessions": "The key sessions asked are more than this week's methodology allows",
    "too_few_key_sessions": "The key sessions asked are fewer than this week's methodology asks",
    "too_many_of_a_sport": (
        "The key sessions asked of one sport are more than this week's methodology allows"
    ),
    "key_has_no_levels": "That key session has no levels",
    "no_such_level": "That key session has no such level",
    "no_long_session": "That sport has no long session this week",
    "long_not_a_length": (
        "A long session's length is in steps, within what an easy session may last"
    ),
    # Long distance, stage 3: a key template marked long is its sport's long session,
    # so a brief sets that sport's long session one way or the other.
    "long_key_and_length": (
        "A long key session and a long session's length cannot both be set for one sport"
    ),
}


def _whole(value: object) -> bool:
    # True and False are ints to Python, and never a count, a share or a level.
    return isinstance(value, int) and not isinstance(value, bool)


def _in_sport_order(sports: object) -> bool:
    """Whether `sports` is a tuple of one or more sports, each once, in the order bike, run,
    swim."""
    if not isinstance(sports, tuple) or not sports:
        return False
    if not all(isinstance(one, str) and one in SPORTS for one in sports):
        return False
    places = [SPORTS.index(one) for one in sports]
    return all(earlier < later for earlier, later in pairwise(places))


@dataclass(frozen=True)
class KeyChoice:
    """A key session a brief asks for: its template's id and the index of its level, None
    for the level the engine would give it."""

    template: str
    level: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.template, str) or not self.template.strip():
            raise ValueError("a key choice names a key template's id")
        if self.level is not None and (not _whole(self.level) or self.level < 0):
            raise ValueError("a level is a whole number from 0")


@dataclass(frozen=True)
class WeekBrief:
    """What a week is asked for; a field left None is filled as the engine fills it.

    `load` is the load the week aims at. `split` is each sport's share of the
    week in whole percents. `bricks` is the bricks asked of this week, weekday
    and kind in weekday order, the empty tuple being no brick this week. `days`
    gives, for a weekday, the sports wanted on it; a weekday it does not name is
    as its windows allow. `keys` is the week's key sessions, the empty tuple
    being none; the same template may be asked twice. `long` is the seconds of
    the long session, by sport.
    """

    load: float | None = None
    split: Mapping[Sport, int] | None = None
    bricks: tuple[tuple[Weekday, BrickKind], ...] | None = None
    days: Mapping[Weekday, tuple[Sport, ...]] | None = None
    keys: tuple[KeyChoice, ...] | None = None
    long: Mapping[Sport, int] | None = None

    def __post_init__(self) -> None:
        if self.load is not None and (
            not isinstance(self.load, int | float)
            or isinstance(self.load, bool)
            or not math.isfinite(self.load)
            or self.load < 0
        ):
            raise ValueError("a week's load is a finite number from 0")
        if self.split is not None:
            if not isinstance(self.split, Mapping) or not self.split:
                raise ValueError("a split names one sport or more")
            for sport, share in self.split.items():
                if sport not in SPORTS:
                    raise ValueError("a split's keys are sports")
                if not _whole(share) or not 0 <= share <= 100:
                    raise ValueError("a share of the split is a whole number from 0 to 100")
        if self.bricks is not None:
            if not isinstance(self.bricks, tuple):
                raise ValueError("a brief's bricks are a tuple")
            for brick in self.bricks:
                if (
                    not isinstance(brick, tuple)
                    or len(brick) != 2
                    or brick[0] not in WEEKDAYS
                    or brick[1] not in BRICKS
                ):
                    raise ValueError("a brick is a weekday and a kind")
            places = [WEEKDAYS.index(day) for day, _ in self.bricks]
            if len(set(places)) != len(places):
                raise ValueError("a weekday holds one brick at most")
            if places != sorted(places):
                raise ValueError("a brief's bricks are in weekday order, Monday first")
        if self.days is not None:
            if not isinstance(self.days, Mapping):
                raise ValueError("a brief's days are a mapping")
            for weekday, sports in self.days.items():
                if weekday not in WEEKDAYS:
                    raise ValueError("a day of the brief is a weekday")
                if not _in_sport_order(sports):
                    raise ValueError(
                        "a day of the brief names one sport or more, each once, "
                        "in the order bike, run, swim"
                    )
        if self.keys is not None and (
            not isinstance(self.keys, tuple)
            or not all(isinstance(one, KeyChoice) for one in self.keys)
        ):
            raise ValueError("a brief's keys are a tuple of key choices")
        if self.long is not None:
            if not isinstance(self.long, Mapping):
                raise ValueError("a brief's long sessions are a mapping")
            for sport, seconds in self.long.items():
                if sport not in SPORTS:
                    raise ValueError("a long session's key is a sport")
                if not _whole(seconds) or seconds <= 0:
                    raise ValueError("a long session lasts a whole number of seconds above 0")

    @property
    def empty(self) -> bool:
        """Whether nothing is asked: every field is None."""
        return (
            self.load is None
            and self.split is None
            and self.bricks is None
            and self.days is None
            and self.keys is None
            and self.long is None
        )


@dataclass(frozen=True)
class BriefLimits:
    """What a brief is checked against.

    `load_most` is the most load the week's methodology would ask (`FirstWeek.most`),
    None for no bound: a brief the coach fills may ask no more, and a load the athlete
    types above it is taken as typed and warned (decided by the athlete on 2026-12-11;
    `above_most`). `aims_at_nothing` says that the week has no planned day, or that
    its days weigh nothing (`OutlineWeek.aims_at_nothing`), False by default: such a
    week aims at nothing whatever is asked, so its `load_most` is 0.0 and no brief may
    ask more. `sports` is the plan's sports, in order. `days` holds each planned
    weekday of the week with the planned sports its windows allow, in order (the
    empty tuple for a planned day with no window that allows one); a weekday it
    does not hold is not a planned day. `preferences` gives the brick days and
    the days the three brick rules read; `phase` is the merged view of the
    week's phase as the plan's distance reads it, its key templates the plan's
    group alone (`app.planner.distance.planned_phase`; long distance, stage 3);
    `planned_days` the week's planned days. `keys_given_up` is how
    many key sessions the B and C events on the week's days stand for
    (`app.planner.events.keys_given_up`; step 15 of stage 3), 0 by default: the
    least and the most of key sessions a brief may ask are lowered by it
    (`keys_least`, `keys_most`), as the week builder lowers its counts. `test`
    says that the week holds a marker goal's test (step 16 of stage 3, part 2),
    False by default: the test is the week's one key session, so a brief of the
    week names none (`keys_least` and `keys_most` are 0). `after_a_event` says that
    the week comes after an A event (`app.planner.events.after_an_a_event`; the
    athlete's answer of 2026-12-10, step 17 of stage 3), False by default: such a
    week holds no key session, so a brief of the week names none (`keys_least` and
    `keys_most` are 0).
    """

    load_most: float | None
    sports: tuple[Sport, ...]
    days: Mapping[Weekday, tuple[Sport, ...]]
    preferences: Preferences
    phase: Methodology
    planned_days: int
    keys_given_up: int = 0
    test: bool = False
    after_a_event: bool = False
    aims_at_nothing: bool = False

    def __post_init__(self) -> None:
        # A ruling of the week brief step: the limits refuse the two values no
        # week can have, as `WeekInputs` and `OutlineWeek` do.
        if not _in_sport_order(self.sports):
            raise ValueError(
                "a week's sports are one or more of bike, run and swim, each once, in that order"
            )
        if not _whole(self.planned_days) or not 0 <= self.planned_days <= DAYS_IN_A_WEEK:
            raise ValueError("a week's planned days are a whole number from 0 to 7")
        if not _whole(self.keys_given_up) or self.keys_given_up < 0:
            raise ValueError("the key sessions given up are a whole number from 0")
        if not isinstance(self.test, bool):
            raise ValueError("whether the week holds a test is true or false")
        if not isinstance(self.after_a_event, bool):
            raise ValueError("whether the week comes after an A event is true or false")
        if not isinstance(self.aims_at_nothing, bool):
            raise ValueError("whether the week aims at nothing is true or false")


def _allows(window: Window, sport: Sport) -> bool:
    # A window that names no sports allows every one.
    return window.sports is None or sport in window.sports


def allowed(windows: Sequence[Window], sports: Sequence[Sport]) -> tuple[Sport, ...]:
    """The sports of `sports` that one of a day's windows allows, in the order of `sports`;
    a window that names no sports allows every one."""
    return tuple(sport for sport in sports if any(_allows(one, sport) for one in windows))


def limits_of(
    *,
    phase: Methodology,
    sports: tuple[Sport, ...],
    week: Week,
    planned_days: int,
    windows: Mapping[date, Sequence[Window]],
    preferences: Preferences,
    load_most: float | None,
    events: Sequence[EventDay] = (),
    test: bool = False,
    aims_at_nothing: bool = False,
) -> BriefLimits:
    """The limits of a week: its planned days are the first `planned_days` from its Monday,
    each with the planned sports its windows allow (a date `windows` does not hold has
    none), the key sessions the B and C events on its seven days stand for
    (`keys_given_up`), none by default, whether it holds a marker goal's test
    (`test`, False by default), whether it comes after an A event among `events`
    (`after_an_a_event`), and whether it aims at nothing (`aims_at_nothing`, False by
    default)."""
    return BriefLimits(
        load_most=load_most,
        sports=sports,
        days={
            WEEKDAYS[day.weekday()]: allowed(windows.get(day, ()), sports)
            for day in week.days[:planned_days]
        },
        preferences=preferences,
        phase=phase,
        planned_days=planned_days,
        keys_given_up=keys_given_up(events, week.days),
        test=test,
        after_a_event=after_an_a_event(events, week),
        aims_at_nothing=aims_at_nothing,
    )


# What becomes of a load the athlete types above the most (decided by the athlete on
# 2026-12-11): taken as typed and warned, or refused.
AboveMost = Literal["warned", "refused"]


def above_most(limits: BriefLimits) -> AboveMost | None:
    """What becomes of a load the athlete types in their own brief above `load_most`
    (decided by the athlete on 2026-12-11): None when the week has no most; `refused` in
    a week that aims at nothing (`aims_at_nothing`), whatever is asked; else `warned`:
    the week aims at the load as typed, and what the ramp rule finds of it (W-RAMP) is a
    warning stored with the week, not a fault of the engine. The one place that decides
    it, for `check` and for what `GET /plan/brief` says. A brief the coach fills is
    refused above the most in every case (`check`)."""
    if limits.load_most is None:
        return None
    return "refused" if limits.aims_at_nothing else "warned"


def _above(brief: WeekBrief, limits: BriefLimits) -> bool:
    """Whether the brief's load is above the week's most by more than `ON_THE_BOUND`."""
    return (
        brief.load is not None
        and limits.load_most is not None
        and brief.load > limits.load_most + ON_THE_BOUND
    )


def load_as_typed(brief: WeekBrief, limits: BriefLimits) -> bool:
    """Whether a brief the athlete filled asks a load above the week's most that is taken
    as typed (`above_most` says `warned`; decided by the athlete on 2026-12-11). The week
    is then built with W-RAMP a warning (`app.planner.week.WeekInputs.load_as_typed`);
    a load within the most is built exactly as before. Only for a brief `check` passed
    with `by_athlete`."""
    return _above(brief, limits) and above_most(limits) == "warned"


# The brief's case of each fault of the shared rule.
_SPLIT_CASES: dict[SplitFault, BriefCase] = {
    "not_on_the_steps": "split_not_in_steps",
    "below_the_least": "split_share_too_small",
    "not_the_whole": "split_not_whole",
}


def _check_split(split: Mapping[Sport, int], limits: BriefLimits) -> BriefCase | None:
    if set(split) != set(limits.sports):
        return "split_not_the_sports"
    found = fault(split.values())
    return None if found is None else _SPLIT_CASES[found]


def _check_bricks(
    bricks: Sequence[tuple[Weekday, BrickKind]], limits: BriefLimits
) -> BriefCase | None:
    wishes = limits.preferences
    brick_days = {day for day, _ in wishes.bricks}
    if any(day not in brick_days or day not in limits.days for day, _ in bricks):
        return "brick_not_on_a_brick_day"
    if any(sport not in limits.sports for _, kind in bricks for sport in BRICKS[kind]):
        return "brick_sport_not_planned"
    # The three brick rules of `app.athlete.preferences.check`, held against the
    # kind the brief asks, which may be another than the preferences' own.
    if any(day == wishes.rest_day for day, _ in bricks):
        return "brick_on_rest_day"
    if any(day == wishes.long_ride_day and "bike" not in BRICKS[kind] for day, kind in bricks):
        return "brick_on_long_ride_day"
    if any(day == wishes.long_run_day and kind != "swim_run" for day, kind in bricks):
        return "brick_on_long_run_day"
    return None


def _check_days(days: Mapping[Weekday, tuple[Sport, ...]], limits: BriefLimits) -> BriefCase | None:
    if any(day not in limits.days for day in days):
        return "day_not_planned"
    if any(sport not in limits.sports for sports in days.values() for sport in sports):
        return "day_sport_not_planned"
    if any(sport not in limits.days[day] for day, sports in days.items() for sport in sports):
        return "day_sport_not_allowed"
    return None


def keys_least(limits: BriefLimits) -> int:
    """The fewest key sessions a brief of the week may ask: the phase's least a week
    (`per_week.min`) in a week of seven planned days, else 0, since W-KEYS holds no week
    of fewer than seven planned days to its least (spec 11.1), less the key sessions the
    week's B and C events stand for (`BriefLimits.keys_given_up`), never below 0. In a
    week that holds a test (`BriefLimits.test`) or comes after an A event
    (`BriefLimits.after_a_event`) it is 0. `check` reads it."""
    if limits.test or limits.after_a_event:
        return 0
    least = limits.phase.key_sessions.per_week.min if limits.planned_days == DAYS_IN_A_WEEK else 0
    return max(least - limits.keys_given_up, 0)


def keys_most(limits: BriefLimits) -> int:
    """The most key sessions a brief of the week may ask: the phase's most a week
    (`per_week.max`) less the key sessions the week's B and C events stand for
    (`BriefLimits.keys_given_up`), never below 0 (step 15 of stage 3); in a week that holds
    a test (`BriefLimits.test`), 0: the test is the week's (step 16 of stage 3, part 2);
    in a week that comes after an A event (`BriefLimits.after_a_event`), 0: it holds no
    key session (step 17 of stage 3). `check` reads it."""
    if limits.test or limits.after_a_event:
        return 0
    return max(limits.phase.key_sessions.per_week.max - limits.keys_given_up, 0)


def _check_keys(keys: Sequence[KeyChoice], limits: BriefLimits) -> BriefCase | None:
    bounds = limits.phase.key_sessions
    by_id: dict[str, KeyTemplate] = {one.id: one for one in bounds.templates}
    if any(one.template not in by_id for one in keys):
        return "no_such_key_session"
    templates = [(by_id[one.template], one.level) for one in keys]
    if any(template.sport not in limits.sports for template, _ in templates):
        return "key_sport_not_planned"
    if len(keys) > keys_most(limits):
        return "too_many_key_sessions"
    if len(keys) < keys_least(limits):
        return "too_few_key_sessions"
    counts: dict[Sport, int] = {}
    for template, _ in templates:
        counts[template.sport] = counts.get(template.sport, 0) + 1
    if any(count > bounds.per_sport_max.get(sport, 0) for sport, count in counts.items()):
        return "too_many_of_a_sport"
    if any(level is not None and template.levels is None for template, level in templates):
        return "key_has_no_levels"
    if any(
        level is not None and template.levels is not None and level >= len(template.levels)
        for template, level in templates
    ):
        return "no_such_level"
    return None


def long_bounds(sport: Sport, limits: BriefLimits) -> tuple[int, int] | None:
    """The least and the most seconds a long session of the sport may be asked this week,
    or None when the sport has no long session this week.

    None when the sport is not planned, is not one of `LONG_SPORTS` or has no easy
    template in the week's phase. Otherwise the least of its easy templates' least
    rounded up to a step (`STEP`) and the most of their most rounded down to one:
    what an easy session of the sport may last. `check` reads the bounds here.
    """
    easy = [one for one in limits.phase.fill_sessions.templates if one.sport == sport]
    if sport not in limits.sports or sport not in LONG_SPORTS or not easy:
        return None
    return _up(min(one.duration.min for one in easy)), _down(max(one.duration.max for one in easy))


def long_lengths(sport: Sport, limits: BriefLimits) -> tuple[int, ...]:
    """Every length a brief may ask of the sport's long session this week, in seconds, from
    the least to the most of `long_bounds` one step (`STEP`) apart; the empty tuple when
    the sport has no long session this week. Whatever lists them works none out."""
    bounds = long_bounds(sport, limits)
    if bounds is None:
        return ()
    least, most = bounds
    return tuple(range(least, most + 1, STEP))


def long_planned(
    sessions: Sequence[PlannedSession], sport: Sport, long_ids: Collection[str] = frozenset()
) -> int | None:
    """The seconds of the session in the sport's first easy slot of a week built, which is
    the length a brief's long session of that sport sets; None when the week holds none.

    `sessions` are a week the week builder built, each of them standing. A
    brief's `long` sets the length of the sport's first slot whatever it is
    called (`app.planner.fill.allocate`'s `first`), while the builder calls that
    session the long one only when the sport has two easy sessions or more
    (`app.planner.fill.fill_sessions`). So:

    - the sessions of the sport's easy slots are its sessions that are not key
      and not a leg of a brick other than its main one (`main_leg` of the kind
      `kind_of` gives the day's legs in their places): a brick's main leg is a
      slot (`app.planner.bricks.brick_slots`), its other legs are not
      (`app.planner.bricks.legs`), and a day whose legs make no kind has no leg
      taken for a slot;
    - with two or more of them, the first slot's is the one whose reason is
      `long`, and with none so called the week holds no long session of the
      sport: its first slot is on a lighter day before a B event, which is never
      called the long one (step 15 of stage 3), so the answer is None;
    - with exactly one, it is that one: `allocate` lays out the first n slots,
      so a sport's one easy session is its first slot's;
    - with none, None. A sport that is not one of `LONG_SPORTS` answers None.

    `long_ids` are the ids of the week's key templates marked `long` (long distance,
    stage 3), none by default: a week that holds a key session of one of the sport's
    has that key session for its long one, which a brief's `long` does not set, and
    answers None.
    """
    if sport not in LONG_SPORTS:
        return None
    if any(one.key and one.sport == sport and is_long(one, long_ids) for one in sessions):
        return None
    legs: dict[date, list[PlannedSession]] = {}
    for one in sessions:
        if one.brick is not None:
            legs.setdefault(one.day, []).append(one)
    mains: dict[date, Sport | None] = {}
    for day, of_day in legs.items():
        kind = kind_of([one.sport for one in sorted(of_day, key=lambda one: one.brick or 0)])
        mains[day] = None if kind is None else main_leg(kind)
    easy = [
        one
        for one in sessions
        if one.sport == sport and not one.key and (one.brick is None or mains[one.day] == one.sport)
    ]
    if len(easy) == 1:
        return easy[0].seconds
    return next((one.seconds for one in easy if one.reason == "long"), None)


def long_key_sports(keys: Sequence[KeyChoice], limits: BriefLimits) -> frozenset[Sport]:
    """The sports of the key templates marked `long` among the key sessions asked (long
    distance, stage 3): a sport named here takes no long session's length in the same
    brief (`check`'s `long_key_and_length`), and one whose long session's length is set
    takes no long key template, so whatever offers both offers them by this. An id the
    week's phase does not have names no sport."""
    by_id = {one.id: one for one in limits.phase.key_sessions.templates}
    return frozenset(
        template.sport
        for one in keys
        if (template := by_id.get(one.template)) is not None and template.long
    )


def _check_long(long: Mapping[Sport, int], limits: BriefLimits) -> BriefCase | None:
    held = [
        (seconds, bounds)
        for sport, seconds in long.items()
        if (bounds := long_bounds(sport, limits)) is not None
    ]
    if len(held) != len(long):
        return "no_long_session"
    for seconds, (least, most) in held:
        if seconds % STEP != 0 or not least <= seconds <= most:
            return "long_not_a_length"
    return None


def check(brief: WeekBrief, limits: BriefLimits, *, by_athlete: bool = False) -> BriefCase | None:
    """The first case of `SENTENCES` that applies to the brief, in that order, or None.

    `load_above_most` when the load is above the week's most (`load_most`) by more
    than `ON_THE_BOUND`: for a brief the coach fills, the default, in every case; for
    one the athlete fills (`by_athlete`), only when `above_most` says `refused`, in a
    week that aims at nothing. Otherwise the athlete's load is taken as typed and
    warned (decided by the athlete on 2026-12-11; `load_as_typed`).

    A field that is None is not checked. Within one field, a rule is checked on
    every item before the next rule is. It never raises on values the
    constructors accepted.

    Whether a long session fits its window, and whether the key sessions asked
    can be placed in the week's windows and keep the rules between them, is not
    judged here: that is the week builder's to say.

    The last case, `long_key_and_length` (long distance, stage 3), reads two
    fields: key sessions that name a template marked `long` beside a length of the
    same sport's long session (`long_key_sports`).
    """
    if _above(brief, limits) and (not by_athlete or above_most(limits) == "refused"):
        return "load_above_most"
    found: BriefCase | None = None
    if brief.split is not None:
        found = _check_split(brief.split, limits)
    if found is None and brief.bricks is not None:
        found = _check_bricks(brief.bricks, limits)
    if found is None and brief.days is not None:
        found = _check_days(brief.days, limits)
    if found is None and brief.keys is not None:
        found = _check_keys(brief.keys, limits)
    if found is None and brief.long is not None:
        found = _check_long(brief.long, limits)
    if (
        found is None
        and brief.keys is not None
        and brief.long is not None
        and long_key_sports(brief.keys, limits) & set(brief.long)
    ):
        found = "long_key_and_length"
    return found


def kinds_allowed(day: Weekday, limits: BriefLimits) -> tuple[BrickKind, ...]:
    """The kinds of brick, in the order of `BRICKS`, a brief may ask on `day`: those for
    which the bricks' rules of `check` find nothing in the one brick (day, kind)."""
    return tuple(kind for kind in BRICKS if _check_bricks(((day, kind),), limits) is None)


def on_the_steps(shares: Mapping[Sport, Fraction]) -> dict[Sport, int]:
    """The split in whole percents that `check` passes and is nearest to `shares`, which
    add up to 1, in the order bike, run, swim (a ruling approved with the plan: the form
    starts from it).

    Every sport starts at `LEAST_PERCENT`; what is left of the hundred is handed out
    one step (`STEP_PERCENT`) at a time, each to the sport furthest behind its share:
    its share of the hundred less the percents it holds, exactly, the largest first,
    a tie going to the first in the order bike, run, swim. One sport alone holds 100.
    A ValueError for no sport, a key that is not a sport, a share below 0 or shares
    that do not add up to 1.
    """
    if not shares:
        raise ValueError("a split is worked out for one sport or more")
    if any(sport not in SPORTS for sport in shares):
        raise ValueError("a share is of a sport: bike, run or swim")
    if any(share < 0 for share in shares.values()):
        raise ValueError("a share is from 0")
    if sum(shares.values(), Fraction(0)) != 1:
        raise ValueError("the shares add up to 1")
    order = [sport for sport in SPORTS if sport in shares]
    held = dict.fromkeys(order, LEAST_PERCENT)
    for _ in range((100 - LEAST_PERCENT * len(order)) // STEP_PERCENT):
        # `max` keeps the first of equals, and `order` is bike, run, swim.
        behind = max(order, key=lambda sport: Fraction(shares[sport]) * 100 - held[sport])
        held[behind] += STEP_PERCENT
    return held


def shares(split: Mapping[Sport, int]) -> dict[Sport, Fraction]:
    """Each sport's share of the week, its percent over 100, exactly."""
    return {sport: Fraction(percent, 100) for sport, percent in split.items()}


def narrowed(
    windows: Mapping[date, Sequence[Window]],
    days: Mapping[Weekday, tuple[Sport, ...]] | None,
    sports: Sequence[Sport],
) -> dict[date, tuple[Window, ...]]:
    """The windows a week is built with once the brief's days are applied.

    A date whose weekday `days` does not name, or every date when `days` is
    None, keeps its windows as they are. On a named weekday each window keeps
    the planned sports it allows that are also wanted: when that is every
    planned sport it allowed, it is kept exactly as it is, the same object;
    when it is none, it is dropped; otherwise it is the same window with its
    sports set to those kept, in order. A window that allowed no planned sport
    keeps all it allowed, none, and so is kept as it is (a ruling of the week
    brief step). No window allows more than before.
    """
    made: dict[date, tuple[Window, ...]] = {}
    for day, of_day in windows.items():
        wanted = None if days is None else days.get(WEEKDAYS[day.weekday()])
        if wanted is None:
            made[day] = tuple(of_day)
            continue
        kept: list[Window] = []
        for window in of_day:
            allows = allowed((window,), sports)
            keeps = tuple(sport for sport in allows if sport in wanted)
            if keeps == allows:
                kept.append(window)
            elif keeps:
                kept.append(replace(window, sports=keeps))
        made[day] = tuple(kept)
    return made


def bricks_by_default[T](
    may: Sequence[T], before: Sequence[PlannedSession] | None
) -> tuple[T, ...]:
    """The bricks a week holds when its brief does not say: `may` whole every second week,
    and none in a week with no generated week before it (decided by the athlete on
    2026-12-08).

    `before` is the sessions that stand of the generated week just before, or None
    when there is none. `may` is answered whole when `before` is not None and none
    of its sessions is a leg of a brick; the empty tuple otherwise.
    """
    if before is None or any(one.brick is not None for one in before):
        return ()
    return tuple(may)
