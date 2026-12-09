"""Properties of the week builder around kept sessions (step 14 of stage 3), over made-up
inputs.

The examples come from `tests.strategies.kept_week_inputs`, which draws a week of
`brief_week_inputs`, builds it, and keeps a drawn part of it, with sessions of
`sessions` added and one kept session moved by drawn booleans; every number in them
is made up. The cases worked out by hand are in `test_week_kept.py`. That a week with
nothing kept is built byte for byte as before was measured on thousands of drawn weeks
against the builder before the step; the first property here says the same of the
field.
"""

from collections import Counter
from dataclasses import replace

from hypothesis import given

from app.planner.model import SECONDS_IN_A_DAY, PlannedSession, PlannedWeek
from app.planner.schedule import finding
from app.planner.week import SENTENCES, BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import validate_week
from tests.planner.test_week_brief_properties import narrowed_context
from tests.strategies import bricks_week_inputs, kept_week_inputs


@given(bricks_week_inputs())
def test_nothing_kept_is_the_week_without_the_field(inputs: WeekInputs) -> None:
    assert inputs.kept == ()
    assert build_week(replace(inputs, kept=())) == build_week(inputs)


def _span(session: PlannedSession) -> tuple[int, int]:
    """The session's time from a fixed origin, start to end, on the athlete's clock."""
    origin = session.day.toordinal() * SECONDS_IN_A_DAY
    return origin + session.start_seconds, origin + session.end_seconds


@given(kept_week_inputs())
def test_a_week_built_around_kept_sessions_holds_them_and_adds_no_violation(
    inputs: WeekInputs,
) -> None:
    _holds_the_kept_and_adds_no_violation(inputs)


@given(kept_week_inputs(events=True))
def test_a_week_with_events_near_built_around_kept_sessions_holds_them_and_adds_no_violation(
    inputs: WeekInputs,
) -> None:
    # A kept session on a lighter day, on an event's day or beside one is the
    # athlete's: what it breaks alone, W-EVENT, W-HARDROW and W-KEYS with the events'
    # count included, is in the baseline, and the week adds nothing beyond it (step 15
    # of stage 3, part 2).
    assert inputs.events
    _holds_the_kept_and_adds_no_violation(inputs)


def _holds_the_kept_and_adds_no_violation(inputs: WeekInputs) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, Refusal):
        assert answer.case in SENTENCES
        assert answer.sentence == SENTENCES[answer.case]
        return
    held = Counter(answer.week.sessions)
    kept = Counter(inputs.kept)
    # Every kept session is in the week as it was, as many times as it was kept.
    for one, times in kept.items():
        assert held[one] == times
    added = [one for one in answer.week.sessions if one not in kept]
    assert len(added) + kept.total() == len(answer.week.sessions)
    for one in added:
        start, end = _span(one)
        for other in inputs.kept:
            other_start, other_end = _span(other)
            assert end <= other_start or other_end <= start
    context = narrowed_context(inputs)
    alone = PlannedWeek(
        inputs.week.week,
        inputs.week.phase,
        tuple(sorted(inputs.kept, key=lambda one: (one.day, one.start_seconds))),
    )
    baseline = {finding(one) for one in validate_week(alone, context)}
    found = {finding(one) for one in validate_week(answer.week, context)}
    assert found <= baseline
