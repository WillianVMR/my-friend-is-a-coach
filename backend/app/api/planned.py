"""A planned session as the routes describe it in a list (spec 4.1, 4.2 and 16).

`GET /plan/weeks` lists a generated week's sessions and `GET /calendar` the
sessions of each day, both in these words. It is a module of its own because
the plan's routes read the Calendar's period rules (`app.api.calendar`), so
the Calendar cannot read the plan's module back (a ruling of step 12).

A session that is a leg of a brick says so (`brick`), worked out from the legs
of its day in its plan week (`brick_of`), so every route that lists or shows a
session hands it the rows that hold its day (the brick step of stage 3).

A session that is one of a double threshold day's two says so (`double`), worked
out from the sessions that stand of its day in its plan week and the week's phase
of the plan's own file (`double_of`), by the planner's one rule
(`app.planner.doubles.double_days`), and only when that file is installed with the
hash the plan was made with (`installed_phase`); otherwise null
(double-threshold days, stage 3).

A session says whose it is as it stands (`origin`), whether it is locked and
whether it is skipped (step 11 of stage 3). A deleted one is listed nowhere.

A session of a week made and not stored, the coach's draft, is described by
`made_session` in the same words but for its id (step C3 of the coach).

A session says whether a warning of its week names its day and its start
(`warned`), matched here, so no screen compares (a ruling approved with the plan
of step 12 of stage 3). The warnings of a week are the violations stored with its
newest change (`app.planner.store.GeneratedWeek.warnings`), each answered as the
commands' routes answer a violation (`EditViolation`), which lives here because
`app.api.commands` reads this module and the plan's, not the other way. So do a
held session as a row in memory (`held_row`) and a change's violations
(`change_violations`), which the commands' routes and the history's routes
(`app.api.changes`) both answer.

A session says whether the check for outside edits marked it (`edited_outside`,
spec 14.4, step 21 of stage 3): what was found and the athlete's answer, as
stored, read for a period in one query with the generated weeks
(`app.planner.store.GeneratedWeek.outside`), and whether an overwrite is taken
now, by the condition a publish sends a session with
(`app.publishing.decide.sent_by_a_publish`). A session described from a row in
memory (a preview's side, an entry of the History) and the coach's reads, which
give no day, say null: the coach is not told of outside edits (decided by the
athlete on 2026-12-09, step 21 of stage 3, pick 7).
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Literal, cast

from pydantic import BaseModel

from app.athlete.availability import clock_text
from app.athlete.bricks import BrickKind, kind_of
from app.db.models import Plan as PlanRow
from app.db.models import PlanChange
from app.db.models import PlannedSession as PlannedSessionRow
from app.editing.commands import Held
from app.editing.stored import StoredViolation, violation_from_json
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import Environment, Methodology, PhaseName, Sport
from app.planner.benchmarks import session_reason_sentence
from app.planner.doubles import double_days
from app.planner.model import PlannedSession, Reason
from app.planner.store import StoredDrift, row_values, session_values
from app.publishing.decide import sent_by_a_publish
from app.publishing.drift import Answer, Kind
from app.validation.violation import Where
from app.words.door import Sentence


class SessionReason(BaseModel):
    """Why a session is in its week, with its fixed sentence, said of its sport."""

    case: Reason
    sentence: Sentence


# Who made a session as it is: Generate, the athlete by a command (spec 12.1), or the
# coach, whose draft the athlete used (step C4 of the coach).
Origin = Literal["engine", "manual", "coach"]


class SessionBrick(BaseModel):
    """A leg of a brick: the kind of its day's brick, its place from 1 and how many legs
    the brick has."""

    kind: BrickKind
    leg: int
    legs: int


class SessionDouble(BaseModel):
    """One of a double threshold day's sessions: its place, 1 or 2, in time order, and how
    many sessions the day holds, always 2 (double-threshold days, stage 3)."""

    session: int
    sessions: int


# What can differ of an event edited outside: the codes of `app.publishing.drift.FIELDS`,
# in its order.
DriftField = Literal["start", "sport", "title", "text", "indoor", "category"]


class SessionOutside(BaseModel):
    """What the check for outside edits found of a session's event, and the athlete's answer."""

    # `differs`: the event is not as it was sent; `missing`: no event of ours on the
    # calendar in the days read.
    kind: Kind
    # What differs from our event, in a fixed order; empty when missing.
    fields: list[DriftField]
    # Null until the athlete answers.
    answer: Answer | None
    # Whether an answer is taken now: a publish would send the session. A session a
    # publish no longer sends keeps its mark as found and takes no answer.
    takes_answer: bool


def edited_outside(
    row: PlannedSessionRow, found: StoredDrift | None, *, newest: bool, today: date | None
) -> SessionOutside | None:
    """What the check found of the stored session `row` (`found`, None when nothing), as the
    routes answer it on the athlete's `today`; None without a row or without a day.

    `newest` is whether the session is of the newest plan of its week.
    """
    if found is None or today is None:
        return None
    return SessionOutside(
        # The table takes only the two kinds, the codes and the two answers.
        kind=cast(Kind, found.kind),
        fields=[cast(DriftField, one) for one in found.fields],
        answer=cast(Answer | None, found.answer),
        takes_answer=sent_by_a_publish(today, newest=newest, stands=row.stands, day=row.local_date),
    )


class PlanSession(BaseModel):
    """One planned session of a generated week, as a list shows it; its steps are on its page."""

    id: uuid.UUID
    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    seconds: int
    title: Sentence
    sport: Sport
    environment: Environment
    key: bool
    # The index of its template's level from 0; null for a template without levels.
    level: int | None
    load: float
    reason: SessionReason
    # Null for a session that is no leg of a brick.
    brick: SessionBrick | None
    # Null for a session that is not one of a double threshold day's two.
    double: SessionDouble | None
    origin: Origin
    locked: bool
    # True for a session kept and marked, which adds nothing to its week.
    skipped: bool
    # True when a warning of its week names its day and its start.
    warned: bool
    # Null unless the check for outside edits found its event changed or missing.
    edited_outside: SessionOutside | None
    # True for a session the coach wrote, which has no template (step C4 of the coach).
    written: bool


class EditViolation(BaseModel):
    """A rule the week breaks, with its case's fixed sentence."""

    invariant: str
    case: str
    sentence: Sentence
    # Where it is: a day and a session's start ("HH:MM"), each null for a
    # violation of the whole week or of the day.
    day: date | None
    start: str | None
    # Not broken before the change at the same place; always false before it.
    new: bool


