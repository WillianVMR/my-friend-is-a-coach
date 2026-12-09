"""The primitives a methodology file names (spec 9.4), each on its own.

Every expected number is worked out by hand from the definition, in a comment
beside it. Every parameter is made up.
"""

import typing
from typing import Any

import pytest
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.methodology.primitives import (
    CONSTRAINTS,
    LOAD_PROGRESSIONS,
    REGISTRY,
    TEMPLATE_PROGRESSIONS,
    Constraint,
    KeyBikePowerSessionsOnTrainer,
    Ladder,
    LoadProgression,
    MaxFitnessRampPerWeek,
    MaxHardDaysInRow,
    MaxSessionsPerDay,
    MinHoursBetweenKeySessions,
    Primitive,
    RecoveryWeekEvery,
    StepCycle,
    Taper,
    TemplateProgression,
)

# The IDs of spec 11.1, written out here so the test does not take them from
# the code it tests.
INVARIANTS = {
    "W-DIST",
    "W-KEYS",
    "W-SPACING",
    "W-HARDROW",
    "W-RAMP",
    "W-HOURS",
    "W-CROSS",
    "W-LONG",
    "S-WINDOW",
    "S-DAYMAX",
    "S-ENV",
    "S-LENGTH",
    "S-TARGET",
    "B-RECOVERY",
    "B-TAPER",
    "P-PHASES",
}


def step_cycle(**params: Any) -> StepCycle:
    values = {"build_weeks": 3, "recovery_weeks": 1, "increase": 0.06, "recovery_factor": 0.65}
    return StepCycle.model_validate({"strategy": "step_cycle", "params": {**values, **params}})


def taper(**params: Any) -> Taper:
    values = {"weeks": 2, "volume_factors": [0.75, 0.55], "keep_intensity": True}
    return Taper.model_validate({"strategy": "taper", "params": {**values, **params}})


def refused_at(model: type[BaseModel], data: object) -> list[tuple[Any, ...]]:
    with pytest.raises(ValidationError) as refused:
        model.model_validate(data)
    return [tuple(error["loc"]) for error in refused.value.errors()]


# --- step_cycle -------------------------------------------------------------------------


def test_step_cycle_builds_then_eases_across_cycles() -> None:
    # Three build weeks, each 6% above the build week before it, across recoveries; each
    # recovery week is 65% of the last build week before it (decision 8).
    #   week 0: build 1                          = 1.0
    #   week 1: build 2: 1.06                    = 1.06
    #   week 2: build 3: 1.06^2                  = 1.1236
    #   week 3: recovery: 0.65 x 1.1236          = 0.73034
    #   week 4: build 4: 1.06^3                  = 1.191016
    #   week 5: build 5: 1.06^4                  = 1.26247696
    #   week 6: build 6: 1.06^5                  = 1.3382255776
    #   week 7: recovery: 0.65 x 1.3382255776    = 0.86984662544
    expected = [1.0, 1.06, 1.1236, 0.73034, 1.191016, 1.26247696, 1.3382255776, 0.86984662544]

    assert [step_cycle().factor(week) for week in range(8)] == pytest.approx(expected)


def test_step_cycle_with_two_recovery_weeks_eases_both_from_the_last_build_week() -> None:
    # Two build weeks at 10%, two recovery weeks at 50% of the last build week:
    #   week 0: 1.0;  week 1: 1.1;  weeks 2 and 3: 0.5 x 1.1 = 0.55
    #   week 4: 1.1^2 = 1.21;  week 5: 1.1^3 = 1.331;  weeks 6 and 7: 0.5 x 1.331 = 0.6655
    cycle = step_cycle(build_weeks=2, recovery_weeks=2, increase=0.1, recovery_factor=0.5)

    assert [cycle.factor(week) for week in range(8)] == pytest.approx(
        [1.0, 1.1, 0.55, 0.55, 1.21, 1.331, 0.6655, 0.6655]
    )


def test_step_cycle_with_one_build_week_climbs_each_cycle() -> None:
    # One build week at 20%, one recovery at 40%:
    #   week 0: 1.0; week 1: 0.4; week 2: 1.2; week 3: 0.48; week 4: 1.44
    cycle = step_cycle(build_weeks=1, increase=0.2, recovery_factor=0.4)

    assert [cycle.factor(week) for week in range(5)] == pytest.approx([1.0, 0.4, 1.2, 0.48, 1.44])


def test_step_cycle_has_no_week_before_the_first() -> None:
    with pytest.raises(ValueError, match="week"):
        step_cycle().factor(-1)


