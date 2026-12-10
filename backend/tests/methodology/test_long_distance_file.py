"""The Long distance file that ships with the application (spec 9.6, long distance, stage 3).

Every number of sections A to F of the numbers the athlete accepted on 2026-12-10 is
written out here from that list, so a changed number fails a test. What the file copies
of Pyramidal is also held by comparing the two loaded files, model to model.
"""

import hashlib
from typing import Any

import pytest
import yaml

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.phases import merged_phases
from app.methodology.primitives import KeyBikePowerSessionsOnTrainer, StepCycle, Taper
from app.methodology.schema import (
    PHASE_NAMES,
    KeyTemplate,
    LevelRef,
    LthrTarget,
    PhaseName,
    Repeat,
    Step,
    cross_checks,
    key_templates_for,
)
from app.planner.zones import zone_of


@pytest.fixture(scope="module")
def long_distance() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "long_distance.yaml")


@pytest.fixture(scope="module")
def pyramidal() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "pyramidal.yaml")


def plain_steps(steps: tuple[Step | Repeat, ...]) -> list[Step]:
    found: list[Step] = []
    for step in steps:
        found.extend(step.steps if isinstance(step, Repeat) else (step,))
    return found


def templates_of(loaded: LoadedMethodology, phase: PhaseName) -> tuple[KeyTemplate, ...]:
    return loaded.phase(phase).key_sessions.templates


def key(loaded: LoadedMethodology, template_id: str, phase: PhaseName = "peak") -> KeyTemplate:
    (found,) = [t for t in templates_of(loaded, phase) if t.id == template_id]
    return found


def written(steps: tuple[Step | Repeat, ...]) -> list[Any]:
    """The steps as plain values: (type, duration, distance_m, anchor, range) for a step,
    ("repeat", count, [its steps]) for a repeat; a level's name stands as {"level": ...}."""

    def length(value: int | LevelRef | None) -> Any:
        return {"level": value.level} if isinstance(value, LevelRef) else value

    def one(step: Step) -> tuple[Any, ...]:
        return (
            step.type,
            length(step.duration),
            step.distance_m,
            step.target.anchor,
            step.target.range,
        )

    return [
        ("repeat", length(step.count), [one(inner) for inner in step.steps])
        if isinstance(step, Repeat)
        else one(step)
        for step in steps
    ]


def power_equivalents(template: KeyTemplate) -> list[tuple[float, float]]:
    """The power each step by heart rate stands for, in order."""
    found: list[tuple[float, float]] = []
    for step in plain_steps(template.steps):
        assert isinstance(step.target, LthrTarget)
        found.append(step.target.power_equivalent)
    return found


def assert_the_ladder(template: KeyTemplate) -> None:
    # Pyramidal's: up a level after 2 sessions, a missed one holds the level.
    assert template.progression is not None
    assert template.progression.strategy == "ladder"
    assert template.progression.params.advance_after == 2
    assert template.progression.params.hold_on_miss is True


# The SHA-256 of `long_distance.yaml`, written when the file was added (2026-12-10). A
# change to the file must change this constant on purpose, in the same commit.
LONG_DISTANCE_SHA256 = "ad8386352c4def230ef507ec4d182a56e7805fbe46228f1aad8437361b66a1b2"

# Pyramidal's six, in its order (line 11).
GENERAL = [
    "bike_threshold_intervals",
    "bike_vo2_intervals",
    "run_vo2_intervals",
    "run_tempo_intervals",
    "swim_css_100s",
    "swim_vo2_intervals",
]
# Line 12: the peak's families, each in its order.
PEAK_HALF = [
    "bike_half_durability",
    "run_half_race_pace",
    "swim_half_race_pace",
    "bike_half_race_pace",
    "run_half_durability",
]
PEAK_FULL = [
    "bike_full_durability",
    "run_full_tempo_intervals",
    "swim_full_race_pace",
    "bike_full_threshold_intervals",
    "run_full_durability",
]
# Line 13: the taper's families.
TAPER_HALF = ["bike_half_race_pace", "run_half_race_pace", "swim_half_race_pace"]
TAPER_FULL = ["bike_full_threshold_intervals", "run_full_tempo_intervals", "swim_full_race_pace"]
LONG = [
    "bike_half_durability",
    "run_half_durability",
    "bike_full_durability",
    "run_full_durability",
]
# The full's two copies of Pyramidal's templates (decision 2).
FULL_COPIES = {
    "bike_full_threshold_intervals": "bike_threshold_intervals",
    "run_full_tempo_intervals": "run_tempo_intervals",
}

