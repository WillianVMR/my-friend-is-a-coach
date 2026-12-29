"""The weekly adaptation report (spec 13.3, 16; step 6 of stage 4).

- `GET /adaptation/report`: the newest report of the latest week judged that has one,
  or, with `week`, of that week judged. Reads and writes nothing else.
- `POST /adaptation/run`: a run now, through `adapt_once`, which the scheduled job
  (`app.api.jobs`) shares, as Planning's Publish and the publish job share one
  function; then the week's newest report, and whether this call stored it. Safe to
  send twice: the same report is not stored again.
- `GET /adaptation/planning`: what Planning's block shows (step 7 of stage 4): the
  newest report of the week judged now, or why there is none, what that report's next
  week is to Generate now, and readiness as the Calendar reads it. Writes nothing and
  does not read the weekly rules: the report holds what they said when it was written.

Decided by the athlete on 2026-12-17 (pick 2a): a report on demand, behind the login.
Its button on Planning comes with step 7, and so do the frontend's examples and types.
Readiness is in no report (ruling 5 of the checker of step 6): Planning's read answers
it beside the report, worked out now and never stored.
"""

import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime, time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.adaptation.matching import MatchClass
from app.adaptation.report import report_from_json, week_judged
from app.adaptation.store import (
    Nothing,
    NothingCase,
    Written,
    latest_reported_week,
    newest_report,
    write_report,
)
from app.adaptation.weekly import (
    BasisRule,
    CssProposalRule,
    LevelRule,
    LoadUnjudged,
    LoadVerdict,
    Outcome,
    PaceProposalRule,
)
from app.api.athlete import NO_ATHLETE
from app.api.calendar import Readiness, readiness_on
from app.api.intervals import athlete_id_of
from app.athlete.availability import clock_text
from app.athlete.methodology import standing, stored_choice
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import AdaptationReport, Athlete
from app.db.session import get_session
from app.methodology.loader import LoadedMethodology
from app.planner.plan import template_name
from app.planner.reads import next_week
from app.planner.store import newest_plan_of_week, planned_mondays
from app.planner.stored import report_confirmed
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/adaptation", tags=["adaptation"], dependencies=[Depends(require_session)]
)

# The fixed sentence of a report asked for that is not there: none stored yet, or none
# for the week named.
NO_REPORT = "There is no adaptation report for that week"

# The fixed sentence of a week named by a day that is not a Monday.
NOT_A_MONDAY = "A week is named by its Monday"

# The fixed sentences of a run with nothing to write (ruling 2), one for each case.
NO_METHODOLOGY = "No methodology is chosen, so there is no report to write"
NOT_GENERATED = "The week to judge was not generated, so there is no report to write"
NOTHING: dict[NothingCase, str] = {
    "no_athlete": NO_ATHLETE,
    "no_methodology": NO_METHODOLOGY,
    "not_generated": NOT_GENERATED,
}


class ReportLoad(BaseModel):
    """The week's load against its target, as the rules judge it (13.2)."""

    target: float | None
    done: float | None
    ratio: float | None
    # Exactly one of the two is set.
    verdict: LoadVerdict | None
    unjudged: LoadUnjudged | None


class ReportCarried(BaseModel):
    """The activity that carried a planned session out."""

    id: uuid.UUID
    day: date
    seconds: int | None
    load: float | None
    time_ratio: float | None
    load_ratio: float | None
    # On the day before or after the session's.
    adjacent: bool


class ReportSession(BaseModel):
    """A planned session of the week judged, and what was done of it."""

    id: uuid.UUID
    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    sport: str
    title: Sentence
    # Null for a session the coach wrote.
    template_id: str | None
    key: bool
    seconds: int
    load: float
    # The matching's class (13.1); null while it has none yet.
    kind: MatchClass | None
    done: ReportCarried | None


class ReportUnplanned(BaseModel):
    """An activity of the week judged that no session planned."""

    id: uuid.UUID
    day: date
    sport: str
    seconds: int | None
    load: float | None


class BasisChange(BaseModel):
    """What the next week builds on."""

    part: Literal["basis"]
    rule: BasisRule
    # The rule's fixed sentence.
    sentence: Sentence
    reference_load: float
    reference_monday: date
    raise_held: bool


class RunEntry(BaseModel):
    """A session of a key template's run, with its outcome."""

    id: uuid.UUID
    day: date
    outcome: Outcome


class TemplateChange(BaseModel):
    """A key template's level now and after."""

    part: Literal["template"]
    rule: LevelRule
    sentence: Sentence
    template_id: str
    # The template's name in the methodology file the report names, by its id and hash,
    # as a session's title is (`app.planner.plan.template_name`); null when that file is
    # not installed any more or holds no such template. Read when answered, not stored.
    name: Sentence | None
    level: int
    after: int
    counted: int
    needed: int
    # Oldest first.
    run: list[RunEntry]


