"""Properties of the week after an A event (step 17 of stage 3, piece 4b), over made-up
inputs: the athlete's answer of 2026-12-10, "No key session that week".

Each week is drawn by an existing strategy (the bike alone, any sports, bricks, double
days, a marker goal's focus and test, kept sessions with a brief), with or without events
near it, and then, drawn last, one A event on one of the seven days before its Monday,
whose day is not in the week and so closes no window. The cases worked out by hand are in
`test_week_after_event.py`.
"""

from dataclasses import replace
from datetime import timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.planner.brief import keys_least, keys_most, limits_of
from app.planner.events import after_an_a_event
from app.planner.model import EventDay
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week, weeks_by_count
from app.validation.week import validate_week
from tests.planner.test_week_events_properties import context_of
from tests.strategies import (
    bricks_week_inputs,
    doubles_week_inputs,
    focus_week_inputs,
    kept_week_inputs,
    sports_week_inputs,
    week_inputs,
)


@st.composite
def after_an_a_event_drawn(draw: st.DrawFn, drawn: st.SearchStrategy[WeekInputs]) -> WeekInputs:
    """`drawn`, then an A event on a day of the seven before its Monday."""
    inputs = draw(drawn)
    back = draw(st.integers(1, 7))
    event = EventDay(day=inputs.week.week.first_day - timedelta(days=back), priority="A")
    return replace(inputs, events=(*inputs.events, event))


# Weeks with no kept session and no brief: the builder chooses every key session.
CHOSEN = st.one_of(
    after_an_a_event_drawn(week_inputs()),
    after_an_a_event_drawn(week_inputs(events=True)),
    after_an_a_event_drawn(sports_week_inputs(events=True)),
    after_an_a_event_drawn(bricks_week_inputs(events=True)),
    after_an_a_event_drawn(doubles_week_inputs()),
    after_an_a_event_drawn(focus_week_inputs()),
    after_an_a_event_drawn(focus_week_inputs(events=True)),
)
# Weeks with kept sessions and a brief, drawn against the week with no A event before.
KEPT = after_an_a_event_drawn(kept_week_inputs())


@given(st.one_of(CHOSEN, KEPT))
def test_a_week_after_an_a_event_passes_every_check_or_is_refused_and_never_raises(
    inputs: WeekInputs,
) -> None:
    assert after_an_a_event(inputs.events, inputs.week.week)
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek) and not inputs.kept:
        assert validate_week(answer.week, context_of(inputs)) == []


@given(CHOSEN)
def test_a_week_after_an_a_event_holds_no_key_session_and_tries_only_none(
    inputs: WeekInputs,
) -> None:
    counts = weeks_by_count(inputs, target=inputs.week.target_load, judge_ramp=True, first=None)
    if not isinstance(counts, Refusal):
        assert {one.count for one in counts} <= {0}
    answer = build_week(inputs)
    if isinstance(answer, BuiltWeek):
        assert [one for one in answer.week.sessions if one.key] == []


@given(KEPT)
def test_after_an_a_event_the_only_key_sessions_are_the_kept_ones(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if isinstance(answer, BuiltWeek):
        kept_keys = [one for one in inputs.kept if one.key]
        assert [one for one in answer.week.sessions if one.key] == [
            one for one in answer.week.sessions if one in kept_keys
        ]


@given(CHOSEN)
def test_after_an_a_event_a_brief_may_name_no_key_session(inputs: WeekInputs) -> None:
    limits = limits_of(
        phase=inputs.methodology.phase(inputs.week.phase),
        sports=inputs.sports,
        week=inputs.week.week,
        planned_days=inputs.week.planned_days,
        windows=inputs.windows,
        preferences=inputs.preferences,
        load_most=None,
        events=inputs.events,
    )
    assert limits.after_a_event is True
    assert (keys_least(limits), keys_most(limits)) == (0, 0)
