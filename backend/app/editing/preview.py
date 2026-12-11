"""The preview of a change to a generated week, as pure functions (spec 12.2, step 11 of stage 3).

`side` works out what one side of a change adds up to and which rules it breaks,
from the sessions that stand alone (`status` is `planned`); `preview` holds the
week before the change and after it, and says which violations of the after
side are new; `token` ties an apply to the preview the athlete saw. No table,
no clock, no client: the same inputs give an equal answer.

No rule is written again here: the violations are `validate_week`'s, the shares
of time in the zones `shares_against`'s, a step's zone `time_in_zones`'s and a
day's step of fitness and fatigue `averaged`'s. The sums are the arithmetic of
`GET /plan/weeks` (`planned_week` and `_sport_share` in `app/api/plan.py`) and
the zones that of the Calendar (`_planned` in `app/api/calendar.py`), done on
held sessions in place of stored rows.
"""

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import get_args
from uuid import UUID

from app.athlete.fitness import FATIGUE_DAYS, FITNESS_DAYS, averaged
from app.athlete.week import Week, week_of
from app.editing.commands import Held
from app.editing.stored import held_to_json, where_to_json
from app.methodology.schema import PHASE_NAMES, PhaseName, Sport
from app.planner.model import PlannedSession, PlannedWeek
from app.planner.shares import ZoneAgainst, shares_against
from app.planner.zones import ZONES, TimeInZones, time_in_zones
from app.validation.violation import Violation, Where
from app.validation.week import WeekContext, validate_week

# The order sports are listed in everywhere (`app.athlete.profile`).
_SPORT_ORDER: tuple[Sport, ...] = get_args(Sport)


@dataclass(frozen=True)
class Checked:
    """What a week is judged against: the validator's context (the plan's methodology,
    each day's windows, the limits, the fitness of the day before the week, the
    sessions of the week before, the planned days), the week, the name of its
    phase, the fatigue of the day before the week, a finite number from 0, and
    the sports the plan plans, in the order bike, run, swim, which a side lists
    whether or not a session of theirs stands (as `GET /plan/weeks` does)."""

    context: WeekContext
    week: Week
    phase: PhaseName
    fatigue_before: float
    sports: tuple[Sport, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.context, WeekContext):
            raise ValueError("a week is checked in a context of the validator")
        if self.week != week_of(self.week.first_day):
            raise ValueError("a week runs from a Monday to the Sunday after it")
        if self.phase not in PHASE_NAMES:
            raise ValueError("a week's phase is base, build, peak or taper")
        if (
            isinstance(self.fatigue_before, bool)
            or not isinstance(self.fatigue_before, int | float)
            or not math.isfinite(self.fatigue_before)
            or self.fatigue_before < 0
        ):
            raise ValueError("the fatigue before the week is a finite number from 0")
        if not self.sports or self.sports != tuple(
            sport for sport in _SPORT_ORDER if sport in self.sports
        ):
            raise ValueError("a plan plans one sport or more, once each, bike, run, swim in order")


@dataclass(frozen=True)
class SportSum:
    """What the sessions of one sport that stand add up to, and their share of the
    week's seconds (0.0 in a week of no seconds)."""

    sport: Sport
    seconds: int
    load: float
    share: float


@dataclass(frozen=True)
class Side:
    """One side of a preview: the week before a change, or after it.

    `sessions` are the listed ones (not deleted), a skipped one among them, in
    the order day, start, then the order given. `by_sport` holds each of the
    plan's sports, one with nothing standing at zeros. Every other figure is of
    the sessions that stand alone. `shares` is None where `shares_against` answers
    None, in a week of no planned time.
    """

    sessions: tuple[Held, ...]
    load: float
    seconds: int
    by_sport: tuple[SportSum, ...]
    zones: TimeInZones
    shares: tuple[ZoneAgainst, ...] | None
    fitness: float
    fatigue: float
    form: float
    violations: tuple[Violation, ...]


