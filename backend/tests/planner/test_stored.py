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
from hypothesis import strategies as st

from app.athlete.availability import WEEKDAYS, Weekday
from app.athlete.bricks import BrickKind
from app.methodology.schema import Sport
from app.planner.model import PlannedRepeat, PlannedSession, PlannedStep, Snapshot
from app.planner.plan import Before, MadePlan, make_plan
from app.planner.stored import (
    bricks_planned,
    parameters,
    same_inputs,
    snapshot_from_json,
    snapshot_to_json,
    sports_planned,
    steps_from_json,
    steps_to_json,
    zones_from_json,
    zones_to_json,
)
from app.planner.week import BuiltWeek, WeekInputs, build_week
from app.planner.zones import TimeInZones
from tests.planner.plans import lthr_step, step
from tests.planner.test_plan import BUILD_MONDAY, EARLIER_PLAN, reference_inputs, sports_inputs
from tests.strategies import SETS_OF_SPORTS, sessions, sports_week_inputs, week_inputs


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


# --- a run's and a swim's steps and thresholds (a ruling of step 6 of stage 3) ---------------

# A made-up run step against threshold pace: an hour at 0.80-0.88 of threshold
# speed with a threshold pace of 270 s/km, 270 / 0.88 = 306.8 -> 307 and
# 270 / 0.80 = 337.5 -> 338 s/km.
RUN_STEP = PlannedStep(
    kind="work",
    seconds=3_600,
    anchor="threshold_pace",
    range=(0.80, 0.88),
    power_equivalent=None,
    resolved=(307, 338),
)
# A made-up swim step by distance against CSS: 400 m at CSS + 4 to + 8 s/100 m with a
# CSS of 100 s/100 m, 104 to 108 s/100 m, so 400 m at 106 s/100 m takes 424 s.
SWIM_STEP = PlannedStep(
    kind="work",
    seconds=424,
    anchor="css",
    range=(4.0, 8.0),
    power_equivalent=None,
    resolved=(104, 108),
    metres=400,
)
# The same by time: five minutes, CSS - 2 to + 3 s/100 m, 98 to 103 s/100 m.
SWIM_BY_TIME = PlannedStep(
    kind="recovery",
    seconds=300,
    anchor="css",
    range=(-2.0, 3.0),
    power_equivalent=None,
    resolved=(98, 103),
)

STORED_RUN_STEP = {
    "kind": "work",
    "seconds": 3_600,
    "anchor": "threshold_pace",
    "fraction": [0.80, 0.88],
    "power_equivalent": None,
    "resolved": [307, 338],
}
STORED_SWIM_STEP = {
    "kind": "work",
    "seconds": 424,
    "anchor": "css",
    "offset": [4.0, 8.0],
    "power_equivalent": None,
    "resolved": [104, 108],
    "metres": 400,
}
STORED_SWIM_BY_TIME = {
    "kind": "recovery",
    "seconds": 300,
    "anchor": "css",
    "offset": [-2.0, 3.0],
    "power_equivalent": None,
    "resolved": [98, 103],
}


@pytest.mark.parametrize(
    ("one", "stored", "text"),
    [
        (
            RUN_STEP,
            STORED_RUN_STEP,
            '{"anchor": "threshold_pace", "fraction": [0.8, 0.88], "kind": "work", '
            '"power_equivalent": null, "resolved": [307, 338], "seconds": 3600}',
        ),
        (
            SWIM_BY_TIME,
            STORED_SWIM_BY_TIME,
            '{"anchor": "css", "kind": "recovery", "offset": [-2.0, 3.0], '
            '"power_equivalent": null, "resolved": [98, 103], "seconds": 300}',
        ),
        (
            SWIM_STEP,
            STORED_SWIM_STEP,
            '{"anchor": "css", "kind": "work", "metres": 400, "offset": [4.0, 8.0], '
            '"power_equivalent": null, "resolved": [104, 108], "seconds": 424}',
        ),
    ],
    ids=["run", "swim by time", "swim by distance"],
)
def test_a_step_of_a_run_or_a_swim_goes_there_and_back(
    one: PlannedStep, stored: dict[str, Any], text: str
) -> None:
    (written,) = steps_to_json((one,))

    assert written == stored
    assert json.dumps(written, sort_keys=True) == text
    assert steps_from_json(through_json([stored])) == (one,)


