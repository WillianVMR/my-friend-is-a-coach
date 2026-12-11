"""The checks of an outline: W-RAMP on its targets, B-RECOVERY, B-TAPER, B-FOCUS and P-PHASES
(spec 11.1).

`validate_outline` runs every check and returns every violation, in the order
of the table of 11.1, then by where (`app.validation.violation`). It never
raises on an outline whose parts were built: it finds faults in an outline the
builder did not make too, so it trusts nothing but what the constructors
refuse.

Every bound is read from the merged view of the week's own phase (spec 9.2,
11.1); a rule that phase does not name is not checked.
"""

from collections.abc import Iterator
from datetime import date, timedelta
from itertools import pairwise

from app.athlete.week import FIRST_WEEKDAY, week_of
from app.methodology.loader import LoadedMethodology
from app.methodology.primitives import MaxFitnessRampPerWeek, RecoveryWeekEvery
from app.methodology.schema import PHASE_NAMES
from app.planner.outline import (
    Outline,
    OutlineWeek,
    PlanPhase,
    events_ratio,
    fitness_after,
    spread_week,
)
from app.validation.violation import Violation, Where, in_order, violation
from app.validation.week import ON_THE_BOUND

_RANK = {name: index for index, name in enumerate(PHASE_NAMES)}


def _on(day: date) -> Where:
    # A day of a phase: in its own week.
    return Where(week_of(day).first_day, day)


def _ramp(outline: Outline, methodology: LoadedMethodology, fitness: float) -> Iterator[Violation]:
    """W-RAMP: each week's projected gain of fitness at most its phase's
    `max_fitness_ramp_per_week`.

    Spec 10.2 and 11.1: the week's target spread evenly over its planned days
    and zero on the rest, or by its days' weights when B and C events weigh them
    (`app.planner.outline.spread_week`), fitness stepped day by
    day from where the weeks before left it, starting from `fitness` on the day
    before the first week; the gain is measured after the week's Sunday.
    measured is the gain and bound the most, as in the week's own check.
    """
    for week in outline.weeks:
        after = fitness_after(fitness, spread_week(week))
        rule = methodology.phase(week.phase).constraint(MaxFitnessRampPerWeek)
        gain = after - fitness
        if rule is not None and gain > rule.value + ON_THE_BOUND:
            yield violation(
                "W-RAMP", "above_max", Where(week.week.first_day), measured=gain, bound=rule.value
            )
        fitness = after


def _runs_of_build_weeks(outline: Outline) -> Iterator[list[OutlineWeek]]:
    # A recovery week or a taper week ends a run.
    run: list[OutlineWeek] = []
    for week in outline.weeks:
        if week.kind == "build":
            run.append(week)
        elif run:
            yield run
            run = []
    if run:
        yield run


def _recovery(outline: Outline, methodology: LoadedMethodology) -> Iterator[Violation]:
    """B-RECOVERY: no N build weeks in a row, N the `recovery_week_every` of the week at fault.

    As W-HARDROW reports a run of days: a run of build weeks is reported once,
    at its first week where the run, counted from its first week, reaches the
    N of that week's phase. A recovery week and a taper week end a run; a week
    whose phase does not name the rule counts in the run and is never at fault.
    measured is the whole run's length in weeks, bound the most build weeks in
    a row the rule leaves room for, N - 1, so that measured is above bound as
    in every other case of too many.
    """
    for run in _runs_of_build_weeks(outline):
        for length, week in enumerate(run, start=1):
            rule = methodology.phase(week.phase).constraint(RecoveryWeekEvery)
            if rule is not None and length >= rule.value:
                yield violation(
                    "B-RECOVERY",
                    "too_many_build_weeks",
                    Where(week.week.first_day),
                    measured=len(run),
                    bound=rule.value - 1,
                )
                break


def _compared(week: OutlineWeek) -> float:
    """The load B-TAPER compares a week by: its target as it is with no weights, and with
    weights the target it would have without its B and C events, target x planned days
    over the weights added up.

    The checker's ruling (2026-12-09) inside the athlete's pick of 2026-12-08:
    a B or C event lowers its week's share, and a week before the taper so
    lowered must not make the taper's first week look too heavy. The ratio is
    `events_ratio`, the one the outline weighs the week by.
    """
    if week.weights is None:
        return week.target_load
    return week.target_load / events_ratio(week.planned_days, week.weights)


def _taper(outline: Outline) -> Iterator[Violation]:
    """B-TAPER: each taper week's target below the week before it, by more than the float
    allowance; two zeros in a row pass.

    The week before is whatever week comes before it in the outline, the last
    week before the taper included; a taper week first in the outline has none.
    Each week is compared by `_compared`; a week with weights that add up to 0
    is left out, and the weeks either side of it are compared with each other.
    measured is the taper week's load compared and bound the week before's, as
    loads.

    A taper week whose week before, as paired here, is a recovery week is not
    compared with it: a taper week's load is the file's factor of the last build
    load, which the file's own checks hold below it (factors between 0 and 1,
    each below the one before), and a recovery week before a taper is met only
    after an A event (step 17 of stage 3, part 1, the athlete's pick 3). Every
    other pair is compared.
    """
    weighed = [week for week in outline.weeks if week.weights is None or sum(week.weights) != 0]
    for before, week in pairwise(weighed):
        if week.kind != "taper" or before.kind == "recovery":
            continue
        earlier, later = _compared(before), _compared(week)
        if earlier == 0 and later == 0:
            continue
        if later >= earlier - ON_THE_BOUND:
            yield violation(
                "B-TAPER",
                "not_below_week_before",
                Where(week.week.first_day),
                measured=later,
                bound=earlier,
            )


