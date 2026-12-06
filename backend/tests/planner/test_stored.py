"""The stored form of a plan, as plain JSON (`app.planner.stored`).

Every number is made up: the steps of `tests.planner.plans`, the reference
cyclist of `tests.planner.reference` and the inputs of `tests.strategies`.
"""

import json
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from hypothesis import given

from app.planner.model import PlannedRepeat, PlannedStep, Snapshot
from app.planner.plan import Before, MadePlan, make_plan
from app.planner.stored import (
    parameters,
    same_inputs,
    snapshot_from_json,
    snapshot_to_json,
    steps_from_json,
    steps_to_json,
    zones_from_json,
    zones_to_json,
)
from app.planner.week import BuiltWeek, WeekInputs, build_week
from app.planner.zones import TimeInZones
from tests.planner.plans import lthr_step, step
from tests.planner.test_plan import BUILD_MONDAY, EARLIER_PLAN, reference_inputs
from tests.strategies import week_inputs


def through_json(value: Any) -> Any:
    """What a JSON column gives back."""
    return json.loads(json.dumps(value))


# --- steps ---------------------------------------------------------------------------------

# A warm-up by power, a repeat of a work step by power and an easy one by heart
# rate, and a cool-down: every shape a session's steps take.
ITEMS = (
    step(600, kind="warmup", range=(0.5, 0.6), resolved=(125, 150)),
    PlannedRepeat(
        count=3,
        steps=(
            step(180, range=(1.05, 1.2), resolved=(263, 300)),
            lthr_step(120, range=(0.7, 0.8), power_equivalent=(0.55, 0.65), resolved=(112, 128)),
        ),
    ),
    step(300, kind="cooldown", range=(0.5, 0.6), resolved=(125, 150)),
)

STORED_ITEMS = [
    {
        "kind": "warmup",
        "seconds": 600,
        "anchor": "ftp",
        "fraction": [0.5, 0.6],
        "power_equivalent": None,
        "resolved": [125, 150],
    },
    {
        "repeat": 3,
        "steps": [
            {
                "kind": "work",
                "seconds": 180,
                "anchor": "ftp",
                "fraction": [1.05, 1.2],
                "power_equivalent": None,
                "resolved": [263, 300],
            },
            {
                "kind": "work",
                "seconds": 120,
                "anchor": "lthr",
                "fraction": [0.7, 0.8],
                "power_equivalent": [0.55, 0.65],
                "resolved": [112, 128],
            },
        ],
    },
    {
        "kind": "cooldown",
        "seconds": 300,
        "anchor": "ftp",
        "fraction": [0.5, 0.6],
        "power_equivalent": None,
        "resolved": [125, 150],
    },
]


def test_steps_go_to_json_as_written() -> None:
    assert steps_to_json(ITEMS) == STORED_ITEMS


def test_steps_come_back_from_json() -> None:
    assert steps_from_json(through_json(STORED_ITEMS)) == ITEMS


# `ITEMS` and a ride's snapshot as the JSON text they were stored as before step 6 of stage
# 3 gave the stored form a run and a swim, keys sorted: a ride's stored form must stay
# byte for byte what it was, whole numbers as whole numbers.
ITEMS_TEXT = (
    '[{"anchor": "ftp", "fraction": [0.5, 0.6], "kind": "warmup", "power_equivalent": null, '
    '"resolved": [125, 150], "seconds": 600}, '
    '{"repeat": 3, "steps": [{"anchor": "ftp", "fraction": [1.05, 1.2], "kind": "work", '
    '"power_equivalent": null, "resolved": [263, 300], "seconds": 180}, '
    '{"anchor": "lthr", "fraction": [0.7, 0.8], "kind": "work", '
    '"power_equivalent": [0.55, 0.65], "resolved": [112, 128], "seconds": 120}]}, '
    '{"anchor": "ftp", "fraction": [0.5, 0.6], "kind": "cooldown", "power_equivalent": null, '
    '"resolved": [125, 150], "seconds": 300}]'
)
RIDE_SNAPSHOT_TEXT = '{"ftp": 250.0, "lthr": 160.0}'