def test_a_repeat_of_swim_steps_goes_there_and_back() -> None:
    items = (PlannedRepeat(count=4, steps=(SWIM_STEP, SWIM_BY_TIME)),)

    written = steps_to_json(items)

    assert written == [{"repeat": 4, "steps": [STORED_SWIM_STEP, STORED_SWIM_BY_TIME]}]
    assert steps_from_json(through_json(written)) == items


def stored_like(base: dict[str, Any], **changed: Any) -> dict[str, Any]:
    stored = dict(base)
    stored.update(changed)
    return {key: value for key, value in stored.items() if value != "left out"}


@pytest.mark.parametrize(
    "stored",
    [
        # A step against CSS holds an offset, never a fraction.
        stored_like(STORED_SWIM_BY_TIME, offset="left out", fraction=[0.9, 1.0]),
        stored_like(STORED_SWIM_BY_TIME, fraction=[0.9, 1.0]),
        # Any other step holds a fraction, never an offset or metres.
        stored_like(STORED_RUN_STEP, fraction="left out", offset=[4.0, 8.0]),
        stored_like(STORED_RUN_STEP, offset=[4.0, 8.0]),
        stored_like(STORED_RUN_STEP, metres=400),
        stored_like(STORED_ITEMS[0], metres=400),
        # Metres are a whole number from 1 when they are there, and never null.
        stored_like(STORED_SWIM_STEP, metres=None),
        stored_like(STORED_SWIM_STEP, metres=400.0),
        stored_like(STORED_SWIM_STEP, metres="400"),
        stored_like(STORED_SWIM_STEP, metres=True),
        stored_like(STORED_SWIM_STEP, metres=0),
        # An offset is two finite numbers, low end first; and no power equivalent.
        stored_like(STORED_SWIM_STEP, offset=[8.0, 4.0]),
        stored_like(STORED_SWIM_STEP, offset=[4.0]),
        stored_like(STORED_SWIM_STEP, offset=[4.0, True]),
        stored_like(STORED_SWIM_STEP, power_equivalent=[0.5, 0.6]),
        stored_like(STORED_SWIM_STEP, power_equivalent="left out"),
        stored_like(STORED_SWIM_STEP, extra=1),
        # A threshold pace's fraction is above zero, as an FTP's is.
        stored_like(STORED_RUN_STEP, fraction=[0.0, 0.88]),
    ],
)
def test_a_shape_of_a_run_or_swim_step_not_known_is_refused(stored: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="step"):
        steps_from_json([stored])


def test_a_bad_anchor_is_refused_with_the_four_named() -> None:
    with pytest.raises(ValueError, match="ftp, lthr, threshold_pace or css"):
        steps_from_json([a_step(anchor="pace")])


def test_a_row_of_stage_2_reads_back_as_before() -> None:
    # Six keys a step and a snapshot of `ftp` and `lthr`, as every row stored so far.
    assert steps_from_json(through_json(STORED_ITEMS)) == ITEMS
    assert snapshot_from_json({"ftp": 250.0, "lthr": 160.0}) == Snapshot(ftp=250.0, lthr=160.0)


