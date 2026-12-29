"""The weekly adaptation rules (spec 13.2; step 5 of stage 4).

Pure: no database, no clock, no I/O. The read (`app.adaptation.reads.adaptation`)
hands in what was planned and done, and `adapt` answers, for a week to be made, four
parts: the load of the week before judged against its target, what the next week
builds on, each key template's level, and the threshold proposals that stand. Every number
of the rules is a constant here and nowhere else, and every rule has an id from a
closed list with one fixed sentence beside it. A sentence holds no number worked out
from the athlete's data; the facts are fields.

Since step 7 of stage 4 Generate uses these rules: `week_reading` in
`app/planner/store.py` takes the levels and the raise held from them.

The picks are the athlete's, made with the step's plan on 2026-12-16; the rulings are
the checker's, approved with it.

1. **The week's load.** The week judged is the week before the week to be made. Its
   target is the stored target of its newest plan (`PlanWeek.target_load`, ruling 2);
   what was done is the `math.fsum` of the planned sports' loads done on its seven
   days, the series `reference_load` reads, never a planned load. Below `BELOW` of
   the target is `below`, above `ABOVE` is `above`, both ends within. No verdict when
   the week was not generated, when its target is 0, or when the series does not yet
   hold its Sunday, in that order.
2. **What the next week builds on.** The reference load exactly as `reference_load`
   gives it, with the Monday of the week it comes from. Below 85% changes no number:
   the reference load is already counted from what was done (ruling 1). Above 115%
   holds the raise for one week (pick 1a): the next build week aims at what was done;
   the ramp and the ceiling still cut, and a recovery or a taper week is unchanged.
   That is step 7's to apply: here it is `raise_held`.
3. **Each key template's level.** For each key template of the methodology that has
   levels and a ladder, and of which the history holds a key session that stands: the
   level it stands at, read as `levels_last_planned` reads it and taken as `level_of`
   takes it (`standing_level`); its run, the trailing sessions that stand at that
   level, cut to the `RUN_WEEKS` weeks before the week to be made
   (ruling 10); each session's outcome (`outcome_of`); and the level after,
   `Ladder.level_after` itself with the outcomes of the sessions judged, whatever a
   file says (ruling 4). A session counts when it was done as planned or exceeded, unless
   it went over its heart rate ceiling, most of its work was below its range, or the
   athlete rated its effort at or above `EFFORT_HOLDS` (pick 8 of the check-in). A level
   never goes down (ruling 3).
4. **The proposal.** The bike's FTP proposal that stands, handed in (ruling 9). Since
   step A6 of stage 5 the run's threshold pace proposal and the swim's CSS proposal too,
   each handed in, each only when it stands against a threshold in force (pick A).

The weekly rules do not read readiness (ruling 7).
"""

import math
import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Literal

from app.adaptation.matching import MatchClass
from app.adaptation.measured import Channel
from app.athlete.check_in import EFFORT_MAX
from app.athlete.ftp import Basis as FtpBasis
from app.athlete.week import DAYS_IN_A_WEEK, Week, week_of
from app.methodology.loader import LoadedMethodology
from app.methodology.primitives import Ladder
from app.methodology.schema import PHASE_NAMES
from app.planner.reads import reference_week

# A week's load below this share of its target is below (spec 13.2), the end within.
BELOW = 0.85
# Above this share it is above (spec 13.2), the end within.
ABOVE = 1.15
# A key session holds its template's level when more than this share of the work found
# on its recording was below the target range, on power or pace (pick 2a, decided by the
# athlete on 2026-12-16; it rests on no source).
BELOW_RANGE_HOLDS = 0.5
# A key session does not count towards its template's next level when the athlete rated its
# effort at or above this, of the check-in's scale of 1 to 10 (pick 8 of the check-in's plan,
# decided by the athlete on 2026-12-29; it rests on no source).
EFFORT_HOLDS = 9
# A template's run is read over the 12 weeks before the week to be made: weeks of the
# calendar, the Monday 84 days before it included (ruling 10 of the checker, told to the
# athlete on 2026-12-16).
RUN_WEEKS = 12

