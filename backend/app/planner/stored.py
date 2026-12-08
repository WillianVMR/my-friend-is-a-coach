"""The stored form of a plan, as plain JSON (step 11 of stage 2, spec 6).

Pure functions between the values in memory and what a JSON column holds:
dicts, lists, strings, numbers, booleans and None, with nothing lost. A
`*_from_json` refuses, with a ValueError, any shape it does not know rather
than guess: a key missing or one too many, a number that is not one, a whole
number given as a float. What the constructors of the plan refuse
(`app.planner.model`) is a ValueError too.

The stored form holds the three sports (a ruling of step 6 of stage 3): a
ride's steps and snapshot are stored exactly as in stage 2, a run's step
against threshold pace in the same six keys, a swim's step against CSS with
its range as `offset` and, by distance, its `metres`; a snapshot holds a
threshold pace and a CSS only when it has them.

`parameters` is the copy of the inputs a plan was made from (`plan.parameters`
in spec 6). It is read back by `same_inputs`, which compares two copies; by
`app.planner.store`, which reads `first_position` and `event` of the plan of
the week before to place the week in the cycle; and by `app.api.plan`, which
reads `today`, `event`, `snapshot`, `reference_load`, `fitness`,
`series_last_day` and the plan's sports (`sports_planned`) to say when, from
what and for which sports a plan was made, and its bricks (`bricks_planned`)
to say which a week left out.
"""

import math
from collections.abc import Iterable, Mapping
from typing import Any, get_args

from app.athlete.availability import WEEKDAYS, Weekday, to_stored
from app.athlete.bricks import BRICKS, BrickKind
from app.methodology.schema import Sport
from app.planner.model import (
    Anchor,
    Item,
    PlannedRepeat,
    PlannedStep,
    Snapshot,
    StepKind,
)
from app.planner.plan import MadePlan
from app.planner.week import BIKE, RUN, SPORTS
from app.planner.zones import ZONES, TimeInZones

# The version of the shape of `parameters`. Still 1 after step 6 of stage 3:
# `parameters` writes the snapshot through `snapshot_to_json`, so a ride's copy
# is exactly what it was, and a copy whose snapshot holds a threshold pace or a
# CSS has one more key for each, which `same_inputs` compares like any other.
# Still 1 after step 9 too, for the same reason: `sports` and the long run's
# day are written only for a plan that reads them (`parameters`). Still 1 after
# the brick step of stage 3: the bricks are written only when the plan reads one.
PARAMETERS_VERSION = 1

# The fields of `parameters` that do not count in `same_inputs`: no number of
# the plan follows from them once the others are read (a ruling of the planner
# of step 11).
NOT_COMPARED = frozenset({"today", "series_last_day"})

_STEP_KEYS = frozenset({"kind", "seconds", "anchor", "fraction", "power_equivalent", "resolved"})
# A step against CSS: its range is an offset from the CSS pace, not a fraction,
# and a step by distance has its metres too (a ruling of step 6 of stage 3).
_CSS_STEP_KEYS = frozenset({"kind", "seconds", "anchor", "offset", "power_equivalent", "resolved"})
_CSS_DISTANCE_KEYS = _CSS_STEP_KEYS | {"metres"}
_REPEAT_KEYS = frozenset({"repeat", "steps"})
_SNAPSHOT_KEYS = frozenset({"ftp", "lthr"})
# Written only when the snapshot holds them (a ruling of step 6 of stage 3).
_SNAPSHOT_OPTIONAL_KEYS = ("threshold_pace", "css")
_ZONE_KEYS = frozenset(ZONES)

# Text read back, to the names it stands for.
_KINDS: dict[str, StepKind] = {one: one for one in get_args(StepKind)}
_ANCHORS: dict[str, Anchor] = {one: one for one in get_args(Anchor)}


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
    if one.anchor == "css":
        stored: dict[str, Any] = {
            "kind": one.kind,
            "seconds": one.seconds,
            "anchor": one.anchor,
            "offset": list(one.range),
            "power_equivalent": None,
            "resolved": list(one.resolved),
        }
        if one.metres is not None:
            stored["metres"] = one.metres
        return stored
    return {
        "kind": one.kind,
        "seconds": one.seconds,
        "anchor": one.anchor,
        "fraction": list(one.range),
        "power_equivalent": None if one.power_equivalent is None else list(one.power_equivalent),
        "resolved": list(one.resolved),
    }