def _focus(outline: Outline) -> Iterator[Violation]:
    """B-FOCUS: with no event, a phase with a focus is the outline's last phase, and its
    last week is a recovery week (step 16 of stage 3, part 2): the test week ends the
    plan, and the cycle is counted back so that it is a recovery week. With an event
    (step 17 of stage 3, part 2), no phase with a focus holds the event's day: the
    event's own week has no focus, and the cycle is the event's.

    With no event, two cases, neither with a number: a phase with a focus that is
    not the last phase, at its first day; and a phase with a focus whose last week
    is not a recovery week, at that week's Monday. The last week of a phase is the
    week whose Monday is the latest of the outline's within the phase; a phase that
    holds no Monday of the outline has no week to judge. With an event, neither of
    those is checked, and one case is, with no number: a phase with a focus whose
    days hold the event's day, at its first day (the checker's ruling R-a: that a
    focus stands on a base or a build is the constructor's of `PlanPhase`).
    """
    phases = outline.phases
    event = outline.event_day
    for index, phase in enumerate(phases):
        if phase.focus is None:
            continue
        if event is not None:
            if phase.first_day <= event <= phase.last_day:
                yield violation("B-FOCUS", "holds_event", _on(phase.first_day))
            continue
        if index != len(phases) - 1:
            yield violation("B-FOCUS", "not_last_phase", _on(phase.first_day))
        held = [
            week
            for week in outline.weeks
            if phase.first_day <= week.week.first_day <= phase.last_day
        ]
        if held and held[-1].kind != "recovery":
            yield violation("B-FOCUS", "last_week_not_recovery", Where(held[-1].week.first_day))


def _holding(phases: tuple[PlanPhase, ...], day: date) -> PlanPhase | None:
    # The first phase, in the outline's order, whose days hold the day.
    return next((one for one in phases if one.first_day <= day <= one.last_day), None)


def _split_by_focus(before: PlanPhase, phase: PlanPhase) -> bool:
    # The one name twice P-PHASES lets by: a phase split where a focus begins or ends,
    # one of the two with a focus and the other without (step 17 of stage 3, part 2).
    return before.name == phase.name and (before.focus is None) != (phase.focus is None)


def _phases(outline: Outline) -> Iterator[Violation]:
    """P-PHASES: the phases hold together and end where the plan ends.

    One case for each way: no phase at all; a first phase that does not start
    on the first week's Monday; a phase that does not start the day after the
    one before ends (a gap or an overlap), at the later; a phase after the
    first that does not start on a Monday, since phases change on Mondays
    (the first is held to the first week's Monday already), at its first day;
    a phase that does not come after the one before in the order base, build,
    peak, taper (a name twice included, but for two phases of one name of which
    one has a marker goal's focus and the other none, where a phase is split as
    the focus begins or ends, step 17 of stage 3, part 2), at the later; a
    last phase that does not end on the event day, or without an event on the
    last week's Sunday;
    and a week whose phase is not that of the first phase holding its Monday,
    or whose Monday no phase holds. A phase is placed by its first day, or by
    its last for the end; no case has a number.
    """
    first_monday = outline.weeks[0].week.first_day
    end = outline.event_day if outline.event_day is not None else outline.weeks[-1].week.last_day
    phases = outline.phases
    if not phases:
        yield violation("P-PHASES", "no_phase", Where(first_monday))
    else:
        if phases[0].first_day != first_monday:
            yield violation("P-PHASES", "first_not_at_start", _on(phases[0].first_day))
        for before, phase in pairwise(phases):
            if phase.first_day != before.last_day + timedelta(days=1):
                yield violation("P-PHASES", "not_contiguous", _on(phase.first_day))
            if phase.first_day.weekday() != FIRST_WEEKDAY:
                yield violation("P-PHASES", "not_on_monday", _on(phase.first_day))
            if _RANK[phase.name] <= _RANK[before.name] and not _split_by_focus(before, phase):
                yield violation("P-PHASES", "out_of_order", _on(phase.first_day))
        if phases[-1].last_day != end:
            yield violation("P-PHASES", "last_not_at_end", _on(phases[-1].last_day))
    for week in outline.weeks:
        holding = _holding(phases, week.week.first_day)
        if holding is None or holding.name != week.phase:
            yield violation("P-PHASES", "week_not_in_its_phase", Where(week.week.first_day))


def validate_outline(
    outline: Outline, methodology: LoadedMethodology, fitness: float
) -> list[Violation]:
    """Every violation of the outline, in the order of the table of 11.1, then by where.

    `fitness` is the fitness on the day before the outline's first week.
    """
    found = [
        *_ramp(outline, methodology, fitness),
        *_recovery(outline, methodology),
        *_taper(outline),
        *_focus(outline),
        *_phases(outline),
    ]
    return in_order(found)
