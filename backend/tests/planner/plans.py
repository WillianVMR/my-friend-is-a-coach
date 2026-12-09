"""Made-up pieces of a plan for the tests: steps, repeats and sessions with plain defaults.

Every number is invented. An FTP of 250 W and an LTHR of 160 bpm stand in for
an athlete's thresholds; the resolved numbers of a step are whatever a test
gives, since the model does not work them out.
"""

from datetime import date, time

from app.planner.model import (
    Anchor,
    Item,
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Reason,
    Snapshot,
    StepKind,
)

FTP = 250.0
LTHR = 160.0
SNAPSHOT = Snapshot(ftp=FTP, lthr=LTHR)

# A Wednesday, in a week that runs from Monday 23 to Sunday 29 November 2026.
DAY = date(2026, 11, 25)


def step(
    seconds: int = 600,
    *,
    kind: StepKind = "work",
    anchor: Anchor = "ftp",
    range: tuple[float, float] = (0.55, 0.65),
    power_equivalent: tuple[float, float] | None = None,
    resolved: tuple[int, int] = (138, 163),
    hr_ceiling: PlannedHrCeiling | None = None,
) -> PlannedStep:
    """A step at an FTP target unless told otherwise; an lthr one needs its power equivalent."""
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor=anchor,
        range=range,
        power_equivalent=power_equivalent,
        resolved=resolved,
        hr_ceiling=hr_ceiling,
    )


def lthr_step(
    seconds: int = 600,
    *,
    range: tuple[float, float] = (0.70, 0.80),
    power_equivalent: tuple[float, float] = (0.55, 0.65),
    resolved: tuple[int, int] = (112, 128),
) -> PlannedStep:
    return step(
        seconds,
        anchor="lthr",
        range=range,
        power_equivalent=power_equivalent,
        resolved=resolved,
    )


def repeat(count: int, *steps: PlannedStep) -> PlannedRepeat:
    return PlannedRepeat(count=count, steps=steps)


def session(
    *steps: Item,
    day: date = DAY,
    start: time = time(18, 0),
    key: bool = False,
    reason: Reason | None = None,
    level: int | None = None,
    load: float = 40.0,
    snapshot: Snapshot = SNAPSHOT,
) -> PlannedSession:
    """An easy ride on the trainer, of one ten-minute step unless steps are given.

    A key session is there as one (`key`), any other as fill unless `reason` says.
    """
    return PlannedSession(
        day=day,
        start=start,
        sport="bike",
        environment="trainer",
        template_id="easy_ride",
        level=level,
        key=key,
        reason=reason if reason is not None else ("key" if key else "fill"),
        category="low",
        steps=steps or (step(),),
        load=load,
        snapshot=snapshot,
    )