def edit_violation(
    where: Where, invariant: str, case: str, sentence: str, new: bool
) -> EditViolation:
    """A violation as the routes answer it, at its place."""
    return EditViolation(
        invariant=invariant,
        case=case,
        sentence=sentence,
        day=where.day,
        start=None if where.start is None else clock_text(where.start),
        new=new,
    )


def stored_violations(stored: Sequence[StoredViolation]) -> list[EditViolation]:
    """The violations stored with a change, in their stored order, as the routes answer them."""
    return [
        edit_violation(one.where, one.invariant, one.case, one.sentence, one.new) for one in stored
    ]


def change_violations(change: PlanChange) -> list[EditViolation]:
    """The violations stored with a change, read back, as the routes answer them. The
    commands' routes and the history's both answer them (step 13 of stage 3)."""
    return stored_violations([violation_from_json(one) for one in change.violations])


def held_row(held: Held, week_id: uuid.UUID) -> PlannedSessionRow:
    """A held session as a row built in memory and never added to the database session,
    so `session_fields` and `brick_of` describe it as they describe a stored one. The
    commands' routes and the history's both build them (step 13 of stage 3)."""
    return PlannedSessionRow(
        id=held.id,
        plan_week_id=week_id,
        **row_values(held.session, held.title),
        origin=held.origin,
        locked=held.locked,
        status=held.status,
    )


def warned(row: PlannedSessionRow, warnings: Iterable[Where]) -> bool:
    """Whether a warning, at one of `warnings`' places, names the session's day and its start.

    A violation of a session, or of a step of it, has the session's day and start
    for its place; one of the whole week or of a day has no start and names no
    session. Two sessions of a day that start at the same time are both named.
    """
    return any(where.day == row.local_date and where.start == row.start_time for where in warnings)