# The channels pick 2a reads: heart rate lags (R296) and is left out.
_BELOW_RANGE_CHANNELS: frozenset[Channel] = frozenset({"power", "pace"})


def _percent(share: float) -> str:
    return f"{round(share * 100)}%"


# The efforts that hold, in words: right only while they are the scale's last two.
HOLDING_EFFORTS = f"{EFFORT_HOLDS} or {EFFORT_MAX}"


# --- 1. the week's load ---------------------------------------------------------------------

LoadVerdict = Literal["below", "within", "above"]
# Why the week before has no verdict, in the order they are tried.
LoadUnjudged = Literal["not_generated", "no_target", "series_short"]

LOAD_UNJUDGED: Mapping[LoadUnjudged, str] = {
    "not_generated": "The week before was not generated, so its load has no target to judge.",
    "no_target": "The week before had no load to aim at, so its load is not judged.",
    "series_short": (
        "The load series does not reach the Sunday of the week before yet, so its load is not "
        "judged."
    ),
}


@dataclass(frozen=True)
class WeekLoad:
    """The load of the week judged, against its target."""

    # The week judged: the week before the week to be made.
    week: Week
    # The stored target of its newest plan; None when it was not generated.
    target: float | None
    # What was done on its seven days; None while the series does not hold its Sunday.
    done: float | None
    # `done / target`; None when either is missing or the target is 0.
    ratio: float | None
    # Exactly one of the two.
    verdict: LoadVerdict | None
    unjudged: LoadUnjudged | None


def week_load(
    week: Week,
    *,
    target: float | None,
    done: Mapping[date, float],
    series_last_day: date | None,
) -> WeekLoad:
    """The load of the week judged, `week`, against its target (rule 1).

    `target` is the stored target of its newest plan, None when it was not generated;
    `done` the planned sports' loads done by day (`app.planner.reads.loads_done`), and
    `series_last_day` the last day of the series.
    """
    if week != week_of(week.first_day):
        raise ValueError("a week runs from a Monday to the Sunday after it")
    held = series_last_day is not None and series_last_day >= week.last_day
    found = math.fsum(done.get(day, 0.0) for day in week.days) if held else None
    unjudged: LoadUnjudged | None = None
    if target is None:
        unjudged = "not_generated"
    elif target == 0:
        unjudged = "no_target"
    elif found is None:
        unjudged = "series_short"
    ratio = None if target is None or target == 0 or found is None else found / target
    verdict: LoadVerdict | None = None
    if ratio is not None:
        verdict = "below" if ratio < BELOW else "above" if ratio > ABOVE else "within"
    return WeekLoad(
        week=week, target=target, done=found, ratio=ratio, verdict=verdict, unjudged=unjudged
    )


# --- 2. what the next week builds on --------------------------------------------------------

BasisRule = Literal["builds_on_done", "builds_as_planned", "raise_held", "load_not_judged"]

# The words are of the plain-words pass of 2026-12-22. The report shows each after the
# reference load and its week, which need not be the week before; "Made from" shows
# `raise_held` alone.
BASIS_SENTENCES: Mapping[BasisRule, str] = {
    "builds_on_done": (
        f"The week before was below {_percent(BELOW)} of its target. Nothing is added to catch "
        "up: every week starts from the load done."
    ),
    "builds_as_planned": (
        f"The week before was between {_percent(BELOW)} and {_percent(ABOVE)} of its target, so "
        "the next week's load is worked out as usual."
    ),
    "raise_held": (
        f"The week before was above {_percent(ABOVE)} of its target, so a build week right after "
        "it aims at the load already done, with no raise for that one week."
    ),
    "load_not_judged": (
        "The load of the week before is not judged, so the next week's load is worked out as usual."
    ),
}

_BASIS_OF: Mapping[LoadVerdict | None, BasisRule] = {
    "below": "builds_on_done",
    "within": "builds_as_planned",
    "above": "raise_held",
    None: "load_not_judged",
}