@pytest.mark.parametrize(
    ("snapshot", "stored", "text"),
    [
        (
            Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0),
            {"ftp": 250.0, "lthr": 160.0, "threshold_pace": 270.0},
            '{"ftp": 250.0, "lthr": 160.0, "threshold_pace": 270.0}',
        ),
        (
            Snapshot(ftp=250.0, lthr=None, css=97.5),
            {"ftp": 250.0, "lthr": None, "css": 97.5},
            '{"css": 97.5, "ftp": 250.0, "lthr": null}',
        ),
        (
            Snapshot(ftp=None, lthr=None, threshold_pace=270.0, css=97.5),
            {"ftp": None, "lthr": None, "threshold_pace": 270.0, "css": 97.5},
            '{"css": 97.5, "ftp": null, "lthr": null, "threshold_pace": 270.0}',
        ),
    ],
    ids=["threshold pace", "css", "both"],
)
def test_a_snapshot_with_a_pace_or_a_css_goes_there_and_back(
    snapshot: Snapshot, stored: dict[str, Any], text: str
) -> None:
    assert snapshot_to_json(snapshot) == stored
    assert json.dumps(snapshot_to_json(snapshot), sort_keys=True) == text
    assert snapshot_from_json(through_json(stored)) == snapshot


@pytest.mark.parametrize(
    "stored",
    [
        {"ftp": 250.0, "lthr": 160.0, "threshold_pace": None},
        {"ftp": 250.0, "lthr": 160.0, "css": None},
        {"ftp": 250.0, "lthr": 160.0, "threshold_pace": "270"},
        {"ftp": 250.0, "lthr": 160.0, "css": True},
        {"ftp": 250.0, "lthr": 160.0, "css": -97.5},
        {"ftp": 250.0, "threshold_pace": 270.0},
        {"lthr": 160.0, "css": 97.5},
        {"ftp": 250.0, "lthr": 160.0, "css": 97.5, "max_hr": 190.0},
    ],
)
def test_a_snapshot_with_a_pace_or_a_css_of_a_shape_not_known_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match="snapshot"):
        snapshot_from_json(stored)


@given(sessions([date(2027, 2, 8)]))
def test_every_drawn_sessions_steps_and_snapshot_come_back_from_json(
    session: PlannedSession,
) -> None:
    # Sessions of the three sports, against every anchor, swim steps by distance too.
    assert steps_from_json(through_json(steps_to_json(session.steps))) == session.steps
    assert snapshot_from_json(through_json(snapshot_to_json(session.snapshot))) == (
        session.snapshot
    )


def with_snapshot(snapshot: Snapshot) -> dict[str, Any]:
    """The parameters of the reference week made with `snapshot`."""
    answer = make_plan(replace(reference_inputs(BUILD_MONDAY), snapshot=snapshot))
    assert isinstance(answer, MadePlan)
    return parameters(answer)


def test_copies_that_differ_only_by_a_threshold_pace_or_a_css_are_not_the_same() -> None:
    ride = Snapshot(ftp=250.0, lthr=160.0)
    one = with_snapshot(ride)
    paced = with_snapshot(replace(ride, threshold_pace=270.0))
    other_pace = with_snapshot(replace(ride, threshold_pace=275.0))
    swum = with_snapshot(replace(ride, css=97.5))

    assert one["snapshot"] == {"ftp": 250.0, "lthr": 160.0}
    assert paced["snapshot"] == {"ftp": 250.0, "lthr": 160.0, "threshold_pace": 270.0}
    for first, second in [(one, paced), (one, swum), (paced, other_pace), (paced, swum)]:
        assert not same_inputs(first, second)
        assert not same_inputs(second, first)


def test_a_copy_with_a_pace_and_a_css_is_the_same_as_itself_read_back() -> None:
    copy = with_snapshot(Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=97.5))

    assert same_inputs(copy, through_json(copy))
    assert snapshot_from_json(through_json(copy)["snapshot"]) == Snapshot(
        ftp=250.0, lthr=160.0, threshold_pace=270.0, css=97.5
    )


# --- the sports of a plan and the long run's day (step 9 of stage 3) -------------------------


def copy_for(sports: tuple[Sport, ...], *, long_run_day: Weekday | None = "thu") -> dict[str, Any]:
    """The parameters of the reference build week planned for `sports`, with every
    threshold and the long run's day `long_run_day`."""
    inputs = replace(
        sports_inputs(sports),
        preferences=replace(reference_inputs(BUILD_MONDAY).preferences, long_run_day=long_run_day),
    )
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan), answer
    return parameters(answer)


