"""The FTP the athlete model would propose, and whether it should (spec 3.1, 8.2).

The estimate is 95% of the best 20 minutes of a period. A second, independent
reading of the same curve checks it: the critical power of a fit of work on
time over the efforts from 3 to 15 minutes. The estimate is then held against
the FTP in force, and the verdict says what a screen should make of it. A
threshold never changes without the athlete confirming it: a verdict is never
more than a proposal.

The rules do not choose a period. Their input is the athlete's best efforts as
`app.athlete.curve.best_efforts` returns them for whichever period the caller
picked, and the FTP in force on the day it asks about.

The rules are pure functions, and none of them reads a stream or touches the
database. Every limit is a default (spec 8); where the spec left a choice
open, the count that settled it stands next to it, taken on 2026-12-01 on a
year of real recordings, simulated day by day, each day with its own 90 days.

The function at the end reads the evidence for them from the stored curves:
the best efforts of the last 90 days, and how many rides of those days are
still waiting. It writes nothing.
"""

import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, cast

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.athlete.compute import MODEL_VERSION, POWER_CURVE, to_compute
from app.athlete.curve import BestEffort, RideCurve, best_efforts, windows
from app.db.models import Activity, ActivityCurve
from app.ingestion.streams import to_fetch

Verdict = Literal["no_estimate", "candidate", "proposed", "unsupported", "in_line", "below"]

# The effort the estimate comes from: the best 20 minutes.
ESTIMATE_SECONDS = 1200

# The estimate is 95% of it, worked out as watts * 19 / 20 and not as
# 0.95 * watts: in floating point 0.95 * 230 is 218.49999999999997, and a half
# has to stay a half so that it rounds up. No day of that year landed on a half
# watt, so no real number depends on this; it keeps the code and the definition
# the same.
ESTIMATE_NUMERATOR = 19
ESTIMATE_DENOMINATOR = 20
# The same as a share, for a screen to say: 0.95. The estimate is never worked out with it.
ESTIMATE_SHARE = ESTIMATE_NUMERATOR / ESTIMATE_DENOMINATOR

# The durations of the cross-check's fit: those stored from 3 to 15 minutes.
# The spec's range ran to 20 minutes, but of the ten durations from 3 to 20 the
# 20-minute one carries 57% of the fit's weight (its leverage), so with it the
# cross-check largely repeats the estimate it is meant to check. Over that year
# the two agreed within 3% on 242 of 365 days with it, and on 38 without it.
FIT_SECONDS = (180, 240, 300, 360, 420, 480, 600, 720, 900)

# A line needs two points: with fewer of the durations above there is no fit.
FIT_MINIMUM = 2

# The cross-check supports the estimate unless its critical power is more than
# this many percent below it (spec 8.2). It may be higher by any amount: twenty
# minutes at an even pace give a flat curve, whose fit is the 20-minute power
# itself, 1 / 0.95 - 1 = 5.3% above 95% of it. Asking the two to agree both
# ways would keep the very test the 95% comes from from ever raising a
# proposal. That settles it by argument, not by a count.
SUPPORT_PERCENT_BELOW = 3
# The same as a share, for a screen to say: 0.03. The rule is decided in percent.
SUPPORT_SHARE_BELOW = SUPPORT_PERCENT_BELOW / 100

# How far, in percent of the FTP in force, the estimate has to stand from it to
# be more than in line with it (spec 8.2). Only an estimate above is ever a
# proposal. On every day of that year the estimate was more than 10% below the
# FTP in use, which had not changed all year: a best effort shows what was
# ridden, not what could have been. With the rule in both directions a
# proposal to lower would have stood on 242 days, and following it would have
# moved the FTP 8 times, 4 up and 4 down. Upward only, that year raises none.
MARGIN_PERCENT = 2
# The same as a share, for a screen to say: 0.02. The verdict is decided in percent.
MARGIN_SHARE = MARGIN_PERCENT / 100