@dataclass(frozen=True)
class Basis:
    """What the next week builds on."""

    # `reference_load`'s answer, and the Monday of the week it comes from.
    reference_load: float
    reference_monday: date
    # True only after a week judged `above` (pick 1a).
    raise_held: bool
    rule: BasisRule

    @property
    def sentence(self) -> str:
        return BASIS_SENTENCES[self.rule]


# --- 3. each key template's level -----------------------------------------------------------

# A session's outcome, in the order of precedence they are tried.
Outcome = Literal[
    "missed",
    "partial",
    "over_ceiling",
    "below_range",
    "rated_hard",
    "done",
    "exceeded",
    "not_judged",
]

# Whether each outcome counts as completed for the ladder; None for one left out.
OUTCOME_COUNTS: Mapping[Outcome, bool | None] = {
    "missed": False,
    "partial": False,
    "over_ceiling": False,
    "below_range": False,
    "rated_hard": False,
    "done": True,
    "exceeded": True,
    "not_judged": None,
}

OUTCOME_SENTENCES: Mapping[Outcome, str] = {
    "missed": "Missed: it does not count, and the level holds.",
    "partial": "Done in part: it does not count, and the level holds.",
    "over_ceiling": "Over the heart rate ceiling: it does not count.",
    "below_range": (
        f"More than {_percent(BELOW_RANGE_HOLDS)} of the work found was below its target: "
        "it does not count."
    ),
    "rated_hard": f"Rated {HOLDING_EFFORTS} for effort: it does not count.",
    "done": "Done as planned: it counts.",
    "exceeded": "Done above what was planned: it counts.",
    "not_judged": "Not judged yet: it is left out.",
}

LevelRule = Literal["advances", "holds", "at_top"]

# The words are of the plain-words pass of 2026-12-22. What counts is `OUTCOME_COUNTS`.
LEVEL_SENTENCES: Mapping[LevelRule, str] = {
    "advances": "Enough sessions at this level count, so the level goes up by one.",
    "holds": "The level stays the same until enough sessions count.",
    "at_top": "This is the top level, so the level stays the same.",
}

# What makes a session count towards a level, as `outcome_of` and `OUTCOME_COUNTS` decide
# it: said once in a report that holds a template's level, not in each level's sentence.
COUNTS_SENTENCE = (
    "A session counts when it was done as planned or exceeded, unless most of its work was "
    "below target, it went over its heart rate ceiling or you rated its effort "
    f"{HOLDING_EFFORTS}."
)

# What the page of a workout says of an effort that keeps its session from counting
# (`app.adaptation.reads.effort_holds_a_level`).
EFFORT_SENTENCE = (
    f"Rated {HOLDING_EFFORTS} for effort, so this session does not count towards the next level."
)


@dataclass(frozen=True)
class Climb:
    """What a key template climbs through: how many levels it has, and its ladder."""

    levels: int
    ladder: Ladder


def climbs_of(methodology: LoadedMethodology) -> dict[str, Climb]:
    """The key templates of `methodology` that have levels and a ladder, by id, from its
    base and every phase's merged view; the first view that holds an id gives it."""
    found: dict[str, Climb] = {}
    for view in (methodology.methodology, *(methodology.phase(name) for name in PHASE_NAMES)):
        for template in view.key_sessions.templates:
            if template.id in found or not template.levels:
                continue
            if isinstance(template.progression, Ladder):
                found[template.id] = Climb(levels=len(template.levels), ladder=template.progression)
    return found


@dataclass(frozen=True)
class KeySession:
    """A key session that stands, of a template, as `levels_last_planned` reads it."""

    id: uuid.UUID
    template_id: str
    level: int | None
    day: date
    start: time


