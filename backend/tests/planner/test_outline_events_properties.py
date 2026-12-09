"""Properties of the outline with B and C events (step 15 of stage 3, part 2), over made-up inputs.

The examples come from `tests.strategies.outline_inputs`, whose `events`
keyword is off by default. With no event, or with events none of whose days
or lighter days falls on the outline's weeks, the outline is held float for
float against the code as it stood before events
(`tests.planner.outline_before_events`); with events near its weeks, against
its own checks and against `day_weights`. The cases worked out by hand are in
`test_outline_events.py`.
"""

import math
from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from app.planner import outline as now
from app.planner.events import day_weights
from app.planner.outline import Outline, OutlineInputs, build_outline, first_week
from app.validation.outline import validate_outline
from tests.planner import outline_before_events as before
from tests.strategies import LOADS, hundredths, outline_inputs


def _first_target(inputs: OutlineInputs, data: st.DataObject) -> OutlineInputs:
    # A load up to the first week's most, as the brief's properties draw it: a
    # load is 0 or at least 1, never between; with no most, any load drawn.
    most = before.first_week(inputs).most
    if most is None:
        target = data.draw(LOADS)
    elif most < 1:
        target = 0.0
    else:
        target = data.draw(st.just(0.0) | st.just(most) | hundredths(100, math.floor(most * 100)))
    return replace(inputs, first_target=target)


def _with_targets(built: Outline, data: st.DataObject) -> Outline:
    # The builder's outline with any targets, so the checks have faults to find.
    weeks = tuple(
        replace(one, target_load=0.0 if one.planned_days == 0 else data.draw(LOADS))
        for one in built.weeks
    )
    return replace(built, weeks=weeks)


# --- as before events ---------------------------------------------------------------------


@given(outline_inputs())
def test_with_no_event_the_outline_and_its_first_week_are_as_before(inputs: OutlineInputs) -> None:
    assert inputs.events == ()
    assert build_outline(inputs) == before.build_outline(inputs)
    assert first_week(inputs) == before.first_week(inputs)
    assert all(one.weights is None for one in build_outline(inputs).weeks)


@given(outline_inputs(), st.data())
def test_with_no_event_a_first_target_builds_as_before(
    inputs: OutlineInputs, data: st.DataObject
) -> None:
    asked = _first_target(inputs, data)

    assert build_outline(asked) == before.build_outline(asked)


@given(outline_inputs(events="far"))
def test_events_far_from_the_weeks_change_nothing(inputs: OutlineInputs) -> None:
    without = replace(inputs, events=())

    assert build_outline(inputs) == before.build_outline(without)
    assert first_week(inputs) == before.first_week(without)


@given(outline_inputs(), st.data())
def test_with_no_weights_the_checks_answer_as_before(
    inputs: OutlineInputs, data: st.DataObject
) -> None:
    changed = _with_targets(build_outline(inputs), data)

    assert validate_outline(changed, inputs.methodology, inputs.fitness) == (
        before.validate_outline(changed, inputs.methodology, inputs.fitness)
    )


@given(outline_inputs())
def test_the_spread_and_the_ramps_most_with_no_weights_are_as_before(
    inputs: OutlineInputs,
) -> None:
    for one in build_outline(inputs).weeks:
        days = one.planned_days
        assert now.spread(one.target_load, days) == before.spread(one.target_load, days)
        assert now.spread_week(one) == before.spread(one.target_load, days)
        if days:
            assert now.most_under_ramp(inputs.fitness, 4.0, days) == (
                before.most_under_ramp(inputs.fitness, 4.0, days)
            )


# --- with events near ---------------------------------------------------------------------


@given(outline_inputs(events="near"))
def test_with_events_the_builders_outline_passes_its_own_checks(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)

    assert validate_outline(built, inputs.methodology, inputs.fitness) == []


@given(outline_inputs(events="near"), st.data())
def test_with_events_and_a_first_target_the_outline_passes_its_own_checks(
    inputs: OutlineInputs, data: st.DataObject
) -> None:
    most = first_week(inputs).most
    if most is None:
        target = data.draw(LOADS)
    elif most < 1:
        target = 0.0
    else:
        target = data.draw(st.just(0.0) | st.just(most) | hundredths(100, math.floor(most * 100)))
    asked = replace(inputs, first_target=target)

    built = build_outline(asked)

    first = built.weeks[0]
    share = now.share_of(first.planned_days, first.weights)
    assert (first.target_load, first.set_by) == (target if share != 0 else 0.0, "brief")
    assert validate_outline(built, asked.methodology, asked.fitness) == []


@given(outline_inputs(events="near"))
def test_every_weeks_weights_are_the_day_weights_of_its_days(inputs: OutlineInputs) -> None:
    lighter = now.lighter_day_weight(inputs.methodology)

    for one in build_outline(inputs).weeks:
        assert one.weights == day_weights(one.week.days, one.planned_days, inputs.events, lighter)


@given(outline_inputs(events="near"))
def test_with_events_the_builder_never_raises(inputs: OutlineInputs) -> None:
    built = build_outline(inputs)
    found = first_week(inputs)

    assert (found.kind, found.planned_days, found.target, found.set_by) == (
        built.weeks[0].kind,
        built.weeks[0].planned_days,
        built.weeks[0].target_load,
        built.weeks[0].set_by,
    )


@given(outline_inputs(events="near"))
def test_a_weighed_week_aims_at_its_share_of_itself_without_events(
    inputs: OutlineInputs,
) -> None:
    # Up to and including the first week with weights: before it the weeks are the
    # same week with and without events, so they are equal; that week aims at the
    # plain week's target times `events_ratio`, set by the same candidate, and so
    # never above it. A product by a ratio of at most 1 is never above the value
    # rounded, so the comparisons are exact. Later weeks are not compared: they
    # start from another fitness and may build on another week, so they are not
    # the same week.
    weighed = build_outline(inputs).weeks
    plain = build_outline(replace(inputs, events=())).weeks
    for with_events, without in zip(weighed, plain, strict=True):
        if with_events.weights is None:
            assert with_events == without
            continue
        if now.share_of(with_events.planned_days, with_events.weights) == 0:
            assert with_events.target_load == 0.0
        else:
            ratio = now.events_ratio(with_events.planned_days, with_events.weights)
            assert with_events.target_load == without.target_load * ratio
            assert with_events.set_by == without.set_by
        assert with_events.target_load <= without.target_load
        break
