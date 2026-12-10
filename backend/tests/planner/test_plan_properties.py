"""Properties of the plan made from its inputs (`app.planner.plan`) with and without a week
brief (the week brief, stage 3), over made-up inputs.

The inputs come from `tests.strategies.plan_inputs`, a week of `bricks_week_inputs` made
a plan's inputs; the briefs from `tests.strategies.briefs`, any brief, and
`tests.strategies.plan_brief`, one the check passes against the plan's own limits.
Every number in them is made up. The cases worked out by hand are in `test_plan.py`.
"""

import json
from dataclasses import replace
from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from app.athlete.availability import WEEKDAYS
from app.methodology.loader import LoadedMethodology
from app.planner import brief as briefs_module
from app.planner import focus
from app.planner.brief import BriefLimits, WeekBrief, check, on_the_steps
from app.planner.ceiling import ceilings, why_empty
from app.planner.outline import OutlineInputs, build_outline
from app.planner.plan import (
    BriefRefusal,
    MadePlan,
    PlanInputs,
    brief_reading,
    first_position,
    make_plan,
)
from app.planner.reads import cycle_weeks
from app.planner.stored import (
    bricks_asked,
    brief_planned,
    doubles_planned,
    marker_planned,
    parameters,
    split_planned,
)
from app.planner.week import SENTENCES, Refusal, WeekInputs, build_week
from app.validation.outline import validate_outline
from tests.strategies import (
    athlete_splits,
    brief_limits,
    briefs,
    double_days_laid,
    plan_brief,
    plan_inputs,
)


def key_templates(methodology: LoadedMethodology) -> list[str]:
    """Every key template id of the file and its phases, sorted."""
    return sorted(
        {
            one.id
            for blocks in (methodology.methodology, *methodology.phases.values())
            for one in blocks.key_sessions.templates
        }
    )


@given(st.data())
def test_a_plan_is_made_or_refused_and_never_raises_whatever_its_brief(
    data: st.DataObject,
) -> None:
    inputs: PlanInputs = data.draw(plan_inputs())
    brief: WeekBrief | None = data.draw(st.none() | briefs(key_templates(inputs.methodology)))

    answer = make_plan(replace(inputs, brief=brief))

    assert isinstance(answer, MadePlan | Refusal | BriefRefusal)
    if isinstance(answer, BriefRefusal):
        assert answer.sentence == briefs_module.SENTENCES[answer.case]
    if isinstance(answer, Refusal):
        assert answer.sentence == SENTENCES[answer.case]


@given(st.data())
def test_a_brief_the_check_passes_is_never_refused_and_its_copy_reads_back(
    data: st.DataObject,
) -> None:
    inputs: PlanInputs = data.draw(plan_inputs())
    reading = brief_reading(inputs)
    brief: WeekBrief = data.draw(plan_brief(reading.limits))

    answer = make_plan(replace(inputs, brief=brief))

    assert not isinstance(answer, BriefRefusal)
    if not isinstance(answer, MadePlan):
        return
    first = answer.outline.weeks[0]
    if brief.load is not None:
        assert first.set_by == "brief"
        assert first.target_load == (brief.load if first.planned_days else 0.0)
    # The copy of the inputs reads back the brief and the bricks asked.
    copy = parameters(answer)
    assert brief_planned(copy) == (None if brief.empty else brief)
    assert bricks_asked(copy) == answer.bricks_asked


def made_before_the_brief(inputs: PlanInputs) -> MadePlan | Refusal:
    """The plan as `make_plan` made it before the week brief: the ceilings, the first
    position, the outline, the first week built with no brief, and the empty phases."""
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
    return MadePlan(
        inputs=inputs,
        first_position=position,
        ceilings=found,
        outline=outline,
        built=built,
        empty_phases={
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
        },
    )


@given(plan_inputs())
def test_with_no_brief_and_no_brick_day_a_plan_is_made_as_before_the_brief(
    drawn: PlanInputs,
) -> None:
    # `plan_inputs` draws brick days; they are taken away here. It draws no double
    # threshold day (double-threshold days, stage 3): a plan with none is as before.
    inputs = replace(drawn, preferences=replace(drawn.preferences, bricks=()))
    assert inputs.doubles == ()

    answer = make_plan(inputs)

    assert answer == made_before_the_brief(inputs)
    if isinstance(answer, MadePlan):
        assert answer.bricks_asked == ()


