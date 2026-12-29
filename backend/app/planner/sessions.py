"""A session of a week made from a template of a methodology file (spec 9.2, 10.2).

Pure functions. A key template becomes a key session at one of its levels; a
fill template becomes one easy step of the length the caller chose. A ride, a
run or a swim alike. Every target is resolved against the snapshot of the
session's day by `app.planner.targets.resolve` (spec 10.2 item 7), the one
function the validator's `S-TARGET` also uses, and the session's planned load
is worked out from its steps by its sport (`app.planner.load`, spec 8.5).

A swim step measured by distance keeps its metres, and its seconds are the time
it takes at the middle of its offsets from the CSS
(`app.planner.targets.seconds_by_distance`).

A key template with a heart rate ceiling (spec 9.5) gives every `work` step of
its session, inside a repeat or not, a `PlannedHrCeiling`: its beats below the
LTHR of the session's sport and, when the snapshot holds that LTHR, the ceiling
in beats per minute (`app.planner.targets.hr_ceiling_beats`); None otherwise. A
ceiling never makes a session impossible, and a fill session never has one.

A snapshot that cannot make the session is refused: one without the threshold
of one of the template's anchors, a target against CSS whose pace at the middle
of its range is not above zero, or a step by distance that would last less than
a second. The functions raise ValueError exactly when `can_resolve` is false
(for a key template given a level it has). Whether a fill session's length is
within its template's bounds is the validator's, not checked here.
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import replace
from datetime import date, time

from app.methodology.benchmark_rides import Benchmark
from app.methodology.schema import (
    AnyTarget,
    Category,
    CssTarget,
    FillTemplate,
    HrCeiling,
    KeyTemplate,
    LevelRef,
    LthrTarget,
    Repeat,
    Sport,
    Step,
)
from app.methodology.threshold_tests import ThresholdTest
from app.planner.load import planned_load
from app.planner.model import (
    Anchor,
    Item,
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    StepKind,
    flat_steps,
)
from app.planner.targets import hr_ceiling_beats, resolve, seconds_by_distance
from app.planner.zones import zone_of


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


def _by_distance(steps: Sequence[Step | Repeat]) -> Iterator[tuple[int, AnyTarget]]:
    """The metres and the target of every step measured by distance."""
    for step in steps:
        if isinstance(step, Repeat):
            yield from _by_distance(step.steps)
        elif step.distance_m is not None:
            yield step.distance_m, step.target


def anchors(template: KeyTemplate | FillTemplate) -> frozenset[Anchor]:
    """The anchors the template's targets use: which thresholds it cannot be made without."""
    return frozenset(target.anchor for target in _template_targets(template))


def _middle(target: AnyTarget) -> float:
    low, high = target.range
    return (low + high) / 2


def _why_not_targets(
    what: str,
    targets: Iterable[AnyTarget],
    by_distance: Iterable[tuple[int, AnyTarget]],
    snapshot: Snapshot,
) -> str | None:
    """Why the snapshot cannot make a session of `what` (a template or a test, named for the
    message) from its targets and its steps by distance, or None when it can.

    Target by target, in their order: the first whose anchor has no threshold in
    the snapshot, or, against CSS, whose pace at the middle of its range is not
    above zero; then the first step by distance that would last less than a
    second.
    """
    for target in targets:
        if resolve(target.anchor, target.range, snapshot) is None:
            return (
                f"{what} has a target against {target.anchor}, "
                f"and the snapshot holds no {target.anchor}"
            )
        if (
            isinstance(target, CssTarget)
            and snapshot.css is not None
            and not snapshot.css + _middle(target) > 0
        ):
            return (
                f"{what} has a target against css "
                "with no pace above zero at the middle of its range"
            )
    if snapshot.css is not None:
        for metres, target in by_distance:
            if seconds_by_distance(metres, target.range, snapshot.css) < 1:
                return f"{what} has a step by distance that would last less than a second"
    return None


def _why_not(template: KeyTemplate | FillTemplate, snapshot: Snapshot) -> str | None:
    """Why the snapshot cannot make a session of the template, or None when it can
    (`_why_not_targets`; a fill template has no step by distance)."""
    return _why_not_targets(
        f"the template {template.id}",
        _template_targets(template),
        _by_distance(template.steps) if isinstance(template, KeyTemplate) else (),
        snapshot,
    )


