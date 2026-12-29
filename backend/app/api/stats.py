"""What the Statistics screen reads (spec 4.3 and 16).

Reads only. Everything here was computed and stored by the passes that follow a
sync (spec 8.9). A request works out only what follows from stored numbers at
once and cannot be stored for good: ramp, the distance between our value and
Intervals.icu's, the best of the rides' stored curves over periods that end
today, the critical power of the last 90 days' best efforts, which `app.athlete.ftp` fits,
and the data check's loads and daily series worked out with the FTP
Intervals.icu used (`app.athlete.check`).

The data check gives real values of single days. That is the athlete's own
data shown to the athlete, behind the login, like every other screen. The
command of the same comparison (`app.athlete.check`) stays with counts,
because its output leaves the application (spec 8.8).
"""

from datetime import date
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.api.intervals import CANNOT_ASK, intervals_client, work_of_the_session
from app.athlete import ftp
from app.athlete.check import (
    CHECK_DURATIONS,
    CURVE_SHARE,
    DAILY_POINTS,
    LOAD_POINTS,
    LOAD_RIDES_REQUIRED,
    LOAD_SHARE,
    NORMALIZED_POWER_WATTS,
    PACE_SHARE,
    WARM_UP_DAYS,
    HeartRateGroup,
    PacedSport,
    RideCurves,
    best_of_each_side,
    count_agreeing_curves,
    count_agreeing_days,
    count_agreeing_heart_rate,
    count_agreeing_paced,
    count_agreeing_rides,
    count_grade_adjusted,
    count_load_sources,
    count_on_other_heart_rates,
    count_paced_on_another_threshold,
    count_rides_on_another_ftp,
    curve_is_met,
    day_comparisons,
    enough_rides_agree,
    every_day_agrees,
    grade_adjusted_comparisons,
    heart_rate_comparisons,
    hr_weighting_set,
    not_set_aside,
    paced_comparisons,
    ride_comparisons,
    ride_curves,
)
from app.athlete.check import Agreement as Counted
from app.athlete.compute import MODEL_VERSION, POWER_CURVE
from app.athlete.curve import RideCurve, best_efforts, windows
from app.athlete.fitness import ALL_SPORTS, ramp
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, ActivityCurve, Athlete, DailyLoad
from app.db.session import get_session
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/stats", tags=["statistics"], dependencies=[Depends(require_session)]
)

# Every sport together, or one of them (spec 8.6).
Series = Literal["all", "bike", "run", "swim", "other"]


class LoadDay(BaseModel):
    day: date
    load: float
    fitness: float
    fatigue: float
    form: float
    # How far fitness moved in the seven days up to this one.
    ramp: float


class LoadSeries(BaseModel):
    """One series of daily load, fitness, fatigue and form (spec 8.6)."""

    sport: Series
    # The series there are: all sports together, and each sport with an activity.
    sports: list[Series]
    # The first and last day of the whole stored series, whatever period was
    # asked for. The last is the day of the last sync, not always today.
    first_day: date | None
    last_day: date | None
    days: list[LoadDay]


@router.get("/load")
def get_load(
    sport: Series = "all",
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> LoadSeries:
    """Daily load, fitness, fatigue, form and ramp of one series, oldest day first.

    `from` and `to` are days on the athlete's calendar, both included; without
    them the whole series comes back.
    """
    try:
        return read_load(session, athlete, sport, start, end)
    except PeriodBackwards as refused:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence) from None


# The fixed sentence for a period whose `to` is before its `from`.
PERIOD_ENDS_BEFORE_IT_STARTS = "The period ends before it starts"


class PeriodBackwards(Exception):
    """A period that ends before it starts, with its fixed sentence."""

    sentence = PERIOD_ENDS_BEFORE_IT_STARTS


