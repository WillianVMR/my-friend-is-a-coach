"""Where a week's key sessions go: the first step of the scheduling of spec 10.3.

One pure function, `place_keys`. It moves key sessions already made, of any
sport, to a day and a start each, in the athlete's windows (spec 3.3), by an
ordered search with backtracking. It does not write its own rules about what may
stand next to what: after each session is put down, the sessions placed so far
are judged as a week by the validator (spec 11.1), and the placement stands when
none of the invariants about where sessions go is broken, the rules between
sports of spec 10.4 (W-CROSS) among them. So the week before and the week's own
phase are read by the same code that checks a finished week.

Every invariant judged here only grows as sessions are added: a key session too
close to another stays too close whatever is placed between them, a run of hard
days only lengthens, a window shared or a day over its limit stays so, and a
week with no day free of key sessions stays without one. So a placement that
breaks one never becomes whole by placing more, and stopping a branch at the
first break loses no answer.

Two shortcuts keep a request that cannot be met from trying every arrangement.
Neither changes the answer, only the time it takes:

- Sessions alike in everything but day and start are interchangeable, so the
  later of two such goes only to a place after the earlier's. The answer is the
  first complete placement in the fixed order, and in it the alike sessions
  already stand in that order: swapping two of them gives the same week, which
  the judge finds the same, at a place earlier in the order.
- Before a pass searches, a count: with `min_hours_between_key_sessions` of H
  hours, n key sessions need n - 1 gaps of H hours from the earliest start of a
  window that could hold one of them to the latest. When those starts are
  closer, no placement keeps the spacing, and the pass has no answer.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date, time

from app.athlete.availability import WEEKDAYS, Weekday, Window
from app.athlete.preferences import Preferences
from app.athlete.week import Week
from app.methodology.primitives import MinHoursBetweenKeySessions
from app.methodology.schema import PhaseName, Sport
from app.planner.model import SECONDS_IN_A_DAY, PlannedSession, PlannedWeek
from app.validation.week import WeekContext, validate_week

# The invariants about where sessions go (spec 11.1), the judge of a placement.
# The others, the week's shares, its count of key sessions, its hours and its
# ramp, are of the whole week, which the caller judges once it is built. W-EVENT
# keeps a key session off the lighter days before a B event (step 15 of stage 3):
# of a key session it finds only that, which only grows as sessions are added.
JUDGED = frozenset({"W-SPACING", "W-HARDROW", "W-CROSS", "W-EVENT", "S-WINDOW", "S-DAYMAX"})


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60 + moment.second


@dataclass(frozen=True)
class _Place:
    """A window of a day: where one session may start."""

    day: date
    window: Window

    def holds(self, session: PlannedSession) -> bool:
        """Whether the window allows the session's sport and has room for it from its start."""
        sports = self.window.sports
        allowed = sports is None or session.sport in sports
        return allowed and _seconds(self.window.start) + session.seconds <= _seconds(
            self.window.end
        )


def _places(days: Sequence[date], context: WeekContext) -> list[_Place]:
    """The windows of the days, days in the order given and a day's windows by start."""
    return [
        _Place(day, one)
        for day in days
        for one in sorted(context.windows.get(day, ()), key=lambda w: (w.start, w.end))
    ]


def _passes(
    week: Week,
    context: WeekContext,
    preferences: Preferences,
    sports: Sequence[Sport],
    brick_days: Collection[Weekday] = (),
) -> list[list[date]]:
    """The days each pass of the search may use, in the order the passes run.

    The rest day, the long ride's day, the long run's day and the brick days
    are wishes (spec 3.4; the brick step of stage 3): first the rest day is
    left free, with the long ride's day when the bike is planned, the long
    run's day when the run is, and `brick_days`, the weekdays of the week's
    bricks that have a window; then the rest day and the brick days, since the
    long days give way before a brick does; then only the rest day; then every
    planned day is used. A preference of None leaves no day out, and a pass
    that would allow the same days as the one before it is skipped, since it
    could only fail again. With no brick day, the second pass is the third, and
    there are the three passes there were before bricks.
    """
    planned = week.days[: context.planned_days]

    def without(*left_out: Weekday | None) -> list[date]:
        return [day for day in planned if WEEKDAYS[day.weekday()] not in left_out]

    rest = preferences.rest_day
    long_ride = preferences.long_ride_day if "bike" in sports else None
    long_run = preferences.long_run_day if "run" in sports else None
    passes: list[list[date]] = []
    for days in (
        without(rest, long_ride, long_run, *brick_days),
        without(rest, *brick_days),
        without(rest),
        planned,
    ):
        if not passes or days != passes[-1]:
            passes.append(days)
    return passes


