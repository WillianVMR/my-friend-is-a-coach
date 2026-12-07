"""Keep each activity's load of ours in step with its stored numbers (spec 8.5 and 8.9).

A load of ours follows from things already stored. A ride's from its
normalized power and moving time and the FTP of its day; a run's or a swim's
from its moving time and distance and the threshold pace of its day, the
run's threshold pace or the swim's CSS. The threshold is the athlete's own
where one holds and the one Intervals.icu recorded on the activity otherwise
(`app.athlete.load`). So, like the daily series (`app.athlete.daily`), it is
not kept up piece by piece. Each time, the load of every activity is worked
out again and compared with what is stored, and only the activities that
differ are written. A new activity, a confirmed threshold, a corrected one and
a threshold changed at Intervals.icu all reach the loads this way, with
nothing to track.

Every activity is looked at, whether it counts or not: a copy set aside or a
deletion may count again later, and a year is a few hundred rows.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, load_only

from app.athlete import thresholds
from app.athlete.load import Source, load_ftp, load_pace
from app.athlete.paced import run_load, swim_load
from app.athlete.power import load
from app.db.models import Activity, Athlete

_LOCK_NAME = "athlete-activity-load"

# A load of ours, the FTP it was worked out with and whose, and the threshold
# pace it was worked out with and whose. A ride's sets the first three, a
# run's or a swim's the load and the last two; without a load, none is set.
Worked = tuple[float | None, int | None, Source | None, float | None, Source | None]

_NONE: Worked = (None, None, None, None, None)


@dataclass(frozen=True)
class _Thresholds:
    """The athlete's values a load of ours reads, each in the order it was confirmed."""

    ftp: Sequence[thresholds.Confirmed]
    threshold_pace: Sequence[thresholds.Confirmed]
    css: Sequence[thresholds.Confirmed]


def rebuild_activity_loads(engine: Engine) -> int:
    """Make the stored load of every activity what its numbers give. How many were written."""
    written = 0
    with Session(engine) as session, session.begin():
        # This waits for a rebuild that is running, where the daily series
        # skips. That one may have read the thresholds before one was
        # confirmed, and a rebuild that skipped would leave that value out
        # until something else ran one. So the thresholds are read once the
        # lock is held, never before.
        session.execute(text("select pg_advisory_xact_lock(hashtext(:name))"), {"name": _LOCK_NAME})
        for athlete in session.scalars(select(Athlete)):
            written += _rebuild(session, athlete)
    return written


def _rebuild(session: Session, athlete: Athlete) -> int:
    """Write the activities of one athlete whose load differs. How many were written."""
    held = _Thresholds(
        ftp=thresholds.confirmed(session, athlete.id, thresholds.BIKE)["ftp"],
        threshold_pace=thresholds.confirmed(session, athlete.id, "run")["threshold_pace"],
        css=thresholds.confirmed(session, athlete.id, "swim")["css"],
    )
    activities = session.scalars(
        select(Activity)
        .where(Activity.athlete_id == athlete.id)
        .options(
            load_only(
                Activity.sport,
                Activity.local_date,
                Activity.moving_seconds,
                Activity.distance_m,
                Activity.normalized_watts,
                Activity.intervals_ftp,
                Activity.intervals_threshold_pace,
                Activity.load,
                Activity.load_ftp,
                Activity.load_ftp_source,
                Activity.load_pace,
                Activity.load_pace_source,
            )
        )
    )
    written = 0
    for activity in activities:
        wanted = _worked_out(held, activity)
        stored = (
            activity.load,
            activity.load_ftp,
            activity.load_ftp_source,
            activity.load_pace,
            activity.load_pace_source,
        )
        # Compared exactly: the same stored numbers give the same load to the
        # last bit, so an activity whose threshold did not change is never
        # written.
        if stored != wanted:
            (
                activity.load,
                activity.load_ftp,
                activity.load_ftp_source,
                activity.load_pace,
                activity.load_pace_source,
            ) = wanted
            written += 1
    return written


def _worked_out(held: _Thresholds, activity: Activity) -> Worked:
    """An activity's load of ours and the threshold behind it, and whose; or none of them."""
    if activity.sport in ("run", "swim"):
        return _paced(held, activity)
    return _ride(held.ftp, activity)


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
    return found, ftp.ftp, ftp.source, None, None


def _paced(held: _Thresholds, activity: Activity) -> Worked:
    """Without a moving time, a distance or a threshold pace from either side, no load of ours."""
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
    found = formula(activity.moving_seconds, activity.distance_m, pace.pace)
    if found is None:
        return _NONE
    return found, None, None, pace.pace, pace.source
