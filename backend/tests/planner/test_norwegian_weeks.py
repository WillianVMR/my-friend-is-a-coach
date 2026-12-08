"""The week builder on the shipped Norwegian file (spec 9.5, 10.2, 11.1), over made-up inputs.

The drawn inputs are `week_inputs` and `sports_week_inputs` as they are, with the
methodology put in place afterwards, so every example is drawn as before. They draw
no run's LTHR, so a run's heart rate ceiling has no beats there; drawn with
`hr_ceiling=True`, the snapshot holds the run's LTHR too, and the ceiling has its beats.
Either way the week passes every check or is refused.
"""

from dataclasses import replace

from hypothesis import given

from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import validate_week
from tests.planner.reference import context_of
from tests.strategies import shown_norwegian, sports_week_inputs, week_inputs


def _passes_or_refuses(inputs: WeekInputs) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek):
        assert validate_week(answer.week, context_of(inputs)) == []


@given(week_inputs())
def test_a_week_of_the_bike_on_norwegian_passes_every_check_or_is_refused(
    inputs: WeekInputs,
) -> None:
    _passes_or_refuses(replace(inputs, methodology=shown_norwegian()))


@given(sports_week_inputs())
def test_a_week_of_any_sports_on_norwegian_passes_every_check_or_is_refused(
    inputs: WeekInputs,
) -> None:
    _passes_or_refuses(replace(inputs, methodology=shown_norwegian()))


@given(sports_week_inputs(hr_ceiling=True))
def test_a_week_of_any_sports_on_norwegian_with_the_runs_lthr_passes_or_is_refused(
    inputs: WeekInputs,
) -> None:
    # The drawn ceilinged methodology gives way to the shipped file; the snapshot keeps
    # the run's LTHR the draw put in it.
    assert inputs.snapshot.run_lthr is not None
    _passes_or_refuses(replace(inputs, methodology=shown_norwegian()))
