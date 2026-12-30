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

A week may hold kept sessions (`WeekInputs.kept`, step 14 of stage 3): sessions
already there that stay exactly as they are. They are in every week judged, and
a placement stands when the validator finds none of the judged invariants beyond
what the kept sessions break alone (`baseline`, a ruling approved with the plan,
R5). A finding the kept sessions already have may then hide one of an added
session at the same place, so a placement broken at one step can become whole
at a later one, by a run of hard days that merges into one the kept sessions
already made too long; the search may then miss such a placement, never answer
one that does not stand. With no kept session nothing of this is read.

On a phase whose file has a `double_days` block (double-threshold days of stage
3), the search never puts a key session on a day that already holds one, placed
or kept (`_Search.run`): W-SPACING makes room for a double day there, so it no
longer keeps two key sessions off one day, and the builder plans a double day
only where the athlete named one (`app.planner.doubles`), placing it before the
search as a kept session is. On any other phase the search is as before.

A key session of a template marked `long` (long distance, stage 3) wishes its
sport's long day, the long ride's or the long run's (`_long_days`): before the
passes, one more pass puts it on that day alone and every other session on the
days the first pass allows (`_Search`'s `pinned`). When that places nothing, the
passes run as for any key session. A week with no such session has no such pass,
and is searched as before.

The week builder may close days to the search (`place_keys`' `closed_days`; step B4):
the day of a benchmark ride it has placed, and the day before it, take no key session.
With none closed the search is as before.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, time

from app.athlete.availability import WEEKDAYS, Weekday, Window
from app.athlete.preferences import Preferences
from app.athlete.week import Week
from app.methodology.primitives import MinHoursBetweenKeySessions
from app.methodology.schema import PhaseName, Sport
from app.planner.model import SECONDS_IN_A_DAY, PlannedSession, PlannedWeek
from app.validation.violation import InvariantId, Violation, Where
from app.validation.week import (
    NEVER_ON_ONE_DAY,
    WeekContext,
    sessions_per_day_max,
    validate_week,
)

# The invariants about where sessions go (spec 11.1), the judge of a placement.
# The others, the week's shares, its count of key sessions, its hours and its
# ramp, are of the whole week, which the caller judges once it is built. W-EVENT
# keeps a key session off the lighter days before a B event (step 15 of stage 3)
# and out of the week after an A event (step 17 of stage 3): of a key session it
# finds only that, which only grows as sessions are added.
JUDGED = frozenset(
    {"W-SPACING", "W-DOUBLE", "W-HARDROW", "W-CROSS", "W-EVENT", "S-WINDOW", "S-DAYMAX"}
)


def _seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60 + moment.second


# A violation as the week builder compares it with those of the kept sessions alone:
# by invariant, case and where (a ruling approved with the plan, R5; step 14 of
# stage 3). Its numbers are not compared.
Finding = tuple[InvariantId, str, Where]


def finding(one: Violation) -> Finding:
    """The violation's invariant, case and where."""
    return (one.invariant, one.case, one.where)


def taken_by(window: Window, session: PlannedSession) -> bool:
    """Whether the session's time, from its start to its end on its day, overlaps the
    window, which is of the same day: one that ends when the window starts, or starts when
    it ends, does not, as S-WINDOW's overlap reads it."""
    return session.start_seconds < _seconds(window.end) and _seconds(window.start) < (
        session.end_seconds
    )


def free_windows(
    windows: Mapping[date, Sequence[Window]], kept: Sequence[PlannedSession]
) -> Mapping[date, Sequence[Window]]:
    """The windows no kept session takes: each day's, less every window that the time of a
    kept session of that day overlaps (`taken_by`). No key session is placed in a window
    taken, and it is no easy slot (a ruling approved with the plan, R5; step 14 of stage 3).
    With no kept session, `windows` itself."""
    if not kept:
        return windows
    return {
        day: tuple(
            one
            for one in of_day
            if not any(session.day == day and taken_by(one, session) for session in kept)
        )
        for day, of_day in windows.items()
    }


def kept_brick_days(kept: Sequence[PlannedSession]) -> frozenset[date]:
    """The days that hold a kept leg of a brick (`brick` set), closed to every session the
    week builder adds (step 14 of stage 3)."""
    return frozenset(one.day for one in kept if one.brick is not None)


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
        kept: Sequence[PlannedSession] = (),
        baseline: Collection[Finding] = frozenset(),
        pinned: Mapping[int, date] | None = None,
    ) -> None:
        self.ordered = ordered
        # The long key sessions' days, by the session's index in `ordered` (long
        # distance, stage 3): a session pinned goes only to its day, and no other
        # session goes to a day pinned. None: no session is pinned.
        self.pinned = pinned or {}
        self.pinned_days = frozenset(self.pinned.values())
        self.places = places
        self.week = week
        self.phase = phase
        self.context = context
        self.kept = tuple(kept)
        self.baseline = baseline
        self.most_a_day = (
            sessions_per_day_max(context.methodology.phase(phase), context.limits) if kept else 0
        )
        # R4 of double-threshold days: on a phase that plans them, a day of a key
        # session takes no other key session from the search.
        self.one_key_a_day = context.methodology.phase(phase).key_sessions.double_days is not None
        self.placed: list[PlannedSession] = []
        self.used: list[int] = []
        self.earlier_alike = _earlier_alike(ordered)

    def stands(self) -> bool:
        """Whether the sessions placed so far, with the kept ones, break none of the judged
        invariants beyond what the kept sessions break alone (`baseline`)."""
        found = validate_week(
            PlannedWeek(self.week, self.phase, (*self.placed, *self.kept)), self.context
        )
        return not any(
            one.invariant in JUDGED and finding(one) not in self.baseline for one in found
        )

    def room_beside_kept(self, day: date, session: PlannedSession) -> bool:
        """Whether a day that holds kept sessions has room for the session: the kept ones
        count as sessions of their day for its most (`sessions_per_day_max`, a brick's legs
        as one), and their sports are on it for `NEVER_ON_ONE_DAY`, as a placed key session
        does (step 14 of stage 3). The validator says the same of a day the kept sessions
        did not already break; this says it also of one they did, where the baseline would
        hide the fault of the session added. A day with no kept session: True."""
        of_day = [one for one in self.kept if one.day == day]
        if not of_day:
            return True
        held = sum(one.brick is None for one in of_day) + any(
            one.brick is not None for one in of_day
        )
        held += sum(one.day == day for one in self.placed)
        if held + 1 > self.most_a_day:
            return False
        if session.sport not in NEVER_ON_ONE_DAY:
            return True
        apart = NEVER_ON_ONE_DAY - {session.sport}
        return not any(one.sport in apart for one in (*of_day, *self.placed) if one.day == day)

    def on_its_day(self, index: int, day: date) -> bool:
        """Whether the session at `index` may go to `day`: a pinned one only to its own day,
        any other only to a day no session is pinned to."""
        if index in self.pinned:
            return day == self.pinned[index]
        return day not in self.pinned_days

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
            if self.pinned and not self.on_its_day(index, place.day):
                continue
            if self.kept and not self.room_beside_kept(place.day, session):
                continue
            if self.one_key_a_day and any(
                one.key and one.day == place.day for one in (*self.placed, *self.kept)
            ):
                continue
            self.placed.append(replace(session, day=place.day, start=place.window.start))
            self.used.append(at)
            if self.stands() and self.run(index + 1):
                return True
            self.placed.pop()
            self.used.pop()
        return False


def _long_days(
    ordered: Sequence[PlannedSession],
    week: Week,
    context: WeekContext,
    preferences: Preferences,
    sports: Sequence[Sport],
    long_ids: Collection[str],
) -> dict[int, date]:
    """The day each long key session wishes, by its index in `ordered` (long distance,
    stage 3): a key session of a template marked long (`long_ids`) of the bike, the long
    ride's day, of the run, the long run's day, where the bike or the run is planned,
    the athlete names that day and it is one of the week's planned days. Every other
    session wishes none."""
    planned = {WEEKDAYS[day.weekday()]: day for day in week.days[: context.planned_days]}
    wished: dict[str, Weekday | None] = {
        "bike": preferences.long_ride_day if "bike" in sports else None,
        "run": preferences.long_run_day if "run" in sports else None,
    }
    found: dict[int, date] = {}
    for index, session in enumerate(ordered):
        if not session.key or session.template_id not in long_ids:
            continue
        weekday = wished.get(session.sport)
        if weekday is not None and weekday in planned:
            found[index] = planned[weekday]
    return found


def place_keys(
    keys: Sequence[PlannedSession],
    *,
    week: Week,
    phase: PhaseName,
    context: WeekContext,
    preferences: Preferences,
    sports: Sequence[Sport] = ("bike",),
    brick_days: Collection[Weekday] = (),
    kept: Sequence[PlannedSession] = (),
    baseline: Collection[Finding] = frozenset(),
    latest_first: bool = False,
    long_ids: Collection[str] = frozenset(),
    closed_days: Collection[date] = frozenset(),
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
    each to the earliest place that stands, days from Monday (from Sunday with
    `latest_first`) and a day's windows by start; when a session finds no
    place, the one before it tries its next. The first complete placement is the answer.

    The rest day, the long ride's day and the long run's day are wishes (spec
    3.4), kept by passes (`_passes`) by the sports the week is planned for
    (`sports`, the bike alone by default), and so are the weekdays of the
    week's bricks that have a window (`brick_days`, none by default): the
    first pass that places every session is the answer. A brick's legs are
    not among the sessions judged here; the caller leaves out a brick whose
    day took a key session.

    `kept` are the week's kept sessions, none by default (step 14 of stage 3):
    they are in every week judged, a window one of them takes is no place
    (`free_windows`), a day that holds a kept leg of a brick is no place for
    any session (`kept_brick_days`), a day's kept sessions count for its most and
    its sports (`_Search.room_beside_kept`), and a placement stands when the
    validator finds none of `JUDGED` beyond `baseline`, what the week of the
    kept sessions alone breaks, by invariant, case and where (a ruling approved
    with the plan, R5). With none, the search is exactly as before. The week
    builder hands a try's double days in with the kept sessions, and judges them
    beside `baseline`, not in it (double-threshold days of stage 3).

    On a phase whose file has a `double_days` block, no key session goes to a day
    that holds a key session, placed or kept (R4 of double-threshold days).

    `latest_first` (step 16 of stage 3, part 2; the athlete's pick 2), False by
    default, tries each pass's days from the last to the first, a day's windows
    still by start: the week builder asks it for a test week, whose test goes as
    late in the week as the rules allow. Nothing else of the search changes, and
    with False it is exactly as before.

    `long_ids` are the ids of the key templates marked `long` (long distance, stage
    3), none by default. A key session of one wishes its sport's long day
    (`_long_days`): when one does, a pass runs before the others in which it may go
    only to that day and every other session only to the days of the first pass
    (`_passes`). When that pass places nothing, the passes run as they do for any
    key session. Every placement is judged as any other.

    `closed_days` are days that take no key session whatever their windows (step B4),
    none by default: no place of any pass is on one, as on a day that holds a kept leg
    of a brick. The week builder closes the day of the benchmark ride it placed, which
    is that day's only session, and the day before it, which holds no key session (the
    athlete's approval of 2026-12-30, pick 2, and the checker's rulings B and C). A
    session pinned to a closed day has no place in its pass, and the passes after it
    run. With none, the search is exactly as before.
    """
    ordered = sorted(keys, key=lambda one: -one.load)
    spacing = context.methodology.phase(phase).constraint(MinHoursBetweenKeySessions)
    hours = spacing.value if spacing is not None else None
    free = replace(context, windows=free_windows(context.windows, kept)) if kept else context
    closed = kept_brick_days(kept)
    if closed_days:
        closed = closed | frozenset(closed_days)
    passes = _passes(week, context, preferences, sports, brick_days)
    tries: list[tuple[list[date], dict[int, date]]] = [(days, {}) for days in passes]
    pinned = _long_days(ordered, week, context, preferences, sports, long_ids) if long_ids else {}
    if pinned:
        # The long days' pass: the first pass's days and the long days, in the week's order.
        wished = set(pinned.values())
        first = [day for day in week.days if day in wished or day in passes[0]]
        tries.insert(0, (first, pinned))
    for days, pins in tries:
        ordered_days = list(reversed(days)) if latest_first else days
        places = [one for one in _places(ordered_days, free) if one.day not in closed]
        if _too_close_to_space(ordered, places, hours):
            continue
        search = _Search(
            ordered,
            places,
            week=week,
            phase=phase,
            context=context,
            kept=kept,
            baseline=baseline,
            pinned=pins,
        )
        if search.run():
            return tuple(sorted(search.placed, key=lambda one: (one.day, _seconds(one.start))))
    return None
