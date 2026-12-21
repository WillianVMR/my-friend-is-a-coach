"""The tool `get_adaptation_report`: a weekly report as stored (spec 13.3, 15.3; step 10 of
stage 4).

Read as `GET /adaptation/report` reads it: the newest report of the week judged named by
its Monday, or with none named the newest report of the latest week judged that has one
(`app.adaptation.store`), answered by the route's own function (`answer_of`). Its fields
are selected and renamed: a threshold proposal's watts, or a pace's seconds per km or per
100 m, are put in fields that say so, the
levels are a list rather than an object keyed by template id, and the report's own id and
the hash of the methodology file are not given. Nothing is worked out. Only the athlete of
the conversation's reports are read.
"""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.adaptation.matching import MatchClass
from app.adaptation.store import latest_reported_week, newest_report
from app.adaptation.weekly import (
    BasisRule,
    CssProposalRule,
    LevelRule,
    LoadUnjudged,
    LoadVerdict,
    Outcome,
    PaceProposalRule,
)
from app.api.adaptation import (
    NO_REPORT,
    NOT_A_MONDAY,
    AdaptationReportAnswer,
    BasisChange,
    ProposalChange,
    RunProposalChange,
    SwimProposalChange,
    TemplateChange,
    answer_of,
)
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import the_athlete


class ReportArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week: date | None = Field(
        description=(
            "The Monday of the week judged, as YYYY-MM-DD; null for the newest report of the"
            " latest week judged that has one."
        )
    )


class ReportLoad(BaseModel):
    """The week's load against its target, as the weekly rules judged it."""

    target: float | None
    done: float | None
    # done over target; null when either is missing.
    ratio: float | None
    # below, within or above; exactly one of verdict and unjudged is set.
    verdict: LoadVerdict | None
    # Why the load was not judged.
    unjudged: LoadUnjudged | None


class ReportCarried(BaseModel):
    """The activity that carried a planned session out."""

    # Its id, for get_activity.
    activity_id: uuid.UUID
    day: date
    seconds: int | None
    load: float | None
    # The activity's over the session's.
    time_ratio: float | None
    load_ratio: float | None
    # On the day before or after the session's.
    adjacent: bool


class ReportSession(BaseModel):
    """A planned session of the week judged, and what was done of it."""

    # Its id, for get_planned_session while its week is the newest plan's.
    id: uuid.UUID
    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    sport: str
    title: str
    # Null for a session you wrote.
    template_id: str | None
    key: bool
    seconds: int
    load: float
    # done_as_planned, partial, exceeded or missed; null while it has none.
    kind: MatchClass | None
    done: ReportCarried | None


class ReportUnplanned(BaseModel):
    """An activity of the week judged that no session planned."""

    activity_id: uuid.UUID
    day: date
    sport: str
    seconds: int | None
    load: float | None


class ReportBasis(BaseModel):
    """What the next week builds on."""

    part: Literal["basis"]
    rule: BasisRule
    # The rule's fixed sentence.
    sentence: str
    reference_load: float
    reference_monday: date
    raise_held: bool


class ReportRunEntry(BaseModel):
    """A session of a key template's run, with its outcome."""

    session_id: uuid.UUID
    day: date
    outcome: Outcome


class ReportTemplate(BaseModel):
    """A key template's level now and after."""

    part: Literal["template"]
    rule: LevelRule
    sentence: str
    template_id: str
    # The template's name as the methodology file gives it, copied from the route's
    # answer; null when that file is no longer installed.
    name: str | None
    # Indexes of its levels, from 0.
    level: int
    after: int
    # Sessions at this level that counted, and how many it needs.
    counted: int
    needed: int
    # Oldest first.
    run: list[ReportRunEntry]


class ReportProposal(BaseModel):
    """The bike's FTP proposal that stands. Only the athlete confirms a threshold."""

    part: Literal["proposal"]
    # Which estimate it rests on: proposal_stands the best 20 minutes,
    # shorter_proposal_stands the efforts from 3 to 15 minutes.
    rule: Literal["proposal_stands", "shorter_proposal_stands"]
    sentence: str
    value_watts: int
    in_force_watts: float


class ReportRunProposal(BaseModel):
    """The run's threshold pace proposal that stands. Only the athlete confirms a threshold."""

    part: Literal["run_proposal"]
    rule: PaceProposalRule
    sentence: str
    # Whole seconds per kilometre.
    pace_s_per_km: int
    in_force_s_per_km: int


class ReportSwimProposal(BaseModel):
    """The swim's CSS proposal that stands. Only the athlete confirms a threshold."""

    part: Literal["swim_proposal"]
    rule: CssProposalRule
    sentence: str
    # Seconds per 100 m, whole or half.
    css_s_per_100m: float
    in_force_s_per_100m: float


ReportChange = (
    ReportBasis | ReportTemplate | ReportProposal | ReportRunProposal | ReportSwimProposal
)


class ReportLevel(BaseModel):
    """The level Generate would take for a key template."""

    template_id: str
    level: int


