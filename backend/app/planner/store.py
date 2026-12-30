"""The plan stored: what Generate reads from the tables, makes, stores and reads back (step 11).

The rules of what is read are pure functions elsewhere (`app.planner.reads`,
`app.planner.ready`) and the plan is made by `make_plan`; this module reads
their inputs from the tables, stores what is made and reads it back, and
writes none of their rules again.

The athlete decided on 2026-12-04 the points said to be decided here; a point
marked "a ruling" is the planner's of step 11, not the athlete's.

Two things here are called a planned session: a row of the table
`planned_session` (`PlannedSessionRow`) and the value the planner works with
(`PlannedSession`). Names of functions and variables keep them apart: a row
is a `row`, a value a `session` or a `value`.
"""

import math
import uuid
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from dataclasses import replace as dataclass_replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.adaptation.weekly import Adaptation
from app.athlete import benchmark_series, goals
from app.athlete import thresholds as stored_thresholds
from app.athlete.availability import Weekday, overrides_from, stored_limits, stored_week
from app.athlete.fitness import ALL_SPORTS
from app.athlete.inputs import Refused, lock_athlete
from app.athlete.markers import MARKERS, Marker
from app.athlete.methodology import standing, stored_choice
from app.athlete.preferences import Preferences, stored_preferences
from app.athlete.profile import sports_of
from app.athlete.split import names_exactly
from app.athlete.thresholds import today_of
from app.athlete.week import DAYS_IN_A_WEEK, Week, week_of
from app.db.models import (
    AdaptationReport,
    Athlete,
    DailyLoad,
    Goal,
    Plan,
    PlanChange,
    PlannedSessionDrift,
    PlanPhase,
    PlanWeek,
    SyncState,
)
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.stored import StoredViolation, violation_from_json, violation_to_json
from app.methodology import benchmark_rides
from app.methodology.benchmark_rides import LoadedBenchmarks
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import (
    NAMED_FORMATS,
    Category,
    Environment,
    NamedFormat,
    PhaseName,
    Sport,
)
from app.methodology.threshold_tests import LoadedThresholdTests, ThresholdTest
from app.planner import benchmarks as benchmark_rules
from app.planner import focus
from app.planner.brief import SENTENCES as BRIEF_SENTENCES
from app.planner.brief import BriefCase, WeekBrief
from app.planner.doubles import double_days
from app.planner.events import closed_days
from app.planner.model import (
    EventDay,
    EventPriority,
    MarkerGoalRead,
    PlannedSession,
    Reason,
    Snapshot,
    Written,
)
from app.planner.outline import WeekKind, cycle_week
from app.planner.plan import (
    Before,
    BriefBy,
    BriefRefusal,
    Event,
    MadePlan,
    PlanInputs,
    empty_phase,
    make_plan,
    refusal_text,
    title_of,
)
from app.planner.reads import (
    asked_week,
    cycle_weeks,
    events_span,
    fatigue_carried,
    fatigue_of,
    fitness_carried,
    fitness_of,
    loads_done,
    next_week,
    reads_run_lthr,
    reference_load,
    week_windows,
)
from app.planner.ready import MISSING, MissingCase, missing
from app.planner.stored import (
    adaptation_keys,
    benchmark_left_out,
    doubles_left_out,
    marker_planned,
    parameters,
    same_inputs,
    snapshot_from_json,
    snapshot_to_json,
    steps_from_json,
    steps_to_json,
    test_left_out,
    zones_from_json,
    zones_to_json,
)
from app.planner.week import BIKE, RUN, SWIM, Refusal
from app.planner.zones import TimeInZones, time_in_zones

# The fixed sentence of a Generate refused because its week is already planned.
ALREADY_PLANNED = "That week is already planned. Generating it again replaces it."

# The fixed sentence of a Generate refused because it names a week Generate does not make now.
NOT_THE_WEEK = "Generate does not make that week now."

# The fixed sentence of a Generate refused because the report it was sent is not this
# athlete's newest report of its week, or not of the week before the week made (ruling 4
# of the checker, step 7 of stage 4).
NOT_THE_REPORT = (
    "That report is not the newest for the week Generate makes. Look at it again first."
)

# The fixed sentence of a Generate refused because its week is planned and has begun.
ALREADY_BEGUN = "That week has begun. It is not generated again."

# The fixed sentence of a Generate refused because its week holds a session locked by hand
# (spec 12.1; step 11 of stage 3). Since step 14 of stage 3 it names the way that keeps
# what is locked, "Make again" (`RegenerateWeek`; R8, a ruling approved with the plan).
HOLDS_LOCKED = (
    "That week holds a locked session. Make it again around what is locked, or unlock it first."
)

# The priority of the event the outline counts back from (spec 3.2, 10.2).
A_EVENT = "A"


class BriefRefused(Exception):
    """A Generate whose brief cannot be (the week brief, stage 3): the case `brief.check`
    found first and its fixed sentence (`app.planner.brief.SENTENCES`). Raised beside
    `Refused`, having stored nothing."""

    def __init__(self, case: BriefCase) -> None:
        self.case = case
        self.sentence = BRIEF_SENTENCES[case]
        super().__init__(self.sentence)


# --- the plans stored ---------------------------------------------------------------------


def newest_plan(session: Session, athlete_id: uuid.UUID) -> Plan | None:
    """The athlete's newest plan: the latest `made_at`, then the greater id; or None."""
    return session.scalars(
        select(Plan)
        .where(Plan.athlete_id == athlete_id)
        .order_by(Plan.made_at.desc(), Plan.id.desc())
        .limit(1)
    ).first()


def newest_plan_of_week(session: Session, athlete_id: uuid.UUID, monday: date) -> Plan | None:
    """The newest plan that generated the week from `monday`, or None.

    A week belongs to the newest plan that generated it (decided).
    """
    return session.scalars(
        select(Plan)
        .where(Plan.athlete_id == athlete_id, Plan.week_start == monday)
        .order_by(Plan.made_at.desc(), Plan.id.desc())
        .limit(1)
    ).first()


def plans_of_week(session: Session, athlete_id: uuid.UUID, monday: date) -> list[Plan]:
    """Every plan that generated the week from `monday`, newest first, in the order of
    `newest_plan_of_week`: the latest `made_at`, then the greater id. The first, when
    there is one, is the plan the week belongs to (step 13 of stage 3)."""
    return list(
        session.scalars(
            select(Plan)
            .where(Plan.athlete_id == athlete_id, Plan.week_start == monday)
            .order_by(Plan.made_at.desc(), Plan.id.desc())
        )
    )


def planned_mondays(session: Session, athlete_id: uuid.UUID) -> list[date]:
    """The Mondays of the weeks that have been generated, oldest first, each once."""
    return list(
        session.scalars(
            select(Plan.week_start)
            .where(Plan.athlete_id == athlete_id)
            .distinct()
            .order_by(Plan.week_start)
        )
    )


def sessions_to_publish(
    session: Session, athlete_id: uuid.UUID
) -> list[tuple[PlannedSessionRow, bool]]:
    """The stored sessions a publish looks at (spec 14.2, R41), by day, start and id, each with
    whether its plan is the newest plan of its week.

    Every session of the newest plan of each week, and every published session of
    any plan: an earlier plan's session that was never published has nothing to
    send and nothing to remove. A skipped or deleted session of the newest plan
    is among them, whatever its status, so that its event can be removed (step
    11 of stage 3). The newest plan of a week is worked out from the
    plans themselves, so a week generated again with no session at all still
    leaves its earlier sessions out of the newest. Two queries, whatever the
    length of the history.
    """
    newest: dict[date, uuid.UUID] = {}
    for plan_id, monday in session.execute(
        select(Plan.id, Plan.week_start)
        .where(Plan.athlete_id == athlete_id)
        .order_by(Plan.week_start, Plan.made_at.desc(), Plan.id.desc())
    ):
        newest.setdefault(monday, plan_id)
    newest_ids = set(newest.values())
    found = session.execute(
        select(PlannedSessionRow, PlanWeek.plan_id)
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        .join(Plan, Plan.id == PlanWeek.plan_id)
        .where(
            Plan.athlete_id == athlete_id,
            or_(PlannedSessionRow.remote_event_id.is_not(None), Plan.id.in_(newest_ids)),
        )
        # Ids are UUIDv7, which follow the order the sessions were stored in.
        .order_by(PlannedSessionRow.local_date, PlannedSessionRow.start_time, PlannedSessionRow.id)
    )
    return [(row, plan_id in newest_ids) for row, plan_id in found]


@dataclass(frozen=True)
class StoredDrift:
    """What the check for outside edits found of a published session and the athlete's
    answer, as stored in `planned_session_drift` (spec 14.4, step 21 of stage 3): `kind`
    `differs` or `missing`, `fields` the codes of `app.publishing.drift.FIELDS` that
    differ, `answer` `acknowledged`, `overwrite` or None."""

    kind: str
    fields: tuple[str, ...]
    answer: str | None


@dataclass(frozen=True)
class GeneratedWeek:
    """A week as the newest plan that generated it stored it, with its edits.

    `week` is the plan's first week, the one it generated; `phase` the phase of
    the plan's outline the week is in; `rows` the week's listed sessions by day
    and start, a skipped one included (what the screens list); `edited` whether
    any of its sessions, listed or not, was changed by hand or is not planned
    (step 11 of stage 3); `warnings` the violations stored with the plan's newest
    change, in their stored order, and when the plan has no change those stored
    with the plan when it was made (a load taken as typed, 2026-12-11; `_store`),
    none otherwise (a ruling approved with the plan of step 12 of stage 3: the
    warnings are the stored ones, not judged again at each read); `outside` what
    the check for outside edits found of its sessions, by session id, read for a period in one query
    like the warnings (`drifts_of`, step 21 of stage 3).
    """

    plan: Plan
    week: PlanWeek
    phase: PlanPhase
    rows: tuple[PlannedSessionRow, ...]
    edited: bool
    warnings: tuple[StoredViolation, ...]
    outside: Mapping[uuid.UUID, StoredDrift]

    @property
    def standing(self) -> tuple[PlannedSessionRow, ...]:
        """The sessions that stand, by day and start: what the week sums, checks and projects."""
        return tuple(row for row in self.rows if row.stands)


def generated_weeks(
    session: Session, athlete_id: uuid.UUID, first_day: date, last_day: date
) -> list[GeneratedWeek]:
    """The generated weeks whose Monday is from `first_day` to `last_day`, both included,
    oldest first, each from the newest plan that generated it (decided)."""
    newest = newest_plans(session, athlete_id, first_day, last_day)
    # One query for the warnings of every week of the period, and one for what the
    # check for outside edits found of their sessions.
    plan_ids = [plan.id for plan in newest.values()]
    warnings = warnings_of(session, plan_ids)
    outside = drifts_of(session, plan_ids)
    return [
        _generated_week(session, plan, warnings.get(plan.id, ()), outside.get(plan.id, {}))
        for plan in newest.values()
    ]


