"""The weekly adaptation report, pure (spec 13.3; step 6 of stage 4).

No database, no clock, no I/O. The store (`app.adaptation.store`) hands in the matching
of the week judged, what a planned session's row adds (its title and template id), and
the weekly rules of the week to be made (`app.adaptation.weekly.Adaptation`); `build`
answers one value, `Report`, which `report_to_json` writes and `report_from_json` reads
back.

A report adds no number of its own: every number in it is one the matching or the
rules already answer. It adds no sentence of its own either: each change carries its
rule's id and that rule's one fixed sentence, as `app.adaptation.weekly` words it.
Readiness is not in it: the weekly rules do not read it (ruling 5 of the checker,
approved with the plan of step 6).

The week judged is decided here and nowhere else (`week_judged`, ruling 1 of the
checker, approved with the plan): the latest week whose Sunday is the athlete's today
or earlier. On a Sunday it is the week that holds today; from Monday to Saturday, the
week before. The week to be made is the one after it. So a run on Sunday night and a
run on Monday morning judge the same week, whatever the hour of the schedule in UTC.

Reports are kept as plans are (ruling 4): the store adds one only when what it would
store differs from the newest report of the same week judged, by `same_report`. When
a report was made is not part of what is compared.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Any, cast

from app.adaptation.matching import ActivityMatch, MatchClass, Matching
from app.adaptation.weekly import (
    COUNTS_SENTENCE,
    PROPOSAL_RULE_OF,
    PROPOSAL_SENTENCES,
    Adaptation,
    Basis,
    BasisRule,
    CssProposal,
    LevelRule,
    LoadUnjudged,
    LoadVerdict,
    Outcome,
    PaceProposal,
    Proposal,
    RunSession,
    TemplateLevel,
    WeekLoad,
)
from app.athlete.ftp import Basis as FtpBasis
from app.athlete.week import DAYS_IN_A_WEEK, Week, week_of

# The estimate a stored proposal rests on, by its rule (`PROPOSAL_RULE_OF` turned round). A
# report stored before step A5 of stage 5 holds `proposal_stands`: the 20-minute estimate,
# the only one there was, so the shape did not change.
_BASIS_OF_RULE: Mapping[str, FtpBasis] = {rule: basis for basis, rule in PROPOSAL_RULE_OF.items()}

# The shape of a report as stored. A report of another shape is never the same as one
# built now (`same_report`).
SHAPE = 1


def week_judged(today: date) -> Week:
    """The week a report judges on the athlete's `today`: the latest week whose Sunday is
    `today` or earlier (ruling 1). The week to be made is the week after it."""
    this_week = week_of(today)
    if today == this_week.last_day:
        return this_week
    return week_of(this_week.first_day - timedelta(days=DAYS_IN_A_WEEK))


@dataclass(frozen=True)
class SessionRow:
    """What a planned session's row adds to the matching: its title and template id (none
    for a session the coach wrote)."""

    title: str
    template_id: str | None


@dataclass(frozen=True)
class Carried:
    """The activity that carried a planned session out, as the matching paired them."""

    id: uuid.UUID
    day: date
    # Its seconds and the load it brings, None when it has none.
    seconds: int | None
    load: float | None
    # The activity's over the session's; None as the matching leaves them.
    time_ratio: float | None
    load_ratio: float | None
    # Whether it was on the day before or after the session's.
    adjacent: bool


@dataclass(frozen=True)
class ReportSession:
    """A planned session of the week judged, and what was done of it."""

    id: uuid.UUID
    day: date
    start: time
    sport: str
    title: str
    template_id: str | None
    key: bool
    seconds: int
    load: float
    # The matching's class; None while it has none yet.
    kind: MatchClass | None
    done: Carried | None


@dataclass(frozen=True)
class Unplanned:
    """An activity of the week judged that no session planned."""

    id: uuid.UUID
    day: date
    sport: str
    seconds: int | None
    load: float | None


@dataclass(frozen=True)
class Report:
    """The weekly report: the week judged, its load, what was planned and done, the
    changes, and the levels Generate would take."""

    week: Week
    # The Monday of the week to be made, the week after `week`.
    next_monday: date
    # The week's load as the rules judge it.
    load: WeekLoad
    # Every planned session of the week the matching answers, in its order.
    sessions: tuple[ReportSession, ...]
    unplanned: tuple[Unplanned, ...]
    # The changes, in their order: what the next week builds on, each key template's
    # level, the FTP proposal when one stands, then the run's threshold pace proposal
    # and the swim's CSS proposal when each stands (step A6 of stage 5).
    basis: Basis
    templates: tuple[TemplateLevel, ...]
    proposal: Proposal | None
    # `Adaptation.levels()`, by template id.
    levels: Mapping[str, int]
    run_proposal: PaceProposal | None = None
    swim_proposal: CssProposal | None = None


def build(
    week: Week,
    matching: Matching,
    rows: Mapping[uuid.UUID, SessionRow],
    adaptation: Adaptation,
) -> Report:
    """The report of the week judged, `week`.

    `matching` holds the week and the day either side of it, so that an activity paired
    on an adjacent day across the week's edge is found; only the sessions and the
    unplanned activities of `week` are answered. `rows` holds each of those sessions'
    rows by id; `adaptation` is the rules of the week to be made, the week after.

    Raises ValueError when `week` is not a week, the rules are of another week, a row
    is missing, or the matching lacks the activity of a pair.
    """
    if week != week_of(week.first_day):
        raise ValueError("a week runs from a Monday to the Sunday after it")
    next_monday = week.last_day + timedelta(days=1)
    if adaptation.week.first_day != next_monday or adaptation.load.week != week:
        raise ValueError("the rules are of the week after the week judged")
    activities: dict[uuid.UUID, ActivityMatch] = {one.done.id: one for one in matching.activities}
    sessions = []
    for one in matching.sessions:
        planned = one.planned
        if not week.first_day <= planned.day <= week.last_day:
            continue
        row = rows.get(planned.id)
        if row is None:
            raise ValueError("a planned session of the week has no row")
        carried = None
        if one.pair is not None:
            activity = activities.get(one.pair.done_id)
            if activity is None:
                raise ValueError("the matching does not hold the activity of a pair")
            carried = Carried(
                id=activity.done.id,
                day=activity.done.day,
                seconds=activity.done.seconds,
                load=activity.done.load,
                time_ratio=one.pair.time_ratio,
                load_ratio=one.pair.load_ratio,
                adjacent=one.pair.adjacent,
            )
        sessions.append(
            ReportSession(
                id=planned.id,
                day=planned.day,
                start=planned.start,
                sport=planned.sport,
                title=row.title,
                template_id=row.template_id,
                key=planned.key,
                seconds=planned.seconds,
                load=planned.load,
                kind=one.kind,
                done=carried,
            )
        )
    unplanned = tuple(
        Unplanned(
            id=one.done.id,
            day=one.done.day,
            sport=one.done.sport,
            seconds=one.done.seconds,
            load=one.done.load,
        )
        for one in matching.activities
        if one.unplanned and week.first_day <= one.done.day <= week.last_day
    )
    return Report(
        week=week,
        next_monday=next_monday,
        load=adaptation.load,
        sessions=tuple(sessions),
        unplanned=unplanned,
        basis=adaptation.basis,
        templates=adaptation.templates,
        proposal=adaptation.proposal,
        levels=adaptation.levels(),
        run_proposal=adaptation.run_proposal,
        swim_proposal=adaptation.swim_proposal,
    )


# --- as stored ------------------------------------------------------------------------------


def report_to_json(report: Report) -> dict[str, Any]:
    """The report as stored: plain JSON, days and ids as text, a start as "HH:MM:SS".

    Each change is `{"part", "rule", "sentence", ...its facts}`, in the order of
    `Report`'s changes; each proposal is a change only when it stands. A report with no
    run or swim proposal is stored as it was before step A6 of stage 5, so the shape
    did not change. `what_counts`, the sentence of what makes a session count, is there
    only with a template's change; a report stored before 2026-12-22 has none.
    """
    changes: list[dict[str, Any]] = [
        {
            "part": "basis",
            "rule": report.basis.rule,
            "sentence": report.basis.sentence,
            "reference_load": report.basis.reference_load,
            "reference_monday": report.basis.reference_monday.isoformat(),
            "raise_held": report.basis.raise_held,
        }
    ]
    changes.extend(
        {
            "part": "template",
            "rule": one.rule,
            "sentence": one.sentence,
            "template_id": one.template_id,
            "level": one.level,
            "after": one.after,
            "counted": one.counted,
            "needed": one.needed,
            "run": [
                {"id": str(session.id), "day": session.day.isoformat(), "outcome": session.outcome}
                for session in one.run
            ],
        }
        for one in report.templates
    )
    if report.proposal is not None:
        changes.append(
            {
                "part": "proposal",
                "rule": report.proposal.rule,
                "sentence": PROPOSAL_SENTENCES[report.proposal.rule],
                "value": report.proposal.value,
                "in_force": report.proposal.in_force,
            }
        )
    if report.run_proposal is not None:
        changes.append(
            {
                "part": "run_proposal",
                "rule": report.run_proposal.rule,
                "sentence": report.run_proposal.sentence,
                "value": report.run_proposal.value,
                "in_force": report.run_proposal.in_force,
            }
        )
    if report.swim_proposal is not None:
        changes.append(
            {
                "part": "swim_proposal",
                "rule": report.swim_proposal.rule,
                "sentence": report.swim_proposal.sentence,
                "value": report.swim_proposal.value,
                "in_force": report.swim_proposal.in_force,
            }
        )
    load = report.load
    what_counts = {"what_counts": COUNTS_SENTENCE} if report.templates else {}
    return {
        "shape": SHAPE,
        "week": report.week.first_day.isoformat(),
        "next_week": report.next_monday.isoformat(),
        "load": {
            "target": load.target,
            "done": load.done,
            "ratio": load.ratio,
            "verdict": load.verdict,
            "unjudged": load.unjudged,
        },
        "sessions": [_session_to_json(one) for one in report.sessions],
        "unplanned": [
            {
                "id": str(one.id),
                "day": one.day.isoformat(),
                "sport": one.sport,
                "seconds": one.seconds,
                "load": one.load,
            }
            for one in report.unplanned
        ],
        "changes": changes,
        **what_counts,
        "levels": dict(sorted(report.levels.items())),
    }


def _session_to_json(one: ReportSession) -> dict[str, Any]:
    done = one.done
    return {
        "id": str(one.id),
        "day": one.day.isoformat(),
        "start": one.start.isoformat(),
        "sport": one.sport,
        "title": one.title,
        "template_id": one.template_id,
        "key": one.key,
        "seconds": one.seconds,
        "load": one.load,
        "kind": one.kind,
        "done": None
        if done is None
        else {
            "id": str(done.id),
            "day": done.day.isoformat(),
            "seconds": done.seconds,
            "load": done.load,
            "time_ratio": done.time_ratio,
            "load_ratio": done.load_ratio,
            "adjacent": done.adjacent,
        },
    }


class UnknownShape(ValueError):
    """A stored report of a shape this code does not read."""


def report_from_json(stored: Mapping[str, Any]) -> Report:
    """A report as `report_to_json` stored it. Raises `UnknownShape` for another shape."""
    if stored.get("shape") != SHAPE:
        raise UnknownShape("a stored report of another shape")
    week = week_of(date.fromisoformat(stored["week"]))
    load = stored["load"]
    basis: Basis | None = None
    templates: list[TemplateLevel] = []
    proposal: Proposal | None = None
    run_proposal: PaceProposal | None = None
    swim_proposal: CssProposal | None = None
    for change in stored["changes"]:
        part = change["part"]
        if part == "basis":
            basis = Basis(
                reference_load=change["reference_load"],
                reference_monday=date.fromisoformat(change["reference_monday"]),
                raise_held=change["raise_held"],
                rule=cast(BasisRule, change["rule"]),
            )
        elif part == "template":
            templates.append(
                TemplateLevel(
                    template_id=change["template_id"],
                    level=change["level"],
                    run=tuple(
                        RunSession(
                            id=uuid.UUID(one["id"]),
                            day=date.fromisoformat(one["day"]),
                            outcome=cast(Outcome, one["outcome"]),
                        )
                        for one in change["run"]
                    ),
                    counted=change["counted"],
                    needed=change["needed"],
                    after=change["after"],
                    rule=cast(LevelRule, change["rule"]),
                )
            )
        elif part == "proposal":
            rests_on = _BASIS_OF_RULE.get(change["rule"])
            if rests_on is None:
                raise UnknownShape("a stored proposal of no known rule")
            proposal = Proposal(value=change["value"], in_force=change["in_force"], basis=rests_on)
        elif part == "run_proposal":
            if change["rule"] != "pace_proposal_stands":
                raise UnknownShape("a stored proposal of no known rule")
            run_proposal = PaceProposal(value=change["value"], in_force=change["in_force"])
        elif part == "swim_proposal":
            if change["rule"] != "css_proposal_stands":
                raise UnknownShape("a stored proposal of no known rule")
            swim_proposal = CssProposal(value=change["value"], in_force=change["in_force"])
        else:
            raise UnknownShape("a stored change of no known part")
    if basis is None:
        raise UnknownShape("a stored report with no basis")
    return Report(
        week=week,
        next_monday=date.fromisoformat(stored["next_week"]),
        load=WeekLoad(
            week=week,
            target=load["target"],
            done=load["done"],
            ratio=load["ratio"],
            verdict=cast(LoadVerdict | None, load["verdict"]),
            unjudged=cast(LoadUnjudged | None, load["unjudged"]),
        ),
        sessions=tuple(_session_from_json(one) for one in stored["sessions"]),
        unplanned=tuple(
            Unplanned(
                id=uuid.UUID(one["id"]),
                day=date.fromisoformat(one["day"]),
                sport=one["sport"],
                seconds=one["seconds"],
                load=one["load"],
            )
            for one in stored["unplanned"]
        ),
        basis=basis,
        templates=tuple(templates),
        proposal=proposal,
        levels=dict(stored["levels"]),
        run_proposal=run_proposal,
        swim_proposal=swim_proposal,
    )


def _session_from_json(one: Mapping[str, Any]) -> ReportSession:
    done = one["done"]
    return ReportSession(
        id=uuid.UUID(one["id"]),
        day=date.fromisoformat(one["day"]),
        start=time.fromisoformat(one["start"]),
        sport=one["sport"],
        title=one["title"],
        template_id=one["template_id"],
        key=one["key"],
        seconds=one["seconds"],
        load=one["load"],
        kind=cast(MatchClass | None, one["kind"]),
        done=None
        if done is None
        else Carried(
            id=uuid.UUID(done["id"]),
            day=date.fromisoformat(done["day"]),
            seconds=done["seconds"],
            load=done["load"],
            time_ratio=done["time_ratio"],
            load_ratio=done["load_ratio"],
            adjacent=done["adjacent"],
        ),
    )


def same_report(stored: Mapping[str, Any], report: Report) -> bool:
    """Whether a stored report's content is the one `report` would store (ruling 4).

    Compared as JSON, sentences included, so a report whose sentence changed with the
    code is a report that differs. A stored report of another shape is never the same.
    Numbers compare by value: a load stored as 50 is the load 50.0.
    """
    return stored.get("shape") == SHAPE and dict(stored) == report_to_json(report)