class AdaptationReportResult(BaseModel):
    # When the report was stored, in UTC.
    made_at: datetime
    # The methodology the rules were read with.
    methodology_id: str
    # The week judged, and the Monday of the week to be made.
    week_start: date
    week_end: date
    next_week: date
    load: ReportLoad
    # In the matching's order.
    sessions: list[ReportSession]
    unplanned: list[ReportUnplanned]
    # In order: what the next week builds on, each key template's level, the FTP proposal
    # when one stands, then the run's threshold pace proposal and the swim's CSS proposal
    # when each stands.
    changes: list[ReportChange]
    levels: list[ReportLevel]


def get_adaptation_report(
    context: ToolContext, arguments: ReportArguments
) -> AdaptationReportResult:
    the_athlete(context)
    week = arguments.week
    if week is not None and week.isoweekday() != 1:
        raise ToolRefusal(NOT_A_MONDAY)
    monday = week if week is not None else latest_reported_week(context.session, context.athlete_id)
    row = None if monday is None else newest_report(context.session, context.athlete_id, monday)
    if row is None:
        raise ToolRefusal(NO_REPORT)
    return _result(answer_of(row, context.methodologies))


def _result(answer: AdaptationReportAnswer) -> AdaptationReportResult:
    load = answer.load
    return AdaptationReportResult(
        made_at=answer.made_at,
        methodology_id=answer.methodology_id,
        week_start=answer.week_start,
        week_end=answer.week_end,
        next_week=answer.next_week,
        load=ReportLoad(
            target=load.target,
            done=load.done,
            ratio=load.ratio,
            verdict=load.verdict,
            unjudged=load.unjudged,
        ),
        sessions=[
            ReportSession(
                id=one.id,
                day=one.day,
                start=one.start,
                sport=one.sport,
                title=one.title,
                template_id=one.template_id,
                key=one.key,
                seconds=one.seconds,
                load=one.load,
                kind=one.kind,
                done=None
                if one.done is None
                else ReportCarried(
                    activity_id=one.done.id,
                    day=one.done.day,
                    seconds=one.done.seconds,
                    load=one.done.load,
                    time_ratio=one.done.time_ratio,
                    load_ratio=one.done.load_ratio,
                    adjacent=one.done.adjacent,
                ),
            )
            for one in answer.sessions
        ],
        unplanned=[
            ReportUnplanned(
                activity_id=one.id, day=one.day, sport=one.sport, seconds=one.seconds, load=one.load
            )
            for one in answer.unplanned
        ],
        changes=[_change(one) for one in answer.changes],
        levels=[ReportLevel(template_id=key, level=value) for key, value in answer.levels.items()],
    )


def _change(
    one: BasisChange | TemplateChange | ProposalChange | RunProposalChange | SwimProposalChange,
) -> ReportChange:
    if isinstance(one, BasisChange):
        return ReportBasis(
            part=one.part,
            rule=one.rule,
            sentence=one.sentence,
            reference_load=one.reference_load,
            reference_monday=one.reference_monday,
            raise_held=one.raise_held,
        )
    if isinstance(one, TemplateChange):
        return ReportTemplate(
            part=one.part,
            rule=one.rule,
            sentence=one.sentence,
            template_id=one.template_id,
            name=one.name,
            level=one.level,
            after=one.after,
            counted=one.counted,
            needed=one.needed,
            run=[
                ReportRunEntry(session_id=entry.id, day=entry.day, outcome=entry.outcome)
                for entry in one.run
            ],
        )
    if isinstance(one, RunProposalChange):
        return ReportRunProposal(
            part=one.part,
            rule=one.rule,
            sentence=one.sentence,
            pace_s_per_km=one.value,
            in_force_s_per_km=one.in_force,
        )
    if isinstance(one, SwimProposalChange):
        return ReportSwimProposal(
            part=one.part,
            rule=one.rule,
            sentence=one.sentence,
            css_s_per_100m=one.value,
            in_force_s_per_100m=one.in_force,
        )
    return ReportProposal(
        part=one.part,
        rule=one.rule,
        sentence=one.sentence,
        value_watts=one.value,
        in_force_watts=one.in_force,
    )


GET_ADAPTATION_REPORT = Tool(
    name="get_adaptation_report",
    description=(
        "A weekly adaptation report as stored: the week judged, its load against its target"
        " with the ratio and the verdict, each planned session with its class (done as"
        " planned, partial, exceeded or missed) and the activity that carried it out with"
        " its ratios, the activities no session planned, the changes for the next week each"
        " with its rule and the rule's fixed sentence (what the next week builds on, each key"
        " template's name, null when its file is gone, and its level now and after with the"
        " sessions that counted, and the FTP, threshold pace and CSS proposals that"
        " stand), and the level Generate would take for each key template. Call it"
        " when the athlete asks how a past week went or what the report says. The argument"
        " `week` is the Monday of the week judged, as YYYY-MM-DD, or null for the newest"
        " report."
    ),
    arguments=ReportArguments,
    label="Reading the weekly report",
    run=get_adaptation_report,
)
