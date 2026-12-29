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

The way was decided by the athlete on 2026-12-21 ("Hill-corrected, every outdoor
run"): `WAY`, the flat-equivalent efforts of every outdoor run. Only a faster pace is
ever proposed, as was said in the option chosen. The fit's limits (`MINIMUM_DURATIONS`,
`SHORTEST_AT_MOST`, `LONGEST_AT_LEAST`), the margin (`MARGIN_PERCENT`) and a first pace
taken with none in force (`MAY_BE_TAKEN`) were accepted by the athlete on 2026-12-21,
as built. The local history could not try the fit (R393): the first real proposals
come from production.

The functions above the line are pure: nothing there reads a stream or touches the
database, chooses a day or writes a threshold. Below it, `evidence` reads the stored
curves of the runs of the last 90 days, as `app.athlete.ftp.evidence` reads the rides',
and writes nothing; `GET /athlete/threshold-proposals`, taking the pace
(`app.athlete.thresholds`) and Statistics' pace curve (`app.api.stats_pace_curve`) read it.
"""

import math
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, cast

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION, RUN_CURVE, RUN_FLAT_CURVE, to_compute
from app.athlete.curve import Window, windows
from app.athlete.run_curve import CURVE_DURATIONS
from app.db.models import Activity, ActivityCurve
from app.ingestion.streams import to_fetch

Way = Literal["recorded_flat", "flat_equivalent"]
WAYS: tuple[Way, ...] = ("recorded_flat", "flat_equivalent")

# Which efforts feed the fit: decided by the athlete on 2026-12-21, step A2 of stage 5
# ("Hill-corrected, every outdoor run"). The measurement could not settle it: on the
# local copy no day of the past year had a fit either way (R393).
WAY: Way = "flat_equivalent"

Verdict = Literal["no_fit", "candidate", "faster", "in_line", "slower"]
# The verdicts under which the pace may be taken as our estimate: a proposal, and, with
# no pace in force, a candidate, as the FTP's candidate may be (3.1). A pace in line
# with the one in force, or slower, is never taken. Accepted by the athlete on
# 2026-12-21, as built ("with no pace set, the estimate can be your first", R395).
MAY_BE_TAKEN: tuple[Verdict, ...] = ("candidate", "faster")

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
# within these, both ends included. Proposed (step A2 of stage 5); the way not chosen
# (`WAY`), so the acceptance of 2026-12-21 did not name it and it stays proposed.
FLAT_ENOUGH = (0.98, 1.02)

# The fit stands with efforts at this many durations at least. Accepted by the athlete
# on 2026-12-21, as built (step A2 of stage 5).
MINIMUM_DURATIONS = 3
# The shortest of them is at most this many seconds. Accepted by the athlete on
# 2026-12-21, as built (step A2 of stage 5).
SHORTEST_AT_MOST = 360
# The longest of them is at least this many seconds. Accepted by the athlete on
# 2026-12-21, as built (step A2 of stage 5).
LONGEST_AT_LEAST = 900

# The durations a fit reads: those stored, from 3 to 30 minutes (spec 8.3), over the
# last 90 days; accepted by the athlete on 2026-12-21, as built.
FIT_SECONDS = CURVE_DURATIONS

# How far, in percent of the pace in force, the proposal has to stand from it to be
# more than in line with it. Accepted by the athlete on 2026-12-21, as built (step A2
# of stage 5): the bike's margin (`app.athlete.ftp.MARGIN_PERCENT`).
MARGIN_PERCENT = 2

MARGIN_SHARE = MARGIN_PERCENT / 100

METRES_PER_KILOMETRE = 1000

# Why no fit stands, in fixed sentences a screen repeats (step A2 of stage 5). They
# hold the limits above and no value of the athlete's.
NO_FIT_SENTENCES: dict[NoFit, str] = {
    "no_efforts": (
        "No outdoor run of the last 90 days with an altitude profile lasts 3 minutes,"
        " so there is no pace to propose"
    ),
    "too_few_durations": (
        f"Your outdoor runs of the last 90 days reach fewer than {MINIMUM_DURATIONS} of the"
        " durations from 3 to 30 minutes, so there is no pace to propose"
    ),
    "shortest_too_long": (
        f"Your shortest best effort of the last 90 days is longer than"
        f" {SHORTEST_AT_MOST // 60} minutes, so there is no pace to propose"
    ),
    "longest_too_short": (
        f"No outdoor run of the last 90 days with an altitude profile lasts"
        f" {LONGEST_AT_LEAST // 60} minutes, so there is no pace to propose"
    ),
    "not_above_zero": (
        "Your best efforts of the last 90 days do not point to a speed above zero,"
        " so there is no pace to propose"
    ),
}

# What the proposal assumes, a fixed sentence a screen repeats, as the FTP's from
# shorter efforts has one (`app.athlete.ftp.SHORTER_ASSUMES`).
ASSUMES = (
    "This pace comes from your best 3- to 30-minute efforts on outdoor runs of the last"
    " 90 days, each corrected for hills by grade-adjusted pace. It assumes each was run as"
    " hard as you could hold for that long; if some were not, it can be too slow or too"
    " fast."
)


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

    @property
    def d_prime_metres(self) -> int:
        """The distance above critical speed in whole metres, a half going up."""
        return math.floor(self.d_prime + 0.5)


@dataclass(frozen=True)
class FittedPace:
    """What the fit gives at one duration: the distance, and its pace."""

    seconds: int
    # Unrounded.
    metres: float
    # Whole seconds per kilometre.
    pace: int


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


def pace_over(metres: float, seconds: float) -> int | None:
    """The pace of a distance covered in a time, in whole seconds per kilometre, rounded as
    `pace_of` rounds: a half going to the slower. None for no distance, which has no pace."""
    if metres <= 0:
        return None
    return math.floor(METRES_PER_KILOMETRE * seconds / metres + 0.5)


def fitted_curve(found: Fit) -> tuple[FittedPace, ...]:
    """The distance the fit gives, critical speed x seconds + D', and its pace, at each of
    `CURVE_DURATIONS` from the shortest effort fitted to the longest.

    A duration at which the line gives no distance is left out: it has no pace.
    """
    first, last = found.efforts[0].seconds, found.efforts[-1].seconds
    points = []
    for seconds in CURVE_DURATIONS:
        if not first <= seconds <= last:
            continue
        metres = found.critical_speed * seconds + found.d_prime
        pace = pace_over(metres, seconds)
        if pace is not None:
            points.append(FittedPace(seconds=seconds, metres=metres, pace=pace))
    return tuple(points)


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


# --- stored ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Evidence:
    """What the proposal stands on: the runs' best efforts of the last 90 days."""

    # The period, on the athlete's calendar: today and the 89 days before.
    first_day: date
    last_day: date
    # The best of the period's runs at each duration, shortest first (`best_efforts`).
    efforts: tuple[RunEffort, ...]
    # How many runs those efforts were taken from.
    runs: int
    # Outdoor runs of the period whose streams are still to fetch or whose numbers are
    # still to compute: once done, they may change the efforts.
    waiting: int