def _standing(sessions: Sequence[Held]) -> list[PlannedSession]:
    return [one.session for one in sessions if one.status == "planned"]


def _sport_sum(sport: Sport, standing: Sequence[PlannedSession], week_seconds: int) -> SportSum:
    # As `_sport_share` of `app/api/plan.py`, on held sessions in place of rows.
    own = [one for one in standing if one.sport == sport]
    seconds = sum(one.seconds for one in own)
    return SportSum(
        sport=sport,
        seconds=seconds,
        load=math.fsum(one.load for one in own),
        share=0.0 if week_seconds == 0 else seconds / week_seconds,
    )


def _zones(standing: Sequence[PlannedSession]) -> TimeInZones:
    # As `_planned` of `app/api/calendar.py`: each session's seconds in each zone,
    # summed. The Calendar reads them as stored, which is `time_in_zones` of the steps.
    each = [time_in_zones(one.steps) for one in standing]
    summed = {zone: sum(one.seconds(zone) for one in each) for zone in ZONES}
    return TimeInZones(low=summed["low"], moderate=summed["moderate"], high=summed["high"])


def side(sessions: Sequence[Held], checked: Checked) -> Side:
    """One side of a preview, from the sessions that stand alone.

    `sessions` are every held session of the week, deleted ones included, each on
    a day of `checked.week`.

    Fitness and fatigue are those of the week's Sunday, stepped from the two
    values of the day before the week (`context.fitness_before` and
    `fatigue_before`) a day at a time over the week's seven days by `averaged`,
    with that day's planned load, the `math.fsum` of the loads of its sessions
    that stand (0.0 on a day with none), and `FITNESS_DAYS` or `FATIGUE_DAYS`.
    Form is the daily series' (`daily_series` in `app/athlete/fitness.py`, spec
    8.6): fitness minus fatigue of the same day, here the Sunday. A planned
    session has no share of its load kept out of fitness (`FITNESS_SHARE` is by
    Intervals.icu's type of a recorded activity), so the whole load is stepped
    into both.

    These are a projection of what is planned from the day before the week,
    whatever of the week was already done: the training done this week is not
    read, and its days carry their planned load like the others.
    """
    week = checked.week
    listed = sorted(
        (one for one in sessions if one.status != "deleted"),
        key=lambda one: (one.session.day, one.session.start),
    )
    standing = _standing(sessions)
    seconds = sum(one.seconds for one in standing)
    zones = _zones(standing)
    shares = shares_against(
        zones, checked.context.methodology.phase(checked.phase).intensity_distribution
    )

    fitness = checked.context.fitness_before
    fatigue = checked.fatigue_before
    for day in week.days:
        load = math.fsum(one.load for one in standing if one.day == day)
        fitness = averaged(fitness, load, FITNESS_DAYS)
        fatigue = averaged(fatigue, load, FATIGUE_DAYS)

    planned = PlannedWeek(week=week, phase=checked.phase, sessions=tuple(standing))
    return Side(
        sessions=tuple(listed),
        load=math.fsum(one.load for one in standing),
        seconds=seconds,
        # Every sport the plan plans, as `GET /plan/weeks` lists them (`planned_week`).
        by_sport=tuple(_sport_sum(sport, standing, seconds) for sport in checked.sports),
        zones=zones,
        shares=shares,
        fitness=fitness,
        fatigue=fatigue,
        form=fitness - fatigue,
        violations=tuple(validate_week(planned, checked.context)),
    )


def changed(sessions: Sequence[Held], other: Sequence[Held]) -> tuple[bool, ...]:
    """For each of `sessions`, in its order, whether the change touches it, judged
    against `other`, the listed sessions of the other side of the same change.

    Both are the listed sessions of a side (`Side.sessions`). A session is changed
    when it has no id (a command of the change added it), when no session of
    `other` has its id (it is listed on one side alone: deleted by the change, as
    a session before it), or when the one of its id differs in any field of its
    stored form (`held_to_json`: day, start, title, origin, lock, status or the
    session itself). So called with the before side first, it marks the sessions
    the change moves, alters or takes away; with the after side first, those it
    adds or alters.

    It marks and judges nothing else: whether a change breaks a rule is the
    violations', and the impact panel shows these marks as they are answered (a
    ruling approved with the plan of step 12 of stage 3).
    """
    by_id = {one.id: held_to_json(one) for one in other if one.id is not None}
    return tuple(one.id is None or by_id.get(one.id) != held_to_json(one) for one in sessions)


