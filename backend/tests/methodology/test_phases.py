"""The phases of a file, each merged onto the base and held to the same rules (spec 9.2).

Every name and number is made up.
"""

from pathlib import Path
from typing import Any

import pytest

from app.methodology.loader import load_file
from app.methodology.primitives import MaxSessionsPerDay, StepCycle, Taper
from tests.methodology.documents import FILE_NAME, document, ftp, lthr, refusal, write
from tests.methodology.test_schema import a_taper, key

WEEKS_REQUIRED = "is required in a build or peak phase"
STEP_CYCLE = {"build_weeks": 2, "recovery_weeks": 1, "increase": 0.05, "recovery_factor": 0.7}


def with_phase(name: str, override: dict[str, Any]) -> dict[str, Any]:
    data = document()
    data["phases"][name] = override
    return data


def merged_refusal(tmp_path: Path, name: str, override: dict[str, Any]) -> list[str]:
    return refusal(tmp_path, with_phase(name, override))


# --- the merged views -------------------------------------------------------------------


def test_a_phase_changes_only_what_it_names(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, document()))
    base = loaded.methodology
    phase = loaded.phase("base")

    zones = phase.intensity_distribution.zones
    assert (zones.low.target, zones.moderate.target, zones.high.target) == (0.75, 0.15, 0.1)
    assert (zones.low.min, zones.low.max) == (base.intensity_distribution.zones.low.min, 0.8)
    assert (phase.key_sessions.per_week.min, phase.key_sessions.per_week.max) == (1, 1)
    assert phase.key_sessions.templates == base.key_sessions.templates
    assert phase.fill_sessions == base.fill_sessions
    assert phase.progression == base.progression
    assert phase.constraints == base.constraints


def test_only_the_phases_the_file_has_are_held(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, document()))

    assert list(loaded.phases) == ["base"]


def test_a_phase_the_file_does_not_have_is_the_base(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, document()))

    for name in ("build", "peak", "taper"):
        assert loaded.phase(name) == loaded.methodology


def test_a_file_with_no_phases_has_the_base_in_every_phase(tmp_path: Path) -> None:
    data = document()
    data.pop("phases")
    loaded = load_file(write(tmp_path, data))

    assert dict(loaded.phases) == {}
    assert loaded.phase("base") == loaded.methodology


def test_an_empty_phase_is_the_base_blocks(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, with_phase("taper", {})))
    base = loaded.methodology

    assert list(loaded.phases) == ["base", "taper"]
    assert loaded.phase("taper") == base.model_copy(update={"phases": {}})


def test_a_phase_that_writes_only_its_weeks_is_the_base_blocks(tmp_path: Path) -> None:
    # Its weeks are not a block: they are never merged, and the merged view of
    # the phase is a methodology with no weeks in it.
    loaded = load_file(write(tmp_path, with_phase("build", {"weeks": 3})))
    base = loaded.methodology

    assert list(loaded.phases) == ["base", "build"]
    assert loaded.phase("build") == base.model_copy(update={"phases": {}})


def test_the_phases_are_held_in_their_order_whatever_the_files_order(tmp_path: Path) -> None:
    data = document()
    data["phases"] = {"taper": {}, "build": {"weeks": 2}, "base": {}}

    assert list(load_file(write(tmp_path, data)).phases) == ["base", "build", "taper"]


def test_the_phases_cannot_be_changed(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, document()))

    with pytest.raises(TypeError):
        loaded.phases["build"] = loaded.methodology  # type: ignore[index]  # what is tested


def test_a_taper_phase_over_a_step_cycle_holds_the_tapers_parameters_only(
    tmp_path: Path,
) -> None:
    # Spec 9.3: the taper names another load progression; the base's step
    # cycle parameters are not merged into it.
    taper = a_taper([0.75, 0.55])
    loaded = load_file(
        write(tmp_path, with_phase("taper", {"progression": {"weekly_load": taper}}))
    )

    weekly_load = loaded.phase("taper").progression.weekly_load
    assert isinstance(weekly_load, Taper)
    assert weekly_load.params.model_dump() == {
        "weeks": 2,
        "volume_factors": (0.75, 0.55),
        "keep_intensity": True,
    }
    assert isinstance(loaded.methodology.progression.weekly_load, StepCycle)
    assert isinstance(loaded.phase("base").progression.weekly_load, StepCycle)


