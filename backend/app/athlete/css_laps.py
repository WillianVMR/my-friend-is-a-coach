"""The swim's CSS the laps of pool swims would propose (spec 3.1, 8.3, 8.4).

Step A4 of stage 5, approved by the athlete on 2026-12-21 ("Approve as written") with
pick (a): the fastest 400 m and the fastest 200 m of the last 90 days, by the CSS
test's own formula. A pool swim's laps are the intervals Intervals.icu draws in it,
stored by step A3 (`app.ingestion.laps`): its sets (work) with a distance, its rests
(recovery) without. Here:

- **Which laps count**: the work laps of the pool swims of Intervals.icu's that count
  (`Activity.counts`), never an upload's, of the 90 days that end today, with a moving
  time above zero, in a swim whose pool length is known, and whose distance is exactly
  400 m or exactly 200 m and a whole number of that pool's lengths. Exactly and whole are
  judged within the probe's own tolerances (`app.ingestion.check`): a quarter of a
  metre, and a hundredth of a length.
- **The two laps** are the fastest of each distance by moving time, a tie going to the
  later swim, as for the curves. Each is then taken in whole seconds, a half going
  up, as a test time is typed (`app.athlete.pace.read_time`): a ruling of the writer
  of step A4.
- **The CSS** is the test's formula, (T400 - T200) / 2 seconds per 100 m, worked out
  by the one function that works it out for typed test times
  (`app.athlete.pace.css_from_test_times`), so it is a whole or a half second as a
  CSS is held, and refused outside its bounds as a typed one is.
- **The guards**, so two laps of unlike hardness cannot give a CSS that was never
  swum. The 200's pace per 100 m (T200 / 2) has to be faster than the 400's (T400 /
  4) by at least `APART_AT_LEAST_PERCENT` and at most `APART_AT_MOST_PERCENT`. From
  the first it follows that the CSS is slower than the 400's pace: the CSS is
  2 x (400's pace) - (200's pace), so a 200 faster by x% gives a CSS slower than the
  400's pace by the same x%. That is checked too, apart, as a case of its own.
- **The verdict** holds the CSS against the one in force, as the run's threshold pace
  is held (`app.athlete.critical_speed`): only a faster CSS, by more than
  `MARGIN_PERCENT`, is ever a proposal. A lap shows what was swum, never what could
  have been.

The functions above the line are pure. Below it, `evidence` reads the stored laps of
the pool swims of the last 90 days and writes nothing; `GET
/athlete/threshold-proposals` and taking the CSS (`app.athlete.thresholds`) read it.
"""

import math
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.athlete.critical_speed import Verdict
from app.athlete.curve import windows
from app.athlete.pace import CSS_HIGHEST, CSS_LOWEST, Refused, css_from_test_times, write_pace
from app.db.models import Activity, ActivityLap
from app.ingestion.laps import to_fetch
from app.ingestion.sport import POOL_SWIM

# The verdicts under which the CSS may be taken as our estimate: a proposal, and, with
# no CSS in force, a candidate, as the run's threshold pace may be (3.1).
MAY_BE_TAKEN: tuple[Verdict, ...] = ("candidate", "faster")

# Why no CSS stands, in the order the cases are tried: the first that applies.
NoFit = Literal["no_400", "no_200", "too_alike", "not_slower", "too_far_apart", "out_of_bounds"]
NO_FITS: tuple[NoFit, ...] = (
    "no_400",
    "no_200",
    "too_alike",
    "not_slower",
    "too_far_apart",
    "out_of_bounds",
)

# The two distances of the test, in metres (spec 8.4).
LONG_M = 400
SHORT_M = 200
WORK = "work"

# A lap is exactly 400 m or 200 m within a quarter of a metre, and a whole number of
# pool lengths within a hundredth of a length: the tolerances of the laps probe
# (`app.ingestion.check.EXACTLY_WITHIN`, `LENGTHS_WITHIN`), which the athlete's counts
# of 2026-12-21 were made with.
EXACTLY_WITHIN = 0.25
LENGTHS_WITHIN = 0.01