def test_a_rides_stored_form_is_the_text_it_was_before_a_run_and_a_swim() -> None:
    assert json.dumps(steps_to_json(ITEMS), sort_keys=True) == ITEMS_TEXT
    assert (
        json.dumps(snapshot_to_json(Snapshot(ftp=250.0, lthr=160.0)), sort_keys=True)
        == RIDE_SNAPSHOT_TEXT
    )


def a_step(**changed: Any) -> dict[str, Any]:
    stored = dict(STORED_ITEMS[0])
    stored.update(changed)
    return {key: value for key, value in stored.items() if value != "left out"}


@pytest.mark.parametrize(
    "stored",
    [
        {"not": "a list"},
        ["not a step"],
        [a_step(extra=1)],
        [a_step(kind="left out")],
        [a_step(seconds=True)],
        [a_step(seconds=600.0)],
        [a_step(seconds="600")],
        [a_step(kind="sprint")],
        [a_step(anchor="pace")],
        [a_step(fraction=[0.5])],
        [a_step(fraction=[0.5, 0.6, 0.7])],
        [a_step(fraction="0.5-0.6")],
        [a_step(fraction=[0.5, True])],
        [a_step(resolved=[125.0, 150.0])],
        [a_step(power_equivalent=[0.55, 0.65])],
        [{"repeat": 2, "steps": [{"repeat": 2, "steps": [STORED_ITEMS[0]]}]}],
        [{"repeat": 2}],
        [{"repeat": True, "steps": [STORED_ITEMS[0]]}],
        [{"repeat": 2, "steps": STORED_ITEMS[0]}],
        [{"repeat": 2, "steps": [STORED_ITEMS[0]], "more": 1}],
    ],
)
def test_a_shape_of_steps_not_known_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match=r"step|repeat"):
        steps_from_json(stored)


# --- snapshots and zones -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("snapshot", "stored"),
    [
        (Snapshot(ftp=250.0, lthr=160.0), {"ftp": 250.0, "lthr": 160.0}),
        (Snapshot(ftp=250.0, lthr=None), {"ftp": 250.0, "lthr": None}),
        (Snapshot(ftp=None, lthr=None), {"ftp": None, "lthr": None}),
    ],
)
def test_a_snapshot_goes_there_and_back(snapshot: Snapshot, stored: dict[str, Any]) -> None:
    assert snapshot_to_json(snapshot) == stored
    assert snapshot_from_json(through_json(stored)) == snapshot


@pytest.mark.parametrize(
    "stored",
    [
        {"ftp": 250.0},
        {"ftp": 250.0, "lthr": 160.0, "max_hr": 190.0},
        {"ftp": "250", "lthr": None},
        {"ftp": True, "lthr": None},
        {"ftp": -250.0, "lthr": None},
        [250.0, 160.0],
    ],
)
def test_a_shape_of_snapshot_not_known_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match="snapshot"):
        snapshot_from_json(stored)


def test_time_in_zones_goes_there_and_back() -> None:
    zones = TimeInZones(low=3_600, moderate=1_200, high=540)

    assert zones_to_json(zones) == {"low": 3_600, "moderate": 1_200, "high": 540}
    assert zones_from_json(through_json(zones_to_json(zones))) == zones


@pytest.mark.parametrize(
    "stored",
    [
        {"low": 3_600, "moderate": 1_200},
        {"low": 3_600, "moderate": 1_200, "high": 540, "top": 0},
        {"low": 3_600.0, "moderate": 1_200, "high": 540},
        {"low": True, "moderate": 1_200, "high": 540},
        {"low": -1, "moderate": 1_200, "high": 540},
        [3_600, 1_200, 540],
    ],
)
def test_a_shape_of_zones_not_known_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match="zone"):
        zones_from_json(stored)