def test_the_copy_of_a_plan_of_the_bike_alone_names_neither_sports_nor_a_long_run_day() -> None:
    # The long run's day is set, and the plan of the bike alone does not read it.
    found = copy_for(("bike",))

    assert set(found) == KEYS
    assert found["preferences"] == {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
    }
    assert found["version"] == 1


def test_the_copy_of_a_plan_of_three_sports_holds_them_and_the_long_run_day() -> None:
    found = copy_for(("bike", "run", "swim"))

    assert set(found) == KEYS | {"sports"}
    assert found["sports"] == ["bike", "run", "swim"]
    assert found["preferences"] == {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
        "long_run_day": "thu",
    }
    assert found["version"] == 1
    assert through_json(found) == found


def test_the_copy_of_a_plan_with_the_run_holds_no_long_run_day_as_null() -> None:
    found = copy_for(("bike", "run"), long_run_day=None)

    assert found["sports"] == ["bike", "run"]
    assert "long_run_day" in found["preferences"]
    assert found["preferences"]["long_run_day"] is None


def test_the_copy_of_a_plan_of_the_bike_and_the_swim_holds_no_long_run_day() -> None:
    found = copy_for(("bike", "swim"))

    assert found["sports"] == ["bike", "swim"]
    assert "long_run_day" not in found["preferences"]


def test_copies_that_differ_only_by_the_sports_are_not_the_same() -> None:
    # The same inputs but the sports; the ceilings and the first position are
    # what the plans worked out, so they are kept from the first copy to leave
    # the sports the only difference.
    one = copy_for(("bike",))
    other = dict(copy_for(("bike", "swim")), ceilings=one["ceilings"])
    another = dict(one, sports=["bike", "swim"])

    assert other["first_position"] == one["first_position"]
    assert not same_inputs(one, other)
    assert not same_inputs(other, one)
    assert same_inputs(other, another)
    assert not same_inputs(one, another)


def test_copies_with_the_run_that_differ_only_by_the_long_run_day_are_not_the_same() -> None:
    one = copy_for(("bike", "run", "swim"), long_run_day="thu")
    other = copy_for(("bike", "run", "swim"), long_run_day="wed")
    by_hand = through_json(one)
    by_hand["preferences"]["long_run_day"] = "wed"

    assert not same_inputs(one, by_hand)
    assert not same_inputs(by_hand, one)
    # The two plans differ by the long run's day, and maybe by more.
    assert not same_inputs(one, other)


# The sets of sports without the run, and a long run's day: none or a weekday. The
# preferences' own checks do not bind the week builder, so any weekday is drawn.
WITHOUT_THE_RUN = st.sampled_from([one for one in SETS_OF_SPORTS if "run" not in one])
LONG_RUN_DAYS = st.none() | st.sampled_from(WEEKDAYS)


@given(sports_week_inputs(), WITHOUT_THE_RUN, LONG_RUN_DAYS, LONG_RUN_DAYS)
def test_a_week_without_the_run_is_the_same_whatever_the_long_run_day(
    inputs: WeekInputs,
    sports: tuple[Sport, ...],
    one_day: Weekday | None,
    other_day: Weekday | None,
) -> None:
    # The proof that the copy may leave the long run's day out of a plan
    # without the run: nothing the week builder answers reads it then. The
    # sports drawn by `sports_week_inputs` are replaced by a set without the
    # run, and two days are drawn over the same other inputs.
    planned = replace(inputs, sports=sports)

    one = build_week(
        replace(planned, preferences=replace(inputs.preferences, long_run_day=one_day))
    )
    other = build_week(
        replace(planned, preferences=replace(inputs.preferences, long_run_day=other_day))
    )

    assert one == other


