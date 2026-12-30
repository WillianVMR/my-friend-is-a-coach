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

A heart rate ceiling (the Norwegian step of stage 3) is written only where
there is one: a step with one has one more key, `hr_ceiling`, and a snapshot
holds the run's LTHR (`run_lthr`) only when it has it, so a plan made with a
file that has no heart rate ceiling is stored exactly as before.

`parameters` is the copy of the inputs a plan was made from (`plan.parameters`
in spec 6). It is read back by `same_inputs`, which compares two copies; by
`app.planner.store`, which reads `first_position` and `event` of the plan of
the week before to place the week in the cycle; and by `app.api.plan`, which
reads `today`, `event`, `snapshot`, `reference_load`, `fitness`,
`series_last_day`, the plan's sports (`sports_planned`) and whether it read the
run's LTHR (`reads_run_lthr`) to say when, from what and for which sports a
plan was made, and the bricks its week was asked to
hold (`bricks_asked`) to say which it left out. The brief a plan was made with
is read back by `brief_planned`, who filled it and why by `brief_filled` (the
week brief, stage 3). The athlete's own split the plan was made with is read
back by `split_planned` (events, stage 3). The events the plan read besides its
own A event are read back by `events_planned`, and with it by `events_built`
(step 15 of stage 3, part 2). The athlete's double threshold days the plan read
are read back by `doubles_planned`, and those a generated week does not hold by
`doubles_left_out` (double-threshold days, stage 3). The marker goal the plan read,
its test, the tests' hash and the place of the plan's week are read back by
`marker_planned` (a plan with an A event keeps no place), a stored week's focus and
whether its test was asked by `focus_read`, and whether a generated test week left its
test out by `test_left_out` and what it says of its test by `test_sentence` (step 16
of stage 3, part 2; step 17 of stage 3, part 2). The plan's distance is read back by
`distance_planned` (long distance, stage 3). The benchmark ride the plan's week was asked
for is read back by `benchmark_planned`, and whether a generated week left it out by
`benchmark_left_out` (step B4, part 2).
"""

import math
import re
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, get_args

from app.adaptation.weekly import BASIS_SENTENCES, LEVEL_SENTENCES, Adaptation
from app.athlete.availability import WEEKDAYS, Weekday, to_stored
from app.athlete.bricks import BRICKS, BrickKind
from app.athlete.markers import MARKERS, Marker
from app.athlete.split import fault
from app.athlete.week import Week, week_of
from app.methodology.benchmark_rides import sha256_of
from app.methodology.schema import NAMED_FORMATS, Methodology, NamedFormat, PhaseName, Sport
from app.planner import benchmarks, focus
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.doubles import left_out, wished
from app.planner.model import (
    Anchor,
    EventDay,
    EventPriority,
    Item,
    MarkerGoalRead,
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    StepKind,
)
from app.planner.outline import WeekKind
from app.planner.plan import BriefBy, MadePlan, benchmark_asked, with_own_event
from app.planner.reads import cycle_weeks
from app.planner.reads import reads_run_lthr as plan_reads_run_lthr
from app.planner.week import BIKE, RUN, SPORTS
from app.planner.zones import ZONES, TimeInZones

# The version of the shape of `parameters`. Still 1 after step 6 of stage 3:
# `parameters` writes the snapshot through `snapshot_to_json`, so a ride's copy
# is exactly what it was, and a copy whose snapshot holds a threshold pace or a
# CSS has one more key for each, which `same_inputs` compares like any other.
# Still 1 after step 9 too, for the same reason: `sports` and the long run's
# day are written only for a plan that reads them (`parameters`). Still 1 after
# the brick step of stage 3: the bricks are written only when the plan reads one.
# Still 1 after the week brief of stage 3: the brief, who filled it and why are
# written only for a plan made with a brief, and the bricks asked only when the
# plan reads a brick, so a copy with none of them is exactly what it was.
# Still 1 after the athlete's own split (events, stage 3): it is written only for a
# plan made with one.
# Still 1 after the Norwegian step of stage 3: `reads_run_lthr` is written only
# for a plan that reads the run's LTHR, and the snapshot's `run_lthr` only when
# it holds one.
# Still 1 after the B and C events of step 15 of stage 3: `events` is written only
# for a plan that read an event besides its own A event, so a copy with none is
# exactly what it was.
# Still 1 after double threshold days (stage 3): `"doubles"` in `"preferences"` is
# written only for a plan that reads one.
# Still 1 after marker goals (step 16 of stage 3, part 2): `"marker"` is written only
# for a plan that read one.
# Still 1 after the plan's distance (long distance, stage 3): `"distance"` is written
# only for a plan made with one.
# Still 1 after the load taken as typed (decided by the athlete on 2026-12-11):
# `"load_as_typed"` is written only for a plan whose first week aims at a load a
# brief asked above the most, and `"warnings"` (written by `app.planner.store`)
# only for a plan whose week holds one.
# Still 1 after the benchmark ride in a recovery week (step B4, part 2): `"benchmark"` is
# written only for a plan whose week was asked for the ride.
PARAMETERS_VERSION = 1

# The fields of `parameters` that do not count in `same_inputs`: no number of
# the plan follows from them once the others are read (a ruling of the planner
# of step 11). Who filled a brief and why change no number of the plan either
# (a ruling approved with the plan of the week brief, stage 3): a load above the most,
# the one thing whose brief it is decides, is refused for the coach and so never
# stored with "coach". The warnings of the week made (`"warnings"`, the load taken as
# typed, 2026-12-11) are not inputs but what the week built found, which follows
# from the other fields; the copy `parameters` writes holds none.
# The report Generate confirmed and what the weekly rules changed in the plan (step 7 of
# stage 4, ruling 5 of the checker) are not inputs either: the rules' levels and the raise
# held are, and are compared through `"levels"` and `"raise_held"`.
NOT_COMPARED = frozenset(
    {
        "today",
        "series_last_day",
        "brief_by",
        "brief_why",
        "warnings",
        "adaptation_report",
        "rules_changed",
    }
)

# The fields of a brief as stored, in the order they are written.
_BRIEF_KEYS = ("load", "split", "bricks", "days", "keys", "long")
_KEY_CHOICE_KEYS = frozenset({"template", "level"})
# Text read back, to the names it stands for.
_BRIEF_BY: dict[str, BriefBy] = {one: one for one in get_args(BriefBy)}

_STEP_KEYS = frozenset({"kind", "seconds", "anchor", "fraction", "power_equivalent", "resolved"})
# A step against CSS: its range is an offset from the CSS pace, not a fraction,
# and a step by distance has its metres too (a ruling of step 6 of stage 3).
_CSS_STEP_KEYS = frozenset({"kind", "seconds", "anchor", "offset", "power_equivalent", "resolved"})
_CSS_DISTANCE_KEYS = _CSS_STEP_KEYS | {"metres"}
# Written beside a step's own keys only when the step has a heart rate ceiling
# (the Norwegian step of stage 3).
_HR_CEILING = "hr_ceiling"
_HR_CEILING_KEYS = frozenset({"below_lthr", "beats"})
_REPEAT_KEYS = frozenset({"repeat", "steps"})
_SNAPSHOT_KEYS = frozenset({"ftp", "lthr"})
# Written only when the snapshot holds them (a ruling of step 6 of stage 3; the
# run's LTHR, the Norwegian step of stage 3).
_SNAPSHOT_OPTIONAL_KEYS = ("threshold_pace", "css", "run_lthr")
_ZONE_KEYS = frozenset(ZONES)

# Text read back, to the distances it stands for.
_DISTANCES: dict[str, NamedFormat] = {one: one for one in NAMED_FORMATS}

# Text read back, to the priorities it stands for.
_PRIORITIES: dict[str, EventPriority] = {one: one for one in get_args(EventPriority)}

# The keys of `"marker"`, in the order they are written (step 16 of stage 3, part 2).
_MARKER_KEYS = ("marker", "day", "focus_weeks", "test", "tests_sha256", "place")
# A SHA-256 as `LoadedThresholdTests.sha256` gives it: 64 hex digits, lower case.
_SHA256 = re.compile(r"[0-9a-f]{64}")
# Text read back, to the markers it stands for.
_MARKERS: dict[str, Marker] = {one: one for one in MARKERS}

# The keys of `"benchmark"` (step B4, part 2).
_BENCHMARK_KEYS = frozenset({"id", "ftp", "ride_sha256"})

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
    stored = _own_keys(one)
    if one.hr_ceiling is not None:
        stored[_HR_CEILING] = {
            "below_lthr": one.hr_ceiling.below_lthr,
            "beats": one.hr_ceiling.beats,
        }
    return stored


def _own_keys(one: PlannedStep) -> dict[str, Any]:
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
    distance (a ruling of step 6 of stage 3). A step with a heart rate ceiling
    has `"hr_ceiling": {"below_lthr": ..., "beats": ...}` as well, `beats` null
    when there were none, and only then (the Norwegian step of stage 3)."""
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