def brick_of(row: PlannedSessionRow, rows: Sequence[PlannedSessionRow]) -> SessionBrick | None:
    """The brick `row` is a leg of, from `rows`, which hold at least the sessions of its day
    in its plan week; None for a session that is no leg.

    The legs are the day's listed ones, a skipped leg included and a deleted one
    not. The kind is that of the day's legs in order of place (`kind_of`).
    Generate stores no day whose legs make no kind, or whose places are not 1 to
    their number, but an edit may leave one (a single leg, a gap in the places,
    a place twice), and such a day answers None rather than fail (step 11 of
    stage 3).
    """
    if row.brick_leg is None:
        return None
    return _brick(
        row.brick_leg,
        [
            # The table takes only the sports the plan knows.
            (one.brick_leg, cast(Sport, one.sport))
            for one in rows
            if one.plan_week_id == row.plan_week_id
            and one.local_date == row.local_date
            and one.brick_leg is not None
            and one.listed
        ],
    )


def _brick(leg: int, legs: Sequence[tuple[int, Sport]]) -> SessionBrick | None:
    """The brick of a leg in place `leg`, from the places and sports of its day's legs, or
    None when their places are not 1 to their number or their sports make no kind
    (`kind_of`). A stored session (`brick_of`) and a session made and not stored
    (`made_session`) both ask it."""
    ordered = sorted(legs, key=lambda one: one[0])
    if [place for place, _ in ordered] != list(range(1, len(ordered) + 1)):
        return None
    kind = kind_of([sport for _, sport in ordered])
    if kind is None:
        return None
    return SessionBrick(kind=kind, leg=leg, legs=len(ordered))


def installed_phase(
    plan: PlanRow, phase: PhaseName, installed: Mapping[str, LoadedMethodology]
) -> Methodology | None:
    """The phase `phase`, merged, of the methodology file `plan` was made with, when that
    file is installed with the hash the plan was made with (the rule the Calendar's
    target uses); None otherwise, since what a double day is depends on the file
    (double-threshold days, stage 3)."""
    loaded = installed.get(plan.methodology_id)
    if loaded is None or loaded.sha256 != plan.methodology_hash:
        return None
    return loaded.phase(phase)


def double_of(
    row: PlannedSessionRow, rows: Sequence[PlannedSessionRow], phase: Methodology | None
) -> SessionDouble | None:
    """The session's place in a double threshold day, from `rows`, which hold at least the
    sessions of its day in its plan week, and `phase`, the week's phase of the plan's file
    (`installed_phase`); None for a session that is not one of a double day's two, and
    for every session when `phase` is None (double-threshold days, stage 3).

    The day is judged by the planner's own rule (`app.planner.doubles.double_days`)
    over the sessions of the day that stand: a skipped or deleted session is in no
    double day, and a day an edit leaves with two threshold sessions is one.
    """
    if phase is None or not row.stands or not row.is_key:
        return None
    # Only key sessions can make a double day, so only they are read back; the
    # session itself first, whether `rows` hold it or not.
    of_day = [row] + [
        one
        for one in rows
        if one.id != row.id
        and one.plan_week_id == row.plan_week_id
        and one.local_date == row.local_date
        and one.stands
        and one.is_key
    ]
    values = session_values(of_day)
    return _place(values[0], double_days(values, phase).get(row.local_date))


def _place(
    session: PlannedSession, found: tuple[PlannedSession, PlannedSession] | None
) -> SessionDouble | None:
    """The place of `session` in its day's double day `found`, or None when it is not one of
    the two (or the day is none)."""
    if found is None:
        return None
    if found[0] is session:
        return SessionDouble(session=1, sessions=2)
    if found[1] is session:
        return SessionDouble(session=2, sessions=2)
    return None


def _reason(template_id: str | None, reason: Reason, sport: Sport) -> SessionReason:
    """Why a session is in its week as an answer says it: its reason as its case, and the
    sentence the planner chooses for it (`app.planner.benchmarks.session_reason_sentence`),
    which is a benchmark ride's own for a session of a benchmark's template and the
    reason's, said of the sport, for any other. A stored session and one made and not
    stored are both said here, so the two cannot differ (follow-up to step B4)."""
    return SessionReason(case=reason, sentence=session_reason_sentence(template_id, reason, sport))