# The warm-ups, recoveries and cool-downs, Pyramidal's for each sport, as `written` gives
# them. 20m is 1,200 s, 15m 900 s, 10m 600 s; a swim's warm-up is 400 m, its cool-down
# 200 m, its easy steps CSS + 8 to + 14 s.
RIDE_WARMUP = ("warmup", 1_200, None, "ftp", (0.56, 0.75))
RIDE_COOLDOWN = ("cooldown", 900, None, "ftp", (0.45, 0.65))
RUN_WARMUP = ("warmup", 900, None, "threshold_pace", (0.78, 0.88))
RUN_RECOVERY_2M = ("recovery", 120, None, "threshold_pace", (0.65, 0.78))
RUN_COOLDOWN = ("cooldown", 600, None, "threshold_pace", (0.78, 0.88))
SWIM_WARMUP = ("warmup", None, 400, "css", (8.0, 14.0))
SWIM_REST_30S = ("recovery", 30, None, "css", (8.0, 14.0))
SWIM_COOLDOWN = ("cooldown", None, 200, "css", (8.0, 14.0))
# The outdoor ride's easy range by heart rate, and the easy run's range.
EASY_RIDE = (0.69, 0.83)
EASY_RUN = (0.78, 0.88)


def test_the_long_distance_file_is_the_one_pinned(long_distance: LoadedMethodology) -> None:
    path = INSTALLED_DIR / "long_distance.yaml"

    assert hashlib.sha256(path.read_bytes()).hexdigest() == LONG_DISTANCE_SHA256
    assert long_distance.sha256 == LONG_DISTANCE_SHA256


def test_it_loads_meant_for_a_half_or_a_full_with_no_coach_notes_yet(
    long_distance: LoadedMethodology,
) -> None:
    methodology = long_distance.methodology

    assert methodology.id == "long_distance"
    assert methodology.name == "Long distance"
    assert methodology.version == 1
    assert methodology.sports == ("bike", "run", "swim")
    # Line 1: meant for a half or a full distance triathlon.
    assert methodology.meant_for is not None
    assert methodology.meant_for.discipline == "triathlon"
    assert methodology.meant_for.formats == ("half", "full")
    assert methodology.meant_for.describe() == "Meant for a half or a full distance triathlon."
    assert long_distance.reads_a_distance() is True
    # Its coach notes ship beside it, accepted by the athlete on 2026-12-10 (piece 7).
    assert long_distance.notes is not None


def test_its_summary(long_distance: LoadedMethodology) -> None:
    # A folded block: its line breaks are spaces, and it ends in one line break.
    assert long_distance.methodology.summary == (
        "Pyramidal's general training, then eight race-specific weeks of race-pace"
        " sessions and long sessions that end with a block at race effort, and a"
        " two-week taper. For a half or a full distance triathlon.\n"
    )


def test_every_merged_phase_passes_the_cross_checks(long_distance: LoadedMethodology) -> None:
    path = INSTALLED_DIR / "long_distance.yaml"
    document = yaml.safe_load(path.read_text(encoding="utf-8"))

    phases, problems = merged_phases(document, long_distance.methodology)

    assert problems == []
    assert list(phases) == ["base", "build", "peak", "taper"]
    assert cross_checks(long_distance.methodology) == []
    for name, phase in phases.items():
        assert cross_checks(phase, name) == []


# --- A. its phases ------------------------------------------------------------------------------