def _hr_ceiling_from_json(data: Any) -> PlannedHrCeiling:
    stored = _shaped(data, _HR_CEILING_KEYS, "a step's heart rate ceiling")
    beats = stored["beats"]
    return PlannedHrCeiling(
        below_lthr=_whole(stored["below_lthr"], "a heart rate ceiling's beats below LTHR"),
        beats=None if beats is None else _whole(beats, "a heart rate ceiling's beats"),
    )


def _step_from_json(data: Any) -> PlannedStep:
    hr_ceiling: PlannedHrCeiling | None = None
    if isinstance(data, Mapping) and _HR_CEILING in data:
        hr_ceiling = _hr_ceiling_from_json(data[_HR_CEILING])
        data = {key: value for key, value in data.items() if key != _HR_CEILING}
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
        hr_ceiling=hr_ceiling,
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
    kilometre), `"css"` (seconds per 100 m) and `"run_lthr"` (beats per minute)
    each only when the snapshot holds it, so a ride's snapshot is stored as it
    always was (a ruling of step 6 of stage 3; the run's LTHR, the Norwegian
    step of stage 3)."""
    stored: dict[str, Any] = {"ftp": snapshot.ftp, "lthr": snapshot.lthr}
    if snapshot.threshold_pace is not None:
        stored["threshold_pace"] = snapshot.threshold_pace
    if snapshot.css is not None:
        stored["css"] = snapshot.css
    if snapshot.run_lthr is not None:
        stored["run_lthr"] = snapshot.run_lthr
    return stored


def snapshot_from_json(data: Any) -> Snapshot:
    """A snapshot from what `snapshot_to_json` stored; a ValueError for any other shape.

    `ftp` and `lthr` are always there, a number or null; `threshold_pace`,
    `css` and `run_lthr` may be left out, and one that is there is a number,
    never null."""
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
        run_lthr=_number(data["run_lthr"], "a snapshot's run_lthr") if "run_lthr" in data else None,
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
    - `"doubles"` in `"preferences"`, the list of the athlete's double threshold
      days the plan read (`PlanInputs.doubles`), weekdays in weekday order, only
      when it holds one (double-threshold days, stage 3): a plan reads them only
      on a file with a `double_days` block, so every other plan leaves the key
      out, and two plans that differ by them never compare equal.

    The week brief (stage 3), each written only when the plan reads it, by the
    same rule:

    - `"brief"`, only for a plan made with a brief (`brief_to_json`), and with
      it `"brief_by"` and `"brief_why"` (text or null), which `same_inputs`
      does not compare (`NOT_COMPARED`).
    - `"bricks_asked"`, the list of `[weekday, kind]` pairs the week was asked
      to hold (`MadePlan.bricks_asked`), in weekday order, when `"preferences"`
      holds `"bricks"` or when it is not empty: the empty list says the week was
      asked to hold none. It is compared, since the week before changes it.

    The athlete's own split (events, stage 3), by the same rule: `"split"`,
    sport to whole percent in the order bike, run, swim, only for a plan made
    with one (`PlanInputs.split`). It is compared, so two plans that differ by
    it never compare equal.
    The plan's distance (long distance, stage 3), by the same rule: `"distance"`, a
    named triathlon format, only for a plan made with one (`PlanInputs.distance`).
    It is compared, so two plans that differ by it never compare equal. Read back
    by `distance_planned`.
    `"load_as_typed": true` only for a plan whose first week aims at a load its
    brief asked above the most the methodology would ask (`MadePlan.load_as_typed`;
    decided by the athlete on 2026-12-11), by the same rule. It follows from the
    brief and the other inputs, so it is compared like them. Read back by
    `load_as_typed_planned`, which a week made again reads.
    `"reads_run_lthr": true` only for a plan that read the run's LTHR (the
    Norwegian step of stage 3, `app.planner.reads.reads_run_lthr`: the run is
    planned and a run key template of the methodology has a heart rate
    ceiling), whether or not one was confirmed, by the same rule. Read back by
    `reads_run_lthr`.

    The events the plan read (step 15 of stage 3, part 2), by the same rule:
    `"events"`, a list of `[day, priority, light_days]` in day order (then by
    priority and lighter days), the day as ISO text, holding the plan's events
    (`PlanInputs.events`) but its own A event, which `"event"` already says, and
    only when that list is not empty. It is compared, so two plans that differ
    by an event, or by its lighter days, never compare equal. Read back by
    `events_planned`.

    The marker goal the plan read (step 16 of stage 3, part 2), by the same rule:
    `"marker"`, only for a plan made with one (`PlanInputs.goal`),
    `{"marker", "day", "focus_weeks", "test", "tests_sha256", "place"}`: the goal's
    marker, its day as ISO text and its block's weeks, the id of its test and the
    hash of the threshold tests' file, and `place`, the place of the plan's week in
    the cycle counted back from the test week (`focus.place_of`), from which the
    week after goes on; for a plan with an A event beside the goal (step 17 of stage
    3, part 2, ruling 7) `place` is null, since the places are the event's and the
    week after counts back from the event too. It is compared, so a changed goal,
    test or tests' file makes a new plan. Read back by `marker_planned`.

    The raise held (step 7 of stage 4, ruling 5 of the checker), by the same rule:
    `"raise_held": true` only for a plan made with it (`PlanInputs.raise_held`). It is
    compared, so a plan made with the raise held and one made without never compare
    equal. What the weekly rules changed and the report confirmed are not written here:
    `adaptation_keys` adds them to the copy Generate stores.

    The benchmark ride (step B4, part 2; the athlete's approval of 2026-12-30), by the
    same rule: `"benchmark"`, `{"id", "ftp", "ride_sha256"}`, only for a plan whose week
    was asked for the ride (`app.planner.plan.benchmark_asked`: a series was running and
    the week wished it, whether or not the week built holds it): the benchmark's id, the
    FTP of its series in whole watts, and the hash of what makes the ride's session
    (`app.methodology.benchmark_rides.sha256_of`, the hash a series is held to). The id
    and the FTP are all the ride is made of beside the week's own thresholds
    (`app.planner.benchmarks.ride_of`); the hash says whether the installed ride of that
    id is still the ride the week was asked for, since an id is never renamed in the
    file and its steps may change. Nothing more is copied: not the steps, which are the
    installed file's and the stored session's, and not the series, which may end after.
    A plan of a week that wishes no ride writes nothing of a series, running or not, so
    it is the same plan with and without one. It is compared, so a series started, ended
    or moved to another FTP, or a ride whose numbers changed, makes another plan of a
    week that wishes the ride. Read back by `benchmark_planned`.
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
    if inputs.doubles:
        preferences["doubles"] = list(inputs.doubles)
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
    if inputs.brief is not None and not inputs.brief.empty:
        copy["brief"] = brief_to_json(inputs.brief)
        copy["brief_by"] = inputs.brief_by
        copy["brief_why"] = inputs.brief_why
    if bricks or made.bricks_asked:
        copy["bricks_asked"] = [[day, kind] for day, kind in made.bricks_asked]
    if inputs.split is not None:
        copy["split"] = dict(inputs.split)
    if inputs.distance is not None:
        copy["distance"] = inputs.distance
    if made.load_as_typed:
        copy["load_as_typed"] = True
    if plan_reads_run_lthr(inputs.methodology, inputs.sports, inputs.distance):
        copy["reads_run_lthr"] = True
    if inputs.raise_held:
        copy["raise_held"] = True
    own = with_own_event((), None if event is None else event.day)
    events = sorted(
        (one for one in inputs.events if one not in own),
        key=lambda one: (one.day, one.priority, one.light_days),
    )
    if events:
        copy["events"] = [[one.day.isoformat(), one.priority, one.light_days] for one in events]
    goal, test = inputs.goal, inputs.test
    # The plan's inputs hold a test and the hash with every goal, and neither without one
    # (`PlanInputs`).
    if goal is not None and test is not None:
        copy["marker"] = {
            "marker": goal.marker,
            "day": goal.day.isoformat(),
            "focus_weeks": goal.focus_weeks,
            "test": test.id,
            "tests_sha256": inputs.tests_sha256,
            # Beside an A event the places are the event's (step 17 of stage 3, part 2,
            # ruling 7): there is none of the goal's to keep.
            "place": None
            if event is not None
            else focus.place_of(goal, inputs.week, cycle_weeks(inputs.methodology)),
        }
    asked = benchmark_asked(inputs, made.outline)
    if asked is not None:
        ride, ftp = asked
        copy["benchmark"] = {"id": ride.id, "ftp": ftp, "ride_sha256": sha256_of(ride)}
    return copy


def rules_changed(made: MadePlan, rules: Adaptation) -> list[dict[str, Any]]:
    """What the weekly rules changed in a plan made, as its copy stores it (step 7 of stage
    4, ruling 5 of the checker): only what acted, each with its rule's id and its fixed
    sentence, the empty list when nothing did.

    - The basis's change, `{"part": "basis", "rule": "raise_held", "sentence"}`, when the
      raise was held (`Basis.raise_held`), the plan's first week is a build week and no
      brief set its load.
    - Then each template that advanced (`TemplateLevel.rule` `advances`), by template id,
      `{"part": "template", "rule": "advances", "sentence", "template_id", "level",
      "after"}`, unless the brief chose that key's level (a `KeyChoice` of it with a
      level).
    """
    brief = made.inputs.brief
    found: list[dict[str, Any]] = []
    load_set = brief is not None and brief.load is not None
    if rules.basis.raise_held and made.outline.weeks[0].kind == "build" and not load_set:
        found.append(
            {"part": "basis", "rule": "raise_held", "sentence": BASIS_SENTENCES["raise_held"]}
        )
    chosen = (
        set()
        if brief is None or brief.keys is None
        else {one.template for one in brief.keys if one.level is not None}
    )
    found.extend(
        {
            "part": "template",
            "rule": "advances",
            "sentence": LEVEL_SENTENCES["advances"],
            "template_id": one.template_id,
            "level": one.level,
            "after": one.after,
        }
        for one in sorted(rules.templates, key=lambda one: one.template_id)
        if one.rule == "advances" and one.template_id not in chosen
    )
    return found


def adaptation_keys(
    made: MadePlan,
    rules: Adaptation,
    report: tuple[uuid.UUID, date, datetime] | None,
) -> dict[str, Any]:
    """The keys Generate adds to the copy `parameters` wrote, which `same_inputs` does not
    compare (step 7 of stage 4, ruling 5 of the checker): `"rules_changed"`
    (`rules_changed`), on every plan Generate stores from this step on, empty included,
    so a plan made before it is told by the key's absence; and `"adaptation_report"`,
    `{"id", "week_start", "made_at"}` of the report confirmed (its id, the Monday of the
    week it judged, when it was written, an instant in ISO text), only when Generate was
    sent one."""
    keys: dict[str, Any] = {"rules_changed": rules_changed(made, rules)}
    if report is not None:
        report_id, week_start, made_at = report
        keys["adaptation_report"] = {
            "id": str(report_id),
            "week_start": week_start.isoformat(),
            "made_at": made_at.isoformat(),
        }
    return keys


@dataclass(frozen=True)
class AdaptationPlanned:
    """What the weekly rules did to a stored plan, from its copy (`adaptation_planned`)."""

    # The report confirmed: its id, the Monday of the week it judged, when it was written.
    report: tuple[uuid.UUID, date, datetime] | None
    # As `rules_changed` stored them.
    changes: tuple[Mapping[str, Any], ...]


def adaptation_planned(copy: Mapping[str, Any]) -> AdaptationPlanned | None:
    """What the weekly rules did to a stored plan, from its copy of the inputs, or None for
    a plan made before step 7 of stage 4 (no `"rules_changed"`). A ValueError for keys
    not of the shapes `adaptation_keys` writes."""
    if "rules_changed" not in copy:
        return None
    changes = copy["rules_changed"]
    if not isinstance(changes, list) or not all(isinstance(one, Mapping) for one in changes):
        raise ValueError("a plan's rules changed are a list of mappings")
    stored = copy.get("adaptation_report")
    report = None
    if stored is not None:
        found = _shaped(stored, frozenset({"id", "week_start", "made_at"}), "a report confirmed")
        report = (
            uuid.UUID(found["id"]),
            date.fromisoformat(found["week_start"]),
            datetime.fromisoformat(found["made_at"]),
        )
    return AdaptationPlanned(report=report, changes=tuple(changes))


def report_confirmed(copy: Mapping[str, Any]) -> uuid.UUID | None:
    """The id of the weekly report Generate was sent and confirmed for a stored plan, from
    its copy of the inputs, or None when it was sent none or was made before step 7 of
    stage 4. A ValueError for a `"adaptation_report"` that is not a mapping holding an id
    as text."""
    stored = copy.get("adaptation_report")
    if stored is None:
        return None
    if not isinstance(stored, Mapping) or not isinstance(stored.get("id"), str):
        raise ValueError("a plan's report confirmed is stored with its id as text")
    return uuid.UUID(stored["id"])


def brief_to_json(brief: WeekBrief) -> dict[str, Any]:
    """A brief as stored: only the fields it sets (the week brief, stage 3).

    `load` a number; `split` sport to percent, in the order bike, run, swim;
    `bricks` a list of `[weekday, kind]` pairs, the empty list for no brick;
    `days` weekday to a list of sports, in weekday order; `keys` a list of
    `{"template": id, "level": index or null}`; `long` sport to seconds, in the
    order bike, run, swim.
    """
    stored: dict[str, Any] = {}
    if brief.load is not None:
        stored["load"] = brief.load
    if brief.split is not None:
        stored["split"] = {sport: brief.split[sport] for sport in SPORTS if sport in brief.split}
    if brief.bricks is not None:
        stored["bricks"] = [[day, kind] for day, kind in brief.bricks]
    if brief.days is not None:
        stored["days"] = {day: list(brief.days[day]) for day in WEEKDAYS if day in brief.days}
    if brief.keys is not None:
        stored["keys"] = [{"template": one.template, "level": one.level} for one in brief.keys]
    if brief.long is not None:
        stored["long"] = {sport: brief.long[sport] for sport in SPORTS if sport in brief.long}
    return stored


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


def reads_run_lthr(copy: Mapping[str, Any]) -> bool:
    """Whether a stored plan read the run's LTHR, from its copy of the inputs (the
    Norwegian step of stage 3).

    `parameters` writes `"reads_run_lthr": true` only for a plan that read it, so
    a copy without the key did not. A ValueError for any other value of the key.
    """
    if "reads_run_lthr" not in copy:
        return False
    if copy["reads_run_lthr"] is not True:
        raise ValueError("a plan that read the run's LTHR says so with true, and only then")
    return True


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
    return _bricks_from(stored)


def doubles_planned(copy: Mapping[str, Any]) -> tuple[Weekday, ...]:
    """The athlete's double threshold days a stored plan read, from its copy of the inputs,
    as `PlanInputs.doubles` holds them: weekdays in weekday order, each once
    (double-threshold days, stage 3).

    `parameters` writes `"doubles"` in `"preferences"` only when the plan read one,
    so a copy without the key read none, and so does one without `"preferences"`,
    as a plan stored by hand in a test may be. A ValueError for a `"doubles"` that
    is not a list of one or more weekdays, each once, in weekday order.
    """
    preferences = copy.get("preferences", {})
    if not isinstance(preferences, Mapping) or "doubles" not in preferences:
        return ()
    stored = preferences["doubles"]
    if (
        not isinstance(stored, list)
        or not stored
        or not all(isinstance(one, str) and one in WEEKDAYS for one in stored)
    ):
        raise ValueError("a plan's double days are a list of one or more weekdays")
    places = [WEEKDAYS.index(one) for one in stored]
    if places != sorted(set(places)):
        raise ValueError("a plan's double days are in weekday order, each once")
    return tuple(WEEKDAYS[place] for place in places)


def doubles_left_out(
    copy: Mapping[str, Any],
    kind: WeekKind,
    sessions: Iterable[PlannedSession],
    phase: Methodology,
) -> tuple[Weekday, ...]:
    """The double threshold days a generated week was wished and does not hold, in weekday
    order (double-threshold days, stage 3): `app.planner.doubles.left_out` of the days the
    week's `kind` wishes of the copy's (`wished` of `doubles_planned`), over `sessions`,
    the week's sessions, and `phase`, the week's phase of the plan's file, merged.

    None for a copy that read no double day, nor for a recovery or a taper week. Its
    caller answers none for an edited week (`GeneratedWeek.edited`), as for the bricks
    left out (`app.api.plan._left_out`, which a generated week and a week made and not
    stored both ask). Pure: no table.
    """
    asked = wished(doubles_planned(copy), kind)
    if not asked:
        return ()
    return left_out(asked, sessions, phase)


def bricks_asked(copy: Mapping[str, Any]) -> tuple[tuple[Weekday, BrickKind], ...]:
    """The bricks a stored plan's week was asked to hold, from its copy of the inputs, as
    (weekday, kind) in weekday order (the week brief, stage 3).

    `"bricks_asked"` when the copy has it, the empty list being none; otherwise
    `bricks_planned`, since a plan stored before the week brief asked its week
    for every brick it read. A ValueError for a `"bricks_asked"` that is not a
    list of `[weekday, kind]` pairs, a weekday at most once, in weekday order.
    """
    if "bricks_asked" not in copy:
        return bricks_planned(copy)
    stored = copy["bricks_asked"]
    if not isinstance(stored, list):
        raise ValueError("a plan's bricks asked are a list of pairs of weekday and kind")
    return _bricks_from(stored)


def _bricks_from(stored: list[Any]) -> tuple[tuple[Weekday, BrickKind], ...]:
    """Pairs of weekday and kind from a stored list, a weekday at most once, in weekday
    order; a ValueError for any other shape."""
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


def _by_sport(value: Any, what: str) -> dict[Sport, int]:
    """Whole numbers by sport from a stored mapping; a ValueError for any other shape."""
    if not isinstance(value, Mapping):
        raise ValueError(f"{what} is stored as a mapping of sport to a whole number")
    found: dict[Sport, int] = {}
    for sport, number in value.items():
        if sport not in SPORTS:
            raise ValueError(f"{what} is keyed by sport")
        found[sport] = _whole(number, what)
    return found


def brief_from_json(data: Any) -> WeekBrief:
    """A brief from what `brief_to_json` stored; a ValueError for any other shape, and for
    any value `WeekBrief` refuses (the week brief, stage 3). A brief with no field set is
    never stored, and is refused."""
    if not isinstance(data, Mapping) or not data or not set(data) <= set(_BRIEF_KEYS):
        raise ValueError(f"a brief is stored with one or more of the keys {list(_BRIEF_KEYS)}")
    bricks: tuple[tuple[Weekday, BrickKind], ...] | None = None
    if "bricks" in data:
        if not isinstance(data["bricks"], list):
            raise ValueError("a brief's bricks are stored as a list")
        bricks = _bricks_from(data["bricks"])
    days: dict[Weekday, tuple[Sport, ...]] | None = None
    if "days" in data:
        stored_days = data["days"]
        if not isinstance(stored_days, Mapping):
            raise ValueError("a brief's days are stored as a mapping of weekday to sports")
        days = {}
        for day, sports in stored_days.items():
            if day not in WEEKDAYS or not isinstance(sports, list):
                raise ValueError("a brief's day is a weekday with a list of sports")
            days[day] = tuple(sports)
    keys: tuple[KeyChoice, ...] | None = None
    if "keys" in data:
        if not isinstance(data["keys"], list):
            raise ValueError("a brief's keys are stored as a list")
        choices: list[KeyChoice] = []
        for one in data["keys"]:
            stored_key = _shaped(one, _KEY_CHOICE_KEYS, "a brief's key session")
            level = stored_key["level"]
            choices.append(
                KeyChoice(
                    stored_key["template"],
                    None if level is None else _whole(level, "a key session's level"),
                )
            )
        keys = tuple(choices)
    return WeekBrief(
        load=_number(data["load"], "a brief's load") if "load" in data else None,
        split=_by_sport(data["split"], "a brief's split") if "split" in data else None,
        bricks=bricks,
        days=days,
        keys=keys,
        long=_by_sport(data["long"], "a brief's long sessions") if "long" in data else None,
    )


def brief_planned(copy: Mapping[str, Any]) -> WeekBrief | None:
    """The brief a stored plan was made with, from its copy of the inputs, or None when it
    was made with none (the week brief, stage 3). A ValueError for a shape
    `brief_to_json` does not write."""
    if "brief" not in copy:
        return None
    return brief_from_json(copy["brief"])


def brief_filled(copy: Mapping[str, Any]) -> tuple[BriefBy, str | None] | None:
    """Who filled the brief a stored plan was made with and why, or None when it was made
    with none (the week brief, stage 3).

    `parameters` writes `"brief_by"` and `"brief_why"` with `"brief"` and only
    then: a copy with some of the three and not all is a ValueError, and so is
    one who is not known or a why that is neither text nor null.
    """
    held = [key in copy for key in ("brief", "brief_by", "brief_why")]
    if not any(held):
        return None
    if not all(held):
        raise ValueError("a brief is stored with who filled it and why, and they only with it")
    by, why = copy["brief_by"], copy["brief_why"]
    if not isinstance(by, str) or by not in _BRIEF_BY:
        raise ValueError(f"a brief is filled by one of {sorted(_BRIEF_BY)}")
    if why is not None and not isinstance(why, str):
        raise ValueError("why a brief was filled is stored as text or null")
    return _BRIEF_BY[by], why


def split_planned(copy: Mapping[str, Any]) -> tuple[tuple[Sport, int], ...] | None:
    """The athlete's own split a stored plan was made with, from its copy of the inputs, as
    `PlanInputs.split` holds it: pairs of a sport and its whole percent in the order bike,
    run, swim; None when it was made with none (events, stage 3).

    `parameters` writes `"split"` only for a plan made with one. A ValueError for a
    `"split"` that is not a mapping of one or more sports to whole numbers, or that the
    rule of `app.athlete.split` faults. The order of its keys is not read: a JSON column
    may keep them in another.
    """
    if "split" not in copy:
        return None
    stored = copy["split"]
    if not isinstance(stored, Mapping) or not stored:
        raise ValueError("a plan's split is stored as a mapping of one or more sports")
    found = _by_sport(stored, "a plan's split")
    if fault(found.values()) is not None:
        raise ValueError("a plan's split keeps to the rule of a split")
    return tuple((sport, found[sport]) for sport in SPORTS if sport in found)


def load_as_typed_planned(copy: Mapping[str, Any]) -> bool:
    """Whether a stored plan's first week aims at a load its brief asked above the most
    (`parameters`' `"load_as_typed"`; decided by the athlete on 2026-12-11): False for a
    copy without the key, every plan stored before it among them. A ValueError for a
    value other than true."""
    if "load_as_typed" not in copy:
        return False
    if copy["load_as_typed"] is not True:
        raise ValueError("a load taken as typed is stored as true, and only then")
    return True


def distance_planned(copy: Mapping[str, Any]) -> NamedFormat | None:
    """The distance a stored plan was made with, from its copy of the inputs, as
    `PlanInputs.distance` holds it: a named triathlon format, or None when it was made
    with none (long distance, stage 3).

    `parameters` writes `"distance"` only for a plan made with one, so a copy without
    the key was made with none. A ValueError for a `"distance"` that is not a named
    format, null included.
    """
    if "distance" not in copy:
        return None
    stored = copy["distance"]
    if not isinstance(stored, str) or stored not in _DISTANCES:
        raise ValueError("a plan's distance is stored as a named triathlon format")
    return _DISTANCES[stored]


@dataclass(frozen=True)
class BenchmarkPlanned:
    """The benchmark ride a stored plan's week was asked for, as its copy keeps it
    (`benchmark_planned`): the benchmark's id, the FTP of its series in whole watts, and
    the SHA-256, in hex, of what made the ride's session
    (`app.methodology.benchmark_rides.sha256_of`)."""

    id: str
    ftp: int
    ride_sha256: str


def benchmark_planned(copy: Mapping[str, Any]) -> BenchmarkPlanned | None:
    """The benchmark ride a stored plan's week was asked for, from its copy of the inputs;
    None when the week was asked for none (step B4, part 2).

    `parameters` writes `"benchmark"` only for a plan whose week was asked for the ride,
    so a copy without the key was asked for none: a plan made with no series running,
    one of a week that wishes no ride, and every plan stored before. A ValueError for a
    `"benchmark"` that is not a mapping of exactly its three keys, an id that is not
    text or is empty, an FTP that is not a whole number above zero, or a hash that is
    not a SHA-256 in lowercase hex. The id is not held to the installed benchmarks here:
    whoever makes the ride again finds it there, or makes none (`app.editing.store`).
    """
    if "benchmark" not in copy:
        return None
    stored = _shaped(copy["benchmark"], _BENCHMARK_KEYS, "a plan's benchmark")
    ride = stored["id"]
    if not isinstance(ride, str) or not ride:
        raise ValueError("a plan's benchmark is stored with its id as text")
    ftp = _whole(stored["ftp"], "a benchmark's FTP")
    if ftp <= 0:
        raise ValueError("a benchmark's FTP is stored as a whole number of watts above zero")
    sha256 = stored["ride_sha256"]
    if not isinstance(sha256, str) or _SHA256.fullmatch(sha256) is None:
        raise ValueError("a benchmark's ride is stored with its SHA-256 in lowercase hex")
    return BenchmarkPlanned(id=ride, ftp=ftp, ride_sha256=sha256)


def benchmark_left_out(copy: Mapping[str, Any], sessions: Iterable[Any]) -> bool:
    """Whether a generated week was asked for the benchmark ride and holds none (step B4,
    part 2; `app.planner.benchmarks.LEFT_OUT` says it): the copy says the week was asked
    (`benchmark_planned`), and none of `sessions`, the week's sessions that stand, each
    naming its template (`template_id`), is a benchmark ride
    (`app.planner.benchmarks.rides`).

    It is `app.planner.plan.benchmark_left_out` of the plan made, read from what was
    stored of it: a test holds the two equal. False for a copy that was asked for none.
    Its caller answers False for an edited week, as for the double days and the test left
    out. Pure: no table.
    """
    if benchmark_planned(copy) is None:
        return False
    return not benchmarks.rides(sessions)


def events_planned(copy: Mapping[str, Any]) -> tuple[EventDay, ...]:
    """The events a stored plan read besides its own A event, from its copy of the inputs,
    in the order `parameters` writes them (step 15 of stage 3, part 2).

    `parameters` writes `"events"` only when there is one, so a copy without the
    key read none. A ValueError for an `"events"` that is not a list of one or more
    `[day, priority, light_days]`, with the day as ISO text, a priority A, B or C
    and lighter days `EventDay` takes, in day order, then priority and lighter
    days, or that holds the plan's own A event.
    """
    if "events" not in copy:
        return ()
    stored = copy["events"]
    if not isinstance(stored, list) or not stored:
        raise ValueError("a plan's events are a list of one or more")
    found: list[EventDay] = []
    for one in stored:
        if not isinstance(one, list) or len(one) != 3:
            raise ValueError("a plan's event is stored as a list of three")
        day, priority, light_days = one
        if not isinstance(day, str) or not isinstance(priority, str):
            raise ValueError("a plan's event is a day as text and a priority")
        try:
            read = date.fromisoformat(day)
            if read.isoformat() != day or priority not in _PRIORITIES:
                raise ValueError("not a day or a priority")
            found.append(
                EventDay(
                    day=read,
                    priority=_PRIORITIES[priority],
                    light_days=_whole(light_days, "an event's lighter days"),
                )
            )
        except ValueError as error:
            raise ValueError(
                "a plan's event is a day as ISO text, a priority A, B or C and the lighter"
                " days of its priority"
            ) from error
    keys = [(one.day, one.priority, one.light_days) for one in found]
    if keys != sorted(keys):
        raise ValueError("a plan's events are in day order")
    event = copy.get("event")
    own = with_own_event((), None if event is None else date.fromisoformat(event["day"]))
    if any(one in own for one in found):
        raise ValueError("a plan's events leave out its own A event")
    return tuple(found)


def events_built(copy: Mapping[str, Any]) -> tuple[EventDay, ...]:
    """The events a stored plan's week was built with (`app.planner.plan.events_of`), from
    its copy of the inputs: the events it read (`events_planned`), then its own A event
    (`"event"`) as an event of priority A (`with_own_event`)."""
    event = copy.get("event")
    return with_own_event(
        events_planned(copy), None if event is None else date.fromisoformat(event["day"])
    )


@dataclass(frozen=True)
class MarkerPlanned:
    """The marker goal a stored plan read, as `parameters` wrote it (step 16 of stage 3,
    part 2): the goal as the planner reads it, the id of its test, the threshold tests'
    hash and the place of the plan's week in the cycle, None for a plan with an A event
    (step 17 of stage 3, part 2), whose places are the event's."""

    goal: MarkerGoalRead
    test: str
    tests_sha256: str
    place: int | None


def marker_planned(copy: Mapping[str, Any]) -> MarkerPlanned | None:
    """The marker goal a stored plan read, from its copy of the inputs, or None when it read
    none (step 16 of stage 3, part 2).

    `parameters` writes `"marker"` only for a plan made with one. A ValueError for a
    `"marker"` that is not a mapping of exactly its six keys, a marker that is none of
    the three, a day that is not ISO text, a block `MarkerGoalRead` refuses, a test id
    that is not text, a hash that is not 64 hex digits in lower case, or a place that is
    not null when the copy holds an A event (`"event"` not null; step 17 of stage 3,
    part 2) nor a whole number from 0 when it holds none.
    """
    if "marker" not in copy:
        return None
    stored = _shaped(copy["marker"], frozenset(_MARKER_KEYS), "a plan's marker goal")
    marker, day, test, sha256 = (
        stored["marker"],
        stored["day"],
        stored["test"],
        stored["tests_sha256"],
    )
    if not isinstance(marker, str) or marker not in _MARKERS:
        raise ValueError("a plan's marker goal raises ftp, threshold_pace or css")
    if not isinstance(day, str):
        raise ValueError("a plan's marker goal's day is stored as ISO text")
    try:
        read = date.fromisoformat(day)
    except ValueError as error:
        raise ValueError("a plan's marker goal's day is stored as ISO text") from error
    if read.isoformat() != day:
        raise ValueError("a plan's marker goal's day is stored as ISO text")
    if not isinstance(test, str) or not test:
        raise ValueError("a plan's marker goal's test is stored as its id")
    if not isinstance(sha256, str) or _SHA256.fullmatch(sha256) is None:
        raise ValueError("the threshold tests' hash is stored as 64 hex digits")
    place: int | None
    if copy.get("event") is not None:
        if stored["place"] is not None:
            raise ValueError("a plan with an A event keeps no place of its marker goal")
        place = None
    else:
        place = _whole(stored["place"], "a plan's place in the cycle")
        if place < 0:
            raise ValueError("a plan's place in the cycle is from 0")
    goal = MarkerGoalRead(
        marker=_MARKERS[marker],
        sport=MARKERS[_MARKERS[marker]],
        day=read,
        focus_weeks=_whole(stored["focus_weeks"], "a marker goal's weeks"),
    )
    return MarkerPlanned(goal=goal, test=test, tests_sha256=sha256, place=place)


@dataclass(frozen=True)
class FocusRead:
    """What a stored plan's week makes of the marker goal its plan read (step 16 of stage 3,
    part 2; step 17 of stage 3, part 2, rulings 2, 4, 5 and 13): the goal as the copy
    holds it (`planned`), the week's focus, whether the week is the goal's test week
    (`test_week`, `focus.holds_test`) and whether its test is asked of the week builder
    (`test_asked`, `focus.asks_test`). With no A event in the copy the focus is
    `focus.focus_of` and `test_asked` is `test_week`, exactly as before."""

    planned: MarkerPlanned
    focus: Sport | None
    test_week: bool
    test_asked: bool


def focus_read(copy: Mapping[str, Any], week: Week, phase: PhaseName) -> FocusRead | None:
    """The marker goal a stored plan's week reads, from its copy of the inputs, the week
    and the week's phase as stored (`plan_week.phase`), or None when the plan read none.

    The one reading of a stored week's focus and test (step 17 of stage 3, part 2): the
    focus is `focus.focus_beside_event` and the test is asked only by `focus.asks_test`,
    each with the day of the plan's own A event in the copy (`"event"`), None when it
    holds none. The routes, the store and the editing ask it, and none of them says
    it again. Pure: no table.
    """
    planned = marker_planned(copy)
    if planned is None:
        return None
    event = copy.get("event")
    event_day = None if event is None else date.fromisoformat(event["day"])
    return FocusRead(
        planned=planned,
        focus=focus.focus_beside_event(planned.goal, week, phase, event_day),
        test_week=focus.holds_test(planned.goal, week),
        test_asked=focus.asks_test(planned.goal, week, phase, event_day),
    )


def test_sentence(read: FocusRead | None, left_out: bool) -> str | None:
    """The sentence a generated week says of its test, or None (step 17 of stage 3, part
    2, ruling 5): `focus.TEST_IN_LAST_WEEKS` for a test week whose test is not asked,
    whatever its sessions; `focus.TEST_LEFT_OUT` for one whose test is asked when
    `left_out` (`test_left_out`, its caller's answer for an edited week included);
    None for any other week. With no A event in the copy every test week asks its
    test, so it says `TEST_LEFT_OUT` or nothing, as before."""
    if read is None or not read.test_week:
        return None
    if not read.test_asked:
        return focus.TEST_IN_LAST_WEEKS
    return focus.TEST_LEFT_OUT if left_out else None


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_sentence.__test__ = False  # type: ignore[attr-defined]


def test_left_out(
    copy: Mapping[str, Any], week_start: date, phase: PhaseName, sessions: Iterable[Any]
) -> bool:
    """Whether a generated week was the test week of the marker goal its plan read, asked
    its test, and holds no session of the test (step 16 of stage 3, part 2;
    `focus.TEST_LEFT_OUT` says it).

    `phase` is the week's phase as stored, and whether the test was asked is
    `focus_read`'s (step 17 of stage 3, part 2): a test week in the last weeks before
    the plan's A event asked none, so it left none out (`test_sentence` says it
    otherwise). `sessions` are the week's sessions that stand, each naming its template
    (`template_id`): a test skipped or deleted by hand is not held. False for a copy
    that read no goal and for a week that is not its test week. Its caller answers
    False for an edited week, as for the double days left out. Pure: no table.
    """
    read = focus_read(copy, week_of(week_start), phase)
    if read is None or not read.test_asked:
        return False
    return all(one.template_id != read.planned.test for one in sessions)


# A name that starts with `test_` is collected by pytest wherever it is imported.
test_left_out.__test__ = False  # type: ignore[attr-defined]


def same_inputs(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    """Whether two copies of `parameters` would make the same plan: equal in every field
    but `today`, `series_last_day`, `brief_by`, `brief_why` and `warnings`
    (`NOT_COMPARED`).

    Decided by the athlete on 2026-12-04: the same plan twice writes nothing.
    That the first two do not count is a ruling: no number follows from them
    once the others are read; the next two, who filled a brief and why, are a
    ruling approved with the plan of the week brief (stage 3) for the same
    reason; the last, the warnings stored with the week a load taken as typed
    made (2026-12-11), is what that week found, not an input. Any other field one
    copy has and the other lacks differs.
    """

    def compared(copy: Mapping[str, Any]) -> dict[str, Any]:
        return {key: value for key, value in copy.items() if key not in NOT_COMPARED}

    return compared(one) == compared(other)
