"""A session of a week made from a template of a methodology file (spec 9.2, 10.2).

Pure functions. A key template becomes a key session at one of its levels; a
fill template becomes one easy step of the length the caller chose. Every
target is resolved against the snapshot of the session's day by
`app.planner.targets.resolve` (spec 10.2 item 7), the one function the
validator's `S-TARGET` also uses, and the session's planned load is worked out
from its steps (`app.planner.load`, spec 8.5).

A snapshot without the threshold of one of the template's anchors cannot make
the session: the functions raise ValueError exactly when `can_resolve` is false
(for a key template given a level it has). Whether a fill session's length is
within its template's bounds is the validator's, not checked here.
"""

from collections.abc import Iterator, Sequence
from datetime import date, time

from app.methodology.schema import (
    FillTemplate,
    FtpTarget,
    KeyTemplate,
    LevelRef,
    LthrTarget,
    Repeat,
    Step,
)
from app.planner.load import planned_load
from app.planner.model import (
    Anchor,
    Item,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    StepKind,
)
from app.planner.targets import resolve

Target = FtpTarget | LthrTarget


def _targets(steps: Sequence[Step | Repeat]) -> Iterator[Target]:
    for step in steps:
        if isinstance(step, Repeat):
            yield from _targets(step.steps)
        else:
            yield step.target


def _template_targets(template: KeyTemplate | FillTemplate) -> Iterator[Target]:
    if isinstance(template, KeyTemplate):
        yield from _targets(template.steps)
    else:
        yield template.target


def anchors(template: KeyTemplate | FillTemplate) -> frozenset[Anchor]:
    """The anchors the template's targets use: which thresholds it cannot be made without."""
    return frozenset(target.anchor for target in _template_targets(template))


def _missing(template: KeyTemplate | FillTemplate, snapshot: Snapshot) -> str | None:
    """The first anchor of the template's targets the snapshot has no threshold for."""
    for target in _template_targets(template):
        if resolve(target.anchor, target.range, snapshot) is None:
            return target.anchor
    return None


def can_resolve(template: KeyTemplate | FillTemplate, snapshot: Snapshot) -> bool:
    """Whether the snapshot holds the threshold of every anchor the template's targets use."""
    return _missing(template, snapshot) is None


def _refuse_unresolvable(template: KeyTemplate | FillTemplate, snapshot: Snapshot) -> None:
    anchor = _missing(template, snapshot)
    if anchor is not None:
        raise ValueError(
            f"the template {template.id} has a target against {anchor}, "
            f"and the snapshot holds no {anchor}"
        )


def _step(kind: StepKind, seconds: int, target: Target, snapshot: Snapshot) -> PlannedStep:
    resolved = resolve(target.anchor, target.range, snapshot)
    if resolved is None:
        # Cannot happen: the callers refuse such a snapshot first.
        raise ValueError(f"the snapshot holds no {target.anchor}")
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor=target.anchor,
        fraction=target.range,
        power_equivalent=target.power_equivalent if isinstance(target, LthrTarget) else None,
        resolved=resolved,
    )


def _value(value: int | LevelRef, values: dict[str, int]) -> int:
    return values[value.level] if isinstance(value, LevelRef) else value


def _plain(step: Step, values: dict[str, int], snapshot: Snapshot) -> PlannedStep:
    return _step(step.type, _value(step.duration, values), step.target, snapshot)


def _items(
    steps: Sequence[Step | Repeat], values: dict[str, int], snapshot: Snapshot
) -> tuple[Item, ...]:
    return tuple(
        PlannedRepeat(
            count=_value(step.count, values),
            # A repeat holds plain steps only (spec 9.2).
            steps=tuple(_plain(inner, values, snapshot) for inner in step.steps),
        )
        if isinstance(step, Repeat)
        else _plain(step, values, snapshot)
        for step in steps
    )


def _level_values(template: KeyTemplate, level: int | None) -> dict[str, int]:
    """The counts and durations of the level, refusing a level the template does not have."""
    if template.levels is None:
        if level is not None:
            raise ValueError(f"the template {template.id} has no levels, so it takes no level")
        return {}
    if level is None:
        raise ValueError(f"the template {template.id} has levels, so it needs a level")
    if isinstance(level, bool) or not 0 <= level < len(template.levels):
        raise ValueError(
            f"the template {template.id} has no level {level}: "
            f"its levels run from 0 to {len(template.levels) - 1}"
        )
    return template.level_values(level)


def key_session(
    template: KeyTemplate, level: int | None, *, day: date, start: time, snapshot: Snapshot
) -> PlannedSession:
    """A key session of the template at `level`, the index of one of its levels.

    The steps are the template's, a repeat staying a repeat; a duration or a
    count that names a level takes that level's value. `level` is None exactly
    for a template without levels. Raises ValueError for a level the template
    does not have, and for a snapshot without the threshold of one of the
    template's anchors.
    """
    values = _level_values(template, level)
    _refuse_unresolvable(template, snapshot)
    steps = _items(template.steps, values, snapshot)
    return PlannedSession(
        day=day,
        start=start,
        sport=template.sport,
        environment=template.environment,
        template_id=template.id,
        level=level,
        key=True,
        reason="key",
        category=template.category,
        steps=steps,
        load=planned_load(steps),
        snapshot=snapshot,
    )


def fill_session(
    template: FillTemplate,
    seconds: int,
    *,
    day: date,
    start: time,
    snapshot: Snapshot,
    long: bool = False,
) -> PlannedSession:
    """An easy session of the template: one work step of `seconds` at its target.

    `long` makes it the week's long ride, which is its reason; otherwise it is
    fill. The length is not checked against the template's bounds, which is
    the validator's. Raises ValueError for a snapshot without the target's
    threshold, and for what the model refuses, such as a step of no time.
    """
    _refuse_unresolvable(template, snapshot)
    steps: tuple[Item, ...] = (_step("work", seconds, template.target, snapshot),)
    return PlannedSession(
        day=day,
        start=start,
        sport=template.sport,
        environment=template.environment,
        template_id=template.id,
        level=None,
        key=False,
        reason="long" if long else "fill",
        category="low",
        steps=steps,
        load=planned_load(steps),
        snapshot=snapshot,
    )