@dataclass(frozen=True)
class Estimate:
    """95% of the best 20 minutes."""

    # The 20-minute effort it comes from, with the day of the ride.
    effort: BestEffort
    # Unrounded, in watts.
    watts: float
    # What would be confirmed: the nearest whole watt, a half going up.
    value: int


@dataclass(frozen=True)
class CrossCheck:
    """The critical power of the efforts from 3 to 15 minutes, held against the estimate."""

    # The efforts that entered the fit, shortest first.
    efforts: tuple[BestEffort, ...]
    critical_power: float
    # The work above critical power, in joules: the intercept of the fit.
    w_prime: float
    # (critical power - estimate) / estimate, with the unrounded estimate.
    difference: float
    supports: bool


@dataclass(frozen=True)
class Assessment:
    """The estimate, its cross-check and what to make of them against the FTP in force."""

    estimate: Estimate | None
    cross_check: CrossCheck | None
    ftp: int | None
    # (estimate's value - ftp) / ftp, when there are both.
    share: float | None
    verdict: Verdict


def fit(efforts: Sequence[BestEffort]) -> tuple[float, float]:
    """The critical power and W' of an ordinary least-squares fit of work on time.

    Each effort's work is watts * seconds, in joules, and the line is
    work = CP * seconds + W', every effort weighing the same. Raises
    ValueError with fewer than two durations, where no line is defined.
    """
    if len({effort.seconds for effort in efforts}) < FIT_MINIMUM:
        raise ValueError("A fit needs efforts at two durations at least")
    times = [float(effort.seconds) for effort in efforts]
    works = [effort.watts * effort.seconds for effort in efforts]
    mean_time = sum(times) / len(times)
    mean_work = sum(works) / len(works)
    covariance = sum(
        (time - mean_time) * (work - mean_work) for time, work in zip(times, works, strict=True)
    )
    spread = sum((time - mean_time) ** 2 for time in times)
    critical_power = covariance / spread
    return critical_power, mean_work - critical_power * mean_time


def estimate(efforts: Sequence[BestEffort]) -> Estimate | None:
    """95% of the best 20 minutes, or None when the efforts reach no 20 minutes."""
    effort = next((one for one in efforts if one.seconds == ESTIMATE_SECONDS), None)
    if effort is None:
        return None
    watts = effort.watts * ESTIMATE_NUMERATOR / ESTIMATE_DENOMINATOR
    return Estimate(effort=effort, watts=watts, value=math.floor(watts + 0.5))


def cross_check(efforts: Sequence[BestEffort], estimate: Estimate) -> CrossCheck | None:
    """The fit over whichever of FIT_SECONDS the efforts have, or None with fewer than two.

    Efforts at any other duration, the 20-minute one included, are left out.
    """
    used = tuple(
        sorted(
            (effort for effort in efforts if effort.seconds in FIT_SECONDS),
            key=lambda effort: effort.seconds,
        )
    )
    if len(used) < FIT_MINIMUM:
        return None
    critical_power, w_prime = fit(used)
    return CrossCheck(
        efforts=used,
        critical_power=critical_power,
        w_prime=w_prime,
        difference=(critical_power - estimate.watts) / estimate.watts,
        # Not more than SUPPORT_PERCENT_BELOW percent below, without a division.
        supports=100 * critical_power >= (100 - SUPPORT_PERCENT_BELOW) * estimate.watts,
    )


def assess(efforts: Sequence[BestEffort], ftp: int | None) -> Assessment:
    """The estimate, its cross-check and the verdict against the FTP in force (None: none).

    - no_estimate: the efforts reach no 20 minutes.
    - candidate: there is no FTP in force; the cross-check stands beside it.
    - proposed: more than MARGIN_PERCENT above the FTP, and the cross-check supports it.
    - unsupported: as far above, without that support or without a cross-check.
    - in_line: within MARGIN_PERCENT of the FTP, either side, both ends included.
    - below: more than MARGIN_PERCENT below, whatever the cross-check says.
    """
    found = estimate(efforts)
    if found is None:
        return Assessment(None, None, ftp, None, "no_estimate")
    checked = cross_check(efforts, found)
    if ftp is None:
        return Assessment(found, checked, None, None, "candidate")

    # Both are whole watts, so "more than 2%" is decided in whole numbers.
    apart = found.value - ftp
    verdict: Verdict
    if 100 * apart > MARGIN_PERCENT * ftp:
        verdict = "proposed" if checked is not None and checked.supports else "unsupported"
    elif 100 * -apart > MARGIN_PERCENT * ftp:
        verdict = "below"
    else:
        verdict = "in_line"
    return Assessment(found, checked, ftp, apart / ftp, verdict)


