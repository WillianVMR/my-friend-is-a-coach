"""Our numbers next to Intervals.icu's (spec 8.8).

    docker compose exec backend python -m app.athlete.check

Stage 1 is accepted only when our numbers match Intervals.icu's. Real rides
are health data and cannot be committed, so this comparison does not live in a
test fixture. It runs against a database, and it reports agreement as counts
only: how many rides are within tolerance, never a watt or a load. The tests of
the formulas themselves use made-up rides (`tests/athlete`).

It first prints which database it reads. It makes one read-only call to
Intervals.icu, for the power curves, and writes nothing anywhere. Fitness and
fatigue are compared with the daily values the sync already stored.

The comparison tests the formulas, so it works out each ride's load with the
FTP Intervals.icu used, for the rides and for the days, whatever FTP the
stored load used (spec 8.5). How many rides used another FTP here is counted.

Runs and swims are compared the same way, each with Intervals.icu's pace load
and our formula worked out with the threshold pace Intervals.icu recorded on
the activity. That is reported and judged against nothing: spec 8.8 asks for
no share of them.

So is the heart-rate load of every activity that has one of Intervals.icu's:
ours is worked out from the stored time at each heart rate with the LTHR,
maximum and resting heart rate Intervals.icu recorded on the activity, and the
athlete's weighting. Until the athlete has chosen a weighting, nothing is
compared and the check says so, never which weighting it is.
"""

import math
import sys
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal, TextIO, cast

from sqlalchemy import ColumnElement, Engine, and_, exists, func, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.athlete.activity_load import a_ride_with_power
from app.athlete.compute import MODEL_VERSION, POWER_CURVE
from app.athlete.fitness import ALL_SPORTS, ActivityLoad, daily_series
from app.athlete.heart import hr_load
from app.athlete.load import PACED, factor_used, load_brought, load_pace, run_paces
from app.athlete.paced import run_load, swim_load
from app.athlete.power import load as formula_load
from app.auth.accounts import owner_athlete_id
from app.db.models import (
    Activity,
    ActivityCurve,
    ActivityFlag,
    Athlete,
    DailyLoad,
    WellnessDay,
)
from app.db.session import create_db_engine
from app.ingestion import schemas
from app.ingestion.encoding import decode_hr_time
from app.ingestion.intervals import IntervalsClient, IntervalsError
from app.settings import Settings, get_settings

# The tolerances of spec 8.8.
NORMALIZED_POWER_WATTS = 1
LOAD_SHARE = 0.03
LOAD_POINTS = 2.0
LOAD_RIDES_REQUIRED = 0.95
CURVE_SHARE = 0.01
# The athlete's threshold paces are whole or half seconds (`app.athlete.pace`).
# Intervals.icu's comes as a speed, and turned into a pace it is seldom whole:
# a gap smaller than half a second is the speed's rounding, not another
# threshold.
SAME_PACE_SECONDS = 0.5
DAILY_POINTS = 1.0
# Our grade-adjusted pace of a run agrees with Intervals.icu's within this share of
# theirs (step A1 of stage 5, spec 8.3). Compared on the paces in seconds per km; the
# measurement of 2026-12-18 that chose the variant compared the speeds.
PACE_SHARE = 0.02
WARM_UP_DAYS = 90

# The durations at which the power curve is compared, and how they are named.
CHECK_DURATIONS = {5: "5 s", 60: "1 min", 300: "5 min", 1200: "20 min", 3600: "60 min"}


@dataclass(frozen=True)
class Agreement:
    compared: int
    agreeing: int

    @property
    def share(self) -> float | None:
        return self.agreeing / self.compared if self.compared else None

    def __str__(self) -> str:
        if not self.compared:
            return "nothing to compare"
        return f"{self.agreeing} of {self.compared} ({100 * self.agreeing // self.compared}%)"


@dataclass(frozen=True)
class DayComparison:
    """Our fitness and fatigue of one day next to Intervals.icu's."""

    day: date
    # Both series start from nothing, so the first days say little. They are
    # shown and not counted (spec 8.8).
    in_warm_up: bool
    fitness: float
    intervals_fitness: float
    fatigue: float
    intervals_fatigue: float

    @property
    def fitness_difference(self) -> float:
        """Ours minus theirs."""
        return self.fitness - self.intervals_fitness

    @property
    def fatigue_difference(self) -> float:
        return self.fatigue - self.intervals_fatigue

    @property
    def fitness_agrees(self) -> bool:
        return abs(self.fitness_difference) <= DAILY_POINTS

    @property
    def fatigue_agrees(self) -> bool:
        return abs(self.fatigue_difference) <= DAILY_POINTS


@dataclass(frozen=True)
class RideComparison:
    """Our normalized power and load of one ride next to Intervals.icu's."""

    day: date
    name: str | None
    intervals_id: str
    normalized_watts: float
    intervals_normalized_watts: int
    # Our formula's load with the FTP Intervals.icu used (`comparison_load`),
    # whatever FTP the stored load used: what tests the formula.
    load: float
    intervals_load: int
    # The FTP Intervals.icu used, and the one the stored load was worked out
    # with, if there is a stored load.
    intervals_ftp: int
    stored_load_ftp: int | None

    @property
    def stored_load_on_another_ftp(self) -> bool:
        """The stored load used another FTP than Intervals.icu's (R11).

        Then the stored load, and the daily series the other screens show,
        differ from Intervals.icu's because the FTPs differ, whatever the
        formulas give.
        """
        return self.stored_load_ftp is not None and self.stored_load_ftp != self.intervals_ftp

    @property
    def normalized_watts_difference(self) -> int:
        """Ours minus theirs, in whole watts.

        Intervals.icu gives whole watts, so ours is rounded the same way first.
        This is the difference that is judged, and the one to show.
        """
        return round(self.normalized_watts) - self.intervals_normalized_watts

    @property
    def normalized_watts_agrees(self) -> bool:
        return abs(self.normalized_watts_difference) <= NORMALIZED_POWER_WATTS

    @property
    def load_difference(self) -> float:
        return self.load - self.intervals_load

    @property
    def load_agrees(self) -> bool:
        return abs(self.load_difference) <= max(LOAD_POINTS, LOAD_SHARE * self.intervals_load)