@pytest.mark.parametrize("sports", SETS_OF_SPORTS)
def test_the_sports_of_a_stored_plan_are_read_back_from_its_copy(sports: tuple[Sport, ...]) -> None:
    # The bike alone is written as no key at all, and read back as the bike alone.
    assert sports_planned(through_json(copy_for(sports))) == sports


def test_a_copy_without_sports_is_of_the_bike_alone() -> None:
    assert sports_planned({"today": "2027-01-13"}) == ("bike",)


@pytest.mark.parametrize(
    "stored",
    [[], ["run", "bike"], ["bike", "bike"], ["ski"], "bike", None, [1]],
    ids=["none", "out of order", "twice", "unknown", "not a list", "null", "not text"],
)
def test_sports_stored_in_another_shape_are_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match="a plan's sports are one or more of bike, run and swim"):
        sports_planned({"sports": stored})


# --- the bricks of a plan (the brick step of stage 3) ------------------------------------------


def copy_with_bricks(
    sports: tuple[Sport, ...], bricks: tuple[tuple[Weekday, BrickKind], ...]
) -> dict[str, Any]:
    """The parameters of the reference build week planned for `sports`, with these bricks
    asked."""
    inputs = sports_inputs(sports)
    inputs = replace(inputs, preferences=replace(inputs.preferences, bricks=bricks))
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan), answer
    return parameters(answer)


def test_the_copy_of_a_plan_of_the_bike_alone_names_no_brick() -> None:
    # A brick of the bike and the run is asked; the plan of the bike alone does
    # not read it, so its copy is as it was.
    found = copy_with_bricks(("bike",), (("wed", "bike_run"),))

    assert set(found) == KEYS
    assert found["preferences"] == {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
    }


def test_the_copy_of_a_plan_holds_the_bricks_it_reads_in_weekday_order() -> None:
    found = copy_with_bricks(("bike", "run", "swim"), (("tue", "swim_bike"), ("sat", "bike_run")))

    assert found["preferences"]["bricks"] == [["tue", "swim_bike"], ["sat", "bike_run"]]
    assert found["version"] == 1
    assert through_json(found) == found
    assert bricks_planned(through_json(found)) == (("tue", "swim_bike"), ("sat", "bike_run"))


def test_a_brick_of_a_sport_not_planned_is_not_in_the_copy() -> None:
    found = copy_with_bricks(("bike", "swim"), (("tue", "swim_bike"), ("sat", "bike_run")))

    assert found["preferences"]["bricks"] == [["tue", "swim_bike"]]


def test_a_copy_whose_bricks_are_all_of_sports_not_planned_names_none() -> None:
    found = copy_with_bricks(("bike", "swim"), (("sat", "bike_run"),))

    assert "bricks" not in found["preferences"]
    assert bricks_planned(found) == ()


def test_copies_that_differ_only_by_a_brick_are_not_the_same() -> None:
    one = copy_with_bricks(("bike", "run", "swim"), (("tue", "swim_bike"),))
    by_hand = through_json(one)
    by_hand["preferences"]["bricks"] = [["tue", "swim_run"]]
    without = through_json(one)
    del without["preferences"]["bricks"]

    assert not same_inputs(one, by_hand)
    assert not same_inputs(one, without)
    assert not same_inputs(without, one)
    assert same_inputs(one, through_json(one))


@pytest.mark.parametrize(
    "stored",
    [
        [],
        "tue",
        None,
        [["tue"]],
        [["tue", "swim_bike", "x"]],
        [["someday", "swim_bike"]],
        [["tue", "ski_run"]],
        [["tue", ["swim"]]],
        [["sat", "bike_run"], ["tue", "swim_bike"]],
        [["tue", "swim_bike"], ["tue", "swim_run"]],
    ],
    ids=[
        "none",
        "not a list",
        "null",
        "one",
        "three",
        "no weekday",
        "no kind",
        "kind not text",
        "out of order",
        "twice",
    ],
)
def test_bricks_stored_in_another_shape_are_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match="a plan's brick"):
        bricks_planned({"preferences": {"bricks": stored}})