def read_load(
    session: Session,
    athlete: Athlete | None,
    sport: Series,
    start: date | None,
    end: date | None,
) -> LoadSeries:
    """One of the athlete's series as `GET /stats/load` answers it; the coach's tools read it too.

    Raises PeriodBackwards for a period that ends before it starts.
    """
    if start is not None and end is not None and start > end:
        raise PeriodBackwards
    if athlete is None:
        return LoadSeries(sport=sport, sports=[], first_day=None, last_day=None, days=[])

    sports = session.scalars(
        select(DailyLoad.sport).where(DailyLoad.athlete_id == athlete.id).distinct()
    ).all()
    rows = session.scalars(
        select(DailyLoad)
        .where(DailyLoad.athlete_id == athlete.id, DailyLoad.sport == sport)
        .order_by(DailyLoad.local_date)
    ).all()
    # Over the whole series, so the first days of a period find the week before them.
    ramps = ramp({row.local_date: row.fitness for row in rows})
    return LoadSeries(
        sport=sport,
        # The same order as the series are built in: all sports first, then by name.
        sports=sorted(sports, key=lambda name: (name != ALL_SPORTS, name)),
        first_day=rows[0].local_date if rows else None,
        last_day=rows[-1].local_date if rows else None,
        days=[
            LoadDay(
                day=row.local_date,
                load=row.load,
                fitness=row.fitness,
                fatigue=row.fatigue,
                form=row.form,
                ramp=ramps[row.local_date],
            )
            for row in rows
            if (start is None or row.local_date >= start) and (end is None or row.local_date <= end)
        ],
    )


class CurvePoint(BaseModel):
    seconds: int
    watts: float
    # The day of the ride that held it.
    day: date


class WindowCurve(BaseModel):
    """The athlete's best power at each duration over one period (spec 8.2)."""

    window: Literal["last_90_days", "previous_90_days", "all_time"]
    # The period's first and last day; neither for all of the history.
    first_day: date | None
    last_day: date | None
    # How many rides with a curve the period holds.
    rides: int
    # Shortest duration first, up to the longest any ride of the period reaches.
    points: list[CurvePoint]


class FittedCurvePoint(BaseModel):
    seconds: int
    # Whole watts, a half going up.
    watts: int


class CriticalPowerFit(BaseModel):
    """The fit of the best efforts from 3 to 15 minutes. Every number is `app.athlete.ftp`'s."""

    # Critical power in whole watts, a half going up.
    watts: int
    # The work above it, in whole joules, a half going up.
    w_prime_joules: int
    # The efforts fitted, shortest first.
    efforts: list[CurvePoint]
    # What the fit gives from the shortest of them to the longest.
    fitted: list[FittedCurvePoint]


class CriticalPowerReading(BaseModel):
    """Critical power read from the efforts the FTP's proposal reads (spec 8.2). A reading of
    best efforts: no threshold, and no plan reads it."""

    # The period read: the last 90 days, both days included.
    first_day: date
    last_day: date
    # Null when the efforts are too few or too close together; `no_fit` then says so, and is
    # null otherwise.
    fit: CriticalPowerFit | None
    no_fit: Sentence | None


class PowerCurve(BaseModel):
    # The day the periods end on: today on the athlete's calendar. Null before the first sync.
    today: date | None
    # The last 90 days, the 90 before them, and all of the history, in that order.
    curves: list[WindowCurve]
    # Over the last 90 days. Left out before the first sync, when there is no period to read.
    critical_power: CriticalPowerReading | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