def test_step_cycle_says_which_weeks_of_a_run_are_recovery_weeks() -> None:
    # Three build weeks then one recovery week: places 0, 1, 2 build, 3 recovery,
    # and again from week 4: so weeks 3 and 7 are recovery weeks.
    assert [step_cycle().is_recovery_week(week) for week in range(9)] == [
        False,
        False,
        False,
        True,
        False,
        False,
        False,
        True,
        False,
    ]
    # Two build weeks then two recovery weeks: a cycle of four, places 2 and 3 recovery.
    cycle = step_cycle(build_weeks=2, recovery_weeks=2)
    assert [cycle.is_recovery_week(week) for week in range(8)] == [
        False,
        False,
        True,
        True,
        False,
        False,
        True,
        True,
    ]


def test_step_cycle_has_no_recovery_week_before_the_first_week() -> None:
    with pytest.raises(ValueError, match="week"):
        step_cycle().is_recovery_week(-1)


def test_step_cycle_raises_a_build_week_by_its_increase() -> None:
    # 6% above: 100 x 1.06 = 106; 0 stays 0.
    cycle = step_cycle()

    assert cycle.next_build_load(100.0) == pytest.approx(106.0)
    assert cycle.next_build_load(0.0) == 0.0
    # 10% above: 250 x 1.1 = 275.
    assert step_cycle(increase=0.1).next_build_load(250.0) == pytest.approx(275.0)


def test_step_cycle_eases_a_recovery_week_from_the_build_week_before_it() -> None:
    # 65% of the build week: 200 x 0.65 = 130; 0 stays 0.
    cycle = step_cycle()

    assert cycle.recovery_load(200.0) == pytest.approx(130.0)
    assert cycle.recovery_load(0.0) == 0.0
    # 50%: 90 x 0.5 = 45.
    assert step_cycle(recovery_factor=0.5).recovery_load(90.0) == pytest.approx(45.0)


@pytest.mark.parametrize(
    "cycle",
    [
        step_cycle(),
        step_cycle(build_weeks=2, recovery_weeks=2, increase=0.1, recovery_factor=0.5),
        step_cycle(build_weeks=1, increase=0.2, recovery_factor=0.4),
    ],
)
def test_step_cycle_steps_from_week_to_week_as_its_factors_do(cycle: StepCycle) -> None:
    # Walking a run with the three steps gives the factors of factor() itself:
    # a build week is the last build week raised, a recovery week the last
    # build week eased, and the run starts with a build week at 1.0.
    last_build = 1.0
    walked = [1.0]
    for week in range(1, 12):
        if cycle.is_recovery_week(week):
            walked.append(cycle.recovery_load(last_build))
        else:
            last_build = cycle.next_build_load(last_build)
            walked.append(last_build)

    assert walked == pytest.approx([cycle.factor(week) for week in range(12)])


@pytest.mark.parametrize("load", [-1.0, float("nan"), float("inf")])
def test_step_cycle_refuses_a_load_that_is_not_a_load(load: float) -> None:
    cycle = step_cycle()

    with pytest.raises(ValueError, match="load"):
        cycle.next_build_load(load)
    with pytest.raises(ValueError, match="load"):
        cycle.recovery_load(load)


def test_step_cycle_describes_itself() -> None:
    assert step_cycle().describe() == (
        "Three weeks of building, each 6% above the build week before it, "
        "then one lighter week at 65% of the last build week."
    )
    assert step_cycle(build_weeks=1, recovery_weeks=2, increase=0.065).describe() == (
        "One week of building, each 6.5% above the build week before it, "
        "then two lighter weeks at 65% of the last build week."
    )
    assert step_cycle(build_weeks=12).describe().startswith("12 weeks of building")


@pytest.mark.parametrize(
    ("params", "where"),
    [
        ({"build_weeks": 0}, ("params", "build_weeks")),
        ({"recovery_weeks": 0}, ("params", "recovery_weeks")),
        ({"build_weeks": 2.5}, ("params", "build_weeks")),
        ({"increase": 0}, ("params", "increase")),
        ({"increase": 1}, ("params", "increase")),
        ({"recovery_factor": 0}, ("params", "recovery_factor")),
        ({"recovery_factor": 1}, ("params", "recovery_factor")),
        ({"recovery_factor": "0.6"}, ("params", "recovery_factor")),
        ({"length": 4}, ("params", "length")),
    ],
)
def test_step_cycle_refuses_parameters_out_of_bounds(
    params: dict[str, Any], where: tuple[Any, ...]
) -> None:
    values = {"build_weeks": 3, "recovery_weeks": 1, "increase": 0.06, "recovery_factor": 0.65}

    assert refused_at(StepCycle, {"strategy": "step_cycle", "params": {**values, **params}}) == [
        where
    ]