def test_its_phases_and_its_taper(long_distance: LoadedMethodology) -> None:
    # Line 2: the base takes what remains, build 4, peak 8, taper 2.
    assert [long_distance.weeks(name) for name in ("base", "build", "peak", "taper")] == [
        None,
        4,
        8,
        2,
    ]
    # Line 4: 0.65 then 0.45 of the load, the intensity kept.
    weekly_load = long_distance.phase("taper").progression.weekly_load
    assert isinstance(weekly_load, Taper)
    assert weekly_load.params.weeks == 2
    assert weekly_load.params.volume_factors == (0.65, 0.45)
    assert weekly_load.params.keep_intensity is True
    # Line 17: the step cycle, 3 + 1 weeks, 6% up, recovery at 65%.
    cycle = long_distance.methodology.progression.weekly_load
    assert isinstance(cycle, StepCycle)
    assert (cycle.params.build_weeks, cycle.params.recovery_weeks) == (3, 1)
    assert (cycle.params.increase, cycle.params.recovery_factor) == (0.06, 0.65)
    # Build writes nothing but its length: its blocks are the file's.
    assert long_distance.phase("build") == long_distance.methodology.model_copy(
        update={"phases": {}}
    )


# --- B. the distribution ------------------------------------------------------------------------


def zones_of(loaded: LoadedMethodology, phase: PhaseName | None) -> list[tuple[float, ...]]:
    block = loaded.methodology if phase is None else loaded.phase(phase)
    zones = block.intensity_distribution.zones
    return [(one.target, one.min, one.max) for one in (zones.low, zones.moderate, zones.high)]


def test_its_zone_shares_by_phase(long_distance: LoadedMethodology) -> None:
    # Line 5: Pyramidal's, the file's and the base's; the build takes the file's.
    file_shares = [(0.85, 0.70, 0.97), (0.10, 0.00, 0.20), (0.05, 0.00, 0.10)]
    assert zones_of(long_distance, None) == file_shares
    assert zones_of(long_distance, "build") == file_shares
    assert zones_of(long_distance, "base") == [
        (0.88, 0.70, 0.97),
        (0.09, 0.00, 0.20),
        (0.03, 0.00, 0.10),
    ]
    # Line 6: the peak.
    assert zones_of(long_distance, "peak") == [
        (0.88, 0.70, 1.00),
        (0.12, 0.00, 0.30),
        (0.00, 0.00, 0.10),
    ]
    # Line 7: the taper.
    assert zones_of(long_distance, "taper") == [
        (0.87, 0.70, 1.00),
        (0.13, 0.00, 0.30),
        (0.00, 0.00, 0.10),
    ]
    distribution = long_distance.methodology.intensity_distribution
    assert (distribution.basis, distribution.scope) == ("time_in_zone", "week")
    # Line 8: under 4 h (14,400 s) a zone may miss its bound by 15 min (900 s).
    assert distribution.short_week is not None
    assert (distribution.short_week.under, distribution.short_week.tolerance) == (14_400, 900)


# --- C. how many key sessions, and in what order --------------------------------------------------


def test_its_key_sessions_a_week_and_a_sport(long_distance: LoadedMethodology) -> None:
    # Line 9: 1 to 2 but in the peak, 1 to 3.
    for name in ("base", "build", "taper"):
        per_week = long_distance.phase(name).key_sessions.per_week
        assert (per_week.min, per_week.max) == (1, 2), name
    peak = long_distance.phase("peak").key_sessions.per_week
    assert (peak.min, peak.max) == (1, 3)
    # Line 10: bike 2, run 1, swim 1, in every phase.
    for name in PHASE_NAMES:
        assert long_distance.phase(name).key_sessions.per_sport_max == {
            "bike": 2,
            "run": 1,
            "swim": 1,
        }


def test_each_phase_holds_its_key_templates_in_order(long_distance: LoadedMethodology) -> None:
    # Lines 11 to 13: the order is part of the file's behaviour (R75).
    assert [t.id for t in templates_of(long_distance, "base")] == GENERAL
    assert [t.id for t in templates_of(long_distance, "build")] == GENERAL
    assert [t.id for t in templates_of(long_distance, "peak")] == GENERAL + PEAK_HALF + PEAK_FULL
    assert [t.id for t in templates_of(long_distance, "taper")] == (
        GENERAL + TAPER_HALF + TAPER_FULL
    )


