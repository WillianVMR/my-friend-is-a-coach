"""Choices about load: which one an activity brings, and which threshold a load of ours uses.

An activity can hold two loads: ours and Intervals.icu's own. The daily
series and the Calendar must pick the same one, or a week's total would not be
the days behind its fitness (spec 8.9). A run's or a swim's load of ours is
brought only when it was worked out with the athlete's own threshold: on the
threshold Intervals.icu holds it is stored and compared, never counted (the
athlete's decision of 2026-12-07).

A heart-rate load of ours is brought on the same terms: only when it was
worked out with the athlete's own LTHR and maximum heart rate, and from a time
at each heart rate of the current formulas (step 4 of stage 3).

A load of ours is worked out with a threshold: a ride's with an FTP, a run's
with a threshold pace and a swim's with a CSS, and a heart-rate load with an
LTHR, a maximum and a resting heart rate. The athlete's own, as it holds on the
activity's day, and the one Intervals.icu recorded on the activity on a day
where none of the athlete's holds (spec 8.5). Whatever works out a load must
take the same one.

A run's load from pace is worked out on the distance it would have covered on
the flat, the recorded distance times its grade factor, where it holds a factor
of the current formulas (step A1 of stage 5, spec 8.3); on the recorded distance
otherwise (`load_distance`).

So these choices are made here and nowhere else.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.athlete import thresholds
from app.athlete.availability import Sport
from app.athlete.compute import MODEL_VERSION

Source = Literal["ours", "intervals"]


@dataclass(frozen=True)
class Brought:
    load: float
    # Whose number it is: ours, or Intervals.icu's until the sport has a model.
    source: Source


# The sports whose load of ours is from pace (`app.athlete.paced`). It follows
# from stored columns alone; a run's grade factor among them is worked out from
# its streams by the pass (`app.athlete.compute`).
PACED: tuple[str, ...] = ("run", "swim")


def load_brought(
    *,
    sport: str,
    ours: float | None,
    model_version: int | None,
    intervals: float | None,
    pace_source: Source | None,
    hr_source: Source | None,
) -> Brought | None:
    """Ours where there is one that holds, Intervals.icu's otherwise.

    `pace_source` and `hr_source` are the stored `load_pace_source` and
    `load_hr_source`: which of them is set says what the load of ours is. The
    table never holds both.

    - A heart-rate load of ours (`hr_source` set) holds only when it was
      worked out with the athlete's own LTHR and maximum heart rate as they
      hold on the activity's day (`hr_source` is `ours`), and from a time at
      each heart rate of the current formulas.
    - A run's or a swim's load from pace holds only on the athlete's own
      threshold, the run's threshold pace or the swim's CSS (`pace_source` is
      `ours`), whatever `model_version`: a run whose grade factor is of older
      formulas has its load on the recorded distance (`load_distance`), which
      holds on its own.
    - A ride's load from power holds next to the current formulas only: one
      from older formulas is waiting for its streams to be computed again, and
      is not used meanwhile.

    One worked out on Intervals.icu's numbers is stored and compared but not
    brought. None when the activity has no load from either side.
    """
    if hr_source is not None:
        current = hr_source == "ours" and model_version == MODEL_VERSION
    elif sport in PACED:
        current = pace_source == "ours"
    else:
        current = model_version == MODEL_VERSION
    if ours is not None and current:
        return Brought(load=ours, source="ours")
    if intervals is not None:
        return Brought(load=float(intervals), source="intervals")
    return None


@dataclass(frozen=True)
class LoadFtp:
    # In whole watts.
    ftp: int
    # Whose FTP it is: the athlete's, confirmed here, or the one Intervals.icu
    # recorded on the ride.
    source: Source


def load_ftp(
    confirmed: Iterable[thresholds.Confirmed], day: date, *, intervals: int | None
) -> LoadFtp | None:
    """The FTP a ride's load is worked out with, and whose it is.

    `confirmed` holds the athlete's FTPs in the order they were confirmed, and
    `day` is the ride's, on the athlete's calendar. The athlete's FTP in force
    on that day (`thresholds.in_force`) where there is one, so a value
    confirmed later to hold from an earlier day reaches the rides from that
    day on. Otherwise the FTP Intervals.icu recorded on the ride, where it
    recorded one: it sends zero for none, and a value below zero is none
    either. None when neither side has one, and then the ride has no load of
    ours.
    """
    held = thresholds.in_force(confirmed, day)
    if held is not None:
        # A confirmed FTP is always whole watts (`thresholds.check`).
        return LoadFtp(ftp=int(held.value), source="ours")
    if intervals is not None and intervals > 0:
        return LoadFtp(ftp=intervals, source="intervals")
    return None


@dataclass(frozen=True)
class LoadPace:
    # Seconds per kilometre for a run, per 100 m for a swim.
    pace: float
    # Whose it is: the athlete's, confirmed here, or the one Intervals.icu
    # recorded on the activity.
    source: Source


# The metres a sport's threshold pace is per.
_PACE_METRES: dict[str, int] = {"run": 1000, "swim": 100}


def load_pace(
    sport: str,
    confirmed: Iterable[thresholds.Confirmed],
    day: date,
    *,
    intervals: float | None,
) -> LoadPace | None:
    """The threshold pace a run's or a swim's load is worked out with, and whose it is.

    `confirmed` holds the athlete's values of the sport's threshold, the
    run's threshold pace or the swim's CSS, in the order they were confirmed,
    and `day` is the activity's, on the athlete's calendar. The athlete's value
    in force on that day (`thresholds.in_force`) where there is one. Otherwise
    the threshold Intervals.icu recorded on the activity, a speed in metres per
    second, as a pace: 1000 / speed seconds per kilometre for a run, 100 /
    speed per 100 m for a swim, unrounded. A speed missing, zero or below is
    none. None when neither side has one, or for a sport other than the two,
    and then the activity has no load of ours.
    """
    metres = _PACE_METRES.get(sport)
    if metres is None:
        return None
    held = thresholds.in_force(confirmed, day)
    if held is not None:
        return LoadPace(pace=held.value, source="ours")
    if intervals is not None and math.isfinite(intervals) and intervals > 0:
        return LoadPace(pace=metres / intervals, source="intervals")
    return None


def load_distance(
    sport: str,
    distance_m: float | None,
    *,
    indoor: bool | None,
    grade_factor: float | None,
    model_version: int | None,
) -> float | None:
    """The distance a run's or a swim's load from pace is worked out on, in metres.

    A run's recorded distance times its grade factor (spec 8.3), where the factor is
    used (`factor_used`); the recorded distance otherwise, and for a swim.
    """
    if distance_m is None:
        return None
    factor = factor_used(
        sport, indoor=indoor, grade_factor=grade_factor, model_version=model_version
    )
    return distance_m if factor is None else distance_m * factor


def factor_used(
    sport: str, *, indoor: bool | None, grade_factor: float | None, model_version: int | None
) -> float | None:
    """The grade factor a run's load and grade-adjusted pace read, or None.

    A run's factor where the run is not indoors and the factor is of the current
    formulas, finite and above zero. None for a swim, an indoor run, and a run without
    such a factor: that one keeps its recorded distance (a ruling of step A1 of stage 5).
    """
    if sport != "run" or indoor or grade_factor is None or not _above_zero(grade_factor):
        return None
    if model_version != MODEL_VERSION:
        return None
    return grade_factor


@dataclass(frozen=True)
class RunPaces:
    # Seconds per kilometre: the run's moving time over its recorded distance, and
    # the same over its grade factor (`factor_used`), None where none is used.
    pace: float
    grade_adjusted_pace: float | None


def run_paces(
    sport: str,
    moving_seconds: int | None,
    distance_m: float | None,
    *,
    indoor: bool | None,
    grade_factor: float | None,
    model_version: int | None,
) -> RunPaces | None:
    """A run's pace and its grade-adjusted pace: the pace over the factor its load reads.

    None for another sport, and for a run without a moving time or a distance above
    zero.
    """
    if sport != "run" or moving_seconds is None or moving_seconds <= 0:
        return None
    if distance_m is None or not _above_zero(distance_m):
        return None
    pace = moving_seconds / distance_m * 1000
    factor = factor_used(
        sport, indoor=indoor, grade_factor=grade_factor, model_version=model_version
    )
    return RunPaces(pace=pace, grade_adjusted_pace=None if factor is None else pace / factor)


@dataclass(frozen=True)
class LoadHeartRates:
    # In beats per minute.
    lthr: float
    max_hr: float
    rest: float
    # Whose LTHR and maximum heart rate they are: the athlete's, confirmed
    # here, or the ones Intervals.icu recorded on the activity. The resting
    # heart rate is always the wellness record's of the day.
    source: Source


def heart_rate_sport(sport: str) -> Sport:
    """Whose heart rates a heart-rate load reads: a run the run's, a swim the swim's.

    A ride without measured power and any activity of another sport read the
    bike's (step 4 of stage 3, decision 3).
    """
    if sport == "run":
        return "run"
    if sport == "swim":
        return "swim"
    return thresholds.BIKE


def load_heart_rates(
    lthr: Iterable[thresholds.Confirmed],
    max_hr: Iterable[thresholds.Confirmed],
    day: date,
    *,
    intervals_lthr: float | None,
    intervals_max_hr: float | None,
    rest: float | None,
) -> LoadHeartRates | None:
    """The heart rates a heart-rate load is worked out with, and whose they are.

    `lthr` and `max_hr` hold the athlete's values of the sport's LTHR and
    maximum heart rate (`heart_rate_sport`), in the order they were confirmed,
    and `day` is the activity's, on the athlete's calendar. The athlete's two
    in force on that day where both hold. Otherwise the LTHR and maximum heart
    rate Intervals.icu recorded on the activity, where both are numbers above
    zero. Never one of each: with only one of the athlete's holding,
    Intervals.icu's pair is used. `rest` is the resting heart rate of the
    wellness record of the activity's day. None without one, or when neither
    pair is complete, and then the activity has no heart-rate load of ours.
    """
    if rest is None:
        return None
    held_lthr = thresholds.in_force(lthr, day)
    held_max = thresholds.in_force(max_hr, day)
    if held_lthr is not None and held_max is not None:
        return LoadHeartRates(
            lthr=held_lthr.value, max_hr=held_max.value, rest=float(rest), source="ours"
        )
    if (
        intervals_lthr is not None
        and intervals_max_hr is not None
        and _above_zero(intervals_lthr)
        and _above_zero(intervals_max_hr)
    ):
        return LoadHeartRates(
            lthr=intervals_lthr, max_hr=intervals_max_hr, rest=float(rest), source="intervals"
        )
    return None


@dataclass(frozen=True)
class ZoneLthr:
    # In beats per minute.
    lthr: float
    # Whose it is: the athlete's, confirmed here, or the one Intervals.icu recorded
    # on the activity.
    source: Source


def zone_lthr(
    lthr: Iterable[thresholds.Confirmed], day: date, *, intervals_lthr: float | None
) -> ZoneLthr | None:
    """The LTHR an activity's time at each heart rate is zoned against, and whose it is.

    `lthr` holds the athlete's values of the sport's LTHR (`heart_rate_sport`), in the
    order they were confirmed, and `day` is the activity's, on the athlete's calendar. The
    athlete's in force on that day where there is one; otherwise the one Intervals.icu
    recorded on the activity, where it is a number above zero. None when neither side has
    one.

    It stands apart from `load_heart_rates` because a zone is a share of the LTHR alone,
    where a heart-rate load also needs a maximum and the day's resting heart rate: asking
    for those would leave out every day with no resting heart rate, and would pass over
    the athlete's own LTHR where no maximum is confirmed.
    """
    held = thresholds.in_force(lthr, day)
    if held is not None:
        return ZoneLthr(lthr=held.value, source="ours")
    if intervals_lthr is not None and _above_zero(intervals_lthr):
        return ZoneLthr(lthr=intervals_lthr, source="intervals")
    return None


def _above_zero(value: float) -> bool:
    return math.isfinite(value) and value > 0