PacedSport = Literal["run", "swim"]


@dataclass(frozen=True)
class PacedComparison:
    """Our load of one run or swim next to Intervals.icu's pace load."""

    day: date
    name: str | None
    intervals_id: str
    sport: PacedSport
    # Our formula's load with the threshold pace Intervals.icu recorded
    # (`paced_comparison_load`), whatever threshold the stored load used:
    # what tests the formula.
    load: float
    intervals_pace_load: float
    # Intervals.icu's threshold as a pace, as `load_pace` turns it into one:
    # seconds per kilometre for a run, per 100 m for a swim. And the one the
    # stored load was worked out with, and whose, if there is a stored load.
    intervals_pace: float
    stored_load_pace: float | None
    stored_load_pace_source: str | None

    @property
    def stored_load_on_another_threshold(self) -> bool:
        """The stored load used the athlete's own threshold, and it is not Intervals.icu's.

        The same measure as `RideComparison.stored_load_on_another_ftp` (R11).
        A stored load on Intervals.icu's own threshold is on the same one.
        """
        return (
            self.stored_load_pace_source == "ours"
            and self.stored_load_pace is not None
            and abs(self.stored_load_pace - self.intervals_pace) >= SAME_PACE_SECONDS
        )

    @property
    def load_difference(self) -> float:
        """Ours minus theirs."""
        return self.load - self.intervals_pace_load

    @property
    def load_agrees(self) -> bool:
        """The rule of the rides' load (`RideComparison.load_agrees`)."""
        return abs(self.load_difference) <= max(LOAD_POINTS, LOAD_SHARE * self.intervals_pace_load)


def load_within(ours: float, theirs: float) -> bool:
    """The rule of the rides' load, for any load compared with one of Intervals.icu's."""
    return abs(ours - theirs) <= max(LOAD_POINTS, LOAD_SHARE * theirs)


@dataclass(frozen=True)
class GradeAdjustedComparison:
    """Our grade-adjusted pace of one run next to Intervals.icu's, and its load from pace.

    Step A1 of stage 5 (spec 8.3, 8.8). Intervals.icu's `gap` is read as metres per
    second (R349). The loads are our formula's with the threshold pace Intervals.icu
    recorded (`paced_comparison_load`), on the recorded distance and on the distance
    times our grade factor: which one Intervals.icu's load from pace is (R52).
    """

    day: date
    name: str | None
    intervals_id: str
    grade_factor: float
    # Seconds per kilometre.
    grade_adjusted_pace: float
    # Intervals.icu's `gap` as a pace; None on a run that carries no `gap`.
    intervals_grade_adjusted_pace: float | None
    # None, with both loads, on a run that carries no load from pace and threshold
    # pace of Intervals.icu's.
    intervals_pace_load: float | None
    load_on_recorded_distance: float | None
    load_on_graded_distance: float | None

    @property
    def pace_difference(self) -> float | None:
        """Ours minus theirs, in seconds per kilometre."""
        if self.intervals_grade_adjusted_pace is None:
            return None
        return self.grade_adjusted_pace - self.intervals_grade_adjusted_pace

    @property
    def pace_agrees(self) -> bool | None:
        """Within `PACE_SHARE` of Intervals.icu's pace."""
        if self.pace_difference is None or self.intervals_grade_adjusted_pace is None:
            return None
        return abs(self.pace_difference) <= PACE_SHARE * self.intervals_grade_adjusted_pace

    @property
    def load_on_recorded_distance_agrees(self) -> bool | None:
        return _agrees(self.load_on_recorded_distance, self.intervals_pace_load)

    @property
    def load_on_graded_distance_agrees(self) -> bool | None:
        return _agrees(self.load_on_graded_distance, self.intervals_pace_load)


def _agrees(ours: float | None, theirs: float | None) -> bool | None:
    return None if ours is None or theirs is None else load_within(ours, theirs)


def grade_adjusted_comparisons(
    session: Session, athlete_id: uuid.UUID | None
) -> list[GradeAdjustedComparison]:
    """Every run of the athlete's compared (`_grade_compared`), newest first."""
    compared = []
    for (
        day,
        name,
        intervals_id,
        seconds,
        distance,
        indoor,
        factor,
        model_version,
        gap,
        their_speed,
        their_load,
    ) in session.execute(
        select(
            Activity.local_date,
            Activity.name,
            Activity.intervals_id,
            Activity.moving_seconds,
            Activity.distance_m,
            Activity.indoor,
            Activity.grade_factor,
            Activity.model_version,
            Activity.intervals_gap,
            Activity.intervals_threshold_pace,
            Activity.intervals_pace_load,
        )
        .where(Activity.athlete_id == athlete_id, _grade_compared())
        .order_by(Activity.start_time.desc(), Activity.id.desc())
    ):
        used = factor_used("run", indoor=indoor, grade_factor=factor, model_version=model_version)
        paces = run_paces(
            "run",
            seconds,
            distance,
            indoor=indoor,
            grade_factor=factor,
            model_version=model_version,
        )
        # The query already asks for all of them; said again for the type checker.
        if (
            intervals_id is None
            or used is None
            or paces is None
            or paces.grade_adjusted_pace is None
            or not distance
        ):
            continue
        theirs = 1000 / gap if gap is not None and math.isfinite(gap) and gap > 0 else None
        on_recorded = on_graded = None
        if their_load is not None:
            on_recorded = _load_of(paced_comparison_load("run", seconds, distance, their_speed))
            on_graded = _load_of(
                paced_comparison_load("run", seconds, distance * used, their_speed)
            )
        if theirs is None and on_recorded is None:
            continue
        compared.append(
            GradeAdjustedComparison(
                day=day,
                name=name,
                intervals_id=intervals_id,
                grade_factor=used,
                grade_adjusted_pace=paces.grade_adjusted_pace,
                intervals_grade_adjusted_pace=theirs,
                intervals_pace_load=their_load if on_recorded is not None else None,
                load_on_recorded_distance=on_recorded,
                load_on_graded_distance=on_graded if on_recorded is not None else None,
            )
        )
    return compared


