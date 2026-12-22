"""The weekly reports stored (spec 13.3, 5.5; step 6 of stage 4).

`write_report` is what one run of the weekly adaptation does, inside the caller's
transaction: the job and `POST /adaptation/run` both reach it through `adapt_once`
(`app.api.adaptation`), so the two cannot drift apart. It reads what the report needs,
builds it with the pure builder (`app.adaptation.report.build`) and adds a row only when
the report differs from the newest of the same week judged. No row is ever changed or
deleted: reports are kept as plans are (ruling 4 of the checker, approved with the
plan). It generates no week and changes no week under way (decided by the athlete on
2026-12-15).
"""

import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation.reads import adaptation, matches
from app.adaptation.report import (
    Report,
    SessionRow,
    build,
    report_from_json,
    report_to_json,
    same_report,
    week_judged,
)
from app.athlete.inputs import lock_athlete
from app.athlete.methodology import standing, stored_choice
from app.athlete.thresholds import today_of
from app.athlete.week import week_of
from app.db.models import AdaptationReport, Athlete
from app.db.models import PlannedSession as PlannedSessionRow
from app.methodology.loader import LoadedMethodology
from app.planner.store import newest_plan_of_week

# Why a run has nothing to write (ruling 2): before the first sync made an athlete, with
# no methodology chosen that is installed, or for a week judged that was never generated.
NothingCase = Literal["no_athlete", "no_methodology", "not_generated"]

# The matching is read a day wider on each side of the week judged, so that an activity
# paired across the week's edge, on an adjacent day, is found (`build`).
_EDGE = timedelta(days=1)


@dataclass(frozen=True)
class Written:
    """The week's newest report after a run: stored by this run, or already there."""

    row: AdaptationReport
    report: Report
    stored: bool


@dataclass(frozen=True)
class Nothing:
    """A run that had nothing to write, and why."""

    case: NothingCase


def newest_report(session: Session, athlete_id: uuid.UUID, monday: date) -> AdaptationReport | None:
    """The newest report of the week judged from `monday`: the latest `made_at`, then the
    greater id; or None."""
    return session.scalars(
        select(AdaptationReport)
        .where(AdaptationReport.athlete_id == athlete_id, AdaptationReport.week_start == monday)
        .order_by(AdaptationReport.made_at.desc(), AdaptationReport.id.desc())
        .limit(1)
    ).first()


def latest_reported_week(session: Session, athlete_id: uuid.UUID) -> date | None:
    """The Monday of the latest week judged that has a report, or None."""
    return session.scalars(
        select(AdaptationReport.week_start)
        .where(AdaptationReport.athlete_id == athlete_id)
        .order_by(AdaptationReport.week_start.desc())
        .limit(1)
    ).first()


def write_report(
    session: Session,
    athlete: Athlete | None,
    installed: Mapping[str, LoadedMethodology],
    now: datetime,
) -> Written | Nothing:
    """One run of the weekly adaptation for the athlete, inside the caller's transaction.

    In this order: no athlete, nothing; the athlete's row held (`lock_athlete`), so two
    runs at once store one report; the athlete's today, from `now` and the athlete's
    time zone; the week judged (`week_judged`); no methodology chosen that is installed,
    nothing; the week judged not generated, nothing; the matching of the week judged
    and the weekly rules of the week after it, read with the methodology chosen now
    (ruling 3); the report built; compared with the week's newest report, by content
    and by the methodology file's id and hash, and stored only when it differs.
    """
    if athlete is None:
        return Nothing("no_athlete")
    lock_athlete(session, athlete)
    today = today_of(athlete, now)
    week = week_judged(today)
    chosen = standing(stored_choice(session, athlete.id), installed).chosen
    if chosen is None:
        return Nothing("no_methodology")
    methodology = installed[chosen]
    if newest_plan_of_week(session, athlete.id, week.first_day) is None:
        return Nothing("not_generated")

    matching = matches(session, athlete, week.first_day - _EDGE, week.last_day + _EDGE, today=today)
    in_week = [
        one.planned.id
        for one in matching.sessions
        if week.first_day <= one.planned.day <= week.last_day
    ]
    rules = adaptation(
        session,
        athlete,
        week_of(week.last_day + timedelta(days=1)),
        methodology,
        today=today,
    )
    report = build(week, matching, _rows(session, in_week), rules)

    newest = newest_report(session, athlete.id, week.first_day)
    if (
        newest is not None
        and newest.methodology_id == methodology.methodology.id
        and newest.methodology_hash == methodology.sha256
        and same_report(newest.content, report)
    ):
        return Written(row=newest, report=report_from_json(newest.content), stored=False)
    row = AdaptationReport(
        athlete_id=athlete.id,
        week_start=week.first_day,
        made_at=now,
        methodology_id=methodology.methodology.id,
        methodology_hash=methodology.sha256,
        content=report_to_json(report),
    )
    session.add(row)
    session.flush()
    return Written(row=row, report=report, stored=True)


def _rows(session: Session, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, SessionRow]:
    """The title and template id of each planned session named, in one query; none for
    no session."""
    if not ids:
        return {}
    return {
        row.id: SessionRow(title=row.title, template_id=row.template_id)
        for row in session.execute(
            select(
                PlannedSessionRow.id, PlannedSessionRow.title, PlannedSessionRow.template_id
            ).where(PlannedSessionRow.id.in_(ids))
        )
    }
