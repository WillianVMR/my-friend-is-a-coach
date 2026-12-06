"""Keep each activity's load of ours in step with its stored numbers (spec 8.5 and 8.9).

A load of ours follows from three things already stored: the ride's
normalized power and moving time, and the FTP of the ride's day, which is the
athlete's own where one holds and Intervals.icu's otherwise
(`app.athlete.load`). So, like the daily series (`app.athlete.daily`), it is
not kept up piece by piece. Each time, the load of every activity is worked
out again and compared with what is stored, and only the activities that
differ are written. A new ride, a confirmed FTP, a corrected one and an FTP
changed at Intervals.icu all reach the loads this way, with nothing to track.

Every activity is looked at, whether it counts or not: a copy set aside or a
deletion may count again later, and a year is a few hundred rows.
"""

from collections.abc import Iterable

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, load_only

from app.athlete import thresholds
from app.athlete.load import Source, load_ftp
from app.athlete.power import load
from app.db.models import Activity, Athlete

_LOCK_NAME = "athlete-activity-load"

# A load of ours, the FTP it was worked out with and whose: all three, or none.
Worked = tuple[float | None, int | None, Source | None]

_NONE: Worked = (None, None, None)


def rebuild_activity_loads(engine: Engine) -> int:
    """Make the stored load of every activity what its numbers give. How many were written."""
    written = 0
    with Session(engine) as session, session.begin():
        # This waits for a rebuild that is running, where the daily series
        # skips. That one may have read the thresholds before an FTP was
        # confirmed, and a rebuild that skipped would leave that FTP out until
        # something else ran one. So the thresholds are read once the lock is
        # held, never before.
        session.execute(text("select pg_advisory_xact_lock(hashtext(:name))"), {"name": _LOCK_NAME})
        for athlete in session.scalars(select(Athlete)):
            written += _rebuild(session, athlete)
    return written


def _rebuild(session: Session, athlete: Athlete) -> int:
    """Write the activities of one athlete whose load differs. How many were written."""
    confirmed = thresholds.confirmed(session, athlete.id, thresholds.BIKE)["ftp"]
    activities = session.scalars(
        select(Activity)
        .where(Activity.athlete_id == athlete.id)
        .options(
            load_only(
                Activity.local_date,
                Activity.moving_seconds,
                Activity.normalized_watts,
                Activity.intervals_ftp,
                Activity.load,
                Activity.load_ftp,
                Activity.load_ftp_source,
            )
        )
    )
    written = 0
    for activity in activities:
        wanted = _worked_out(confirmed, activity)
        # Compared exactly: the same stored numbers give the same load to the
        # last bit, so an activity whose FTP did not change is never written.
        if (activity.load, activity.load_ftp, activity.load_ftp_source) != wanted:
            activity.load, activity.load_ftp, activity.load_ftp_source = wanted
            written += 1
    return written


def _worked_out(confirmed: Iterable[thresholds.Confirmed], activity: Activity) -> Worked:
    """An activity's load of ours, the FTP it is worked out with and whose; or none of them.

    `confirmed` holds the athlete's FTPs in the order they were confirmed.
    Without normalized power, an FTP from either side, or a moving time, the
    activity has no load of ours.
    """
    if activity.normalized_watts is None:
        return _NONE
    ftp = load_ftp(confirmed, activity.local_date, intervals=activity.intervals_ftp)
    if ftp is None:
        return _NONE
    found = load(activity.moving_seconds, activity.normalized_watts, ftp.ftp)
    if found is None:
        return _NONE
    return found, ftp.ftp, ftp.source
