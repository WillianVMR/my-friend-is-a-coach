"""The stored form of a plan, as plain JSON (`app.planner.stored`).

Every number is made up: the steps of `tests.planner.plans`, the reference
cyclist of `tests.planner.reference` and the inputs of `tests.strategies`.
"""

import hashlib
import json
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.athlete.availability import WEEKDAYS, Weekday
from app.athlete.bricks import BrickKind
from app.athlete.week import week_of
from app.methodology.schema import Sport
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.model import EventDay, PlannedRepeat, PlannedSession, PlannedStep, Snapshot
from app.planner.plan import Before, BriefBy, MadePlan, brief_reading, make_plan
from app.planner.stored import (
    NOT_COMPARED,
    bricks_asked,
    bricks_planned,
    brief_filled,
    brief_from_json,
    brief_planned,
    brief_to_json,
    events_built,
    events_planned,
    load_as_typed_planned,
    parameters,
    same_inputs,
    snapshot_from_json,
    snapshot_to_json,
    split_planned,
    sports_planned,
    steps_from_json,
    steps_to_json,
    zones_from_json,
    zones_to_json,
)
from app.planner.week import BuiltWeek, WeekInputs, build_week
from app.planner.zones import TimeInZones
from tests.planner.plans import lthr_step, step
from tests.planner.test_plan import (
    A_BRIEF,
    A_EVENT,
    BUILD_MONDAY,
    C_EVENT,
    EARLIER_PLAN,
    SUNDAY_BRICK,
    a_week_before,
    brick_inputs,
    made,
    ramped_inputs,
    reference_inputs,
    sports_inputs,
    with_brief,
    with_events,
)
from tests.strategies import (
    SETS_OF_SPORTS,
    events_near,
    sessions,
    sports_week_inputs,
    week_inputs,
)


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


# The SHA-256 of the copy of the reference build week of the bike alone and of three
# sports, as JSON with its keys sorted: pinned on the commit before double threshold days
# (stage 3) and unchanged after it, since a plan that reads no double day writes nothing
# of them (`parameters`). A change to what a copy holds changes these on purpose.
PINNED_COPIES = {
    ("bike",): "011aeb6defd60b3b58bdb123a8fff83db530c9e99e502547ff471f319ca6414f",
    ("bike", "run", "swim"): "a50c4ff69efc4a7814874deb3de9f440975101bace14302409d456c6e3024154",
}


@pytest.mark.parametrize("sports", list(PINNED_COPIES))
def test_the_copy_of_a_plan_with_no_double_day_is_byte_for_byte_as_it_was(
    sports: tuple[Sport, ...],
) -> None:
    text = json.dumps(copy_for(sports), sort_keys=True)

    assert hashlib.sha256(text.encode()).hexdigest() == PINNED_COPIES[sports]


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


# --- the week brief (stage 3) ------------------------------------------------------------------

WHY = "A made-up reason"
# Every field of a brief set: `A_BRIEF` and the brick of bike then run on Sunday.
EVERY_FIELD = replace(A_BRIEF, bricks=SUNDAY_BRICK)
EVERY_FIELD_STORED = {
    "load": 400.0,
    "split": {"bike": 60, "run": 20, "swim": 20},
    "bricks": [["sun", "bike_run"]],
    "days": {"tue": ["swim"]},
    "keys": [
        {"template": "bike_long_intervals", "level": 1},
        {"template": "swim_long_intervals", "level": None},
    ],
    "long": {"bike": 7_200},
}


def copy_of(
    brief: WeekBrief | None,
    *,
    why: str | None = WHY,
    before: Before | None = None,
    by: BriefBy = "athlete",
) -> dict[str, Any]:
    """The parameters of the reference build week of the three sports with a brick day on
    Sunday, the week before `before` (the reference week before, of rides, unless told),
    made with `brief`, filled by `by`."""
    week_before = a_week_before(with_a_leg=False) if before is None else before
    inputs = replace(brick_inputs(week_before), brief=brief, brief_why=why, brief_by=by)
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan), answer
    return parameters(answer)


def test_the_copy_of_a_plan_with_no_brief_and_no_brick_day_names_neither() -> None:
    found = parameters(reference_plan())

    assert set(found) == KEYS
    assert brief_planned(found) is None
    assert brief_filled(found) is None
    assert bricks_asked(found) == ()