@dataclass(frozen=True)
class Found:
    """What is known of a key session of a run: its class, and its work measured.

    `kind` is the matching's class: done as planned, partial, exceeded or missed; None
    while it has none (unpaired and not yet missed, or paired with no ratio). The work
    is that of the page of the session (`app.adaptation.reads.key_work`); `channel`
    None when it was not measured. `effort` is what the athlete said of the activity that
    carried it out (`app.athlete.check_in`), None with no answer or one without an effort.
    """

    kind: MatchClass | None
    channel: Channel | None = None
    # The work's seconds laid on the recording, and of them those below the range.
    found: int = 0
    below: int = 0
    over_ceiling: bool = False
    effort: int | None = None


def outcome_of(found: Found | None) -> Outcome:
    """A key session's outcome, in the order of precedence of `Outcome`.

    A session with no class is not judged (ruling 5), whatever its work says: the read
    never measures one. Work not measured leaves the class to decide.
    """
    if found is None or found.kind is None or found.kind == "unplanned":
        return "not_judged"
    if found.kind == "missed":
        return "missed"
    if found.kind == "partial":
        return "partial"
    if found.over_ceiling:
        return "over_ceiling"
    if (
        found.channel in _BELOW_RANGE_CHANNELS
        and found.found > 0
        and found.below > found.found * BELOW_RANGE_HOLDS
    ):
        return "below_range"
    if found.effort is not None and found.effort >= EFFORT_HOLDS:
        return "rated_hard"
    if found.kind == "done_as_planned":
        return "done"
    return "exceeded"


@dataclass(frozen=True)
class RunSession:
    """A session of a template's run, with its outcome."""

    id: uuid.UUID
    day: date
    outcome: Outcome

    @property
    def counts(self) -> bool | None:
        return OUTCOME_COUNTS[self.outcome]

    @property
    def sentence(self) -> str:
        return OUTCOME_SENTENCES[self.outcome]


@dataclass(frozen=True)
class TemplateLevel:
    """A key template's level now, its run, and the level after."""

    template_id: str
    # The level it stands at: that of its latest session, its last level when past it.
    level: int
    # Its trailing sessions at that level, oldest first, within `RUN_WEEKS`.
    run: tuple[RunSession, ...]
    # The sessions the ladder counts, and how many it needs.
    counted: int
    needed: int
    after: int
    rule: LevelRule

    @property
    def sentence(self) -> str:
        return LEVEL_SENTENCES[self.rule]


@dataclass(frozen=True)
class Run:
    """A template's level, read from its latest session, and its trailing sessions at it."""

    # The level of its latest session as `standing_level` reads it.
    level: int
    # Oldest first, within `RUN_WEEKS`; empty when the latest is older.
    sessions: tuple[KeySession, ...]


def standing_level(level: int | None, levels: int) -> int:
    """The level a stored level stands at, of a template of `levels` levels, as `level_of`
    takes it: none is the first, one past the last is the last. What a run compares and
    what a template stands at."""
    return min(level or 0, levels - 1)


def runs_of(
    history: Sequence[KeySession], week: Week, climbs: Mapping[str, Climb]
) -> dict[str, Run]:
    """Each template's run, by template id: of each template of `climbs` the history holds
    before `week`, the level of its latest session by day, start and id, and its trailing
    sessions that stand at that level, both read by `standing_level`, oldest first, cut to
    the `RUN_WEEKS` weeks before `week`.
    What the read finds the outcomes of."""
    first_day = week.first_day - timedelta(days=DAYS_IN_A_WEEK * RUN_WEEKS)
    by_template: dict[str, list[KeySession]] = {}
    for one in sorted(history, key=lambda one: (one.day, one.start, one.id)):
        if one.day < week.first_day and one.template_id in climbs:
            by_template.setdefault(one.template_id, []).append(one)
    runs: dict[str, Run] = {}
    for template_id, sessions in sorted(by_template.items()):
        levels = climbs[template_id].levels
        latest = standing_level(sessions[-1].level, levels)
        run: list[KeySession] = []
        for one in reversed(sessions):
            # A session that stands at another level, a level set by hand or in a brief
            # included, ends the run. Levels are compared as they are read, so none and 0
            # are one level, and so are two past the last.
            if standing_level(one.level, levels) != latest or one.day < first_day:
                break
            run.append(one)
        runs[template_id] = Run(level=latest, sessions=tuple(reversed(run)))
    return runs


