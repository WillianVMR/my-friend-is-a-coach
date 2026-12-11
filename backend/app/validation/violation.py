"""What the validator reports: the invariants of spec 11.1 and the ways each can fail.

A violation names its invariant, where it is, the way the check failed (its
case), and the number measured against the bound it broke, each in the unit
the table of cases gives. Its sentence is fixed for the invariant and the
case and holds no number and nothing of the athlete's: a screen formats the
numbers beside it.

Whether a violation is a fault of the engine (hard) or a warning on a manual
edit (spec 11.1, D15) is the caller's: the validator reports both alike.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, time
from typing import Literal, get_args

from app.methodology.schema import Sport

# How far a float may be past a bound and still be on it (spec 11.1, the
# allowance). It lives here, beside what a violation holds, so that the
# planner's shares of a week (`app.planner.shares`), which the validator's
# W-DIST asks, can read it without importing the checks.
ON_THE_BOUND = 1e-9

InvariantId = Literal[
    "W-DIST",
    "W-KEYS",
    "W-SPACING",
    "W-DOUBLE",
    "W-HARDROW",
    "W-RAMP",
    "W-HOURS",
    "W-CROSS",
    "W-LONG",
    "W-EVENT",
    "S-WINDOW",
    "S-BRICK",
    "S-DAYMAX",
    "S-ENV",
    "S-LENGTH",
    "S-TARGET",
    "B-RECOVERY",
    "B-TAPER",
    "B-FOCUS",
    "P-PHASES",
]
Scope = Literal["week", "session", "day", "step", "block", "plan"]
# What `measured` and `bound` count, by case. None: the case has no number.
Unit = Literal[
    "share",
    "sessions",
    "hours",
    "minutes",
    "days",
    "weeks",
    "fitness",
    "load",
    "watts",
    "beats per minute",
    "seconds per kilometre",
    "seconds per 100 m",
    "seconds",
]


@dataclass(frozen=True)
class Invariant:
    """A named check of spec 11.1, and what it is about."""

    id: InvariantId
    scope: Scope
    check: str


# The table of spec 11.1, in its order: the order violations are reported in.
INVARIANTS: tuple[Invariant, ...] = (
    Invariant(
        "W-DIST",
        "week",
        "Share of planned time in each zone is within the methodology's min and max",
    ),
    Invariant("W-KEYS", "week", "Number of key sessions within bounds, overall and per sport"),
    Invariant("W-SPACING", "week", "Hours between key sessions at least the minimum"),
    Invariant(
        "W-DOUBLE",
        "week",
        "Double threshold days hold two threshold sessions at their first level, far enough "
        "apart, and no more of them than the methodology allows",
    ),
    Invariant("W-HARDROW", "week", "Consecutive hard days at most the maximum"),
    Invariant("W-RAMP", "week", "Projected weekly fitness gain at most the maximum"),
    Invariant("W-HOURS", "week", "Planned time within the weekly hours limit"),
    Invariant("W-CROSS", "week", "Cross-sport rules hold"),
    Invariant(
        "W-LONG",
        "week",
        "No session that is not a key session is more than the methodology's share of the "
        "week's planned time",
    ),
    Invariant(
        "W-EVENT",
        "week",
        "The lighter days before a B event hold no key session, no brick and no session "
        "longer than its easy template's least, and the week after an A event holds no key "
        "session",
    ),
    Invariant(
        "S-WINDOW",
        "session",
        "Inside an availability window that allows its sport; no overlap",
    ),
    Invariant("S-BRICK", "day", "A brick's legs back to back in one window, in race order"),
    Invariant("S-DAYMAX", "day", "Sessions per day at most the maximum"),
    Invariant(
        "S-ENV",
        "session",
        "Key bike power sessions on the trainer; outdoor rides use HR targets",
    ),
    Invariant(
        "S-LENGTH",
        "session",
        "A session of a fill template lasts within the template's least and most",
    ),
    Invariant(
        "S-TARGET",
        "step",
        "Target derived from the stored threshold snapshot and inside sane bounds",
    ),
    Invariant("B-RECOVERY", "block", "A recovery week at least every N weeks"),
    Invariant("B-TAPER", "block", "Load decreases through the taper"),
    Invariant(
        "B-FOCUS",
        "block",
        "A focus block ends the plan, in a recovery week; beside an event, it holds no event day",
    ),
    Invariant("P-PHASES", "plan", "Phases are contiguous and end on the goal date"),
)

_RANK: dict[str, int] = {one.id: index for index, one in enumerate(INVARIANTS)}


@dataclass(frozen=True)
class Case:
    """One way an invariant can fail: its name, the unit of its numbers, its sentence."""

    invariant: InvariantId
    name: str
    unit: Unit | None
    sentence: str


def _per_sport() -> tuple[Case, ...]:
    # One case per sport, so that the sport is in the case and not in a number.
    return tuple(
        Case(
            "W-KEYS",
            f"{sport}_above_max",
            "sessions",
            f"The week has more {sport} key sessions than the methodology allows for that sport.",
        )
        for sport in get_args(Sport)
    )


def _distribution() -> tuple[Case, ...]:
    words = {"low": "low", "moderate": "moderate", "high": "high"}
    cases: list[Case] = []
    for zone, word in words.items():
        cases.append(
            Case(
                "W-DIST",
                f"{zone}_below_min",
                "share",
                f"The week's share of {word} intensity time is below the methodology's minimum.",
            )
        )
        cases.append(
            Case(
                "W-DIST",
                f"{zone}_above_max",
                "share",
                f"The week's share of {word} intensity time is above the methodology's maximum.",
            )
        )
    return tuple(cases)


# Every case, by invariant in the order of the table: the order of the cases of
# one invariant at one place is the order here.
CASES: tuple[Case, ...] = (
    # W-DIST: measured is the zone's share of the week's planned time, bound
    # the methodology's min or max share for the week's phase.
    *_distribution(),
    # W-KEYS: measured is the number of key sessions, bound the min or max.
    Case(
        "W-KEYS",
        "below_min",
        "sessions",
        "The week has fewer key sessions than the methodology asks for.",
    ),
    Case(
        "W-KEYS",
        "above_max",
        "sessions",
        "The week has more key sessions than the methodology allows.",
    ),
    *_per_sport(),
    # W-SPACING: measured is the hours from the start of the key session before
    # to this one's start, bound the least the methodology allows.
    Case(
        "W-SPACING",
        "too_close",
        "hours",
        "This key session starts too soon after the key session before it.",
    ),
    # W-DOUBLE (double-threshold days of stage 3), only for a phase whose file
    # plans double days: a day of two key sessions, both threshold, is a double
    # day (`app.planner.doubles`). For `more_than_two`, measured is the day's key
    # sessions and bound two; for `too_soon_after_first`, measured is the hours
    # from the end of the day's first session to the start of its second and
    # bound the file's `hours_between_min`; for `too_many_days`, measured is the
    # week's double days and bound the file's `per_week_max`. The other two have
    # no number.
    Case(
        "W-DOUBLE",
        "more_than_two",
        "sessions",
        "This day has more than two key sessions, and a double threshold day holds two.",
    ),
    Case(
        "W-DOUBLE",
        "not_threshold",
        None,
        "This key session shares its day with another key session, and only two threshold "
        "sessions may share a day.",
    ),
    Case(
        "W-DOUBLE",
        "above_first_level",
        None,
        "This session of a double threshold day is above its template's first level.",
    ),
    Case(
        "W-DOUBLE",
        "too_soon_after_first",
        "hours",
        "This second session of a double threshold day starts too soon after the first ends.",
    ),
    Case(
        "W-DOUBLE",
        "too_many_days",
        "days",
        "The week has more double threshold days than the methodology allows.",
    ),
    # W-HARDROW: measured is the length of the run of hard days, bound the most.
    Case(
        "W-HARDROW",
        "too_many_in_row",
        "days",
        "Too many hard days in a row: this day is one more than the methodology allows.",
    ),
    # W-HARDROW, a run that holds an event's day (step 15 of stage 3): as above.
    Case(
        "W-HARDROW",
        "too_many_beside_event",
        "days",
        "Too many hard days in a row: an event's day counts as a hard day, and this day is "
        "one more than the methodology allows.",
    ),
    # W-RAMP: measured is the projected gain of fitness over the week, bound the most.
    Case(
        "W-RAMP",
        "above_max",
        "fitness",
        "The week's planned load raises fitness by more than the methodology allows.",
    ),
    # W-HOURS: measured is the week's planned time, bound the athlete's weekly most.
    Case(
        "W-HOURS",
        "above_max",
        "hours",
        "The week's planned time is more than the athlete's weekly hours.",
    ),
    # W-CROSS: measured is the number of days without a key session, bound the least.
    Case(
        "W-CROSS",
        "no_day_without_key",
        "days",
        "Every day of the week has a key session, and a week needs a day without one.",
    ),
    # W-CROSS, a key run: measured is the hours from the start of the latest key
    # ride at or before it to its start, bound the least of spec 10.4.
    Case(
        "W-CROSS",
        "key_run_after_key_ride",
        "hours",
        "This key run starts too soon after a key ride.",
    ),
    # W-CROSS, a long run: no number.
    Case(
        "W-CROSS",
        "long_run_after_long_ride",
        None,
        "This long run is on the day after a long ride.",
    ),
    # W-CROSS, a day: no number.
    Case(
        "W-CROSS",
        "ride_and_run_same_day",
        None,
        "This day has both a ride and a run, and only a swim may share a day with either.",
    ),
    # W-LONG: measured is the session's share of the week's planned time in its
    # sport, bound the methodology's max_share_of_week for that sport.
    Case(
        "W-LONG",
        "above_max",
        "share",
        "This session is a larger share of the week's planned time than the methodology "
        "allows a long session.",
    ),
    # W-EVENT (step 15 of stage 3): a key session and a brick on a lighter day
    # have no number, as S-BRICK's key leg; a session longer than its least is
    # measured by its seconds, bound the least the builder gives its slot.
    Case(
        "W-EVENT",
        "key_on_light_day",
        None,
        "A key session on a lighter day before a B event: the days before the event hold "
        "no key session.",
    ),
    Case(
        "W-EVENT",
        "brick_on_light_day",
        None,
        "A brick on a lighter day before a B event: the days before the event hold no brick.",
    ),
    Case(
        "W-EVENT",
        "longer_than_least",
        "seconds",
        "A session on a lighter day before a B event lasts longer than its easy template's "
        "shortest.",
    ),
    # W-EVENT (step 17 of stage 3): a key session in the week after an A event has no
    # number, as a key session on a lighter day.
    Case(
        "W-EVENT",
        "key_after_a_event",
        None,
        "A key session in the week after an A event: that week holds no key session.",
    ),
    # S-WINDOW: no number.
    Case(
        "S-WINDOW",
        "no_window_that_day",
        None,
        "The athlete has no window on this session's day.",
    ),
    Case(
        "S-WINDOW",
        "outside_window",
        None,
        "This session does not lie inside one of the day's windows.",
    ),
    Case(
        "S-WINDOW",
        "sport_not_allowed",
        None,
        "This session lies inside a window that does not allow its sport.",
    ),
    Case(
        "S-WINDOW",
        "window_shared",
        None,
        "This session is in a window that already holds another session.",
    ),
    Case(
        "S-WINDOW",
        "overlap",
        None,
        "This session overlaps a session before it.",
    ),
    # S-BRICK (the brick step of stage 3, as the athlete approved its plan on
    # 2026-12-07): no number, as S-WINDOW's cases.
    Case(
        "S-BRICK",
        "legs_misnumbered",
        None,
        "The legs of this day's brick are not numbered from the first, each place once, "
        "and a brick has at least two.",
    ),
    Case(
        "S-BRICK",
        "unknown_kind",
        None,
        "The legs of this day's brick are not one of the kinds of brick, in race order.",
    ),
    Case(
        "S-BRICK",
        "not_back_to_back",
        None,
        "This leg of a brick does not start when the leg before it ends.",
    ),
    Case(
        "S-BRICK",
        "key_leg",
        None,
        "This leg of a brick is a key session, and no leg of a brick is one.",
    ),
    Case(
        "S-BRICK",
        "not_one_window",
        None,
        "The legs of this day's brick do not all lie inside one window of the day.",
    ),
    Case(
        "S-BRICK",
        "not_alone",
        None,
        "This day holds a session besides its brick, and a brick day holds the brick alone.",
    ),
    # S-DAYMAX: measured is the day's sessions, a brick counted as one, bound the
    # lowest of the three limits.
    Case(
        "S-DAYMAX",
        "above_max",
        "sessions",
        "The day has more sessions than the lowest of its limits allows.",
    ),
    # S-ENV: no number.
    Case(
        "S-ENV",
        "key_not_on_trainer",
        None,
        "A key bike session above low intensity is ridden on the trainer.",
    ),
    Case(
        "S-ENV",
        "key_not_by_power",
        None,
        "A key bike session above low intensity has power targets only.",
    ),
    Case(
        "S-ENV",
        "outdoor_not_by_heart_rate",
        None,
        "An outdoor ride has heart rate targets only.",
    ),
    # S-LENGTH: measured is the session's length, bound its fill template's
    # least or most, both in minutes.
    Case(
        "S-LENGTH",
        "below_min",
        "minutes",
        "This session is shorter than its template allows.",
    ),
    Case(
        "S-LENGTH",
        "above_max",
        "minutes",
        "This session is longer than its template allows.",
    ),
    # S-TARGET: measured is the step's resolved number, bound what its
    # snapshot gives or the sane bound it broke, in watts, beats per minute,
    # seconds per kilometre or seconds per 100 m by the step's anchor.
    Case(
        "S-TARGET",
        "threshold_missing",
        None,
        "The session's snapshot holds no threshold for this step's anchor.",
    ),
    Case(
        "S-TARGET",
        "low_watts_not_derived",
        "watts",
        "The low end of this step's target is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "high_watts_not_derived",
        "watts",
        "The high end of this step's target is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "low_beats_not_derived",
        "beats per minute",
        "The low end of this step's target is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "high_beats_not_derived",
        "beats per minute",
        "The high end of this step's target is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "watts_below_min",
        "watts",
        "This step's power target is below the lowest a target can be.",
    ),
    Case(
        "S-TARGET",
        "watts_above_max",
        "watts",
        "This step's power target is above the highest a target can be.",
    ),
    Case(
        "S-TARGET",
        "beats_below_min",
        "beats per minute",
        "This step's heart rate target is below the lowest a target can be.",
    ),
    Case(
        "S-TARGET",
        "beats_above_max",
        "beats per minute",
        "This step's heart rate target is above the highest a target can be.",
    ),
    # A pace: "low" and "high" name the smaller and the larger resolved number,
    # as for watts and beats, and the smaller number of a pace is its faster end.
    Case(
        "S-TARGET",
        "low_run_pace_not_derived",
        "seconds per kilometre",
        "The faster end of this step's pace target is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "high_run_pace_not_derived",
        "seconds per kilometre",
        "The slower end of this step's pace target is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "low_swim_pace_not_derived",
        "seconds per 100 m",
        "The faster end of this step's pace target is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "high_swim_pace_not_derived",
        "seconds per 100 m",
        "The slower end of this step's pace target is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "run_pace_below_min",
        "seconds per kilometre",
        "This step's pace target is faster than the fastest a target can be.",
    ),
    Case(
        "S-TARGET",
        "run_pace_above_max",
        "seconds per kilometre",
        "This step's pace target is slower than the slowest a target can be.",
    ),
    Case(
        "S-TARGET",
        "swim_pace_below_min",
        "seconds per 100 m",
        "This step's pace target is faster than the fastest a target can be.",
    ),
    Case(
        "S-TARGET",
        "swim_pace_above_max",
        "seconds per 100 m",
        "This step's pace target is slower than the slowest a target can be.",
    ),
    # A swim step by distance: measured is the step's seconds, bound the seconds
    # its metres take at the middle of its pace against the snapshot's CSS.
    Case(
        "S-TARGET",
        "seconds_not_derived",
        "seconds",
        "The time of this step by distance is not what its distance takes at its pace.",
    ),
    # A work step's heart rate ceiling (spec 9.5; the Norwegian step of stage 3):
    # measured is the step's ceiling, bound what its snapshot gives or the sane
    # bound it broke, in beats per minute; for `hr_ceiling_not_derived`, both
    # only when both are numbers.
    Case(
        "S-TARGET",
        "hr_ceiling_not_derived",
        "beats per minute",
        "This step's heart rate ceiling is not what its snapshot gives.",
    ),
    Case(
        "S-TARGET",
        "hr_ceiling_below_min",
        "beats per minute",
        "This step's heart rate ceiling is below the lowest a heart rate target can be.",
    ),
    Case(
        "S-TARGET",
        "hr_ceiling_above_max",
        "beats per minute",
        "This step's heart rate ceiling is above the highest a heart rate target can be.",
    ),
    # B-RECOVERY: measured is the length of the run of build weeks, bound the
    # most build weeks in a row the rule leaves room for, N - 1, N the
    # recovery_week_every of the phase of the week at fault, in weeks.
    Case(
        "B-RECOVERY",
        "too_many_build_weeks",
        "weeks",
        "Too many build weeks in a row: this week is one more than the methodology "
        "allows without a recovery week.",
    ),
    # B-TAPER: measured is the taper week's target load, bound the target load
    # of the week before it.
    Case(
        "B-TAPER",
        "not_below_week_before",
        "load",
        "This taper week's target load is not below the target load of the week before it.",
    ),
    # B-FOCUS (step 16 of stage 3, part 2): no number.
    Case(
        "B-FOCUS",
        "not_last_phase",
        None,
        "This phase with a focus is not the plan's last phase, and a focus block ends the plan.",
    ),
    Case(
        "B-FOCUS",
        "last_week_not_recovery",
        None,
        "The last week of this phase with a focus is not a recovery week, and the test "
        "week is one.",
    ),
    # Beside an event (step 17 of stage 3, part 2), the one case checked: no number.
    Case(
        "B-FOCUS",
        "holds_event",
        None,
        "This phase with a focus holds the event's day, and the event's own week has no focus.",
    ),
    # P-PHASES: no number.
    Case("P-PHASES", "no_phase", None, "The plan has no phase."),
    Case(
        "P-PHASES",
        "first_not_at_start",
        None,
        "The first phase does not start on the plan's first Monday.",
    ),
    Case(
        "P-PHASES",
        "not_contiguous",
        None,
        "This phase does not start on the day after the phase before it ends.",
    ),
    Case(
        "P-PHASES",
        "not_on_monday",
        None,
        "This phase does not start on a Monday, and phases change on Mondays.",
    ),
    Case(
        "P-PHASES",
        "out_of_order",
        None,
        "This phase does not come after the phase before it in the order base, build, peak, taper.",
    ),
    Case(
        "P-PHASES",
        "last_not_at_end",
        None,
        "The last phase does not end where the plan ends: on the event day, or on the "
        "last Sunday without an event.",
    ),
    Case(
        "P-PHASES",
        "week_not_in_its_phase",
        None,
        "This week's phase is not the phase its Monday lies in.",
    ),
)

_CASES: dict[tuple[str, str], tuple[int, Case]] = {
    (one.invariant, one.name): (index, one) for index, one in enumerate(CASES)
}


def case_of(invariant: str, name: str) -> Case:
    """The case of an invariant by its name; ValueError for one the table does not hold."""
    found = _CASES.get((invariant, name))
    if found is None:
        raise ValueError("the table holds no such case for this invariant")
    return found[1]


# A step's place in its session: the item, and inside a repeat the inner item.
StepPlace = tuple[int] | tuple[int, int]


@dataclass(frozen=True)
class Where:
    """Where a violation is: a week, a day of it, a session by its start, a step by its place."""

    week_first_day: date
    day: date | None = None
    start: time | None = None
    step: StepPlace | None = None

    def key(self) -> tuple[object, ...]:
        """For ordering: the week, then what has no day before what has, and so on down."""
        return (
            self.week_first_day,
            self.day is not None,
            self.day or self.week_first_day,
            self.start is not None,
            self.start or time.min,
            self.step is not None,
            self.step or (),
        )


@dataclass(frozen=True)
class Violation:
    """One invariant broken at one place, one way."""

    invariant: InvariantId
    where: Where
    case: str
    measured: float | None
    bound: float | None
    sentence: str

    def __post_init__(self) -> None:
        if self.sentence != case_of(self.invariant, self.case).sentence:
            raise ValueError("a violation's sentence is its case's")


def violation(
    invariant: InvariantId,
    case: str,
    where: Where,
    *,
    measured: float | None = None,
    bound: float | None = None,
) -> Violation:
    """A violation with its case's sentence."""
    return Violation(
        invariant=invariant,
        where=where,
        case=case,
        measured=measured,
        bound=bound,
        sentence=case_of(invariant, case).sentence,
    )


def _key(one: Violation) -> tuple[object, ...]:
    return (
        _RANK[one.invariant],
        one.where.key(),
        _CASES[(one.invariant, one.case)][0],
        one.measured is not None,
        one.measured or 0.0,
        one.bound is not None,
        one.bound or 0.0,
    )


def in_order(violations: Iterable[Violation]) -> list[Violation]:
    """Violations in the order of the table of 11.1, then by where, then by case."""
    return sorted(violations, key=_key)
