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
    AnyTarget,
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
    Item,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    StepKind,
)
from app.planner.targets import resolve

Target = FtpTarget | LthrTarget

# The plan's model holds no run or swim session yet: a template of another
# sport than the bike is refused here, before any of its steps is read.
# Piece 2 of step 6 of stage 3 replaces this.
NOT_THE_BIKE = "the plan's model holds no run or swim session yet"


def _refuse_another_sport(template: KeyTemplate | FillTemplate) -> None:
    # Piece 2 of step 6 of stage 3 replaces this.
    if template.sport != "bike":
        raise ValueError(f"the template {template.id} is a {template.sport}: {NOT_THE_BIKE}")


def _bike_target(target: AnyTarget) -> Target:
    # Only a bike template reaches a step (`_refuse_another_sport`), and the
    # loader holds a bike template to ftp and lthr. Piece 2 of step 6 of
    # stage 3 replaces this.
    if not isinstance(target, FtpTarget | LthrTarget):
        raise ValueError(f"the plan's model holds no target against {target.anchor} yet")
    return target


def _targets(steps: Sequence[Step | Repeat]) -> Iterator[AnyTarget]:
    for step in steps:
        if isinstance(step, Repeat):
            yield from _targets(step.steps)
        else:
            yield step.target


def _template_targets(template: KeyTemplate | FillTemplate) -> Iterator[AnyTarget]:
    if isinstance(template, KeyTemplate):
        yield from _targets(template.steps)
    else:
        yield template.target


def anchors(template: KeyTemplate | FillTemplate) -> frozenset[str]:
    """The anchors the template's targets use: which thresholds it cannot be made without.

    A run's or a swim's anchors too, though no session of theirs can be made
    yet; piece 2 of step 6 of stage 3 replaces this.
    """
    return frozenset(target.anchor for target in _template_targets(template))


def _missing(template: KeyTemplate | FillTemplate, snapshot: Snapshot) -> str | None:
    """The first anchor of the template's targets the snapshot has no threshold for."""
    for one in _template_targets(template):
        target = _bike_target(one)
        if resolve(target.anchor, target.range, snapshot) is None:
            return target.anchor
    return None


def can_resolve(template: KeyTemplate | FillTemplate, snapshot: Snapshot) -> bool:
    """Whether the snapshot holds the threshold of every anchor the template's targets use.

    False for a template of another sport than the bike, whose session the
    plan's model cannot hold yet; piece 2 of step 6 of stage 3 replaces this.
    """
    if template.sport != "bike":
        return False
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
        range=target.range,
        power_equivalent=target.power_equivalent if isinstance(target, LthrTarget) else None,
        resolved=resolved,
    )


def _value(value: int | LevelRef, values: dict[str, int]) -> int:
    return values[value.level] if isinstance(value, LevelRef) else value


def _plain(step: Step, values: dict[str, int], snapshot: Snapshot) -> PlannedStep:
    if step.duration is None:
        # Only a swim step is measured by distance, and no swim reaches here
        # (`_refuse_another_sport`). Piece 2 of step 6 of stage 3 replaces this.
        raise ValueError("the plan's model holds no step measured by distance yet")
    return _step(step.type, _value(step.duration, values), _bike_target(step.target), snapshot)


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
    template's anchors; first of all, for a template of another sport than
    the bike (piece 2 of step 6 of stage 3 replaces that).
    """
    _refuse_another_sport(template)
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
        load=planned_load(template.sport, steps, snapshot),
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
    threshold, and for what the model refuses, such as a step of no time;
    first of all, for a template of another sport than the bike (piece 2 of
    step 6 of stage 3 replaces that).
    """
    _refuse_another_sport(template)
    _refuse_unresolvable(template, snapshot)
    steps: tuple[Item, ...] = (_step("work", seconds, _bike_target(template.target), snapshot),)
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
        load=planned_load(template.sport, steps, snapshot),
        snapshot=snapshot,
    )