def can_resolve(template: KeyTemplate | FillTemplate, snapshot: Snapshot) -> bool:
    """Whether the snapshot can make a session of the template.

    True exactly when every target's anchor has its threshold in the snapshot;
    every target against CSS has a pace above zero at the middle of its range,
    CSS + the middle of its offsets; and every step by distance lasts at least
    one second at that pace.
    """
    return _why_not(template, snapshot) is None


def _refuse_unresolvable(template: KeyTemplate | FillTemplate, snapshot: Snapshot) -> None:
    reason = _why_not(template, snapshot)
    if reason is not None:
        raise ValueError(reason)


def _step(
    kind: StepKind,
    seconds: int,
    target: AnyTarget,
    snapshot: Snapshot,
    metres: int | None = None,
    hr_ceiling: PlannedHrCeiling | None = None,
) -> PlannedStep:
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
        metres=metres,
        hr_ceiling=hr_ceiling if kind == "work" else None,
    )


def _value(value: int | LevelRef, values: dict[str, int]) -> int:
    return values[value.level] if isinstance(value, LevelRef) else value


def _plain(
    step: Step,
    values: dict[str, int],
    snapshot: Snapshot,
    hr_ceiling: PlannedHrCeiling | None = None,
) -> PlannedStep:
    # `hr_ceiling` is the session's, held on its work steps alone (`_step`).
    if step.distance_m is not None:
        if snapshot.css is None:
            # Cannot happen: only a swim step is by distance, against CSS, and the
            # callers refuse a snapshot without one first.
            raise ValueError("the snapshot holds no css")
        seconds = seconds_by_distance(step.distance_m, step.target.range, snapshot.css)
        return _step(
            step.type,
            seconds,
            step.target,
            snapshot,
            metres=step.distance_m,
            hr_ceiling=hr_ceiling,
        )
    if step.duration is None:
        # Cannot happen: a step of a file has a duration or a distance_m.
        raise ValueError("a step has a duration or a distance_m")
    return _step(
        step.type, _value(step.duration, values), step.target, snapshot, hr_ceiling=hr_ceiling
    )


def _items(
    steps: Sequence[Step | Repeat],
    values: dict[str, int],
    snapshot: Snapshot,
    hr_ceiling: PlannedHrCeiling | None = None,
) -> tuple[Item, ...]:
    return tuple(
        PlannedRepeat(
            count=_value(step.count, values),
            # A repeat holds plain steps only (spec 9.2).
            steps=tuple(_plain(inner, values, snapshot, hr_ceiling) for inner in step.steps),
        )
        if isinstance(step, Repeat)
        else _plain(step, values, snapshot, hr_ceiling)
        for step in steps
    )


def _hr_ceiling(template: KeyTemplate, snapshot: Snapshot) -> PlannedHrCeiling | None:
    """The heart rate ceiling the template holds its work steps to, against the snapshot,
    or None for a template without one."""
    ceiling: HrCeiling | None = template.hr_ceiling
    if ceiling is None:
        return None
    return PlannedHrCeiling(
        below_lthr=ceiling.below_lthr,
        beats=hr_ceiling_beats(template.sport, ceiling.below_lthr, snapshot),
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
    count that names a level takes that level's value; a step by distance
    keeps its metres and takes the seconds of its distance at its pace.
    `level` is None exactly for a template without levels. A template with a
    heart rate ceiling gives it to every work step (`_hr_ceiling`), with its
    beats None when the snapshot holds no LTHR of the sport. Raises ValueError
    for a level the template does not have, and for a snapshot that cannot
    make the session (`can_resolve`).
    """
    values = _level_values(template, level)
    _refuse_unresolvable(template, snapshot)
    steps = _items(template.steps, values, snapshot, _hr_ceiling(template, snapshot))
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
    brick: int | None = None,
) -> PlannedSession:
    """An easy session of the template: one work step of `seconds` at its target.

    A ride, a run or a swim alike. `long` makes it the week's long session,
    which is its reason; otherwise it is fill. `brick` is its place among the
    legs of its day's brick, or None, the default, for a session that is no
    leg. The length is not checked against the template's bounds, which is the
    validator's. Raises ValueError for a snapshot that cannot make the session
    (`can_resolve`), and for what the model refuses, such as a step of no time.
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
        load=planned_load(template.sport, steps, snapshot),
        snapshot=snapshot,
        brick=brick,
    )