def newest_plans(
    session: Session, athlete_id: uuid.UUID, first_day: date, last_day: date
) -> dict[date, Plan]:
    """The newest plan of each generated week whose Monday is from `first_day` to
    `last_day`, both included, by Monday, oldest first. One query, whatever the
    length of the period. A week belongs to the newest plan that generated it
    (decided): the latest `made_at`, then the greater id, as `newest_plan_of_week`
    reads it."""
    plans = session.scalars(
        select(Plan)
        .where(
            Plan.athlete_id == athlete_id,
            Plan.week_start >= first_day,
            Plan.week_start <= last_day,
        )
        .order_by(Plan.week_start, Plan.made_at.desc(), Plan.id.desc())
    )
    newest: dict[date, Plan] = {}
    for plan in plans:
        newest.setdefault(plan.week_start, plan)
    return newest


def warnings_of(
    session: Session, plan_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, tuple[StoredViolation, ...]]:
    """The violations stored with the newest change of each of the plans, by plan id, in
    their stored order, read back by `app.editing.stored.violation_from_json`. A plan with
    no change is named with the warnings stored with it when it was made (its copy's
    `"warnings"`, written by `_store` for a week whose load a brief asked above the
    most; decided by the athlete on 2026-12-11), and not named when it has none. Two
    queries, whatever the number of plans; the second only for plans with no change.

    The newest change is the latest `made_at`, then the greater id, as the editing store
    reads it. The query is here, not in `app.editing.store`, because that store imports
    this one: a generated week is read here, and the editing store's shapes
    (`app.editing.stored`) import nothing of either store (step 12 of stage 3).
    """
    if not plan_ids:
        return {}
    newest = session.scalars(
        select(PlanChange)
        .where(PlanChange.plan_id.in_(plan_ids))
        .ext(distinct_on(PlanChange.plan_id))
        .order_by(PlanChange.plan_id, PlanChange.made_at.desc(), PlanChange.id.desc())
    )
    found = {
        change.plan_id: tuple(violation_from_json(one) for one in change.violations)
        for change in newest
    }
    unchanged = [one for one in plan_ids if one not in found]
    if unchanged:
        made = session.execute(
            select(Plan.id, Plan.parameters["warnings"]).where(
                Plan.id.in_(unchanged), Plan.parameters.has_key("warnings")
            )
        )
        for plan_id, stored in made:
            found[plan_id] = tuple(violation_from_json(one) for one in stored)
    return found


def drifts_of(
    session: Session, plan_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, dict[uuid.UUID, StoredDrift]]:
    """What the check for outside edits found of the sessions of the plans, by plan id, then
    by session id; a plan with no such session is not named. One query, whatever the
    number of plans (step 21 of stage 3).

    The rows are read with the plans' sessions, deleted ones included: whether a
    session is listed is its reader's to ask, as it is for the sessions.
    """
    if not plan_ids:
        return {}
    found: dict[uuid.UUID, dict[uuid.UUID, StoredDrift]] = {}
    for drift, plan_id in session.execute(
        select(PlannedSessionDrift, PlanWeek.plan_id)
        .join(PlannedSessionRow, PlannedSessionRow.id == PlannedSessionDrift.planned_session_id)
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        .where(PlanWeek.plan_id.in_(plan_ids))
    ):
        found.setdefault(plan_id, {})[drift.planned_session_id] = StoredDrift(
            kind=drift.kind, fields=tuple(drift.fields), answer=drift.answer
        )
    return found


def generated_week(session: Session, plan: Plan) -> GeneratedWeek:
    """The week `plan` generated, as stored now."""
    return _generated_week(
        session,
        plan,
        warnings_of(session, [plan.id]).get(plan.id, ()),
        drifts_of(session, [plan.id]).get(plan.id, {}),
    )


def _generated_week(
    session: Session,
    plan: Plan,
    warnings: tuple[StoredViolation, ...],
    outside: Mapping[uuid.UUID, StoredDrift],
) -> GeneratedWeek:
    week = session.scalars(
        select(PlanWeek).where(PlanWeek.plan_id == plan.id, PlanWeek.week_start == plan.week_start)
    ).one()
    phase = session.scalars(
        select(PlanPhase).where(
            PlanPhase.plan_id == plan.id,
            PlanPhase.first_day <= plan.week_start,
            PlanPhase.last_day >= plan.week_start,
        )
    ).one()
    every = session.scalars(
        select(PlannedSessionRow)
        .where(PlannedSessionRow.plan_week_id == week.id)
        # Ids are UUIDv7, which follow the order the sessions were stored in.
        .order_by(PlannedSessionRow.local_date, PlannedSessionRow.start_time, PlannedSessionRow.id)
    ).all()
    return GeneratedWeek(
        plan=plan,
        week=week,
        phase=phase,
        rows=tuple(row for row in every if row.listed),
        edited=any(row.origin == "manual" or not row.stands for row in every),
        warnings=warnings,
        outside=outside,
    )


def doubles_left_out_of(
    generated: GeneratedWeek, installed: Mapping[str, LoadedMethodology]
) -> tuple[Weekday, ...]:
    """The double threshold days a generated week was wished and does not hold, in weekday
    order (double-threshold days, stage 3), for the routes to answer beside the bricks
    left out (`app.api.plan._left_out`).

    `app.planner.stored.doubles_left_out` of the plan's copy, the week's stored kind, its
    sessions that stand and its phase of the plan's own file, merged, when that file is
    installed with the same hash (`installed`, the application's methodologies). None
    for an edited week (`GeneratedWeek.edited`), as the bricks': once a session was
    changed by hand, skipped or deleted, the week is the athlete's. None either when
    the plan's file is not installed as it was, since what a double day is depends on
    the file (a ruling of piece 4b: the week is not judged against another file).
    """
    if generated.edited:
        return ()
    plan = generated.plan
    loaded = installed.get(plan.methodology_id)
    if loaded is None or loaded.sha256 != plan.methodology_hash:
        return ()
    return doubles_left_out(
        plan.parameters,
        # The table takes only the planner's names.
        cast(WeekKind, generated.week.kind),
        session_values(generated.standing),
        loaded.phase(cast(PhaseName, generated.phase.name)),
    )


def test_left_out_of(generated: GeneratedWeek, installed: Mapping[str, LoadedMethodology]) -> bool:
    """Whether a generated week is the test week of the marker goal its plan read and holds
    no standing session of the test (step 16 of stage 3, part 2), for the routes to answer
    with `focus.TEST_LEFT_OUT`.

    `app.planner.stored.test_left_out` of the plan's copy, the week's Monday, its phase
    as stored and its sessions that stand, so a test week in the last weeks before the
    plan's A event, which asked no test, left none out (step 17 of stage 3, part 2).
    False for an edited week (`GeneratedWeek.edited`) and when the
    plan's file is not installed with the same hash, as for the double days left out
    (`doubles_left_out_of`): a test skipped, deleted or replaced by hand is the
    athlete's, and a week is not judged against another file. Worked out when read and
    never stored.
    """
    if generated.edited:
        return False
    plan = generated.plan
    loaded = installed.get(plan.methodology_id)
    if loaded is None or loaded.sha256 != plan.methodology_hash:
        return False
    return test_left_out(
        plan.parameters,
        generated.week.week_start,
        # The table takes only the outline's names.
        cast(PhaseName, generated.week.phase),
        generated.standing,
    )


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_left_out_of.__test__ = False  # type: ignore[attr-defined]


def benchmark_left_out_of(generated: GeneratedWeek) -> bool:
    """Whether a generated week was asked for the benchmark ride and holds no standing one
    (step B4, part 2; the athlete's pick 3 of 2026-12-30), for the routes to answer with
    `app.planner.benchmarks.LEFT_OUT`.

    `app.planner.stored.benchmark_left_out` of the plan's copy and the week's sessions
    that stand. False for an edited week (`GeneratedWeek.edited`), as for the double days
    and the test left out (`doubles_left_out_of`, `test_left_out_of`): a ride skipped,
    deleted or replaced by hand is the athlete's. It asks no file: a ride is known by its
    id alone, whatever methodology the plan was made with and whether or not that file is
    installed as it was. Worked out when read and never stored.
    """
    if generated.edited:
        return False
    return benchmark_left_out(generated.plan.parameters, generated.standing)


def session_values(rows: Iterable[PlannedSessionRow]) -> tuple[PlannedSession, ...]:
    """The stored sessions as the planner's values, in the order given.

    Steps and snapshot are read back by `steps_from_json` and
    `snapshot_from_json`, which refuse any shape they did not write. A row with no
    template is a session the coach wrote (step C4 of the coach): its title and
    purpose are its `written`.
    """
    return tuple(
        PlannedSession(
            day=row.local_date,
            start=row.start_time,
            # The table takes only the sports, environments, reasons and
            # categories the plan knows.
            sport=cast(Sport, row.sport),
            environment=cast(Environment, row.environment),
            template_id=row.template_id,
            level=row.level,
            key=row.is_key,
            reason=cast(Reason, row.reason),
            category=cast(Category, row.category),
            steps=steps_from_json(row.steps),
            load=row.planned_load,
            snapshot=snapshot_from_json(row.snapshot),
            # A leg's place in its day's brick, so the week before's legs reach
            # the next week's checks as legs (the brick step of stage 3).
            brick=row.brick_leg,
            written=_written_of(row),
        )
        for row in rows
    )


def _written_of(row: PlannedSessionRow) -> Written | None:
    """The coach's title and purpose of a row it wrote, None for a row of a template. The
    table holds a purpose exactly when it holds no template (migration 0033)."""
    if row.template_id is not None:
        return None
    if row.purpose is None:
        raise ValueError("a session the coach wrote is stored with its purpose")
    return Written(title=row.title, purpose=row.purpose)


def planned_loads(
    session: Session, athlete_id: uuid.UUID, first_day: date, last_day: date
) -> dict[date, float]:
    """The planned load of each day from `first_day` to `last_day` that has a session that
    stands: the sum, by `math.fsum`, of the `planned_load` of its sessions that stand in the
    generated weeks. A skipped or deleted session carries nothing (step 11 of stage 3)."""
    if first_day > last_day:
        return {}
    weeks = generated_weeks(session, athlete_id, week_of(first_day).first_day, last_day)
    by_day: dict[date, list[float]] = {}
    for week in weeks:
        for row in week.standing:
            if first_day <= row.local_date <= last_day:
                by_day.setdefault(row.local_date, []).append(row.planned_load)
    return {day: math.fsum(loads) for day, loads in sorted(by_day.items())}


@dataclass(frozen=True)
class PlannedTotal:
    """What the sessions that stand of one generated week add up to."""

    sessions: int
    seconds: int
    load: float


