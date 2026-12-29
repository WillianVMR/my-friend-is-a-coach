"""The match of step 1 as the API gives it (spec 13.1; step 2 of stage 4).

The one place that turns `app.adaptation.reads.matches` into what four routes
answer: the Calendar (`CalendarMatching`), the page of a planned session
(`SessionDone`), the page of an activity (`ActivityPlanned`) and an activity's
recording (`RecordingWork`). Nothing else
works out a ratio or a class, and a ratio is rounded to `RATIO_DIGITS` here,
where the answer is made, and nowhere else. The frontend shows the class and
works out none (decisions D1 and D2).

Each read matches a period through `matches`, three queries, and reads what the
answer names of the other half of a pair in one more: a title, a name, the load
an activity brings (`app.athlete.load.load_brought`, as the Calendar's card
takes it). Nothing is written.

A key session's work is measured when its page is read (`session_done`) and when the
recording of its activity is read (`recording_work`), and stored nowhere.

The coach's tools read it through the first three answers since step 10 of stage 4:
`get_week` copies the Calendar's, `get_planned_session` and `get_activity` the pages'.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Literal, cast

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.matching import ActivityMatch, Matching, Pair, Planned
from app.adaptation.measured import (
    CeilingUncheckedCase,
    Channel,
    PaceReadCase,
    WorkUnmeasuredCase,
)
from app.adaptation.reads import KeyWork, key_work, key_work_laid, matches
from app.adaptation.repeats import (
    HR_END_SECONDS,
    HR_RISE_MIN_SECONDS,
    Repeat,
    Verdict,
    repeats,
)
from app.athlete.availability import clock_text
from app.athlete.load import Source, load_brought
from app.db.models import Activity, Athlete
from app.db.models import PlannedSession as PlannedSessionRow
from app.planner.model import Item, PlannedSession
from app.planner.store import session_values
from app.words.door import Sentence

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
    session_title: Sentence
    activity_id: uuid.UUID
    activity_day: date
    activity_name: str | None
    kind: PairKind | None
    # The activity is on the day before or after the session's.
    adjacent: bool
    # The activity's over the session's; null when there is none to give.
    time_ratio: float | None
    load_ratio: float | None


# By which pace a key run's work was read, each with its fixed sentence (step A1 of
# stage 5): an outdoor run with altitude by grade-adjusted pace, any other as recorded.
PACE_READ: dict[PaceReadCase, str] = {
    "recorded": "Read by the pace as recorded.",
    "grade_adjusted": "Read by grade-adjusted pace: each second's pace as it would be on the flat.",
}


class PaceRead(BaseModel):
    """By which pace a key run's work was read: a case and its fixed sentence."""

    case: PaceReadCase
    sentence: Sentence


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
    # Work read against a pace range: by which pace. Null on any other channel.
    pace_read: PaceRead | None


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
    sentence: Sentence


class CeilingUnchecked(BaseModel):
    """Why a key session's heart rate ceiling is not checked: a case and its fixed sentence."""

    case: CeilingUncheckedCase
    sentence: Sentence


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
    session_title: Sentence
    # "HH:MM" on the athlete's own clock.
    start: str
    # The session's planned seconds and load.
    seconds: int
    load: float
    kind: PairKind | None
    adjacent: bool
    time_ratio: float | None
    load_ratio: float | None


class RepeatRow(BaseModel):
    """One work step of a key session, as its activity's recording holds it
    (`app.adaptation.repeats`). Not found, only its place and its target are filled."""

    # Its repeat among the session's, its number in it and how many they are, from 1;
    # all three null for a work step outside a repeat.
    block: int | None
    number: int | None
    of: int | None
    # The planned seconds and the two ends of the resolved target, the smaller first:
    # whole watts, seconds per kilometre (so the faster end first) or beats per minute.
    seconds: int
    low: int
    high: int
    found: bool
    # Whole seconds on the recording's clock, which `Recording.seconds` and the flags
    # count on: longer than `seconds` across a pause.
    starts_at: int | None
    ends_at: int | None
    # What it held, in the unit of the target, and that against the target: below is less
    # effort, so a slower pace.
    held: int | None
    verdict: Verdict | None
    # Beats per minute at its end, and those above the first of its repeat.
    hr_end: int | None
    hr_rise: int | None
    # Whether its span on the clock touches a stretch a stream check flagged.
    flagged: bool


class RecordingWork(BaseModel):
    """The work of the key session an activity carried out, on the activity's recording."""

    session_id: uuid.UUID
    # What the work is read on, which says on which chart it stands; null when it is not
    # measured.
    channel: Channel | None
    # Why the work is not measured; null when it is.
    unmeasured: WorkUnmeasured | None
    # Work read against a pace range: by which pace. Null on any other channel.
    pace_read: PaceRead | None
    # One a work step, in the order they are done. Empty when the work is not measured.
    repeats: list[RepeatRow]
    # How many seconds `hr_end` is the mean of, and the shortest repeat given a rise.
    hr_end_seconds: int
    hr_rise_min_seconds: int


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
            Activity.indoor,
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
            indoor=row.indoor,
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