# --- a threshold test (step 16 of stage 3, part 2) -----------------------------------------

# A test session's category, fixed here: a test is all out, and never `moderate`, so it is
# never a threshold session of a double day (`app.planner.doubles.is_threshold`).
TEST_CATEGORY: Category = "high"


def _why_not_test(test: ThresholdTest, snapshot: Snapshot) -> str | None:
    """Why the snapshot cannot make the test's session, or None when it can: the rule of a
    template (`_why_not_targets`) read from the test's own steps."""
    return _why_not_targets(
        f"the test {test.id}", _targets(test.steps), _by_distance(test.steps), snapshot
    )


def can_make_test(test: ThresholdTest, snapshot: Snapshot) -> bool:
    """Whether the snapshot can make the test's session: what `can_resolve` asks of a key
    template, asked of the test's steps (its targets are all against its own marker)."""
    return _why_not_test(test, snapshot) is None


def test_session(
    test: ThresholdTest, *, day: date, start: time, snapshot: Snapshot
) -> PlannedSession:
    """The session of a threshold test (`app.methodology.threshold_tests`): a key session.

    Its steps are made as a key template's are (`_items`), with no level values,
    since a test has no levels, and no heart rate ceiling; its template is the
    test's id, its level None, its reason `key`, its category `TEST_CATEGORY`,
    its sport and environment the test's, and its load worked out from its steps
    by its sport (`planned_load`). Raises ValueError exactly when `can_make_test`
    is false.
    """
    reason = _why_not_test(test, snapshot)
    if reason is not None:
        raise ValueError(reason)
    steps = _items(test.steps, {}, snapshot)
    return PlannedSession(
        day=day,
        start=start,
        sport=test.sport,
        environment=test.environment,
        template_id=test.id,
        level=None,
        key=True,
        reason="key",
        category=TEST_CATEGORY,
        steps=steps,
        load=planned_load(test.sport, steps, snapshot),
        snapshot=snapshot,
    )


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_session.__test__ = False  # type: ignore[attr-defined]


# --- a benchmark ride (step B2) ------------------------------------------------------------


def benchmark_session(
    benchmark: Benchmark, snapshot: Snapshot, *, day: date, start: time
) -> PlannedSession:
    """The session of a benchmark ride (`app.methodology.benchmark_rides`): an easy session.

    Its steps are made as a key template's are (`_items`), with no level values, since a
    benchmark has no levels, and no heart rate ceiling; its template is the benchmark's
    id, its level None, it is not key, its reason is `fill` and its category the
    zone of its one work step (`zone_of`), which is the planner's own rule for a session's
    steps (`app.planner.written.category_of`), low for the one that ships.

    `snapshot` holds the FTP of the athlete's series in place of the week's: the caller
    puts it there. The session keeps that snapshot, so from then on nothing reads the
    series again to show it, check it or publish it. Raises ValueError for a snapshot
    without an FTP.
    """
    reason = _why_not_targets(
        f"the benchmark {benchmark.id}", _targets(benchmark.steps), (), snapshot
    )
    if reason is not None:
        raise ValueError(reason)
    steps = _items(benchmark.steps, {}, snapshot)
    return PlannedSession(
        day=day,
        start=start,
        sport=benchmark.sport,
        environment=benchmark.environment,
        template_id=benchmark.id,
        level=None,
        key=False,
        reason="fill",
        category=zone_of(benchmark.steady.target.anchor, benchmark.steady.target.range),
        steps=steps,
        load=planned_load(benchmark.sport, steps, snapshot),
        snapshot=snapshot,
    )


# --- a session set on other thresholds (step 14 of stage 3) --------------------------------