def steps_to_json(items: Iterable[Item]) -> list[dict[str, Any]]:
    """A session's steps as stored, and a repeat as `{"repeat": count, "steps": [...]}`.

    A step against FTP, LTHR or threshold pace is `{"kind", "seconds", "anchor",
    "fraction", "power_equivalent", "resolved"}`, `fraction` its range, low end
    first, and `power_equivalent` null but at LTHR. A step against CSS is
    `{"kind", "seconds", "anchor", "offset", "power_equivalent", "resolved"}`,
    `offset` its range in seconds per 100 m from the CSS pace and
    `power_equivalent` null, with `"metres"` as well only when it is measured by
    distance (a ruling of step 6 of stage 3)."""
    return [
        {"repeat": one.count, "steps": [_step_to_json(each) for each in one.steps]}
        if isinstance(one, PlannedRepeat)
        else _step_to_json(one)
        for one in items
    ]


def _fractions(value: Any, what: str) -> tuple[float, float]:
    low, high = _pair(value, what)
    return _number(low, what), _number(high, what)


def _shaped_step(data: Any) -> tuple[Mapping[str, Any], Anchor]:
    """`data` and its anchor when it is a step of one of the shapes its anchor is stored in."""
    anchor = data.get("anchor") if isinstance(data, Mapping) else None
    if not isinstance(anchor, str) or anchor not in _ANCHORS:
        raise ValueError("a step's anchor is ftp, lthr, threshold_pace or css")
    if anchor != "css":
        return _shaped(data, _STEP_KEYS, "a step"), _ANCHORS[anchor]
    if set(data) not in (_CSS_STEP_KEYS, _CSS_DISTANCE_KEYS):
        raise ValueError(
            f"a step against css is stored with exactly the keys {sorted(_CSS_STEP_KEYS)}, "
            "and metres when it is measured by distance"
        )
    return data, _ANCHORS[anchor]