# --- stored ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Ride:
    """Which ride an effort came from, for a screen to lead to it."""

    # Our id of the activity, the one its detail is asked by.
    activity_id: uuid.UUID
    name: str | None


@dataclass(frozen=True)
class Evidence:
    """What an estimate stands on: the best efforts of the last 90 days, and what is missing."""

    # The period, on the athlete's calendar: today and the 89 days before.
    first_day: date
    last_day: date
    # The best of the period's rides at each duration, as `best_efforts` returns them.
    efforts: tuple[BestEffort, ...]
    # How many rides those efforts were taken from.
    rides: int
    # Rides of the period whose streams are still to fetch or whose numbers are
    # still to compute: once done, they may change the efforts.
    waiting: int
    # The ride that held the best 20 minutes, the effort the estimate comes
    # from. None when no ride of the period reaches 20 minutes.
    estimate_ride: Ride | None


def evidence(session: Session, athlete_id: uuid.UUID, today: date) -> Evidence:
    """The athlete's best efforts of the 90 days that end `today`, and the rides still waiting.

    `today` is today on the athlete's calendar. The period is the Statistics
    screen's last 90 days. Only the curves of rides that count and carry
    numbers of the current formulas are read: a curve of older formulas is
    waiting to be computed again, and is not used meanwhile, as a load of
    older formulas is not (`app.athlete.load`). The ride that held the best 20
    minutes is found among those same rides, in the same query. Reads a few
    columns and writes nothing.
    """
    period = windows(today)[0]
    # A period of the curve always has both days; only all of the history has none.
    first_day, last_day = cast(date, period.first_day), cast(date, period.last_day)
    within = (
        Activity.athlete_id == athlete_id,
        Activity.counts,
        Activity.local_date.between(first_day, last_day),
    )
    rides: list[RideCurve] = []
    # The ride of the best 20 minutes so far, with what ranks it.
    held: tuple[float, date, datetime, Ride] | None = None
    for activity_id, name, start_time, day, durations, best_values in session.execute(
        select(
            Activity.id,
            Activity.name,
            Activity.start_time,
            Activity.local_date,
            ActivityCurve.durations,
            ActivityCurve.best_values,
        )
        .join(ActivityCurve, ActivityCurve.activity_id == Activity.id)
        .where(
            *within,
            Activity.model_version == MODEL_VERSION,
            ActivityCurve.kind == POWER_CURVE,
        )
    ):
        ride = RideCurve(day=day, best=dict(zip(durations, best_values, strict=True)))
        rides.append(ride)
        watts = ride.best.get(ESTIMATE_SECONDS)
        # A tie goes to the later day, as in `best_efforts`, so the ride is
        # always one of the effort's day; on that day, to the later start.
        if watts is not None and (
            held is None or (watts, day, start_time) > (held[0], held[1], held[2])
        ):
            held = (watts, day, start_time, Ride(activity_id=activity_id, name=name))
    waiting = session.scalars(
        select(func.count())
        .select_from(Activity)
        # The same two conditions the sync goes by, so what waits here is what it will do.
        .where(*within, Activity.sport == "bike", or_(and_(*to_fetch()), and_(*to_compute())))
    ).one()
    return Evidence(
        first_day=first_day,
        last_day=last_day,
        efforts=tuple(best_efforts(rides)),
        rides=len(rides),
        waiting=waiting,
        estimate_ride=held[3] if held is not None else None,
    )