def stored_runs(session: Session, athlete_id: uuid.UUID, period: Window) -> list[RunCurves]:
    """The stored curves of the runs of `period`, whichever way they are to be read.

    Only of runs that count (`Activity.counts`) and carry numbers of the current formulas,
    as for the rides (`app.athlete.ftp.evidence`): a curve of older formulas waits to be
    computed again. A run with no stored curve is not among them, and an indoor one is, for
    `curves_for` to leave out. The grade factor is not read: only `recorded_flat`, which is
    not the athlete's way (`WAY`), asks for it.
    """
    runs: dict[uuid.UUID, tuple[date, bool | None, dict[str, dict[int, float]]]] = {}
    within = [Activity.athlete_id == athlete_id, Activity.counts, Activity.sport == "run"]
    if period.first_day is not None:
        within.append(Activity.local_date >= period.first_day)
    if period.last_day is not None:
        within.append(Activity.local_date <= period.last_day)
    for activity_id, day, indoor, kind, durations, best_values in session.execute(
        select(
            Activity.id,
            Activity.local_date,
            Activity.indoor,
            ActivityCurve.kind,
            ActivityCurve.durations,
            ActivityCurve.best_values,
        )
        .join(ActivityCurve, ActivityCurve.activity_id == Activity.id)
        .where(
            *within,
            Activity.model_version == MODEL_VERSION,
            ActivityCurve.kind.in_((RUN_CURVE, RUN_FLAT_CURVE)),
        )
    ):
        _, _, curves = runs.setdefault(activity_id, (day, indoor, {}))
        curves[kind] = dict(zip(durations, best_values, strict=True))
    return [
        RunCurves(
            day=day,
            indoor=indoor,
            grade_factor=None,
            recorded=curves.get(RUN_CURVE, {}),
            flat=curves.get(RUN_FLAT_CURVE),
        )
        for day, indoor, curves in runs.values()
    ]


def evidence(session: Session, athlete_id: uuid.UUID, today: date) -> Evidence:
    """The best efforts of the runs that count in the 90 days that end `today`, in `WAY`.

    `today` is today on the athlete's calendar. The runs are those of `stored_runs`. An
    indoor run never feeds the fit, whatever is stored for it. Reads a few columns and
    writes nothing.
    """
    period = windows(today)[0]
    first_day, last_day = cast(date, period.first_day), cast(date, period.last_day)
    # The way's own choice of runs (only `flat_equivalent` is ever read here).
    chosen = curves_for(WAY, stored_runs(session, athlete_id, period))
    waiting = session.scalars(
        select(func.count())
        .select_from(Activity)
        # The same two conditions the sync goes by, so what waits here is what it will do;
        # an indoor run would bring nothing.
        .where(
            Activity.athlete_id == athlete_id,
            Activity.counts,
            Activity.local_date.between(first_day, last_day),
            Activity.sport == "run",
            Activity.indoor.is_not(True),
            or_(and_(*to_fetch()), and_(*to_compute())),
        )
    ).one()
    return Evidence(
        first_day=first_day,
        last_day=last_day,
        efforts=tuple(best_efforts(chosen)),
        runs=len(chosen),
        waiting=waiting,
    )