def session_fields(
    row: PlannedSessionRow,
    rows: Sequence[PlannedSessionRow],
    warnings: Sequence[Where],
    phase: Methodology | None,
    outside: SessionOutside | None = None,
) -> dict[str, object]:
    """The stored columns of a session as `PlanSession`'s fields, for it and what extends it;
    `rows` hold at least the sessions of its day in its plan week (`brick_of`,
    `double_of`), `warnings` are the places of its week's warnings (`warned`),
    `phase` is the week's phase of the plan's file as installed (`installed_phase`),
    None where no double day is said, and `outside` what the check for outside edits
    found of it (`edited_outside`), None by default."""
    # The table takes only the sports, environments and reasons the plan knows.
    reason = cast(Reason, row.reason)
    sport = cast(Sport, row.sport)
    return {
        "id": row.id,
        "day": row.local_date,
        "start": clock_text(row.start_time),
        "seconds": row.seconds,
        "title": row.title,
        "sport": sport,
        "environment": cast(Environment, row.environment),
        "key": row.is_key,
        "level": row.level,
        "load": row.planned_load,
        # A ride's sentences are `REASONS`'s; a run's and a swim's say a long run
        # or swim and easy running or swimming (step 10 of stage 3). A benchmark ride
        # says its own, its case still `fill` (follow-up to step B4).
        "reason": _reason(row.template_id, reason, sport),
        "brick": brick_of(row, rows),
        "double": double_of(row, rows, phase),
        # The table takes only the three origins.
        "origin": cast(Origin, row.origin),
        "locked": row.locked,
        # Skipped: listed and not standing.
        "skipped": row.listed and not row.stands,
        "warned": warned(row, warnings),
        "edited_outside": outside,
        # A session the coach wrote has no template (step C4 of the coach; the table's
        # check holds that exactly for the origin `coach`).
        "written": row.template_id is None,
    }


def plan_session(
    row: PlannedSessionRow,
    rows: Sequence[PlannedSessionRow],
    warnings: Sequence[Where],
    phase: Methodology | None,
    outside: SessionOutside | None = None,
) -> PlanSession:
    """A stored session as a list describes it; `rows`, `warnings`, `phase` and `outside`
    as `session_fields` takes them."""
    return PlanSession.model_validate(session_fields(row, rows, warnings, phase, outside))


# --- a session made and not stored (step C3 of the coach) ----------------------------------


class MadeSession(BaseModel):
    """A session of a week made and not stored, as the coach's draft shows it: every field
    of `PlanSession` but its id, which only a stored session has (step C3 of the coach)."""

    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    seconds: int
    title: str
    sport: Sport
    environment: Environment
    key: bool
    # The index of its template's level from 0; null for a template without levels.
    level: int | None
    load: float
    reason: SessionReason
    # Null for a session that is no leg of a brick.
    brick: SessionBrick | None
    # Null for a session that is not one of a double threshold day's two.
    double: SessionDouble | None
    # Always the engine's: nobody has changed a week not stored.
    origin: Origin
    # Always false, for the same reason.
    locked: bool
    skipped: bool
    warned: bool
    # Always null: a session not stored was never published.
    edited_outside: SessionOutside | None
    # False for a week the engine makes from templates; true for a session the coach
    # wrote, which its draft of sessions describes in the same words (step C4 of the coach).
    written: bool


def made_session(
    session: PlannedSession, title: str, sessions: Sequence[PlannedSession], phase: Methodology
) -> MadeSession:
    """A session of a week made, as `plan_session` would describe it once stored, from the
    planner's value and its title; `sessions` hold at least the sessions of its day, for
    its brick and its double day, and `phase` is the week's phase of the file it is made
    with, installed by definition (double-threshold days, stage 3). Generate stores
    such a session made by the engine, not locked and planned (`app.planner.store`),
    so it is described so (step C3 of the coach)."""
    return MadeSession(
        day=session.day,
        start=clock_text(session.start),
        seconds=session.seconds,
        title=title,
        sport=session.sport,
        environment=session.environment,
        key=session.key,
        level=session.level,
        load=session.load,
        reason=_reason(session.template_id, session.reason, session.sport),
        brick=None
        if session.brick is None
        else _brick(
            session.brick,
            [
                (one.brick, one.sport)
                for one in sessions
                if one.day == session.day and one.brick is not None
            ],
        ),
        double=_made_double(session, sessions, phase),
        origin="engine",
        locked=False,
        skipped=False,
        warned=False,
        edited_outside=None,
        written=session.written is not None,
    )


def _made_double(
    session: PlannedSession, sessions: Sequence[PlannedSession], phase: Methodology
) -> SessionDouble | None:
    """The place of a session made and not stored in its day's double threshold day, by
    the same rule as `double_of`; every session of a week made stands."""
    of_day = [one for one in sessions if one.day == session.day]
    return _place(session, double_days(of_day, phase).get(session.day))
