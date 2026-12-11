"""The week builder on the shipped Pyramidal file (spec 9.6, 10.2, 11.1), over made-up inputs.

The drawn inputs are `week_inputs` and `sports_week_inputs` as they are, with the
methodology put in place afterwards, so every example is drawn as before. The
made-up triathlete's plan on this file is `tests.planner.reference`'s
`PYRAMIDAL_TRIATHLETE`, whose weeks are also its reference weeks
(`test_reference_pyramidal_triathlon_weeks.py`).
"""

from dataclasses import replace

from hypothesis import given

from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import validate_week
from tests.planner.reference import PYRAMIDAL_TRIATHLETE, context_of, plan
from tests.planner.templates import template_of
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


def triathlete_plan() -> tuple[tuple[WeekInputs, BuiltWeek | Refusal], ...]:
    """The made-up triathlete's plan on the Pyramidal file, `reference.plan` of
    `PYRAMIDAL_TRIATHLETE`, as pairs of what each week was built from and what came of
    it."""
    return tuple((one.inputs, one.answer) for one in plan(PYRAMIDAL_TRIATHLETE))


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
        sorted(categories[template_of(one)] for one in answer.week.sessions if one.key)
        for _, answer in triathlete_plan()
        if isinstance(answer, BuiltWeek)
    ]

    two = [pair for pair in pairs if len(pair) == 2]
    assert two
    assert all(pair == ["high", "moderate"] for pair in two), pairs