def _alike(one: PlannedSession, other: PlannedSession) -> bool:
    """Whether two sessions are the same in everything but day and start."""
    return replace(one, day=other.day, start=other.start) == other


def _earlier_alike(ordered: Sequence[PlannedSession]) -> list[int | None]:
    """For each session, the nearest one before it in the order that is alike, if any."""
    found: list[int | None] = []
    for index, session in enumerate(ordered):
        before = [at for at in range(index) if _alike(ordered[at], session)]
        found.append(before[-1] if before else None)
    return found


def _too_close_to_space(
    ordered: Sequence[PlannedSession], places: Sequence[_Place], hours: int | None
) -> bool:
    """Whether the windows that could hold a session start too close together for the
    sessions to keep `hours` between each two (see the module's docstring)."""
    if hours is None or len(ordered) < 2:
        return False
    starts = [
        place.day.toordinal() * SECONDS_IN_A_DAY + _seconds(place.window.start)
        for place in places
        if any(place.holds(session) for session in ordered)
    ]
    if not starts:
        # The search finds no place without asking the judge anything.
        return False
    return max(starts) - min(starts) < (len(ordered) - 1) * hours * 3_600


class _Search:
    """The depth-first search of one pass over a fixed list of places."""

    def __init__(
        self,
        ordered: Sequence[PlannedSession],
        places: Sequence[_Place],
        *,
        week: Week,
        phase: PhaseName,
        context: WeekContext,
    ) -> None:
        self.ordered = ordered
        self.places = places
        self.week = week
        self.phase = phase
        self.context = context
        self.placed: list[PlannedSession] = []
        self.used: list[int] = []
        self.earlier_alike = _earlier_alike(ordered)

    def stands(self) -> bool:
        """Whether the sessions placed so far break none of the judged invariants."""
        found = validate_week(PlannedWeek(self.week, self.phase, tuple(self.placed)), self.context)
        return not any(one.invariant in JUDGED for one in found)

    def run(self, index: int = 0) -> bool:
        """Place the sessions from `index` on; True once every session stands."""
        if index == len(self.ordered):
            return True
        session = self.ordered[index]
        alike = self.earlier_alike[index]
        # A session alike an earlier one goes only after it (the module's docstring).
        first = 0 if alike is None else self.used[alike] + 1
        for at in range(first, len(self.places)):
            place = self.places[at]
            # A window holds one session (spec 3.3).
            if at in self.used or not place.holds(session):
                continue
            self.placed.append(replace(session, day=place.day, start=place.window.start))
            self.used.append(at)
            if self.stands() and self.run(index + 1):
                return True
            self.placed.pop()
            self.used.pop()
        return False


def place_keys(
    keys: Sequence[PlannedSession],
    *,
    week: Week,
    phase: PhaseName,
    context: WeekContext,
    preferences: Preferences,
    sports: Sequence[Sport] = ("bike",),
    brick_days: Collection[Weekday] = (),
) -> tuple[PlannedSession, ...] | None:
    """The key sessions, each moved to its day and start, in time order; None when they
    cannot all be placed.

    Only what a session is is read, never the day and start it was made with.
    A session may go to a window of one of the week's planned days, the first
    `context.planned_days` from its Monday, that allows its sport, and starts
    at the window's start and ends at or before its end; a window holds one
    session. A placement stands when the validator finds none of `JUDGED` in
    the sessions placed so far, the week before included (spec 11.1).

    The order is fixed, so that the same inputs give the same answer: the
    sessions hardest first, by planned load, in the order given among equals;
    each to the earliest place that stands, days from Monday and a day's
    windows by start; when a session finds no place, the one before it tries
    its next. The first complete placement is the answer.

    The rest day, the long ride's day and the long run's day are wishes (spec
    3.4), kept by passes (`_passes`) by the sports the week is planned for
    (`sports`, the bike alone by default), and so are the weekdays of the
    week's bricks that have a window (`brick_days`, none by default): the
    first pass that places every session is the answer. A brick's legs are
    not among the sessions judged here; the caller leaves out a brick whose
    day took a key session.
    """
    ordered = sorted(keys, key=lambda one: -one.load)
    spacing = context.methodology.phase(phase).constraint(MinHoursBetweenKeySessions)
    hours = spacing.value if spacing is not None else None
    for days in _passes(week, context, preferences, sports, brick_days):
        places = _places(days, context)
        if _too_close_to_space(ordered, places, hours):
            continue
        search = _Search(ordered, places, week=week, phase=phase, context=context)
        if search.run():
            return tuple(sorted(search.placed, key=lambda one: (one.day, _seconds(one.start))))
    return None
