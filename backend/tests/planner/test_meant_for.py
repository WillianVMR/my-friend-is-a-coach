"""Whether the methodology chosen is meant for the plan's goal (spec 9.6; long distance,
stage 3, piece 6): `store.meant_for_goal`, the one rule behind the warning that Settings'
Methodology and `GET /plan` answer.

The files are the shipped Long distance file, meant for a half or a full distance
triathlon, the shipped Polarized file, meant for anything, and made-up copies of the
Polarized file with what it is meant for laid on. Every goal is made up.
"""

import pytest

from app.db.models import Goal
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import MeantFor
from app.planner.store import NOT_MEANT_FOR_GOAL, meant_for_goal
from tests.strategies import Shown, shown_polarized

LONG_DISTANCE = load_file(INSTALLED_DIR / "long_distance.yaml")


def meant_for(meant: MeantFor) -> LoadedMethodology:
    """The shipped Polarized file with `meant` laid on."""
    polarized = shown_polarized()
    return Shown(
        methodology=polarized.methodology.model_copy(update={"meant_for": meant}),
        sha256=polarized.sha256,
        file_name=polarized.file_name,
        phases=polarized.phases,
    )


def an_event(discipline: str, format: str | None = None) -> Goal:
    return Goal(type="event", discipline=discipline, format=format, priority="A")


def test_the_long_distance_file_is_meant_for_a_half_or_a_full_triathlon() -> None:
    assert meant_for_goal(an_event("triathlon", "half"), LONG_DISTANCE)
    assert meant_for_goal(an_event("triathlon", "full"), LONG_DISTANCE)


@pytest.mark.parametrize(
    "event",
    [
        # No event: none set, or a marker goal in force, which is no A event.
        None,
        an_event("cycling"),
        an_event("running"),
        an_event("swimming"),
        an_event("triathlon", "custom"),
        an_event("triathlon", "sprint"),
        an_event("triathlon", "olympic"),
    ],
    ids=repr,
)
def test_no_event_another_discipline_a_custom_triathlon_or_another_format_is_not_meant_for(
    event: Goal | None,
) -> None:
    assert not meant_for_goal(event, LONG_DISTANCE)


@pytest.mark.parametrize(
    "event",
    [
        None,
        an_event("cycling"),
        an_event("running"),
        an_event("triathlon", "custom"),
        an_event("triathlon", "sprint"),
        an_event("triathlon", "full"),
    ],
    ids=repr,
)
def test_a_file_that_says_nothing_of_what_it_is_meant_for_is_meant_for_any_goal(
    event: Goal | None,
) -> None:
    assert shown_polarized().methodology.meant_for is None
    assert meant_for_goal(event, shown_polarized())


@pytest.mark.parametrize("format", ["sprint", "olympic", "half", "full", "custom"])
def test_a_triathlon_file_that_names_no_format_is_meant_for_every_triathlon(format: str) -> None:
    file = meant_for(MeantFor(discipline="triathlon"))

    assert meant_for_goal(an_event("triathlon", format), file)
    assert not meant_for_goal(an_event("cycling"), file)
    assert not meant_for_goal(None, file)


def test_a_file_of_one_discipline_is_meant_for_an_event_of_that_discipline_alone() -> None:
    file = meant_for(MeantFor(discipline="cycling"))

    assert meant_for_goal(an_event("cycling"), file)
    assert not meant_for_goal(an_event("running"), file)
    assert not meant_for_goal(an_event("triathlon", "half"), file)
    assert not meant_for_goal(None, file)


def test_a_file_that_names_one_format_is_meant_for_that_format_alone() -> None:
    file = meant_for(MeantFor(discipline="triathlon", formats=("olympic",)))

    assert meant_for_goal(an_event("triathlon", "olympic"), file)
    for format in ("sprint", "half", "full", "custom"):
        assert not meant_for_goal(an_event("triathlon", format), file)


def test_the_warning_is_one_fixed_sentence_with_no_number() -> None:
    assert NOT_MEANT_FOR_GOAL == (
        "Your goal is not what this methodology is meant for, so a plan takes none of its"
        " race-specific sessions."
    )
    assert not any(character.isdigit() for character in NOT_MEANT_FOR_GOAL)
