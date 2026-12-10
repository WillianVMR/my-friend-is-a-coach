"""A plan's distance (long distance, stage 3, piece 2): the phase a plan of a distance reads,
the inputs that refuse what is not one, the one place that decides it, its stored copy,
whether the run's LTHR is read, and the event changed by it.

The files with families are the shipped Polarized file and the made-up files of
`tests.strategies` with a family of key templates for the half distance laid on
(`distances_laid`: right after each key template, a copy of it for the half distance,
its id given `half_` before it). Every row and value is made up.
"""

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from app.api.plan import event_changed
from app.athlete.week import week_of
from app.db.models import Goal
from app.methodology.loader import LoadedMethodology
from app.methodology.schema import PHASE_NAMES, HrCeiling, Methodology, NamedFormat
from app.planner.distance import hold_distance, planned_phase
from app.planner.plan import Event, MadePlan, make_plan
from app.planner.reads import reads_run_lthr
from app.planner.store import own_distance
from app.planner.stored import NOT_COMPARED, distance_planned, parameters, same_inputs
from tests.planner.test_plan import BUILD_MONDAY, reference_inputs
from tests.planner.test_stored import through_json
from tests.strategies import (
    Shown,
    distances_laid,
    family_id,
    shown_norwegian,
    shown_polarized,
    shown_pyramidal,
)

HALF: NamedFormat = "half"
SHIPPED = (shown_polarized(), shown_pyramidal(), shown_norwegian())


def laid() -> LoadedMethodology:
    return distances_laid(shown_polarized())


# --- the phase a plan of a distance reads ------------------------------------------------------


@pytest.mark.parametrize("shipped", SHIPPED, ids=repr)
@pytest.mark.parametrize("distance", [None, "sprint", "olympic", "half", "full"])
def test_a_file_that_reads_no_distance_gives_every_plan_its_phases_themselves(
    shipped: LoadedMethodology, distance: NamedFormat | None
) -> None:
    for name in PHASE_NAMES:
        assert planned_phase(shipped, name, distance) is shipped.phase(name)


def test_a_plan_of_a_distance_reads_its_family_alone_in_the_files_order() -> None:
    file = laid()
    for name in PHASE_NAMES:
        own = shown_polarized().phase(name)
        found = planned_phase(file, name, HALF)

        assert [one.id for one in found.key_sessions.templates] == [
            family_id(HALF, one.id) for one in own.key_sessions.templates
        ]
        assert all(one.distance == HALF for one in found.key_sessions.templates)
        # Every other block is the phase's own.
        assert found.model_copy(update={"key_sessions": own.key_sessions}) == file.phase(
            name
        ).model_copy(update={"key_sessions": own.key_sessions})


@pytest.mark.parametrize("distance", [None, "sprint", "olympic", "full"])
def test_a_plan_of_no_distance_or_of_one_with_no_family_reads_the_templates_with_none(
    distance: NamedFormat | None,
) -> None:
    file = laid()
    for name in PHASE_NAMES:
        found = planned_phase(file, name, distance)

        assert found.key_sessions.templates == shown_polarized().phase(name).key_sessions.templates


@pytest.mark.parametrize("distance", ["custom", "", "Half", "70.3", 1, True, ("half",)])
def test_what_is_not_a_named_format_is_no_distance(distance: object) -> None:
    with pytest.raises(ValueError, match="a plan's distance is a named triathlon format"):
        hold_distance(distance)


@pytest.mark.parametrize("distance", ["custom", "", 0])
def test_the_week_and_the_plan_refuse_a_distance_that_is_not_a_named_format(
    distance: object,
) -> None:
    inputs = reference_inputs(BUILD_MONDAY)
    with pytest.raises(ValueError, match="a plan's distance"):
        replace(inputs, distance=distance)  # type: ignore[arg-type]


# --- the one place that decides it ------------------------------------------------------------


def an_event(discipline: str, format: str | None) -> Goal:
    return Goal(type="event", discipline=discipline, format=format, priority="A")


@pytest.mark.parametrize("format", ["sprint", "olympic", "half", "full"])
def test_a_triathlon_of_a_format_the_files_key_templates_carry_gives_its_format(
    format: str,
) -> None:
    every = distances_laid(shown_polarized(), ("sprint", "olympic", "half", "full"))

    assert own_distance(an_event("triathlon", format), every) == format


@pytest.mark.parametrize("format", ["sprint", "olympic", "full"])
def test_a_triathlon_of_a_format_no_key_template_of_the_file_carries_gives_no_distance(
    format: str,
) -> None:
    # The file has a half family alone: a plan of another format takes the templates
    # with none, so it reads no distance.
    assert own_distance(an_event("triathlon", format), laid()) is None


def test_the_distances_a_file_carries_are_those_of_its_key_templates() -> None:
    assert laid().distances() == {"half"}
    assert distances_laid(shown_polarized(), ("half", "full")).distances() == {"half", "full"}
    for shipped in SHIPPED:
        assert shipped.distances() == frozenset()
        assert not shipped.reads_a_distance()
    assert laid().reads_a_distance()