def planned_totals(
    session: Session, athlete_id: uuid.UUID, first_day: date, last_day: date
) -> dict[date, PlannedTotal]:
    """By Monday, what the standing sessions of each generated week add up to.

    The generated weeks are those whose Monday is from `first_day` to `last_day`, both
    included, oldest first, each of its newest plan (`newest_plans`). One with no session
    that stands answers zeros; a week no plan generated is not in the answer. The sums are
    the Calendar's of the same week, read from three columns: two queries, whatever the
    length of the period.
    """
    plans = newest_plans(session, athlete_id, first_day, last_day)
    if not plans:
        return {}
    held: dict[date, list[tuple[int, float]]] = {monday: [] for monday in plans}
    for monday, seconds, load in session.execute(
        select(PlanWeek.week_start, PlannedSessionRow.seconds, PlannedSessionRow.planned_load)
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        # The week a plan generated is its week of the plan's Monday.
        .join(Plan, and_(Plan.id == PlanWeek.plan_id, Plan.week_start == PlanWeek.week_start))
        .where(Plan.id.in_([plan.id for plan in plans.values()]), PlannedSessionRow.stands)
    ):
        held[monday].append((seconds, load))
    return {
        monday: PlannedTotal(
            sessions=len(rows),
            seconds=sum(seconds for seconds, _ in rows),
            load=math.fsum(load for _, load in rows),
        )
        for monday, rows in held.items()
    }


@dataclass(frozen=True)
class PlannedZones:
    """What a generated week's sessions that stand plan in the zones, by sport, with what its
    phase's target is found by: the plan's file, its hash and the phase."""

    methodology_id: str
    methodology_hash: str
    phase: PhaseName
    # Only the sports with a session that stands.
    by_sport: Mapping[Sport, TimeInZones]


def planned_zones(
    session: Session, athlete_id: uuid.UUID, first_day: date, last_day: date
) -> dict[date, PlannedZones]:
    """By Monday, the planned seconds in each zone of each generated week, by sport.

    The weeks are `planned_totals`' and the seconds the Calendar's of the same week, each
    session's as it was stored: two queries, whatever the length of the period.
    """
    plans = newest_plans(session, athlete_id, first_day, last_day)
    if not plans:
        return {}
    phases: dict[date, str] = {}
    held: dict[date, dict[Sport, list[TimeInZones]]] = {monday: {} for monday in plans}
    for monday, phase, sport, zones in session.execute(
        select(
            PlanWeek.week_start,
            PlanWeek.phase,
            PlannedSessionRow.sport,
            PlannedSessionRow.time_in_zones,
        )
        # The week a plan generated is its week of the plan's Monday.
        .join(Plan, and_(Plan.id == PlanWeek.plan_id, Plan.week_start == PlanWeek.week_start))
        # A week with no session that stands is still a generated week.
        .outerjoin(
            PlannedSessionRow,
            and_(PlannedSessionRow.plan_week_id == PlanWeek.id, PlannedSessionRow.stands),
        )
        .where(Plan.id.in_([plan.id for plan in plans.values()]))
    ):
        phases[monday] = phase
        if sport is not None:
            # The table takes only the three sports.
            held[monday].setdefault(cast(Sport, sport), []).append(zones_from_json(zones))
    return {
        monday: PlannedZones(
            methodology_id=plan.methodology_id,
            methodology_hash=plan.methodology_hash,
            # The table takes only the phases the planner names.
            phase=cast(PhaseName, phases[monday]),
            by_sport={
                sport: TimeInZones(
                    low=sum(one.low for one in each),
                    moderate=sum(one.moderate for one in each),
                    high=sum(one.high for one in each),
                )
                for sport, each in held[monday].items()
            },
        )
        for monday, plan in plans.items()
    }


# --- the series of the plan's sports --------------------------------------------------------
#
# Decided by the athlete on 2026-12-07 (R31, step 10 of stage 3): the load done
# and the fitness come from the series of the sports the plan is made for,
# added up by the pure rules `loads_done` and `fitness_of`; for the bike alone
# that is the bike's series, as decided on 2026-12-04. These functions only
# read the rows those rules take.


def series_last_day(session: Session, athlete_id: uuid.UUID) -> date | None:
    """The last day of the daily series of all sports together, or None when it has no day.

    A ruling approved with the plan of step 10 of stage 3: every sport that has
    an activity has a series over the same days as the one of all sports
    (`app.athlete.fitness.daily_series`), so this is the last day of each
    planned sport's series too, and a planned sport with no series adds zero
    up to it.
    """
    return session.scalars(
        select(DailyLoad.local_date)
        .where(DailyLoad.athlete_id == athlete_id, DailyLoad.sport == ALL_SPORTS)
        .order_by(DailyLoad.local_date.desc())
        .limit(1)
    ).first()


def loads_by_sport(
    session: Session,
    athlete_id: uuid.UUID,
    sports: Sequence[Sport],
    first_day: date,
    last_day: date,
) -> dict[Sport, dict[date, float]]:
    """The load done on each day from `first_day` to `last_day` of each of `sports`' series;
    a sport with no row in the period is not named."""
    rows = session.execute(
        select(DailyLoad.sport, DailyLoad.local_date, DailyLoad.load).where(
            DailyLoad.athlete_id == athlete_id,
            DailyLoad.sport.in_(sports),
            DailyLoad.local_date >= first_day,
            DailyLoad.local_date <= last_day,
        )
    )
    found: dict[Sport, dict[date, float]] = {}
    for row in rows:
        # Only the sports asked for are read.
        found.setdefault(cast(Sport, row.sport), {})[row.local_date] = row.load
    return found


def fitness_by_sport(
    session: Session, athlete_id: uuid.UUID, sports: Sequence[Sport], day: date
) -> dict[Sport, float]:
    """The fitness each of `sports`' series holds on `day`; a sport whose series holds no
    row for it is not named."""
    return _held_by_sport(session, athlete_id, sports, day, DailyLoad.fitness)


def fatigue_by_sport(
    session: Session, athlete_id: uuid.UUID, sports: Sequence[Sport], day: date
) -> dict[Sport, float]:
    """The fatigue each of `sports`' series holds on `day`, read as `fitness_by_sport` reads
    the fitness (step 11 of stage 3)."""
    return _held_by_sport(session, athlete_id, sports, day, DailyLoad.fatigue)


def _held_by_sport(
    session: Session,
    athlete_id: uuid.UUID,
    sports: Sequence[Sport],
    day: date,
    column: InstrumentedAttribute[float],
) -> dict[Sport, float]:
    rows = session.execute(
        select(DailyLoad.sport, column).where(
            DailyLoad.athlete_id == athlete_id,
            DailyLoad.sport.in_(sports),
            DailyLoad.local_date == day,
        )
    )
    # Only the sports asked for are read.
    return {cast(Sport, sport): value for sport, value in rows}


# --- the last sync --------------------------------------------------------------------------


def last_sync_day(session: Session, athlete: Athlete) -> date | None:
    """The day of the last sync that succeeded, on the athlete's calendar, or None."""
    succeeded = session.scalars(
        select(SyncState.last_succeeded_at).where(SyncState.athlete_id == athlete.id)
    ).first()
    if succeeded is None:
        return None
    return succeeded.astimezone(ZoneInfo(athlete.timezone)).date()


# --- what Generate reads --------------------------------------------------------------------


@dataclass(frozen=True)
class GenerateReading:
    """What Generate would work with now.

    `week` is the week it makes; `planned` whether that week has been generated
    already; `missing` what still stands in the way (`app.planner.ready`);
    `inputs` the plan's inputs, None when anything is missing. `rules` are the weekly
    rules the inputs were read with (step 7 of stage 4), None when they were not read
    (`week_reading`'s `rules`) or anything is missing; `report` the report Generate was
    sent and confirmed (`asked_reading`), None when it was sent none.
    """

    today: date
    week: Week
    planned: bool
    missing: tuple[MissingCase, ...]
    inputs: PlanInputs | None
    rules: Adaptation | None = None
    report: AdaptationReport | None = None


def events_near(
    session: Session, athlete_id: uuid.UUID, first: date, last: date
) -> tuple[EventDay, ...]:
    """The athlete's events whose day is from `first` to `last`, both included, as the
    planner reads them (`EventDay`), in day order (step 15 of stage 3, part 2).

    Every goal that is an event and is not set aside, of any priority: an event is
    read by its day, not by whether it has passed (decided by the athlete on
    2026-12-08), so this reads no "today". Its lighter days are `light_days_of`'s.
    Two events on one day, which the goals' rules do not let stand, come in the
    order they were created.
    """
    found = session.scalars(
        select(Goal)
        .where(
            Goal.athlete_id == athlete_id,
            Goal.type == goals.EVENT,
            Goal.status != "set_aside",
            Goal.event_date >= first,
            Goal.event_date <= last,
        )
        # Ids are UUIDv7, which follow the clock.
        .order_by(Goal.event_date, Goal.created_at, Goal.id)
    )
    return tuple(
        EventDay(
            # The table holds an event's day and priority (`ck_goal_event`).
            day=cast(date, one.event_date),
            priority=cast(EventPriority, one.priority),
            light_days=goals.light_days_of(one),
        )
        for one in found
    )


def later_events(
    session: Session, athlete_id: uuid.UUID, after: date, today: date
) -> tuple[Event, ...]:
    """The A events after a plan's own, which the plan does not plan yet, as its outline
    names them (step 17 of stage 3, part 1, the athlete's pick 2 of 2026-12-10: "Later A
    events are named on the outline and not planned yet").

    The athlete's events not set aside, of priority A, whose day is after `after`, the
    day of the plan's own A event, and has not passed on `today`, the athlete's day;
    earliest first, two the table holds on one day in the order they were created.
    Worked out when read: nothing stored says it, and a plan's copy is not changed.
    """
    found = session.scalars(
        select(Goal)
        .where(
            Goal.athlete_id == athlete_id,
            Goal.type == goals.EVENT,
            Goal.status != "set_aside",
            Goal.priority == A_EVENT,
            Goal.event_date > after,
            Goal.event_date >= today,
        )
        # Ids are UUIDv7, which follow the clock.
        .order_by(Goal.event_date, Goal.created_at, Goal.id)
    )
    # The table holds an event's name and day (`ck_goal_event`).
    return tuple(Event(name=one.name, day=cast(date, one.event_date)) for one in found)


def event_and_closed(
    session: Session, athlete_id: uuid.UUID, today: date, week: Week
) -> tuple[Event | None, frozenset[date]]:
    """The plan's event and the days the week closes.

    The plan's event is the next A event (`_own_event`; step 17 of stage 3, part
    1, the athlete's pick 2 and ruling 5 of 2026-12-10): of the A events not set
    aside whose day is not before the week's Monday, the earliest. One whose day is
    before the Monday is none of the plan's (a ruling), and a B or a C event is no
    event of the plan (spec 3.2). It is read by its day, not by today: an A event
    earlier in the plan's own week whose day has passed today is still the plan's
    event (before step 17 it was read among the goals in force today, and counted as
    none). `today` is not read; it stays for the callers. A day of the week is
    closed when it is the day of a B or a C event that is not set aside, whether or
    not that day has passed (`events_near`, `closed_days`; decided by the athlete on
    2026-12-08, step 15 of stage 3: an event is read by its day).
    """
    closed = closed_days(events_near(session, athlete_id, week.first_day, week.last_day))
    found = _own_event(session, athlete_id, today, week)
    if found is None:
        return None, closed
    # The table holds an event's day (`ck_goal_event`).
    return Event(name=found.name, day=cast(date, found.event_date)), closed


