"""The phases of a methodology file, laid over its base blocks (spec 9.2 and 10.2).

A file's `phases` may hold `base`, `build`, `peak` and `taper`, each a partial
override of the blocks that shape a week. A phase is merged onto the file as
it was read, and the whole merged file must pass the same model and the same
cross-checks as the file itself, so a bound is declared once and holds in
every phase.
"""

import copy
from collections.abc import Mapping
from typing import Any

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
