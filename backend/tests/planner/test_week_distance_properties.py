"""Properties of the week builder and of the plan with a plan's distance (long distance,
stage 3, piece 2), over made-up inputs.

The examples come from the week strategies (`sports_week_inputs`, `bricks_week_inputs`,
`doubles_week_inputs`, with events near the week or not) and from `plan_inputs`; every
number in them is made up. A family of key templates for the half distance is laid on
the drawn file (`distances_laid`): right after each key template, a copy that differs
only by its id (`family_id`) and its distance. So the week of a plan of the half
distance must be the week of the file itself with each key session's template given
its family's id, and the week of a plan of no distance, or of a distance the file has
no family for, must be the week of the file itself, exactly. That holds that every
reader of a phase's key templates goes through the plan's group, and that a plan with
no distance is built as before.
"""

from collections.abc import Collection
from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, NamedFormat
from app.planner.model import PlannedSession
from app.planner.plan import MadePlan, PlanInputs, make_plan
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from tests.planner.templates import template_of
from tests.strategies import (
    bricks_week_inputs,
    distances_laid,
    doubles_week_inputs,
    family_id,
    plan_inputs,
    sports_week_inputs,
)

HALF: NamedFormat = "half"
FULL: NamedFormat = "full"


def key_ids(methodology: LoadedMethodology) -> frozenset[str]:
    """The ids of every key template of the file, in its base and every phase."""
    return frozenset(
        one.id for name in PHASE_NAMES for one in methodology.phase(name).key_sessions.templates
    )


def renamed(session: PlannedSession, ids: Collection[str]) -> PlannedSession:
    """The session with its template's id given the half family's when it is one of `ids`."""
    if session.template_id not in ids:
        return session
    return replace(session, template_id=family_id(HALF, template_of(session)))


def of_the_family(inputs: WeekInputs) -> WeekInputs:
    """The inputs as a plan of the half distance on the file with families reads them: the
    file with families, the distance, and every key template's id in the levels and the
    week before given its family's."""
    ids = key_ids(inputs.methodology)
    return replace(
        inputs,
        methodology=distances_laid(inputs.methodology),
        distance=HALF,
        levels={
            family_id(HALF, key) if key in ids else key: level
            for key, level in inputs.levels.items()
        },
        before=tuple(renamed(one, ids) for one in inputs.before),
    )


def built_renamed(answer: BuiltWeek | Refusal, ids: Collection[str]) -> BuiltWeek | Refusal:
    if isinstance(answer, Refusal):
        return answer
    sessions = tuple(renamed(one, ids) for one in answer.week.sessions)
    return replace(answer, week=replace(answer.week, sessions=sessions))


def week_strategies(events: bool) -> st.SearchStrategy[WeekInputs]:
    return st.one_of(
        sports_week_inputs(events=events),
        bricks_week_inputs(events=events),
        doubles_week_inputs(),
    )


def _a_plan_of_no_distance_is_built_as_on_the_file_itself(inputs: WeekInputs) -> None:
    laid = distances_laid(inputs.methodology)
    alone = build_week(inputs)

    assert build_week(replace(inputs, methodology=laid)) == alone
    # A distance the file has no family for takes the templates with none.
    assert build_week(replace(inputs, methodology=laid, distance=FULL)) == alone


@given(week_strategies(events=False))
def test_a_week_of_no_distance_or_another_is_the_week_of_the_file_itself(
    inputs: WeekInputs,
) -> None:
    _a_plan_of_no_distance_is_built_as_on_the_file_itself(inputs)


@given(week_strategies(events=True))
def test_with_events_a_week_of_no_distance_is_the_week_of_the_file_itself(
    inputs: WeekInputs,
) -> None:
    _a_plan_of_no_distance_is_built_as_on_the_file_itself(inputs)


def _a_plan_of_a_distance_takes_its_family_alone(inputs: WeekInputs) -> None:
    ids = key_ids(inputs.methodology)
    family = of_the_family(inputs)

    answer = build_week(family)

    assert isinstance(answer, BuiltWeek | Refusal)
    assert answer == built_renamed(build_week(inputs), ids)
    if isinstance(answer, BuiltWeek):
        family_ids = {family_id(HALF, one) for one in ids}
        for one in answer.week.sessions:
            # A key session is of the family alone; an easy one of a fill template.
            assert one.template_id not in ids
            assert one.key == (one.template_id in family_ids)


@given(week_strategies(events=False))
def test_a_week_of_a_distance_plans_its_family_alone_as_the_file_itself_plans_its_own(
    inputs: WeekInputs,
) -> None:
    _a_plan_of_a_distance_takes_its_family_alone(inputs)


@given(week_strategies(events=True))
def test_with_events_a_week_of_a_distance_plans_its_family_alone(inputs: WeekInputs) -> None:
    _a_plan_of_a_distance_takes_its_family_alone(inputs)


def made_renamed(made: MadePlan | Refusal | object, ids: Collection[str]) -> object:
    """What a plan made comes to, its inputs aside, with the key templates' ids given the
    half family's."""
    if not isinstance(made, MadePlan):
        return made
    return (
        made.first_position,
        dict(made.ceilings),
        made.outline,
        built_renamed(made.built, ids),
        dict(made.empty_phases),
        made.bricks_asked,
    )


def made_as(made: MadePlan | Refusal | object) -> object:
    return made_renamed(made, ())


@given(plan_inputs())
def test_a_plan_of_no_distance_is_the_plan_of_the_file_itself(inputs: PlanInputs) -> None:
    laid = distances_laid(inputs.methodology)
    alone = made_as(make_plan(inputs))

    assert made_as(make_plan(replace(inputs, methodology=laid))) == alone
    assert made_as(make_plan(replace(inputs, methodology=laid, distance=FULL))) == alone


@given(plan_inputs())
def test_a_plan_of_a_distance_plans_its_family_alone_as_the_file_itself_plans_its_own(
    inputs: PlanInputs,
) -> None:
    ids = key_ids(inputs.methodology)
    before = inputs.before
    family = replace(
        inputs,
        methodology=distances_laid(inputs.methodology),
        distance=HALF,
        levels={
            family_id(HALF, key) if key in ids else key: level
            for key, level in inputs.levels.items()
        },
        before=None
        if before is None
        else replace(before, sessions=tuple(renamed(one, ids) for one in before.sessions)),
    )

    made = make_plan(family)

    assert made_as(made) == made_renamed(make_plan(inputs), ids)
    if isinstance(made, MadePlan):
        assert all(one.template_id not in ids for one in made.built.week.sessions)
