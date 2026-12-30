"""The benchmark rides done, compared along their series (spec 4.3; step B3).

A pure module: no database, no clock and no rounding. A benchmark is ridden at the same watts
every time (`app.athlete.benchmark_series`), so that the heart rate of its steady hour can be
compared over months. Nothing here judges a comparison, and nothing of it is stored. The
rules:

1. **The series of a session** (`series_of`). No column ties a session to one. Among the
   series of the FTP and the watts the session was stored with (`steady_part`), it is the one
   started latest on or before the session's day.
2. **The steady hour** (`steady_hour`) lies on the recording where `app.adaptation.measured`
   places the session's one work step: there is no second way to place a step. The hour is
   whole when that step's whole length is on the recording.
3. **What is measured of it** is `app.athlete.decoupling.assess`, asked with that hour as its
   stretch: its warm-up is the seconds recorded before the hour, and its cool-down those
   after. The page of the ride (`app.api.steady`) and Statistics both ask `steady_hour`, so
   the two say one decoupling.
4. **On the line** (`ridden`) when the hour is whole, was measured, and was held at its watts
   through both halves: the mean power of each is within `HELD_WITHIN` of them, and so the
   hour's is too. Otherwise the first of these that holds is why not: `cut_short`, the cases
   of `assess`, `other_watts`. What comes before them, whether it is a ride on the trainer with a
   recording to read, is where the rows are read (`app.api.stats_benchmarks`).

What `cut_short` catches is only a recording shorter than the step. In a longer one whose
steady part was cut a little short, an hour is still placed, and takes in some of the warm-up
or of the cool-down. Such a ride is caught, when it is, by a half off its watts; one short by
so little that both halves stay within `HELD_WITHIN` is on the line. `too_short` cannot arise
for a whole hour with the numbers shipped: one with too few seconds kept has `holes` first.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal, Protocol

from app.adaptation.measured import measure, on_seconds, work_steps
from app.athlete.decoupling import DEFAULTS, NotMeasured, NotMeasuredCase, Steady, assess
from app.methodology.benchmark_rides import is_benchmark
from app.planner.model import Item, PlannedSession
from app.validation.violation import ON_THE_BOUND

# How far the mean power may be from its series' watts, as a share of those watts, for the ride
# to be compared, held through both halves of the hour: each half's own mean. No
# source gives it; the athlete accepted it on 2026-12-29, as built.
HELD_WITHIN = 0.03

# Why a benchmark done is left off the line, beside what the page of its ride says of a
# recording it cannot measure (`app.api.steady`). Fixed sentences.
NOT_ON_THE_TRAINER = "This benchmark was not ridden on the trainer, so it is not on the line."
CUT_SHORT = "The steady part of this benchmark was cut short, so it is not on the line."
OTHER_WATTS = "This benchmark was not ridden at the watts of its series, so it is not on the line."
NO_SERIES = "This benchmark belongs to no series, so it is on no line."

LeftOffCase = Literal["cut_short", "other_watts"] | NotMeasuredCase


class SeriesHeld(Protocol):
    """What of a series tells whether a session is its own."""

    @property
    def ftp(self) -> int: ...
    @property
    def steady_w(self) -> int: ...
    @property
    def started_on(self) -> date: ...


@dataclass(frozen=True)
class SteadyPart:
    """The watts of a planned benchmark's steady part, and the FTP they were made on, as the
    session was stored."""

    watts: int
    ftp: int


@dataclass(frozen=True)
class Ridden:
    """A benchmark's steady hour as ridden."""

    # None when it could not be measured.
    steady: Steady | None
    # Why the ride is left off the line, or None for one that is on it.
    left_off: LeftOffCase | None


def steady_part(value: PlannedSession) -> SteadyPart:
    """The steady part of a planned benchmark. A ValueError for any other session."""
    if not is_benchmark(value.template_id):
        raise ValueError("only a benchmark ride has a steady part")
    # A benchmark has exactly one work step, one value of watts, on an FTP.
    ((_, steady),) = work_steps(value.steps)
    ftp = value.snapshot.ftp
    if ftp is None:
        raise ValueError("a benchmark ride is stored with its series' FTP")
    return SteadyPart(watts=steady.low, ftp=int(ftp))


def series_of[S: SeriesHeld](part: SteadyPart, day: date, newest_first: Iterable[S]) -> S | None:
    """The series a benchmark of `day` belongs to, or None for none (rule 1).

    The series are the athlete's of that benchmark, newest first, as
    `app.athlete.benchmark_series.series` gives them: that order tells apart two started on
    one day."""
    return next(
        (
            one
            for one in newest_first
            if (one.ftp, one.steady_w) == (part.ftp, part.watts) and one.started_on <= day
        ),
        None,
    )


def steady_hour(
    steps: Sequence[Item],
    time: Sequence[float],
    power: Sequence[float],
    heart_rate: Sequence[float],
    *,
    flagged: Sequence[tuple[float, float]] = (),
) -> Steady | NotMeasured | None:
    """A benchmark's steady hour on the recording that carried it out, or why it is not
    measured; None when the hour is not whole (rules 2 and 3).

    `steps` are the planned session's. The channels and `flagged` are as `assess` takes them.
    """
    ((_, step),) = work_steps(steps)
    (starts_at,) = measure(steps, time=time, effort=power).starts
    if starts_at is None:
        return None
    recorded = sum(on_seconds(time))
    return assess(
        time,
        power,
        heart_rate,
        flagged=flagged,
        limits=replace(
            DEFAULTS,
            warm_up_seconds=starts_at,
            cool_down_seconds=recorded - starts_at - step.seconds,
        ),
    )


def ridden(found: Steady | NotMeasured | None, steady_w: int) -> Ridden:
    """What `steady_hour` found, held against the watts of the session (rule 4)."""
    if found is None:
        return Ridden(steady=None, left_off="cut_short")
    if isinstance(found, NotMeasured):
        return Ridden(steady=None, left_off=found.case)
    held = all(
        abs(half.power - steady_w) / steady_w <= HELD_WITHIN + ON_THE_BOUND
        for half in (found.first, found.second)
    )
    return Ridden(steady=found, left_off=None if held else "other_watts")
