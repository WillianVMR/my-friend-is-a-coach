"""Planned sessions paired with the activities that carried them out (spec 13.1).

Pure: no database and no clock. The read (`app.adaptation.reads`) hands in the
standing sessions and the activities that count, of bike, run and swim, and
`today`; what is answered follows from them alone, whatever their order.

A match is worked out when read and stored nowhere (step 1 of stage 4): a
stored one would go stale with every edit of a week, every choice about
copies, every load worked out again, and at midnight.

The rules, as built. Those called a ruling are the checker's of step 1 of
stage 4, approved by the athlete with the plan on 2026-12-15.

1. Within one sport and one day, every (session, activity) pair is ordered by
   how far apart their starts are, nearest first, and a pair is taken when
   both are still free. Ties go to the earlier session start, then the earlier
   activity start, then the session id, then the activity id (a ruling).
2. Then an adjacent day, for a session still unpaired whose own day is over
   (`today` is later than its day) and held no activity of its sport at all: it
   names the one activity of its sport on the
   day before or the day after that the same-day pass of that day left
   unpaired, nearest in time (date and start together), a tie to the earlier.
   An activity named by several sessions goes to the nearest, a tie to the
   earlier session, then the session id; a session that loses takes nothing
   (a ruling). A session of today or of a day still to come names nothing, so
   it contests no activity either: a ride the day before is not yet its own
   done early, and stays free for another session or unplanned (a ruling of
   the checker, found in the review).

   What an activity is answered depends on nothing farther than two days from
   its day. What a session is answered can depend on a day three away: a
   session on Wednesday may name Tuesday's activity, and so win it from
   Monday's session, only because Thursday holds nothing nearer for it. So
   `REACH_DAYS` is three, not two (found when the rule was written as code).
   Whether a session may look depends on its own day and `today` alone, so
   the gate takes claimants away and reaches no farther.
3. A pair's class: below `LOW` on either ratio is partial, even when the other
   is above `HIGH`; otherwise above `HIGH` on either is exceeded; otherwise done
   as planned. Both ends are within (rulings). The load ratio is left out when
   the activity brings no load or the planned load is 0.
4. A session with no pair is missed once `today` is later than the day after
   its day; before that it has no class.
5. An activity with no pair is unplanned on a day of a generated week (a
   ruling); otherwise it has no class.
"""

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal

# Within 80 to 120% of planned (spec 13.1), both ends included. The tolerances
# live here and nowhere else.
LOW = 0.80
HIGH = 1.20

# How many days from a day can change what is answered for it (rule 2): a read
# of a period reads this many days more on each side.
REACH_DAYS = 3

MatchClass = Literal["done_as_planned", "partial", "exceeded", "missed", "unplanned"]


@dataclass(frozen=True)
class Planned:
    """A standing planned session, as matching needs it."""

    id: uuid.UUID
    # bike, run or swim.
    sport: str
    # Its day and start on the athlete's own clock.
    day: date
    start: time
    seconds: int
    load: float
    key: bool


@dataclass(frozen=True)
class Done:
    """An activity that counts, as matching needs it."""

    id: uuid.UUID
    # bike, run or swim.
    sport: str
    # Its day and start on the athlete's own clock.
    day: date
    start: time
    # Its moving time; the time from start to finish where the device gave
    # none (`app.athlete.week.duration`); None when it has neither.
    seconds: int | None
    # The load it brings (`app.athlete.load.load_brought`), or None.
    load: float | None


@dataclass(frozen=True)
class Pair:
    planned_id: uuid.UUID
    done_id: uuid.UUID
    # The activity's seconds over the session's; None when the activity has no time.
    time_ratio: float | None
    # The load it brings over the planned load; None when it is judged without
    # load: the activity brings none, or the planned load is 0.
    load_ratio: float | None
    # Whether the activity is on the day before or after the session's.
    adjacent: bool
    # None only when there is no ratio at all to judge by.
    kind: MatchClass | None


@dataclass(frozen=True)
class SessionMatch:
    planned: Planned
    pair: Pair | None
    # The pair's class; `missed` for a session with no pair once the day after
    # its own has passed; None otherwise.
    kind: MatchClass | None


@dataclass(frozen=True)
class ActivityMatch:
    done: Done
    pair: Pair | None
    # An activity with no pair on a day of a generated week.
    unplanned: bool


@dataclass(frozen=True)
class Matching:
    # Every session given, by day, start and id.
    sessions: tuple[SessionMatch, ...]
    # Every activity given, by day, start and id.
    activities: tuple[ActivityMatch, ...]

    def within(self, first_day: date, last_day: date) -> Matching:
        """Only the sessions and activities from `first_day` to `last_day`, both included."""
        return Matching(
            sessions=tuple(
                one for one in self.sessions if first_day <= one.planned.day <= last_day
            ),
            activities=tuple(
                one for one in self.activities if first_day <= one.done.day <= last_day
            ),
        )