def test_a_brief_with_every_field_set_is_stored_and_read_back() -> None:
    found = copy_of(EVERY_FIELD)

    assert found["brief"] == EVERY_FIELD_STORED
    assert (found["brief_by"], found["brief_why"]) == ("athlete", WHY)
    assert found["bricks_asked"] == [["sun", "bike_run"]]
    assert found["version"] == 1
    assert through_json(found) == found
    assert brief_planned(through_json(found)) == EVERY_FIELD
    assert brief_filled(through_json(found)) == ("athlete", WHY)
    assert bricks_asked(through_json(found)) == SUNDAY_BRICK


@pytest.mark.parametrize(
    ("brief", "stored"),
    [
        (WeekBrief(load=0.0), {"load": 0.0}),
        (WeekBrief(split={"swim": 20, "bike": 80}), {"split": {"bike": 80, "swim": 20}}),
        (WeekBrief(bricks=()), {"bricks": []}),
        (
            WeekBrief(days={"sat": ("bike",), "tue": ("run", "swim")}),
            {"days": {"tue": ["run", "swim"], "sat": ["bike"]}},
        ),
        (WeekBrief(keys=()), {"keys": []}),
        (
            WeekBrief(keys=(KeyChoice("a", 0), KeyChoice("a"))),
            {"keys": [{"template": "a", "level": 0}, {"template": "a", "level": None}]},
        ),
        (WeekBrief(long={"run": 3_600, "bike": 9_000}), {"long": {"bike": 9_000, "run": 3_600}}),
        (WeekBrief(days={}), {"days": {}}),
        (WeekBrief(long={}), {"long": {}}),
    ],
)
def test_each_field_of_a_brief_goes_there_and_back(
    brief: WeekBrief, stored: dict[str, Any]
) -> None:
    found = brief_to_json(brief)

    # As text, so that the order of a mapping's keys counts too.
    assert json.dumps(found) == json.dumps(stored)
    assert brief_from_json(through_json(found)) == brief


def test_a_brief_with_no_why_stores_null() -> None:
    found = copy_of(WeekBrief(load=400.0), why=None)

    assert found["brief_why"] is None
    assert brief_filled(found) == ("athlete", None)


def test_a_brief_the_coach_filled_is_stored_and_read_back_as_the_coachs() -> None:
    found = copy_of(EVERY_FIELD, by="coach")

    assert (found["brief_by"], found["brief_why"]) == ("coach", WHY)
    assert brief_filled(through_json(found)) == ("coach", WHY)
    # Who filled it is not compared: the athlete's copy of the same brief is the same.
    assert same_inputs(found, copy_of(EVERY_FIELD))


def test_a_brief_with_nothing_set_is_not_stored() -> None:
    found = copy_of(WeekBrief())

    assert not {"brief", "brief_by", "brief_why"} & set(found)


def test_the_bricks_asked_are_stored_and_empty_when_the_week_is_asked_for_none() -> None:
    # After the reference week before, of rides with no leg: the brick is asked.
    asked = copy_of(None)
    # With no week before: none is asked, and the list says so.
    answer = make_plan(brick_inputs(None))
    assert isinstance(answer, MadePlan), answer
    none = parameters(answer)

    assert asked["bricks_asked"] == [["sun", "bike_run"]]
    assert bricks_asked(through_json(asked)) == SUNDAY_BRICK
    assert none["bricks_asked"] == []
    assert none["preferences"]["bricks"] == [["sun", "bike_run"]]
    assert bricks_asked(through_json(none)) == ()


def test_a_copy_without_bricks_asked_asks_every_brick_it_reads() -> None:
    # A plan stored before the week brief.
    old = {"preferences": {"bricks": [["tue", "swim_bike"], ["sat", "bike_run"]]}}

    assert bricks_asked(old) == (("tue", "swim_bike"), ("sat", "bike_run"))
    assert bricks_asked({}) == ()


def test_copies_that_differ_by_a_field_of_the_brief_or_the_bricks_asked_are_not_the_same() -> None:
    one = copy_of(EVERY_FIELD)
    for key, value in (
        ("load", 390.0),
        ("split", {"bike": 50, "run": 30, "swim": 20}),
        ("bricks", []),
        ("days", {"tue": ["run"]}),
        ("keys", []),
        ("long", {"bike": 6_900}),
    ):
        other = through_json(one)
        other["brief"][key] = value
        assert not same_inputs(one, other), key
        del other["brief"][key]
        assert not same_inputs(one, other), key
    without = {key: value for key, value in one.items() if key != "brief"}
    assert not same_inputs(one, without)
    asked = dict(one, bricks_asked=[])
    assert not same_inputs(one, asked)
    no_key = {key: value for key, value in one.items() if key != "bricks_asked"}
    assert not same_inputs(one, no_key)