def _why_not_set(session: PlannedSession, snapshot: Snapshot) -> str | None:
    """Why the snapshot cannot set the session on its thresholds, or None when it can: the
    conditions of `_why_not`, read from the session's own steps in place of a template's.

    Step by step, in the order done: the first whose anchor has no threshold in the
    snapshot, or, against CSS, whose pace at the middle of its range is not above zero;
    then the first step by distance that would last less than a second.
    """
    steps = flat_steps(session.steps)
    for step in steps:
        if resolve(step.anchor, step.range, snapshot) is None:
            return (
                f"the session has a step against {step.anchor}, "
                f"and the snapshot holds no {step.anchor}"
            )
        low, high = step.range
        if (
            step.anchor == "css"
            and snapshot.css is not None
            and not snapshot.css + (low + high) / 2 > 0
        ):
            return "the session has a step against css with no pace above zero"
    if snapshot.css is not None:
        for step in steps:
            if (
                step.metres is not None
                and seconds_by_distance(step.metres, step.range, snapshot.css) < 1
            ):
                return "the session has a step by distance that would last less than a second"
    return None


def can_set(session: PlannedSession, snapshot: Snapshot) -> bool:
    """Whether `on_thresholds` can set the session on the snapshot's thresholds.

    True exactly when every step's anchor has its threshold in the snapshot; every step
    against CSS has a pace above zero at the middle of its range; and every step by
    distance lasts at least one second at that pace: what `can_resolve` asks of the
    session's template, read from the session's own steps.
    """
    return _why_not_set(session, snapshot) is None


def _set_step(step: PlannedStep, snapshot: Snapshot, sport: Sport) -> PlannedStep:
    # `sport` is the session's: a heart rate ceiling reads the LTHR of that sport.
    resolved = resolve(step.anchor, step.range, snapshot)
    if resolved is None:
        # Cannot happen: `on_thresholds` refuses such a snapshot first.
        raise ValueError(f"the snapshot holds no {step.anchor}")
    seconds = step.seconds
    if step.metres is not None:
        if snapshot.css is None:
            # Cannot happen: a step by distance is against CSS, refused first without one.
            raise ValueError("the snapshot holds no css")
        seconds = seconds_by_distance(step.metres, step.range, snapshot.css)
    ceiling = step.hr_ceiling
    if ceiling is not None:
        # The ceiling's beats below LTHR stay; its beats follow the snapshot's LTHR of
        # the session's sport (the Norwegian step of stage 3), None without one.
        ceiling = PlannedHrCeiling(
            below_lthr=ceiling.below_lthr,
            beats=hr_ceiling_beats(sport, ceiling.below_lthr, snapshot),
        )
    return replace(step, seconds=seconds, resolved=resolved, hr_ceiling=ceiling)


def on_thresholds(session: PlannedSession, snapshot: Snapshot) -> PlannedSession:
    """The same session set on the snapshot's thresholds (`ApplyThreshold`, step 14 of
    stage 3).

    Every step, inside a repeat too, has its target resolved against the snapshot
    (`resolve`); a step measured in metres takes the seconds of its distance at its pace
    (`seconds_by_distance`); the planned load is worked out anew from the steps
    (`planned_load`); and the snapshot is the session's. Everything else stays: the day,
    the start, the sport, the environment, the template, the level, the key flag, the
    reason, the category, each step's kind, anchor, range, power equivalent and metres,
    a repeat's count and the place in a brick. A step's heart rate ceiling keeps its
    beats below LTHR and has its beats worked out anew against the snapshot's LTHR of
    the session's sport (`hr_ceiling_beats`, None without one); a step without one stays
    without, and a ceiling never stops a session being set (the Norwegian step of stage
    3, brought in line by step 14 of stage 3). A session made from a template on one
    snapshot and set on another is the session made from it on the other (a property
    holds it). Nothing is rounded here. Raises ValueError exactly when `can_set` is
    false.
    """
    reason = _why_not_set(session, snapshot)
    if reason is not None:
        raise ValueError(reason)
    steps: tuple[Item, ...] = tuple(
        PlannedRepeat(
            count=item.count,
            steps=tuple(_set_step(one, snapshot, session.sport) for one in item.steps),
        )
        if isinstance(item, PlannedRepeat)
        else _set_step(item, snapshot, session.sport)
        for item in session.steps
    )
    return replace(
        session,
        steps=steps,
        load=planned_load(session.sport, steps, snapshot),
        snapshot=snapshot,
    )