def _load_of(worked_out: tuple[float, float] | None) -> float | None:
    return None if worked_out is None else worked_out[0]


def count_grade_adjusted(
    compared: list[GradeAdjustedComparison],
) -> tuple[Agreement, Agreement, Agreement]:
    """How many runs' paces, loads on the recorded distance and loads on the distance on
    the flat were compared, and how many agree. Reported, not judged."""

    def counted(verdicts: Iterable[bool | None]) -> Agreement:
        given = [one for one in verdicts if one is not None]
        return Agreement(len(given), sum(given))

    return (
        counted(one.pace_agrees for one in compared),
        counted(one.load_on_recorded_distance_agrees for one in compared),
        counted(one.load_on_graded_distance_agrees for one in compared),
    )


# What a heart-rate load is compared within: the load our heart-rate load
# stands in for, or would be next to. A ride with power is told apart as
# `a_ride_with_power` tells it; any sport but the three is another.
HeartRateGroup = Literal["ride_with_power", "outdoor_ride", "run", "swim", "other"]
HEART_RATE_GROUPS: tuple[HeartRateGroup, ...] = (
    "ride_with_power",
    "outdoor_ride",
    "run",
    "swim",
    "other",
)


def heart_rate_group(
    sport: str, measured_power: bool | None, normalized_watts: float | None
) -> HeartRateGroup:
    """The group an activity's heart-rate load is counted in."""
    if sport == "bike":
        if a_ride_with_power(sport, measured_power, normalized_watts):
            return "ride_with_power"
        return "outdoor_ride"
    if sport == "run":
        return "run"
    if sport == "swim":
        return "swim"
    return "other"


@dataclass(frozen=True)
class HeartRateComparison:
    """Our heart-rate load of one activity next to Intervals.icu's."""

    day: date
    name: str | None
    intervals_id: str
    group: HeartRateGroup
    # Our formula's load with the heart rates Intervals.icu recorded on the
    # activity and the athlete's weighting (`hr_comparison_load`), whatever
    # the stored load used: what tests the formula.
    load: float
    intervals_hr_load: float
    # The LTHR and maximum heart rate Intervals.icu recorded, and the ones the
    # stored heart-rate load was worked out with, and whose, if there is one.
    intervals_lthr: float
    intervals_max_hr: float
    stored_load_lthr: float | None
    stored_load_max_hr: float | None
    stored_load_hr_source: str | None

    @property
    def stored_load_on_other_heart_rates(self) -> bool:
        """The stored load used the athlete's own heart rates, and they are not Intervals.icu's.

        The same measure as `RideComparison.stored_load_on_another_ftp` (R11).
        A stored load on Intervals.icu's own heart rates is on the same ones.
        """
        return self.stored_load_hr_source == "ours" and (
            self.stored_load_lthr != self.intervals_lthr
            or self.stored_load_max_hr != self.intervals_max_hr
        )

    @property
    def load_difference(self) -> float:
        """Ours minus theirs."""
        return self.load - self.intervals_hr_load

    @property
    def load_agrees(self) -> bool:
        """The rule of the rides' load (`RideComparison.load_agrees`)."""
        return abs(self.load_difference) <= max(LOAD_POINTS, LOAD_SHARE * self.intervals_hr_load)


@dataclass(frozen=True)
class CurveValue:
    """The best power at one duration: ours next to Intervals.icu's."""

    seconds: int
    ours: float
    theirs: int

    @property
    def difference(self) -> float:
        """Ours minus theirs."""
        return self.ours - self.theirs

    @property
    def agrees(self) -> bool:
        return abs(self.difference) <= CURVE_SHARE * self.theirs


@dataclass(frozen=True)
class RideCurves:
    """One ride's power curve next to Intervals.icu's, at the checked durations both have."""

    day: date
    name: str | None
    intervals_id: str
    values: tuple[CurveValue, ...]
    # Part of the ride's power is flagged (spec 7.4). In our curve that part
    # counts as no power and Intervals.icu keeps it, so the two differ on
    # purpose: the ride is shown and counted neither way.
    set_aside: bool = False


def comparison_load(
    moving_seconds: int | None, normalized_watts: float | None, intervals_ftp: int | None
) -> float | None:
    """Our formula's load of a ride with the FTP Intervals.icu used (spec 8.5 and 8.8).

    What is held against Intervals.icu's load, for the rides and for the days,
    whatever FTP the stored load used: the comparison tests the formula, and
    a load worked out with the athlete's own FTP would differ from
    Intervals.icu's because the FTPs differ. Worked out from the stored
    normalized power when the comparison is read. None without our normalized
    power, or without a moving time or an FTP from Intervals.icu above zero.
    """
    if moving_seconds is None or moving_seconds <= 0:
        return None
    if intervals_ftp is None or intervals_ftp <= 0:
        return None
    return formula_load(moving_seconds, normalized_watts, intervals_ftp)


def ride_comparisons(session: Session, athlete_id: uuid.UUID | None) -> list[RideComparison]:
    """Every ride of the athlete's compared (`_compared`), newest first."""
    rides = []
    for (
        day,
        name,
        intervals_id,
        seconds,
        watts,
        their_watts,
        their_ftp,
        their_load,
        stored_load_ftp,
    ) in session.execute(
        select(
            Activity.local_date,
            Activity.name,
            Activity.intervals_id,
            Activity.moving_seconds,
            Activity.normalized_watts,
            Activity.intervals_weighted_watts,
            Activity.intervals_ftp,
            Activity.intervals_load,
            Activity.load_ftp,
        )
        .where(Activity.athlete_id == athlete_id, _compared())
        .order_by(Activity.start_time.desc(), Activity.id.desc())
    ):
        ours = comparison_load(seconds, watts, their_ftp)
        # The query already leaves these out; said again for the type checker.
        if (
            intervals_id is None
            or ours is None
            or watts is None
            or their_watts is None
            or their_ftp is None
            or their_load is None
        ):
            continue
        rides.append(
            RideComparison(
                day=day,
                name=name,
                intervals_id=intervals_id,
                normalized_watts=watts,
                intervals_normalized_watts=their_watts,
                load=ours,
                intervals_load=their_load,
                intervals_ftp=their_ftp,
                stored_load_ftp=stored_load_ftp,
            )
        )
    return rides