def _own_event(session: Session, athlete_id: uuid.UUID, today: date, week: Week) -> Goal | None:
    """The goal that is the plan's own A event for `week`, or None: among the athlete's
    events not set aside, of priority A, whose day is not before the week's Monday, the
    one with the earliest day (step 17 of stage 3, part 1; the athlete's pick 2 and
    ruling 5 of 2026-12-10). Read by its day, not by today, as `events_near` reads every
    event; `today` is not read, and stays for the callers. Two events in force never
    share a day (`goals.ALREADY_AN_EVENT_THAT_DAY`); two the table holds on one day all
    the same come in the order they were created. The one place that decides it, for
    `event_and_closed`, `goal_read`, `distance_read` and `not_meant_for_goal`, so a
    plan's distance and what its file is meant for follow the next A event, as its
    outline does.
    """
    return session.scalars(
        select(Goal)
        .where(
            Goal.athlete_id == athlete_id,
            Goal.type == goals.EVENT,
            Goal.status != "set_aside",
            Goal.priority == A_EVENT,
            Goal.event_date >= week.first_day,
        )
        # Ids are UUIDv7, which follow the clock.
        .order_by(Goal.event_date, Goal.created_at, Goal.id)
        .limit(1)
    ).first()


def distance_read(
    session: Session,
    athlete_id: uuid.UUID,
    today: date,
    week: Week,
    methodology: LoadedMethodology,
) -> NamedFormat | None:
    """The distance a plan of `week` made with `methodology` reads today
    (`PlanInputs.distance`; long distance, stage 3): `own_distance` of the plan's own A
    event, the one `event_and_closed` reads. A file that reads no distance reads no
    event for it, so Generate reads the tables as before."""
    if not methodology.reads_a_distance():
        return None
    return own_distance(_own_event(session, athlete_id, today, week), methodology)


def own_distance(event: Goal | None, methodology: LoadedMethodology) -> NamedFormat | None:
    """The plan's distance (`PlanInputs.distance`; long distance, stage 3): the format
    of the plan's own A event, `event`, when that event is a triathlon of a named format
    and some key template of the plan's methodology, in its base or a merged phase,
    carries that very format (`LoadedMethodology.distances`); None in every other case:
    no event, another discipline, a custom triathlon, a format no key template of the
    file carries (the plan would take the templates with none anyway, so its copy names
    no distance and a change between two such formats is no change), a file whose key
    templates carry no distance. The one place that decides it. The split
    reads no format (decided by the athlete on 2026-12-08)."""
    if event is None or event.discipline != goals.TRIATHLON:
        return None
    distance = _DISTANCES.get(event.format)
    if distance is None or distance not in methodology.distances():
        return None
    return distance


# The warning when the methodology chosen is not meant for the plan's goal (spec 9.6,
# long distance, stage 3): said, nothing refused. Fixed, with no number and nothing
# of the athlete's.
NOT_MEANT_FOR_GOAL = (
    "Your goal is not what this methodology is meant for, so a plan takes none of its"
    " race-specific sessions."
)


def meant_for_goal(event: Goal | None, methodology: LoadedMethodology) -> bool:
    """Whether `methodology` is meant for the plan's goal, `event`, the plan's own A event
    as `own_distance` reads it (long distance, stage 3): always, for a file that says
    nothing of what it is meant for (`Methodology.meant_for`); else only when the event
    is of the file's discipline and, where the file names formats, of one of them. No
    event (a marker goal in force among them), another discipline, a custom triathlon
    and another format are not what it is meant for. The one place that decides it.
    Pure."""
    meant_for = methodology.methodology.meant_for
    if meant_for is None:
        return True
    if event is None or event.discipline != meant_for.discipline:
        return False
    return meant_for.formats is None or event.format in meant_for.formats


def not_meant_for_goal(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    now: datetime,
) -> str | None:
    """`NOT_MEANT_FOR_GOAL` when the methodology chosen is not meant for the goal of the
    week Generate makes now (`meant_for_goal` of the plan's own A event, `_own_event`, for
    `next_week`), else None; None too with no installed methodology chosen. Settings'
    Methodology (`GET /methodologies`) and `GET /plan` both ask it. Writes nothing."""
    chosen = standing(stored_choice(session, athlete.id), installed).chosen
    if chosen is None:
        return None
    methodology = installed[chosen]
    if methodology.methodology.meant_for is None:
        return None
    today = today_of(athlete, now)
    week = next_week(today, planned_mondays(session, athlete.id))
    if meant_for_goal(_own_event(session, athlete.id, today, week), methodology):
        return None
    return NOT_MEANT_FOR_GOAL


def goal_read(
    session: Session,
    athlete_id: uuid.UUID,
    today: date,
    week: Week,
    sports: Sequence[Sport],
    tests: LoadedThresholdTests,
) -> tuple[MarkerGoalRead, ThresholdTest] | None:
    """The marker goal a plan of `sports` from `week` reads, with its test, or None (step
    16 of stage 3, part 2; ruling 1 approved by the athlete on 2026-12-10). The one place
    that decides it.

    Among the marker goals not set aside, those `focus.read_for` reads for `week` and
    `sports` (its sport planned, its test week `week` or a later one), so a goal whose
    day has passed inside its own test week is still read for that week, as an event
    is read by its day; of those, the one with the earliest test week. Two with one
    test week cannot be told apart by that rule: the newest stored (the latest created,
    then the greater id), since several goals may be in force (step 17, ruling 6;
    before, the one in force today went first). Its test is the tests' file's for its
    marker (`tests.by_marker`). `today` is not read; it stays for the callers.

    Beside the plan's own A event (`_own_event`, the reading `event_and_closed` makes:
    an A event not set aside whose day is not before the week's Monday), only a goal
    whose test week is not after the event's week is a candidate
    (`focus.read_beside_event`; step 17 of stage 3, part 2, ruling 1 and the athlete's
    pick 1 of 2026-12-11): a goal whose test week comes after waits for the event. A B
    or a C event changes nothing here (step 17, part 1, ruling 6 of 2026-12-10).
    """
    found = _goal_chosen(session, athlete_id, today, week, sports)
    if found is None:
        return None
    chosen = found[1]
    return chosen, tests.by_marker[chosen.marker]


def _goal_chosen(
    session: Session, athlete_id: uuid.UUID, today: date, week: Week, sports: Sequence[Sport]
) -> tuple[Goal, MarkerGoalRead] | None:
    """The stored goal `goal_read` chooses and the goal as the planner reads it, or None:
    `goal_read`'s rule, written here alone, which `test_week_note` asks to know which
    goal of `GET /goals` is the one read (step 17 of stage 3, part 2)."""
    own = _own_event(session, athlete_id, today, week)
    # The table holds an event's day (`ck_goal_event`).
    event_day = None if own is None else cast(date, own.event_date)
    read: list[tuple[Goal, MarkerGoalRead]] = []
    for one in goals.goals(session, athlete_id):
        if one.type != goals.MARKER or one.status == "set_aside":
            continue
        # The table holds a marker goal's marker, day and block (`ck_goal_marker_goal`).
        marker = cast(Marker, one.marker)
        goal = MarkerGoalRead(
            marker=marker,
            sport=MARKERS[marker],
            day=cast(date, one.event_date),
            focus_weeks=cast(int, one.focus_weeks),
        )
        if event_day is not None and not focus.read_beside_event(goal, event_day):
            continue
        if focus.read_for(goal, week, sports):
            read.append((one, goal))
    if not read:
        return None
    earliest = min(focus.test_week(goal).first_day for _, goal in read)
    first = [(one, goal) for one, goal in read if focus.test_week(goal).first_day == earliest]
    return max(first, key=lambda pair: (pair[0].created_at, pair[0].id))


# Why a goal in force is not planned yet by the week Generate makes now (step 17 of stage
# 3, part 1; the athlete's picks 1, 2 and 5 of 2026-12-10: what clashes is planned by a
# fixed rule and said, on Settings under the goal it concerns). Fixed, with no number and
# nothing of the athlete's, written as `NOT_MEANT_FOR_GOAL` is.
# An A event after the one the plan aims at (`_own_event`), and since step 17 of stage 3,
# part 2 (ruling 9), a marker goal whose test week is after that event's week
# (`focus.read_beside_event`).
WAITS_FOR_AN_A_EVENT = "The plan aims at the A event before this one first."
# A marker goal `focus.read_for` reads for the week that `goal_read` does not choose.
WAITS_FOR_A_MARKER_GOAL = "The plan reads the marker goal with the earlier test week first."


def not_planned_yet(
    session: Session, athlete: Athlete, tests: LoadedThresholdTests, now: datetime
) -> dict[uuid.UUID, str]:
    """For each of the athlete's goals in force that a plan of the week Generate makes now
    (`next_week`, as `not_meant_for_goal` asks it) does not plan, by its id, why, in one of
    two fixed sentences (step 17 of stage 3, parts 1 and 2). Settings' Goal section
    (`GET /goals`) says it. The one place that decides it; writes nothing.

    The reasons are asked of the plan's own readers, `_own_event` and `goal_read` with the
    profile's sports and the installed threshold tests, as `week_reading` asks them, and
    of `focus.read_for` and `focus.read_beside_event`:

    - an A event after the plan's own A event: `WAITS_FOR_AN_A_EVENT`;
    - a marker goal of a practiced sport that `focus.read_for` reads for the week:
      `WAITS_FOR_AN_A_EVENT` when the plan has its own A event and the goal's test week
      is after that event's week (`focus.read_beside_event`, ruling 9 of part 2); else
      `WAITS_FOR_A_MARKER_GOAL` when `goal_read` does not choose it.

    Nothing for the goal the plan reads, for a B or a C event, for a marker goal whose
    sport is not practiced (`not_practiced` says it) or that `focus.read_for` does not
    read for the week, and for an A event in force whose day comes before the week
    Generate makes now, which no plan of that week aims at.
    """
    today = today_of(athlete, now)
    week = next_week(today, planned_mondays(session, athlete.id))
    sports = tuple(sports_of(athlete))
    own = _own_event(session, athlete.id, today, week)
    chosen = goal_read(session, athlete.id, today, week, sports, tests)
    said: dict[uuid.UUID, str] = {}
    for one in goals.all_in_force(goals.goals(session, athlete.id), today):
        if one.type == goals.EVENT:
            if (
                own is not None
                and one.id != own.id
                and one.priority == A_EVENT
                # The table holds an event's day (`ck_goal_event`).
                and cast(date, one.event_date) > cast(date, own.event_date)
            ):
                said[one.id] = WAITS_FOR_AN_A_EVENT
            continue
        # The table holds a marker goal's marker, day and block (`ck_goal_marker_goal`).
        marker = cast(Marker, one.marker)
        if MARKERS[marker] not in sports:
            continue
        goal = MarkerGoalRead(
            marker=marker,
            sport=MARKERS[marker],
            day=cast(date, one.event_date),
            focus_weeks=cast(int, one.focus_weeks),
        )
        if not focus.read_for(goal, week, sports):
            continue
        # The table holds an event's day (`ck_goal_event`).
        if own is not None and not focus.read_beside_event(goal, cast(date, own.event_date)):
            said[one.id] = WAITS_FOR_AN_A_EVENT
        elif chosen is None or chosen[0] != goal:
            said[one.id] = WAITS_FOR_A_MARKER_GOAL
    return said