def template_level(
    template_id: str, climb: Climb, run: Run, found: Mapping[uuid.UUID, Found]
) -> TemplateLevel:
    """The level after a template's run (rule 3)."""
    level = run.level
    sessions = tuple(
        RunSession(id=one.id, day=one.day, outcome=outcome_of(found.get(one.id)))
        for one in run.sessions
    )
    outcomes = [counted for one in sessions if (counted := one.counts) is not None]
    after = climb.ladder.level_after(level, outcomes, climb.levels)
    params = climb.ladder.params
    rule: LevelRule = (
        "at_top" if level == climb.levels - 1 else "advances" if after > level else "holds"
    )
    return TemplateLevel(
        template_id=template_id,
        level=level,
        run=sessions,
        counted=sum(outcomes) if params.hold_on_miss else len(outcomes),
        needed=params.advance_after,
        after=after,
        rule=rule,
    )


def last_planned(history: Sequence[KeySession], week: Week) -> dict[str, int]:
    """The level of each template as `levels_last_planned` answers it: the latest of each by
    day, start and id, before `week`; a level of 0 or none left out."""
    latest: dict[str, int | None] = {}
    for one in sorted(history, key=lambda one: (one.day, one.start, one.id)):
        if one.day < week.first_day:
            latest[one.template_id] = one.level
    return {
        template_id: level
        for template_id, level in sorted(latest.items())
        if level is not None and level > 0
    }


# --- 4. the proposal ------------------------------------------------------------------------

# Since step A5 of stage 5 a proposal rests on one of two estimates, and its rule says
# which: `proposal_stands` on the best 20 minutes, `shorter_proposal_stands` on the
# efforts from 3 to 15 minutes. A report stored before then holds `proposal_stands`,
# which rested on the best 20 minutes, the only estimate there was.
ProposalRule = Literal["proposal_stands", "shorter_proposal_stands", "no_proposal"]

PROPOSAL_SENTENCES: Mapping[ProposalRule, str] = {
    "proposal_stands": (
        "An FTP proposal stands, from your best twenty minutes. Only you confirm a threshold."
    ),
    "shorter_proposal_stands": (
        "An FTP proposal stands, from your efforts shorter than twenty minutes. Only you"
        " confirm a threshold."
    ),
    "no_proposal": "No FTP proposal stands.",
}

# The rule of a proposal that stands, by the estimate it rests on.
PROPOSAL_RULE_OF: Mapping[FtpBasis, ProposalRule] = {
    "twenty_minutes": "proposal_stands",
    "shorter_efforts": "shorter_proposal_stands",
}


@dataclass(frozen=True)
class Proposal:
    """The bike's FTP proposal that stands: the estimate's value, the FTP in force, and which
    estimate it rests on."""

    value: int
    in_force: float
    basis: FtpBasis

    @property
    def rule(self) -> ProposalRule:
        return PROPOSAL_RULE_OF[self.basis]


# Since step A6 of stage 5 the run's threshold pace proposal and the swim's CSS proposal are
# named too, each only when it stands against a threshold in force (pick A of the athlete,
# 2026-12-21): a first pace or CSS with none in force (verdict `candidate`) is not named,
# as an FTP with none in force is not. Each has one rule, and no "no proposal" change.
PaceProposalRule = Literal["pace_proposal_stands"]
CssProposalRule = Literal["css_proposal_stands"]

PACE_PROPOSAL_SENTENCE = (
    "A threshold pace proposal stands, from your best run efforts. Only you confirm a threshold."
)
CSS_PROPOSAL_SENTENCE = (
    "A CSS proposal stands, from your fastest 400 m and 200 m laps. Only you confirm a threshold."
)