# --- taper ------------------------------------------------------------------------------


def test_taper_gives_each_weeks_share_of_the_week_before_it() -> None:
    # The factors as written: week 0 at 0.75, week 1 at 0.55 of the last week
    # before the taper.
    assert [taper().factor(week) for week in range(2)] == [0.75, 0.55]


def test_taper_gives_the_factor_of_its_last_week() -> None:
    # Factors 0.75 then 0.55: the last is 0.55; with one week of 0.4, 0.4.
    assert taper().last_factor() == 0.55
    assert taper(weeks=1, volume_factors=[0.4]).last_factor() == 0.4
    assert taper(weeks=3, volume_factors=[0.8, 0.6, 0.3]).last_factor() == 0.3


@pytest.mark.parametrize("week", [-1, 2])
def test_taper_has_no_week_outside_it(week: int) -> None:
    with pytest.raises(ValueError, match="week"):
        taper().factor(week)


def test_taper_describes_itself() -> None:
    assert taper().describe() == (
        "Two weeks of tapering, at 75% then 55% of the load of the last week "
        "before the taper, keeping the intensity."
    )
    assert taper(weeks=1, volume_factors=[0.6]).describe() == (
        "One week of tapering, at 60% of the load of the last week before the taper, "
        "keeping the intensity."
    )
    assert taper(weeks=3, volume_factors=[0.8, 0.65, 0.5]).describe() == (
        "Three weeks of tapering, at 80%, 65% then 50% of the load of the last week "
        "before the taper, keeping the intensity."
    )


@pytest.mark.parametrize(
    ("params", "where"),
    [
        ({"weeks": 0, "volume_factors": []}, ("params", "weeks")),
        ({"volume_factors": [0.75]}, ("params", "volume_factors")),
        ({"volume_factors": [0.55, 0.75]}, ("params", "volume_factors")),
        ({"volume_factors": [0.75, 0.75]}, ("params", "volume_factors")),
        ({"volume_factors": [1.0, 0.55]}, ("params", "volume_factors", 0)),
        ({"volume_factors": [0.75, 0]}, ("params", "volume_factors", 1)),
        ({"keep_intensity": "yes"}, ("params", "keep_intensity")),
        ({"keep_intensity": False}, ("params", "keep_intensity")),
    ],
)
def test_taper_refuses_parameters_out_of_bounds(
    params: dict[str, Any], where: tuple[Any, ...]
) -> None:
    values = {"weeks": 2, "volume_factors": [0.75, 0.55], "keep_intensity": True}

    assert refused_at(Taper, {"strategy": "taper", "params": {**values, **params}}) == [where]


def test_taper_refuses_to_drop_the_intensity() -> None:
    # Nothing builds a taper without its key sessions (spec 9.2): a file cannot say so.
    with pytest.raises(ValidationError) as refused:
        taper(keep_intensity=False)

    assert [(error["loc"], error["msg"]) for error in refused.value.errors()] == [
        (
            ("params", "keep_intensity"),
            "a taper that drops the intensity is not built: keep_intensity is true",
        )
    ]


# --- ladder -----------------------------------------------------------------------------


def test_ladder_describes_itself() -> None:
    ladder = Ladder.model_validate(
        {"strategy": "ladder", "params": {"advance_after": 2, "hold_on_miss": True}}
    )
    loose = Ladder.model_validate(
        {"strategy": "ladder", "params": {"advance_after": 1, "hold_on_miss": False}}
    )

    assert ladder.describe() == (
        "Moves to the next level after two completed sessions at a level, "
        "and a missed session holds the level where it is."
    )
    # Without hold_on_miss every planned session counts, completed or missed.
    assert loose.describe() == (
        "Moves to the next level after one planned session at a level, completed or missed."
    )
    assert Ladder.model_validate(
        {"strategy": "ladder", "params": {"advance_after": 2, "hold_on_miss": False}}
    ).describe() == (
        "Moves to the next level after two planned sessions at a level, completed or missed."
    )


def ladder(advance_after: int, hold_on_miss: bool) -> Ladder:
    return Ladder.model_validate(
        {
            "strategy": "ladder",
            "params": {"advance_after": advance_after, "hold_on_miss": hold_on_miss},
        }
    )


@pytest.mark.parametrize("hold_on_miss", [True, False])
def test_ladder_climbs_after_as_many_completed_sessions_as_it_says(hold_on_miss: bool) -> None:
    # Two completed sessions at level 1 of 5, advance_after 2: 2 reaches 2, so level 2.
    assert ladder(2, hold_on_miss).level_after(1, [True, True], 5) == 2