@pytest.mark.parametrize(
    ("phase", "distance", "expected"),
    [
        ("base", None, GENERAL),
        ("base", "half", GENERAL),
        ("build", "full", GENERAL),
        ("peak", None, GENERAL),
        ("peak", "olympic", GENERAL),
        ("peak", "half", PEAK_HALF),
        ("peak", "full", PEAK_FULL),
        ("taper", None, GENERAL),
        ("taper", "half", TAPER_HALF),
        ("taper", "full", TAPER_FULL),
    ],
)
def test_a_plan_takes_its_distances_family_where_a_phase_has_one(
    long_distance: LoadedMethodology,
    phase: PhaseName,
    distance: Any,
    expected: list[str],
) -> None:
    taken = key_templates_for(templates_of(long_distance, phase), distance)
    assert [t.id for t in taken] == expected


def test_each_family_carries_its_distance_and_the_general_six_none(
    long_distance: LoadedMethodology,
) -> None:
    for name in PHASE_NAMES:
        for template in templates_of(long_distance, name):
            if template.id in GENERAL:
                expected = None
            elif template.id in PEAK_HALF:
                expected = "half"
            else:
                assert template.id in PEAK_FULL
                expected = "full"
            assert template.distance == expected, (name, template.id)


def test_the_four_long_key_sessions_are_marked_long_and_nothing_else(
    long_distance: LoadedMethodology,
) -> None:
    for name in PHASE_NAMES:
        marked = [t.id for t in templates_of(long_distance, name) if t.long]
        assert marked == (LONG if name == "peak" else []), name
    # The rides outdoors by heart rate, the runs outdoors (line 22, decision 3).
    for template_id in LONG:
        template = key(long_distance, template_id)
        assert template.environment == "outdoor"
        assert template.sport == ("bike" if template_id.startswith("bike") else "run")


def test_the_peak_and_the_taper_plan_no_high_work_for_a_distance(
    long_distance: LoadedMethodology,
) -> None:
    # Decision 1: none in the race-specific phase and the taper.
    for name in ("peak", "taper"):
        for template in templates_of(long_distance, name):
            if template.distance is not None:
                assert template.category != "high", template.id
                assert all(
                    zone_of(step.target.anchor, step.target.range) != "high"
                    for step in plain_steps(template.steps)
                ), template.id


def test_its_long_sessions_and_fills(long_distance: LoadedMethodology) -> None:
    fill_sessions = long_distance.methodology.fill_sessions
    # Line 14: 40% of the bike's week, 30% of the run's.
    assert {
        sport: long.max_share_of_week for sport, long in fill_sessions.long_session.items()
    } == {"bike": 0.40, "run": 0.30}
    # Line 15: the six fills and their lengths, 45m is 2,700 s, 2h 7,200 s, 1h 3,600 s,
    # 5h 18,000 s, 30m 1,800 s, 2h30m 9,000 s, 1h15m 4,500 s, 20m 1,200 s, 1h30m 5,400 s.
    assert [
        (t.id, t.environment, t.duration.min, t.duration.max) for t in fill_sessions.templates
    ] == [
        ("bike_endurance_trainer", "trainer", 2_700, 7_200),
        ("bike_endurance_outdoor", "outdoor", 3_600, 18_000),
        ("run_endurance_outdoor", "outdoor", 1_800, 9_000),
        ("run_endurance_treadmill", "treadmill", 1_800, 3_600),
        ("swim_endurance_pool", "pool", 1_800, 4_500),
        ("swim_endurance_open_water", "open_water", 1_200, 5_400),
    ]


def test_its_constraints(long_distance: LoadedMethodology) -> None:
    # Line 17: Pyramidal's.
    methodology = long_distance.methodology
    written_out = [one.model_dump(exclude_none=True) for one in methodology.constraints]

    assert written_out == [
        {"rule": "max_hard_days_in_row", "value": 1},
        {"rule": "min_hours_between_key_sessions", "value": 48},
        {"rule": "max_fitness_ramp_per_week", "value": 5},
        {"rule": "max_sessions_per_day", "value": 2},
        {"rule": "key_bike_power_sessions_on_trainer"},
        {"rule": "recovery_week_every", "value": 4},
    ]
    assert methodology.constraint(KeyBikePowerSessionsOnTrainer) is not None


def test_every_key_template_climbs_pyramidals_ladder(long_distance: LoadedMethodology) -> None:
    for name in PHASE_NAMES:
        for template in templates_of(long_distance, name):
            assert template.levels is not None
            assert_the_ladder(template)


