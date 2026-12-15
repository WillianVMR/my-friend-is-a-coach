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
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Literal, cast

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.matching import ActivityMatch, Matching, Pair
from app.adaptation.reads import matches
from app.athlete.availability import clock_text
from app.athlete.load import Source, load_brought
from app.db.models import Activity, Athlete
from app.db.models import PlannedSession as PlannedSessionRow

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
    session: Session, athlete: Athlete, planned_id: uuid.UUID, day: date, *, today: date
) -> tuple[SessionDone | None, bool]:
    """What carried out the planned session `planned_id` of `day`, and whether it is missed.

    A session the matching does not read (one skipped) has neither.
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
        ).where(Activity.id == pair.done_id)
    ).one()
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
        ),
        False,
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