@pytest.mark.parametrize(
    "event",
    [
        None,
        an_event("triathlon", "custom"),
        an_event("cycling", None),
        an_event("running", None),
        an_event("swimming", None),
    ],
)
def test_no_event_another_discipline_or_a_custom_triathlon_gives_no_distance(
    event: Goal | None,
) -> None:
    assert own_distance(event, laid()) is None


@pytest.mark.parametrize("shipped", SHIPPED, ids=repr)
def test_a_file_that_reads_no_distance_gives_none_whatever_the_event(
    shipped: LoadedMethodology,
) -> None:
    assert own_distance(an_event("triathlon", "half"), shipped) is None


# --- whether the run's LTHR is read -----------------------------------------------------------


def _ceiling_on_the_family(block: Methodology) -> Methodology:
    templates = tuple(
        one.model_copy(update={"hr_ceiling": HrCeiling(below_lthr=5)})
        if one.distance == HALF and one.sport == "run"
        else one
        for one in block.key_sessions.templates
    )
    return block.model_copy(
        update={"key_sessions": block.key_sessions.model_copy(update={"templates": templates})}
    )


def test_the_runs_lthr_is_read_for_a_heart_rate_ceiling_of_the_plans_group_alone() -> None:
    file = laid()
    ceilinged = Shown(
        methodology=_ceiling_on_the_family(file.methodology),
        sha256=file.sha256,
        file_name=file.file_name,
        phases={name: _ceiling_on_the_family(one) for name, one in file.phases.items()},
    )

    assert reads_run_lthr(ceilinged, ("bike", "run", "swim"), HALF)
    assert not reads_run_lthr(ceilinged, ("bike", "run", "swim"), None)
    assert not reads_run_lthr(ceilinged, ("bike", "run", "swim"), "full")
    assert not reads_run_lthr(ceilinged, ("bike", "swim"), HALF)


# --- the stored copy --------------------------------------------------------------------------


def copy_of(distance: NamedFormat | None) -> dict[str, Any]:
    """The copy of the reference build week of the cyclist made on the file with families
    with `distance`."""
    answer = make_plan(
        replace(reference_inputs(BUILD_MONDAY), methodology=laid(), distance=distance)
    )
    assert isinstance(answer, MadePlan), answer
    return parameters(answer)


def test_the_copy_of_a_plan_with_no_distance_is_the_copy_it_was_before() -> None:
    answer = make_plan(reference_inputs(BUILD_MONDAY))
    assert isinstance(answer, MadePlan)

    found = parameters(answer)

    assert "distance" not in found
    assert distance_planned(found) is None
    assert found == copy_of(None)


def test_the_copy_of_a_plan_with_a_distance_holds_it_and_reads_it_back() -> None:
    found = copy_of(HALF)

    assert found["distance"] == HALF
    assert found["version"] == 1
    assert distance_planned(found) == HALF
    assert distance_planned(through_json(found)) == HALF
    # Its levels name the templates with no distance, so its ceilings differ: the half
    # family stands at its first levels.
    assert set(found) == set(copy_of(None)) | {"distance"}


def test_copies_that_differ_only_by_the_distance_are_not_the_same() -> None:
    assert not same_inputs(copy_of(None), copy_of(HALF))
    assert not same_inputs(copy_of(HALF), copy_of("full"))
    assert same_inputs(copy_of(HALF), through_json(copy_of(HALF)))
    assert "distance" not in NOT_COMPARED


@pytest.mark.parametrize("stored", [None, "custom", "", "Half", 1, True, ["half"], {"half": 1}])
def test_a_distance_stored_in_another_shape_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match="a plan's distance"):
        distance_planned({"distance": stored})


# --- the event changed by its distance --------------------------------------------------------

MONDAY = date(2027, 1, 18)
TODAY = date(2027, 1, 13)
RACE = date(2027, 6, 6)
MADE_FOR = {"name": "A made-up race", "day": RACE.isoformat()}
NOW = Event(name="A made-up race", day=RACE)


@pytest.mark.parametrize(
    ("planned", "now", "changed"),
    [
        (None, None, False),
        (HALF, HALF, False),
        (HALF, "full", True),
        (HALF, None, True),
        (None, HALF, True),
    ],
)
def test_the_event_changed_when_the_distance_read_now_is_not_the_plans(
    planned: NamedFormat | None, now: NamedFormat | None, changed: bool
) -> None:
    found = event_changed(
        MADE_FOR,
        NOW,
        TODAY,
        week=week_of(MONDAY),
        planned_distance=planned,
        distance=now,
    )
    assert found is changed


def test_a_distance_read_after_the_plans_event_has_passed_is_no_change() -> None:
    after = date(2027, 6, 7)

    assert (
        event_changed(
            MADE_FOR, None, after, week=week_of(MONDAY), planned_distance=HALF, distance=None
        )
        is False
    )
