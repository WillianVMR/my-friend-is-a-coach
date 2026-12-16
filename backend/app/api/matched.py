"""The match of step 1 as the API gives it (spec 13.1; step 2 of stage 4).

The one place that turns `app.adaptation.reads.matches` into what three routes
answer: the Calendar (`CalendarMatching`), the page of a planned session
(`SessionDone`) and the page of an activity (`ActivityPlanned`). Nothing else
works out a ratio or a class, and a ratio is rounded to `RATIO_DIGITS` here,
where the answer is made, and nowhere else. The frontend shows the class and
works out none (decisions D1 and D2).

Each read matches a period through `matches`, three queries, and reads what the
answer names of the other half of a pair in one more: a title, a name, the load
an activity brings (`app.athlete.load.load_brought`, as the Calendar's card
takes it). Nothing is written.

The coach's tools read none of this yet: what the coach reads of the match is
step 10's.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Literal, cast

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.matching import ActivityMatch, Matching, Pair
from app.adaptation.measured import Channel, measure
from app.adaptation.reads import channels, matches
from app.athlete.availability import clock_text
from app.athlete.load import Source, load_brought
from app.db.models import Activity, Athlete
from app.db.models import PlannedSession as PlannedSessionRow
from app.planner.model import Anchor, Item, flat_steps

# The digits a ratio is answered with.
RATIO_DIGITS = 6

# A pair's class: one of the three, or null when it has no ratio to judge by.
PairKind = Literal["done_as_planned", "partial", "exceeded"]
_PAIR_KINDS: tuple[PairKind, ...] = ("done_as_planned", "partial", "exceeded")

# A pair's activity may be on the day before or after its session's: the page of
# either reads that much wider, so the other half is in the matching read.
_ADJACENT = timedelta(days=1)


class CalendarMatch(BaseModel):
    """A pair with a half on a day of the weeks answered; the other half may be just outside."""

    session_id: uuid.UUID
    session_day: date
    session_title: str
    activity_id: uuid.UUID
    activity_day: date
    activity_name: str | None
    kind: PairKind | None
    # The activity is on the day before or after the session's.
    adjacent: bool
    # The activity's over the session's; null when there is none to give.
    time_ratio: float | None
    load_ratio: float | None


class SessionWork(BaseModel):
    """A key session's planned work time against its target range, in whole seconds
    (`app.adaptation.measured`; step 3 of stage 4)."""

    channel: Channel
    # The planned work time, a repeat as many times as its count.
    seconds: int
    # Of them, the seconds laid on the recording.
    found: int
    in_range: int
    # Less effort than the range: lower power or heart rate, a slower pace.
    below: int
    above: int
    # `seconds - in_range - below - above`: work not done, or with no reading.
    rest: int
    # `in_range / seconds`, rounded to `RATIO_DIGITS`.
    in_share: float


class SessionCeiling(BaseModel):
    """The heart rate ceiling of a key session's work steps, checked (step 3 of stage 4)."""

    # The ceiling when every work step that has one has the same; null when they differ.
    beats: int | None
    # The found work seconds of the steps that have a ceiling.
    seconds: int
    # Of them, the seconds with heart rate above the step's ceiling.
    above: int
    # `above / seconds`, rounded to `RATIO_DIGITS`; 0 when `seconds` is 0.
    share_above: float
    # The server's verdict: `above` is more than 5% of `seconds` (`CEILING_OVER_SHARE`).
    over: bool


WorkUnmeasuredCase = Literal[
    "swim", "two_anchors", "not_fetched", "no_power", "no_speed", "no_heart_rate"
]
CeilingUncheckedCase = Literal["no_lthr", "work_not_found", "no_heart_rate"]

# Why a key session's work is not measured, each case with its fixed sentence, in the
# order the cases are tried.
WORK_UNMEASURED: dict[WorkUnmeasuredCase, str] = {
    "swim": "A swim's recording gives no pace by the second.",
    "two_anchors": "Work with two kinds of target is not measured.",
    "not_fetched": "The activity's recording is not fetched yet.",
    "no_power": "The activity has no measured power.",
    "no_speed": "The activity has no speed recorded.",
    "no_heart_rate": "The activity has no heart rate recorded.",
}
# Why a session whose work steps hold a ceiling has it unchecked, in the same way.
CEILING_UNCHECKED: dict[CeilingUncheckedCase, str] = {
    "no_lthr": "The plan held no LTHR, so the ceiling has no beats.",
    "work_not_found": "The work was not measured.",
    "no_heart_rate": "The activity has no heart rate recorded.",
}


