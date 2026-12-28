"""Where each work step stands in its session's plan (`app.adaptation.measured.work_places`),
each expected place counted by hand."""

from app.adaptation.measured import WorkPlace, work_places, work_steps
from app.planner.model import Item, PlannedRepeat, PlannedStep, StepKind


def step(kind: StepKind, seconds: int = 4) -> PlannedStep:
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor="ftp",
        range=(0.8, 0.88),
        power_equivalent=None,
        resolved=(200, 220),
    )


def repeat(count: int, *steps: PlannedStep) -> PlannedRepeat:
    return PlannedRepeat(count=count, steps=steps)


ALONE = WorkPlace(block=None, number=None, of=None, part=None)


def places(*items: Item) -> list[tuple[int | None, int | None, int | None, int | None]]:
    """block, number, of, part of each work step."""
    found = work_places(items)
    assert len(found) == len(work_steps(items))
    return [(one.block, one.number, one.of, one.part) for one in found]


def test_two_blocks_with_a_lone_work_step_between_them() -> None:
    assert places(
        step("warmup"),
        repeat(3, step("work"), step("recovery")),
        step("work"),
        repeat(2, step("work"), step("recovery")),
        step("cooldown"),
    ) == [
        (1, 1, 3, 1),
        (1, 2, 3, 1),
        (1, 3, 3, 1),
        (None, None, None, None),
        (2, 1, 2, 1),
        (2, 2, 2, 1),
    ]


def test_a_block_with_two_work_steps_an_iteration() -> None:
    assert places(repeat(3, step("work", 5), step("recovery"), step("work", 3))) == [
        (1, 1, 6, 1),
        (1, 2, 6, 2),
        (1, 3, 6, 1),
        (1, 4, 6, 2),
        (1, 5, 6, 1),
        (1, 6, 6, 2),
    ]


def test_a_block_with_no_work_step_is_not_counted() -> None:
    assert places(
        repeat(2, step("warmup"), step("recovery")),
        repeat(1, step("work")),
    ) == [(1, 1, 1, 1)]


def test_a_session_with_no_repeat() -> None:
    assert work_places((step("warmup"), step("work"), step("work"))) == (ALONE, ALONE)
    assert work_places((step("warmup"),)) == ()
