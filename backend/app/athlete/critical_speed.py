"""The threshold pace the run's model would propose, from critical speed (spec 3.1, 8.3).

Step A2 of stage 5. Spec 8.3: a run's threshold pace is proposed from "a linear fit of
distance against time for best efforts between 3 and 30 minutes on runs flagged as
flat enough". Each run's best efforts are worked out from its streams and stored, as
recorded and flat-equivalent (`app.athlete.run_curve`, `app.athlete.compute`). Here:

- **Which efforts** feed the fit is an argument, `Way`, because it is settled by
  counts and accepted by the athlete: `recorded_flat`, the recorded efforts of the
  outdoor runs whose grade factor lies within `FLAT_ENOUGH`; or `flat_equivalent`, the
  flat-equivalent efforts of every outdoor run.
- **The athlete's efforts** over a period are the best of those runs' at each
  duration, a tie going to the later run, as for the power curve
  (`app.athlete.curve`); the period is its last 90 days.
- **The fit** is an ordinary least-squares line of distance on time, every duration
  weighing the same (`distance = CS x t + D'`), like the bike's cross-check of work on
  time (`app.athlete.ftp.fit`). Its slope is the critical speed in metres per second
  and its intercept the distance above it, D', in metres.
- **The proposal** is 1000 / critical speed, in whole seconds per kilometre, a half
  going to the slower second.
- **The verdict** holds it against the pace in force. Only a faster pace is ever a
  proposal, as only a higher FTP is (8.2): a best effort shows what was run, never
  what could have been.

Pure functions: nothing here reads a stream or touches the database, chooses a day or
writes a threshold. No route reads them yet.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, cast

from app.athlete.curve import windows
from app.athlete.run_curve import CURVE_DURATIONS

Way = Literal["recorded_flat", "flat_equivalent"]
WAYS: tuple[Way, ...] = ("recorded_flat", "flat_equivalent")

Verdict = Literal["no_fit", "candidate", "faster", "in_line", "slower"]

# Why no fit stands, in the order the cases are tried: the first that applies.
NoFit = Literal[
    "no_efforts", "too_few_durations", "shortest_too_long", "longest_too_short", "not_above_zero"
]
NO_FITS: tuple[NoFit, ...] = (
    "no_efforts",
    "too_few_durations",
    "shortest_too_long",
    "longest_too_short",
    "not_above_zero",
)

# A run is flat enough for its recorded efforts to count when its grade factor lies
# within these, both ends included. Proposed, to be accepted by the athlete (step A2
# of stage 5).
FLAT_ENOUGH = (0.98, 1.02)

# The fit stands with efforts at this many durations at least. Proposed, to be
# accepted by the athlete (step A2 of stage 5).
MINIMUM_DURATIONS = 3
# The shortest of them is at most this many seconds. Proposed, to be accepted by the
# athlete (step A2 of stage 5).
SHORTEST_AT_MOST = 360
# The longest of them is at least this many seconds. Proposed, to be accepted by the
# athlete (step A2 of stage 5).
LONGEST_AT_LEAST = 900

# The durations a fit reads: those stored, from 3 to 30 minutes (spec 8.3).
FIT_SECONDS = CURVE_DURATIONS

# How far, in percent of the pace in force, the proposal has to stand from it to be
# more than in line with it. Proposed, to be accepted by the athlete (step A2 of
# stage 5): the bike's margin (`app.athlete.ftp.MARGIN_PERCENT`).
MARGIN_PERCENT = 2

METRES_PER_KILOMETRE = 1000


@dataclass(frozen=True)
class RunCurves:
    """What the fit needs to know about one run that counts."""

    day: date
    indoor: bool | None
    grade_factor: float | None
    # Best distances in metres by duration in seconds (`app.athlete.run_curve`).
    recorded: Mapping[int, float]
    # None for a run with no altitude profile.
    flat: Mapping[int, float] | None


@dataclass(frozen=True)
class DistanceCurve:
    """One run's best distances that feed the fit, and its day."""

    day: date
    best: Mapping[int, float]


@dataclass(frozen=True)
class RunEffort:
    """The furthest distance covered in one duration, and the day of the run that did it."""

    seconds: int
    metres: float
    day: date


@dataclass(frozen=True)
class Fit:
    # The efforts that entered it, shortest first.
    efforts: tuple[RunEffort, ...]
    # Metres per second.
    critical_speed: float
    # Metres: the intercept.
    d_prime: float


@dataclass(frozen=True)
class Assessment:
    fit: Fit | None
    # What would be confirmed: 1000 / critical speed in whole seconds per km.
    pace: int | None
    # The pace in force, in whole seconds per km, or None.
    in_force: int | None
    # (pace - in force) / in force: below zero for a faster pace.
    share: float | None
    verdict: Verdict
    # Why no fit stands, with the verdict no_fit; None otherwise.
    no_fit: NoFit | None = None