class WorkUnmeasured(BaseModel):
    """Why a key session's work is not measured: a case and its fixed sentence."""

    case: WorkUnmeasuredCase
    sentence: str


class CeilingUnchecked(BaseModel):
    """Why a key session's heart rate ceiling is not checked: a case and its fixed sentence."""

    case: CeilingUncheckedCase
    sentence: str


class SessionDone(BaseModel):
    """The activity that carried a planned session out, as the session's page shows it."""

    activity_id: uuid.UUID
    activity_day: date
    activity_name: str | None
    # "HH:MM" on the athlete's own clock.
    start: str
    # Its moving time, or the time from start to finish where the device gave none.
    seconds: int | None
    # The load it brings and whose it is, as the Calendar's card gives them.
    load: float | None
    load_source: Source | None
    kind: PairKind | None
    adjacent: bool
    time_ratio: float | None
    load_ratio: float | None
    # A key session with a work step: its work measured, or why not; exactly one of the
    # two. Both null for any other session (step 3 of stage 4).
    work: SessionWork | None
    work_unmeasured: WorkUnmeasured | None
    # A key session whose work steps hold a heart rate ceiling: it checked, or why not;
    # exactly one of the two. Both null for any other session.
    ceiling: SessionCeiling | None
    ceiling_unchecked: CeilingUnchecked | None


class ActivityPlanned(BaseModel):
    """The planned session an activity carried out, as the activity's page shows it."""

    session_id: uuid.UUID
    session_day: date
    session_title: str
    # "HH:MM" on the athlete's own clock.
    start: str
    # The session's planned seconds and load.
    seconds: int
    load: float
    kind: PairKind | None
    adjacent: bool
    time_ratio: float | None
    load_ratio: float | None


@dataclass(frozen=True)
class CalendarMatching:
    """What the Calendar answers of the match of its weeks."""

    # By the session's day, start and id.
    matches: list[CalendarMatch]
    # The ids of the planned sessions of the weeks whose class is missed.
    missed: list[uuid.UUID]
    # The ids of the activities of the weeks that are unplanned.
    unplanned: list[uuid.UUID]


def ratio(value: float | None) -> float | None:
    """A ratio as answered: rounded to `RATIO_DIGITS`."""
    return None if value is None else round(value, RATIO_DIGITS)


def pair_kind(pair: Pair) -> PairKind | None:
    """A pair's class: a pair is never missed nor unplanned."""
    if pair.kind is not None and pair.kind not in _PAIR_KINDS:
        raise ValueError("a pair's class is done as planned, partial or exceeded")
    return pair.kind


def calendar_matching(
    session: Session,
    athlete: Athlete,
    first_day: date,
    last_day: date,
    *,
    today: date,
    titles: Mapping[uuid.UUID, str],
    names: Mapping[uuid.UUID, str | None],
) -> CalendarMatching:
    """The match of the days from `first_day` to `last_day` as the Calendar answers it.

    `titles` and `names` are those of the sessions and activities the Calendar
    lists itself; the half of a pair just outside its weeks is read in one more
    query a side, and only when there is one.
    """
    found = matches(session, athlete, first_day, last_day, today=today)
    sessions = {one.planned.id: one for one in found.sessions}
    activities = {one.done.id: one for one in found.activities}
    pairs = {
        pair.planned_id: pair
        for pair in (
            *(one.pair for one in found.sessions),
            *(one.pair for one in found.activities),
        )
        if pair is not None
    }
    outside_sessions = _sessions_read(
        session, [one for one in pairs if one not in sessions or one not in titles]
    )
    outside_activities = _activities_read(
        session,
        [
            one.done_id
            for one in pairs.values()
            if one.done_id not in activities or one.done_id not in names
        ],
    )

    def session_of(planned_id: uuid.UUID) -> tuple[date, time, str]:
        if planned_id in sessions and planned_id in titles:
            planned = sessions[planned_id].planned
            return planned.day, planned.start, titles[planned_id]
        return outside_sessions[planned_id]

    def activity_of(done_id: uuid.UUID) -> tuple[date, str | None]:
        if done_id in activities and done_id in names:
            return activities[done_id].done.day, names[done_id]
        return outside_activities[done_id]

    placed = []
    for planned_id, pair in pairs.items():
        session_day, start, title = session_of(planned_id)
        activity_day, name = activity_of(pair.done_id)
        placed.append(
            (
                (session_day, start, planned_id),
                CalendarMatch(
                    session_id=planned_id,
                    session_day=session_day,
                    session_title=title,
                    activity_id=pair.done_id,
                    activity_day=activity_day,
                    activity_name=name,
                    kind=pair_kind(pair),
                    adjacent=pair.adjacent,
                    time_ratio=ratio(pair.time_ratio),
                    load_ratio=ratio(pair.load_ratio),
                ),
            )
        )
    return CalendarMatching(
        matches=[one for _, one in sorted(placed, key=lambda one: one[0])],
        missed=[one.planned.id for one in found.sessions if one.kind == "missed"],
        unplanned=[one.done.id for one in found.activities if one.unplanned],
    )


