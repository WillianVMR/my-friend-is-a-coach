"""The phases of a methodology file, laid over its base blocks (spec 9.2 and 10.2).

A file's `phases` may hold `base`, `build`, `peak` and `taper`, each a partial
override of the blocks that shape a week. A phase is merged onto the file as
it was read, and the whole merged file must pass the same model and the same
cross-checks as the file itself, so a bound is declared once and holds in
every phase.
"""

import copy
from collections.abc import Iterator, Mapping
from typing import Any

from pydantic import ValidationError

from app.methodology.errors import Problem, dotted
from app.methodology.primitives import StepCycle
from app.methodology.schema import (
    PHASE_NAMES,
    Methodology,
    PhaseName,
    cross_checks,
    problems_of,
)

# A mapping holding this key names a primitive, such as a load progression.
_PRIMITIVE = "strategy"


def merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """The base with the override laid over it, as new data; neither input changes.

    Mappings are merged key by key, at every depth: a key the override does not
    name keeps the base's value. Anything else, a number, a text or a list, is
    replaced whole, so a phase's `constraints` or `templates` replace the
    base's list. One exception: a mapping of the override that names a
    primitive (one holding `strategy`) is replaced whole too, whether or not
    the strategy differs, since its parameters belong to that strategy alone.
    A phase that names one writes all of its parameters.
    """
    merged = copy.deepcopy(dict(base))
    for key, value in override.items():
        below = merged.get(key)
        if isinstance(value, Mapping) and isinstance(below, Mapping) and _PRIMITIVE not in value:
            merged[key] = merge(below, value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _keep_the_cycle(field: str, value: int) -> str:
    # Why a phase cannot change a length of the file's cycle; `value` is the file's.
    return (
        f"base, build and peak keep the file's {field}, {value}, "
        "so that one cycle runs through them"
    )


def _keeps_the_cycle(phase: Methodology, file: Methodology) -> Iterator[Problem]:
    # Base, build and peak run through one cycle of build and recovery weeks,
    # so they keep its lengths; how much a week climbs or eases may differ. A
    # load progression that is not a step cycle is refused by `cross_checks`.
    ours, theirs = phase.progression.weekly_load, file.progression.weekly_load
    if not isinstance(ours, StepCycle) or not isinstance(theirs, StepCycle):
        return
    for field in ("build_weeks", "recovery_weeks"):
        value: int = getattr(theirs.params, field)
        if getattr(ours.params, field) != value:
            yield Problem(
                dotted(("progression", "weekly_load", "params", field)),
                _keep_the_cycle(field, value),
            )


def _in_phase(name: PhaseName, problem: Problem) -> Problem:
    prefix = f"phases.{name}(merged)"
    return Problem(f"{prefix}.{problem.where}" if problem.where else prefix, problem.reason)


def merged_phases(
    document: Mapping[str, Any], methodology: Methodology
) -> tuple[dict[PhaseName, Methodology], list[Problem]]:
    """Each phase the file has, merged onto the file, and every problem of them.

    `document` is the file as read and `methodology` the base it validated
    into. The phases come in their order, base, build, peak, taper, whatever
    the file's; each problem's path starts `phases.<name>(merged).`.

    Each merged phase is held to the model and to `cross_checks`; base, build
    and peak also keep the file's `build_weeks` and `recovery_weeks`, so that
    one cycle runs through them (their `increase` and `recovery_factor` may
    differ).
    """
    base = {key: value for key, value in document.items() if key != "phases"}
    merged: dict[PhaseName, Methodology] = {}
    problems: list[Problem] = []
    for name in PHASE_NAMES:
        override = methodology.phases.get(name)
        if override is None:
            continue
        # A phase's weeks say how long it lasts: not a block, never merged.
        data = merge(base, override.model_dump(exclude_unset=True, exclude={"weeks"}))
        try:
            phase = Methodology.model_validate(data)
        except ValidationError as invalid:
            problems.extend(_in_phase(name, problem) for problem in problems_of(invalid))
            continue
        found = cross_checks(phase, name)
        if name != "taper":
            found.extend(_keeps_the_cycle(phase, methodology))
        problems.extend(_in_phase(name, problem) for problem in found)
        if not found:
            merged[name] = phase
    return merged, problems
