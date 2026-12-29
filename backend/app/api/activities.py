"""One completed activity: its detail, the athlete's word on its copies, and the removal of
one that is not Intervals.icu's (spec 4.1, 7.3, 7.7, 7.8, 16).

The detail reads only stored columns: never the payload, which is large and
holds more than a page shows. Every number is one the passes after a sync
stored (spec 8.9); nothing is worked out here. The planned session it carried
out, and whether it is unplanned, are the matching's, as `app.api.matched` gives
them (step 2 of stage 4). Its conditions are `app.athlete.conditions`'s, from the stored
columns, what the athlete said of them (`app.api.conditions`) and the check-in's reasons.

The athlete's choice about a recording and its copies is small on purpose: one
row says what the athlete said, and the same passes that follow a sync work out
what follows from it. Removing erases an activity the athlete uploaded
(`app.api.activity_files`), hides one that came from Garmin
(`app.ingestion.garmin_take`), and is never for one of Intervals.icu's.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import Engine, delete, select, update
from sqlalchemy.orm import Session

from app.api.intervals import athlete_id_of
from app.api.matched import ActivityPlanned, activity_planned
from app.api.sync import SYNC_RUNNING
from app.athlete import check_in, conditions
from app.athlete.activity_load import wait_for_the_loads
from app.athlete.compute import MODEL_VERSION, wait_for_the_numbers
from app.athlete.conditions import MarkedBy, TemperatureSource
from app.athlete.daily import rebuild_daily_load
from app.athlete.load import PACED, Source, load_brought, run_paces
from app.athlete.quality import KINDS, LEFT_OUT_OF, FlagKind
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, ActivityFlag, Athlete, DedupChoice
from app.db.session import get_session
from app.ingestion.dedup import mark_duplicates, say
from app.ingestion.origin import FILE, INTERVALS, Origin
from app.ingestion.sport import Sport
from app.ingestion.sync import hold_the_sync_lock

router = APIRouter(
    prefix="/api/v1/activities", tags=["activities"], dependencies=[Depends(require_session)]
)

# A fixed sentence: the frontend repeats it to the athlete.
NOT_FOUND = "No such activity. It may be gone from Intervals.icu"
FROM_INTERVALS = "This activity comes from Intervals.icu. Delete it there"


class ActivityCopy(BaseModel):
    """Another recording of the same workout (spec 7.3)."""

    id: uuid.UUID
    start_time: datetime
    type: str
    name: str | None
    device: str | None
    # Whether this is the recording that counts.
    counts: bool


class FlaggedStretch(BaseModel):
    """A stretch of the recording that a stream check does not trust (spec 7.4)."""

    kind: FlagKind
    # Where it starts and ends, in seconds from the start of the recording.
    start_seconds: float
    end_seconds: float
    # What of ours it is left out of. Empty for a stretch that is only marked:
    # nothing of ours reads heart rate or distance before stage 3.
    left_out_of: list[Literal["power_curve"]]


class ConditionMark(BaseModel):
    """Whether a session is marked, hot or at altitude, and what marked it."""

    marked: bool
    # hand: the athlete marked it. check_in: heat is a reason in its check-in. number: what is
    # shown reaches the number the athlete set in the profile. Null when it is not marked.
    by: MarkedBy | None
    # The athlete removed the mark while something else would put it there.
    removed: bool


class SaidConditions(BaseModel):
    """What the athlete said of the conditions, as stored; each null where nothing was said."""

    # True: marked. False: the mark removed.
    hot: bool | None
    at_altitude: bool | None
    temperature_c: int | None


class ActivityConditions(BaseModel):
    """The conditions of a workout: a record, which changes no number of the training."""

    # In whole degrees Celsius: what the athlete typed, else the weather record's, else the
    # device's, which reads its own warmth and not the air's. Both null without one.
    temperature_c: int | None
    temperature_source: TemperatureSource | None
    # The mean altitude in whole metres. Null without one, and for an activity indoors,
    # where it is a virtual course's.
    altitude_m: int | None
    # A copy set aside has neither mark, and nothing said: the recording that counts has them.
    hot: ConditionMark
    at_altitude: ConditionMark
    said: SaidConditions


class ActivityDetail(BaseModel):
    """One completed activity, as its own page shows it."""

    id: uuid.UUID
    # Where it came from: Intervals.icu, a file the athlete uploaded, or Garmin.
    origin: Origin
    # The activity's id at Intervals.icu, to find it there. Null for any other's.
    intervals_id: str | None
    # The athlete's time zone, to write the start in.
    timezone: str
    start_time: datetime
    # The day on the athlete's calendar, which is where the Calendar shows it.
    day: date
    sport: Sport
    # Intervals.icu's finer name: VirtualRide, OpenWaterSwim, WeightTraining, ...
    type: str
    name: str | None
    # Null where Intervals.icu does not say.
    indoor: bool | None
    device: str | None
    moving_seconds: int | None
    elapsed_seconds: int | None
    distance_m: float | None
    # A run's pace as recorded, in seconds per kilometre: its moving time over its
    # distance (spec 8.3). Null on any other sport, and on a run without a moving
    # time or a distance.
    pace: float | None
    # The same run's grade-adjusted pace, in seconds per kilometre: its pace over its
    # grade factor, the pace it would have run on the flat for the same cost (spec
    # 8.3). Null where `pace` is, and on a run indoors, one without a grade factor,
    # and one whose factor is of older formulas.
    grade_adjusted_pace: float | None
    average_heartrate: int | None
    # Only power that was measured: an estimate is not a measurement (decision D3).
    average_watts: int | None
    # Ours, when the current formulas produced it, and Intervals.icu's own to
    # set beside it. Theirs too only for measured power.
    normalized_watts: float | None
    intervals_normalized_watts: int | None
    # The load the daily series counts for this activity, and whose number it
    # is (spec 8.9). Intervals.icu's own stands beside it either way.
    load: float | None
    load_source: Source | None
    intervals_load: int | None
    # Intervals.icu's load from pace (`pace_load`), the same formula as a run's
    # or a swim's load of ours: its training load for those is worked out
    # from heart rate, a different formula, so this is what stands beside
    # ours. Given only for a run or a swim; null on any other activity.
    intervals_pace_load: float | None
    # The FTP our load was worked out with, as stored with it, and whose it
    # was: the athlete's own as it holds on the ride's day, or the one
    # Intervals.icu recorded on a day none of the athlete's holds (spec 8.5).
    # Both null with a load that is not ours: Intervals.icu holds an FTP for
    # every ride, used for our load or not.
    ftp: int | None
    ftp_source: Source | None
    # A run's or a swim's stored load of ours, whichever threshold it used,
    # and that threshold as stored with it: seconds per kilometre for a run,
    # per 100 m for a swim (the CSS), and whose it was. The load counts (and
    # is `load` too) only on the athlete's own threshold; on Intervals.icu's
    # it is shown and not counted. All three null on a run or a swim with no
    # load of ours, and on any other activity, which has an FTP instead.
    pace_load: float | None
    threshold_pace: float | None
    threshold_pace_source: Source | None
    # The stored heart-rate load of ours, whichever heart rates it used, and
    # the LTHR, maximum and resting heart rate it was worked out with, the
    # first two the athlete's own as they hold on the day or the ones
    # Intervals.icu recorded on the activity (`hr_source`); the resting heart
    # rate is always the wellness record's of the day. Whether it counts, and
    # is `load` too: only on the athlete's own LTHR and maximum heart rate.
    # On Intervals.icu's it is shown and not counted. Intervals.icu's own
    # heart-rate load stands beside it. All null with no heart-rate load of
    # ours: a ride with power, and any activity whose load of ours is from
    # pace or that has none.
    hr_load: float | None
    load_lthr: float | None
    load_max_hr: float | None
    load_rest_hr: float | None
    hr_source: Source | None
    hr_load_counts: bool | None
    intervals_hr_load: float | None
    # False for a copy that is set aside because another recording counts.
    counts: bool
    # Shared by the recordings of one workout; null for an activity with no copy.
    duplicate_group: uuid.UUID | None
    # What the athlete said about this recording (spec 7.3): that it is the one
    # that counts, or that it is no copy of anything. Null when the rules alone
    # decide. A recording chosen to count can still be set aside, when another
    # of its group was chosen later.
    choice: Literal["counts", "alone"] | None
    # The other recordings of the same workout: the one that counts first,
    # then in the order they started.
    copies: list[ActivityCopy]
    # What the stream checks flagged in the recording, in its own order.
    flags: list[FlaggedStretch]
    # The planned session it carried out, with its class (`app.api.matched`); null for
    # an activity with no pair (step 2 of stage 4).
    planned: ActivityPlanned | None
    # It is unplanned: no pair, on a day of a generated week; then `planned` is null. A
    # copy set aside and an activity of another sport than bike, run and swim are neither.
    unplanned: bool
    conditions: ActivityConditions


@router.get("/{activity_id}", responses={404: {"description": "No such activity is stored"}})
def get_activity(
    activity_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> ActivityDetail:
    """One activity with its numbers, the other recordings of the same workout and the
    planned session it carried out.

    An activity that is gone from Intervals.icu is not found, like one that was
    never stored: it is kept, but shown nowhere. Today is the route's clock.
    """
    detail = read_activity(session, athlete, activity_id, now=request.app.state.clock())
    if detail is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return detail


class Said(BaseModel):
    """What the athlete says about one recording (spec 7.3)."""

    # counts: this is the recording that counts among its copies.
    # alone: it is no copy of anything, whatever it shares with others.
    # rules: nothing; what was said before is taken back.
    choice: Literal["counts", "alone", "rules"]


@router.post(
    "/{activity_id}/dedup",
    responses={
        404: {"description": "No such activity is stored"},
        409: {"description": "A sync is running; say it again when it is done"},
    },
)
def choose(activity_id: uuid.UUID, said: Said, request: Request) -> ActivityDetail:
    """Say which recording of a workout counts, or that this one is no copy. Safe to repeat.

    The choice is stored, the copies are marked again over the whole history,
    and the daily series is rebuilt, all before the answer: the activity's
    detail as it is now. Each is a few hundred rows and asks nothing of
    Intervals.icu. No later sync undoes a choice; only `rules` does.
    """
    engine: Engine = request.app.state.engine
    now = request.app.state.clock()
    athlete_id = athlete_id_of(request)
    if athlete_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    # The athlete's own; another athlete's is like one never stored.
    theirs = (Activity.id == activity_id, Activity.athlete_id == athlete_id)
    with Session(engine) as session, session.begin():
        # Whose it is never changes, so it is read before the lock, which is theirs.
        if session.scalar(select(Activity.id).where(*theirs)) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
        # A reconciliation that finishes at the same moment would mark the
        # copies from what it read before this choice, and write over it.
        if not hold_the_sync_lock(session, athlete_id):
            raise HTTPException(status.HTTP_409_CONFLICT, SYNC_RUNNING)
        there = select(Activity.id).where(*theirs, Activity.deleted_at.is_(None))
        if session.scalar(there) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
        say(session, activity_id, None if said.choice == "rules" else said.choice, now=now)
        session.flush()
        mark_duplicates(session, athlete_id)
    # Which recording counts decides whose load a day holds (spec 8.9).
    rebuild_daily_load(engine, athlete_id, now=now)

    with Session(engine) as session:
        detail = read_activity(session, session.get(Athlete, athlete_id), activity_id, now=now)
    if detail is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return detail


@router.delete(
    "/{activity_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"description": "No such activity is stored"},
        409: {
            "description": "It comes from Intervals.icu and is deleted there, or a sync is running"
        },
    },
)
def remove(activity_id: uuid.UUID, request: Request) -> None:
    """Remove an activity the athlete uploaded, or hide one that came from Garmin.

    An upload is erased with its samples, laps and numbers, and can be uploaded again. One
    from Garmin is kept, marked as deleted, so that the next fetch does not bring it back;
    it is shown and counted nowhere. The copies are marked again and the daily series is
    rebuilt before the answer. An activity of Intervals.icu's is only deleted there, and the
    next sync says so here.
    """
    engine: Engine = request.app.state.engine
    now = request.app.state.clock()
    athlete_id = athlete_id_of(request)
    if athlete_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    # The athlete's own; another athlete's is like one never stored.
    there = select(Activity.origin).where(
        Activity.id == activity_id,
        Activity.athlete_id == athlete_id,
        Activity.deleted_at.is_(None),
    )
    with Session(engine) as session, session.begin():
        origin = session.scalar(there)
        if origin is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
        if origin == INTERVALS:
            raise HTTPException(status.HTTP_409_CONFLICT, FROM_INTERVALS)
        # As for a choice: a reconciliation would mark the copies from what it read before.
        if not hold_the_sync_lock(session, athlete_id):
            raise HTTPException(status.HTTP_409_CONFLICT, SYNC_RUNNING)
        if origin == FILE:
            wait_for_the_numbers(session, athlete_id)
            wait_for_the_loads(session, athlete_id)
            # The database removes with it whatever hangs on it.
            session.execute(delete(Activity).where(Activity.id == activity_id))
        else:
            session.execute(
                update(Activity)
                .where(Activity.id == activity_id, Activity.deleted_at.is_(None))
                .values(deleted_at=now)
            )
        mark_duplicates(session, athlete_id)
    rebuild_daily_load(engine, athlete_id, now=now, wait=True)


def read_activity(
    session: Session,
    athlete: Athlete | None,
    activity_id: uuid.UUID,
    *,
    now: datetime | None = None,
) -> ActivityDetail | None:
    """The detail of an activity of the athlete's that is not marked as deleted, as
    `GET /activities/{id}` answers it; None for any other. The coach's tools read it too.

    `now`, the route's clock, says what planned session it carried out (`planned`) and
    whether it is unplanned, from the matching of its day and the days beside it
    (`app.api.matched.activity_planned`); without it `planned` is null and `unplanned`
    false (step 2 of stage 4). Since step 10 of stage 4 the coach's tool `get_activity`
    passes its clock and copies both."""
    if athlete is None:
        return None
    found = session.execute(
        select(
            Athlete,
            Athlete.timezone,
            Activity.athlete_id,
            Activity.id,
            Activity.origin,
            Activity.intervals_id,
            Activity.start_time,
            Activity.local_date,
            Activity.sport,
            Activity.type,
            Activity.name,
            Activity.indoor,
            Activity.measured_power,
            Activity.device_name,
            Activity.moving_seconds,
            Activity.elapsed_seconds,
            Activity.distance_m,
            Activity.grade_factor,
            Activity.average_heartrate,
            Activity.average_watts,
            Activity.normalized_watts,
            Activity.intervals_weighted_watts,
            Activity.load,
            Activity.model_version,
            Activity.intervals_load,
            Activity.intervals_pace_load,
            Activity.load_ftp,
            Activity.load_ftp_source,
            Activity.load_pace,
            Activity.load_pace_source,
            Activity.load_lthr,
            Activity.load_max_hr,
            Activity.load_rest_hr,
            Activity.load_hr_source,
            Activity.intervals_hr_load,
            Activity.average_temp,
            Activity.average_weather_temp,
            Activity.average_altitude,
            Activity.is_canonical,
            Activity.dedup_group_id,
            DedupChoice.choice,
        )
        .join(Athlete, Athlete.id == Activity.athlete_id)
        .outerjoin(DedupChoice, DedupChoice.activity_id == Activity.id)
        .where(
            Activity.id == activity_id,
            Activity.athlete_id == athlete.id,
            Activity.deleted_at.is_(None),
        )
    ).one_or_none()
    if found is None:
        return None
    stored: dict[str, Any] = found._asdict()

    measured = stored["measured_power"] is True
    current = stored["model_version"] == MODEL_VERSION
    paces = run_paces(
        stored["sport"],
        stored["moving_seconds"],
        stored["distance_m"],
        indoor=stored["indoor"],
        grade_factor=stored["grade_factor"],
        model_version=stored["model_version"],
    )
    brought = load_brought(
        sport=stored["sport"],
        ours=stored["load"],
        model_version=stored["model_version"],
        intervals=stored["intervals_load"],
        pace_source=stored["load_pace_source"],
        hr_source=stored["load_hr_source"],
    )
    # The FTP goes with a load of ours only. The table keeps the FTP and whose
    # it is together, and the source to one of the two words.
    ours = brought is not None and brought.source == "ours"
    ftp: int | None = stored["load_ftp"] if ours else None
    ftp_source = cast(Source | None, stored["load_ftp_source"]) if ours else None
    # A run's or a swim's load of ours from pace is shown whether it counts
    # or not, with the threshold it used; the table never holds one next to
    # an FTP or heart rates. Its load may be a heart-rate load instead, which
    # is not a load from pace.
    paced = stored["sport"] in PACED
    has_pace_load = paced and stored["load"] is not None and stored["load_pace"] is not None
    pace_load: float | None = stored["load"] if has_pace_load else None
    threshold_pace: float | None = stored["load_pace"] if has_pace_load else None
    threshold_pace_source = (
        cast(Source | None, stored["load_pace_source"]) if has_pace_load else None
    )
    # A heart-rate load of ours is shown whether it counts or not, with the
    # heart rates it used. Whether it counts is what `load_brought` said.
    has_hr_load = stored["load"] is not None and stored["load_hr_source"] is not None
    planned, unplanned = (
        (None, False)
        if now is None
        else activity_planned(
            session,
            stored["Athlete"],
            stored["id"],
            stored["local_date"],
            today=today_of(stored["Athlete"], now),
        )
    )
    return ActivityDetail(
        id=stored["id"],
        # The table takes only the three.
        origin=cast(Origin, stored["origin"]),
        intervals_id=stored["intervals_id"],
        timezone=stored["timezone"],
        # The same instant whatever time zone the database session answers in.
        start_time=stored["start_time"].astimezone(UTC),
        day=stored["local_date"],
        sport=cast(Sport, stored["sport"]),
        type=stored["type"],
        name=stored["name"],
        indoor=stored["indoor"],
        device=stored["device_name"],
        moving_seconds=stored["moving_seconds"],
        elapsed_seconds=stored["elapsed_seconds"],
        distance_m=stored["distance_m"],
        pace=None if paces is None else paces.pace,
        grade_adjusted_pace=None if paces is None else paces.grade_adjusted_pace,
        average_heartrate=stored["average_heartrate"],
        average_watts=stored["average_watts"] if measured else None,
        normalized_watts=stored["normalized_watts"] if current else None,
        intervals_normalized_watts=stored["intervals_weighted_watts"] if measured else None,
        load=brought.load if brought else None,
        load_source=brought.source if brought else None,
        intervals_load=stored["intervals_load"],
        intervals_pace_load=stored["intervals_pace_load"] if paced else None,
        ftp=ftp,
        ftp_source=ftp_source,
        pace_load=pace_load,
        threshold_pace=threshold_pace,
        threshold_pace_source=threshold_pace_source,
        hr_load=stored["load"] if has_hr_load else None,
        load_lthr=stored["load_lthr"] if has_hr_load else None,
        load_max_hr=stored["load_max_hr"] if has_hr_load else None,
        load_rest_hr=stored["load_rest_hr"] if has_hr_load else None,
        hr_source=cast(Source | None, stored["load_hr_source"]) if has_hr_load else None,
        hr_load_counts=ours if has_hr_load else None,
        intervals_hr_load=stored["intervals_hr_load"] if has_hr_load else None,
        counts=stored["is_canonical"],
        duplicate_group=stored["dedup_group_id"],
        choice=stored["choice"],
        copies=_copies(session, stored),
        flags=flagged_stretches(session, stored["id"]),
        planned=planned,
        unplanned=unplanned,
        conditions=_conditions(session, stored),
    )


def _conditions(session: Session, stored: dict[str, Any]) -> ActivityConditions:
    recording = check_in.Recording(
        id=stored["id"],
        # The table takes only the four.
        sport=cast(Sport, stored["sport"]),
        day=stored["local_date"],
        counts=stored["is_canonical"],
        group=stored["dedup_group_id"],
    )
    # Both are empty for a copy set aside.
    said = conditions.said_of(session, stored["athlete_id"], [recording]).get(
        recording.id, conditions.NOTHING
    )
    answer = check_in.answers_of(session, stored["athlete_id"], [recording]).get(recording.id)
    found = conditions.conditions_of(
        conditions.Stored(
            average_temp=stored["average_temp"],
            average_weather_temp=stored["average_weather_temp"],
            average_altitude=stored["average_altitude"],
            indoor=stored["indoor"],
        ),
        said,
        heat_in_check_in=answer is not None and "heat" in answer.rating.reasons,
        # A copy set aside has no mark, by a number either.
        lines=(conditions.lines_of(stored["Athlete"]) if recording.counts else conditions.NO_LINES),
        sport=recording.sport,
    )
    typed = found.said.temperature_c
    return ActivityConditions(
        temperature_c=found.temperature_c,
        temperature_source=found.temperature_source,
        altitude_m=found.altitude_m,
        hot=_condition_mark(found.hot),
        at_altitude=_condition_mark(found.at_altitude),
        said=SaidConditions(
            hot=found.said.hot,
            at_altitude=found.said.at_altitude,
            # Stored whole.
            temperature_c=None if typed is None else int(typed),
        ),
    )


def _condition_mark(mark: conditions.Mark) -> ConditionMark:
    return ConditionMark(marked=mark.marked, by=mark.by, removed=mark.removed)


def flagged_stretches(session: Session, activity_id: uuid.UUID) -> list[FlaggedStretch]:
    """The stretches the stream checks flagged, in the order of the recording."""
    found = session.execute(
        select(ActivityFlag.kind, ActivityFlag.start_seconds, ActivityFlag.end_seconds).where(
            ActivityFlag.activity_id == activity_id
        )
    ).all()
    # The table takes only the kinds there are.
    stretches = [(cast(FlagKind, kind), start, end) for kind, start, end in found]
    return [
        FlaggedStretch(
            kind=kind, start_seconds=start, end_seconds=end, left_out_of=list(LEFT_OUT_OF[kind])
        )
        for kind, start, end in sorted(stretches, key=lambda one: (one[1], KINDS.index(one[0])))
    ]


def _copies(session: Session, stored: dict[str, Any]) -> list[ActivityCopy]:
    """The other recordings in the activity's group that are not marked as deleted."""
    if stored["dedup_group_id"] is None:
        return []
    return [
        ActivityCopy(
            id=id,
            start_time=start_time.astimezone(UTC),
            type=kind,
            name=name,
            device=device,
            counts=counts,
        )
        for id, start_time, kind, name, device, counts in session.execute(
            select(
                Activity.id,
                Activity.start_time,
                Activity.type,
                Activity.name,
                Activity.device_name,
                Activity.is_canonical,
            )
            .where(
                Activity.athlete_id == stored["athlete_id"],
                Activity.dedup_group_id == stored["dedup_group_id"],
                Activity.id != stored["id"],
                Activity.deleted_at.is_(None),
            )
            .order_by(Activity.is_canonical.desc(), Activity.start_time, Activity.id)
        )
    ]