def paced_comparison_load(
    sport: str,
    moving_seconds: int | None,
    distance_m: float | None,
    intervals_threshold_pace: float | None,
) -> tuple[float, float] | None:
    """Our formula's load of a run or a swim with the threshold Intervals.icu recorded.

    With the threshold pace as `load_pace` turns Intervals.icu's speed into
    one, the athlete's own left out: the comparison tests the formula, like
    `comparison_load` for a ride. The load and that pace; None for another
    sport, or without a moving time, a distance or Intervals.icu's threshold
    above zero.
    """
    pace = load_pace(sport, (), date.min, intervals=intervals_threshold_pace)
    if pace is None:
        return None
    formula = run_load if sport == "run" else swim_load
    load = formula(moving_seconds, distance_m, pace.pace)
    if load is None:
        return None
    return load, pace.pace


def paced_comparisons(session: Session, athlete_id: uuid.UUID | None) -> list[PacedComparison]:
    """Every run and swim of the athlete's compared (`_paced_compared`), newest first."""
    compared = []
    for (
        day,
        name,
        intervals_id,
        sport,
        seconds,
        distance,
        their_speed,
        their_load,
        stored_pace,
        stored_source,
    ) in session.execute(
        select(
            Activity.local_date,
            Activity.name,
            Activity.intervals_id,
            Activity.sport,
            Activity.moving_seconds,
            Activity.distance_m,
            Activity.intervals_threshold_pace,
            Activity.intervals_pace_load,
            Activity.load_pace,
            Activity.load_pace_source,
        )
        .where(Activity.athlete_id == athlete_id, _paced_compared())
        .order_by(Activity.start_time.desc(), Activity.id.desc())
    ):
        worked_out = paced_comparison_load(sport, seconds, distance, their_speed)
        # The query already leaves out the id and the pace load missing; said again
        # for the type checker. A speed that is not a number is left out here.
        if intervals_id is None or worked_out is None or their_load is None:
            continue
        ours, their_pace = worked_out
        compared.append(
            PacedComparison(
                day=day,
                name=name,
                intervals_id=intervals_id,
                sport=cast(PacedSport, sport),
                load=ours,
                intervals_pace_load=their_load,
                intervals_pace=their_pace,
                stored_load_pace=stored_pace,
                stored_load_pace_source=stored_source,
            )
        )
    return compared


def count_agreeing_paced(activities: list[PacedComparison]) -> dict[PacedSport, Agreement]:
    """For runs and for swims apart: how many were compared, and how many agree.

    Reported, not judged: spec 8.8 asks for no share of them.
    """
    counted: dict[PacedSport, Agreement] = {}
    for sport in cast(tuple[PacedSport, ...], PACED):
        of_sport = [activity for activity in activities if activity.sport == sport]
        counted[sport] = Agreement(len(of_sport), sum(one.load_agrees for one in of_sport))
    return counted


def count_paced_on_another_threshold(activities: list[PacedComparison]) -> int:
    """Of the runs and swims compared, how many have a stored load on another threshold.

    Counted, not judged, like `count_rides_on_another_ftp`.
    """
    return sum(activity.stored_load_on_another_threshold for activity in activities)


def hr_comparison_load(
    hr_time: bytes | None,
    model_version: int | None,
    *,
    intervals_lthr: float | None,
    intervals_max_hr: float | None,
    intervals_resting_hr: float | None,
    weighting: float | None,
) -> float | None:
    """Our formula's heart-rate load with the heart rates Intervals.icu recorded on the activity.

    The LTHR, maximum and resting heart rate as Intervals.icu recorded them,
    the athlete's own left out, and the athlete's weighting: the comparison
    tests the formula, like `comparison_load` for a ride. Worked out from the
    stored time at each heart rate of the current formulas. None without that
    time, a weighting, or heart rates the formula takes (`hr_load`).
    """
    if hr_time is None or model_version != MODEL_VERSION or weighting is None:
        return None
    return hr_load(
        decode_hr_time(hr_time),
        lthr=intervals_lthr,
        max_hr=intervals_max_hr,
        rest=intervals_resting_hr,
        k=weighting,
    )


def hr_weighting_set(session: Session, athlete_id: uuid.UUID | None) -> bool:
    """Whether the athlete chose a weighting of the heart-rate load: without one, none is
    compared."""
    chosen = exists().where(Athlete.id == athlete_id, Athlete.hr_weighting.is_not(None))
    return session.scalar(select(chosen)) is True


def heart_rate_comparisons(
    session: Session, athlete_id: uuid.UUID | None
) -> list[HeartRateComparison]:
    """Every activity of the athlete's whose heart-rate load is compared
    (`_hr_compared`), newest first.

    None while the athlete has no weighting.
    """
    compared = []
    for (
        day,
        name,
        intervals_id,
        sport,
        measured_power,
        watts,
        hr_time,
        version,
        their_load,
        their_lthr,
        their_max_hr,
        their_rest,
        weighting,
        stored_lthr,
        stored_max_hr,
        stored_source,
    ) in session.execute(
        select(
            Activity.local_date,
            Activity.name,
            Activity.intervals_id,
            Activity.sport,
            Activity.measured_power,
            Activity.normalized_watts,
            Activity.hr_time,
            Activity.model_version,
            Activity.intervals_hr_load,
            Activity.intervals_lthr,
            Activity.intervals_max_hr,
            Activity.intervals_resting_hr,
            Athlete.hr_weighting,
            Activity.load_lthr,
            Activity.load_max_hr,
            Activity.load_hr_source,
        )
        .join(Athlete, Athlete.id == Activity.athlete_id)
        .where(Activity.athlete_id == athlete_id, _hr_compared())
        .order_by(Activity.start_time.desc(), Activity.id.desc())
    ):
        ours = hr_comparison_load(
            hr_time,
            version,
            intervals_lthr=their_lthr,
            intervals_max_hr=their_max_hr,
            intervals_resting_hr=their_rest,
            weighting=weighting,
        )
        # The query already leaves out the id and the load missing; said again for the
        # type checker. Heart rates the formula does not take are left out here.
        if (
            intervals_id is None
            or ours is None
            or their_load is None
            or their_lthr is None
            or their_max_hr is None
        ):
            continue
        compared.append(
            HeartRateComparison(
                day=day,
                name=name,
                intervals_id=intervals_id,
                group=heart_rate_group(sport, measured_power, watts),
                load=ours,
                intervals_hr_load=their_load,
                intervals_lthr=their_lthr,
                intervals_max_hr=their_max_hr,
                stored_load_lthr=stored_lthr,
                stored_load_max_hr=stored_max_hr,
                stored_load_hr_source=stored_source,
            )
        )
    return compared