def match(
    planned: Iterable[Planned],
    done: Iterable[Done],
    *,
    today: date,
    generated_days: Collection[date],
) -> Matching:
    """Each session paired with the activity that carried it out, or none, and each class.

    Raises ValueError for a session of 0 seconds or fewer, which no standing
    session is, and for an id given twice.
    """
    sessions = sorted(planned, key=lambda one: (one.day, one.start, one.id))
    activities = sorted(done, key=lambda one: (one.day, one.start, one.id))
    if any(one.seconds <= 0 for one in sessions):
        raise ValueError("A planned session has no planned time")
    if len({one.id for one in sessions}) != len(sessions):
        raise ValueError("A planned session is given twice")
    if len({one.id for one in activities}) != len(activities):
        raise ValueError("An activity is given twice")

    paired: dict[uuid.UUID, tuple[Done, bool]] = {}
    taken: set[uuid.UUID] = set()
    _same_day(sessions, activities, paired, taken)
    _adjacent_day(sessions, activities, paired, taken, today=today)

    pairs = {
        one.id: _pair(one, paired[one.id][0], adjacent=paired[one.id][1])
        for one in sessions
        if one.id in paired
    }
    by_activity = {pair.done_id: pair for pair in pairs.values()}
    generated = set(generated_days)
    return Matching(
        sessions=tuple(
            SessionMatch(
                planned=one,
                pair=pairs.get(one.id),
                kind=(
                    pairs[one.id].kind
                    if one.id in pairs
                    else "missed"
                    if today > one.day + timedelta(days=1)
                    else None
                ),
            )
            for one in sessions
        ),
        activities=tuple(
            ActivityMatch(
                done=one,
                pair=by_activity.get(one.id),
                unplanned=one.id not in by_activity and one.day in generated,
            )
            for one in activities
        ),
    )


def judge(time_ratio: float | None, load_ratio: float | None) -> MatchClass | None:
    """The class of a pair from its ratios; None when it has neither."""
    ratios = [one for one in (time_ratio, load_ratio) if one is not None]
    if not ratios:
        return None
    if any(one < LOW for one in ratios):
        return "partial"
    if any(one > HIGH for one in ratios):
        return "exceeded"
    return "done_as_planned"


def _pair(planned: Planned, done: Done, *, adjacent: bool) -> Pair:
    time_ratio = None if done.seconds is None else done.seconds / planned.seconds
    load_ratio = None if done.load is None or planned.load == 0 else done.load / planned.load
    return Pair(
        planned_id=planned.id,
        done_id=done.id,
        time_ratio=time_ratio,
        load_ratio=load_ratio,
        adjacent=adjacent,
        kind=judge(time_ratio, load_ratio),
    )


def _seconds_of_day(moment: time) -> float:
    return moment.hour * 3600 + moment.minute * 60 + moment.second + moment.microsecond / 1e6


def _at(day: date, start: time) -> datetime:
    return datetime.combine(day, start)


def _same_day(
    sessions: Sequence[Planned],
    activities: Sequence[Done],
    paired: dict[uuid.UUID, tuple[Done, bool]],
    taken: set[uuid.UUID],
) -> None:
    """Rule 1: within one sport and one day, the closest starts first."""
    done_on: dict[tuple[str, date], list[Done]] = defaultdict(list)
    for one in activities:
        done_on[(one.sport, one.day)].append(one)
    candidates = sorted(
        (
            (session, activity)
            for session in sessions
            for activity in done_on[(session.sport, session.day)]
        ),
        key=lambda pair: (
            abs(_seconds_of_day(pair[0].start) - _seconds_of_day(pair[1].start)),
            pair[0].start,
            pair[1].start,
            pair[0].id,
            pair[1].id,
        ),
    )
    for session, activity in candidates:
        if session.id not in paired and activity.id not in taken:
            paired[session.id] = (activity, False)
            taken.add(activity.id)


def _adjacent_day(
    sessions: Sequence[Planned],
    activities: Sequence[Done],
    paired: dict[uuid.UUID, tuple[Done, bool]],
    taken: set[uuid.UUID],
    *,
    today: date,
) -> None:
    """Rule 2: a session whose day is over and held no activity of its sport looks at the
    days beside it."""
    held = {(one.sport, one.day) for one in activities}
    free: dict[tuple[str, date], list[Done]] = defaultdict(list)
    for one in activities:
        if one.id not in taken:
            free[(one.sport, one.day)].append(one)
    # What each session looking at an adjacent day names: one activity.
    named: dict[uuid.UUID, list[tuple[tuple[timedelta, datetime, uuid.UUID], Planned]]] = (
        defaultdict(list)
    )
    chosen: dict[uuid.UUID, Done] = {}
    for session in sessions:
        # Only once its own day is over.
        if session.day >= today or session.id in paired or (session.sport, session.day) in held:
            continue
        near = [
            one
            for day in (session.day - timedelta(days=1), session.day + timedelta(days=1))
            for one in free[(session.sport, day)]
        ]
        if not near:
            continue
        when = _at(session.day, session.start)
        nearest = min(
            near,
            key=lambda one: (abs(_at(one.day, one.start) - when), _at(one.day, one.start), one.id),
        )
        chosen[nearest.id] = nearest
        named[nearest.id].append(
            ((abs(_at(nearest.day, nearest.start) - when), when, session.id), session)
        )
    for activity_id, sessions_naming in named.items():
        _, winner = min(sessions_naming, key=lambda one: one[0])
        paired[winner.id] = (chosen[activity_id], True)
        taken.add(activity_id)