class ProposalChange(BaseModel):
    """The bike's FTP proposal that stands. Only the athlete confirms a threshold."""

    part: Literal["proposal"]
    # Which estimate it rests on: `proposal_stands` the best 20 minutes,
    # `shorter_proposal_stands` the efforts from 3 to 15 minutes (step A5 of stage 5).
    rule: Literal["proposal_stands", "shorter_proposal_stands"]
    sentence: Sentence
    value: int
    in_force: float


class RunProposalChange(BaseModel):
    """The run's threshold pace proposal that stands, against the pace in force (step A6 of
    stage 5). Only the athlete confirms a threshold."""

    part: Literal["run_proposal"]
    rule: PaceProposalRule
    sentence: Sentence
    # Whole seconds per kilometre, as Settings gives the same paces.
    value: int
    in_force: int


class SwimProposalChange(BaseModel):
    """The swim's CSS proposal that stands, against the CSS in force (step A6 of stage 5).
    Only the athlete confirms a threshold."""

    part: Literal["swim_proposal"]
    rule: CssProposalRule
    sentence: Sentence
    # Seconds per 100 m, whole or half, as Settings gives the same paces.
    value: float
    in_force: float


Change = Annotated[
    BasisChange | TemplateChange | ProposalChange | RunProposalChange | SwimProposalChange,
    Field(discriminator="part"),
]


class AdaptationReportAnswer(BaseModel):
    """A weekly report as stored."""

    id: uuid.UUID
    # As stored, an instant.
    made_at: datetime
    # The methodology file the rules were read with.
    methodology_id: str
    methodology_hash: str
    # The week judged, and the Monday of the week to be made.
    week_start: date
    week_end: date
    next_week: date
    load: ReportLoad
    # In the matching's order.
    sessions: list[ReportSession]
    unplanned: list[ReportUnplanned]
    # In order: what the next week builds on, each key template's level, the FTP
    # proposal when one stands, then the run's threshold pace proposal and the swim's CSS
    # proposal when each stands.
    changes: list[Change]
    # What makes a session count towards a template's level, a fixed sentence
    # (`app.adaptation.weekly.COUNTS_SENTENCE`); null with no template's change, and in a
    # report stored before 2026-12-22, which holds none.
    what_counts: Sentence | None
    # The levels Generate would take, by template id.
    levels: dict[str, int]


# Why Planning's read has no report of the week judged now, in the order they are tried:
# no methodology chosen that is installed, the week judged never generated, or a report
# not written yet for a week that was.
PlanningNothingCase = Literal["no_methodology", "not_generated", "not_written"]

PLANNING_NOTHING: dict[PlanningNothingCase, str] = {
    "no_methodology": f"{NO_METHODOLOGY}.",
    "not_generated": f"{NOT_GENERATED}.",
    "not_written": "The week to judge was generated, and its report is not written yet.",
}

# What the report's next week is to Generate now (pick 2a of the athlete, 2026-12-18:
# the report changes nothing in a week that has begun, and says so).
PlanningNextCase = Literal["generates", "made", "begun", "passed"]

PLANNING_NEXT: dict[PlanningNextCase, str] = {
    "generates": "Generate makes the week after it now, and follows this report.",
    "made": "The week after it was generated from this report.",
    "begun": "The week after it is planned and has begun, so this report changes nothing in it.",
    "passed": (
        "The week after it is under way and was never generated, so this report changes "
        "nothing in it."
    ),
}


class PlanningNothing(BaseModel):
    """Why there is no report of the week judged now, with its fixed sentence."""

    case: PlanningNothingCase
    sentence: Sentence


class PlanningNext(BaseModel):
    """What the report's next week is to Generate now, with its fixed sentence."""

    case: PlanningNextCase
    sentence: Sentence


class AdaptationPlanning(BaseModel):
    """What Planning's block shows: the report of the week judged now and readiness."""

    # On the athlete's calendar.
    today: date
    # The newest stored report of the week judged now (`week_judged`); null when there is
    # none, and then `nothing` says why.
    report: AdaptationReportAnswer | None
    nothing: PlanningNothing | None
    # Null exactly when `report` is.
    next: PlanningNext | None
    # As the Calendar answers it (spec 8.7), worked out now and never stored.
    readiness: Readiness


class AdaptationRun(BaseModel):
    """A run of the weekly adaptation: the week's newest report, and whether this run
    stored it."""

    stored: bool
    report: AdaptationReportAnswer


def adapt_once(request: Request, athlete_id: uuid.UUID | None) -> Written | Nothing:
    """One run of the weekly adaptation for one athlete, in one transaction of its own.

    What `POST /adaptation/run` does, and what the scheduled job does (`app.api.jobs`),
    so that the two cannot drift apart. It asks nothing of Intervals.icu.
    """
    with Session(request.app.state.engine, expire_on_commit=False) as session, session.begin():
        athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
        return write_report(
            session, athlete, request.app.state.methodologies, request.app.state.clock()
        )


_NOT_THERE: dict[int | str, dict[str, Any]] = {
    404: {"description": NO_REPORT},
    422: {"description": NOT_A_MONDAY},
}


