"""A plan's distance and the phase as a plan of that distance reads it (long distance, stage 3).

A plan's distance is a named triathlon format or None (`PlanInputs.distance`,
`WeekInputs.distance`): the format of the plan's own A event, when that event is a
triathlon of a named format that some key template of the plan's methodology carries
(`LoadedMethodology.distances`), decided by `app.planner.store.own_distance` alone.
Which key templates a plan takes from a phase's list is
`app.methodology.schema.key_templates_for` alone; `planned_phase` lays that group
over the phase, so that whatever reads a phase's key templates for a
plan (the week builder, the ceilings, the brief's limits, the commands and their
options, what Generate still misses, whether the run's LTHR is read) reads the
plan's group and no other.

Whatever finds a stored session's template by its id reads the phase's whole list
(`LoadedMethodology.phase`), never this: a stored session never loses its template
because a plan's distance changed.

Pure: no table, no clock.
"""

from app.methodology.loader import LoadedMethodology
from app.methodology.schema import (
    NAMED_FORMATS,
    Methodology,
    NamedFormat,
    PhaseName,
    key_templates_for,
)


def hold_distance(distance: object) -> None:
    """Refuse, with a ValueError, a plan's distance that is neither a named triathlon
    format nor None (`PlanInputs.distance`, `WeekInputs.distance`, `Editing.distance`)."""
    if distance is not None and (not isinstance(distance, str) or distance not in NAMED_FORMATS):
        raise ValueError("a plan's distance is a named triathlon format, or none")


def planned_phase(
    methodology: LoadedMethodology, name: PhaseName, distance: NamedFormat | None
) -> Methodology:
    """The merged view of the phase `name` as a plan of `distance` reads it: its key
    templates are those `key_templates_for` gives a plan of that distance, in the file's
    order, and every other block is the phase's own.

    The phase itself, the same object, when the group is the phase's whole list, as on
    every file whose key templates carry no distance: such a plan reads the phase
    exactly as before.
    """
    phase = methodology.phase(name)
    keys = phase.key_sessions
    taken = key_templates_for(keys.templates, distance)
    # The group is always taken from the list in its order, so the same length is the
    # whole list.
    if len(taken) == len(keys.templates):
        return phase
    return phase.model_copy(update={"key_sessions": keys.model_copy(update={"templates": taken})})