def test_a_phase_that_writes_a_step_cycle_writes_all_of_it(tmp_path: Path) -> None:
    loaded = load_file(
        write(
            tmp_path,
            with_phase(
                "build",
                {
                    "weeks": 3,
                    "progression": {
                        "weekly_load": {
                            "strategy": "step_cycle",
                            "params": {**STEP_CYCLE, "increase": 0.08},
                        }
                    },
                },
            ),
        )
    )

    weekly_load = loaded.phase("build").progression.weekly_load
    assert isinstance(weekly_load, StepCycle)
    assert weekly_load.params.increase == 0.08


def test_a_phases_templates_replace_the_base_list(tmp_path: Path) -> None:
    tempo = key(document(), 1)
    loaded = load_file(
        write(tmp_path, with_phase("peak", {"weeks": 1, "key_sessions": {"templates": [tempo]}}))
    )

    assert [template.id for template in loaded.phase("peak").key_sessions.templates] == [
        "bike_made_up_tempo"
    ]
    assert len(loaded.methodology.key_sessions.templates) == 2


def test_a_phases_constraints_replace_the_base_list(tmp_path: Path) -> None:
    rules = [{"rule": "max_sessions_per_day", "value": 1}]
    loaded = load_file(write(tmp_path, with_phase("peak", {"weeks": 1, "constraints": rules})))

    assert loaded.phase("peak").constraints == (
        MaxSessionsPerDay(rule="max_sessions_per_day", value=1),
    )
    assert len(loaded.methodology.constraints) == 6


# --- refusals ---------------------------------------------------------------------------


def test_a_phase_with_another_name_is_refused(tmp_path: Path) -> None:
    [line] = merged_refusal(tmp_path, "recovery", {})

    assert line.startswith(f"{FILE_NAME}: phases.recovery: ")


def test_a_phase_that_overrides_a_block_it_cannot_is_refused(tmp_path: Path) -> None:
    assert merged_refusal(tmp_path, "build", {"weeks": 3, "summary": "Another summary."}) == [
        f"{FILE_NAME}: phases.build.summary: is not a field here"
    ]


def test_a_phase_that_is_not_a_mapping_is_refused(tmp_path: Path) -> None:
    data = document()
    data["phases"]["build"] = None

    [line] = refusal(tmp_path, data)

    assert line.startswith(f"{FILE_NAME}: phases.build: ")


def test_a_merged_phase_is_held_to_the_distributions_rules(tmp_path: Path) -> None:
    # The base phase of the made-up file has low 0.75 and moderate 0.15; a
    # high of 0.15 makes the targets 1.05.
    data = document()
    data["phases"]["base"]["intensity_distribution"]["zones"]["high"] = {"target": 0.15}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.base(merged).intensity_distribution.zones: "
        "the targets sum to 1.05, not 1"
    ]


def test_a_phase_that_writes_a_step_cycle_in_part_is_refused_for_what_it_leaves_out(
    tmp_path: Path,
) -> None:
    override = {
        "weeks": 3,
        "progression": {
            "weekly_load": {
                "strategy": "step_cycle",
                "params": {"build_weeks": 2, "increase": 0.08},
            }
        },
    }

    assert merged_refusal(tmp_path, "build", override) == [
        f"{FILE_NAME}: phases.build(merged).progression.weekly_load.params.recovery_weeks: "
        "is required",
        f"{FILE_NAME}: phases.build(merged).progression.weekly_load.params.recovery_factor: "
        "is required",
    ]


def test_a_merged_phase_is_held_to_the_recovery_rule(tmp_path: Path) -> None:
    # The phase's rule asks for a recovery week every 2 weeks; the cycle it
    # keeps from the file has 2 build weeks.
    override = {"weeks": 3, "constraints": [{"rule": "recovery_week_every", "value": 2}]}

    assert merged_refusal(tmp_path, "build", override) == [
        f"{FILE_NAME}: phases.build(merged).progression.weekly_load.params.build_weeks: "
        "a recovery week at least every 2 weeks leaves room for at most 1 build week "
        "(recovery_week_every)"
    ]


# --- one cycle through base, build and peak ---------------------------------------------


@pytest.mark.parametrize(
    ("name", "override"),
    [("base", {}), ("build", {"weeks": 3}), ("peak", {"weeks": 1})],
)
def test_a_taper_belongs_to_the_taper_phase_only(
    tmp_path: Path, name: str, override: dict[str, Any]
) -> None:
    data = with_phase(name, {**override, "progression": {"weekly_load": a_taper([0.6, 0.4])}})

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.{name}(merged).progression.weekly_load.strategy: "
        "outside the taper phase the load progression is a step_cycle: "
        "a taper belongs to the taper phase only"
    ]


