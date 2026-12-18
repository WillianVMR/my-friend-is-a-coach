"""What the weekly rules did to a plan, in its copy (spec 13.2, 13.3; step 7 of stage 4,
ruling 5 of the checker).

The plans are the reference cyclist's of `tests.planner.test_plan`: the build week of 8
February 2027 and the recovery week of 15 February. The rules are made up: a raise held
or not, and the short intervals advancing from level 1 to 2 beside the long intervals
holding at 0.
"""

import json
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest

from app.adaptation.weekly import (
    BASIS_SENTENCES,
    LEVEL_SENTENCES,
    Adaptation,
    Basis,
    TemplateLevel,
    WeekLoad,
)
from app.athlete.week import week_of
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.plan import MadePlan
from app.planner.stored import (
    NOT_COMPARED,
    adaptation_keys,
    adaptation_planned,
    parameters,
    report_confirmed,
    rules_changed,
    same_inputs,
)
from tests.planner.test_plan import BUILD_MONDAY, RECOVERY_MONDAY, made, reference_inputs

SHORT, LONG = "bike_short_intervals", "bike_long_intervals"
REPORT = uuid.UUID("0192b0c4-7a30-7000-8000-000000000001")
WRITTEN = datetime(2027, 2, 8, 0, 27, tzinfo=UTC)


def rules(monday: date, *, raise_held: bool) -> Adaptation:
    week = week_of(monday)
    judged = week_of(date.fromordinal(monday.toordinal() - 7))
    return Adaptation(
        week=week,
        load=WeekLoad(
            week=judged,
            target=200.0,
            done=240.0 if raise_held else 200.0,
            ratio=1.2 if raise_held else 1.0,
            verdict="above" if raise_held else "within",
            unjudged=None,
        ),
        basis=Basis(
            reference_load=240.0,
            reference_monday=judged.first_day,
            raise_held=raise_held,
            rule="raise_held" if raise_held else "builds_as_planned",
        ),
        templates=(
            TemplateLevel(SHORT, 1, (), 2, 2, 2, "advances"),
            TemplateLevel(LONG, 0, (), 0, 2, 0, "holds"),
        ),
        last_planned={SHORT: 1},
        proposal=None,
    )


def through_json(value: Any) -> Any:
    return json.loads(json.dumps(value))


def a_plan(monday: date = BUILD_MONDAY, *, raise_held: bool = False, brief: Any = None) -> MadePlan:
    return made(replace(reference_inputs(monday), raise_held=raise_held, brief=brief))


BASIS = {"part": "basis", "rule": "raise_held", "sentence": BASIS_SENTENCES["raise_held"]}
ADVANCES = {
    "part": "template",
    "rule": "advances",
    "sentence": LEVEL_SENTENCES["advances"],
    "template_id": SHORT,
    "level": 1,
    "after": 2,
}


def test_the_raise_held_is_written_only_when_held_and_compared() -> None:
    plain = through_json(parameters(a_plan()))
    held = through_json(parameters(a_plan(raise_held=True)))

    assert "raise_held" not in plain
    assert held["raise_held"] is True
    assert "raise_held" not in NOT_COMPARED
    assert not same_inputs(plain, held)


def test_a_copy_stored_before_this_step_is_the_same_inputs_as_one_with_the_new_keys() -> None:
    """A plan stored before step 7 has none of the new keys and still answers for the same
    inputs: the report confirmed and what the rules changed are not compared."""
    plan = a_plan()
    old = through_json(parameters(plan))
    new = through_json(
        parameters(plan)
        | adaptation_keys(
            plan, rules(BUILD_MONDAY, raise_held=False), (REPORT, date(2027, 2, 1), WRITTEN)
        )
    )

    assert {"adaptation_report", "rules_changed"} <= NOT_COMPARED
    assert same_inputs(old, new)
    assert same_inputs(new, old)
    assert adaptation_planned(old) is None
    assert report_confirmed(old) is None
    assert report_confirmed(new) == REPORT


def test_what_acted_on_a_build_week_with_the_raise_held() -> None:
    plan = a_plan(raise_held=True)

    assert rules_changed(plan, rules(BUILD_MONDAY, raise_held=True)) == [BASIS, ADVANCES]


def test_a_raise_not_held_lists_the_template_alone() -> None:
    assert rules_changed(a_plan(), rules(BUILD_MONDAY, raise_held=False)) == [ADVANCES]


def test_a_recovery_week_lists_no_raise_held() -> None:
    plan = a_plan(RECOVERY_MONDAY, raise_held=True)
    assert plan.outline.weeks[0].kind == "recovery"

    assert rules_changed(plan, rules(RECOVERY_MONDAY, raise_held=True)) == [ADVANCES]


def test_a_brief_that_sets_the_load_lists_no_raise_held() -> None:
    plan = a_plan(raise_held=True, brief=WeekBrief(load=200.0))

    assert rules_changed(plan, rules(BUILD_MONDAY, raise_held=True)) == [ADVANCES]


@pytest.mark.parametrize(
    ("keys", "listed"),
    [
        # The brief chose the key's level: the rules did not set it.
        ((KeyChoice(SHORT, 1),), False),
        ((KeyChoice(SHORT, 3),), False),
        # Asked with no level: the engine's level, the rules', stands.
        ((KeyChoice(SHORT),), True),
        # Another key's level chosen.
        ((KeyChoice(LONG, 0),), True),
    ],
)
def test_a_template_is_listed_unless_the_brief_chose_its_level(
    keys: tuple[KeyChoice, ...], listed: bool
) -> None:
    plan = a_plan(brief=WeekBrief(keys=keys))

    found = rules_changed(plan, rules(BUILD_MONDAY, raise_held=False))

    assert found == ([ADVANCES] if listed else [])


def test_the_keys_are_read_back_as_written() -> None:
    plan = a_plan(raise_held=True)
    held = rules(BUILD_MONDAY, raise_held=True)

    with_report = adaptation_planned(
        through_json(
            parameters(plan) | adaptation_keys(plan, held, (REPORT, date(2027, 2, 1), WRITTEN))
        )
    )
    without = adaptation_planned(through_json(parameters(plan) | adaptation_keys(plan, held, None)))

    assert with_report is not None
    assert with_report.report == (REPORT, date(2027, 2, 1), WRITTEN)
    assert list(with_report.changes) == [BASIS, ADVANCES]
    assert without is not None
    assert without.report is None
    assert list(without.changes) == [BASIS, ADVANCES]


@pytest.mark.parametrize(
    "keys",
    [
        {"rules_changed": "none"},
        {"rules_changed": [], "adaptation_report": {"id": str(REPORT)}},
    ],
)
def test_keys_of_another_shape_are_refused(keys: dict[str, Any]) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        adaptation_planned(keys)
