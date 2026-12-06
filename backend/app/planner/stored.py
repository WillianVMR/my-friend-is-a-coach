"""The stored form of a plan, as plain JSON (step 11 of stage 2, spec 6).

Pure functions between the values in memory and what a JSON column holds:
dicts, lists, strings, numbers, booleans and None, with nothing lost. A
`*_from_json` refuses, with a ValueError, any shape it does not know rather
than guess: a key missing or one too many, a number that is not one, a whole
number given as a float. What the constructors of the plan refuse
(`app.planner.model`) is a ValueError too.

`parameters` is the copy of the inputs a plan was made from (`plan.parameters`
in spec 6). It is read back by `same_inputs`, which compares two copies; by
`app.planner.store`, which reads `first_position` and `event` of the plan of
the week before to place the week in the cycle; and by `app.api.plan`, which
reads `today`, `event`, `snapshot`, `reference_load`, `fitness` and
`series_last_day` to say when and from what a plan was made.
"""

import math
from collections.abc import Iterable, Mapping
from typing import Any, get_args

from app.athlete.availability import WEEKDAYS, to_stored
from app.planner.model import (
    Anchor,
    Item,
    PlannedRepeat,
    PlannedStep,
    Snapshot,
    StepKind,
)
from app.planner.plan import MadePlan
from app.planner.zones import ZONES, TimeInZones

# The version of the shape of `parameters`.
PARAMETERS_VERSION = 1

# The fields of `parameters` that do not count in `same_inputs`: no number of
# the plan follows from them once the others are read (a ruling of the planner
# of step 11).
NOT_COMPARED = frozenset({"today", "series_last_day"})

_STEP_KEYS = frozenset({"kind", "seconds", "anchor", "fraction", "power_equivalent", "resolved"})
_REPEAT_KEYS = frozenset({"repeat", "steps"})
_SNAPSHOT_KEYS = frozenset({"ftp", "lthr"})
_ZONE_KEYS = frozenset(ZONES)

# Text read back, to the names it stands for.
_KINDS: dict[str, StepKind] = {one: one for one in get_args(StepKind)}
# The anchors the stored form holds so far: the bike's. A run's and a swim's
# step, and a snapshot with a threshold pace or a CSS, are refused on the way in
# rather than dropped. Piece 4 of step 6 of stage 3 replaces this.
_ANCHORS: dict[str, Anchor] = {"ftp": "ftp", "lthr": "lthr"}
NOT_STORED_YET = "the stored form of a plan holds only the bike's steps and thresholds so far"


def _shaped(data: Any, keys: frozenset[str], what: str) -> Mapping[str, Any]:
    """`data` when it is a mapping of exactly `keys`; otherwise a ValueError."""
    if not isinstance(data, Mapping) or set(data) != keys:
        raise ValueError(f"{what} is stored with exactly the keys {sorted(keys)}")
    return data


def _whole(value: Any, what: str) -> int:
    # True is an int to Python, and 600.0 is not a whole number as stored.
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{what} is stored as a whole number")
    return value


def _number(value: Any, what: str) -> float:
    if not isinstance(value, int | float) or isinstance(value, bool) or not math.isfinite(value):
        raise ValueError(f"{what} is stored as a finite number")
    return float(value)


def _pair(value: Any, what: str) -> list[Any]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{what} is stored as a list of two")
    return value


# --- steps --------------------------------------------------------------------------------


def _step_to_json(one: PlannedStep) -> dict[str, Any]:
    # Piece 4 of step 6 of stage 3 replaces this.
    if one.anchor not in _ANCHORS or one.metres is not None:
        raise ValueError(NOT_STORED_YET)
    return {
        "kind": one.kind,
        "seconds": one.seconds,
        "anchor": one.anchor,
        "fraction": list(one.range),
        "power_equivalent": None if one.power_equivalent is None else list(one.power_equivalent),
        "resolved": list(one.resolved),
    }


def steps_to_json(items: Iterable[Item]) -> list[dict[str, Any]]:
    """A session's steps as stored: a step as `{"kind", "seconds", "anchor", "fraction",
    "power_equivalent", "resolved"}`, each range a list of its low and high end and
    `power_equivalent` null at an FTP, and a repeat as `{"repeat": count, "steps": [...]}`.

    Raises ValueError for a step against threshold pace or CSS, or measured in
    metres, which the stored form does not hold yet (piece 4 of step 6 of stage
    3 replaces that)."""
    return [
        {"repeat": one.count, "steps": [_step_to_json(each) for each in one.steps]}
        if isinstance(one, PlannedRepeat)
        else _step_to_json(one)
        for one in items
    ]


def _fractions(value: Any, what: str) -> tuple[float, float]:
    low, high = _pair(value, what)
    return _number(low, what), _number(high, what)


def _step_from_json(data: Any) -> PlannedStep:
    stored = _shaped(data, _STEP_KEYS, "a step")
    kind, anchor = stored["kind"], stored["anchor"]
    if not isinstance(kind, str) or kind not in _KINDS:
        raise ValueError("a step's kind is warmup, work, recovery or cooldown")
    if not isinstance(anchor, str) or anchor not in _ANCHORS:
        raise ValueError("a step's anchor is ftp or lthr")
    equivalent = stored["power_equivalent"]
    low, high = _pair(stored["resolved"], "a step's resolved numbers")
    return PlannedStep(
        kind=_KINDS[kind],
        seconds=_whole(stored["seconds"], "a step's seconds"),
        anchor=_ANCHORS[anchor],
        range=_fractions(stored["fraction"], "a step's fraction"),
        power_equivalent=None
        if equivalent is None
        else _fractions(equivalent, "a step's power equivalent"),
        resolved=(
            _whole(low, "a step's resolved number"),
            _whole(high, "a step's resolved number"),
        ),
    )