# The 200's pace per 100 m has to be faster than the 400's by at least this many percent
# of the 400's pace. Accepted by the athlete on 2026-12-21, as built (step A4 of stage
# 5); accepted is not sourced, and nothing real was measured before the deploy (R414).
# Source: the writer's own arithmetic, on the two-parameter model the test's formula is
# (distance = CS x t + D'): the 200's pace over the 400's is 2 (200 - D') / (400 - D'),
# so 2% faster is a D' of about 8 m. Below it the two laps are as good as one pace, the
# kind of pair two sets swum at one effort give, and a CSS from them would be a few
# seconds either way of a number that means nothing.
APART_AT_LEAST_PERCENT = 2
# And at most this many percent. Accepted by the athlete on 2026-12-21, as built (step
# A4 of stage 5); accepted is not sourced. Source: the writer's own arithmetic on the
# same model: 12% faster is a D' of about 43 m, more than a 200 m effort holds, so a 400
# that much slower was not swum as hard as the 200, and the CSS would come out 12% or
# more slower than the 400's own pace. Not measured on any swimmer.
APART_AT_MOST_PERCENT = 12

# How far, in percent of the CSS in force, the proposal has to stand from it to be
# more than in line with it. Accepted by the athlete on 2026-12-21, as built (step A4
# of stage 5): the run's margin (`app.athlete.critical_speed.MARGIN_PERCENT`).
MARGIN_PERCENT = 2

MARGIN_SHARE = MARGIN_PERCENT / 100

_BOUNDS = f"{write_pace(CSS_LOWEST)} to {write_pace(CSS_HIGHEST)}"

# Why no CSS stands, in fixed sentences a screen repeats (step A4 of stage 5). They
# hold the limits above and no value of the athlete's.
NO_FIT_SENTENCES: dict[NoFit, str] = {
    "no_400": (
        "No pool swim of the last 90 days has a lap of exactly 400 m, so there is no CSS to propose"
    ),
    "no_200": (
        "No pool swim of the last 90 days has a lap of exactly 200 m, so there is no CSS to propose"
    ),
    "too_alike": (
        "Your fastest 200 m lap of the last 90 days is not at least"
        f" {APART_AT_LEAST_PERCENT}% faster per 100 m than your fastest 400 m lap, so there"
        " is no CSS to propose"
    ),
    "not_slower": (
        "Your fastest 400 m and 200 m laps of the last 90 days give a CSS that is not"
        " slower than the 400's pace, so there is no CSS to propose"
    ),
    "too_far_apart": (
        "Your fastest 200 m lap of the last 90 days is more than"
        f" {APART_AT_MOST_PERCENT}% faster per 100 m than your fastest 400 m lap, so the two"
        " were not swum alike hard and there is no CSS to propose"
    ),
    "out_of_bounds": (
        "Your fastest 400 m and 200 m laps of the last 90 days give a CSS outside"
        f" {_BOUNDS} per 100 m, so there is no CSS to propose"
    ),
}

# What the proposal assumes, a fixed sentence a screen repeats, as the run's has one.
ASSUMES = (
    "This CSS comes from your fastest 400 m and 200 m laps in the pool of the last 90"
    " days, by the CSS test's formula. It assumes both were swum as hard as you could"
    " hold for that distance. Sets in training rarely are, so it is more often too slow"
    " than too fast, and a slower CSS is never proposed."
)


@dataclass(frozen=True)
class SwimLap:
    """What the estimate needs to know about one stored lap of a pool swim that counts."""

    day: date
    # The swim's pool length in metres, None where the record gave none.
    pool_length_m: float | None
    # work, recovery or other (`app.ingestion.laps.lap_kind`).
    kind: str
    distance_m: float | None
    moving_seconds: float | None


@dataclass(frozen=True)
class BestLap:
    """The fastest lap of one of the test's distances, and the day of its swim."""

    # 400 or 200.
    metres: int
    # Its moving time in whole seconds, a half going up: what the formula reads.
    seconds: int
    day: date