def _work(
    session: Session,
    activity_id: uuid.UUID,
    *,
    sport: str,
    steps: Sequence[Item],
    fetched: bool,
    measured_power: bool,
    indoor: bool | None,
) -> tuple[
    SessionWork | None, WorkUnmeasured | None, SessionCeiling | None, CeilingUnchecked | None
]:
    """A key session's work and ceiling as its page answers them, or why not (step 3 of
    stage 4). All four null for a session with no work step.

    Whether and how the work is measured is decided in `app.adaptation.reads`
    (`key_work`), the one place the weekly rules ask too; here its answer
    is put as the page gives it, the shares rounded to `RATIO_DIGITS`.
    """
    found = key_work(
        session,
        activity_id,
        sport=sport,
        steps=steps,
        fetched=fetched,
        measured_power=measured_power,
        indoor=indoor,
    )
    if found is None:
        return None, None, None, None
    measured = found.measured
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
            pace_read=_pace_read(found),
        )
    )
    work_unmeasured = _unmeasured(found)
    if not found.ceilings:
        return work, work_unmeasured, None, None
    if found.unchecked is not None:
        return (
            work,
            work_unmeasured,
            None,
            CeilingUnchecked(case=found.unchecked, sentence=CEILING_UNCHECKED[found.unchecked]),
        )
    # Checked: `key_work` answers no case only when `measure` gave the ceiling.
    checked = None if measured is None else measured.ceiling
    if checked is None:
        raise ValueError("a ceiling with no case is one measured")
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


def _pace_read(found: KeyWork) -> PaceRead | None:
    if found.pace_read is None:
        return None
    return PaceRead(case=found.pace_read, sentence=PACE_READ[found.pace_read])


def _unmeasured(found: KeyWork) -> WorkUnmeasured | None:
    if found.unmeasured is None:
        return None
    return WorkUnmeasured(case=found.unmeasured, sentence=WORK_UNMEASURED[found.unmeasured])


def activity_planned(
    session: Session, athlete: Athlete, activity_id: uuid.UUID, day: date, *, today: date
) -> tuple[ActivityPlanned | None, bool]:
    """The planned session the activity `activity_id` of `day` carried out, and whether it
    is unplanned.

    An activity the matching does not read (a copy set aside, one of another sport)
    has neither.
    """
    match, planned = _carried_out(session, athlete, activity_id, day, today=today)
    if match is None:
        return None, False
    pair = match.pair
    if pair is None or planned is None:
        return None, match.unplanned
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


def recording_work(
    session: Session,
    athlete: Athlete,
    activity_id: uuid.UUID,
    day: date,
    *,
    today: date,
    measured_power: bool,
    indoor: bool | None,
    stored: Mapping[str, Sequence[float]],
    flagged: Sequence[tuple[float, float]],
) -> RecordingWork | None:
    """The work of the key session the activity `activity_id` of `day` carried out, one row
    a work step, on its recording; None when it carried out none, when the session is not
    key and when it has no work step.

    `stored` are the activity's channels as read for its charts, so none is read here;
    `measured_power` and `indoor` are the activity's; `flagged` is where each flagged
    stretch starts and ends. The session paired is the one `activity_planned` gives.
    """
    _, planned = _carried_out(session, athlete, activity_id, day, today=today)
    if planned is None or not planned.key:
        return None
    (value,) = session_values([session.get_one(PlannedSessionRow, planned.id)])
    decided = key_work_laid(
        stored,
        sport=value.sport,
        steps=value.steps,
        measured_power=measured_power,
        indoor=indoor,
    )
    if decided is None:
        return None
    found, recording = decided
    measured = found.measured
    rows: tuple[Repeat, ...] = ()
    if measured is not None and recording is not None:
        rows = repeats(
            value.steps,
            starts=measured.starts,
            moments=recording.moments,
            effort=recording.effort,
            heart_rate=recording.heart_rate,
        )
    return RecordingWork(
        session_id=planned.id,
        channel=None if measured is None else measured.channel,
        unmeasured=_unmeasured(found),
        pace_read=_pace_read(found),
        repeats=[
            RepeatRow(
                block=one.block,
                number=one.number,
                of=one.of,
                seconds=one.seconds,
                low=one.low,
                high=one.high,
                found=one.found,
                starts_at=one.starts_at,
                ends_at=one.ends_at,
                held=one.held,
                verdict=one.verdict,
                hr_end=one.hr_end,
                hr_rise=one.hr_rise,
                flagged=touches(one.starts_at, one.ends_at, flagged),
            )
            for one in rows
        ],
        hr_end_seconds=HR_END_SECONDS,
        hr_rise_min_seconds=HR_RISE_MIN_SECONDS,
    )


def carried_out(
    session: Session, athlete: Athlete, activity_id: uuid.UUID, day: date, *, today: date
) -> PlannedSession | None:
    """The planned session the activity `activity_id` of `day` carried out, as the planner's
    value, or None: the one `activity_planned` names."""
    _, planned = _carried_out(session, athlete, activity_id, day, today=today)
    if planned is None:
        return None
    (value,) = session_values([session.get_one(PlannedSessionRow, planned.id)])
    return value


def touches(
    starts_at: int | None, ends_at: int | None, stretches: Sequence[tuple[float, float]]
) -> bool:
    """Whether a span of the clock, its end left out, shares a moment with one of the
    stretches, both ends of each inside. False for a span with no place on the clock."""
    if starts_at is None or ends_at is None:
        return False
    return any(starts_at <= last and first < ends_at for first, last in stretches)


def _carried_out(
    session: Session, athlete: Athlete, activity_id: uuid.UUID, day: date, *, today: date
) -> tuple[ActivityMatch | None, Planned | None]:
    """An activity in the matching, None for one it does not read, and the planned session
    it carried out, None without a pair."""
    found = _around(session, athlete, day, today=today)
    match = next((one for one in found.activities if one.done.id == activity_id), None)
    if match is None or match.pair is None:
        return match, None
    planned_id = match.pair.planned_id
    (planned,) = [one.planned for one in found.sessions if one.planned.id == planned_id]
    return match, planned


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