def a_cycle(**params: Any) -> dict[str, Any]:
    return {
        "progression": {
            "weekly_load": {"strategy": "step_cycle", "params": {**STEP_CYCLE, **params}}
        }
    }


@pytest.mark.parametrize(
    ("name", "override"),
    [("base", {}), ("build", {"weeks": 3}), ("peak", {"weeks": 1})],
)
def test_base_build_and_peak_keep_the_files_build_weeks(
    tmp_path: Path, name: str, override: dict[str, Any]
) -> None:
    # The file's cycle has 2 build weeks; 1 is fewer, so the recovery rule holds.
    data = with_phase(name, {**override, **a_cycle(build_weeks=1)})

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.{name}(merged).progression.weekly_load.params.build_weeks: "
        "base, build and peak keep the file's build_weeks, 2, so that one cycle runs through them"
    ]


def test_base_build_and_peak_keep_the_files_recovery_weeks(tmp_path: Path) -> None:
    data = with_phase("build", {"weeks": 3, **a_cycle(recovery_weeks=2)})

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.build(merged).progression.weekly_load.params.recovery_weeks: "
        "base, build and peak keep the file's recovery_weeks, 1, "
        "so that one cycle runs through them"
    ]


def test_base_build_and_peak_may_climb_and_ease_by_their_own_amounts(tmp_path: Path) -> None:
    data = document()
    data["phases"]["base"].update(a_cycle(increase=0.03, recovery_factor=0.8))
    data["phases"]["build"] = {"weeks": 3, **a_cycle(increase=0.08, recovery_factor=0.6)}
    loaded = load_file(write(tmp_path, data))

    base, build = (loaded.phase(name).progression.weekly_load for name in ("base", "build"))
    assert isinstance(base, StepCycle)
    assert isinstance(build, StepCycle)
    assert (base.params.increase, base.params.recovery_factor) == (0.03, 0.8)
    assert (build.params.increase, build.params.recovery_factor) == (0.08, 0.6)


def test_a_taper_phase_may_hold_a_cycle_of_its_own(tmp_path: Path) -> None:
    # The cycle runs through base, build and peak; the taper is not one of them.
    loaded = load_file(write(tmp_path, with_phase("taper", a_cycle(build_weeks=1))))

    weekly_load = loaded.phase("taper").progression.weekly_load
    assert isinstance(weekly_load, StepCycle)
    assert weekly_load.params.build_weeks == 1
    assert loaded.weeks("taper") == 0


def test_a_merged_phase_is_held_to_the_rule_of_power_sessions_on_the_trainer(
    tmp_path: Path,
) -> None:
    tempo = key(document(), 1)
    tempo["steps"][1]["target"] = lthr(0.8, 0.9, 0.75, 0.85)

    override = {"weeks": 1, "key_sessions": {"templates": [tempo]}}

    assert merged_refusal(tmp_path, "peak", override) == [
        f"{FILE_NAME}: phases.peak(merged).key_sessions.templates[0].steps[1].target: "
        "a key bike session above low intensity has power targets, against ftp "
        "(key_bike_power_sessions_on_trainer)",
        # Its other steps are by power: two target kinds in one workout (spec 14.3, R46).
        f"{FILE_NAME}: phases.peak(merged).key_sessions.templates[0]: "
        "one target kind per workout: its steps are all against ftp or all against lthr "
        "(spec 14.3)",
    ]


def test_a_merged_phase_may_drop_a_rule_the_base_names(tmp_path: Path) -> None:
    # The peak phase's constraints leave out the trainer rule, so a tempo by
    # heart rate on the trainer is allowed there. Every step by heart rate, as a
    # workout has one target kind (spec 14.3, R46).
    tempo = key(document(), 1)
    tempo["steps"][0]["target"] = lthr(0.6, 0.7, 0.5, 0.6)
    tempo["steps"][1]["target"] = lthr(0.8, 0.9, 0.75, 0.85)
    tempo["steps"][2]["target"] = lthr(0.6, 0.7, 0.5, 0.6)
    override = {
        "weeks": 1,
        "key_sessions": {"templates": [tempo]},
        "constraints": [{"rule": "max_sessions_per_day", "value": 1}],
    }

    load_file(write(tmp_path, with_phase("peak", override)))


def test_a_merged_phase_is_held_to_a_rule_named_once(tmp_path: Path) -> None:
    rules = [
        {"rule": "max_sessions_per_day", "value": 1},
        {"rule": "max_sessions_per_day", "value": 2},
    ]

    assert merged_refusal(tmp_path, "taper", {"constraints": rules}) == [
        f"{FILE_NAME}: phases.taper(merged).constraints[1].rule: another constraint names this rule"
    ]


