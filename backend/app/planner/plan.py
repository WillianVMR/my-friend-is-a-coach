"""The plan made from its inputs: the ceilings, the outline and the first week (step 11 of stage 2).

A pure function of what its caller read, `make_plan`: no table, no clock, no
request. Whoever calls it reads the athlete's inputs and the stored numbers
(`app.planner.reads`) and passes them in; storing what it makes is the
caller's.

The athlete decided on 2026-12-04 the points said to be decided here; a point
marked "a ruling" is the planner's of step 11, not the athlete's.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.athlete.availability import Limits, Weekday, Window
from app.athlete.preferences import Preferences
from app.athlete.week import Week
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, FillTemplate, KeyTemplate, PhaseName, Sport
from app.planner.ceiling import ceilings, why_empty
from app.planner.model import PlannedSession, Snapshot
from app.planner.outline import Outline, OutlineInputs, build_outline
from app.planner.reads import cycle_weeks
from app.planner.week import (
    BIKE,
    SENTENCES,
    BuiltWeek,
    Refusal,
    RefusalCase,
    WeekInputs,
    build_week,
)
from app.validation.violation import INVARIANTS, InvariantId


@dataclass(frozen=True)
class Event:
    """The A event the outline counts back from."""

    name: str
    day: date


@dataclass(frozen=True)
class Before:
    """The week just before the one generated, as the newest plan that generated it left it.

    `plan` names that stored plan, and the copy of the inputs
    (`app.planner.stored.parameters`) holds it in place of the sessions. Its
    place is the plan's; its sessions, since step 11 of stage 3, are those that
    stand as edited, which the name alone does not say (spec R61).
    `position` is its place in the cycle when that plan had no event, None when
    it had one.
    """

    plan: str
    position: int | None
    sessions: tuple[PlannedSession, ...]

    def __post_init__(self) -> None:
        if not self.plan.strip():
            raise ValueError("a week before names the stored plan it comes from")


@dataclass(frozen=True)
class PlanInputs:
    """What a plan is made from.

    `template` is the weekly template, which the ceilings read; `windows` the
    generated week's days with the windows that hold on them. `fitness` is
    fitness on the day before the week. `series_last_day`, the day the stored
    daily series ends, is said on the screen and changes no number here.
    `sports` are the sports the plan is made for, as the week builder takes
    them (`WeekInputs.sports`): the bike alone unless told otherwise (step 9
    of stage 3). The ceilings and the first week are planned for them, and a
    value the week builder refuses is its ValueError, raised by `make_plan`.
    """

    today: date
    week: Week
    methodology: LoadedMethodology
    event: Event | None
    template: Mapping[Weekday, Sequence[Window]]
    windows: Mapping[date, Sequence[Window]]
    limits: Limits
    preferences: Preferences
    snapshot: Snapshot
    levels: Mapping[str, int]
    reference_load: float
    fitness: float
    series_last_day: date | None
    before: Before | None
    sports: tuple[Sport, ...] = (BIKE,)


@dataclass(frozen=True)
class MadePlan:
    """A plan made: its inputs, the ceilings, the outline and its first week built.

    `empty_phases` holds every phase of the outline whose ceiling is 0.0, with
    `why_empty` of it: the refusal of its week, or None when its only week is
    empty.
    """

    inputs: PlanInputs
    first_position: int
    ceilings: Mapping[PhaseName, float]
    outline: Outline
    built: BuiltWeek
    empty_phases: Mapping[PhaseName, Refusal | None]


def first_position(inputs: PlanInputs) -> int:
    """The first week's place in the cycle (spec 10.1, 10.2).

    Decided by the athlete on 2026-12-04. With an event, 0: the outline counts
    the places back from it. Without one, the place after the week before's
    when that week comes from a plan without an event, `(position + 1)` modulo
    the cycle's length (`cycle_weeks`), so the recovery weeks still come;
    otherwise 0, the first build week.
    """
    if inputs.event is not None:
        return 0
    before = inputs.before
    if before is None or before.position is None:
        return 0
    return (before.position + 1) % cycle_weeks(inputs.methodology)


def make_plan(inputs: PlanInputs) -> MadePlan | Refusal:
    """The plan of the inputs, or the refusal of its first week.

    Everything is planned for `inputs.sports`. The ceilings of the phases from
    the weekly template (`ceilings`); the
    outline from the week, the event's day, the reference load, the fitness,
    those ceilings and `first_position`; then the outline's first week built
    from the week's own windows, the fitness and the week before's sessions
    (none without a week before).

    A refusal of that week is the answer, and nothing else is made (decided by
    the athlete on 2026-12-04: a refusal stores nothing). A phase of the
    outline whose ceiling is 0.0 does not refuse the plan: it is marked in
    `empty_phases` with `why_empty` of it (decided the same day). A week above
    its target is made like any other, and says so (`BuiltWeek.above_target`;
    decided the same day, R36).

    It never raises on inputs the builder accepts. An event before the week is
    the caller's fault: the outline's ValueError passes through.
    """
    found = ceilings(
        methodology=inputs.methodology,
        template=inputs.template,
        limits=inputs.limits,
        preferences=inputs.preferences,
        snapshot=inputs.snapshot,
        levels=inputs.levels,
        sports=inputs.sports,
    )
    position = first_position(inputs)
    outline = build_outline(
        OutlineInputs(
            methodology=inputs.methodology,
            first_week=inputs.week,
            event_day=None if inputs.event is None else inputs.event.day,
            reference_load=inputs.reference_load,
            fitness=inputs.fitness,
            ceilings=found,
            first_position=position,
        )
    )
    built = build_week(
        WeekInputs(
            methodology=inputs.methodology,
            week=outline.weeks[0],
            windows=inputs.windows,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            levels=inputs.levels,
            fitness_before=inputs.fitness,
            before=() if inputs.before is None else inputs.before.sessions,
            sports=inputs.sports,
        )
    )
    if isinstance(built, Refusal):
        return built
    empty = {
        phase.name: why_empty(
            phase.name,
            methodology=inputs.methodology,
            template=inputs.template,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            levels=inputs.levels,
            sports=inputs.sports,
        )
        for phase in outline.phases
        if found[phase.name] == 0.0
    }
    return MadePlan(
        inputs=inputs,
        first_position=position,
        ceilings=found,
        outline=outline,
        built=built,
        empty_phases=empty,
    )


# --- the sentences ------------------------------------------------------------------------

# The case and the fixed sentence of a phase whose weeks can only be empty: its
# ceiling is 0.0 and its week is built, with no session (`why_empty` answers
# None). A ruling made after the plan of the step.
NOTHING_FITS: Literal["nothing_fits"] = "nothing_fits"
NOTHING_FITS_SENTENCE = "No session of this phase fits the windows of the weekly template."

# Why a phase of the outline is empty: a refusal's case, or `NOTHING_FITS`.
EmptyCase = RefusalCase | Literal["nothing_fits"]

_CHECKS: dict[InvariantId, str] = {one.id: one.check for one in INVARIANTS}
# Text read back from storage, to the names it stands for.
_IDS: dict[str, InvariantId] = {one.id: one.id for one in INVARIANTS}
_CASES: dict[str, RefusalCase] = {case: case for case in SENTENCES}


def _with_what_is_in_the_way(sentence: str, broken: Sequence[InvariantId]) -> str:
    """The sentence, then, when `broken` names any, " In the way: " and each one's
    `check` text from `INVARIANTS`, in `broken`'s order, joined by "; ", and a full stop."""
    if not broken:
        return sentence
    return f"{sentence} In the way: {'; '.join(_CHECKS[one] for one in broken)}."