@router.get("/report", responses=_NOT_THERE)
def get_report(
    request: Request,
    week: date | None = None,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> AdaptationReportAnswer:
    """The newest report of the latest week judged that has one; with `week`, a Monday,
    the newest report of that week judged. Writes nothing."""
    if week is not None and week.isoweekday() != 1:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NOT_A_MONDAY)
    monday = (
        None
        if athlete is None
        else week
        if week is not None
        else latest_reported_week(session, athlete.id)
    )
    row = None if athlete is None or monday is None else newest_report(session, athlete.id, monday)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_REPORT)
    return answer_of(row, request.app.state.methodologies)


_NOTHING_TO_WRITE: dict[int | str, dict[str, Any]] = {
    409: {
        "description": "There is no athlete yet, no methodology is chosen, or the week to "
        "judge was not generated; the sentence says which"
    },
}


@router.post("/run", responses=_NOTHING_TO_WRITE)
def run(request: Request) -> AdaptationRun:
    """Run the weekly adaptation now, as the scheduled job does, and answer the week's
    newest report. Safe to repeat: a report the same as the newest is not stored again."""
    done = adapt_once(request, athlete_id_of(request))
    if isinstance(done, Nothing):
        raise HTTPException(status.HTTP_409_CONFLICT, NOTHING[done.case])
    return AdaptationRun(
        stored=done.stored, report=answer_of(done.row, request.app.state.methodologies)
    )


_NO_ATHLETE_YET: dict[int | str, dict[str, Any]] = {
    409: {"description": NO_ATHLETE},
}


@router.get("/planning", responses=_NO_ATHLETE_YET)
def get_planning(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> AdaptationPlanning:
    """The newest report of the week judged now, or why there is none; what its next week
    is to Generate now; and readiness. Writes nothing, and reads no weekly rule."""
    if athlete is None:
        raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
    today = today_of(athlete, request.app.state.clock())
    week = week_judged(today)
    row = newest_report(session, athlete.id, week.first_day)
    nothing: PlanningNothing | None = None
    after: PlanningNext | None = None
    report: AdaptationReportAnswer | None = None
    if row is None:
        case = _nothing_of(session, athlete.id, request.app.state.methodologies, week.first_day)
        nothing = PlanningNothing(case=case, sentence=PLANNING_NOTHING[case])
    else:
        report = answer_of(row, request.app.state.methodologies)
        found = _next_of(session, athlete.id, row.id, report.next_week, today)
        after = PlanningNext(case=found, sentence=PLANNING_NEXT[found])
    return AdaptationPlanning(
        today=today,
        report=report,
        nothing=nothing,
        next=after,
        readiness=readiness_on(session, athlete.id, today),
    )


def _nothing_of(
    session: Session,
    athlete_id: uuid.UUID,
    installed: Mapping[str, LoadedMethodology],
    monday: date,
) -> PlanningNothingCase:
    """Why the week judged from `monday` has no report, as a run tries it."""
    if standing(stored_choice(session, athlete_id), installed).chosen is None:
        return "no_methodology"
    if newest_plan_of_week(session, athlete_id, monday) is None:
        return "not_generated"
    return "not_written"


def _next_of(
    session: Session, athlete_id: uuid.UUID, report_id: uuid.UUID, monday: date, today: date
) -> PlanningNextCase:
    """What the week from `monday`, the report's next week, is to Generate on `today`.

    Made when its newest plan confirmed this report; else generates when it is the week
    Generate makes now (`next_week`); else begun when it is planned, passed when not.
    """
    plan = newest_plan_of_week(session, athlete_id, monday)
    if plan is not None and report_confirmed(plan.parameters) == report_id:
        return "made"
    if next_week(today, planned_mondays(session, athlete_id)).first_day == monday:
        return "generates"
    return "begun" if plan is not None else "passed"


def answer_of(
    row: AdaptationReport, installed: Mapping[str, LoadedMethodology]
) -> AdaptationReportAnswer:
    """A stored report as the routes answer it: its content as stored, sentences included,
    a start written "HH:MM", the week's last day beside its Monday, and each template's
    name from the methodology file it names, when `installed` holds it under its hash."""
    content = row.content
    # Refuses a report of a shape this code does not read.
    report = report_from_json(content)
    loaded = installed.get(row.methodology_id)
    if loaded is not None and loaded.sha256 != row.methodology_hash:
        loaded = None
    return AdaptationReportAnswer.model_validate(
        {
            "id": row.id,
            # In UTC, so that a report just stored and the same report read back are
            # answered alike, whatever the database session's time zone.
            "made_at": row.made_at.astimezone(UTC),
            "methodology_id": row.methodology_id,
            "methodology_hash": row.methodology_hash,
            "week_start": report.week.first_day,
            "week_end": report.week.last_day,
            "next_week": report.next_monday,
            "load": content["load"],
            "sessions": [
                {**one, "start": clock_text(time.fromisoformat(one["start"]))}
                for one in content["sessions"]
            ],
            "unplanned": content["unplanned"],
            "changes": [
                one
                if one["part"] != "template"
                else {**one, "name": template_name(loaded, one["template_id"])}
                for one in content["changes"]
            ],
            "what_counts": content.get("what_counts"),
            "levels": content["levels"],
        }
    )