def test_who_filled_a_brief_and_why_are_not_compared() -> None:
    one = copy_of(EVERY_FIELD, why=WHY)
    other = copy_of(EVERY_FIELD, why="Another made-up reason")
    by_hand = dict(one, brief_by="someone else", brief_why=None)

    assert {"brief_by", "brief_why"} <= NOT_COMPARED
    assert other["brief_why"] != one["brief_why"]
    assert same_inputs(one, other)
    assert same_inputs(one, by_hand)


# --- a load taken as typed (decided by the athlete on 2026-12-11) ----------------------------


def typed_plan() -> MadePlan:
    inputs = ramped_inputs()
    most = brief_reading(inputs).first.most
    assert most is not None
    answer = make_plan(replace(inputs, brief=WeekBrief(load=1.1 * most)))
    assert isinstance(answer, MadePlan)
    return answer


def test_a_load_taken_as_typed_is_written_and_read_back() -> None:
    copy = through_json(parameters(typed_plan()))

    assert copy["load_as_typed"] is True
    assert load_as_typed_planned(copy)
    # The warnings are the store's to write beside the copy, not the copy's.
    assert "warnings" not in copy


def test_a_plan_whose_load_is_not_taken_as_typed_writes_no_key() -> None:
    copy = parameters(made(with_brief(sports_inputs(), A_BRIEF)))

    assert "load_as_typed" not in copy
    assert not load_as_typed_planned(copy)


def test_whether_a_load_is_taken_as_typed_is_compared_and_the_warnings_are_not() -> None:
    one = through_json(parameters(typed_plan()))
    without = {key: value for key, value in one.items() if key != "load_as_typed"}
    warned = dict(one, warnings=[{"invariant": "W-RAMP"}])

    assert "load_as_typed" not in NOT_COMPARED
    assert "warnings" in NOT_COMPARED
    assert not same_inputs(one, without)
    assert same_inputs(one, warned)


@pytest.mark.parametrize("value", [False, 1, "true", None])
def test_a_load_taken_as_typed_is_stored_as_true_alone(value: Any) -> None:
    with pytest.raises(ValueError, match="stored as true"):
        load_as_typed_planned({"load_as_typed": value})