@dataclass(frozen=True)
class Assessment:
    # The fastest 400 m and 200 m laps, each None where there is none.
    long: BestLap | None
    short: BestLap | None
    # What would be confirmed: seconds per 100 m, whole or half. None when none stands.
    css: float | None
    # The CSS in force, in seconds per 100 m, or None.
    in_force: float | None
    # (css - in force) / in force: below zero for a faster CSS.
    share: float | None
    verdict: Verdict
    # Why no CSS stands, with the verdict no_fit; None otherwise.
    no_fit: NoFit | None = None


def counts_as(lap: SwimLap, metres: int) -> bool:
    """Whether `lap` is a work lap of exactly `metres`, a whole number of its pool's lengths,
    with a moving time above zero."""
    if lap.kind != WORK or lap.distance_m is None or lap.moving_seconds is None:
        return False
    if not (math.isfinite(lap.moving_seconds) and lap.moving_seconds > 0):
        return False
    pool = lap.pool_length_m
    if pool is None or not (math.isfinite(pool) and pool > 0):
        return False
    if abs(lap.distance_m - metres) > EXACTLY_WITHIN:
        return False
    lengths = lap.distance_m / pool
    return abs(lengths - round(lengths)) <= LENGTHS_WITHIN


def in_last_90_days(laps: Iterable[SwimLap], today: date) -> list[SwimLap]:
    """The laps of swims within the 90 days that end `today` (`app.athlete.curve.windows`)."""
    period = windows(today)[0]
    first_day, last_day = cast(date, period.first_day), cast(date, period.last_day)
    return [lap for lap in laps if first_day <= lap.day <= last_day]


def whole_seconds(seconds: float) -> int:
    """A moving time in whole seconds, a half going up, as a test time is typed."""
    return math.floor(seconds + 0.5)


def fastest(laps: Iterable[SwimLap], metres: int) -> BestLap | None:
    """The fastest lap that counts at `metres`, by its moving time; a tie goes to the later
    swim. None when no lap counts."""
    best: SwimLap | None = None
    for lap in laps:
        if not counts_as(lap, metres):
            continue
        # counts_as made sure the moving time is there.
        if best is None or (cast(float, lap.moving_seconds), -lap.day.toordinal()) < (
            cast(float, best.moving_seconds),
            -best.day.toordinal(),
        ):
            best = lap
    if best is None:
        return None
    return BestLap(
        metres=metres, seconds=whole_seconds(cast(float, best.moving_seconds)), day=best.day
    )


def css_or_why(
    long: BestLap | None,
    short: BestLap | None,
    *,
    at_least: int = APART_AT_LEAST_PERCENT,
    at_most: int = APART_AT_MOST_PERCENT,
) -> float | NoFit:
    """The CSS of the two laps, in seconds per 100 m, or why none stands.

    The cases, the first that applies: no 400 m lap; no 200 m lap; the 200's pace not
    faster than the 400's by `at_least` percent; the CSS not slower than the 400's pace
    (it follows from the case before with any margin above zero, and is checked apart);
    the 200's pace faster by more than `at_most` percent; a CSS outside its bounds.

    Paces in whole seconds: the 400's is T400 / 4 and the 200's T200 / 2 per 100 m. "The
    200 faster by at least m%" is T200 / 2 <= (1 - m / 100) x T400 / 4, decided in whole
    numbers as 200 x T200 <= (100 - m) x T400, both ends included.
    """
    if long is None:
        return "no_400"
    if short is None:
        return "no_200"
    t400, t200 = long.seconds, short.seconds
    if 200 * t200 > (100 - at_least) * t400:
        return "too_alike"
    # (T400 - T200) / 2 > T400 / 4, in whole numbers.
    if not t400 > 2 * t200:
        return "not_slower"
    if 200 * t200 < (100 - at_most) * t400:
        return "too_far_apart"
    try:
        return css_from_test_times(t400, t200)
    except Refused:
        # The guards above leave the 400 slower than the 200, and both above zero: only
        # the bounds can refuse here.
        return "out_of_bounds"