# What Settings says under the marker goal a plan with an A event reads, of its test week
# in the plan towards that event (step 17 of stage 3, part 2, ruling 10 and the athlete's
# pick 5 (a) of 2026-12-10 and pick 2 (a) of 2026-12-11: a clash is said under the goal
# it concerns, in the server's words). Fixed, with no number and nothing of the
# athlete's, written as `not_planned_yet`'s are.
# A test week in a peak or a taper week, or in the event's own week, where the test is
# not asked (`focus.asks_test`; the week says `focus.TEST_IN_LAST_WEEKS`).
TEST_WEEK_IN_LAST_WEEKS = (
    "Its test week is in the last weeks before your A event: the plan holds no test there."
)
# A test week whose test is asked though it is a build week of the event's cycle, whose
# places the goal does not move (ruling 3).
TEST_WEEK_NOT_RECOVERY = "Its test week is not a recovery week of the plan towards your A event."


def test_week_note_of(
    goal: MarkerGoalRead, event_day: date, methodology: LoadedMethodology
) -> str | None:
    """What Settings says of `goal`'s test week in the plan towards the A event on
    `event_day`, made with `methodology`, or None (step 17 of stage 3, part 2, ruling
    10). Pure.

    The test week's phase and kind in the event's cycle are the outline's own counting
    (`outline.cycle_week`). `TEST_WEEK_IN_LAST_WEEKS` when that week asks no test
    (`focus.asks_test`: a peak or a taper week, or the event's own week);
    `TEST_WEEK_NOT_RECOVERY` when it asks it and its kind is not `recovery`; None for a
    recovery week of a base or a build. The goal is one a plan with that event reads
    (`focus.read_beside_event`), so its test week is not after the event's week.
    """
    week = focus.test_week(goal)
    found = cycle_week(methodology, event_day, week)
    if not focus.asks_test(goal, week, found.phase, event_day):
        return TEST_WEEK_IN_LAST_WEEKS
    if found.kind != "recovery":
        return TEST_WEEK_NOT_RECOVERY
    return None


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_week_note_of.__test__ = False  # type: ignore[attr-defined]


def test_week_note(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    now: datetime,
) -> dict[uuid.UUID, str]:
    """For the marker goal a plan of the week Generate makes now reads beside its own A
    event, by its id, what Settings says of its test week (`test_week_note_of`), when
    there is something to say (step 17 of stage 3, part 2, ruling 10). `GET /goals`
    says it under the goal. The one place that decides it; writes nothing.

    The week is `next_week`, as `not_planned_yet` and `not_meant_for_goal` ask it; the
    plan's own A event is `_own_event`, the goal read `goal_read`'s (`_goal_chosen`)
    with the profile's sports, and the methodology the one chosen as installed, read
    as `not_meant_for_goal` reads it. Empty with no A event of the plan, no goal read,
    no methodology chosen or one not installed.
    """
    chosen = standing(stored_choice(session, athlete.id), installed).chosen
    if chosen is None:
        return {}
    today = today_of(athlete, now)
    week = next_week(today, planned_mondays(session, athlete.id))
    own = _own_event(session, athlete.id, today, week)
    if own is None:
        return {}
    found = _goal_chosen(session, athlete.id, today, week, tuple(sports_of(athlete)))
    if found is None:
        return {}
    # The table holds an event's day (`ck_goal_event`).
    note = test_week_note_of(found[1], cast(date, own.event_date), installed[chosen])
    return {} if note is None else {found[0].id: note}


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_week_note.__test__ = False  # type: ignore[attr-defined]


def fitness_before(
    session: Session,
    athlete_id: uuid.UUID,
    week: Week,
    sports: Sequence[Sport],
    last_day: date | None,
) -> float:
    """Fitness on the Sunday before the week, of the series of `sports` added up by
    `fitness_of` (decided; the cases are a ruling).

    `last_day` is the series' last day. With no series, 0.0. When the series
    reaches that Sunday or beyond, the fitness held on that Sunday, a sport
    whose series holds no row for it adding 0.0. Otherwise the fitness held on
    its last day, carried to that Sunday over the planned loads by
    `fitness_carried`.
    """
    return _held_before(
        session,
        athlete_id,
        week,
        sports,
        last_day,
        by_sport=fitness_by_sport,
        added_up=fitness_of,
        carried=fitness_carried,
    )


def fatigue_before(
    session: Session,
    athlete_id: uuid.UUID,
    week: Week,
    sports: Sequence[Sport],
    last_day: date | None,
) -> float:
    """Fatigue on the Sunday before the week, read and carried exactly as `fitness_before`
    reads and carries the fitness, by `fatigue_by_sport`, `fatigue_of` and
    `fatigue_carried` (step 11 of stage 3: what an edited week is checked
    against)."""
    return _held_before(
        session,
        athlete_id,
        week,
        sports,
        last_day,
        by_sport=fatigue_by_sport,
        added_up=fatigue_of,
        carried=fatigue_carried,
    )


def _held_before(
    session: Session,
    athlete_id: uuid.UUID,
    week: Week,
    sports: Sequence[Sport],
    last_day: date | None,
    *,
    by_sport: Callable[[Session, uuid.UUID, Sequence[Sport], date], Mapping[Sport, float]],
    added_up: Callable[[Sequence[Sport], Mapping[Sport, float]], float],
    carried: Callable[..., float],
) -> float:
    sunday = week.first_day - timedelta(days=1)
    if last_day is None:
        return 0.0
    if last_day >= sunday:
        return added_up(sports, by_sport(session, athlete_id, sports, sunday))
    return carried(
        added_up(sports, by_sport(session, athlete_id, sports, last_day)),
        from_day=last_day,
        to_day=sunday,
        planned=planned_loads(session, athlete_id, last_day + timedelta(days=1), sunday),
    )


def week_before(session: Session, athlete_id: uuid.UUID, week: Week) -> Before | None:
    """The week just before, as the newest plan that generated it left it, or None.

    Its sessions are those that stand, edited or not: a skipped or deleted one
    is not read (step 11 of stage 3). Its place in the cycle is None for a plan with
    an event, whether or not it read a marker goal (the places are the event's; step
    17 of stage 3, part 2, ruling 7); else the place its copy keeps for a plan that
    read a marker goal (`marker_planned`, step 16 of stage 3, part 2: the week after
    the test week, or after a goal set aside, goes on from it); else that plan's
    `first_position`.
    """
    plan = newest_plan_of_week(session, athlete_id, week.first_day - timedelta(days=DAYS_IN_A_WEEK))
    if plan is None:
        return None
    generated = generated_week(session, plan)
    stored = plan.parameters
    planned = marker_planned(stored)
    position: int | None
    if stored["event"] is not None:
        position = None
    elif planned is not None:
        position = planned.place
    else:
        position = stored["first_position"]
    return Before(
        plan=str(plan.id),
        position=position,
        sessions=session_values(generated.standing),
    )


def levels_last_planned(
    session: Session, athlete_id: uuid.UUID, week: Week, methodology: LoadedMethodology
) -> dict[str, int]:
    """The level of each key template as it was last planned before `week`, by template id.

    A key session's level, when the brief does not set it, is the level that
    template was last planned at, else its first (decided by the athlete on
    2026-12-08). Read among the key sessions that stand of the generated weeks
    before `week`, each week as its newest plan holds it (as `generated_weeks`
    reads them), edits included: the latest of a template by day and then by
    start gives its level.

    A template whose latest level is 0 or null is left out (a ruling of the week
    brief step): the builder gives such a template its first level anyway, so an
    athlete who never set a level reads `{}`, the copy of the inputs stays byte
    for byte what it was, and a plan stored before the brief still compares
    equal. Two queries, whatever the length of the history, as
    `sessions_to_publish`.

    When `methodology`, the file the plan is made with, has a `double_days` block
    in its base (double-threshold days, stage 3), the key sessions of every double
    day (`app.planner.doubles.double_days` itself, over the sessions read) are left
    out of the reading: a double day's sessions stand at their first level and
    leave each template's level as it was (accepted by the athlete on 2026-12-09).
    The second query then reads whole rows, to give the rule the sessions it
    reads. On a file without the block the reading is exactly as before, query
    for query.
    """
    latest: dict[str, int | None] = {}
    for one in key_sessions_planned(session, athlete_id, week, methodology):
        latest[one.template_id] = one.level
    return {
        template_id: level
        for template_id, level in sorted(latest.items())
        if level is not None and level > 0
    }


@dataclass(frozen=True)
class KeyPlanned:
    """A key session that stands, of a template, as `levels_last_planned` reads it."""

    id: uuid.UUID
    template_id: str
    level: int | None
    day: date
    start: time


def key_sessions_planned(
    session: Session, athlete_id: uuid.UUID, week: Week, methodology: LoadedMethodology
) -> list[KeyPlanned]:
    """The key sessions `levels_last_planned` reads, by day, start and id: those that stand,
    of a template, of the generated weeks before `week`, each week as its newest plan holds
    it, a double day's left out on a file with the block. Two queries, as
    `levels_last_planned` says; what the weekly rules read a template's level and its
    run from too (step 5 of stage 4)."""
    newest: dict[date, uuid.UUID] = {}
    for plan_id, monday in session.execute(
        select(Plan.id, Plan.week_start)
        .where(Plan.athlete_id == athlete_id, Plan.week_start < week.first_day)
        .order_by(Plan.week_start, Plan.made_at.desc(), Plan.id.desc())
    ):
        newest.setdefault(monday, plan_id)
    if not newest:
        return []
    if methodology.methodology.key_sessions.double_days is not None:
        return _levels_beside_double_days(session, newest.values(), methodology)
    return [
        KeyPlanned(
            id=row.id,
            template_id=row.template_id,
            level=row.level,
            day=row.local_date,
            start=row.start_time,
        )
        for row in session.execute(
            select(
                PlannedSessionRow.id,
                PlannedSessionRow.template_id,
                PlannedSessionRow.level,
                PlannedSessionRow.local_date,
                PlannedSessionRow.start_time,
            )
            .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
            .where(
                PlanWeek.plan_id.in_(newest.values()),
                PlannedSessionRow.is_key,
                PlannedSessionRow.stands,
                # A session the coach wrote has no template, and so no level to climb
                # from (step C4 of the coach).
                PlannedSessionRow.template_id.is_not(None),
            )
            # Ids are UUIDv7, which follow the order the sessions were stored in.
            .order_by(
                PlannedSessionRow.local_date, PlannedSessionRow.start_time, PlannedSessionRow.id
            )
        )
    ]


