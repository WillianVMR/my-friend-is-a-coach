"""Made-up weeks for the validator's tests: rides, windows, methodologies and contexts.

Every number is invented. The week runs from Monday 23 to Sunday 29 November
2026; the week before it from Monday 16 to Sunday 22. The steps resolve
against an FTP of 250 W and an LTHR of 160 bpm (`tests.planner.plans`), and
a run's and a swim's against a threshold pace of 270 s/km and a CSS of
100 s/100 m (`PACES`); each resolved pair is worked out beside it, so a step
is right unless a test says otherwise.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import date, time, timedelta
from pathlib import Path
from typing import Any

from app.athlete.availability import Limits, Window
from app.athlete.week import week_of
from app.methodology.loader import LoadedMethodology, load_file
from app.methodology.schema import Category, Environment, PhaseName, Sport
from app.planner.model import (
    EventDay,
    Item,
    PlannedSession,
    PlannedStep,
    PlannedWeek,
    Reason,
    Snapshot,
)
from app.validation.violation import Violation
from app.validation.week import WeekContext, validate_week
from tests.methodology.documents import document, three_sports, write
from tests.planner.plans import SNAPSHOT, lthr_step, step

MONDAY = date(2026, 11, 23)
TUESDAY = MONDAY + timedelta(days=1)
WEDNESDAY = MONDAY + timedelta(days=2)
THURSDAY = MONDAY + timedelta(days=3)
FRIDAY = MONDAY + timedelta(days=4)
SATURDAY = MONDAY + timedelta(days=5)
SUNDAY = MONDAY + timedelta(days=6)
DAYS = [MONDAY + timedelta(days=offset) for offset in range(7)]
WEEK = week_of(MONDAY)
# The week before.
BEFORE = [MONDAY - timedelta(days=7 - offset) for offset in range(7)]

HOUR = 3_600

# One window a day, from 05:00 to 23:00, for any sport.
ALL_DAY = Window(start=time(5, 0), end=time(23, 0), sports=None)


def low(seconds: int = HOUR) -> PlannedStep:
    # 0.55 and 0.65 of 250 W: 137.5 -> 138 and 162.5 -> 163. Middle 0.60: low.
    return step(seconds, range=(0.55, 0.65), resolved=(138, 163))


def moderate(seconds: int = HOUR) -> PlannedStep:
    # 0.85 and 0.95 of 250 W: 212.5 -> 213 and 237.5 -> 238. Middle 0.90: moderate.
    return step(seconds, range=(0.85, 0.95), resolved=(213, 238))


def high(seconds: int = HOUR) -> PlannedStep:
    # 1.05 and 1.15 of 250 W: 262.5 -> 263 and 287.5 -> 288. Middle 1.10: high.
    return step(seconds, range=(1.05, 1.15), resolved=(263, 288))


def by_heart_rate(seconds: int = HOUR) -> PlannedStep:
    # 0.70 and 0.80 of 160 bpm: 112 and 128. Middle 0.75: low.
    return lthr_step(seconds)


# The bike's thresholds of `tests.planner.plans`, a threshold pace of 270 s/km
# and a CSS of 100 s/100 m.
PACES = Snapshot(ftp=SNAPSHOT.ftp, lthr=SNAPSHOT.lthr, threshold_pace=270.0, css=100.0)


def run_step(
    seconds: int = HOUR,
    *,
    range: tuple[float, float] = (0.70, 0.80),
    resolved: tuple[int, int] = (338, 386),
) -> PlannedStep:
    """A step against threshold pace; by default an easy one.

    270 / 0.80 = 337.5, a half, up to 338 s/km; 270 / 0.70 = 385.71 -> 386 s/km.
    Middle 0.75 of threshold speed: low.
    """
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="threshold_pace",
        range=range,
        power_equivalent=None,
        resolved=resolved,
    )


def swim_step(
    seconds: int = HOUR,
    *,
    range: tuple[float, float] = (8.0, 12.0),
    resolved: tuple[int, int] = (108, 112),
    metres: int | None = None,
) -> PlannedStep:
    """A step against CSS, by time unless `metres`; by default an easy one.

    100 + 8 = 108 and 100 + 12 = 112 s/100 m. Middle offset 10, above 6: low.
    """
    return PlannedStep(
        kind="work",
        seconds=seconds,
        anchor="css",
        range=range,
        power_equivalent=None,
        resolved=resolved,
        metres=metres,
    )


def _session(
    sport: Sport,
    environment: Environment,
    steps: tuple[Item, ...],
    *,
    day: date,
    start: time,
    key: bool,
    category: Category,
    snapshot: Snapshot,
    reason: Reason | None = None,
) -> PlannedSession:
    return PlannedSession(
        day=day,
        start=start,
        sport=sport,
        environment=environment,
        template_id=f"made_up_{sport}",
        level=None,
        key=key,
        reason=reason if reason is not None else ("key" if key else "fill"),
        category=category,
        steps=steps,
        load=40.0,
        snapshot=snapshot,
    )


def run(
    *steps: Item,
    day: date = WEDNESDAY,
    start: time = time(6, 0),
    key: bool = False,
    reason: Reason | None = None,
    category: Category = "low",
    environment: Environment = "outdoor",
    snapshot: Snapshot = PACES,
) -> PlannedSession:
    """A run of one easy hour outdoors unless told otherwise.

    A key run is there as one (`key`), any other as fill unless `reason` says.
    """
    return _session(
        "run",
        environment,
        steps or (run_step(),),
        day=day,
        start=start,
        key=key,
        category=category,
        snapshot=snapshot,
        reason=reason,
    )


def swim(
    *steps: Item,
    day: date = WEDNESDAY,
    start: time = time(6, 0),
    key: bool = False,
    category: Category = "low",
    environment: Environment = "pool",
    snapshot: Snapshot = PACES,
) -> PlannedSession:
    """A swim of one easy hour in the pool unless told otherwise."""
    return _session(
        "swim",
        environment,
        steps or (swim_step(),),
        day=day,
        start=start,
        key=key,
        category=category,
        snapshot=snapshot,
    )


def ride(
    *steps: Item,
    day: date = WEDNESDAY,
    start: time = time(6, 0),
    key: bool = False,
    reason: Reason | None = None,
    category: Category = "low",
    environment: Environment = "trainer",
    load: float = 40.0,
    snapshot: Snapshot = SNAPSHOT,
) -> PlannedSession:
    """A bike session of one low hour on the trainer unless told otherwise.

    A key session is there as one (`key`), any other as fill unless `reason` says.
    """
    return PlannedSession(
        day=day,
        start=start,
        sport="bike",
        environment=environment,
        template_id="made_up_ride",
        level=None,
        key=key,
        reason=reason if reason is not None else ("key" if key else "fill"),
        category=category,
        steps=steps or (low(),),
        load=load,
        snapshot=snapshot,
    )


def key_ride(day: date, start: time = time(6, 0), **changes: Any) -> PlannedSession:
    """A key session of one high hour on the trainer."""
    return ride(high(), day=day, start=start, key=True, category="high", **changes)


def planned(*sessions: PlannedSession, phase: PhaseName = "build") -> PlannedWeek:
    """The week, in a phase the made-up file does not override unless told otherwise."""
    return PlannedWeek(week=WEEK, phase=phase, sessions=sessions)


def methodology(
    tmp_path: Path, change: Callable[[dict[str, Any]], None] | None = None
) -> LoadedMethodology:
    """The made-up file of `tests.methodology.documents`, changed, loaded."""
    data = document()
    if change is not None:
        change(data)
    return load_file(write(tmp_path, data))


def three_sport_methodology(
    tmp_path: Path, change: Callable[[dict[str, Any]], None] | None = None
) -> LoadedMethodology:
    """The made-up file of three sports of `tests.methodology.documents`, changed, loaded:
    at most 2 key sessions a week, 2 on the bike, 1 run and 1 swim."""
    data = three_sports()
    if change is not None:
        change(data)
    return load_file(write(tmp_path, data))


def set_rule(data: dict[str, Any], rule: str, value: Any = None) -> None:
    """The file's constraint `rule` with `value`; None for value removes it."""
    kept = [one for one in data["constraints"] if one["rule"] != rule]
    if value is not None:
        kept.append({"rule": rule, "value": value} if value is not True else {"rule": rule})
    data["constraints"] = kept