@given(st.data())
def test_the_split_on_the_steps_always_passes_the_check(data: st.DataObject) -> None:
    limits: BriefLimits = data.draw(brief_limits())
    # Each planned sport a weight from 0 to 20, not all 0: its share is its weight
    # over their sum.
    weights = data.draw(
        st.lists(
            st.integers(0, 20), min_size=len(limits.sports), max_size=len(limits.sports)
        ).filter(any)
    )
    total = sum(weights)
    shares = {
        sport: Fraction(weight, total) for sport, weight in zip(limits.sports, weights, strict=True)
    }

    split = on_the_steps(shares)

    assert check(WeekBrief(split=split), limits) is None


@given(st.data())
def test_a_plan_with_the_athletes_split_is_made_or_refused_and_its_copy_reads_it_back(
    data: st.DataObject,
) -> None:
    """A plan made with the athlete's own split of its sports (events, stage 3), drawn on
    the grid, never raises, and the copy of its inputs reads that split back, through
    JSON too, as `PlanInputs.split` holds it."""
    inputs: PlanInputs = data.draw(plan_inputs())
    split = data.draw(athlete_splits(inputs.sports))

    answer = make_plan(replace(inputs, split=split))

    assert isinstance(answer, MadePlan | Refusal)
    if not isinstance(answer, MadePlan):
        return
    copy = parameters(answer)
    assert split_planned(copy) == split
    assert split_planned(json.loads(json.dumps(copy))) == split


@given(st.data())
def test_a_plan_with_double_days_is_made_or_refused_and_its_copy_reads_them_back(
    data: st.DataObject,
) -> None:
    """A plan whose file has a `double_days` block laid on (2 a week, 6 hours apart) and
    with double threshold days drawn, any weekdays in weekday order (double-threshold
    days, stage 3), never raises, and the copy of its inputs reads those days back,
    through JSON too; a plan with none writes no key."""
    inputs: PlanInputs = data.draw(plan_inputs())
    doubles = tuple(day for day in WEEKDAYS if data.draw(st.booleans(), label=day))
    laid = replace(inputs, methodology=double_days_laid(inputs.methodology), doubles=doubles)

    answer = make_plan(laid)

    assert isinstance(answer, MadePlan | Refusal)
    if not isinstance(answer, MadePlan):
        return
    copy = parameters(answer)
    assert ("doubles" in copy["preferences"]) == bool(doubles)
    assert doubles_planned(copy) == doubles
    assert doubles_planned(json.loads(json.dumps(copy))) == doubles


@given(plan_inputs(goal=True))
def test_a_plan_with_a_marker_goal_never_raises_and_its_outline_passes_its_checks(
    inputs: PlanInputs,
) -> None:
    """A plan that reads a marker goal (step 16 of stage 3, part 2) is made or refused and
    never raises; a plan made has an outline its own checks find nothing in, whose last
    week is the test week, a recovery week, and a copy that reads the goal back, through
    JSON too, at the place `focus.place_of` gives its week."""
    answer = make_plan(inputs)

    assert isinstance(answer, MadePlan | Refusal)
    if not isinstance(answer, MadePlan):
        assert answer.sentence == SENTENCES[answer.case]
        return
    goal = inputs.goal
    assert goal is not None
    assert validate_outline(answer.outline, inputs.methodology, inputs.fitness) == []
    last = answer.outline.weeks[-1]
    assert last.week == focus.test_week(goal)
    assert last.kind == "recovery"
    assert answer.first_position == 0
    planned = marker_planned(json.loads(json.dumps(parameters(answer))))
    assert planned is not None
    assert planned.goal == goal
    assert planned.place == focus.place_of(goal, inputs.week, cycle_weeks(inputs.methodology))


@given(plan_inputs())
def test_a_plan_with_no_marker_goal_writes_none(inputs: PlanInputs) -> None:
    answer = make_plan(inputs)

    if isinstance(answer, MadePlan):
        assert "marker" not in parameters(answer)
        assert marker_planned(parameters(answer)) is None
        assert all(one.focus is None for one in answer.outline.phases)
