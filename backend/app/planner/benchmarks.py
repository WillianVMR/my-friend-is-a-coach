"""What the plan makes of a benchmark series (spec 10.8; step B4, part 1).

While a benchmark series runs, a recovery week holds the benchmark ride by itself, in
place of that much easy riding (the athlete's approval of 2026-12-30, with four picks:
every recovery week; the latest day that fits, with no key session the day before; a
week with no day for it is built without it, and one fixed sentence says so; the easy
rides' least is not applied to it). Every rule of that is here, and the week builder,
the plan and whatever reads a made week ask it; none of them writes one again:

- in which weeks the ride is wished (`wished`);
- which days of a week it is tried on, latest first, and when it starts (`days_tried`);
- the ride itself, made as the one the athlete adds by hand (`ride_of`);
- whether a week holds it rightly (`held`);
- whether a week that wished it was built without it, and the one sentence that says
  so (`left_out`, `LEFT_OUT`);
- why a session is in its week, in a sentence: the ride's own for the ride, its
  reason's for any other session (`session_reason_sentence`, `REASON`).

The week builder places the ride and builds the week around it
(`app.planner.week.weeks_by_count`, the benchmark's try). It is not a key session and
is never its sport's long session; it is known by its template's id alone
(`app.methodology.benchmark_rides.is_benchmark`), so no session carries a mark.

Pure: no table, no clock. Nothing here reads the series: whoever fills
`PlanInputs.benchmark` read it.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import date, time, timedelta
from typing import Protocol

from app.athlete.availability import WEEKDAYS, Weekday, Window, length_seconds
from app.athlete.week import Week
from app.methodology.benchmark_rides import Benchmark, is_benchmark
from app.methodology.schema import PhaseName, Sport
from app.planner import focus
from app.planner.events import after_an_a_event
from app.planner.model import (
    EventDay,
    MarkerGoalRead,
    PlannedSession,
    Reason,
    Snapshot,
    reason_sentence,
)
from app.planner.outline import WeekKind
from app.planner.sessions import benchmark_session

# A benchmark as a week or a plan is asked for it (`WeekInputs.benchmark`,
# `PlanInputs.benchmark`): the ride and the FTP of its series, in whole watts.
Asked = tuple[Benchmark, int]

# The sport of the ride: the cross-checks of the benchmarks' file allow no other.
_BIKE: Sport = "bike"


def hold_benchmark(benchmark: object, sports: Collection[Sport]) -> None:
    """Refuse, with a ValueError, a benchmark a week or a plan cannot be asked for
    (`WeekInputs.benchmark`, `PlanInputs.benchmark`): held as an editing's is
    (`app.editing.commands.Editing.benchmark`), a shipped benchmark, since a session is
    known as one by its id alone, and an FTP that is a whole number of watts above zero;
    and only with the bike, the ride's sport, among `sports`. None is no benchmark."""
    if benchmark is None:
        return
    if not isinstance(benchmark, tuple) or len(benchmark) != 2:
        raise ValueError("a benchmark asked is a ride and the FTP of its series")
    ride, ftp = benchmark
    if not isinstance(ride, Benchmark) or not is_benchmark(ride.id):
        raise ValueError("a benchmark asked is a shipped one")
    # True is an int to Python, and never a number of watts.
    if not isinstance(ftp, int) or isinstance(ftp, bool) or ftp <= 0:
        raise ValueError("a benchmark's FTP is a whole number of watts above zero")
    if _BIKE not in sports:
        raise ValueError("a benchmark is asked only with the bike among the sports planned")


def wished(
    benchmark: Asked | None,
    *,
    kind: WeekKind,
    phase: PhaseName,
    week: Week,
    sports: Collection[Sport],
    events: Collection[EventDay],
    goal: MarkerGoalRead | None,
) -> Asked | None:
    """The benchmark a week is asked for (`WeekInputs.benchmark`): `benchmark` as given in
    a week that wishes the ride, None in any other. The plan, and whatever reads a plan
    made, ask it; which of the week's days are then tried is `days_tried`, inside the
    builder.

    A week wishes the ride when a series runs (`benchmark` is not None) and all of
    these hold (the athlete's approval of 2026-12-30, pick 1 and the weeks it is never
    planned in):

    - it is a recovery week by the outline's own kind, and not a week of the taper
      phase: the outline calls a week of that phase `taper` only on a file whose taper
      is a taper progression, and on a file whose taper keeps the step cycle a week of
      it is `build` or `recovery` by the cycle, so the phase is asked too;
    - the bike is among the plan's `sports`;
    - no event of `events`, of any priority, is on one of the week's seven days;
    - it does not come after an A event (`after_an_a_event`);
    - it is not the test week of the plan's marker goal `goal` (`focus.holds_test`),
      whether or not the test is asked in it (beside an A event a test week may ask
      none).
    """
    if benchmark is None or kind != "recovery" or phase == "taper":
        return None
    if _BIKE not in sports:
        return None
    if any(one.day in week.days for one in events) or after_an_a_event(events, week):
        return None
    if goal is not None and focus.holds_test(goal, week):
        return None
    return benchmark


def ride_of(benchmark: Asked, snapshot: Snapshot, *, day: date, start: time) -> PlannedSession:
    """The benchmark ride on a day and at a start, as the athlete adds it by hand
    (`app.editing.commands`): `benchmark_session` on the week's thresholds `snapshot`
    with the FTP of its series in place of the week's. The one place the planner makes
    it."""
    ride, ftp = benchmark
    return benchmark_session(ride, replace(snapshot, ftp=float(ftp)), day=day, start=start)