def _levels_beside_double_days(
    session: Session, plan_ids: Collection[uuid.UUID], methodology: LoadedMethodology
) -> list[KeyPlanned]:
    """Each key session that stands of the plans `plan_ids`, of a template, by day, start and
    id, but those of a double day (`double_days` over them, with the base of `methodology`,
    which has the block): what `levels_last_planned` reads on a file that plans double
    days (double-threshold days, stage 3)."""
    rows = session.scalars(
        select(PlannedSessionRow)
        .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
        .where(
            PlanWeek.plan_id.in_(plan_ids),
            PlannedSessionRow.is_key,
            PlannedSessionRow.stands,
        )
        # Ids are UUIDv7, which follow the order the sessions were stored in.
        .order_by(PlannedSessionRow.local_date, PlannedSessionRow.start_time, PlannedSessionRow.id)
    ).all()
    # Every row read is a key session, so a double day's two are all its day holds.
    days = double_days(session_values(rows), methodology.methodology)
    return [
        KeyPlanned(
            id=row.id,
            template_id=row.template_id,
            level=row.level,
            day=row.local_date,
            start=row.start_time,
        )
        for row in rows
        if row.local_date not in days and row.template_id is not None
    ]


def _reference_load(
    session: Session,
    athlete_id: uuid.UUID,
    week: Week,
    methodology: LoadedMethodology,
    sports: Sequence[Sport],
    last_day: date | None,
) -> float:
    """`reference_load` over the step cycle's weeks before the week, with the loads done of
    `sports` added up by `loads_done`, the series' last day `last_day`, the planned
    loads of those weeks (decided) and the Mondays of those set in a brief
    (`_set_in_a_brief`), as `reference_inputs` reads them."""
    found = reference_inputs(session, athlete_id, week, methodology, sports)
    return reference_load(
        week,
        weeks=found.weeks,
        done=found.done,
        series_last_day=last_day,
        planned=found.planned,
        set_in_a_brief=found.set_in_a_brief,
    )


@dataclass(frozen=True)
class ReferenceInputs:
    """What `reference_load` takes, but the series' last day, as `_reference_load` reads it."""

    # The step cycle's weeks looked back on (`cycle_weeks`).
    weeks: int
    # The loads done of the planned sports added up (`loads_done`), on the days of those
    # weeks.
    done: dict[date, float]
    # The planned loads of those days (`planned_loads`).
    planned: dict[date, float]
    # The Mondays of those weeks set in a brief (`_set_in_a_brief`).
    set_in_a_brief: set[date]


def reference_inputs(
    session: Session,
    athlete_id: uuid.UUID,
    week: Week,
    methodology: LoadedMethodology,
    sports: Sequence[Sport],
) -> ReferenceInputs:
    """The loads and the Mondays `reference_load` reads for `week`, read from the tables: what
    Generate's reference load and the weekly rules (step 5 of stage 4) both read."""
    weeks = cycle_weeks(methodology)
    first_day = week.first_day - timedelta(days=DAYS_IN_A_WEEK * weeks)
    sunday = week.first_day - timedelta(days=1)
    return ReferenceInputs(
        weeks=weeks,
        done=loads_done(sports, loads_by_sport(session, athlete_id, sports, first_day, sunday)),
        planned=planned_loads(session, athlete_id, first_day, sunday),
        set_in_a_brief=_set_in_a_brief(session, athlete_id, week, weeks),
    )


def _set_in_a_brief(session: Session, athlete_id: uuid.UUID, week: Week, weeks: int) -> set[date]:
    """The Mondays, among the `weeks` weeks just before `week`, of the build weeks whose load
    was set in a brief: those whose newest plan stored its generated week with `set_by`
    `brief` and kind `build`.

    A load set in a brief carries the progression on (decided by the athlete on
    2026-12-08). A recovery or taper week set in a brief does not stop the
    look-back (a ruling approved with the plan: only a build week is a level to
    go on from), and neither does an earlier plan of a week whose newest plan
    was not set in a brief.
    """
    found: set[date] = set()
    for back in range(1, weeks + 1):
        monday = week.first_day - timedelta(days=DAYS_IN_A_WEEK * back)
        plan = newest_plan_of_week(session, athlete_id, monday)
        if plan is None:
            continue
        stored = session.scalars(
            select(PlanWeek).where(PlanWeek.plan_id == plan.id, PlanWeek.week_start == monday)
        ).one()
        if stored.set_by == "brief" and stored.kind == "build":
            found.add(monday)
    return found


def _in_force(
    session: Session,
    athlete_id: uuid.UUID,
    sport: Sport,
    kind: stored_thresholds.Kind,
    monday: date,
) -> float | None:
    held = stored_thresholds.confirmed(session, athlete_id, sport)
    found = stored_thresholds.in_force(held.get(kind, []), monday)
    return None if found is None else found.value


def snapshot_in_force(
    session: Session,
    athlete_id: uuid.UUID,
    sports: Sequence[Sport],
    monday: date,
    methodology: LoadedMethodology | None,
    distance: NamedFormat | None = None,
) -> Snapshot:
    """The thresholds of the planned `sports` in force on `monday`.

    The bike's FTP and LTHR, the run's threshold pace and the swim's CSS, each
    read only when its sport is planned, so a snapshot holds a threshold of a
    sport only for a plan of it. The run's LTHR only when the plan reads it by
    `reads_run_lthr`: the run is planned and a run key template of the
    methodology has a heart rate ceiling (the Norwegian step of stage 3); with
    no methodology, none. It is never missing: without it the ceiling's beats
    are None. The key templates looked at are those a plan of `distance` takes
    (long distance, stage 3).
    """
    run_lthr = (
        _in_force(session, athlete_id, RUN, "lthr", monday)
        if methodology is not None and reads_run_lthr(methodology, sports, distance)
        else None
    )
    return Snapshot(
        ftp=_in_force(session, athlete_id, BIKE, "ftp", monday) if BIKE in sports else None,
        lthr=_in_force(session, athlete_id, BIKE, "lthr", monday) if BIKE in sports else None,
        threshold_pace=(
            _in_force(session, athlete_id, RUN, "threshold_pace", monday) if RUN in sports else None
        ),
        css=_in_force(session, athlete_id, SWIM, "css", monday) if SWIM in sports else None,
        run_lthr=run_lthr,
    )


def what_generate_reads(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    *,
    benchmarks: LoadedBenchmarks | None = None,
) -> GenerateReading:
    """What Generate would work with now, read from the tables: the week it makes now
    (`next_week`) and that week's inputs, read by `week_reading`, with the installed
    benchmark rides `benchmarks` (`benchmarks_read`)."""
    today = today_of(athlete, now)
    mondays = planned_mondays(session, athlete.id)
    return week_reading(
        session,
        athlete,
        installed,
        tests,
        today,
        mondays,
        next_week(today, mondays),
        benchmarks=benchmarks,
    )


def week_reading(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    today: date,
    mondays: Sequence[date],
    week: Week,
    brief: WeekBrief | None = None,
    why: str | None = None,
    *,
    by: BriefBy = "athlete",
    rules: bool = False,
    benchmarks: LoadedBenchmarks | None = None,
) -> GenerateReading:
    """What Generate would work with today to make `week`, read from the tables.

    `mondays` are the Mondays of the weeks already generated; `installed` is the
    application's installed methodologies (`app.state.methodologies`), `tests`
    its threshold tests (`app.state.threshold_tests`) and `benchmarks` its benchmark
    rides (`app.state.benchmarks`, read through `benchmarks_read`). `brief`
    and `why` are the week's brief and why it was filled as it was, and `by` who
    filled it, the athlete or the coach (the week brief, stage 3; step C3 of the
    coach); they go into the inputs as given. Each input is read as the step
    decided:

    - the sports of the athlete's profile, in the order bike, run, swim
      (decided by the athlete on 2026-12-07, step 10 of stage 3), whatever the
      event;
    - the methodology chosen if it is installed, else none;
    - the thresholds of the planned sports in force on the week's Monday (a
      ruling: plans read the value that holds on the plan date, spec 6): the
      bike's FTP and LTHR, the run's threshold pace and the swim's CSS, each
      read only when its sport is planned; the run's LTHR only when a run key
      template of the methodology has a heart rate ceiling (`reads_run_lthr`,
      the Norwegian step of stage 3), never missing; no maximum heart rate;
    - the weekly template, the limits and the preferences as stored, defaults
      included;
    - the athlete's own split, when it names exactly the planned sports, else
      none (`own_split`; decided by the athlete on 2026-12-08, events, stage 3);
    - the athlete's double threshold days, only when the methodology's file has a
      `double_days` block in its base, else none (`own_doubles`; double-threshold
      days, stage 3);
    - the benchmark ride of the athlete's running series and that series' FTP, only
      when the ride's sport is planned, else none (`own_benchmark`; step B4, part 2);
    - the event, and the days of the week a B or a C event closes
      (`event_and_closed`);
    - the marker goal the plan reads, with its test and the tests' hash
      (`goal_read`; step 16 of stage 3, part 2);
    - the plan's distance: the format of that event when it is a triathlon of a
      named format that some key template of the methodology carries, else none
      (`own_distance`; long distance, stage 3), which the snapshot, what is still
      missing and the plan read;
    - the events whose day is from the Monday before the plan's first week to
      the Sunday after the last week of its outline (`events_span`, which counts
      to the goal's test week with one, `events_near`), of any priority, the
      plan's own A event among them, by their day whether or not it has passed
      (step 15 of stage 3, part 2);
    - each day's windows by `week_windows`, with the single days stored from
      today on and the closed days;
    - the levels last planned (`levels_last_planned`): each key template at the
      level it was last planned at in a week before, else at its first
      (decided by the athlete on 2026-12-08), a double day's sessions left out on
      a file with the block; with `rules`, the weekly rules' levels instead
      (`Adaptation.levels()`: the same, each template that advances at its level
      after) and their raise held (`Basis.raise_held`), read by
      `app.adaptation.reads.adaptation` (step 7 of stage 4, rulings 1 and 3 of the
      checker; pick 1a of the athlete, 2026-12-18: Generate always follows the
      weekly rules). Without `rules` no raise is held. Every reader of Generate's
      inputs asks with `rules` (`asked_reading`) but the page's own reads, `GET
      /plan` and `GET /plan/weeks` (`what_generate_reads`), which need no level and
      do not pay for the rules' read;
    - the reference load and the fitness (`_reference_load`, `fitness_before`),
      from the series of the planned sports added up (R31), up to the last day
      of the series of all sports (`series_last_day`);
    - the week before (`week_before`).
    """
    athlete_id = athlete.id
    sports = tuple(sports_of(athlete))
    chosen = standing(stored_choice(session, athlete_id), installed).chosen
    methodology = None if chosen is None else installed[chosen]
    distance = (
        None
        if methodology is None
        else distance_read(session, athlete_id, today, week, methodology)
    )
    snapshot = snapshot_in_force(session, athlete_id, sports, week.first_day, methodology, distance)
    template = stored_week(session, athlete_id)
    preferences = stored_preferences(session, athlete_id)
    found = missing(
        methodology=methodology,
        snapshot=snapshot,
        preferences=preferences,
        template=template,
        last_sync=last_sync_day(session, athlete),
        today=today,
        sports=sports,
        distance=distance,
    )
    planned = week.first_day in mondays
    if found or methodology is None:
        return GenerateReading(today=today, week=week, planned=planned, missing=found, inputs=None)
    event, closed = event_and_closed(session, athlete_id, today, week)
    with_test = goal_read(session, athlete_id, today, week, sports, tests)
    goal = None if with_test is None else with_test[0]
    events = events_near(
        session, athlete_id, *events_span(week, None if event is None else event.day, goal)
    )
    overrides = {one.day: one.windows for one in overrides_from(session, athlete_id, today)}
    last_day = series_last_day(session, athlete_id)
    adapted: Adaptation | None = None
    if rules:
        # Imported here: the rules' read imports this module.
        from app.adaptation.reads import adaptation

        adapted = adaptation(session, athlete, week, methodology, today=today)
    inputs = PlanInputs(
        today=today,
        week=week,
        methodology=methodology,
        event=event,
        template=template,
        windows=week_windows(week, template=template, overrides=overrides, closed=closed),
        limits=stored_limits(session, athlete_id),
        preferences=preferences,
        snapshot=snapshot,
        levels=levels_last_planned(session, athlete_id, week, methodology)
        if adapted is None
        else adapted.levels(),
        reference_load=_reference_load(session, athlete_id, week, methodology, sports, last_day),
        fitness=fitness_before(session, athlete_id, week, sports, last_day),
        series_last_day=last_day,
        before=week_before(session, athlete_id, week),
        sports=sports,
        brief=brief,
        brief_by=by,
        brief_why=why,
        split=own_split(preferences, sports),
        events=events,
        doubles=own_doubles(preferences, methodology),
        goal=goal,
        test=None if with_test is None else with_test[1],
        tests_sha256=None if with_test is None else tests.sha256,
        distance=distance,
        raise_held=adapted is not None and adapted.basis.raise_held,
        benchmark=own_benchmark(session, athlete_id, sports, benchmarks_read(benchmarks)),
    )
    return GenerateReading(
        today=today, week=week, planned=planned, missing=(), inputs=inputs, rules=adapted
    )