def steps_from_json(data: Any) -> tuple[Item, ...]:
    """A session's steps from what `steps_to_json` stored; a ValueError for any other
    shape. A repeat holds steps only."""
    if not isinstance(data, list):
        raise ValueError("a session's steps are stored as a list")
    items: list[Item] = []
    for one in data:
        if isinstance(one, Mapping) and "repeat" in one:
            repeat = _shaped(one, _REPEAT_KEYS, "a repeat")
            steps = repeat["steps"]
            if not isinstance(steps, list):
                raise ValueError("a repeat's steps are stored as a list")
            items.append(
                PlannedRepeat(
                    count=_whole(repeat["repeat"], "a repeat's count"),
                    steps=tuple(_step_from_json(each) for each in steps),
                )
            )
        else:
            items.append(_step_from_json(one))
    return tuple(items)


# --- snapshots and zones --------------------------------------------------------------------


def snapshot_to_json(snapshot: Snapshot) -> dict[str, Any]:
    """The thresholds a session was resolved against: `{"ftp": ..., "lthr": ...}`, null
    for one there was none of.

    Raises ValueError for a snapshot that holds a threshold pace or a CSS, which
    the stored form does not hold yet (piece 4 of step 6 of stage 3 replaces
    that)."""
    # Piece 4 of step 6 of stage 3 replaces this.
    if snapshot.threshold_pace is not None or snapshot.css is not None:
        raise ValueError(NOT_STORED_YET)
    return {"ftp": snapshot.ftp, "lthr": snapshot.lthr}


def snapshot_from_json(data: Any) -> Snapshot:
    """A snapshot from what `snapshot_to_json` stored; a ValueError for any other shape."""
    stored = _shaped(data, _SNAPSHOT_KEYS, "a snapshot")
    ftp, lthr = stored["ftp"], stored["lthr"]
    return Snapshot(
        ftp=None if ftp is None else _number(ftp, "a snapshot's ftp"),
        lthr=None if lthr is None else _number(lthr, "a snapshot's lthr"),
    )


def zones_to_json(zones: TimeInZones) -> dict[str, int]:
    """Seconds in each zone: `{"low", "moderate", "high"}`."""
    return {zone: zones.seconds(zone) for zone in ZONES}


def zones_from_json(data: Any) -> TimeInZones:
    """Time in zones from what `zones_to_json` stored: whole seconds from zero, or a
    ValueError."""
    stored = _shaped(data, _ZONE_KEYS, "the time in zones")
    seconds = {zone: _whole(stored[zone], "the seconds of a zone") for zone in ZONES}
    if any(value < 0 for value in seconds.values()):
        raise ValueError("the seconds of a zone are from zero")
    return TimeInZones(low=seconds["low"], moderate=seconds["moderate"], high=seconds["high"])


# --- parameters -------------------------------------------------------------------------------


def parameters(made: MadePlan) -> dict[str, Any]:
    """The copy of the inputs the plan was made from (spec 6, `plan.parameters`).

    Dates as ISO text. The weekly template by weekday, every weekday from
    Monday, and the generated week's seven days by date, each window as a
    single day's windows are stored (`to_stored`). `first_position` and the
    ceilings by phase are what the plan worked out from the inputs.

    `before` is null without a week before, otherwise the stored plan it comes
    from and its place in the cycle: `{"plan": ..., "position": ...}`. Its
    sessions are not copied: a stored plan is never changed, so the plan named
    says which they are.
    """
    inputs = made.inputs
    event = inputs.event
    before = inputs.before
    return {
        "version": PARAMETERS_VERSION,
        "today": inputs.today.isoformat(),
        "week_start": inputs.week.first_day.isoformat(),
        "event": None if event is None else {"name": event.name, "day": event.day.isoformat()},
        "template": {day: to_stored(inputs.template.get(day, ())) for day in WEEKDAYS},
        "windows": {
            day.isoformat(): to_stored(inputs.windows.get(day, ())) for day in inputs.week.days
        },
        "limits": {
            "max_sessions_per_day": inputs.limits.max_sessions_per_day,
            "weekly_minutes_max": inputs.limits.weekly_minutes_max,
        },
        "preferences": {
            "long_ride_day": inputs.preferences.long_ride_day,
            "rest_day": inputs.preferences.rest_day,
            "easy_rides": inputs.preferences.easy_rides,
        },
        "snapshot": snapshot_to_json(inputs.snapshot),
        "levels": dict(sorted(inputs.levels.items())),
        "reference_load": inputs.reference_load,
        "fitness": inputs.fitness,
        "series_last_day": None
        if inputs.series_last_day is None
        else inputs.series_last_day.isoformat(),
        "first_position": made.first_position,
        "ceilings": dict(made.ceilings),
        "before": None if before is None else {"plan": before.plan, "position": before.position},
    }


def same_inputs(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    """Whether two copies of `parameters` would make the same plan: equal in every field
    but `today` and `series_last_day` (`NOT_COMPARED`).

    Decided by the athlete on 2026-12-04: the same plan twice writes nothing.
    That those two fields do not count is a ruling: no number follows from them
    once the others are read. A field one copy has and the other lacks differs.
    """

    def compared(copy: Mapping[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in copy.items() if key not in NOT_COMPARED}

    return compared(one) == compared(other)