def context(
    loaded: LoadedMethodology,
    *,
    windows: Mapping[date, Sequence[Window]] | None = None,
    limits: Limits | None = None,
    fitness_before: float = 40.0,
    before: Sequence[PlannedSession] = (),
    planned_days: int = 7,
    events: tuple[EventDay, ...] = (),
) -> WeekContext:
    """The week with a window from 05:00 to 23:00 every day unless told otherwise."""
    return WeekContext(
        methodology=loaded,
        windows=windows if windows is not None else {day: [ALL_DAY] for day in DAYS},
        limits=limits
        if limits is not None
        else Limits(max_sessions_per_day=2, weekly_minutes_max=None),
        fitness_before=fitness_before,
        before=before,
        planned_days=planned_days,
        events=events,
    )


def only(found: Sequence[Violation], invariant: str) -> list[Violation]:
    return [one for one in found if one.invariant == invariant]


def measured(found: Sequence[Violation]) -> list[tuple[Any, ...]]:
    """Each violation as (case, measured, bound)."""
    return [(one.case, one.measured, one.bound) for one in found]


def check(week: PlannedWeek, ctx: WeekContext, invariant: str) -> list[tuple[Any, ...]]:
    """The violations of one invariant, each as (case, day, start, measured, bound)."""
    return [
        (one.case, one.where.day, one.where.start, one.measured, one.bound)
        for one in only(validate_week(week, ctx), invariant)
    ]