# Text read from a goal, to the distances it stands for.
_DISTANCES: dict[str | None, NamedFormat] = {one: one for one in NAMED_FORMATS}


def own_split(
    preferences: Preferences, sports: Sequence[Sport]
) -> tuple[tuple[Sport, int], ...] | None:
    """The athlete's own split as a plan of `sports` reads it (`PlanInputs.split`): each
    planned sport and its whole percent in the order of `sports`, which is bike, run,
    swim, when the stored split names exactly those sports (`names_exactly`); else None,
    and the plan is made as with none (decided by the athlete on 2026-12-08, events,
    stage 3). A triathlon's format changes no split."""
    split = preferences.split
    if split is None or not names_exactly(split, sports):
        return None
    shares = dict(split)
    # A stored split passed the rule of `app.athlete.split` when it was saved, so
    # each share is a whole number, held as a float once read back: `int` is exact.
    return tuple((sport, int(shares[sport])) for sport in sports)


def own_doubles(preferences: Preferences, methodology: LoadedMethodology) -> tuple[Weekday, ...]:
    """The athlete's double threshold days as a plan made with `methodology` reads them
    (`PlanInputs.doubles`): the preferences' days, in weekday order, when the file has a
    `double_days` block in its base (a phase carries it, merged), else none, and the plan
    is made as with none (double-threshold days, stage 3). The one place that decides
    whether a plan reads the double days."""
    if methodology.methodology.key_sessions.double_days is None:
        return ()
    return tuple(preferences.doubles)


def benchmarks_read(benchmarks: LoadedBenchmarks | None) -> LoadedBenchmarks:
    """The installed benchmark rides a reader of this module, or of the editing store,
    works with: `benchmarks` as handed, the application's (`app.state.benchmarks`), which
    every caller under `app.api` hands; with None, the file that ships
    (`app.methodology.benchmark_rides.shipped`).

    None exists for the coach's tools alone (step B4, part 2, a ruling of the checker's):
    they call these readers from `app.chat` with what their context holds, which is the
    methodologies and the threshold tests and no benchmark rides, and they hand none so
    that no file under `app.chat` changes for this step. The file that ships is the one
    the application installs, so a draft of the coach's and Generate read the same series
    and make the same week; the two could differ only where another benchmarks' file is
    installed, which only a test does. The one place that says it.
    """
    return benchmark_rides.shipped() if benchmarks is None else benchmarks


def own_benchmark(
    session: Session,
    athlete_id: uuid.UUID,
    sports: Sequence[Sport],
    benchmarks: LoadedBenchmarks,
) -> benchmark_rules.Asked | None:
    """The benchmark ride a plan of `sports` reads, with the FTP of its series
    (`PlanInputs.benchmark`; step B4, part 2, the athlete's approval of 2026-12-30): the
    installed ride and the FTP of the athlete's open series, when that series still takes
    a ride (`app.athlete.benchmark_series.ride_offered`: it is open and the ride's numbers
    are those it was started with) and the ride's sport, the bike, is among `sports`;
    else None, and the plan is made as with no series. The one place that decides whether
    a plan reads a series. Which week is then asked for the ride is the plan's
    (`app.planner.plan.benchmark_asked`). One query, and none for a plan without the
    bike."""
    if benchmarks.ride.sport not in sports:
        return None
    return benchmark_series.ride_offered(session, athlete_id, benchmarks)


def asked_reading(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    today: date,
    week_start: date,
    brief: WeekBrief | None = None,
    why: str | None = None,
    *,
    by: BriefBy = "athlete",
    report: uuid.UUID | None = None,
    benchmarks: LoadedBenchmarks | None = None,
) -> tuple[GenerateReading, PlanInputs]:
    """What Generate reads today to make the week from `week_start`, and its inputs, or
    `Refused` in Generate's own order (the week brief, stage 3): `NOT_THE_WEEK` when
    `week_start` names no week Generate makes now (`asked_week`); then, for a request
    that names a `report`, `NOT_THE_REPORT` unless it is the report confirmed
    (`report_to_confirm`; step 7 of stage 4, ruling 4 of the checker); then the
    sentences of what is missing, in order, joined by a space.

    The inputs are read with the weekly rules (`week_reading`'s `rules`; step 7 of
    stage 4, ruling 1 of the checker), so Generate, a draft of the week and the
    brief's options read the same levels and the same raise held. `benchmarks` are the
    installed benchmark rides (`benchmarks_read`; step B4, part 2).

    `generate` and the brief's reading (`GET /plan/brief`) both ask it, so the two
    name their week and refuse alike. It writes nothing and takes no lock: that is
    the caller's.
    """
    mondays = planned_mondays(session, athlete.id)
    week = asked_week(today, mondays, week_start)
    if week is None:
        raise Refused(NOT_THE_WEEK)
    confirmed = None if report is None else report_to_confirm(session, athlete.id, report, week)
    reading = week_reading(
        session,
        athlete,
        installed,
        tests,
        today,
        mondays,
        week,
        brief,
        why,
        by=by,
        rules=True,
        benchmarks=benchmarks,
    )
    if reading.inputs is None:
        raise Refused(" ".join(MISSING[case] for case in reading.missing))
    return dataclass_replace(reading, report=confirmed), reading.inputs


def report_to_confirm(
    session: Session, athlete_id: uuid.UUID, report: uuid.UUID, week: Week
) -> AdaptationReport:
    """The weekly report named `report`, which a Generate of `week` confirms, or `Refused`
    with `NOT_THE_REPORT` (step 7 of stage 4, ruling 4 of the checker): unless it is a
    report of this athlete, of the week judged just before `week` (its next week is
    `week`), and the newest report of that week judged (`newest_report`). Planning
    writes the report again before it sends Generate, so the id it shows is the newest
    unless the data changed in between (R325)."""
    # Imported here: the reports' store imports this module.
    from app.adaptation.store import newest_report

    row = session.get(AdaptationReport, report)
    judged = week.first_day - timedelta(days=DAYS_IN_A_WEEK)
    if row is None or row.athlete_id != athlete_id or row.week_start != judged:
        raise Refused(NOT_THE_REPORT)
    newest = newest_report(session, athlete_id, judged)
    if newest is None or newest.id != row.id:
        raise Refused(NOT_THE_REPORT)
    return row


# --- generating -----------------------------------------------------------------------------


def generate(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    *,
    week_start: date,
    replace: bool,
    brief: WeekBrief | None = None,
    why: str | None = None,
    by: BriefBy = "athlete",
    report: uuid.UUID | None = None,
    benchmarks: LoadedBenchmarks | None = None,
) -> Plan:
    """Make the plan of the week from `week_start` and store it; the stored plan.

    `benchmarks` are the installed benchmark rides (`benchmarks_read`): while a series
    of the athlete's runs, a recovery week is asked for the benchmark ride, and holds it
    or is made without it, never refused for it (step B4, part 2).

    `brief` is the week's brief, `why` why it was filled as it was (the week
    brief, stage 3) and `by` who filled it: the athlete, or the coach whose
    draft the athlete generated from (step C3 of the coach). With no brief the
    week is made as the methodology fills it. Who filled a brief and why are
    not compared (`NOT_COMPARED`): the same brief filled by the other answers
    the plan stored, which stays whose it was. Who filled it decides only a load
    above the most the methodology would ask: refused for the coach, taken as
    typed for the athlete (decided by the athlete on 2026-12-11), so a plan the
    coach's brief cannot make is never answered for it.

    The caller opens the transaction; this works inside it. Raises `Refused`,
    or `BriefRefused` for the brief, having stored nothing, with one fixed
    sentence, checked in this order:

    - `NOT_THE_WEEK` when `week_start` names no week Generate makes now
      (`asked_week`; a ruling of step 11: the request names the week it means,
      so the same request means the same week before and after it was carried
      out, and a page left open does not make a week it did not show);
    - `NOT_THE_REPORT` when a `report` is named and is not this athlete's newest report
      of the week just before (`report_to_confirm`; step 7 of stage 4, ruling 4 of the
      checker); a request with no `report` is not held to it;
    - the sentences of what is missing (`MISSING`), in order, joined by a space;
    - `BriefRefused` with the first case of the brief `brief.check` finds, and
      its sentence (the week brief, stage 3);
    - `refusal_text` of a refused week (decided: a refusal stores nothing);
    - `ALREADY_BEGUN` when the week is planned, the plan made differs from the
      one that holds it, and the week's Monday is today or earlier, whatever
      `replace` says (decided: Generate again replaces a week not yet begun);
    - `HOLDS_LOCKED` when the week is planned, the plan made differs from the
      one that holds it, and the holding plan's week has a session that is
      locked and listed, whatever `replace` says (decided by the athlete on
      2026-12-07, step 11 of stage 3); Generate still refuses such a week, and
      "Make again" (`RegenerateWeek`, step 14 of stage 3) is the way that
      keeps what is locked, as the sentence says (R8, a ruling approved with
      the plan);
    - `ALREADY_PLANNED` when the week is planned, the plan made differs from
      the one that holds it, and `replace` is false.

    The last three, and whether a stored plan answers, are judged in one place,
    `what_generate_answers`, which a draft of the week asks too (step C3 of the
    coach).

    The athlete's row is held first: one Generate at a time, and no input
    changes under it (a ruling). When the newest plan of the week was made with
    the same methodology file and from the same inputs (`same_inputs`) and its
    week is not edited (`GeneratedWeek.edited`), that plan is the answer and
    nothing is written (decided: the same plan twice writes nothing). A week
    that was edited is made anew even from the same inputs, after the same
    refusals as a plan that differs, in their order (decided by the athlete on
    2026-12-08, step 12 of stage 3: a week removed by hand and generated again
    with nothing else changed comes back). So the same request sent twice still
    stores one plan: the first stores a plan whose week is not edited, and the
    second answers it. Otherwise a new plan is stored whole, and nothing of an
    earlier plan or its changes is changed or deleted (decided). A week above
    its target is stored like any other (decided, R36).

    The inputs are read with the weekly rules (step 7 of stage 4: pick 1a of the
    athlete, Generate always follows them). The copy stored holds, beside what
    `parameters` writes, what the rules changed and the report confirmed
    (`adaptation_keys`), neither compared.
    """
    lock_athlete(session, athlete)
    today = today_of(athlete, now)
    reading, inputs = asked_reading(
        session,
        athlete,
        installed,
        tests,
        today,
        week_start,
        brief,
        why,
        by=by,
        report=report,
        benchmarks=benchmarks,
    )
    made = make_plan(inputs)
    if isinstance(made, BriefRefusal):
        raise BriefRefused(made.case)
    if isinstance(made, Refusal):
        raise Refused(refusal_text(made))
    answer = what_generate_answers(session, athlete.id, reading, made)
    if answer.stored is not None:
        return answer.stored
    if answer.in_the_way is not None:
        raise Refused(answer.in_the_way)
    if answer.planned and not replace:
        raise Refused(ALREADY_PLANNED)
    if reading.rules is None:
        # `asked_reading` reads the rules whenever it answers inputs.
        raise ValueError("Generate reads the weekly rules")
    confirmed = reading.report
    copy = parameters(made) | adaptation_keys(
        made,
        reading.rules,
        None
        if confirmed is None
        else (confirmed.id, confirmed.week_start, confirmed.made_at.astimezone(UTC)),
    )
    return _store(session, athlete, made, copy, now, tests)