def verdict_of(css: float, in_force: float) -> Verdict:
    """Faster, in line or slower: `css` against `in_force`, both in seconds per 100 m."""
    # Both are whole or half seconds, so "more than 2%" is decided in whole numbers of
    # half seconds.
    halves, held = round(2 * css), round(2 * in_force)
    apart = halves - held
    if 100 * -apart > MARGIN_PERCENT * held:
        return "faster"
    if 100 * apart > MARGIN_PERCENT * held:
        return "slower"
    return "in_line"


def assess(long: BestLap | None, short: BestLap | None, in_force: float | None) -> Assessment:
    """The CSS of the two laps and the verdict against the CSS in force (None: none).

    - no_fit: no CSS stands; `no_fit` says why (`css_or_why`).
    - candidate: there is no CSS in force; nothing to hold the CSS against.
    - faster: more than MARGIN_PERCENT faster than the CSS in force. The only verdict
      that is a proposal.
    - in_line: within MARGIN_PERCENT of it, either side, both ends included.
    - slower: more than MARGIN_PERCENT slower. Never proposed.
    """
    found = css_or_why(long, short)
    if isinstance(found, str):
        return Assessment(long, short, None, in_force, None, "no_fit", found)
    if in_force is None:
        return Assessment(long, short, found, None, None, "candidate")
    return Assessment(
        long, short, found, in_force, (found - in_force) / in_force, verdict_of(found, in_force)
    )


def assess_on(laps: Sequence[SwimLap], today: date, in_force: float | None) -> Assessment:
    """The assessment on `today`, from the laps of the 90 days that end then."""
    period = in_last_90_days(laps, today)
    return assess(fastest(period, LONG_M), fastest(period, SHORT_M), in_force)


# --- stored ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Evidence:
    """What the proposal stands on: the fastest 400 m and 200 m laps of the last 90 days."""

    # The period, on the athlete's calendar: today and the 89 days before.
    first_day: date
    last_day: date
    long: BestLap | None
    short: BestLap | None
    # Pool swims of the period that count whose laps were read.
    swims: int
    # Pool swims of the period still waiting for their laps: once read, they may change
    # the laps.
    waiting: int


def evidence(session: Session, athlete_id: uuid.UUID, today: date) -> Evidence:
    """The fastest 400 m and 200 m laps of the pool swims that count in the 90 days that end
    `today`, `today` on the athlete's calendar. Reads a few columns and writes nothing."""
    period = windows(today)[0]
    first_day, last_day = cast(date, period.first_day), cast(date, period.last_day)
    within = (
        Activity.athlete_id == athlete_id,
        # Intervals.icu's swims alone: a file's lap times are not its (R457).
        Activity.intervals_id.is_not(None),
        Activity.counts,
        Activity.type == POOL_SWIM,
        Activity.local_date.between(first_day, last_day),
    )
    laps = [
        SwimLap(day=day, pool_length_m=pool, kind=kind, distance_m=distance, moving_seconds=moving)
        for day, pool, kind, distance, moving in session.execute(
            select(
                Activity.local_date,
                Activity.pool_length_m,
                ActivityLap.kind,
                ActivityLap.distance_m,
                ActivityLap.moving_seconds,
            )
            .join(ActivityLap, ActivityLap.activity_id == Activity.id)
            .where(*within, ActivityLap.kind == WORK)
        )
    ]
    swims = session.scalars(
        select(func.count())
        .select_from(Activity)
        .where(*within, Activity.laps_fetched_at.is_not(None))
    ).one()
    # The same conditions the laps' pass goes by, so what waits here is what it will do.
    waiting = session.scalars(
        select(func.count()).select_from(Activity).where(*within, *to_fetch())
    ).one()
    return Evidence(
        first_day=first_day,
        last_day=last_day,
        long=fastest(laps, LONG_M),
        short=fastest(laps, SHORT_M),
        swims=swims,
        waiting=waiting,
    )