def refusal_text(refusal: Refusal) -> str:
    """The one fixed sentence a refused Generate shows (decided by the athlete on
    2026-12-04, R15): the refusal's sentence, and what stood in the way when its
    `broken` names any. It holds no number."""
    return _with_what_is_in_the_way(refusal.sentence, refusal.broken)


def empty_phase(reason: Refusal | None) -> tuple[EmptyCase, str, tuple[InvariantId, ...]]:
    """What is kept and shown for a phase in `MadePlan.empty_phases`: its case, its one
    fixed sentence and the invariants that stood in the way.

    For a refusal: its case, `refusal_text` of it and its `broken`. For None:
    `NOTHING_FITS`, its sentence and no invariant. A ruling made after the plan
    of the step.
    """
    if reason is None:
        return NOTHING_FITS, NOTHING_FITS_SENTENCE, ()
    return reason.case, refusal_text(reason), reason.broken


def empty_phase_text(case: str, broken: Sequence[str]) -> str:
    """The sentence of an empty phase from its stored case and invariants: the one
    `empty_phase` gave.

    A case that is neither a refusal's nor `NOTHING_FITS`, an id that is not an
    invariant's, or an invariant stored with `NOTHING_FITS`, is a ValueError.
    """
    ids = []
    for one in broken:
        if one not in _IDS:
            raise ValueError("a stored invariant is one of the table of spec 11.1")
        ids.append(_IDS[one])
    if case == NOTHING_FITS:
        if ids:
            raise ValueError("a phase where nothing fits has no invariant in the way")
        return NOTHING_FITS_SENTENCE
    if case not in _CASES:
        raise ValueError("a stored case is a refusal's or nothing_fits")
    return _with_what_is_in_the_way(SENTENCES[_CASES[case]], ids)


def title_of(methodology: LoadedMethodology, session: PlannedSession) -> str:
    """The session's title: the `name` of its template in the methodology file.

    A key or a fill template of any phase, found by the session's
    `template_id`. A ValueError when the file has no template of that id.
    """
    for phase in PHASE_NAMES:
        merged = methodology.phase(phase)
        templates: tuple[KeyTemplate | FillTemplate, ...] = (
            *merged.key_sessions.templates,
            *merged.fill_sessions.templates,
        )
        for one in templates:
            if one.id == session.template_id:
                return one.name
    raise ValueError("the methodology file has no template of the session's id")