def session_done(
    session: Session,
    athlete: Athlete,
    planned_id: uuid.UUID,
    day: date,
    *,
    today: date,
    key: bool,
    sport: str,
    steps: Sequence[Item],
) -> tuple[SessionDone | None, bool]:
    """What carried out the planned session `planned_id` of `day`, and whether it is missed.

    A session the matching does not read (one skipped) has neither. `key`, `sport` and
    `steps` are the session's own: the work of a key session with a work step is
    measured on its activity's recording (`_work`; step 3 of stage 4).
    """
    found = _around(session, athlete, day, today=today)
    match = next((one for one in found.sessions if one.planned.id == planned_id), None)
    if match is None:
        return None, False
    pair = match.pair
    if pair is None:
        return None, match.kind == "missed"
    (done,) = [one.done for one in found.activities if one.done.id == pair.done_id]
    row = session.execute(
        select(
            Activity.name,
            Activity.sport,
            Activity.load,
            Activity.model_version,
            Activity.intervals_load,
            Activity.load_pace_source,
            Activity.load_hr_source,
            Activity.streams_fetched_at,
            Activity.measured_power,
        ).where(Activity.id == pair.done_id)
    ).one()
    work, work_unmeasured, ceiling, ceiling_unchecked = (
        _work(
            session,
            pair.done_id,
            sport=sport,
            steps=steps,
            fetched=row.streams_fetched_at is not None,
            measured_power=row.measured_power is True,
        )
        if key
        else (None, None, None, None)
    )
    brought = load_brought(
        sport=row.sport,
        ours=row.load,
        model_version=row.model_version,
        intervals=row.intervals_load,
        # The table takes only the two words.
        pace_source=cast(Source | None, row.load_pace_source),
        hr_source=cast(Source | None, row.load_hr_source),
    )
    return (
        SessionDone(
            activity_id=done.id,
            activity_day=done.day,
            activity_name=row.name,
            start=clock_text(done.start),
            seconds=done.seconds,
            load=None if brought is None else brought.load,
            load_source=None if brought is None else brought.source,
            kind=pair_kind(pair),
            adjacent=pair.adjacent,
            time_ratio=ratio(pair.time_ratio),
            load_ratio=ratio(pair.load_ratio),
            work=work,
            work_unmeasured=work_unmeasured,
            ceiling=ceiling,
            ceiling_unchecked=ceiling_unchecked,
        ),
        False,
    )


# The stored channel each anchor's work is read on (`app.ingestion.streams.CHANNELS`).
_EFFORT_CHANNEL: dict[Anchor, str] = {
    "ftp": "power",
    "threshold_pace": "speed",
    "lthr": "heart_rate",
}
# The case of each anchor's work when its channel is not there.
_NO_CHANNEL: dict[Anchor, WorkUnmeasuredCase] = {
    "ftp": "no_power",
    "threshold_pace": "no_speed",
    "lthr": "no_heart_rate",
}