def test_a_taper_that_drops_the_intensity_is_refused_at_its_field(tmp_path: Path) -> None:
    taper = a_taper([0.6, 0.4])
    taper["params"]["keep_intensity"] = False

    assert merged_refusal(tmp_path, "taper", {"progression": {"weekly_load": taper}}) == [
        f"{FILE_NAME}: phases.taper(merged).progression.weekly_load.params.keep_intensity: "
        "a taper that drops the intensity is not built: keep_intensity is true"
    ]


def test_every_phases_problems_are_listed_in_the_order_of_the_phases(tmp_path: Path) -> None:
    data = document()
    data["phases"] = {
        "taper": {"progression": {"weekly_load": a_taper([0.5, 0.6])}},
        "build": {
            "weeks": 3,
            "fill_sessions": {"long_session": {"bike": {"max_share_of_week": 0}}},
        },
        "base": {"key_sessions": {"per_week": {"min": 2, "max": 1}}},
    }

    lines = refusal(tmp_path, data)

    assert [line.split(": ")[1] for line in lines] == [
        "phases.base(merged).key_sessions.per_week",
        "phases.build(merged).fill_sessions.long_session.bike.max_share_of_week",
        "phases.taper(merged).progression.weekly_load.params.volume_factors",
    ]


def test_the_phases_are_checked_only_once_the_base_holds(tmp_path: Path) -> None:
    # A fault of the base would be the same fault in every merged phase.
    data = document()
    key(data, 1)["steps"][1]["target"] = ftp(0.9, 0.8)
    data["phases"]["build"] = {"weeks": 3, "key_sessions": {"per_week": {"min": 2, "max": 1}}}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: key_sessions.templates[1].steps[1].target.range: "
        "the low end is above the high end"
    ]


# --- how long a phase lasts -------------------------------------------------------------


@pytest.mark.parametrize("name", ["build", "peak"])
def test_a_build_or_peak_phase_says_how_many_weeks_it_lasts(tmp_path: Path, name: str) -> None:
    assert merged_refusal(tmp_path, name, {}) == [
        f"{FILE_NAME}: phases.{name}.weeks: {WEEKS_REQUIRED}"
    ]


def test_the_base_takes_the_weeks_that_remain(tmp_path: Path) -> None:
    data = document()
    data["phases"]["base"]["weeks"] = 4

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.base.weeks: "
        "the base has no length of its own: it takes the weeks that remain"
    ]


def test_the_tapers_length_is_its_progressions(tmp_path: Path) -> None:
    assert merged_refusal(tmp_path, "taper", {"weeks": 2}) == [
        f"{FILE_NAME}: phases.taper.weeks: "
        "the taper has no length of its own: it lasts as long as its load progression"
    ]


@pytest.mark.parametrize("weeks", [0, -1, 1.5, "7", True, None])
def test_a_phases_weeks_are_a_whole_number_from_1(tmp_path: Path, weeks: object) -> None:
    [line] = merged_refusal(tmp_path, "build", {"weeks": weeks})

    assert line.startswith(f"{FILE_NAME}: phases.build.weeks: ")


def test_every_phase_is_told_its_length_at_once(tmp_path: Path) -> None:
    data = document()
    data["phases"] = {"taper": {"weeks": 1}, "peak": {}, "build": {}, "base": {"weeks": 1}}

    assert [line.split(": ")[1] for line in refusal(tmp_path, data)] == [
        "phases.base.weeks",
        "phases.build.weeks",
        "phases.peak.weeks",
        "phases.taper.weeks",
    ]


def test_the_loaded_file_says_how_long_each_phase_lasts(tmp_path: Path) -> None:
    data = document()
    data["phases"]["build"] = {"weeks": 4}
    data["phases"]["peak"] = {"weeks": 1}
    data["phases"]["taper"] = {"progression": {"weekly_load": a_taper([0.6, 0.4, 0.2])}}
    loaded = load_file(write(tmp_path, data))

    # The base takes what remains; the taper lasts its three volume factors.
    assert [loaded.weeks(name) for name in ("base", "build", "peak", "taper")] == [None, 4, 1, 3]


def test_a_phase_the_file_does_not_have_lasts_no_week(tmp_path: Path) -> None:
    data = document()
    data.pop("phases")
    loaded = load_file(write(tmp_path, data))

    assert [loaded.weeks(name) for name in ("base", "build", "peak", "taper")] == [None, 0, 0, 0]


def test_a_taper_phase_that_keeps_the_step_cycle_lasts_no_week(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, with_phase("taper", {})))

    assert loaded.weeks("taper") == 0