# --- the zones of spec 8.1 ------------------------------------------------------------------------

# Each template's work steps by zone, in their order (lines 18 to 24): every warm-up,
# recovery, cool-down and fill is low. The half's late blocks by heart rate are low (its
# middle, 84.5% of LTHR, under 90%), its run's moderate (88.5% of threshold speed, over
# 88%); the full's late blocks are low (81% of LTHR, 81% of threshold speed) and its swim
# too (CSS + 7 s, slower than CSS + 6 s).
WORK_ZONES = {
    "bike_threshold_intervals": ["moderate"],
    "bike_vo2_intervals": ["high"],
    "run_vo2_intervals": ["high"],
    "run_tempo_intervals": ["moderate"],
    "swim_css_100s": ["moderate"],
    "swim_vo2_intervals": ["high"],
    "bike_half_durability": ["low", "low"],
    "run_half_race_pace": ["moderate"],
    "swim_half_race_pace": ["moderate"],
    "bike_half_race_pace": ["moderate"],
    "run_half_durability": ["low", "moderate"],
    "bike_full_durability": ["low", "low"],
    "run_full_tempo_intervals": ["moderate"],
    "swim_full_race_pace": ["low"],
    "bike_full_threshold_intervals": ["moderate"],
    "run_full_durability": ["low", "low"],
}


def test_by_the_zones_of_spec_8_1_each_step_is_in_its_zone(
    long_distance: LoadedMethodology,
) -> None:
    seen: set[str] = set()
    for name in PHASE_NAMES:
        for template in templates_of(long_distance, name):
            seen.add(template.id)
            steps = plain_steps(template.steps)
            zones = [zone_of(step.target.anchor, step.target.range) for step in steps]
            work = [zone for step, zone in zip(steps, zones, strict=True) if step.type == "work"]
            easy = [zone for step, zone in zip(steps, zones, strict=True) if step.type != "work"]
            assert work == WORK_ZONES[template.id], (name, template.id)
            assert set(easy) <= {"low"}, (name, template.id)
    assert seen == set(WORK_ZONES)
    for fill in long_distance.methodology.fill_sessions.templates:
        assert zone_of(fill.target.anchor, fill.target.range) == "low", fill.id


# --- D, E. the half's five ------------------------------------------------------------------------


def test_every_number_of_the_half_long_ride(long_distance: LoadedMethodology) -> None:
    template = key(long_distance, "bike_half_durability")

    # Lines 22 and 26: easy, then late at 81-88% of LTHR (power 77-83% of FTP, line 18),
    # then 10 minutes (600 s) easy.
    assert written(template.steps) == [
        ("work", {"level": "easy"}, None, "lthr", EASY_RIDE),
        ("work", {"level": "late"}, None, "lthr", (0.81, 0.88)),
        ("cooldown", 600, None, "lthr", EASY_RIDE),
    ]
    assert power_equivalents(template) == [
        (0.56, 0.75),
        (0.77, 0.83),
        (0.56, 0.75),
    ]
    assert (template.environment, template.category) == ("outdoor", "low")
    # 1h40m + 20m, 2h + 30m, 2h20m + 40m, 2h40m + 50m.
    assert template.levels is not None
    assert [template.level_values(i) for i in range(len(template.levels))] == [
        {"easy": 6_000, "late": 1_200},
        {"easy": 7_200, "late": 1_800},
        {"easy": 8_400, "late": 2_400},
        {"easy": 9_600, "late": 3_000},
    ]


def test_every_number_of_the_half_race_pace_run(long_distance: LoadedMethodology) -> None:
    template = key(long_distance, "run_half_race_pace")

    # Lines 19 and 27: the work at 86-91% of threshold speed, 2 minutes easy between.
    assert written(template.steps) == [
        RUN_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", {"level": "work"}, None, "threshold_pace", (0.86, 0.91)),
                RUN_RECOVERY_2M,
            ],
        ),
        RUN_COOLDOWN,
    ]
    assert (template.environment, template.category) == ("outdoor", "moderate")
    # 3 x 10m, 4 x 10m, 3 x 15m, 4 x 15m.
    assert template.levels is not None
    assert [template.level_values(i) for i in range(len(template.levels))] == [
        {"reps": 3, "work": 600},
        {"reps": 4, "work": 600},
        {"reps": 3, "work": 900},
        {"reps": 4, "work": 900},
    ]