def _step_from_json(data: Any) -> PlannedStep:
    stored, anchor = _shaped_step(data)
    kind = stored["kind"]
    if not isinstance(kind, str) or kind not in _KINDS:
        raise ValueError("a step's kind is warmup, work, recovery or cooldown")
    equivalent = stored["power_equivalent"]
    low, high = _pair(stored["resolved"], "a step's resolved numbers")
    if anchor == "css":
        bounds = _fractions(stored["offset"], "a step's offset")
        metres = None if "metres" not in stored else _whole(stored["metres"], "a step's metres")
    else:
        bounds = _fractions(stored["fraction"], "a step's fraction")
        metres = None
    return PlannedStep(
        kind=_KINDS[kind],
        seconds=_whole(stored["seconds"], "a step's seconds"),
        anchor=anchor,
        range=bounds,
        power_equivalent=None
        if equivalent is None
        else _fractions(equivalent, "a step's power equivalent"),
        resolved=(
            _whole(low, "a step's resolved number"),
            _whole(high, "a step's resolved number"),
        ),
        metres=metres,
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
    for one there was none of, as in stage 2; and `"threshold_pace"` (seconds per
    kilometre) and `"css"` (seconds per 100 m) each only when the snapshot holds
    it, so a ride's snapshot is stored as it always was (a ruling of step 6 of
    stage 3)."""
    stored: dict[str, Any] = {"ftp": snapshot.ftp, "lthr": snapshot.lthr}
    if snapshot.threshold_pace is not None:
        stored["threshold_pace"] = snapshot.threshold_pace
    if snapshot.css is not None:
        stored["css"] = snapshot.css
    return stored


def snapshot_from_json(data: Any) -> Snapshot:
    """A snapshot from what `snapshot_to_json` stored; a ValueError for any other shape.

    `ftp` and `lthr` are always there, a number or null; `threshold_pace` and
    `css` may be left out, and one that is there is a number, never null."""
    if not isinstance(data, Mapping) or not (
        _SNAPSHOT_KEYS <= set(data) <= _SNAPSHOT_KEYS | set(_SNAPSHOT_OPTIONAL_KEYS)
    ):
        raise ValueError(
            f"a snapshot is stored with the keys {sorted(_SNAPSHOT_KEYS)}, "
            f"and any of {list(_SNAPSHOT_OPTIONAL_KEYS)}"
        )
    ftp, lthr = data["ftp"], data["lthr"]
    return Snapshot(
        ftp=None if ftp is None else _number(ftp, "a snapshot's ftp"),
        lthr=None if lthr is None else _number(lthr, "a snapshot's lthr"),
        threshold_pace=_number(data["threshold_pace"], "a snapshot's threshold_pace")
        if "threshold_pace" in data
        else None,
        css=_number(data["css"], "a snapshot's css") if "css" in data else None,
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
    sessions are not copied. Since step 11 of stage 3 a command changes the
    sessions of the newest plan of a week in place, so the plan named no longer
    says which they are: an edit of the week before reaches the copy only
    through the fitness and the reference load (spec R61).

    The sports the plan is made for (step 9 of stage 3), each written only
    when the plan reads it, so the copy of a plan of the bike alone is exactly
    what it was before and `PARAMETERS_VERSION` stays 1, as with the snapshot's
    threshold pace and CSS:

    - `"sports"`, the list of the plan's sports in the order bike, run, swim,
      only when they are not the bike alone. A copy without the key is of the
      bike alone, so two plans that differ by their sports never compare equal
      (`same_inputs`).
    - `"long_run_day"` in `"preferences"`, a weekday or null, only when the run
      is among the plan's sports: the week builder reads the day only for a
      week planned with the run (where the key sessions and the long run go),
      so a plan without the run is the same plan whatever the day, and its copy
      leaves the day out.
    - `"bricks"` in `"preferences"`, a list of `[weekday, kind]` pairs in
      weekday order, holding the athlete's bricks whose kind's sports are all
      among the plan's sports, and only when that list is not empty (the brick
      step of stage 3), by the same rule: the week builder looks at no other
      brick (`app.planner.bricks.asked`), so a plan with none it reads, every
      plan of the bike alone among them, leaves the key out, and two plans that
      differ by a brick they read never compare equal.
    """
    inputs = made.inputs
    event = inputs.event
    before = inputs.before
    preferences: dict[str, Any] = {
        "long_ride_day": inputs.preferences.long_ride_day,
        "rest_day": inputs.preferences.rest_day,
        "easy_rides": inputs.preferences.easy_rides,
    }
    if RUN in inputs.sports:
        preferences["long_run_day"] = inputs.preferences.long_run_day
    bricks = [
        [day, kind]
        for day, kind in inputs.preferences.bricks
        if all(sport in inputs.sports for sport in BRICKS[kind])
    ]
    if bricks:
        preferences["bricks"] = bricks
    copy: dict[str, Any] = {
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
        "preferences": preferences,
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
    if inputs.sports != (BIKE,):
        copy["sports"] = list(inputs.sports)
    return copy


def sports_planned(copy: Mapping[str, Any]) -> tuple[Sport, ...]:
    """The sports a stored plan was made for, read from its copy of the inputs, in the
    order bike, run, swim.

    `parameters` writes `"sports"` only when they are not the bike alone, so a
    copy without the key is of the bike alone. A ValueError for a `"sports"`
    that is not a list of one or more of the sports, each once, in that order.
    """
    if "sports" not in copy:
        return (BIKE,)
    stored = copy["sports"]
    if (
        not isinstance(stored, list)
        or not stored
        or not all(isinstance(one, str) and one in SPORTS for one in stored)
        or stored != [one for one in SPORTS if one in stored]
    ):
        raise ValueError("a plan's sports are one or more of bike, run and swim, in that order")
    return tuple(one for one in SPORTS if one in stored)


def bricks_planned(copy: Mapping[str, Any]) -> tuple[tuple[Weekday, BrickKind], ...]:
    """The bricks a stored plan reads, from its copy of the inputs, as (weekday, kind) in
    weekday order.

    `parameters` writes `"bricks"` in `"preferences"` only when the plan reads
    one, so a copy without the key reads none, and so does one without
    `"preferences"`, as a plan stored by hand in a test may be. A ValueError for
    a `"bricks"` that is not a list of one or more `[weekday, kind]` pairs, a
    weekday at most once, in weekday order.
    """
    preferences = copy.get("preferences", {})
    if not isinstance(preferences, Mapping) or "bricks" not in preferences:
        return ()
    stored = preferences["bricks"]
    if not isinstance(stored, list) or not stored:
        raise ValueError("a plan's bricks are a list of one or more pairs of weekday and kind")
    found: list[tuple[Weekday, BrickKind]] = []
    for one in stored:
        day, kind = _pair(one, "a plan's brick")
        if day not in WEEKDAYS or not isinstance(kind, str) or kind not in BRICKS:
            raise ValueError("a plan's brick is a weekday and a kind of brick")
        found.append((day, kind))
    places = [WEEKDAYS.index(day) for day, _ in found]
    if places != sorted(set(places)):
        raise ValueError("a plan's bricks are in weekday order, a weekday at most once")
    return tuple(found)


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