@pytest.mark.parametrize("hold_on_miss", [True, False])
def test_ladder_holds_before_enough_sessions(hold_on_miss: bool) -> None:
    # One completed session, advance_after 2: 1 is short of 2, so level 1 stays.
    assert ladder(2, hold_on_miss).level_after(1, [True], 5) == 1


def test_ladder_holds_on_a_miss_when_it_says_so() -> None:
    # With hold_on_miss only the completed session counts: 1, short of 2. Level 1 stays.
    assert ladder(2, hold_on_miss=True).level_after(1, [True, False], 5) == 1


def test_ladder_counts_a_miss_when_it_does_not_hold_on_one() -> None:
    # Without hold_on_miss both planned sessions count: 2 reaches 2. Level 2.
    assert ladder(2, hold_on_miss=False).level_after(1, [True, False], 5) == 2


def test_ladder_with_only_misses_holds_or_climbs_as_it_says() -> None:
    # [False, False]: with hold_on_miss 0 count, level 1 stays; without, 2 count, level 2.
    assert ladder(2, hold_on_miss=True).level_after(1, [False, False], 5) == 1
    assert ladder(2, hold_on_miss=False).level_after(1, [False, False], 5) == 2


def test_ladder_climbs_one_level_at_most_however_many_sessions() -> None:
    # Seven completed sessions, advance_after 2, from level 0: level 1, not 3.
    assert ladder(2, hold_on_miss=True).level_after(0, [True] * 7, 5) == 1


def test_ladder_stays_at_the_top_level() -> None:
    # Level 4 of 5 (indices 0 to 4) is the top: two completed sessions keep it at 4.
    assert ladder(2, hold_on_miss=True).level_after(4, [True, True], 5) == 4


def test_ladder_with_one_level_stays_at_it() -> None:
    # One level, index 0, is the top as well as the bottom.
    assert ladder(1, hold_on_miss=True).level_after(0, [True], 1) == 0


def test_ladder_with_no_session_since_the_level_holds() -> None:
    assert ladder(1, hold_on_miss=False).level_after(2, [], 5) == 2


@pytest.mark.parametrize("levels", [0, -1])
def test_ladder_refuses_a_template_of_no_level(levels: int) -> None:
    with pytest.raises(ValueError, match="level"):
        ladder(2, hold_on_miss=True).level_after(0, [True], levels)


@pytest.mark.parametrize("level", [-1, 5])
def test_ladder_refuses_a_level_the_template_does_not_have(level: int) -> None:
    # Five levels: indices 0 to 4.
    with pytest.raises(ValueError, match="level"):
        ladder(2, hold_on_miss=True).level_after(level, [True], 5)


@pytest.mark.parametrize(
    ("params", "where"),
    [
        ({"advance_after": 0, "hold_on_miss": True}, ("params", "advance_after")),
        ({"advance_after": 2, "hold_on_miss": 1}, ("params", "hold_on_miss")),
        ({"advance_after": 2}, ("params", "hold_on_miss")),
    ],
)
def test_ladder_refuses_parameters_out_of_bounds(
    params: dict[str, Any], where: tuple[Any, ...]
) -> None:
    assert refused_at(Ladder, {"strategy": "ladder", "params": params}) == [where]


# --- constraints ------------------------------------------------------------------------

DESCRIBED: list[tuple[dict[str, Any], str]] = [
    ({"rule": "max_hard_days_in_row", "value": 1}, "At most one hard day in a row."),
    ({"rule": "max_hard_days_in_row", "value": 2}, "At most two hard days in a row."),
    (
        {"rule": "min_hours_between_key_sessions", "value": 48},
        "At least 48 hours between two key sessions.",
    ),
    (
        {"rule": "max_fitness_ramp_per_week", "value": 5},
        "Fitness rises by at most 5 a week.",
    ),
    (
        {"rule": "max_fitness_ramp_per_week", "value": 4.5},
        "Fitness rises by at most 4.5 a week.",
    ),
    ({"rule": "max_sessions_per_day", "value": 1}, "At most one session on a day."),
    ({"rule": "max_sessions_per_day", "value": 2}, "At most two sessions on a day."),
    (
        {"rule": "key_bike_power_sessions_on_trainer"},
        "Key bike sessions above low intensity are ridden on the trainer, by power.",
    ),
    ({"rule": "recovery_week_every", "value": 4}, "A recovery week at least every four weeks."),
]


@pytest.mark.parametrize(("data", "sentence"), DESCRIBED)
def test_a_constraint_describes_itself(data: dict[str, Any], sentence: str) -> None:
    constraint = TypeAdapter(Constraint).validate_python(data)

    assert constraint.describe() == sentence