def count_agreeing_heart_rate(
    activities: list[HeartRateComparison],
) -> dict[HeartRateGroup, Agreement]:
    """For each group apart: how many were compared, and how many agree.

    Reported, not judged: spec 8.8 asks for no share of them.
    """
    counted: dict[HeartRateGroup, Agreement] = {}
    for group in HEART_RATE_GROUPS:
        of_group = [activity for activity in activities if activity.group == group]
        counted[group] = Agreement(len(of_group), sum(one.load_agrees for one in of_group))
    return counted


def count_on_other_heart_rates(activities: list[HeartRateComparison]) -> int:
    """Of the activities compared, how many have a stored load on other heart rates.

    Counted, not judged, like `count_rides_on_another_ftp`.
    """
    return sum(activity.stored_load_on_other_heart_rates for activity in activities)


def compare_numbers(session: Session, athlete_id: uuid.UUID | None) -> tuple[Agreement, Agreement]:
    """How many rides agree on normalized power, and how many on load."""
    return count_agreeing_rides(ride_comparisons(session, athlete_id))


def count_agreeing_rides(rides: list[RideComparison]) -> tuple[Agreement, Agreement]:
    return (
        Agreement(len(rides), sum(ride.normalized_watts_agrees for ride in rides)),
        Agreement(len(rides), sum(ride.load_agrees for ride in rides)),
    )


def count_rides_on_another_ftp(rides: list[RideComparison]) -> int:
    """Of the rides compared, how many have a stored load worked out with another FTP than theirs.

    Counted, not judged: it measures how far the athlete's FTP here and the
    one at Intervals.icu part (R11), which the comparison itself leaves out.
    """
    return sum(ride.stored_load_on_another_ftp for ride in rides)


def enough_rides_agree(load: Agreement) -> bool:
    """The row of spec 8.8 for load on rides with power: 95% of the rides."""
    return (load.share or 0) >= LOAD_RIDES_REQUIRED


def ride_curves(
    session: Session, athlete_id: uuid.UUID | None, theirs: schemas.ActivityPowerCurves
) -> list[RideCurves]:
    """The curve of every ride of the athlete's both sides have, newest first.

    A ride has a value at a checked duration when our stored curve reaches it
    and Intervals.icu gave one for it. A ride with flagged power is among
    them, and says that it is set aside.
    """
    their_curves = {curve.id: curve for curve in theirs.curves}
    flagged_power = exists().where(
        ActivityFlag.activity_id == Activity.id, ActivityFlag.kind == "power_spike"
    )
    rides = []
    for day, name, intervals_id, durations, best_values, set_aside in session.execute(
        select(
            Activity.local_date,
            Activity.name,
            Activity.intervals_id,
            ActivityCurve.durations,
            ActivityCurve.best_values,
            flagged_power,
        )
        .join(ActivityCurve, ActivityCurve.activity_id == Activity.id)
        .where(Activity.athlete_id == athlete_id, _compared(), ActivityCurve.kind == POWER_CURVE)
        .order_by(Activity.start_time.desc(), Activity.id.desc())
    ):
        # The query already asks for an id; said again for the type checker.
        if intervals_id is None or (their_curve := their_curves.get(intervals_id)) is None:
            continue
        ours = dict(zip(durations, best_values, strict=True))
        rides.append(
            RideCurves(
                day=day,
                name=name,
                intervals_id=intervals_id,
                values=tuple(
                    CurveValue(seconds=duration, ours=ours[duration], theirs=watts)
                    for duration in CHECK_DURATIONS
                    if duration in ours
                    and (watts := _at(theirs, their_curve, duration)) is not None
                ),
                set_aside=set_aside,
            )
        )
    return rides


def not_set_aside(rides: list[RideCurves]) -> list[RideCurves]:
    """The rides whose curve is held against Intervals.icu's: those not set aside."""
    return [ride for ride in rides if not ride.set_aside]


def count_agreeing_curves(rides: list[RideCurves]) -> dict[int, Agreement]:
    """At each checked duration: how many rides have a value on both sides, and how many agree.

    A ride that is set aside is counted neither way.
    """
    by_ride = {}
    for duration in CHECK_DURATIONS:
        values = [
            value
            for ride in not_set_aside(rides)
            for value in ride.values
            if value.seconds == duration
        ]
        by_ride[duration] = Agreement(len(values), sum(value.agrees for value in values))
    return by_ride


def best_of_each_side(rides: list[RideCurves]) -> dict[int, CurveValue | None]:
    """Each side's best over all the rides, at each checked duration.

    The two bests need not come from the same ride. None where no ride has a
    value on both sides. A ride that is set aside gives neither side its best:
    Intervals.icu's would be the very spike that set it aside.
    """
    best: dict[int, CurveValue | None] = {}
    for duration in CHECK_DURATIONS:
        values = [
            value
            for ride in not_set_aside(rides)
            for value in ride.values
            if value.seconds == duration
        ]
        best[duration] = (
            CurveValue(
                seconds=duration,
                ours=max(value.ours for value in values),
                theirs=max(value.theirs for value in values),
            )
            if values
            else None
        )
    return best