@given(week_inputs())
def test_every_built_sessions_steps_and_snapshot_come_back_from_json(inputs: WeekInputs) -> None:
    answer = build_week(inputs)

    if isinstance(answer, BuiltWeek):
        for session in answer.week.sessions:
            assert steps_from_json(through_json(steps_to_json(session.steps))) == session.steps
            assert snapshot_from_json(through_json(snapshot_to_json(session.snapshot))) == (
                session.snapshot
            )


# --- parameters ----------------------------------------------------------------------------

KEYS = {
    "version",
    "today",
    "week_start",
    "event",
    "template",
    "windows",
    "limits",
    "preferences",
    "snapshot",
    "levels",
    "reference_load",
    "fitness",
    "series_last_day",
    "first_position",
    "ceilings",
    "before",
}


def reference_plan() -> MadePlan:
    answer = make_plan(reference_inputs(BUILD_MONDAY))
    assert isinstance(answer, MadePlan)
    return answer


def test_the_parameters_hold_every_key_and_go_through_json() -> None:
    plan = reference_plan()
    inputs = plan.inputs

    found = parameters(plan)

    assert set(found) == KEYS
    assert through_json(found) == found
    assert found["version"] == 1
    assert found["today"] == "2027-02-06"
    assert found["week_start"] == "2027-02-08"
    assert found["event"] == {"name": "A made-up race", "day": "2027-03-28"}
    assert found["series_last_day"] == "2027-02-05"
    assert found["first_position"] == 0
    assert found["reference_load"] == inputs.reference_load
    assert found["fitness"] == inputs.fitness
    assert found["ceilings"] == dict(plan.ceilings)
    assert list(found["ceilings"]) == ["base", "build", "peak", "taper"]
    assert found["snapshot"] == {"ftp": 250.0, "lthr": 160.0}
    assert found["levels"] == {"bike_long_intervals": 1, "bike_short_intervals": 2}
    assert found["limits"] == {"max_sessions_per_day": 2, "weekly_minutes_max": 600}
    assert found["preferences"] == {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
    }
    # The reference template: Monday none, Saturday 07:00 to 12:00, any sport.
    assert list(found["template"]) == ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    assert found["template"]["mon"] == []
    assert found["template"]["sat"] == [{"start": "07:00", "end": "12:00", "sports": None}]
    # The week's seven days, 8 to 14 February 2027, each with its weekday's windows.
    assert list(found["windows"]) == [f"2027-02-{day:02d}" for day in range(8, 15)]
    assert found["windows"]["2027-02-08"] == []
    assert found["windows"]["2027-02-14"] == [{"start": "07:00", "end": "10:00", "sports": None}]
    # The reference week before comes from a plan with an event: no place in a cycle.
    assert found["before"] == {"plan": EARLIER_PLAN, "position": None}


def test_without_a_week_before_the_parameters_hold_null() -> None:
    answer = make_plan(replace(reference_inputs(BUILD_MONDAY), before=None))
    assert isinstance(answer, MadePlan)

    found = parameters(answer)

    assert "before" in found
    assert found["before"] is None


def test_a_week_before_with_a_place_in_the_cycle_is_held_with_it() -> None:
    inputs = replace(
        reference_inputs(BUILD_MONDAY),
        event=None,
        before=Before(plan="another made-up plan", position=2, sessions=()),
    )
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan)

    assert parameters(answer)["before"] == {"plan": "another made-up plan", "position": 2}


def test_an_outline_without_an_event_stores_null() -> None:
    inputs = replace(reference_inputs(BUILD_MONDAY), event=None, series_last_day=None)
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan)

    found = parameters(answer)

    assert found["event"] is None
    assert found["series_last_day"] is None


# --- same_inputs ---------------------------------------------------------------------------


def test_copies_that_differ_only_in_today_and_the_series_last_day_are_the_same() -> None:
    one = parameters(reference_plan())
    other = dict(one, today="2027-02-07", series_last_day=None)

    assert same_inputs(one, other)
    assert same_inputs(other, one)
    assert same_inputs(one, one)


