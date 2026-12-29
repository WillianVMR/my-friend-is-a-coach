"""The FTP the athlete model would propose, and whether it should (spec 3.1, 8.2).

The estimate is 95% of the best 20 minutes of a period. A second, independent
reading of the same curve checks it: the critical power of a fit of work on
time over the efforts from 3 to 15 minutes. The estimate is then held against
the FTP in force, and the verdict says what a screen should make of it. A
threshold never changes without the athlete confirming it: a verdict is never
more than a proposal.

Since step A5 of stage 5 the same fit is also an estimate of its own, from
shorter efforts: a share of its critical power, standing only when the fit
rests on enough durations spread far enough apart. The 20-minute estimate
leads wherever it exists; the one from shorter efforts speaks only where there
is no 20-minute estimate, or where that one is not above the FTP in force and
the other is. Neither ever proposes a lower FTP.

The same fit is also a reading of its own, `critical_power_of`, which Statistics shows
beside the power curve (spec 4.3) on the condition of the estimate from shorter efforts.
It is no threshold and proposes nothing.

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
from app.athlete.power import CURVE_DURATIONS
from app.db.models import Activity, ActivityCurve
from app.ingestion.streams import to_fetch

Verdict = Literal["no_estimate", "candidate", "proposed", "unsupported", "in_line", "below"]
# Which estimate a verdict rests on: the best 20 minutes, or the efforts shorter than them.
Basis = Literal["twenty_minutes", "shorter_efforts"]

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

# The estimate from shorter efforts (step A5 of stage 5). Its numbers are here and
# nowhere else, each with the sources of the proposal of 2026-12-18 beside it ("full
# text": the article was opened whole; "abstract only": only its abstract was).
# Accepted by the athlete on 2026-12-21, as built ("Accept, may be taken"), with the
# checker's pick 1a: the estimate may be taken as the FTP with one confirmation.
# Accepted is not sourced: what rests on abstracts or on the proposal's own arithmetic
# still does, as said beside each (R380).
#
# The share of the fit's critical power read as an FTP. Accepted by the athlete on
# 2026-12-21, as built (step A5 of stage 5). FTP over CP is about 0.97 in Karsten 2021 (full text)
# and 0.94 in McGrath 2021 (full text), 1.01 in Morgan 2019 (abstract only), each
# against 95% of 20 minutes; 0.94 to 0.96 against the power of an hour in MacInnis 2019
# (abstract only); CP is held only 20 to about 41 minutes, Brickley 2002 (abstract
# only). The ratios are the proposal's arithmetic on the studies' means; 0.95 is a
# choice within their spread, leaning low because a fit of mostly short durations reads
# high (Mattioni Maturana 2018, Bishop 1998, abstract only). The range shown to the
# athlete is 0.93 to 0.97. Worked out as watts * 19 / 20, as the 20-minute estimate
# is, so that a half stays a half.
SHORTER_NUMERATOR = 19
SHORTER_DENOMINATOR = 20
# The same as a share, for a screen to say. The estimate is never worked out with it.
SHORTER_SHARE = SHORTER_NUMERATOR / SHORTER_DENOMINATOR
# When the fit may stand alone: at least this many of FIT_SECONDS. Accepted by the
# athlete on 2026-12-21, as built (step A5 of stage 5). Three to five trials is the usual
# protocol, at least three recommended (Leo 2022 and Jones and Vanhatalo 2017, full
# text); two agreed with three within 1 W (Simpson and Kordi 2017, abstract only); three
# because our points are best efforts, not trials. FIT_MINIMUM, the cross-check's,
# stays 2.
SHORTER_DURATIONS_AT_LEAST = 3
# The shortest of them at most this many seconds, 5 minutes. Accepted by the athlete on
# 2026-12-21, as built (step A5 of stage 5). The shortest trial is about 2 to 5 minutes (Leo
# 2022, full text).
SHORTER_SHORTEST_AT_MOST = 300
# The longest of them at least this many seconds, 12 minutes. Accepted by the athlete
# on 2026-12-21, as built (step A5 of stage 5). The longest trial is about 12 to 15 minutes (Leo
# 2022, full text); with every trial under 12 minutes CP is overestimated (Mattioni
# Maturana 2018, abstract only). Efforts of different days of the 90 may be mixed, as
# the classic protocol runs its trials on different days (Jones and Vanhatalo 2017,
# full text; McGrath 2021, full text); that no study spanned 90 days has no published
# source.
SHORTER_LONGEST_AT_LEAST = 720

# What the estimate from shorter efforts assumes, in the proposal's words (section 3 of
# the proposal of 2026-12-18; Leo 2022, full text): a fixed sentence the route gives a
# screen. Accepted by the athlete on 2026-12-21, as built (step A5 of stage 5).
SHORTER_ASSUMES = (
    "This FTP comes from your best 3- to 15-minute efforts of the last 90 days, read as"
    f" {round(100 * SHORTER_SHARE)}% of the power they point to. It assumes each was ridden"
    " as hard as you could hold for that long; if some were not, it can be too high or too"
    " low."
)

# Why there is no critical power to show, a fixed sentence a screen repeats: the three
# conditions of `stands_alone`, and no value of the athlete's.
NO_CRITICAL_POWER = (
    f"Your rides with power of the last 90 days do not reach {SHORTER_DURATIONS_AT_LEAST} of"
    f" the durations from {FIT_SECONDS[0] // 60} to {FIT_SECONDS[-1] // 60} minutes, one of"
    f" them {SHORTER_SHORTEST_AT_MOST // 60} minutes or less and one"
    f" {SHORTER_LONGEST_AT_LEAST // 60} minutes or more, so there is no critical power to show"
)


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
class CriticalPower:
    """The fit of the efforts from 3 to 15 minutes, as a reading of its own."""

    # The efforts that entered the fit, shortest first.
    efforts: tuple[BestEffort, ...]
    # Unrounded, in watts.
    critical_power: float
    # The work above critical power, in joules: the intercept of the fit. Unrounded.
    w_prime: float

    @property
    def watts(self) -> int:
        """Critical power in whole watts, a half going up."""
        return math.floor(self.critical_power + 0.5)

    @property
    def w_prime_joules(self) -> int:
        """The work above it in whole joules, a half going up."""
        return math.floor(self.w_prime + 0.5)


@dataclass(frozen=True)
class FittedPower:
    """What the fit gives at one duration, in whole watts."""

    seconds: int
    watts: int


@dataclass(frozen=True)
class ShorterEstimate:
    """SHORTER_SHARE of the critical power of the efforts from 3 to 15 minutes."""

    # The efforts that entered the fit, shortest first.
    efforts: tuple[BestEffort, ...]
    critical_power: float
    # The work above critical power, in joules: the intercept of the fit.
    w_prime: float
    # Unrounded, in watts.
    watts: float
    # What would be confirmed: the nearest whole watt, a half going up.
    value: int


@dataclass(frozen=True)
class Assessment:
    """The two estimates, the first one's cross-check, and what to make of them against the
    FTP in force."""

    estimate: Estimate | None
    cross_check: CrossCheck | None
    # The estimate from shorter efforts, when the fit may stand alone.
    shorter: ShorterEstimate | None
    ftp: int | None
    # (the 20-minute estimate's value - ftp) / ftp, when there are both.
    share: float | None
    # (the shorter efforts' estimate's value - ftp) / ftp, when there are both.
    shorter_share: float | None
    verdict: Verdict
    # Which estimate the verdict rests on; None with no estimate at all.
    basis: Basis | None

    @property
    def value(self) -> int | None:
        """The whole watts of the estimate the verdict rests on: what taking it stores."""
        if self.basis == "twenty_minutes" and self.estimate is not None:
            return self.estimate.value
        if self.basis == "shorter_efforts" and self.shorter is not None:
            return self.shorter.value
        return None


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
    used = _fitted(efforts)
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


def _fitted(efforts: Sequence[BestEffort]) -> tuple[BestEffort, ...]:
    """The efforts at FIT_SECONDS, shortest first: those a fit is made of."""
    return tuple(
        sorted(
            (effort for effort in efforts if effort.seconds in FIT_SECONDS),
            key=lambda effort: effort.seconds,
        )
    )


def stands_alone(efforts: Sequence[BestEffort]) -> bool:
    """Whether a fit of these efforts may stand as an estimate of its own (step A5 of stage
    5): at least SHORTER_DURATIONS_AT_LEAST durations, the shortest at most
    SHORTER_SHORTEST_AT_MOST seconds and the longest at least SHORTER_LONGEST_AT_LEAST.
    Only the durations of FIT_SECONDS are counted."""
    durations = sorted({effort.seconds for effort in _fitted(efforts)})
    return (
        len(durations) >= SHORTER_DURATIONS_AT_LEAST
        and durations[0] <= SHORTER_SHORTEST_AT_MOST
        and durations[-1] >= SHORTER_LONGEST_AT_LEAST
    )


def critical_power_of(efforts: Sequence[BestEffort]) -> CriticalPower | None:
    """The fit over whichever of FIT_SECONDS the efforts have, or None when it may not stand
    alone (`stands_alone`), which NO_CRITICAL_POWER says.

    Efforts at any other duration, the 20-minute one included, are left out: the fit is
    the cross-check's own.
    """
    if not stands_alone(efforts):
        return None
    used = _fitted(efforts)
    critical_power, w_prime = fit(used)
    return CriticalPower(efforts=used, critical_power=critical_power, w_prime=w_prime)


def fitted_curve(found: CriticalPower) -> tuple[FittedPower, ...]:
    """The power the fit gives, critical power plus the work above it over the seconds, at each
    of the power curve's durations from the shortest effort fitted to the longest.

    In whole watts, a half going up.
    """
    first, last = found.efforts[0].seconds, found.efforts[-1].seconds
    return tuple(
        FittedPower(
            seconds=seconds,
            watts=math.floor(found.critical_power + found.w_prime / seconds + 0.5),
        )
        for seconds in CURVE_DURATIONS
        if first <= seconds <= last
    )


def shorter_estimate(efforts: Sequence[BestEffort]) -> ShorterEstimate | None:
    """SHORTER_SHARE of the critical power of the fit over whichever of FIT_SECONDS the efforts
    have, or None when that fit may not stand alone (`stands_alone`).

    Efforts at any other duration, the 20-minute one included, are left out: the fit is
    the cross-check's own.
    """
    found = critical_power_of(efforts)
    if found is None:
        return None
    watts = found.critical_power * SHORTER_NUMERATOR / SHORTER_DENOMINATOR
    return ShorterEstimate(
        efforts=found.efforts,
        critical_power=found.critical_power,
        w_prime=found.w_prime,
        watts=watts,
        value=math.floor(watts + 0.5),
    )


def _side(value: int, ftp: int) -> Literal["above", "in_line", "below"]:
    """Where a whole-watt estimate stands against the FTP in force, by MARGIN_PERCENT.

    Both are whole watts, so "more than 2%" is decided in whole numbers.
    """
    apart = value - ftp
    if 100 * apart > MARGIN_PERCENT * ftp:
        return "above"
    if 100 * -apart > MARGIN_PERCENT * ftp:
        return "below"
    return "in_line"


def assess(efforts: Sequence[BestEffort], ftp: int | None) -> Assessment:
    """The two estimates, the first one's cross-check, and the verdict against the FTP in
    force (None: none), with the estimate it rests on (`basis`).

    The 20-minute estimate leads wherever it exists. The one from shorter efforts
    speaks only where there is no 20-minute estimate, or where that one is not above
    the FTP in force and the other is. Neither proposes a lower FTP.

    - no_estimate: neither estimate exists.
    - candidate: there is no FTP in force; the 20-minute estimate where it exists, the
      other otherwise.
    - proposed: the 20-minute estimate more than MARGIN_PERCENT above the FTP and the
      cross-check supporting it; or, that one not above, the estimate from shorter
      efforts more than MARGIN_PERCENT above (that one has no cross-check: it is the
      fit).
    - unsupported: the 20-minute estimate as far above, without that support or without
      a cross-check.
    - in_line: within MARGIN_PERCENT of the FTP, either side, both ends included.
    - below: more than MARGIN_PERCENT below, whatever the cross-check says.
    """
    found = estimate(efforts)
    checked = cross_check(efforts, found) if found is not None else None
    shorter = shorter_estimate(efforts)

    def outcome(verdict: Verdict, basis: Basis | None) -> Assessment:
        return Assessment(
            estimate=found,
            cross_check=checked,
            shorter=shorter,
            ftp=ftp,
            share=(found.value - ftp) / ftp if found is not None and ftp is not None else None,
            shorter_share=(
                (shorter.value - ftp) / ftp if shorter is not None and ftp is not None else None
            ),
            verdict=verdict,
            basis=basis,
        )

    if found is None:
        if shorter is None:
            return outcome("no_estimate", None)
        if ftp is None:
            return outcome("candidate", "shorter_efforts")
        alone = _side(shorter.value, ftp)
        return outcome("proposed" if alone == "above" else alone, "shorter_efforts")
    if ftp is None:
        return outcome("candidate", "twenty_minutes")
    side = _side(found.value, ftp)
    if side == "above":
        supported = checked is not None and checked.supports
        return outcome("proposed" if supported else "unsupported", "twenty_minutes")
    if shorter is not None and _side(shorter.value, ftp) == "above":
        return outcome("proposed", "shorter_efforts")
    return outcome(side, "twenty_minutes")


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