def curve_is_met(best: dict[int, CurveValue | None]) -> bool:
    """The power curve row of spec 8.8: every best there is agrees, and there is one."""
    compared = [value for value in best.values() if value is not None]
    return bool(compared) and all(value.agrees for value in compared)


def compare_curves(
    session: Session, athlete_id: uuid.UUID | None, theirs: schemas.ActivityPowerCurves
) -> tuple[dict[int, Agreement], dict[int, bool | None]]:
    """The power curve at each checked duration: ride by ride, and the best over all rides.

    For the best, None means that neither side has a value at that duration.
    """
    rides = ride_curves(session, athlete_id, theirs)
    best = best_of_each_side(rides)
    return count_agreeing_curves(rides), {
        duration: value.agrees if value is not None else None for duration, value in best.items()
    }


def day_comparisons(session: Session, athlete_id: uuid.UUID | None) -> list[DayComparison]:
    """The athlete's fitness and fatigue of all sports together next to Intervals.icu's,
    oldest day first.

    Not the stored series: one built when this is read, from the activities
    that count, with each ride's load worked out with Intervals.icu's FTP
    (`compare_series`). An outdoor ride and an activity of another sport bring
    our heart-rate load worked out with the heart rates Intervals.icu recorded
    and the athlete's weighting (`hr_comparison_load`) where there is one. It
    ends on the last day of the stored series of all sports together; with no
    stored series there is nothing to compare.
    """
    last_day = session.scalars(
        select(func.max(DailyLoad.local_date)).where(
            DailyLoad.athlete_id == athlete_id, DailyLoad.sport == ALL_SPORTS
        )
    ).one()
    if last_day is None:
        return []
    activities = []
    for (
        day,
        sport,
        kind,
        seconds,
        measured_power,
        watts,
        their_ftp,
        hr_time,
        their_lthr,
        their_max_hr,
        their_rest,
        weighting,
        version,
        theirs,
    ) in session.execute(
        select(
            Activity.local_date,
            Activity.sport,
            Activity.type,
            Activity.moving_seconds,
            Activity.measured_power,
            Activity.normalized_watts,
            Activity.intervals_ftp,
            Activity.hr_time,
            Activity.intervals_lthr,
            Activity.intervals_max_hr,
            Activity.intervals_resting_hr,
            Athlete.hr_weighting,
            Activity.model_version,
            Activity.intervals_load,
        )
        .join(Athlete, Athlete.id == Activity.athlete_id)
        .where(Activity.athlete_id == athlete_id, Activity.counts)
    ):
        # What the activity brings to the stored series (`app.athlete.daily`),
        # with our formula's load on Intervals.icu's numbers in the place of
        # the stored one. Numbers of older formulas bring Intervals.icu's load, as there.
        # A run or a swim brings Intervals.icu's own load here, not ours
        # (decided by the athlete on 2026-12-07, step 3 of stage 3).
        ours: float | None = None
        hr_source: Literal["ours"] | None = None
        if sport in PACED:
            pass
        elif a_ride_with_power(sport, measured_power, watts):
            ours = comparison_load(seconds, watts, their_ftp)
        else:
            # An outdoor ride or another sport: our heart-rate load on
            # Intervals.icu's heart rates (step 4 of stage 3, decision 9).
            ours = hr_comparison_load(
                hr_time,
                version,
                intervals_lthr=their_lthr,
                intervals_max_hr=their_max_hr,
                intervals_resting_hr=their_rest,
                weighting=weighting,
            )
            # Brought here as the athlete's own would be in the stored series:
            # the heart rates are the comparison's, not a fallback.
            hr_source = "ours" if ours is not None else None
        brought = load_brought(
            sport=sport,
            ours=ours,
            model_version=version,
            intervals=theirs,
            # No load of ours is passed for a run or a swim, so no threshold either.
            pace_source=None,
            hr_source=hr_source,
        )
        if brought is not None:
            activities.append(ActivityLoad(day=day, sport=sport, type=kind, load=brought.load))
    intervals_days = {
        day: (fitness, fatigue)
        for day, fitness, fatigue in session.execute(
            select(
                WellnessDay.local_date,
                WellnessDay.intervals_fitness,
                WellnessDay.intervals_fatigue,
            ).where(WellnessDay.athlete_id == athlete_id, WellnessDay.local_date <= last_day)
        )
    }
    return compare_series(activities, intervals_days, last_day=last_day)


def compare_series(
    activities: Iterable[ActivityLoad],
    intervals_days: Mapping[date, tuple[float | None, float | None]],
    *,
    last_day: date,
) -> list[DayComparison]:
    """A series built from these loads next to Intervals.icu's daily values, oldest day first.

    `activities` are those that count, each with the load it brings to the
    comparison; `intervals_days` holds Intervals.icu's fitness and fatigue by
    day. The series of all sports together runs from the first activity to
    `last_day` (`fitness.daily_series`). Days for which Intervals.icu gave no
    value are left out. The first WARM_UP_DAYS days of the series are marked:
    spec 8.8 does not count them.
    """
    series = [day for day in daily_series(activities, last_day=last_day) if day.sport == ALL_SPORTS]
    if not series:
        return []
    compared_from = series[0].day + timedelta(days=WARM_UP_DAYS)
    comparisons = []
    for day in series:
        their_fitness, their_fatigue = intervals_days.get(day.day, (None, None))
        if their_fitness is None or their_fatigue is None:
            continue
        comparisons.append(
            DayComparison(
                day=day.day,
                in_warm_up=day.day < compared_from,
                fitness=day.fitness,
                intervals_fitness=their_fitness,
                fatigue=day.fatigue,
                intervals_fatigue=their_fatigue,
            )
        )
    return comparisons


def compare_days(session: Session, athlete_id: uuid.UUID | None) -> tuple[Agreement, Agreement]:
    """How many days agree on fitness and on fatigue, after the warm-up."""
    return count_agreeing_days(day_comparisons(session, athlete_id))


def count_agreeing_days(days: list[DayComparison]) -> tuple[Agreement, Agreement]:
    compared = [day for day in days if not day.in_warm_up]
    return (
        Agreement(len(compared), sum(day.fitness_agrees for day in compared)),
        Agreement(len(compared), sum(day.fatigue_agrees for day in compared)),
    )


