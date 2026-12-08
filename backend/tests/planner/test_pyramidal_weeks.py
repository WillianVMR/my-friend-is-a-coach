"""The week builder on the shipped Pyramidal file (spec 9.3, 10.2, 11.1), over made-up inputs.

The drawn inputs are `week_inputs` and `sports_week_inputs` as they are, with the
methodology put in place afterwards, so every example is drawn as before. The
made-up triathlete is `tests.planner.reference`'s; her plan is built here from the
module's public pieces and the code that builds a plan, because the module reads
the Polarized file alone.
"""

from dataclasses import replace
from functools import cache

from hypothesis import given

from app.athlete.week import week_of
from app.planner.ceiling import ceilings
from app.planner.model import PlannedSession
from app.planner.outline import OutlineInputs, build_outline, fitness_after, spread
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import validate_week
from tests.planner.reference import (
    EVENT_DAY,
    FIRST_MONDAY,
    TRIATHLETE,
    context_of,
    windows_of,
)
from tests.strategies import shown_pyramidal, sports_week_inputs, week_inputs


def _passes_or_refuses(inputs: WeekInputs) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek):
        assert validate_week(answer.week, context_of(inputs)) == []


@given(week_inputs())
def test_a_week_of_the_bike_on_pyramidal_passes_every_check_or_is_refused(
    inputs: WeekInputs,
) -> None:
    _passes_or_refuses(replace(inputs, methodology=shown_pyramidal()))


@given(sports_week_inputs())
def test_a_week_of_any_sports_on_pyramidal_passes_every_check_or_is_refused(
    inputs: WeekInputs,
) -> None:
    _passes_or_refuses(replace(inputs, methodology=shown_pyramidal()))


@cache
def triathlete_plan() -> tuple[tuple[WeekInputs, BuiltWeek | Refusal], ...]:
    """The made-up triathlete's plan on the Pyramidal file, built as `reference.plan`
    builds hers on Polarized: the ceilings, the outline, then each week in order from
    the one before. Her levels name only Polarized's templates, so every key template
    of this file stands at its first level."""
    athlete = TRIATHLETE
    methodology = shown_pyramidal()
    by_phase = ceilings(
        methodology=methodology,
        template=athlete.template,
        limits=athlete.limits,
        preferences=athlete.preferences,
        snapshot=athlete.snapshot,
        levels=athlete.levels,
        sports=athlete.sports,
    )
    outline = build_outline(
        OutlineInputs(
            methodology=methodology,
            first_week=week_of(FIRST_MONDAY),
            event_day=EVENT_DAY,
            reference_load=athlete.reference_load,
            fitness=athlete.fitness,
            ceilings=by_phase,
        )
    )
    fitness = athlete.fitness
    before: tuple[PlannedSession, ...] = ()
    planned: list[tuple[WeekInputs, BuiltWeek | Refusal]] = []
    for week in outline.weeks:
        inputs = WeekInputs(
            methodology=methodology,
            week=week,
            windows=windows_of(week, athlete),
            limits=athlete.limits,
            preferences=athlete.preferences,
            snapshot=athlete.snapshot,
            levels=athlete.levels,
            fitness_before=fitness,
            before=before,
            sports=athlete.sports,
        )
        answer = build_week(inputs)
        planned.append((inputs, answer))
        fitness = fitness_after(fitness, spread(week.target_load, week.planned_days))
        if isinstance(answer, BuiltWeek):
            before = answer.week.sessions
    return tuple(planned)


def test_every_week_of_the_triathletes_plan_on_pyramidal_passes_every_invariant() -> None:
    # The line of the stage: a triathlon week for each methodology passes every invariant.
    planned = triathlete_plan()

    assert planned
    for inputs, answer in planned:
        assert isinstance(answer, BuiltWeek), (inputs.week.week.first_day, answer)
        assert validate_week(answer.week, context_of(inputs)) == []
        assert {one.sport for one in answer.week.sessions} <= {"bike", "run", "swim"}
    # Of all three sports across the plan.
    assert {
        one.sport
        for _, answer in planned
        if isinstance(answer, BuiltWeek)
        for one in answer.week.sessions
    } == {"bike", "run", "swim"}


def test_every_week_of_two_key_sessions_holds_one_threshold_and_one_high_session() -> None:
    # The file's header says so of the reference plans measured on 2026-12-08 (R75),
    # by the order of its key templates.
    categories = {t.id: t.category for t in shown_pyramidal().methodology.key_sessions.templates}
    pairs = [
        sorted(categories[one.template_id] for one in answer.week.sessions if one.key)
        for _, answer in triathlete_plan()
        if isinstance(answer, BuiltWeek)
    ]

    two = [pair for pair in pairs if len(pair) == 2]
    assert two
    assert all(pair == ["high", "moderate"] for pair in two), pairs
