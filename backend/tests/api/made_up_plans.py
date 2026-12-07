"""Made-up plans stored by hand, for the routes that read generated weeks.

Generate is not asked: each plan, its one phase, its generated week and that
week's sessions are written as `app.planner.store` writes them, so a test
chooses every number and works out what the route answers from the
definition. Every value is invented.
"""

import uuid
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.models import Plan, PlanPhase, PlanWeek
from app.db.models import PlannedSession as PlannedSessionRow
from app.planner.model import Item, PlannedRepeat, PlannedStep, Reason, Snapshot, StepKind
from app.planner.stored import snapshot_to_json, steps_to_json, zones_to_json
from app.planner.zones import time_in_zones
from tests.planner import reference

POLARIZED = "polarized_80_20"
# The SHA-256 of the shipped Polarized file, as a plan made with it stores it.
POLARIZED_HASH = reference.polarized().sha256
# A made-up SHA-256 that is not the Polarized file's.
ANOTHER_HASH = "fedcba9876543210" * 4

FTP = 250.0
LTHR = 160.0
SNAPSHOT = Snapshot(ftp=FTP, lthr=LTHR)


def ftp_step(
    kind: StepKind, seconds: int, range: tuple[float, float], resolved: tuple[int, int]
) -> PlannedStep:
    """A step against FTP; `resolved` is given by the test, worked out by hand."""
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor="ftp",
        range=range,
        power_equivalent=None,
        resolved=resolved,
    )


def lthr_step(
    kind: StepKind,
    seconds: int,
    range: tuple[float, float],
    resolved: tuple[int, int],
    power_equivalent: tuple[float, float] = (0.56, 0.75),
) -> PlannedStep:
    """A step against LTHR; `resolved` is given by the test, worked out by hand."""
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor="lthr",
        range=range,
        power_equivalent=power_equivalent,
        resolved=resolved,
    )


def repeat(count: int, *steps: PlannedStep) -> PlannedRepeat:
    return PlannedRepeat(count=count, steps=steps)


class Made:
    """One planned session to store: its row's values, steps first."""

    def __init__(
        self,
        day: date,
        start: time,
        title: str,
        load: float,
        *steps: Item,
        reason: Reason = "fill",
        environment: str = "trainer",
        level: int | None = 0,
        snapshot: Snapshot = SNAPSHOT,
        sport: str = "bike",
        brick: int | None = None,
    ) -> None:
        self.day = day
        self.start = start
        self.title = title
        self.load = load
        self.steps = steps
        self.reason = reason
        self.environment = environment
        self.level = level
        self.snapshot = snapshot
        self.sport = sport
        # Its place among the legs of its day's brick, or None for no leg.
        self.brick = brick


def store_plan(
    engine: Engine,
    athlete_id: uuid.UUID,
    monday: date,
    sessions: Sequence[Made],
    *,
    made_at: datetime,
    phase: str = "build",
    methodology_hash: str = POLARIZED_HASH,
    parameters: dict[str, Any] | None = None,
) -> list[uuid.UUID]:
    """Store a plan that generated the week from `monday`, with `sessions` in that week.

    Its one phase runs over the week; its copy of the inputs holds only `today`,
    the day of `made_at` in UTC, which nothing here reads beyond the plan's
    weeks, and whatever `parameters` adds. Answers the sessions' ids, in the
    order given.
    """
    with Session(engine) as session, session.begin():
        plan = Plan(
            athlete_id=athlete_id,
            made_at=made_at,
            week_start=monday,
            methodology_id=POLARIZED,
            methodology_hash=methodology_hash,
            parameters={"today": made_at.date().isoformat(), **(parameters or {})},
        )
        session.add(plan)
        session.flush()
        session.add(
            PlanPhase(
                plan_id=plan.id, name=phase, first_day=monday, last_day=monday + timedelta(days=6)
            )
        )
        week = PlanWeek(
            plan_id=plan.id,
            week_start=monday,
            phase=phase,
            kind="build",
            planned_days=7,
            target_load=300.0,
            set_by="progression",
            limited_by="target",
            above_target=False,
        )
        session.add(week)
        session.flush()
        rows = [
            PlannedSessionRow(
                plan_week_id=week.id,
                local_date=one.day,
                start_time=one.start,
                sport=one.sport,
                environment=one.environment,
                template_id="made_up",
                level=one.level,
                title=one.title,
                is_key=one.reason == "key",
                reason=one.reason,
                category="low",
                steps=steps_to_json(one.steps),
                seconds=_seconds(one.steps),
                planned_load=one.load,
                time_in_zones=zones_to_json(time_in_zones(one.steps)),
                snapshot=snapshot_to_json(one.snapshot),
                brick_leg=one.brick,
            )
            for one in sessions
        ]
        session.add_all(rows)
        session.flush()
        return [row.id for row in rows]


def _seconds(items: Sequence[Item]) -> int:
    return sum(
        item.count * sum(step.seconds for step in item.steps)
        if isinstance(item, PlannedRepeat)
        else item.seconds
        for item in items
    )


def edited(engine: Engine, session_id: uuid.UUID | str, **columns: Any) -> None:
    """Set `origin`, `locked` or `status` of a stored session by hand, as a command of
    step 11 of stage 3 would; nothing else writes them yet."""
    with Session(engine) as session, session.begin():
        row = session.get_one(PlannedSessionRow, uuid.UUID(str(session_id)))
        for name, value in columns.items():
            setattr(row, name, value)