def curves_for(way: Way, runs: Iterable[RunCurves]) -> list[DistanceCurve]:
    """The curves of the runs that feed the fit in `way`; an indoor run never does.

    A run whose `indoor` is not known counts as outdoors, as for the grade factor.
    """
    chosen: list[DistanceCurve] = []
    low, high = FLAT_ENOUGH
    for run in runs:
        if run.indoor:
            continue
        if way == "recorded_flat":
            if run.grade_factor is not None and low <= run.grade_factor <= high:
                chosen.append(DistanceCurve(run.day, run.recorded))
        elif run.flat is not None:
            chosen.append(DistanceCurve(run.day, run.flat))
    return chosen


def in_last_90_days(curves: Iterable[DistanceCurve], today: date) -> list[DistanceCurve]:
    """The curves of runs within the 90 days that end `today` (`app.athlete.curve.windows`)."""
    period = windows(today)[0]
    first_day, last_day = cast(date, period.first_day), cast(date, period.last_day)
    return [curve for curve in curves if first_day <= curve.day <= last_day]


def best_efforts(curves: Iterable[DistanceCurve]) -> list[RunEffort]:
    """The best of the runs at each duration any of them reaches, shortest first.

    When two runs tie, the later one holds the best, as for the power curve.
    """
    best: dict[int, RunEffort] = {}
    for curve in curves:
        for seconds, metres in curve.best.items():
            held = best.get(seconds)
            if held is None or (metres, curve.day) > (held.metres, held.day):
                best[seconds] = RunEffort(seconds=seconds, metres=metres, day=curve.day)
    return [best[seconds] for seconds in sorted(best)]


def fit(efforts: Sequence[RunEffort]) -> Fit | None:
    """The fit of `fit_or_why`, or None where none stands."""
    found = fit_or_why(efforts)
    return found if isinstance(found, Fit) else None


def fit_or_why(efforts: Sequence[RunEffort]) -> Fit | NoFit:
    """The fit of distance on time over the efforts at `FIT_SECONDS`, or why none stands.

    The cases, the first that applies: no effort at all (no run of the period has
    any); efforts at fewer than `MINIMUM_DURATIONS` of those durations; the shortest
    longer than `SHORTEST_AT_MOST`; the longest shorter than `LONGEST_AT_LEAST`; a
    critical speed not above zero.
    """
    if not efforts:
        return "no_efforts"
    used = tuple(
        sorted(
            (effort for effort in efforts if effort.seconds in FIT_SECONDS),
            key=lambda effort: effort.seconds,
        )
    )
    if len({effort.seconds for effort in used}) < MINIMUM_DURATIONS:
        return "too_few_durations"
    if used[0].seconds > SHORTEST_AT_MOST:
        return "shortest_too_long"
    if used[-1].seconds < LONGEST_AT_LEAST:
        return "longest_too_short"
    times = [float(effort.seconds) for effort in used]
    distances = [effort.metres for effort in used]
    mean_time = sum(times) / len(times)
    mean_distance = sum(distances) / len(distances)
    covariance = sum(
        (t - mean_time) * (d - mean_distance) for t, d in zip(times, distances, strict=True)
    )
    spread = sum((t - mean_time) ** 2 for t in times)
    critical_speed = covariance / spread
    if critical_speed <= 0:
        return "not_above_zero"
    return Fit(
        efforts=used,
        critical_speed=critical_speed,
        d_prime=mean_distance - critical_speed * mean_time,
    )


def pace_of(critical_speed: float) -> int:
    """1000 / critical speed in whole seconds per kilometre, a half going to the slower."""
    return math.floor(METRES_PER_KILOMETRE / critical_speed + 0.5)


def assess(efforts: Sequence[RunEffort], in_force: int | None) -> Assessment:
    """The fit, its pace and the verdict against the pace in force (None: none).

    - no_fit: no fit stands; `no_fit` says why (`fit_or_why`).
    - candidate: there is no pace in force; nothing to hold the pace against.
    - faster: more than MARGIN_PERCENT faster than the pace in force. The only
      verdict that is a proposal.
    - in_line: within MARGIN_PERCENT of it, either side, both ends included.
    - slower: more than MARGIN_PERCENT slower. Never proposed.
    """
    found = fit_or_why(efforts)
    if not isinstance(found, Fit):
        return Assessment(None, None, in_force, None, "no_fit", found)
    pace = pace_of(found.critical_speed)
    if in_force is None:
        return Assessment(found, pace, None, None, "candidate")
    return Assessment(
        found, pace, in_force, (pace - in_force) / in_force, verdict_of(pace, in_force)
    )


def verdict_of(pace: int, in_force: int) -> Verdict:
    """Faster, in line or slower: `pace` against `in_force`, both in seconds per km."""
    # Both are whole seconds, so "more than 2%" is decided in whole numbers.
    apart = pace - in_force
    if 100 * -apart > MARGIN_PERCENT * in_force:
        return "faster"
    if 100 * apart > MARGIN_PERCENT * in_force:
        return "slower"
    return "in_line"


def assess_on(way: Way, runs: Sequence[RunCurves], today: date, in_force: int | None) -> Assessment:
    """The assessment of `way` on `today`, from the runs of the 90 days that end then."""
    return assess(best_efforts(in_last_90_days(curves_for(way, runs), today)), in_force)