def every_day_agrees(agreement: Agreement) -> bool:
    """The fitness and fatigue row of spec 8.8: every day, and at least one."""
    return agreement.compared > 0 and agreement.agreeing == agreement.compared


def count_load_sources(session: Session, athlete_id: uuid.UUID | None) -> tuple[int, int]:
    """Of the athlete's activities that count and bring a load: how many bring ours, and
    how many there are.

    The rest of the load behind the daily series is Intervals.icu's own (spec 8.9).
    """
    ours, either = session.execute(
        select(
            # The condition of `load_brought`: a heart-rate load of ours
            # holds on the athlete's own heart rates and next to the current
            # formulas only, a run's or a swim's from pace only on the
            # athlete's own threshold, a ride's from power next to the
            # current formulas only.
            func.count().filter(
                Activity.load.is_not(None),
                or_(
                    and_(
                        Activity.load_hr_source == "ours",
                        Activity.model_version == MODEL_VERSION,
                    ),
                    and_(
                        Activity.load_hr_source.is_(None),
                        Activity.sport.in_(PACED),
                        Activity.load_pace_source == "ours",
                    ),
                    and_(
                        Activity.load_hr_source.is_(None),
                        Activity.sport.not_in(PACED),
                        Activity.model_version == MODEL_VERSION,
                    ),
                ),
            ),
            func.count(),
        ).where(
            Activity.athlete_id == athlete_id,
            Activity.counts,
            or_(Activity.load.is_not(None), Activity.intervals_load.is_not(None)),
        )
    ).one()
    return ours, either


def run_check(engine: Engine, client: IntervalsClient, *, today: date, out: TextIO) -> bool:
    """Print the comparison for the owner's athlete. True when every tolerance of spec
    8.8 that is built is met."""
    with Session(engine) as session:
        # Whose key the client's is (`owner_athlete_id`).
        athlete_id = owner_athlete_id(session)
        rides_met = _check_rides(session, athlete_id, client, today, out)
        # Reported only: nothing here changes what the check returns.
        _check_runs_and_swims(session, athlete_id, out)
        _check_grade_adjusted(session, athlete_id, out)
        _check_heart_rate(session, athlete_id, out)
        days_met = _check_days(session, athlete_id, out)
    return rides_met and days_met


def _check_days(session: Session, athlete_id: uuid.UUID | None, out: TextIO) -> bool:
    ours, either = count_load_sources(session, athlete_id)
    print(f"Activities whose load is our own: {ours} of {either}", file=out)

    met = True
    for name, agreement in zip(
        ("Fitness", "Fatigue"), compare_days(session, athlete_id), strict=True
    ):
        this_met = every_day_agrees(agreement)
        print(
            f"{name} within {DAILY_POINTS} after {WARM_UP_DAYS} days: {agreement}; "
            f"spec 8.8: {_met(this_met)}",
            file=out,
        )
        met = met and this_met
    return met


def _check_runs_and_swims(session: Session, athlete_id: uuid.UUID | None, out: TextIO) -> None:
    compared = paced_comparisons(session, athlete_id)
    counted = count_agreeing_paced(compared)
    named: tuple[tuple[PacedSport, str], ...] = (("run", "Runs"), ("swim", "Swims"))
    for sport, plural in named:
        # Ours worked out with Intervals.icu's threshold, as the rides' with its FTP.
        print(
            f"{plural} compared with Intervals.icu's pace load, within {LOAD_SHARE:.0%} "
            f"or {LOAD_POINTS:.0f} points: {counted[sport]}; reported, judged against nothing",
            file=out,
        )
    print(
        "Runs and swims whose stored load used another threshold than Intervals.icu's: "
        f"{count_paced_on_another_threshold(compared)}",
        file=out,
    )


def _check_grade_adjusted(session: Session, athlete_id: uuid.UUID | None, out: TextIO) -> None:
    paces, on_recorded, on_graded = count_grade_adjusted(
        grade_adjusted_comparisons(session, athlete_id)
    )
    print(
        f"Runs' grade-adjusted pace within {PACE_SHARE:.0%} of Intervals.icu's: {paces}; "
        "reported, judged against nothing",
        file=out,
    )
    print(
        f"Runs' pace load within {LOAD_SHARE:.0%} or {LOAD_POINTS:.0f} points, our formula "
        f"on the recorded distance: {on_recorded}; on the distance on the flat: {on_graded}",
        file=out,
    )


# How the command names each group of the heart-rate load, in the plural.
_HEART_RATE_PLURALS: dict[HeartRateGroup, str] = {
    "ride_with_power": "Rides with power",
    "outdoor_ride": "Outdoor rides",
    "run": "Runs",
    "swim": "Swims",
    "other": "Other activities",
}


def _check_heart_rate(session: Session, athlete_id: uuid.UUID | None, out: TextIO) -> None:
    if not hr_weighting_set(session, athlete_id):
        # Which weighting it is, once chosen, is never printed.
        print("Heart-rate load: the weighting is not set, so nothing is compared", file=out)
        return
    compared = heart_rate_comparisons(session, athlete_id)
    counted = count_agreeing_heart_rate(compared)
    for group in HEART_RATE_GROUPS:
        # Ours worked out with Intervals.icu's heart rates, as the rides' with its FTP.
        print(
            f"{_HEART_RATE_PLURALS[group]} compared with Intervals.icu's heart-rate load, "
            f"within {LOAD_SHARE:.0%} or {LOAD_POINTS:.0f} points: {counted[group]}; "
            "reported, judged against nothing",
            file=out,
        )
    print(
        "Activities whose stored heart-rate load used other heart rates than Intervals.icu's: "
        f"{count_on_other_heart_rates(compared)}",
        file=out,
    )