def test_every_number_of_the_half_race_pace_swim(long_distance: LoadedMethodology) -> None:
    template = key(long_distance, "swim_half_race_pace")

    # Lines 20 and 29: 400 m at CSS + 2 to + 6 s, 30 s easy between.
    assert written(template.steps) == [
        SWIM_WARMUP,
        ("repeat", {"level": "reps"}, [("work", None, 400, "css", (2.0, 6.0)), SWIM_REST_30S]),
        SWIM_COOLDOWN,
    ]
    assert (template.environment, template.category) == ("pool", "moderate")
    assert template.levels == ({"reps": 3}, {"reps": 4}, {"reps": 5})


def test_every_number_of_the_half_race_pace_ride(long_distance: LoadedMethodology) -> None:
    template = key(long_distance, "bike_half_race_pace")

    # Lines 18 and 25: the work at 77-83% of FTP, 3 minutes (180 s) easy between.
    assert written(template.steps) == [
        RIDE_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", {"level": "work"}, None, "ftp", (0.77, 0.83)),
                ("recovery", 180, None, "ftp", (0.45, 0.55)),
            ],
        ),
        RIDE_COOLDOWN,
    ]
    assert (template.environment, template.category) == ("trainer", "moderate")
    # 3 x 12m, 3 x 15m, 3 x 20m, 4 x 20m.
    assert template.levels is not None
    assert [template.level_values(i) for i in range(len(template.levels))] == [
        {"reps": 3, "work": 720},
        {"reps": 3, "work": 900},
        {"reps": 3, "work": 1_200},
        {"reps": 4, "work": 1_200},
    ]


def test_every_number_of_the_half_long_run(long_distance: LoadedMethodology) -> None:
    template = key(long_distance, "run_half_durability")

    # Lines 19 and 28: easy, then late at 86-91% of threshold speed, then 5 minutes easy.
    assert written(template.steps) == [
        ("work", {"level": "easy"}, None, "threshold_pace", EASY_RUN),
        ("work", {"level": "late"}, None, "threshold_pace", (0.86, 0.91)),
        ("cooldown", 300, None, "threshold_pace", EASY_RUN),
    ]
    assert template.environment == "outdoor"
    # 60m + 15m, 70m + 20m, 80m + 25m, 90m + 30m.
    assert template.levels is not None
    assert [template.level_values(i) for i in range(len(template.levels))] == [
        {"easy": 3_600, "late": 900},
        {"easy": 4_200, "late": 1_200},
        {"easy": 4_800, "late": 1_500},
        {"easy": 5_400, "late": 1_800},
    ]


# --- D, F. the full's own three, and its two copies -----------------------------------------------


def test_every_number_of_the_full_long_ride(long_distance: LoadedMethodology) -> None:
    template = key(long_distance, "bike_full_durability")

    # Lines 21, 22 and 30: easy, then late at 78-84% of LTHR (power 68-74% of FTP), then
    # 10 minutes easy.
    assert written(template.steps) == [
        ("work", {"level": "easy"}, None, "lthr", EASY_RIDE),
        ("work", {"level": "late"}, None, "lthr", (0.78, 0.84)),
        ("cooldown", 600, None, "lthr", EASY_RIDE),
    ]
    assert power_equivalents(template) == [
        (0.56, 0.75),
        (0.68, 0.74),
        (0.56, 0.75),
    ]
    assert (template.environment, template.category) == ("outdoor", "low")
    # 2h + 50m, 2h10m + 1h10m, 2h20m + 1h30m, 2h30m + 1h50m, 2h40m + 2h10m.
    assert template.levels is not None
    assert [template.level_values(i) for i in range(len(template.levels))] == [
        {"easy": 7_200, "late": 3_000},
        {"easy": 7_800, "late": 4_200},
        {"easy": 8_400, "late": 5_400},
        {"easy": 9_000, "late": 6_600},
        {"easy": 9_600, "late": 7_800},
    ]