@dataclass(frozen=True)
class GenerateAnswer:
    """What Generate answers for a plan made, as `what_generate_answers` judges it
    (step C3 of the coach).

    `stored` is the plan already stored that Generate answers with, writing
    nothing, or None; `in_the_way` the sentence Generate refuses with whatever
    `replace` says, `ALREADY_BEGUN` or `HOLDS_LOCKED`, or None, and always None
    when a stored plan answers; `planned` whether the week is planned, so that
    Generate refuses with `ALREADY_PLANNED` unless asked to replace it; `edited`
    whether that planned week was changed by hand (`GeneratedWeek.edited`),
    False when it is not planned. With none of them, Generate stores the plan.
    """

    stored: Plan | None
    in_the_way: str | None
    planned: bool
    edited: bool


def what_generate_answers(
    session: Session, athlete_id: uuid.UUID, reading: GenerateReading, made: MadePlan
) -> GenerateAnswer:
    """What Generate answers for `made`, the plan made from `reading`'s inputs, as the
    tables stand. It reads and writes nothing else, and takes no lock: `generate` acts
    on it, and so does a draft (`draft_week`), so the order lives here alone (step C3
    of the coach).

    In `generate`'s order: when the newest plan of the week was made with the same
    methodology file and from the same inputs (`same_inputs`) and its week is not
    edited, that plan answers; else, when the week is planned and its Monday is
    today or earlier, `ALREADY_BEGUN`; else, when the holding plan's week has a
    session locked and listed, `HOLDS_LOCKED`.
    """
    week = reading.week
    methodology = made.inputs.methodology
    holding = newest_plan_of_week(session, athlete_id, week.first_day)
    edited = holding is not None and generated_week(session, holding).edited
    if (
        holding is not None
        and holding.methodology_id == methodology.methodology.id
        and holding.methodology_hash == methodology.sha256
        and same_inputs(holding.parameters, parameters(made))
        # A lock alone is no edit, so a week only locked still answers its plan.
        and not edited
    ):
        return GenerateAnswer(stored=holding, in_the_way=None, planned=True, edited=False)
    in_the_way = None
    if reading.planned and week.first_day <= reading.today:
        in_the_way = ALREADY_BEGUN
    elif holding is not None and _holds_locked(session, holding):
        in_the_way = HOLDS_LOCKED
    return GenerateAnswer(
        stored=None, in_the_way=in_the_way, planned=reading.planned, edited=edited
    )


@dataclass(frozen=True)
class Draft:
    """A week drafted (`draft_week`; step C3 of the coach): the week Generate makes now,
    what `make_plan` gave for it (a plan made, a refused week or a refused brief), and,
    for a plan made, what Generate would answer for it now; None otherwise."""

    week: Week
    made: MadePlan | Refusal | BriefRefusal
    answer: GenerateAnswer | None


def draft_week(
    session: Session,
    athlete: Athlete,
    installed: Mapping[str, LoadedMethodology],
    tests: LoadedThresholdTests,
    now: datetime,
    *,
    brief: WeekBrief | None,
    why: str | None,
    by: BriefBy,
    benchmarks: LoadedBenchmarks | None = None,
) -> Draft:
    """The week Generate makes now (`next_week`, the week GET /plan names as next), made
    in memory with `brief`, filled by `by` for the reason `why`, and judged as Generate
    would judge it now (`what_generate_answers`). Step C3 of the coach: the coach's
    draft of a week's brief.

    It reads what Generate reads (`asked_reading`) and makes the plan as Generate
    makes it (`make_plan`), so a brief it builds is one Generate builds from the same
    tables at the same moment. The coach's tools hand no `benchmarks`, and so read the
    file that ships (`benchmarks_read`), which is the one Generate is handed. It takes
    no lock and stores nothing: the caller's session may be closed without a commit.
    Raises `Refused` as `asked_reading` does, with the sentences of what is missing. A
    refused brief or a refused week is a value, not an exception.
    """
    today = today_of(athlete, now)
    week = next_week(today, planned_mondays(session, athlete.id))
    reading, inputs = asked_reading(
        session,
        athlete,
        installed,
        tests,
        today,
        week.first_day,
        brief,
        why,
        by=by,
        benchmarks=benchmarks,
    )
    made = make_plan(inputs)
    if isinstance(made, MadePlan):
        return Draft(
            week=reading.week,
            made=made,
            answer=what_generate_answers(session, athlete.id, reading, made),
        )
    return Draft(week=reading.week, made=made, answer=None)


def _holds_locked(session: Session, plan: Plan) -> bool:
    """Whether the week `plan` generated has a session that is locked and listed."""
    return (
        session.scalars(
            select(PlannedSessionRow.id)
            .join(PlanWeek, PlanWeek.id == PlannedSessionRow.plan_week_id)
            .where(
                PlanWeek.plan_id == plan.id,
                PlanWeek.week_start == plan.week_start,
                PlannedSessionRow.locked,
                PlannedSessionRow.listed,
            )
            .limit(1)
        ).first()
        is not None
    )


def _store(
    session: Session,
    athlete: Athlete,
    made: MadePlan,
    copy: Mapping[str, object],
    now: datetime,
    tests: LoadedThresholdTests,
) -> Plan:
    """Add the plan, its phases, its weeks and the sessions of its first week, a threshold
    test's titled with its name among `tests`.

    The warnings of the week built (`BuiltWeek.warnings`: what W-RAMP finds of a week
    whose load a brief asked above the most; decided by the athlete on 2026-12-11)
    are stored in the copy under `"warnings"`, each as a change stores a violation
    (`violation_to_json`) and marked new, since the week brought it, and only when
    there is one, so a copy is otherwise what `parameters` wrote. They are read back
    with a change's (`warnings_of`) and not compared (`NOT_COMPARED`)."""
    methodology = made.inputs.methodology
    stored = dict(copy)
    if made.built.warnings:
        stored["warnings"] = [violation_to_json(one, True) for one in made.built.warnings]
    plan = Plan(
        athlete_id=athlete.id,
        made_at=now,
        week_start=made.inputs.week.first_day,
        methodology_id=methodology.methodology.id,
        methodology_hash=methodology.sha256,
        parameters=stored,
    )
    session.add(plan)
    session.flush()
    for phase in made.outline.phases:
        row = PlanPhase(
            plan_id=plan.id,
            name=phase.name,
            first_day=phase.first_day,
            last_day=phase.last_day,
            # A marker goal's focus block (step 16 of stage 3, part 2); null for none.
            focus=phase.focus,
        )
        # A phase that has weeks leaves both columns unset: None given to a JSON
        # column would be stored as JSON null, not as SQL null.
        if phase.name in made.empty_phases:
            case, _, broken = empty_phase(made.empty_phases[phase.name])
            row.no_week_case = case
            row.no_week_broken = list(broken)
        session.add(row)
    weeks = [
        PlanWeek(
            plan_id=plan.id,
            week_start=one.week.first_day,
            phase=one.phase,
            kind=one.kind,
            planned_days=one.planned_days,
            target_load=one.target_load,
            set_by=one.set_by,
            # What the builder answered belongs to the generated week alone.
            limited_by=made.built.limited_by if at == 0 else None,
            above_target=made.built.above_target if at == 0 else None,
        )
        for at, one in enumerate(made.outline.weeks)
    ]
    session.add_all(weeks)
    session.flush()
    session.add_all(_rows(weeks[0], methodology, made.built.week.sessions, tests))
    session.flush()
    return plan


def _rows(
    week: PlanWeek,
    methodology: LoadedMethodology,
    sessions: Sequence[PlannedSession],
    tests: LoadedThresholdTests,
) -> list[PlannedSessionRow]:
    # A generated session is the engine's, not locked and planned: the columns'
    # defaults, so nothing here sets `origin`, `locked` or `status` (step 11 of
    # stage 3).
    return [
        PlannedSessionRow(
            plan_week_id=week.id, **row_values(one, title_of(methodology, one, tests))
        )
        for one in sessions
    ]


def row_values(session: PlannedSession, title: str) -> dict[str, Any]:
    """The columns of a `planned_session` row that hold a session, by name, as stored.

    Every column Generate writes from the planner's value but the week the row
    belongs to: the day, the start, the sport, the environment, the template,
    its level, the title, the key flag, the reason, the category, the steps,
    the seconds, the planned load, the seconds in each zone, the snapshot, the
    place in a brick and, for a session the coach wrote, its purpose. The
    origin is not among them: a session the coach wrote is stored with the
    origin `coach` by whoever adds it, as the table's check asks. Generate writes
    a new row with them (`_rows`) and an edit writes them in place
    (`app.editing.store`), so the two cannot store a session apart.
    """
    return {
        "local_date": session.day,
        "start_time": session.start,
        "sport": session.sport,
        "environment": session.environment,
        "template_id": session.template_id,
        "level": session.level,
        "title": title,
        # The coach's purpose of a session it wrote, null for any other (step C4).
        "purpose": None if session.written is None else session.written.purpose,
        "is_key": session.key,
        "reason": session.reason,
        "category": session.category,
        "steps": steps_to_json(session.steps),
        "seconds": session.seconds,
        "planned_load": session.load,
        "time_in_zones": zones_to_json(time_in_zones(session.steps)),
        "snapshot": snapshot_to_json(session.snapshot),
        "brick_leg": session.brick,
    }