def _check_rides(
    session: Session,
    athlete_id: uuid.UUID | None,
    client: IntervalsClient,
    today: date,
    out: TextIO,
) -> bool:
    compared = ride_comparisons(session, athlete_id)
    power, load = count_agreeing_rides(compared)
    print(f"Rides with our numbers and Intervals.icu's: {power.compared}", file=out)
    if not power.compared:
        print("No ride to compare yet.", file=out)
        return False
    first_day, intervals_athlete_id = session.execute(
        select(Activity.local_date, Athlete.intervals_athlete_id)
        .join(Athlete, Athlete.id == Activity.athlete_id)
        .where(Activity.athlete_id == athlete_id, _compared())
        .order_by(Activity.local_date)
        .limit(1)
    ).one()
    curves = client.list_activity_power_curves(
        # Stored by the first sync; asked for only if it somehow is not there.
        intervals_athlete_id or client.get_athlete().id,
        oldest=first_day,
        newest=today,
        secs=list(CHECK_DURATIONS),
    )
    rides = ride_curves(session, athlete_id, curves)
    by_ride = count_agreeing_curves(rides)
    best_values = best_of_each_side(rides)
    best = {
        duration: value.agrees if value is not None else None
        for duration, value in best_values.items()
    }

    load_met = enough_rides_agree(load)
    curve_met = curve_is_met(best_values)
    print(f"Normalized power within {NORMALIZED_POWER_WATTS} W: {power}", file=out)
    print(
        f"Load with Intervals.icu's FTP within {LOAD_SHARE:.0%} or {LOAD_POINTS:.0f} points: "
        f"{load}; spec 8.8 asks for {LOAD_RIDES_REQUIRED:.0%}: {_met(load_met)}",
        file=out,
    )
    print(
        "Rides whose stored load used another FTP than Intervals.icu's: "
        f"{count_rides_on_another_ftp(compared)}",
        file=out,
    )
    set_aside = len(rides) - len(not_set_aside(rides))
    print(f"Rides set aside from the power curve, with flagged power: {set_aside}", file=out)
    print(f"Power curve, rides within {CURVE_SHARE:.0%} at each duration:", file=out)
    for duration, name in CHECK_DURATIONS.items():
        print(f"  {name}: {by_ride[duration]}", file=out)
    verdicts = ", ".join(
        f"{name} {'-' if best[duration] is None else 'yes' if best[duration] else 'no'}"
        for duration, name in CHECK_DURATIONS.items()
    )
    print(
        f"Best power over all rides within {CURVE_SHARE:.0%}: {verdicts}; "
        f"spec 8.8: {_met(curve_met)}",
        file=out,
    )
    return load_met and curve_met


def main(*, settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    # Host and database name only: the URL also holds a password.
    target = make_url(settings.database_url.get_secret_value())
    print(f"Database: {target.database} on {target.host}", flush=True)

    engine = create_db_engine(settings)
    try:
        with IntervalsClient.from_settings(settings) as client:
            met = run_check(engine, client, today=date.today(), out=sys.stdout)
    except IntervalsError as error:
        print(f"Check stopped: {error}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0 if met else 1


def _compared() -> ColumnElement[bool]:
    """Rides that count, with both sides' normalized power and a load from each.

    Ours is worked out with Intervals.icu's FTP (`comparison_load`), so it
    needs a moving time and that FTP above zero. The stored load plays no part.
    """
    return and_(
        Activity.intervals_id.is_not(None),
        Activity.counts,
        Activity.normalized_watts.is_not(None),
        Activity.moving_seconds > 0,
        Activity.intervals_ftp > 0,
        Activity.intervals_weighted_watts.is_not(None),
        Activity.intervals_load.is_not(None),
    )


def _paced_compared() -> ColumnElement[bool]:
    """Runs and swims that count, with Intervals.icu's pace load and what our formula needs.

    Ours is worked out with Intervals.icu's threshold (`paced_comparison_load`),
    so it needs that threshold, a moving time and a distance above zero. The
    stored load plays no part.
    """
    return and_(
        Activity.intervals_id.is_not(None),
        Activity.counts,
        Activity.sport.in_(PACED),
        Activity.intervals_pace_load.is_not(None),
        Activity.intervals_threshold_pace > 0,
        Activity.moving_seconds > 0,
        Activity.distance_m > 0,
    )


def _grade_compared() -> ColumnElement[bool]:
    """Runs that count, not indoors, with a grade factor of the current formulas, a moving
    time and a distance, that carry Intervals.icu's `gap` or its load from pace and
    threshold pace."""
    return and_(
        Activity.intervals_id.is_not(None),
        Activity.counts,
        Activity.sport == "run",
        Activity.indoor.is_not(True),
        Activity.grade_factor > 0,
        Activity.model_version == MODEL_VERSION,
        Activity.moving_seconds > 0,
        Activity.distance_m > 0,
        or_(
            Activity.intervals_gap > 0,
            and_(Activity.intervals_pace_load.is_not(None), Activity.intervals_threshold_pace > 0),
        ),
    )


def _hr_compared() -> ColumnElement[bool]:
    """Activities that count, with Intervals.icu's heart-rate load and what our formula needs.

    Ours is worked out with Intervals.icu's heart rates (`hr_comparison_load`)
    from a time at each heart rate of the current formulas, with the athlete's
    weighting. Heart rates the formula does not take are left out when it is
    worked out. The stored load plays no part.
    """
    return and_(
        Activity.intervals_id.is_not(None),
        Activity.counts,
        Activity.intervals_hr_load.is_not(None),
        Activity.hr_time.is_not(None),
        Activity.model_version == MODEL_VERSION,
        Activity.intervals_lthr.is_not(None),
        Activity.intervals_max_hr.is_not(None),
        Activity.intervals_resting_hr.is_not(None),
        Athlete.hr_weighting.is_not(None),
    )


def _at(
    curves: schemas.ActivityPowerCurves, curve: schemas.ActivityPowerCurve, duration: int
) -> int | None:
    """Intervals.icu's value for one ride at one duration, if it gave one."""
    if duration not in curves.secs:
        return None
    index = curves.secs.index(duration)
    return curve.watts[index] if index < len(curve.watts) else None


def _met(met: bool) -> str:
    return "met" if met else "not met"


if __name__ == "__main__":
    raise SystemExit(main())