def test_every_number_of_the_full_long_run(long_distance: LoadedMethodology) -> None:
    template = key(long_distance, "run_full_durability")

    # Lines 23 and 31: easy, then late at 78-84% of threshold speed, then 5 minutes easy.
    assert written(template.steps) == [
        ("work", {"level": "easy"}, None, "threshold_pace", EASY_RUN),
        ("work", {"level": "late"}, None, "threshold_pace", (0.78, 0.84)),
        ("cooldown", 300, None, "threshold_pace", EASY_RUN),
    ]
    assert (template.environment, template.category) == ("outdoor", "low")
    # 1h15m + 25m, 1h20m + 35m, 1h25m + 45m, 1h30m + 55m.
    assert template.levels is not None
    assert [template.level_values(i) for i in range(len(template.levels))] == [
        {"easy": 4_500, "late": 1_500},
        {"easy": 4_800, "late": 2_100},
        {"easy": 5_100, "late": 2_700},
        {"easy": 5_400, "late": 3_300},
    ]


def test_every_number_of_the_full_race_pace_swim(long_distance: LoadedMethodology) -> None:
    template = key(long_distance, "swim_full_race_pace")

    # Lines 24 and 32: 800 m at CSS + 5 to + 9 s, 30 s easy between.
    assert written(template.steps) == [
        SWIM_WARMUP,
        ("repeat", {"level": "reps"}, [("work", None, 800, "css", (5.0, 9.0)), SWIM_REST_30S]),
        SWIM_COOLDOWN,
    ]
    assert (template.environment, template.category) == ("pool", "low")
    assert template.levels == ({"reps": 2}, {"reps": 3}, {"reps": 4})


@pytest.mark.parametrize("template_id", list(FULL_COPIES))
def test_the_fulls_two_copies_are_pyramidals_but_for_id_and_distance(
    long_distance: LoadedMethodology, pyramidal: LoadedMethodology, template_id: str
) -> None:
    copied = FULL_COPIES[template_id]
    expected = next(t for t in pyramidal.methodology.key_sessions.templates if t.id == copied)

    for phase in ("peak", "taper"):
        assert key(long_distance, template_id, phase) == expected.model_copy(
            update={"id": template_id, "distance": "full"}
        )


def test_a_template_in_the_peak_and_the_taper_is_the_same_in_both(
    long_distance: LoadedMethodology,
) -> None:
    for template_id in GENERAL + TAPER_HALF + TAPER_FULL:
        assert key(long_distance, template_id, "taper") == key(long_distance, template_id)


# --- what it copies of Pyramidal ------------------------------------------------------------------


def test_the_general_six_are_pyramidals_in_every_phase(
    long_distance: LoadedMethodology, pyramidal: LoadedMethodology
) -> None:
    theirs = pyramidal.methodology.key_sessions.templates
    for name in PHASE_NAMES:
        assert templates_of(long_distance, name)[:6] == theirs, name


def test_what_it_copies_of_pyramidal_is_equal(
    long_distance: LoadedMethodology, pyramidal: LoadedMethodology
) -> None:
    ours, theirs = long_distance.methodology, pyramidal.methodology

    assert ours.intensity_distribution == theirs.intensity_distribution
    assert ours.key_sessions == theirs.key_sessions
    assert ours.fill_sessions == theirs.fill_sessions
    assert ours.progression == theirs.progression
    assert ours.constraints == theirs.constraints
    assert long_distance.phase("base").intensity_distribution == (
        pyramidal.phase("base").intensity_distribution
    )
    assert long_distance.phase("taper").progression == pyramidal.phase("taper").progression


# --- its sources ----------------------------------------------------------------------------------


def test_every_source_says_what_it_supports(long_distance: LoadedMethodology) -> None:
    sources = long_distance.methodology.sources
    titles = [source.title for source in sources]

    assert len(titles) == len(set(titles))
    assert all(source.supports for source in sources)
    # Every key template is backed by name, but the swim's VO2 copy, whose numbers have
    # no published source (R9).
    for template_id in [*GENERAL, *PEAK_HALF, *PEAK_FULL]:
        if template_id != "swim_vo2_intervals":
            assert any(template_id in source.supports for source in sources), template_id
    # The build's 4 weeks rest on no source (line 2), so none claims them.
    assert not [s for s in sources if "phases.build.weeks" in s.supports]