def _allows(window: Window, sport: Sport) -> bool:
    return window.sports is None or sport in window.sports


def eve_of(day: date) -> date:
    """The day before `day`: the ride's eve, which holds no key session."""
    return day - timedelta(days=1)


def days_tried(
    seconds: int,
    *,
    week: Week,
    planned_days: int,
    rest_day: Weekday | None,
    windows: Mapping[date, Sequence[Window]],
    kept_days: Collection[date],
    brick_days: Collection[date],
    event_days: Collection[date],
    light_days: Collection[date],
    key_days: Collection[date] = (),
) -> tuple[tuple[date, time], ...]:
    """The days of the week the ride is tried on, the latest first, each with the start it
    would have there (the athlete's pick 2).

    `seconds` is how long the ride lasts. A day is tried when it is among the week's
    first `planned_days` days, is not the rest day, holds no kept session (`kept_days`)
    and no brick asked in the week (`brick_days`), is neither an event's day
    (`event_days`) nor a lighter day before a B event (`light_days`), both as
    `app.planner.events` says them of the week's events, and has, among `windows`, a
    window that takes the bike and is at least as long as the ride. The ride starts
    when that window starts; of two such windows of a day, the earlier (a ruling of
    step B4: the builder starts every session at its window's start, and the ride is
    its day's only session, so the day's first window that holds it is as good as any).

    `key_days` are the days already known to hold a key session before anything is
    placed: the kept key sessions' and those of the week before. A day whose eve is one
    of them is not tried, since no week with the ride there is held rightly (`held`): a
    ruling of step B4 that changes no answer and spares the whole try.
    """
    found: list[tuple[date, time]] = []
    for day in reversed(week.days[:planned_days]):
        if WEEKDAYS[day.weekday()] == rest_day:
            continue
        if day in kept_days or day in brick_days or day in event_days or day in light_days:
            continue
        if eve_of(day) in key_days:
            continue
        starts = [
            one.start
            for one in windows.get(day, ())
            if _allows(one, _BIKE) and length_seconds(one) >= seconds
        ]
        if starts:
            found.append((day, min(starts)))
    return tuple(found)


class _Placed(Protocol):
    """What `held` and `left_out` read of a session, as a planned session has it."""

    @property
    def day(self) -> date: ...

    @property
    def template_id(self) -> str | None: ...

    @property
    def key(self) -> bool: ...


def rides[T: _Placed](sessions: Iterable[T]) -> tuple[T, ...]:
    """The benchmark rides among `sessions`: those whose template is a shipped
    benchmark's (`is_benchmark`)."""
    return tuple(one for one in sessions if is_benchmark(one.template_id))


def held(sessions: Iterable[_Placed], before: Iterable[_Placed] = ()) -> bool:
    """Whether a week holds the benchmark ride rightly: exactly one of its `sessions` is
    the ride, and no key session stands on the ride's day or on the day before it (the
    athlete's pick 2; "on its day" is a ruling of the checker's). `before` are the
    sessions of the week before, read for a ride on the week's first day: a key session
    on its last day is one on the day before. The caller gives the sessions that
    stand."""
    sessions = tuple(sessions)
    found = rides(sessions)
    if len(found) != 1:
        return False
    day = found[0].day
    apart = (day, eve_of(day))
    return not any(one.key and one.day in apart for one in (*sessions, *before))


# The fixed sentence of a recovery week that wished the benchmark ride and was built
# without it (`left_out`; the athlete's pick 3): it holds no number and nothing of the
# athlete's, and ends with its full stop, as the double days' `LEFT_OUT` does.
LEFT_OUT = "This recovery week has no room for the benchmark ride, so it is planned without it."


def left_out(benchmark: Asked | None, sessions: Iterable[_Placed]) -> bool:
    """Whether a week that wished the ride does not hold it: `benchmark` is what the week
    was asked for, as `wished` answers it (None for a week that wished none, which left
    nothing out), and `sessions` are the week's that stand. Its sentence is `LEFT_OUT`."""
    return benchmark is not None and not rides(sessions)


# The fixed sentence of why a benchmark ride is in its week (follow-up to step B4): its
# own, in place of the easy rides' ("Easy riding that brings the week to its load."),
# which says nothing of what the ride is for. It holds no number and nothing of the
# athlete's, and ends with its full stop, as the sentences of `app.planner.model.REASONS`
# do. The wording is the athlete's acceptance of 2026-12-30.
REASON = "The benchmark ride of your series: the same watts each time."


def session_reason_sentence(template_id: str | None, reason: Reason, sport: Sport) -> str:
    """The fixed sentence of why a session is in its week, as every answer says it: `REASON`
    for a session whose template is a shipped benchmark's (`is_benchmark`), whatever its
    reason; for every other session, one with no template included, its reason's sentence
    said of its sport (`app.planner.model.reason_sentence`), exactly as before.

    Only the sentence is chosen here, when a session is read. The ride's reason stays
    `fill`, in the planner's value, in the table and in an answer's `case`: nothing stored
    changes, so a ride planned before says the sentence at once (the athlete's acceptance
    of 2026-12-30, follow-up to step B4). This is the one place that decides it: whatever
    says a session's reason asks here and never `reason_sentence` itself.
    """
    if is_benchmark(template_id):
        return REASON
    return reason_sentence(reason, sport)