def _work(
    session: Session,
    activity_id: uuid.UUID,
    *,
    sport: str,
    steps: Sequence[Item],
    fetched: bool,
    measured_power: bool,
) -> tuple[
    SessionWork | None, WorkUnmeasured | None, SessionCeiling | None, CeilingUnchecked | None
]:
    """A key session's work and ceiling as its page answers them, or why not (step 3 of
    stage 4). All four null for a session with no work step.

    The cases are tried in the order of `WORK_UNMEASURED` and `CEILING_UNCHECKED`, and
    the first that holds is answered. The activity's channels are read, in one query,
    only when every case before the channel's has passed.
    """
    work_items = [step for step in flat_steps(steps) if step.kind == "work"]
    if not work_items:
        return None, None, None, None
    ceilings = [step.hr_ceiling for step in work_items if step.hr_ceiling is not None]
    # A ceiling with no beats: the plan held no LTHR of the session's sport.
    no_lthr = any(one.beats is None for one in ceilings)
    anchors = {step.anchor for step in work_items}

    unmeasured: WorkUnmeasuredCase | None = None
    measured = None
    if sport == "swim":
        unmeasured = "swim"
    elif len(anchors) > 1:
        unmeasured = "two_anchors"
    elif not fetched:
        unmeasured = "not_fetched"
    else:
        (anchor,) = anchors
        effort = _EFFORT_CHANNEL[anchor]
        wanted = {"time", effort}
        if ceilings and not no_lthr:
            wanted.add("heart_rate")
        read = (
            {} if anchor == "ftp" and not measured_power else channels(session, activity_id, wanted)
        )
        if "time" not in read or effort not in read:
            unmeasured = _NO_CHANNEL[anchor]
        else:
            measured = measure(
                steps,
                time=read["time"],
                effort=read[effort],
                heart_rate=read.get("heart_rate"),
            )

    work = (
        None
        if measured is None
        else SessionWork(
            channel=measured.channel,
            seconds=measured.seconds,
            found=measured.found,
            in_range=measured.in_range,
            below=measured.below,
            above=measured.above,
            rest=measured.seconds - measured.in_range - measured.below - measured.above,
            in_share=round(measured.in_range / measured.seconds, RATIO_DIGITS),
        )
    )
    work_unmeasured = (
        None
        if unmeasured is None
        else WorkUnmeasured(case=unmeasured, sentence=WORK_UNMEASURED[unmeasured])
    )
    if not ceilings:
        return work, work_unmeasured, None, None
    # The first case that holds; `measure` gave a ceiling when it was handed the heart
    # rate, which it is only when every ceiling has its beats.
    unchecked: CeilingUncheckedCase
    if no_lthr:
        unchecked = "no_lthr"
    elif measured is None:
        unchecked = "work_not_found"
    elif measured.ceiling is None:
        unchecked = "no_heart_rate"
    else:
        checked = measured.ceiling
        return (
            work,
            work_unmeasured,
            SessionCeiling(
                beats=checked.beats,
                seconds=checked.seconds,
                above=checked.above,
                share_above=0.0
                if checked.seconds == 0
                else round(checked.above / checked.seconds, RATIO_DIGITS),
                over=checked.over,
            ),
            None,
        )
    return (
        work,
        work_unmeasured,
        None,
        CeilingUnchecked(case=unchecked, sentence=CEILING_UNCHECKED[unchecked]),
    )


def activity_planned(
    session: Session, athlete: Athlete, activity_id: uuid.UUID, day: date, *, today: date
) -> tuple[ActivityPlanned | None, bool]:
    """The planned session the activity `activity_id` of `day` carried out, and whether it
    is unplanned.

    An activity the matching does not read (a copy set aside, one of another sport)
    has neither.
    """
    found = _around(session, athlete, day, today=today)
    match: ActivityMatch | None = next(
        (one for one in found.activities if one.done.id == activity_id), None
    )
    if match is None:
        return None, False
    pair = match.pair
    if pair is None:
        return None, match.unplanned
    (planned,) = [one.planned for one in found.sessions if one.planned.id == pair.planned_id]
    title = session.scalars(
        select(PlannedSessionRow.title).where(PlannedSessionRow.id == planned.id)
    ).one()
    return (
        ActivityPlanned(
            session_id=planned.id,
            session_day=planned.day,
            session_title=title,
            start=clock_text(planned.start),
            seconds=planned.seconds,
            load=planned.load,
            kind=pair_kind(pair),
            adjacent=pair.adjacent,
            time_ratio=ratio(pair.time_ratio),
            load_ratio=ratio(pair.load_ratio),
        ),
        False,
    )


def _around(session: Session, athlete: Athlete, day: date, *, today: date) -> Matching:
    """The matching of `day` and the days beside it, so that both halves of a pair with a
    half on `day` are in it."""
    return matches(session, athlete, day - _ADJACENT, day + _ADJACENT, today=today)


def _sessions_read(
    session: Session, ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[date, time, str]]:
    """The day, start and title of each session named; no query for none."""
    if not ids:
        return {}
    return {
        row.id: (row.local_date, row.start_time, row.title)
        for row in session.execute(
            select(
                PlannedSessionRow.id,
                PlannedSessionRow.local_date,
                PlannedSessionRow.start_time,
                PlannedSessionRow.title,
            ).where(PlannedSessionRow.id.in_(ids))
        )
    }


def _activities_read(
    session: Session, ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[date, str | None]]:
    """The day and name of each activity named; no query for none."""
    if not ids:
        return {}
    return {
        row.id: (row.local_date, row.name)
        for row in session.execute(
            select(Activity.id, Activity.local_date, Activity.name).where(Activity.id.in_(ids))
        )
    }