def test_each_constraint_names_the_invariant_it_bounds() -> None:
    assert MaxHardDaysInRow.invariant == "W-HARDROW"
    assert MinHoursBetweenKeySessions.invariant == "W-SPACING"
    assert MaxFitnessRampPerWeek.invariant == "W-RAMP"
    assert MaxSessionsPerDay.invariant == "S-DAYMAX"
    assert KeyBikePowerSessionsOnTrainer.invariant == "S-ENV"
    assert RecoveryWeekEvery.invariant == "B-RECOVERY"


@pytest.mark.parametrize(
    ("data", "where"),
    [
        ({"rule": "max_hard_days_in_row", "value": 0}, ("value",)),
        ({"rule": "max_hard_days_in_row"}, ("value",)),
        ({"rule": "min_hours_between_key_sessions", "value": 0}, ("value",)),
        ({"rule": "min_hours_between_key_sessions", "value": 36.5}, ("value",)),
        ({"rule": "max_fitness_ramp_per_week", "value": 0}, ("value",)),
        ({"rule": "max_fitness_ramp_per_week", "value": True}, ("value",)),
        ({"rule": "max_sessions_per_day", "value": 3}, ("value",)),
        ({"rule": "max_sessions_per_day", "value": 0}, ("value",)),
        ({"rule": "key_bike_power_sessions_on_trainer", "value": 1}, ("value",)),
        ({"rule": "recovery_week_every", "value": 1}, ("value",)),
    ],
)
def test_a_constraint_refuses_a_value_out_of_bounds(
    data: dict[str, Any], where: tuple[Any, ...]
) -> None:
    model = CONSTRAINTS[data["rule"]]

    assert refused_at(model, data) == [where]


# --- the registry -----------------------------------------------------------------------


def members(union: object) -> set[type]:
    """The models of a discriminated union, of one member or more."""
    inner = typing.get_args(union)[0]
    if isinstance(inner, type):
        # One member: Python flattens the two Annotated into one.
        return {inner}
    return {typing.get_args(choice)[0] for choice in typing.get_args(inner)}


def test_the_registry_lists_every_kind() -> None:
    assert REGISTRY == {
        "load_progression": LOAD_PROGRESSIONS,
        "template_progression": TEMPLATE_PROGRESSIONS,
        "constraint": CONSTRAINTS,
    }
    assert set(LOAD_PROGRESSIONS) == {"step_cycle", "taper"}
    assert set(TEMPLATE_PROGRESSIONS) == {"ladder"}
    assert set(CONSTRAINTS) == {
        "max_hard_days_in_row",
        "min_hours_between_key_sessions",
        "max_fitness_ramp_per_week",
        "max_sessions_per_day",
        "key_bike_power_sessions_on_trainer",
        "recovery_week_every",
    }


@pytest.mark.parametrize(
    ("kind", "union", "field"),
    [
        ("load_progression", LoadProgression, "strategy"),
        ("template_progression", TemplateProgression, "strategy"),
        ("constraint", Constraint, "rule"),
    ],
)
def test_the_registry_the_models_and_the_unions_agree(kind: str, union: object, field: str) -> None:
    registered = REGISTRY[kind]

    assert members(union) == set(registered.values())
    for name, model in registered.items():
        annotation: object = model.model_fields[field].annotation
        assert annotation == typing.Literal[name]


@pytest.mark.parametrize(
    ("kind", "name", "model"),
    [(kind, name, model) for kind, names in REGISTRY.items() for name, model in names.items()],
)
def test_every_primitive_has_a_docstring_a_sentence_and_an_invariant_where_it_bounds_one(
    kind: str, name: str, model: type[Primitive]
) -> None:
    assert issubclass(model, Primitive)
    assert (model.__dict__.get("__doc__") or "").strip()
    assert model.describe is not Primitive.describe
    assert model.model_config.get("extra") == "forbid"
    assert model.model_config.get("frozen") is True
    if kind == "constraint":
        assert model.__dict__.get("invariant") in INVARIANTS
    else:
        assert "invariant" not in model.__dict__


def test_an_unknown_name_is_refused_by_each_union() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(LoadProgression).validate_python({"strategy": "linear", "params": {}})
    with pytest.raises(ValidationError):
        TypeAdapter(TemplateProgression).validate_python(
            {"strategy": "extend_duration", "params": {}}
        )
    with pytest.raises(ValidationError):
        TypeAdapter(Constraint).validate_python({"rule": "long_run_not_after_long_ride"})