@router.get("/power-curve")
def get_power_curve(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> PowerCurve:
    """The best power held for each length of time, from the rides with trainer power.

    The best of the stored curves of the rides that count, over three periods.
    It is worked out here because the periods end today: a best effort leaves
    the last 90 days as the days pass, whether or not anything was synced.

    With the critical power of the last 90 days, from the efforts and the fit
    `GET /athlete/threshold-proposals` rests on.
    """
    if athlete is None:
        return PowerCurve(today=None, curves=[])

    today = request.app.state.clock().astimezone(ZoneInfo(athlete.timezone)).date()
    rides = [
        RideCurve(day=day, best=dict(zip(durations, best_values, strict=True)))
        for day, durations, best_values in session.execute(
            select(Activity.local_date, ActivityCurve.durations, ActivityCurve.best_values)
            .join(ActivityCurve, ActivityCurve.activity_id == Activity.id)
            .where(
                Activity.athlete_id == athlete.id,
                Activity.counts,
                ActivityCurve.kind == POWER_CURVE,
            )
        )
    ]
    curves = []
    for window in windows(today):
        held = [ride for ride in rides if window.holds(ride.day)]
        curves.append(
            WindowCurve(
                window=window.name,
                first_day=window.first_day,
                last_day=window.last_day,
                rides=len(held),
                points=[
                    CurvePoint(seconds=effort.seconds, watts=effort.watts, day=effort.day)
                    for effort in best_efforts(held)
                ],
            )
        )
    return PowerCurve(
        today=today, curves=curves, critical_power=_critical_power(session, athlete, today)
    )


def _critical_power(session: Session, athlete: Athlete, today: date) -> CriticalPowerReading:
    evidence = ftp.evidence(session, athlete.id, today)
    found = ftp.critical_power_of(evidence.efforts)
    return CriticalPowerReading(
        first_day=evidence.first_day,
        last_day=evidence.last_day,
        fit=None
        if found is None
        else CriticalPowerFit(
            watts=found.watts,
            w_prime_joules=found.w_prime_joules,
            efforts=[
                CurvePoint(seconds=one.seconds, watts=one.watts, day=one.day)
                for one in found.efforts
            ],
            fitted=[
                FittedCurvePoint(seconds=one.seconds, watts=one.watts)
                for one in ftp.fitted_curve(found)
            ],
        ),
        no_fit=ftp.NO_CRITICAL_POWER if found is None else None,
    )


class Agreement(BaseModel):
    """How many of the things compared are within tolerance, and whether that is enough."""

    compared: int
    agreeing: int
    met: bool


class LoadSources(BaseModel):
    """Of the activities behind the daily series, how many bring a load of ours.

    The others bring Intervals.icu's own: those with no load of ours, a ride's
    of older formulas, and a run's or a swim's not on the athlete's own
    threshold (spec 8.9).
    """

    ours: int
    total: int


class DayCheck(BaseModel):
    day: date
    # The first days of both series say little: shown, not counted.
    in_warm_up: bool
    # Ours are those of a series built with each ride's load worked out with
    # the FTP Intervals.icu used, not the stored series the other screens show.
    fitness: float
    intervals_fitness: float
    # Ours minus theirs.
    fitness_difference: float
    fitness_agrees: bool
    fatigue: float
    intervals_fatigue: float
    fatigue_difference: float
    fatigue_agrees: bool


class DailyCheck(BaseModel):
    """Fitness and fatigue of all sports together against Intervals.icu's daily values.

    Ours come from a series built when the check is read, with each ride's
    load worked out with the FTP Intervals.icu used, and the heart-rate load
    of an outdoor ride or another sport with the heart rates it recorded, so
    that the formulas are what is tested. It is not the stored series the other screens show, which
    uses the athlete's own FTP where one holds.
    """

    # How far apart a day's two values may be, and how many days are left out first.
    tolerance: float
    warm_up_days: int
    fitness: Agreement
    fatigue: Agreement
    # Every day Intervals.icu gave values for, oldest first.
    days: list[DayCheck]


class Count(BaseModel):
    """How many of the things compared are within tolerance, where the spec asks for no share."""

    compared: int
    agreeing: int


class RideCheck(BaseModel):
    day: date
    name: str | None
    # The activity's id at Intervals.icu, to find the ride there.
    intervals_id: str
    normalized_watts: float
    intervals_normalized_watts: int
    # Ours, rounded to whole watts as theirs is, minus theirs: what is judged.
    normalized_watts_difference: int
    normalized_watts_agrees: bool
    # Our formula's load worked out with the FTP Intervals.icu used, not the
    # stored load, which may use the athlete's own FTP.
    load: float
    intervals_load: int
    load_difference: float
    load_agrees: bool


class RidesCheck(BaseModel):
    """Normalized power and load of the rides with trainer power against Intervals.icu's."""

    # Normalized power agrees within this many watts, once ours is rounded to whole watts.
    normalized_power_tolerance_watts: int
    # Load agrees within this share of Intervals.icu's or this many points, whichever is more.
    load_tolerance_share: float
    load_tolerance_points: float
    # The share of rides that has to agree on load.
    load_required_share: float
    # Reported only: spec 8.8 has no row for it.
    normalized_power: Count
    load: Agreement
    # Of the rides compared, how many have a stored load worked out with
    # another FTP than Intervals.icu's. Reported only: it measures how far the
    # two FTPs part, which the comparison above leaves out.
    rides_on_another_ftp: int
    # Every ride compared, newest first.
    rides: list[RideCheck]


class PacedActivityCheck(BaseModel):
    day: date
    name: str | None
    # The activity's id at Intervals.icu, to find it there.
    intervals_id: str
    sport: PacedSport
    # Our formula's load worked out with the threshold pace Intervals.icu
    # recorded on the activity, not the stored load, which may use the
    # athlete's own.
    load: float
    intervals_pace_load: float
    # Ours minus theirs.
    load_difference: float
    load_agrees: bool


class RunsAndSwimsCheck(BaseModel):
    """The load of runs and swims against Intervals.icu's pace load.

    Reported only: spec 8.8 asks for no share of them, so there is no `met`.
    """

    # Load agrees within this share of Intervals.icu's or this many points,
    # whichever is more: the rides' rule.
    load_tolerance_share: float
    load_tolerance_points: float
    runs: Count
    swims: Count
    # Of the runs and swims compared, how many have a stored load worked out
    # with another threshold than Intervals.icu's. Reported only: it measures
    # how far the two thresholds part, which the comparison above leaves out.
    on_another_threshold: int
    # Every run and swim compared, newest first.
    activities: list[PacedActivityCheck]


class GradeAdjustedRunCheck(BaseModel):
    day: date
    name: str | None
    # The activity's id at Intervals.icu, to find it there.
    intervals_id: str
    # Our grade factor of the current formulas (spec 8.3).
    grade_factor: float
    # Ours: the run's pace over its grade factor, in seconds per kilometre.
    grade_adjusted_pace: float
    # Intervals.icu's `gap` read as metres per second, as a pace in seconds per
    # kilometre; this and the next two null on a run that carries no `gap`.
    intervals_grade_adjusted_pace: float | None
    # Ours minus theirs, in seconds per kilometre.
    pace_difference: float | None
    pace_agrees: bool | None
    # Intervals.icu's load from pace; this and the four after it null on a run that
    # carries no load from pace and threshold pace of Intervals.icu's.
    intervals_pace_load: float | None
    # Our formula's load with Intervals.icu's threshold pace, on the recorded
    # distance and on the distance times our grade factor, and whether each agrees
    # with Intervals.icu's load from pace (the rides' rule).
    load_on_recorded_distance: float | None
    load_on_recorded_distance_agrees: bool | None
    load_on_graded_distance: float | None
    load_on_graded_distance_agrees: bool | None


class GradeAdjustedPaceCheck(BaseModel):
    """Our grade-adjusted pace of each run against Intervals.icu's (spec 8.3, 8.8).

    Reported only: spec 8.8 asks for no share of them, so there is no `met`. The runs
    compared count, are not indoors, hold a grade factor of the current formulas, and
    carry Intervals.icu's `gap` or its load from pace and threshold pace.
    """

    # Paces agree within this share of Intervals.icu's.
    pace_tolerance_share: float
    # Loads agree within this share of Intervals.icu's or this many points,
    # whichever is more: the rides' rule.
    load_tolerance_share: float
    load_tolerance_points: float
    paces: Count
    loads_on_recorded_distance: Count
    loads_on_graded_distance: Count
    # Every run compared, newest first.
    runs: list[GradeAdjustedRunCheck]


class HeartRateActivityCheck(BaseModel):
    day: date
    name: str | None
    # The activity's id at Intervals.icu, to find it there.
    intervals_id: str
    # ride_with_power, outdoor_ride, run, swim or other.
    group: HeartRateGroup
    # Our formula's heart-rate load worked out with the LTHR, maximum and
    # resting heart rate Intervals.icu recorded on the activity and the
    # athlete's weighting, not the stored load, which may use the athlete's
    # own heart rates, or be a load from power or pace.
    load: float
    intervals_hr_load: float
    # Ours minus theirs.
    load_difference: float
    load_agrees: bool


class HeartRateCheck(BaseModel):
    """The heart-rate load of every activity that has one of Intervals.icu's, against it.

    Reported only: spec 8.8 asks for no share of them, so there is no `met`.
    """

    # Whether the athlete chose a weighting of the heart-rate load. Without
    # one nothing is compared: the counts are none and the list is empty.
    # Which weighting it is, is in the profile, not here.
    weighting_set: bool
    # Load agrees within this share of Intervals.icu's or this many points,
    # whichever is more: the rides' rule.
    load_tolerance_share: float
    load_tolerance_points: float
    rides_with_power: Count
    outdoor_rides: Count
    runs: Count
    swims: Count
    others: Count
    # Of the activities compared, how many have a stored heart-rate load
    # worked out with the athlete's own LTHR or maximum heart rate where it
    # is not Intervals.icu's. Reported only: it measures how far the two part,
    # which the comparison above leaves out.
    on_other_heart_rates: int
    # Every activity compared, newest first.
    activities: list[HeartRateActivityCheck]


class DataCheck(BaseModel):
    """Our numbers next to Intervals.icu's (spec 8.8)."""

    # The version of the formulas the numbers come from.
    model_version: int
    load_sources: LoadSources
    daily: DailyCheck
    rides: RidesCheck
    runs_and_swims: RunsAndSwimsCheck
    grade_adjusted_pace: GradeAdjustedPaceCheck
    heart_rate: HeartRateCheck


@router.get("/data-check")
def get_data_check(
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> DataCheck:
    """Our numbers next to Intervals.icu's: fitness and fatigue by day, power and load by ride.

    And the load of each run and swim, the grade-adjusted pace of each run outdoors,
    and the heart-rate load of each activity that has one of Intervals.icu's,
    reported against nothing.

    Everything here is compared from what is stored. The power curve needs
    Intervals.icu itself and has a route of its own.
    """
    athlete_id = athlete.id if athlete is not None else None
    days = day_comparisons(session, athlete_id)
    fitness, fatigue = count_agreeing_days(days)
    ours, total = count_load_sources(session, athlete_id)
    rides = ride_comparisons(session, athlete_id)
    normalized_power, load = count_agreeing_rides(rides)
    paced = paced_comparisons(session, athlete_id)
    paced_counted = count_agreeing_paced(paced)
    graded = grade_adjusted_comparisons(session, athlete_id)
    graded_paces, graded_on_recorded, graded_on_graded = count_grade_adjusted(graded)
    by_heart_rate = heart_rate_comparisons(session, athlete_id)
    heart_rate_counted = count_agreeing_heart_rate(by_heart_rate)
    return DataCheck(
        model_version=MODEL_VERSION,
        load_sources=LoadSources(ours=ours, total=total),
        daily=DailyCheck(
            tolerance=DAILY_POINTS,
            warm_up_days=WARM_UP_DAYS,
            fitness=_every_day(fitness),
            fatigue=_every_day(fatigue),
            days=[
                DayCheck(
                    day=day.day,
                    in_warm_up=day.in_warm_up,
                    fitness=day.fitness,
                    intervals_fitness=day.intervals_fitness,
                    fitness_difference=day.fitness_difference,
                    fitness_agrees=day.fitness_agrees,
                    fatigue=day.fatigue,
                    intervals_fatigue=day.intervals_fatigue,
                    fatigue_difference=day.fatigue_difference,
                    fatigue_agrees=day.fatigue_agrees,
                )
                for day in days
            ],
        ),
        rides=RidesCheck(
            normalized_power_tolerance_watts=NORMALIZED_POWER_WATTS,
            load_tolerance_share=LOAD_SHARE,
            load_tolerance_points=LOAD_POINTS,
            load_required_share=LOAD_RIDES_REQUIRED,
            normalized_power=Count(
                compared=normalized_power.compared, agreeing=normalized_power.agreeing
            ),
            load=Agreement(
                compared=load.compared, agreeing=load.agreeing, met=enough_rides_agree(load)
            ),
            rides_on_another_ftp=count_rides_on_another_ftp(rides),
            rides=[
                RideCheck(
                    day=ride.day,
                    name=ride.name,
                    intervals_id=ride.intervals_id,
                    normalized_watts=ride.normalized_watts,
                    intervals_normalized_watts=ride.intervals_normalized_watts,
                    normalized_watts_difference=ride.normalized_watts_difference,
                    normalized_watts_agrees=ride.normalized_watts_agrees,
                    load=ride.load,
                    intervals_load=ride.intervals_load,
                    load_difference=ride.load_difference,
                    load_agrees=ride.load_agrees,
                )
                for ride in rides
            ],
        ),
        runs_and_swims=RunsAndSwimsCheck(
            load_tolerance_share=LOAD_SHARE,
            load_tolerance_points=LOAD_POINTS,
            runs=_count(paced_counted["run"]),
            swims=_count(paced_counted["swim"]),
            on_another_threshold=count_paced_on_another_threshold(paced),
            activities=[
                PacedActivityCheck(
                    day=one.day,
                    name=one.name,
                    intervals_id=one.intervals_id,
                    sport=one.sport,
                    load=one.load,
                    intervals_pace_load=one.intervals_pace_load,
                    load_difference=one.load_difference,
                    load_agrees=one.load_agrees,
                )
                for one in paced
            ],
        ),
        grade_adjusted_pace=GradeAdjustedPaceCheck(
            pace_tolerance_share=PACE_SHARE,
            load_tolerance_share=LOAD_SHARE,
            load_tolerance_points=LOAD_POINTS,
            paces=_count(graded_paces),
            loads_on_recorded_distance=_count(graded_on_recorded),
            loads_on_graded_distance=_count(graded_on_graded),
            runs=[
                GradeAdjustedRunCheck(
                    day=one.day,
                    name=one.name,
                    intervals_id=one.intervals_id,
                    grade_factor=one.grade_factor,
                    grade_adjusted_pace=one.grade_adjusted_pace,
                    intervals_grade_adjusted_pace=one.intervals_grade_adjusted_pace,
                    pace_difference=one.pace_difference,
                    pace_agrees=one.pace_agrees,
                    intervals_pace_load=one.intervals_pace_load,
                    load_on_recorded_distance=one.load_on_recorded_distance,
                    load_on_recorded_distance_agrees=one.load_on_recorded_distance_agrees,
                    load_on_graded_distance=one.load_on_graded_distance,
                    load_on_graded_distance_agrees=one.load_on_graded_distance_agrees,
                )
                for one in graded
            ],
        ),
        heart_rate=HeartRateCheck(
            weighting_set=hr_weighting_set(session, athlete_id),
            load_tolerance_share=LOAD_SHARE,
            load_tolerance_points=LOAD_POINTS,
            rides_with_power=_count(heart_rate_counted["ride_with_power"]),
            outdoor_rides=_count(heart_rate_counted["outdoor_ride"]),
            runs=_count(heart_rate_counted["run"]),
            swims=_count(heart_rate_counted["swim"]),
            others=_count(heart_rate_counted["other"]),
            on_other_heart_rates=count_on_other_heart_rates(by_heart_rate),
            activities=[
                HeartRateActivityCheck(
                    day=one.day,
                    name=one.name,
                    intervals_id=one.intervals_id,
                    group=one.group,
                    load=one.load,
                    intervals_hr_load=one.intervals_hr_load,
                    load_difference=one.load_difference,
                    load_agrees=one.load_agrees,
                )
                for one in by_heart_rate
            ],
        ),
    )


def _count(counted: Counted) -> Count:
    return Count(compared=counted.compared, agreeing=counted.agreeing)


def _every_day(counted: Counted) -> Agreement:
    return Agreement(
        compared=counted.compared, agreeing=counted.agreeing, met=every_day_agrees(counted)
    )


class CurveDuration(BaseModel):
    """One checked duration: each side's best over all the rides, and how the rides agree."""

    seconds: int
    # Null where no ride has a value on both sides.
    ours: float | None
    intervals: int | None
    # Ours minus theirs.
    difference: float | None
    agrees: bool | None
    # Rides with a value on both sides at this duration, and how many are within tolerance.
    rides_compared: int
    rides_agreeing: int


class RideCurveValue(BaseModel):
    seconds: int
    ours: float
    intervals: int
    difference: float
    agrees: bool


class RideCurveCheck(BaseModel):
    day: date
    name: str | None
    intervals_id: str
    # The ride's value at every checked duration both sides have, not only those outside.
    values: list[RideCurveValue]


class PowerCurveCheck(BaseModel):
    """Our power curve next to Intervals.icu's, at the durations spec 8.8 names."""

    # A value agrees within this share of Intervals.icu's.
    tolerance_share: float
    # The row of spec 8.8: each side's best over all rides agrees at every duration.
    met: bool
    durations: list[CurveDuration]
    # Rides with a value outside the tolerance at some duration, newest first.
    rides_outside: list[RideCurveCheck]
    # Rides with flagged power, newest first (spec 7.4). In our curve a spike
    # counts as no power and Intervals.icu keeps it, so the two differ on
    # purpose: such a ride is shown here and counted nowhere above.
    rides_set_aside: list[RideCurveCheck]


@router.get("/data-check/power-curve", responses=CANNOT_ASK)
def get_power_curve_check(request: Request) -> PowerCurveCheck:
    """Our power curve next to Intervals.icu's, which has to be asked for its own.

    The one part of the data check that is not compared from stored data: what
    Intervals.icu stores of a ride holds no curve. So this makes one read-only
    call to it, and can fail where the rest of the check cannot. With no ride
    to compare, Intervals.icu is not asked.
    """
    engine: Engine = request.app.state.engine
    work = work_of_the_session(request)
    athlete_id = work.athlete_id
    # No database connection is held while Intervals.icu is asked.
    with Session(engine) as session:
        athlete = session.get(Athlete, athlete_id) if athlete_id is not None else None
        compared = [] if athlete is None else ride_comparisons(session, athlete.id)
    if athlete is None or not compared:
        return _curve_check([])

    today = request.app.state.clock().astimezone(ZoneInfo(athlete.timezone)).date()
    with intervals_client(request, work.key) as client:
        theirs = client.list_activity_power_curves(
            # Stored by the first sync; asked for only if it somehow is not there.
            athlete.intervals_athlete_id or client.get_athlete().id,
            oldest=min(ride.day for ride in compared),
            newest=today,
            secs=list(CHECK_DURATIONS),
        )
    with Session(engine) as session:
        return _curve_check(ride_curves(session, athlete.id, theirs))


def _curve_check(rides: list[RideCurves]) -> PowerCurveCheck:
    by_ride = count_agreeing_curves(rides)
    best = best_of_each_side(rides)
    return PowerCurveCheck(
        tolerance_share=CURVE_SHARE,
        met=curve_is_met(best),
        durations=[
            CurveDuration(
                seconds=seconds,
                ours=value.ours if value else None,
                intervals=value.theirs if value else None,
                difference=value.difference if value else None,
                agrees=value.agrees if value else None,
                rides_compared=by_ride[seconds].compared,
                rides_agreeing=by_ride[seconds].agreeing,
            )
            for seconds, value in best.items()
        ],
        rides_outside=[
            _ride_curve(ride)
            for ride in not_set_aside(rides)
            if not all(value.agrees for value in ride.values)
        ],
        rides_set_aside=[_ride_curve(ride) for ride in rides if ride.set_aside],
    )


def _ride_curve(ride: RideCurves) -> RideCurveCheck:
    return RideCurveCheck(
        day=ride.day,
        name=ride.name,
        intervals_id=ride.intervals_id,
        values=[
            RideCurveValue(
                seconds=value.seconds,
                ours=value.ours,
                intervals=value.theirs,
                difference=value.difference,
                agrees=value.agrees,
            )
            for value in ride.values
        ],
    )