def _same(one: Violation) -> tuple[str, str, Where]:
    # A violation is the same on both sides by its invariant, case and place,
    # never by what it measured.
    return (one.invariant, one.case, one.where)


@dataclass(frozen=True)
class Preview:
    """The week before a change and after it, and for each violation of the after side,
    in its order, whether it is new: not among the before side's by invariant, case
    and where."""

    before: Side
    after: Side
    new: tuple[bool, ...]

    def __post_init__(self) -> None:
        if len(self.new) != len(self.after.violations):
            raise ValueError("a preview says of every violation after whether it is new")


def preview(before: Sequence[Held], after: Sequence[Held], checked: Checked) -> Preview:
    """The two sides of a change, judged against the same `checked`."""
    first = side(before, checked)
    second = side(after, checked)
    known = {_same(one) for one in first.violations}
    return Preview(
        before=first,
        after=second,
        new=tuple(_same(one) not in known for one in second.violations),
    )


def token(
    plan: UUID,
    last_change: UUID | None,
    after: Sequence[Held],
    violations: Sequence[Violation],
) -> str:
    """The SHA-256, in 64 lowercase hex characters, of what an apply must still find.

    The text hashed is JSON in UTF-8 with its keys sorted, no spare whitespace and
    characters outside ASCII written as they are, as `sent_hash` writes an event
    (`app/publishing/events.py`), of an object of four keys:

    - `plan`: the plan's id; `last_change`: the id of its newest change, or null;
    - `sessions`: every session of `after` in the order given, deleted ones
      included, each as `app.editing.stored.held_to_json` writes it (the form
      a change stores): `id` (null for one added), `day`, `start`, `title`,
      `origin`, `locked`, `status`, and `session`, its stored form (`sport`,
      `environment`, `template_id`, `level`, `key`, `reason`, `category`,
      `steps` by `steps_to_json`, `load`, `snapshot` by `snapshot_to_json`,
      `brick`);
    - `violations`: each in the order given, `invariant`, `case` and `where`
      (`week`, `day`, `start`, `step`, as `where_to_json` writes it).

    No number a violation measured, no fitness and no sum goes into it, so a token
    holds while only the training done moves.
    """
    text = json.dumps(
        {
            "plan": str(plan),
            "last_change": None if last_change is None else str(last_change),
            "sessions": [held_to_json(one) for one in after],
            "violations": [
                {"invariant": one.invariant, "case": one.case, "where": where_to_json(one.where)}
                for one in violations
            ],
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def reading_of(held: Sequence[Held]) -> str:
    """The SHA-256, in 64 lowercase hex characters, of the week's sessions as a draft of the
    coach read them (step C4 of the coach): what `use_written` must still find.

    Over every session of `held` that is listed (not deleted), planned and skipped alike,
    in the store's order (day, start, then id; one with no id, a week built in memory,
    after those of its day and start that have one), each as `held_to_json` writes it,
    the form the preview's token hashes: its id, day, start, title, origin, lock, status
    and the session itself (sport, environment, steps, load, snapshot and the rest). The
    text is JSON written as `token` writes it. A session moved, resized, skipped, locked
    or set on other thresholds since changes it; a deleted one is not read.
    """
    listed = sorted(
        (one for one in held if one.status != "deleted"),
        key=lambda one: (
            one.session.day,
            one.session.start,
            one.id is None,
            "" if one.id is None else str(one.id),
        ),
    )
    text = json.dumps(
        [held_to_json(one) for one in listed],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