@pytest.mark.parametrize(
    ("stored", "message"),
    [
        ({}, "a brief is stored with one or more of the keys"),
        ("load", "a brief is stored with one or more of the keys"),
        ({"load": 1.0, "loud": 2.0}, "a brief is stored with one or more of the keys"),
        ({"load": "400"}, "a brief's load is stored as a finite number"),
        ({"load": True}, "a brief's load is stored as a finite number"),
        ({"load": -1.0}, "a week's load is a finite number from 0"),
        ({"split": []}, "a brief's split is stored as a mapping"),
        ({"split": {"ski": 100}}, "a brief's split is keyed by sport"),
        ({"split": {"bike": 100.0}}, "a brief's split is stored as a whole number"),
        ({"split": {}}, "a split names one sport or more"),
        ({"split": {"bike": 101}}, "a share of the split is a whole number from 0 to 100"),
        ({"bricks": "sun"}, "a brief's bricks are stored as a list"),
        ({"bricks": [["sun"]]}, "a plan's brick is stored as a list of two"),
        ({"bricks": [["sun", "ski_run"]]}, "a plan's brick is a weekday and a kind"),
        ({"bricks": [["sun", "bike_run"], ["sat", "bike_run"]]}, "in weekday order"),
        ({"days": []}, "a brief's days are stored as a mapping"),
        ({"days": {"someday": ["bike"]}}, "a brief's day is a weekday with a list of sports"),
        ({"days": {"tue": "bike"}}, "a brief's day is a weekday with a list of sports"),
        ({"days": {"tue": ["run", "bike"]}}, "in the order bike, run, swim"),
        ({"days": {"tue": []}}, "in the order bike, run, swim"),
        ({"keys": {}}, "a brief's keys are stored as a list"),
        ({"keys": [{"template": "a"}]}, "a brief's key session is stored with exactly the keys"),
        ({"keys": [{"template": "a", "level": 1.0}]}, "a key session's level is stored as a whole"),
        ({"keys": [{"template": 3, "level": None}]}, "names a key template"),
        ({"long": {"swim": "1800"}}, "a brief's long sessions is stored as a whole number"),
        ({"long": {"bike": 0}}, "a long session lasts a whole number of seconds above 0"),
    ],
)
def test_a_brief_stored_in_another_shape_is_refused(stored: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        brief_planned({"brief": stored})


@pytest.mark.parametrize(
    "copy",
    [
        {"brief": {"load": 1.0}},
        {"brief": {"load": 1.0}, "brief_by": "athlete"},
        {"brief_by": "athlete", "brief_why": None},
        {"brief_why": None},
    ],
    ids=["no who nor why", "no why", "no brief", "why alone"],
)
def test_who_and_why_are_stored_with_a_brief_and_only_with_it(copy: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="stored with who filled it and why"):
        brief_filled(copy)


@pytest.mark.parametrize(
    ("by", "why", "message"),
    [
        ("someone else", None, "a brief is filled by one of"),
        (None, None, "a brief is filled by one of"),
        ("athlete", 3, "why a brief was filled is stored as text or null"),
    ],
)
def test_who_filled_a_brief_and_why_of_another_shape_are_refused(
    by: Any, why: Any, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        brief_filled({"brief": {"load": 1.0}, "brief_by": by, "brief_why": why})


@pytest.mark.parametrize(
    ("stored", "message"),
    [
        ("sun", "a plan's bricks asked are a list of pairs"),
        (None, "a plan's bricks asked are a list of pairs"),
        ([["sun"]], "a plan's brick is stored as a list of two"),
        ([["someday", "bike_run"]], "a plan's brick is a weekday and a kind"),
        ([["sun", "bike_run"], ["sun", "swim_run"]], "a weekday at most once"),
        ([["sun", "bike_run"], ["tue", "swim_run"]], "in weekday order"),
    ],
)
def test_bricks_asked_stored_in_another_shape_are_refused(stored: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        bricks_asked({"bricks_asked": stored})


# --- the athlete's own split (events, stage 3) -------------------------------------------------

TOWARD_THE_SWIM: tuple[tuple[Sport, int], ...] = (("bike", 20), ("run", 20), ("swim", 60))


def copy_with_split(split: tuple[tuple[Sport, int], ...] | None) -> dict[str, Any]:
    """The parameters of the reference build week of the three sports made with the
    athlete's own split `split`."""
    answer = make_plan(replace(sports_inputs(), split=split))
    assert isinstance(answer, MadePlan), answer
    return parameters(answer)


def test_the_copy_of_a_plan_with_no_split_of_the_athletes_names_none() -> None:
    found = copy_with_split(None)

    assert "split" not in found
    assert split_planned(found) is None
    assert split_planned(parameters(reference_plan())) is None


def test_the_copy_of_a_plan_with_a_split_holds_it_in_sport_order_and_reads_it_back() -> None:
    found = copy_with_split(TOWARD_THE_SWIM)

    assert set(found) == KEYS | {"sports", "split"}
    assert found["split"] == {"bike": 20, "run": 20, "swim": 60}
    assert list(found["split"]) == ["bike", "run", "swim"]
    assert found["version"] == 1
    assert split_planned(found) == TOWARD_THE_SWIM
    assert split_planned(through_json(found)) == TOWARD_THE_SWIM


def test_a_split_read_back_does_not_read_the_order_of_its_keys() -> None:
    # A JSON column may keep the keys in another order.
    assert split_planned({"split": {"swim": 60, "run": 20, "bike": 20}}) == TOWARD_THE_SWIM


def test_copies_that_differ_only_by_the_athletes_split_are_not_the_same() -> None:
    plain = copy_with_split(None)
    own = copy_with_split(TOWARD_THE_SWIM)
    other = copy_with_split((("bike", 20), ("run", 30), ("swim", 50)))

    assert not same_inputs(plain, own)
    assert not same_inputs(own, other)
    assert same_inputs(own, through_json(own))
    assert "split" not in NOT_COMPARED


@pytest.mark.parametrize(
    "stored",
    [
        None,
        [],
        {},
        [["bike", 20], ["run", 20], ["swim", 60]],
        {"bike": 20, "run": 20, "rowing": 60},
        {"bike": 20.0, "run": 20, "swim": 60},
        {"bike": True, "run": 20, "swim": 79},
        {"bike": "20", "run": 20, "swim": 60},
        # What the rule of a split faults: off the steps, below the least, not the whole.
        {"bike": 33, "run": 33, "swim": 34},
        {"bike": 5, "run": 35, "swim": 60},
        {"bike": 50, "run": 30, "swim": 10},
    ],
)
def test_a_split_stored_in_another_shape_is_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match="a plan's split"):
        split_planned({"split": stored})


# --- the events the plan read (step 15 of stage 3, part 2) -----------------------------------

# A B event on Tuesday 16 February 2027, the week after the reference build week, with
# four lighter days: Friday 12 to Monday 15 February.
B_EVENT = EventDay(day=date(2027, 2, 16), priority="B", light_days=4)
# Another A event, on the Sunday before the reference build week.
OTHER_A = EventDay(day=date(2027, 2, 7), priority="A")


def copy_with_events(*events: EventDay) -> dict[str, Any]:
    """The copy of the reference plan with `events`, the day of each B or C event closed."""
    plan = reference_plan()
    return parameters(replace(plan, inputs=with_events(plan.inputs, *events)))


def test_a_copy_with_no_event_but_its_own_a_event_holds_no_events() -> None:
    # The reference plan is made for its A event, which `"event"` says.
    assert "events" not in copy_with_events()
    assert "events" not in copy_with_events(A_EVENT)
    assert copy_with_events(A_EVENT) == parameters(reference_plan())


def test_the_copy_holds_the_events_read_but_its_own_a_event_in_day_order() -> None:
    found = copy_with_events(B_EVENT, A_EVENT, C_EVENT, OTHER_A)

    assert found["events"] == [
        ["2027-02-07", "A", 0],
        ["2027-02-10", "C", 0],
        ["2027-02-16", "B", 4],
    ]
    assert through_json(found) == found
    assert found["version"] == 1


def test_the_events_come_back_from_the_copy_and_the_week_was_built_with_its_a_event_too() -> None:
    found = through_json(copy_with_events(B_EVENT, C_EVENT))

    assert events_planned(found) == (C_EVENT, B_EVENT)
    assert events_built(found) == (C_EVENT, B_EVENT, A_EVENT)
    # With no A event, the events read alone; with none read, none.
    assert events_built(dict(found, event=None)) == (C_EVENT, B_EVENT)
    assert events_planned(parameters(reference_plan())) == ()
    assert events_built(parameters(reference_plan())) == (A_EVENT,)


def test_copies_that_differ_by_an_event_or_its_lighter_days_are_not_the_same() -> None:
    plain = copy_with_events()
    with_b = copy_with_events(B_EVENT)
    five = copy_with_events(replace(B_EVENT, light_days=5))

    assert not same_inputs(plain, with_b)
    assert not same_inputs(with_b, five)
    assert not same_inputs(with_b, copy_with_events(B_EVENT, C_EVENT))
    assert same_inputs(with_b, through_json(with_b))
    assert "events" not in NOT_COMPARED


@pytest.mark.parametrize(
    "stored",
    [
        None,
        [],
        {},
        [["2027-02-10", "C"]],
        [["2027-02-10", "C", 0, 0]],
        [("2027-02-10", "C", 0)],
        [["2027-2-10", "C", 0]],
        [["20270210", "C", 0]],
        [["not a day", "C", 0]],
        [[20270210, "C", 0]],
        [["2027-02-10", "D", 0]],
        [["2027-02-10", None, 0]],
        [["2027-02-10", "C", 1]],
        [["2027-02-16", "B", -1]],
        [["2027-02-16", "B", 3.0]],
        [["2027-02-16", "B", True]],
        # Not in day order.
        [["2027-02-16", "B", 4], ["2027-02-10", "C", 0]],
        # The plan's own A event, which `"event"` says.
        [["2027-03-28", "A", 0]],
    ],
)
def test_events_stored_in_another_shape_are_refused(stored: Any) -> None:
    copy = {"event": {"name": "A made-up race", "day": "2027-03-28"}, "events": stored}
    with pytest.raises(ValueError, match="a plan's event"):
        events_planned(copy)


@given(events_near(week_of(BUILD_MONDAY)))
def test_the_events_parameters_writes_come_back_equal(events: tuple[EventDay, ...]) -> None:
    plan = reference_plan()
    found = parameters(replace(plan, inputs=with_events(plan.inputs, *events)))

    expected = tuple(
        sorted(
            (one for one in events if one != A_EVENT),
            key=lambda one: (one.day, one.priority, one.light_days),
        )
    )
    assert events_planned(through_json(found)) == expected
    assert ("events" in found) == bool(expected)
