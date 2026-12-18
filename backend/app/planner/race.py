"""The numbers of a race day (step B1 of stage 5).

`race_day(event, snapshot)` gives what the event asks on its own day: each leg in
the order it is raced, the range it is raced at, the run's heart rate ceiling
where it has one, the swim's and the run's times where the leg has a length, and
the warm-up before the start. The numbers are the file's
(`app.methodology.race.numbers`), proposed on 2026-12-18 and not yet accepted by
the athlete; how a range becomes whole numbers is `app.planner.targets.resolve`,
the one place that does it for a planned session too.

A race day stands apart from the week's planned sessions (the checker's ruling 2):
it is not a `PlannedSession`, the validator does not read it, and 10.5's rule
for a planned outdoor ride is unchanged. It is worked out when asked and stored
nowhere.

Which row of the file a leg takes:

- a triathlon of a named format, that format's row for every leg; a custom
  triathlon, each leg the row of the band its own length is in (ruling 6);
- a running event by its distance, or with only a duration by its duration;
- a cycling event by its duration; with only a distance it has no range and no
  warm-up, and says that a duration is needed: no speed is assumed (ruling 4);
- a swimming event by its distance; with only a duration, likewise none, and it
  says that a distance is needed (a reading of ruling 4 by the writer of B1).

A leg whose threshold the snapshot lacks keeps its shares, resolves to nothing,
and names the threshold missing. Pure: no table, no clock.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from typing import Literal, Protocol

from app.methodology.race.numbers import (
    LoadedRaceDay,
    RaceDayNumbers,
    TriathlonRow,
    Warmup,
    WarmupRepeat,
    WarmupStep,
    band_of,
    load_race_day,
)
from app.methodology.schema import (
    NAMED_FORMATS,
    CssTarget,
    FtpTarget,
    LthrTarget,
    Sport,
    ThresholdPaceTarget,
)
from app.planner.model import Anchor, Fractions, Resolved, Snapshot, TargetRange
from app.planner.targets import METRES_IN_A_PACE, nearest_whole, resolve

Discipline = Literal["cycling", "running", "swimming", "triathlon"]
# A threshold a race day reads: the bike's FTP and LTHR, the run's threshold pace
# and LTHR, the swim's CSS.
Threshold = Literal["ftp", "lthr", "threshold_pace", "run_lthr", "css"]
StepKind = Literal["warmup", "work", "recovery"]

METRES_IN_A_KILOMETRE = 1000
# Shorter than this, a leg or a warm-up's effort by heart rate is said to lag
# (the checker's ruling 3): the cut point of the cycling row under 30 minutes.
HEART_RATE_LAGS_UNDER = 30 * 60

# Fixed sentences, in plain English, with no number and nothing of the athlete's.
HEART_RATE_LAGS = (
    "Heart rate lags in the first minutes of an effort: the range of power says the effort."
)
RIDE_NEEDS_A_DURATION = (
    "The ride's range needs the event's duration: no speed is assumed from its distance."
)
SWIM_NEEDS_A_DISTANCE = (
    "The swim's range needs the event's distance: no speed is assumed from its duration."
)
MISSING: dict[Threshold, str] = {
    "ftp": "The FTP is not set, so the ride's range of power is not worked out.",
    "lthr": "The bike's LTHR is not set, so the ride's heart rates are not worked out.",
    "threshold_pace": "The run's threshold pace is not set, so the run's paces are not worked out.",
    "run_lthr": "The run's LTHR is not set, so the run's heart rate ceiling is not worked out.",
    "css": "The CSS is not set, so the swim's paces are not worked out.",
}

# The order a triathlon's legs are raced in.
TRIATHLON_LEGS: tuple[Sport, ...] = ("swim", "bike", "run")


class RaceEvent(Protocol):
    """An event as far as its race day goes: a stored goal (`app.db.models.Goal`), or a
    made-up one.

    `format` and the three legs, in whole metres, for a triathlon; `distance_m` and
    `duration_s` for any other discipline, at least one of the two.
    """

    @property
    def discipline(self) -> str | None: ...

    @property
    def format(self) -> str | None: ...

    @property
    def swim_m(self) -> int | None: ...

    @property
    def bike_m(self) -> int | None: ...

    @property
    def run_m(self) -> int | None: ...

    @property
    def distance_m(self) -> int | None: ...

    @property
    def duration_s(self) -> int | None: ...


@dataclass(frozen=True)
class RaceTarget:
    """A range as the file gives it, and resolved against the snapshot.

    `range` is a share of the LTHR (a ride), of the threshold speed (a run), or an
    offset from the CSS in seconds per 100 m (a swim), the smaller first.
    `resolved` is its ends in whole beats per minute, seconds per kilometre or
    seconds per 100 m, the smaller first (so a pace's faster end first), or None
    when the snapshot lacks the threshold. A ride's `power_equivalent` is the
    share of FTP it stands for and `watts` that share in whole watts, or None
    without an FTP; neither is there for a run or a swim.
    """

    anchor: Anchor
    range: TargetRange
    resolved: Resolved | None
    power_equivalent: Fractions | None = None
    watts: Resolved | None = None


@dataclass(frozen=True)
class RaceCeiling:
    """A run's heart rate ceiling: a share of the run's LTHR below 1, and in whole beats
    per minute, or None without the run's LTHR."""

    share: float
    beats: int | None


@dataclass(frozen=True)
class RaceStep:
    """A stretch of a warm-up, by time, at its target."""

    kind: StepKind
    seconds: int
    target: RaceTarget


@dataclass(frozen=True)
class RaceRepeat:
    """Steps done `count` times over."""

    count: int
    steps: tuple[RaceStep, ...]


@dataclass(frozen=True)
class RaceWarmup:
    """The warm-up in one sport: its steps, its length in seconds, and the fixed
    sentences that apply to it."""

    sport: Sport
    items: tuple[RaceStep | RaceRepeat, ...]
    seconds: int
    sentences: tuple[str, ...]


@dataclass(frozen=True)
class RaceLeg:
    """One leg of the race.

    `row` is the row of the file it takes. `metres` is its length where the event
    gives one; `seconds` the event's duration for a single-sport event that gives
    one, never for a triathlon's leg. `target` is None only where no row can be
    chosen (a cycling event with only a distance, a swimming event with only a
    duration), and `row` is then None too. `hr_ceiling` is a run's where its row
    has one. `times` are the whole seconds the leg takes at the two ends of its
    resolved paces, the faster first, for a swim and a run with a length.
    `missing` names the thresholds the leg's numbers need and the snapshot lacks;
    `sentences` are the fixed sentences that apply.
    """

    sport: Sport
    row: str | None
    metres: int | None
    seconds: int | None
    target: RaceTarget | None
    hr_ceiling: RaceCeiling | None
    times: Resolved | None
    missing: tuple[Threshold, ...]
    sentences: tuple[str, ...]


@dataclass(frozen=True)
class RaceDay:
    """An event's race day: its legs in the order raced and its warm-ups in the order
    done, the run's before the swim's in a triathlon. A warm-up of no step is left out."""

    discipline: Discipline
    legs: tuple[RaceLeg, ...]
    warmups: tuple[RaceWarmup, ...]


@cache
def shipped() -> LoadedRaceDay:
    """The file that ships, read once."""
    return load_race_day()


_AnyTarget = LthrTarget | ThresholdPaceTarget | CssTarget


def _target(target: _AnyTarget, snapshot: Snapshot) -> RaceTarget:
    resolved = resolve(target.anchor, target.range, snapshot)
    if isinstance(target, LthrTarget):
        watts = resolve("ftp", target.power_equivalent, snapshot)
        return RaceTarget(target.anchor, target.range, resolved, target.power_equivalent, watts)
    return RaceTarget(target.anchor, target.range, resolved)


def _missing(sport: Sport, snapshot: Snapshot, *, ceiling: bool) -> tuple[Threshold, ...]:
    needed: dict[Sport, tuple[tuple[Threshold, float | None], ...]] = {
        "bike": (("lthr", snapshot.lthr), ("ftp", snapshot.ftp)),
        "run": (("threshold_pace", snapshot.threshold_pace),)
        + ((("run_lthr", snapshot.run_lthr),) if ceiling else ()),
        "swim": (("css", snapshot.css),),
    }
    return tuple(name for name, value in needed[sport] if value is None)


def _times(sport: Sport, metres: int | None, resolved: Resolved | None) -> Resolved | None:
    """The whole seconds a swim or a run of `metres` takes at each end of its resolved
    paces, the faster first; None for a ride, a leg of no length or no pace."""
    if sport == "bike" or metres is None or resolved is None:
        return None
    per = METRES_IN_A_PACE if sport == "swim" else METRES_IN_A_KILOMETRE
    fast, slow = resolved
    return nearest_whole(fast * metres / per), nearest_whole(slow * metres / per)


def _leg(
    sport: Sport,
    row: str,
    target: _AnyTarget,
    ceiling: float | None,
    snapshot: Snapshot,
    *,
    metres: int | None,
    seconds: int | None,
) -> RaceLeg:
    resolved = _target(target, snapshot)
    hr_ceiling = None
    if ceiling is not None:
        lthr = snapshot.run_lthr
        hr_ceiling = RaceCeiling(ceiling, None if lthr is None else nearest_whole(lthr * ceiling))
    missing = _missing(sport, snapshot, ceiling=ceiling is not None)
    sentences = [MISSING[name] for name in missing]
    if sport == "bike" and seconds is not None and seconds < HEART_RATE_LAGS_UNDER:
        sentences.insert(0, HEART_RATE_LAGS)
    return RaceLeg(
        sport=sport,
        row=row,
        metres=metres,
        seconds=seconds,
        target=resolved,
        hr_ceiling=hr_ceiling,
        times=_times(sport, metres, resolved.resolved),
        missing=missing,
        sentences=tuple(sentences),
    )


def _no_leg(sport: Sport, metres: int | None, seconds: int | None, sentence: str) -> RaceLeg:
    return RaceLeg(
        sport=sport,
        row=None,
        metres=metres,
        seconds=seconds,
        target=None,
        hr_ceiling=None,
        times=None,
        missing=(),
        sentences=(sentence,),
    )


def _step(step: WarmupStep, race: _AnyTarget, snapshot: Snapshot) -> RaceStep:
    target = race if step.target is None else step.target
    if isinstance(target, FtpTarget):
        # Cannot happen: the loader holds a warm-up's targets to its sport's anchor.
        raise ValueError("a race day's ride is by heart rate")
    return RaceStep(step.type, step.duration, _target(target, snapshot))


def _lags(step: RaceStep) -> bool:
    """Whether a warm-up's effort is by heart rate and too short for the heart to follow."""
    return (
        step.kind == "work"
        and step.target.anchor == "lthr"
        and (step.seconds < HEART_RATE_LAGS_UNDER)
    )


def _warmup(sport: Sport, steps: Warmup, race: _AnyTarget, snapshot: Snapshot) -> RaceWarmup | None:
    if not steps:
        return None
    items: list[RaceStep | RaceRepeat] = []
    seconds = 0
    plain: list[RaceStep] = []
    for item in steps:
        if isinstance(item, WarmupRepeat):
            inner = tuple(_step(one, race, snapshot) for one in item.steps)
            items.append(RaceRepeat(item.count, inner))
            seconds += item.count * sum(one.seconds for one in inner)
            plain.extend(inner)
        else:
            one = _step(item, race, snapshot)
            items.append(one)
            seconds += one.seconds
            plain.append(one)
    sentences = (HEART_RATE_LAGS,) if any(_lags(one) for one in plain) else ()
    return RaceWarmup(sport, tuple(items), seconds, sentences)


def _warmups(found: Sequence[RaceWarmup | None]) -> tuple[RaceWarmup, ...]:
    return tuple(one for one in found if one is not None)


def _triathlon(event: RaceEvent, numbers: RaceDayNumbers, snapshot: Snapshot) -> RaceDay:
    table = numbers.triathlon
    rows: dict[str, TriathlonRow] = {row.id: row for row in table.rows}
    lengths: dict[Sport, int | None] = {
        "swim": event.swim_m,
        "bike": event.bike_m,
        "run": event.run_m,
    }
    chosen: dict[Sport, str] = {}
    for sport in TRIATHLON_LEGS:
        length = lengths[sport]
        if length is None:
            raise ValueError("a triathlon has the length of each leg")
        if event.format in NAMED_FORMATS:
            chosen[sport] = event.format
        elif event.format == "custom":
            chosen[sport] = band_of(getattr(table.bands, sport), length).row
        else:
            raise ValueError("a triathlon's format is a named one or custom")
    legs = []
    for sport in TRIATHLON_LEGS:
        row = rows[chosen[sport]]
        target: _AnyTarget = (
            row.swim if sport == "swim" else row.bike if sport == "bike" else row.run
        )
        ceiling = row.hr_ceiling if sport == "run" else None
        legs.append(
            _leg(sport, row.id, target, ceiling, snapshot, metres=lengths[sport], seconds=None)
        )
    # The warm-up of the row the bike leg takes: the leg that holds most of the race's
    # time (the proposal's pick). Each sport's race range is its own leg's.
    by_sport = {leg.sport: rows[chosen[leg.sport]] for leg in legs}
    races: dict[Sport, _AnyTarget] = {
        "swim": by_sport["swim"].swim,
        "bike": by_sport["bike"].bike,
        "run": by_sport["run"].run,
    }
    warmup_row = by_sport["bike"]
    warmups = _warmups(
        [
            _warmup(block.sport, block.steps, races[block.sport], snapshot)
            for block in warmup_row.warmup
        ]
    )
    return RaceDay("triathlon", tuple(legs), warmups)


def _running(event: RaceEvent, numbers: RaceDayNumbers, snapshot: Snapshot) -> RaceDay:
    table = numbers.running
    if event.distance_m is not None:
        band = band_of(table.by_distance, event.distance_m).row
    elif event.duration_s is not None:
        band = band_of(table.by_duration, event.duration_s).row
    else:
        raise ValueError("a running event has a distance or a duration")
    row = next(one for one in table.rows if one.id == band)
    leg = _leg(
        "run",
        row.id,
        row.run,
        row.hr_ceiling,
        snapshot,
        metres=event.distance_m,
        seconds=event.duration_s,
    )
    return RaceDay("running", (leg,), _warmups([_warmup("run", row.warmup, row.run, snapshot)]))


def _cycling(event: RaceEvent, numbers: RaceDayNumbers, snapshot: Snapshot) -> RaceDay:
    table = numbers.cycling
    if event.duration_s is None:
        if event.distance_m is None:
            raise ValueError("a cycling event has a distance or a duration")
        leg = _no_leg("bike", event.distance_m, None, RIDE_NEEDS_A_DURATION)
        return RaceDay("cycling", (leg,), ())
    band = band_of(table.by_duration, event.duration_s).row
    row = next(one for one in table.rows if one.id == band)
    leg = _leg(
        "bike",
        row.id,
        row.bike,
        None,
        snapshot,
        metres=event.distance_m,
        seconds=event.duration_s,
    )
    return RaceDay("cycling", (leg,), _warmups([_warmup("bike", row.warmup, row.bike, snapshot)]))


def _swimming(event: RaceEvent, numbers: RaceDayNumbers, snapshot: Snapshot) -> RaceDay:
    table = numbers.swimming
    if event.distance_m is None:
        if event.duration_s is None:
            raise ValueError("a swimming event has a distance or a duration")
        leg = _no_leg("swim", None, event.duration_s, SWIM_NEEDS_A_DISTANCE)
        return RaceDay("swimming", (leg,), ())
    band = band_of(table.by_distance, event.distance_m).row
    row = next(one for one in table.rows if one.id == band)
    leg = _leg(
        "swim",
        row.id,
        row.swim,
        None,
        snapshot,
        metres=event.distance_m,
        seconds=event.duration_s,
    )
    return RaceDay("swimming", (leg,), _warmups([_warmup("swim", row.warmup, row.swim, snapshot)]))


def race_day(
    event: RaceEvent, snapshot: Snapshot, *, numbers: RaceDayNumbers | None = None
) -> RaceDay:
    """The race day of `event` against the thresholds of `snapshot`.

    `numbers` is the file's data, the shipped file's when None. A ValueError for an
    event no stored goal can be: another discipline, a triathlon without a format or a
    leg, another event with neither a distance nor a duration.
    """
    file = shipped().file if numbers is None else numbers
    if event.discipline == "triathlon":
        return _triathlon(event, file, snapshot)
    if event.discipline == "running":
        return _running(event, file, snapshot)
    if event.discipline == "cycling":
        return _cycling(event, file, snapshot)
    if event.discipline == "swimming":
        return _swimming(event, file, snapshot)
    raise ValueError("an event's discipline is cycling, running, swimming or triathlon")
