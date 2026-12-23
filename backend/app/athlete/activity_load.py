"""Keep each activity's load of ours in step with its stored numbers (spec 8.5 and 8.9).

A load of ours follows from things already stored. A ride's from its
normalized power and moving time and the FTP of its day; a run's or a swim's
from its moving time and distance and the threshold pace of its day, a run's
distance times its grade factor where it holds one of the current formulas
(`app.athlete.load.load_distance`), the
run's threshold pace or the swim's CSS; a heart-rate load from the time at
each heart rate, the LTHR and maximum heart rate of its day, the resting heart
rate of its day's wellness record and the athlete's weighting. The threshold
is the athlete's own where one holds and the one Intervals.icu recorded on
the activity otherwise (`app.athlete.load`). So, like the daily series
(`app.athlete.daily`), it is not kept up piece by piece. Each time, the load
of every activity is worked out again and compared with what is stored, and
only the activities that differ are written. A new activity, a confirmed threshold, a corrected one,
a threshold changed at Intervals.icu, a day's resting heart rate and a new
weighting all reach the loads this way, with nothing to track.

Every activity is looked at, whether it counts or not: a copy set aside or a
deletion may count again later, and a year is a few hundred rows.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import astuple, dataclass
from datetime import date

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, load_only

from app.athlete import thresholds
from app.athlete.availability import Sport
from app.athlete.compute import MODEL_VERSION
from app.athlete.heart import hr_load
from app.athlete.load import (
    Source,
    heart_rate_sport,
    load_distance,
    load_ftp,
    load_heart_rates,
    load_pace,
)
from app.athlete.paced import run_load, swim_load
from app.athlete.power import load
from app.db.locks import wait_for_lock
from app.db.models import Activity, Athlete, WellnessDay
from app.ingestion.encoding import decode_hr_time

_LOCK_NAME = "athlete-activity-load"


@dataclass(frozen=True)
class Worked:
    """A load of ours and what it was worked out with, as the activity stores them.

    A ride's from power sets the FTP and whose; a run's or a swim's from pace
    the threshold pace and whose; a heart-rate load the LTHR, maximum and
    resting heart rate and whose the first two are. Without a load, none is
    set. The fields are in the order of `_COLUMNS`.
    """

    load: float | None = None
    ftp: int | None = None
    ftp_source: Source | None = None
    pace: float | None = None
    pace_source: Source | None = None
    lthr: float | None = None
    max_hr: float | None = None
    rest_hr: float | None = None
    hr_source: Source | None = None

    @property
    def source(self) -> Source | None:
        """Whose threshold the load was worked out with; None without a load."""
        return self.ftp_source or self.pace_source or self.hr_source


_NONE = Worked()

# The columns a load of ours is stored in, in the order of `Worked`'s fields.
_COLUMNS = (
    "load",
    "load_ftp",
    "load_ftp_source",
    "load_pace",
    "load_pace_source",
    "load_lthr",
    "load_max_hr",
    "load_rest_hr",
    "load_hr_source",
)


@dataclass(frozen=True)
class _Held:
    """What a load of ours reads besides the activity, for one athlete.

    The athlete's values in the order each was confirmed, the resting heart
    rate of each day the wellness records hold one, and the weighting of the
    heart-rate load, or none.
    """

    ftp: Sequence[thresholds.Confirmed]
    threshold_pace: Sequence[thresholds.Confirmed]
    css: Sequence[thresholds.Confirmed]
    lthr: Mapping[Sport, Sequence[thresholds.Confirmed]]
    max_hr: Mapping[Sport, Sequence[thresholds.Confirmed]]
    rest: Mapping[date, int]
    weighting: float | None


def rebuild_activity_loads(engine: Engine, athlete_id: uuid.UUID | None) -> int:
    """Make the stored load of every activity of one athlete what its numbers give.

    Answers how many were written. None, before the first sync made an athlete, has none.
    """
    if athlete_id is None:
        return 0
    with Session(engine) as session, session.begin():
        # This waits for the athlete's rebuild that is running, where the daily series
        # skips. That one may have read the thresholds before one was
        # confirmed, and a rebuild that skipped would leave that value out
        # until something else ran one. So the thresholds are read once the
        # lock is held, never before.
        wait_for_lock(session, _LOCK_NAME, athlete_id)
        return _rebuild(session, session.get_one(Athlete, athlete_id))


def wait_for_the_loads(session: Session, athlete_id: uuid.UUID) -> None:
    """Wait for the athlete's rebuild of the loads that is running, and hold the next one back.

    Until the session's transaction ends. Whatever removes an activity does this first: gone
    between its reading and its writing, the rebuild would fail.
    """
    wait_for_lock(session, _LOCK_NAME, athlete_id)


def _held(session: Session, athlete: Athlete) -> _Held:
    by_sport = {
        sport: thresholds.confirmed(session, athlete.id, sport) for sport in thresholds.KINDS
    }
    rest = {
        day: value
        for day, value in session.execute(
            select(WellnessDay.local_date, WellnessDay.resting_hr).where(
                WellnessDay.athlete_id == athlete.id, WellnessDay.resting_hr.is_not(None)
            )
        )
        if value is not None
    }
    return _Held(
        ftp=by_sport[thresholds.BIKE]["ftp"],
        threshold_pace=by_sport["run"]["threshold_pace"],
        css=by_sport["swim"]["css"],
        lthr={sport: held["lthr"] for sport, held in by_sport.items()},
        max_hr={sport: held["max_hr"] for sport, held in by_sport.items()},
        rest=rest,
        weighting=athlete.hr_weighting,
    )


def _rebuild(session: Session, athlete: Athlete) -> int:
    """Write the activities of one athlete whose load differs. How many were written."""
    held = _held(session, athlete)
    activities = session.scalars(
        select(Activity)
        .where(Activity.athlete_id == athlete.id)
        .options(
            load_only(
                Activity.sport,
                Activity.local_date,
                Activity.moving_seconds,
                Activity.distance_m,
                Activity.indoor,
                Activity.grade_factor,
                Activity.measured_power,
                Activity.normalized_watts,
                Activity.intervals_ftp,
                Activity.intervals_threshold_pace,
                Activity.intervals_lthr,
                Activity.intervals_max_hr,
                Activity.hr_time,
                Activity.model_version,
                *(getattr(Activity, column) for column in _COLUMNS),
            )
        )
    )
    written = 0
    for activity in activities:
        wanted = _worked_out(held, activity)
        stored = tuple(getattr(activity, column) for column in _COLUMNS)
        # Compared exactly: the same stored numbers give the same load to the
        # last bit, so an activity whose numbers did not change is never
        # written.
        values = astuple(wanted)
        if stored != values:
            for column, value in zip(_COLUMNS, values, strict=True):
                setattr(activity, column, value)
            written += 1
    return written


def a_ride_with_power(
    sport: str, measured_power: bool | None, normalized_watts: float | None
) -> bool:
    """A ride whose load of ours is from power or none (decision D3).

    A ride with measured power, or with a normalized power of ours. Any other
    ride, an outdoor ride, has a heart-rate load instead. Whatever groups
    activities by the load they can have asks this.
    """
    return sport == "bike" and (measured_power is True or normalized_watts is not None)


def _worked_out(held: _Held, activity: Activity) -> Worked:
    """An activity's load of ours and what it was worked out with; or none of them.

    A ride with measured power has its load from power or none (decision D3).
    Any other activity takes, of a load from pace (a run and a swim) and a
    heart-rate load, in that order, the first worked out with the athlete's
    own thresholds: that one counts. When neither is, the first that can be
    worked out with Intervals.icu's, which is stored and not counted.
    """
    if a_ride_with_power(activity.sport, activity.measured_power, activity.normalized_watts):
        return _ride(held.ftp, activity)
    candidates = (_paced(held, activity), _heart(held, activity))
    for worked in candidates:
        if worked.source == "ours":
            return worked
    for worked in candidates:
        if worked.load is not None:
            return worked
    return _NONE


def _ride(confirmed: Sequence[thresholds.Confirmed], activity: Activity) -> Worked:
    """Without normalized power, an FTP from either side, or a moving time, no load of ours."""
    if activity.normalized_watts is None:
        return _NONE
    ftp = load_ftp(confirmed, activity.local_date, intervals=activity.intervals_ftp)
    if ftp is None:
        return _NONE
    found = load(activity.moving_seconds, activity.normalized_watts, ftp.ftp)
    if found is None:
        return _NONE
    return Worked(load=found, ftp=ftp.ftp, ftp_source=ftp.source)


def _paced(held: _Held, activity: Activity) -> Worked:
    """Without a moving time, a distance or a threshold pace from either side, no load of ours."""
    if activity.sport not in ("run", "swim"):
        return _NONE
    run = activity.sport == "run"
    pace = load_pace(
        activity.sport,
        held.threshold_pace if run else held.css,
        activity.local_date,
        intervals=activity.intervals_threshold_pace,
    )
    if pace is None:
        return _NONE
    formula = run_load if run else swim_load
    distance = load_distance(
        activity.sport,
        activity.distance_m,
        indoor=activity.indoor,
        grade_factor=activity.grade_factor,
        model_version=activity.model_version,
    )
    found = formula(activity.moving_seconds, distance, pace.pace)
    if found is None:
        return _NONE
    return Worked(load=found, pace=pace.pace, pace_source=pace.source)


def _heart(held: _Held, activity: Activity) -> Worked:
    """A heart-rate load, from the time at each heart rate of the current formulas.

    None without that time, a weighting, a resting heart rate of the day, or
    an LTHR and a maximum heart rate from either side that the formula takes.
    """
    if activity.hr_time is None or activity.model_version != MODEL_VERSION:
        return _NONE
    if held.weighting is None:
        return _NONE
    sport = heart_rate_sport(activity.sport)
    rates = load_heart_rates(
        held.lthr[sport],
        held.max_hr[sport],
        activity.local_date,
        intervals_lthr=activity.intervals_lthr,
        intervals_max_hr=activity.intervals_max_hr,
        rest=held.rest.get(activity.local_date),
    )
    if rates is None:
        return _NONE
    found = hr_load(
        decode_hr_time(activity.hr_time),
        lthr=rates.lthr,
        max_hr=rates.max_hr,
        rest=rates.rest,
        k=held.weighting,
    )
    if found is None:
        return _NONE
    return Worked(
        load=found,
        lthr=rates.lthr,
        max_hr=rates.max_hr,
        rest_hr=rates.rest,
        hr_source=rates.source,
    )