@dataclass(frozen=True)
class PaceProposal:
    """The run's threshold pace proposal that stands: the estimate and the pace in force, in
    whole seconds per kilometre."""

    value: int
    in_force: int

    @property
    def rule(self) -> PaceProposalRule:
        return "pace_proposal_stands"

    @property
    def sentence(self) -> str:
        return PACE_PROPOSAL_SENTENCE


@dataclass(frozen=True)
class CssProposal:
    """The swim's CSS proposal that stands: the estimate and the CSS in force, in seconds per
    100 m, whole or half."""

    value: float
    in_force: float

    @property
    def rule(self) -> CssProposalRule:
        return "css_proposal_stands"

    @property
    def sentence(self) -> str:
        return CSS_PROPOSAL_SENTENCE


# --- the four together ----------------------------------------------------------------------

Rule = BasisRule | LevelRule | ProposalRule | PaceProposalRule | CssProposalRule


@dataclass(frozen=True)
class Adaptation:
    """The weekly rules for a week to be made."""

    week: Week
    load: WeekLoad
    basis: Basis
    # By template id.
    templates: tuple[TemplateLevel, ...]
    # `levels_last_planned`'s answer, from the same history.
    last_planned: Mapping[str, int]
    proposal: Proposal | None
    # The run's threshold pace proposal and the swim's CSS proposal that stand, or None
    # (step A6 of stage 5).
    run_proposal: PaceProposal | None = None
    swim_proposal: CssProposal | None = None

    @property
    def proposal_rule(self) -> ProposalRule:
        return "no_proposal" if self.proposal is None else self.proposal.rule

    def levels(self) -> dict[str, int]:
        """The mapping `PlanInputs.levels` takes: `levels_last_planned`'s, each template that
        advances at its level after; a level of 0 left out, by template id. Equal to
        `levels_last_planned`'s when no template advances."""
        found = dict(self.last_planned)
        for one in self.templates:
            if one.rule == "advances":
                found[one.template_id] = one.after
        return {template_id: level for template_id, level in sorted(found.items()) if level > 0}


def adapt(
    week: Week,
    *,
    target: float | None,
    done: Mapping[date, float],
    series_last_day: date | None,
    planned: Mapping[date, float],
    set_in_a_brief: Collection[date],
    cycle_weeks: int,
    history: Sequence[KeySession],
    found: Mapping[uuid.UUID, Found],
    climbs: Mapping[str, Climb],
    proposal: Proposal | None,
    run_proposal: PaceProposal | None = None,
    swim_proposal: CssProposal | None = None,
) -> Adaptation:
    """The weekly rules for the week to be made, `week`.

    `target` is the stored target of the week before, None when it was not generated;
    `done`, `series_last_day`, `planned`, `set_in_a_brief` and `cycle_weeks` what
    `reference_load` takes; `history` the key sessions `levels_last_planned` reads;
    `found` what is known of the sessions of the runs (`runs_of`), by id, a session
    not named not judged; `climbs` the methodology's templates with a ladder
    (`climbs_of`); `proposal` the FTP proposal that stands, or None; `run_proposal` and
    `swim_proposal` the run's threshold pace and the swim's CSS proposals that stand, or
    None (step A6 of stage 5).
    """
    judged = week_of(week.first_day - timedelta(days=DAYS_IN_A_WEEK))
    load = week_load(judged, target=target, done=done, series_last_day=series_last_day)
    reference = reference_week(
        week,
        weeks=cycle_weeks,
        done=done,
        series_last_day=series_last_day,
        planned=planned,
        set_in_a_brief=set_in_a_brief,
    )
    basis = Basis(
        reference_load=reference.load,
        reference_monday=reference.monday,
        raise_held=load.verdict == "above",
        rule=_BASIS_OF[load.verdict],
    )
    runs = runs_of(history, week, climbs)
    return Adaptation(
        week=week,
        load=load,
        basis=basis,
        templates=tuple(
            template_level(template_id, climbs[template_id], run, found)
            for template_id, run in runs.items()
        ),
        last_planned=last_planned(history, week),
        proposal=proposal,
        run_proposal=run_proposal,
        swim_proposal=swim_proposal,
    )