@pytest.mark.parametrize("key", sorted(KEYS - {"today", "series_last_day"}))
def test_copies_that_differ_in_any_other_field_are_not_the_same(key: str) -> None:
    one = parameters(reference_plan())
    other = dict(one)
    other[key] = "something else"

    assert not same_inputs(one, other)
    assert not same_inputs(other, one)


def made_after(before: Before) -> dict[str, Any]:
    """The parameters of the reference week without an event, after `before`."""
    answer = make_plan(replace(reference_inputs(BUILD_MONDAY), event=None, before=before))
    assert isinstance(answer, MadePlan)
    return parameters(answer)


def test_copies_after_weeks_before_from_different_plans_are_not_the_same() -> None:
    # The same place and the same sessions, from two stored plans: the plans
    # named differ, and so may the sessions that place stands for.
    one = made_after(Before(plan="a made-up plan", position=1, sessions=()))
    other = made_after(Before(plan="another made-up plan", position=1, sessions=()))

    assert not same_inputs(one, other)
    assert not same_inputs(other, one)


def test_copies_after_weeks_before_at_different_places_are_not_the_same() -> None:
    one = made_after(Before(plan="a made-up plan", position=1, sessions=()))
    other = dict(one, before={"plan": "a made-up plan", "position": 0})

    assert not same_inputs(one, other)
    assert not same_inputs(other, one)


def test_a_copy_missing_a_field_is_not_the_same() -> None:
    one = parameters(reference_plan())
    other = {key: value for key, value in one.items() if key != "fitness"}

    assert not same_inputs(one, other)


def test_a_copy_with_one_day_of_windows_changed_is_not_the_same() -> None:
    one = parameters(reference_plan())
    other = through_json(one)
    other["windows"]["2027-02-09"] = []

    assert not same_inputs(one, other)
    assert same_inputs(one, through_json(one))
    assert date.fromisoformat(one["week_start"]) == BUILD_MONDAY


# --- what the stored form does not hold yet (piece 4 of step 6 of stage 3 replaces this) -----

# A made-up run step against threshold pace, and a made-up swim step by distance
# against CSS: 400 m at CSS + 4 to + 8 s/100 m with a CSS of 100 s/100 m.
RUN_STEP = PlannedStep(
    kind="work",
    seconds=3_600,
    anchor="threshold_pace",
    range=(0.80, 0.88),
    power_equivalent=None,
    resolved=(307, 338),
)
SWIM_STEP = PlannedStep(
    kind="work",
    seconds=424,
    anchor="css",
    range=(4.0, 8.0),
    power_equivalent=None,
    resolved=(104, 108),
    metres=400,
)


@pytest.mark.parametrize(
    "items",
    [
        (RUN_STEP,),
        (replace(SWIM_STEP, metres=None),),
        (SWIM_STEP,),
        (step(600), PlannedRepeat(count=2, steps=(RUN_STEP,))),
    ],
)
def test_a_step_of_a_run_or_a_swim_is_refused_rather_than_stored_without_its_anchor(
    items: tuple[Any, ...],
) -> None:
    with pytest.raises(ValueError, match="only the bike"):
        steps_to_json(items)


@pytest.mark.parametrize(
    "snapshot",
    [
        Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0),
        Snapshot(ftp=250.0, lthr=160.0, css=97.5),
        Snapshot(ftp=None, lthr=None, threshold_pace=270.0, css=97.5),
    ],
)
def test_a_snapshot_with_a_pace_or_a_css_is_refused_rather_than_stored_without_it(
    snapshot: Snapshot,
) -> None:
    with pytest.raises(ValueError, match="only the bike"):
        snapshot_to_json(snapshot)


@pytest.mark.parametrize("anchor", ["threshold_pace", "css"])
def test_a_stored_step_against_a_run_or_swim_anchor_is_not_read_yet(anchor: str) -> None:
    with pytest.raises(ValueError, match="anchor"):
        steps_from_json([a_step(anchor=anchor, power_equivalent=None)])
