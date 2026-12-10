"""The Norwegian file that ships with the application (spec 9.5).

Every number of its key templates, its zone shares, its phases and its constraints
is written out here, so a changed number fails a test. The blocks it copies from
Pyramidal are also held by comparing the two loaded files, model to model.
"""

import hashlib
from typing import Any

import pytest
import yaml

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file, load_installed
from app.methodology.phases import merged_phases
from app.methodology.primitives import (
    KeyBikePowerSessionsOnTrainer,
    MinHoursBetweenKeySessions,
    StepCycle,
    Taper,
)
from app.methodology.schema import (
    CssTarget,
    DoubleDays,
    FtpTarget,
    HrCeiling,
    KeyTemplate,
    LevelRef,
    Repeat,
    Step,
    ThresholdPaceTarget,
    cross_checks,
)
from app.planner.zones import zone_of


@pytest.fixture(scope="module")
def norwegian() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "norwegian.yaml")


@pytest.fixture(scope="module")
def pyramidal() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "pyramidal.yaml")


def plain_steps(steps: tuple[Step | Repeat, ...]) -> list[Step]:
    found: list[Step] = []
    for step in steps:
        found.extend(step.steps if isinstance(step, Repeat) else (step,))
    return found


def key(loaded: LoadedMethodology, template_id: str) -> KeyTemplate:
    (found,) = [t for t in loaded.methodology.key_sessions.templates if t.id == template_id]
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


def assert_the_ladder(template: KeyTemplate) -> None:
    assert template.progression is not None
    assert template.progression.strategy == "ladder"
    assert template.progression.params.advance_after == 2
    assert template.progression.params.hold_on_miss is True


# The SHA-256 of `norwegian.yaml`, written anew on 2026-12-09 for its version 2,
# which plans double threshold days (the numbers the athlete accepted that day). A
# change to the file must change this constant on purpose, in the same commit.
NORWEGIAN_SHA256 = "3c97ea86538efef5e0871420859c8d1b8f3d6f0d96080f91ffd6ad0c4cdd1d38"

# The order is part of the file's behaviour (R75).
KEY_TEMPLATES = [
    ("bike_threshold_8min", "bike", "moderate"),
    ("bike_threshold_12min", "bike", "moderate"),
    ("bike_vo2_intervals", "bike", "high"),
    ("run_vo2_intervals", "run", "high"),
    ("run_threshold_6min", "run", "moderate"),
    ("run_threshold_3min", "run", "moderate"),
    ("swim_threshold_100s", "swim", "moderate"),
    ("swim_vo2_intervals", "swim", "high"),
    ("swim_threshold_200s", "swim", "moderate"),
]
THRESHOLD_TEMPLATES = [one for one, _, category in KEY_TEMPLATES if category == "moderate"]
HIGH_TEMPLATES = ["bike_vo2_intervals", "run_vo2_intervals", "swim_vo2_intervals"]
WITH_HR_CEILING = [
    "bike_threshold_8min",
    "bike_threshold_12min",
    "run_threshold_6min",
    "run_threshold_3min",
]

# The warm-ups, recoveries and cool-downs, as `written` gives them. 20m is 1,200 s,
# 15m 900 s, 10m 600 s; a swim's warm-up is 400 m and its cool-down 200 m.
RIDE_WARMUP = ("warmup", 1_200, None, "ftp", (0.56, 0.75))
RIDE_RECOVERY_2M = ("recovery", 120, None, "ftp", (0.45, 0.55))
RIDE_COOLDOWN = ("cooldown", 900, None, "ftp", (0.45, 0.65))
RUN_WARMUP = ("warmup", 900, None, "threshold_pace", (0.78, 0.88))
RUN_COOLDOWN = ("cooldown", 600, None, "threshold_pace", (0.78, 0.88))
SWIM_WARMUP = ("warmup", None, 400, "css", (8.0, 14.0))
SWIM_COOLDOWN = ("cooldown", None, 200, "css", (8.0, 14.0))


def test_the_norwegian_file_is_the_one_pinned(norwegian: LoadedMethodology) -> None:
    path = INSTALLED_DIR / "norwegian.yaml"

    assert hashlib.sha256(path.read_bytes()).hexdigest() == NORWEGIAN_SHA256
    assert norwegian.sha256 == NORWEGIAN_SHA256


def test_it_loads_with_its_three_sports_and_says_it_is_an_approximation(
    norwegian: LoadedMethodology,
) -> None:
    methodology = norwegian.methodology

    assert methodology.id == "norwegian"
    assert methodology.name == "Norwegian"
    # Version 2 since 2026-12-09: it plans double threshold days.
    assert methodology.version == 2
    assert methodology.sports == ("bike", "run", "swim")
    # Spec 9.5: without lactate control the file is an approximation, and says so.
    assert "approximation" in methodology.summary
    assert "lactate" in methodology.summary


def test_its_summary_says_it_plans_double_threshold_days(norwegian: LoadedMethodology) -> None:
    # A folded block: its line breaks are spaces, and it ends in one line break.
    assert norwegian.methodology.summary == (
        "Most training time at low intensity, with frequent threshold work held just"
        " below threshold by power, pace and a heart rate ceiling, and a small share at"
        " high intensity. Single threshold sessions, and double-threshold days, two"
        " short threshold sessions on one day, on the weekdays the athlete names. An"
        " approximation of the Norwegian method without lactate control. For the bike,"
        " the run and the swim.\n"
    )


def test_the_installed_files_load_together_at_start_up() -> None:
    installed = load_installed(INSTALLED_DIR)

    # Four since the Long distance file (long distance, stage 3).
    assert sorted(installed) == ["long_distance", "norwegian", "polarized_80_20", "pyramidal"]
    # Its coach notes ship beside it, accepted by the athlete on 2026-12-09.
    assert installed["norwegian"].notes is not None


def test_its_nine_key_templates_in_order(norwegian: LoadedMethodology) -> None:
    templates = norwegian.methodology.key_sessions.templates

    assert [(t.id, t.sport, t.category) for t in templates] == KEY_TEMPLATES


def test_its_key_sessions_a_week_and_a_sport(norwegian: LoadedMethodology) -> None:
    key_sessions = norwegian.methodology.key_sessions

    assert (key_sessions.per_week.min, key_sessions.per_week.max) == (1, 3)
    assert key_sessions.per_sport_max == {"bike": 3, "run": 2, "swim": 2}


def test_its_double_days(norwegian: LoadedMethodology) -> None:
    # The numbers the athlete accepted on 2026-12-09: at most 2 double days a week,
    # and 6 hours from the end of a day's first session to the start of its second.
    assert norwegian.methodology.key_sessions.double_days == DoubleDays(
        per_week_max=2, hours_between_min=6
    )


def test_the_base_and_every_merged_phase_carry_the_double_days(
    norwegian: LoadedMethodology,
) -> None:
    block = DoubleDays(per_week_max=2, hours_between_min=6)

    # No phase writes its own key sessions, so each carries the file's block.
    for name in ("base", "build", "peak", "taper"):
        assert norwegian.phase(name).key_sessions.double_days == block
    for phase in norwegian.phases.values():
        assert phase.key_sessions.double_days == block


def test_its_zone_shares(norwegian: LoadedMethodology) -> None:
    distribution = norwegian.methodology.intensity_distribution
    zones = distribution.zones

    assert (distribution.basis, distribution.scope) == ("time_in_zone", "week")
    assert (zones.low.target, zones.low.min, zones.low.max) == (0.83, 0.70, 0.97)
    assert (zones.moderate.target, zones.moderate.min, zones.moderate.max) == (0.13, 0.00, 0.30)
    assert (zones.high.target, zones.high.min, zones.high.max) == (0.04, 0.00, 0.10)
    assert distribution.short_week is not None
    # 4h is 14,400 s and 15m is 900 s.
    assert (distribution.short_week.under, distribution.short_week.tolerance) == (14_400, 900)


def test_its_phases(norwegian: LoadedMethodology) -> None:
    # No base and no peak of its own; a build of 7 weeks; a taper of 2.
    assert sorted(norwegian.methodology.phases) == ["build", "taper"]
    assert [norwegian.weeks(name) for name in ("base", "build", "peak", "taper")] == [
        None,
        7,
        0,
        2,
    ]
    # No base phase is written, so the base reads the file itself; the build writes
    # nothing but its length, so its blocks are the file's.
    assert "base" not in norwegian.phases
    assert norwegian.phase("base") == norwegian.methodology
    assert norwegian.phase("build") == norwegian.methodology.model_copy(update={"phases": {}})
    taper = norwegian.phase("taper")
    zones = taper.intensity_distribution.zones
    # The taper names its targets alone; the bands are the file's.
    assert (zones.low.target, zones.low.min, zones.low.max) == (0.83, 0.70, 0.97)
    assert (zones.moderate.target, zones.moderate.min, zones.moderate.max) == (0.11, 0.00, 0.30)
    assert (zones.high.target, zones.high.min, zones.high.max) == (0.06, 0.00, 0.10)
    weekly_load = taper.progression.weekly_load
    assert isinstance(weekly_load, Taper)
    assert weekly_load.params.weeks == 2
    assert weekly_load.params.volume_factors == (0.65, 0.45)
    assert weekly_load.params.keep_intensity is True
    cycle = norwegian.methodology.progression.weekly_load
    assert isinstance(cycle, StepCycle)
    assert (cycle.params.build_weeks, cycle.params.recovery_weeks) == (3, 1)
    assert (cycle.params.increase, cycle.params.recovery_factor) == (0.06, 0.65)


def test_the_taper_holds_no_key_sessions_of_its_own(norwegian: LoadedMethodology) -> None:
    assert norwegian.methodology.phases["taper"].key_sessions is None
    assert norwegian.phase("taper").key_sessions == norwegian.methodology.key_sessions


def test_every_merged_phase_passes_the_cross_checks(norwegian: LoadedMethodology) -> None:
    path = INSTALLED_DIR / "norwegian.yaml"
    document = yaml.safe_load(path.read_text(encoding="utf-8"))

    phases, problems = merged_phases(document, norwegian.methodology)

    assert problems == []
    assert list(phases) == ["build", "taper"]
    assert cross_checks(norwegian.methodology) == []
    for name, phase in phases.items():
        assert cross_checks(phase, name) == []


def test_its_constraints(norwegian: LoadedMethodology) -> None:
    written_out = [one.model_dump(exclude_none=True) for one in norwegian.methodology.constraints]

    assert written_out == [
        {"rule": "max_hard_days_in_row", "value": 1},
        {"rule": "min_hours_between_key_sessions", "value": 44},
        {"rule": "max_fitness_ramp_per_week", "value": 5},
        {"rule": "max_sessions_per_day", "value": 2},
        {"rule": "key_bike_power_sessions_on_trainer"},
        {"rule": "recovery_week_every", "value": 4},
    ]


def test_by_the_zones_of_spec_8_1_easy_steps_are_low_threshold_work_moderate_and_vo2_work_high(
    norwegian: LoadedMethodology,
) -> None:
    methodology = norwegian.methodology
    zoned: list[tuple[str, str, str]] = []
    for template in methodology.key_sessions.templates:
        for step in plain_steps(template.steps):
            zoned.append((template.id, step.type, zone_of(step.target.anchor, step.target.range)))
    for fill in methodology.fill_sessions.templates:
        zoned.append((fill.id, "fill", zone_of(fill.target.anchor, fill.target.range)))

    assert {kind for _, kind, _ in zoned} == {"warmup", "work", "recovery", "cooldown", "fill"}
    for template_id, kind, zone in zoned:
        if kind != "work":
            expected = "low"
        elif template_id in THRESHOLD_TEMPLATES:
            expected = "moderate"
        else:
            assert template_id in HIGH_TEMPLATES
            expected = "high"
        assert zone == expected, (template_id, kind, zone)


def test_the_heart_rate_ceiling_is_on_the_four_threshold_rides_and_runs_alone(
    norwegian: LoadedMethodology,
) -> None:
    ceilings = {t.id: t.hr_ceiling for t in norwegian.methodology.key_sessions.templates}

    assert ceilings == {
        template_id: HrCeiling(below_lthr=5) if template_id in WITH_HR_CEILING else None
        for template_id, _, _ in KEY_TEMPLATES
    }
    # The phases read the file's templates, ceilings and all.
    for name in ("base", "build", "peak", "taper"):
        assert {
            t.id: t.hr_ceiling for t in norwegian.phase(name).key_sessions.templates
        } == ceilings


def test_its_rides_are_on_the_trainer_by_power_its_runs_by_pace_and_its_swims_against_css(
    norwegian: LoadedMethodology,
) -> None:
    methodology = norwegian.methodology
    environments = {"bike": "trainer", "run": "outdoor", "swim": "pool"}
    by_sport = {"bike": FtpTarget, "run": ThresholdPaceTarget, "swim": CssTarget}

    assert methodology.constraint(KeyBikePowerSessionsOnTrainer) is not None
    for template in methodology.key_sessions.templates:
        assert template.environment == environments[template.sport]
        assert template.levels is not None
        assert_the_ladder(template)
        assert all(
            isinstance(step.target, by_sport[template.sport])
            for step in plain_steps(template.steps)
        )


def test_every_number_of_the_8_minute_ride(norwegian: LoadedMethodology) -> None:
    template = key(norwegian, "bike_threshold_8min")

    # 8m is 480 s.
    assert written(template.steps) == [
        RIDE_WARMUP,
        ("repeat", {"level": "reps"}, [("work", 480, None, "ftp", (0.88, 0.94)), RIDE_RECOVERY_2M]),
        RIDE_COOLDOWN,
    ]
    assert template.levels == ({"reps": 4}, {"reps": 5}, {"reps": 6}, {"reps": 7})
    assert_the_ladder(template)


def test_every_number_of_the_12_minute_ride(norwegian: LoadedMethodology) -> None:
    template = key(norwegian, "bike_threshold_12min")

    # 12m is 720 s.
    assert written(template.steps) == [
        RIDE_WARMUP,
        ("repeat", {"level": "reps"}, [("work", 720, None, "ftp", (0.88, 0.94)), RIDE_RECOVERY_2M]),
        RIDE_COOLDOWN,
    ]
    assert template.levels == ({"reps": 3}, {"reps": 4}, {"reps": 5})
    assert_the_ladder(template)


def test_every_number_of_the_6_minute_run(norwegian: LoadedMethodology) -> None:
    template = key(norwegian, "run_threshold_6min")

    # 6m is 360 s, 1m 60 s.
    assert written(template.steps) == [
        RUN_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", 360, None, "threshold_pace", (0.92, 0.97)),
                ("recovery", 60, None, "threshold_pace", (0.65, 0.78)),
            ],
        ),
        RUN_COOLDOWN,
    ]
    assert template.levels == ({"reps": 4}, {"reps": 5}, {"reps": 6})
    assert_the_ladder(template)


def test_every_number_of_the_3_minute_run(norwegian: LoadedMethodology) -> None:
    template = key(norwegian, "run_threshold_3min")

    # 3m is 180 s, 1m 60 s. Not spec 9.5's 92-97%: the short repeats go faster.
    assert written(template.steps) == [
        RUN_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", 180, None, "threshold_pace", (0.95, 1.00)),
                ("recovery", 60, None, "threshold_pace", (0.65, 0.78)),
            ],
        ),
        RUN_COOLDOWN,
    ]
    assert template.levels == ({"reps": 8}, {"reps": 10}, {"reps": 12})
    assert_the_ladder(template)


def test_every_number_of_the_100_m_swim(norwegian: LoadedMethodology) -> None:
    template = key(norwegian, "swim_threshold_100s")

    # By distance but the rest at the wall, 15 seconds of easy swimming.
    assert written(template.steps) == [
        SWIM_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", None, 100, "css", (3.0, 6.0)),
                ("recovery", 15, None, "css", (8.0, 14.0)),
            ],
        ),
        SWIM_COOLDOWN,
    ]
    assert template.levels == ({"reps": 12}, {"reps": 15}, {"reps": 20}, {"reps": 25})
    assert_the_ladder(template)


def test_every_number_of_the_200_m_swim(norwegian: LoadedMethodology) -> None:
    template = key(norwegian, "swim_threshold_200s")

    # The rest at the wall, 30 seconds of easy swimming.
    assert written(template.steps) == [
        SWIM_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", None, 200, "css", (3.0, 6.0)),
                ("recovery", 30, None, "css", (8.0, 14.0)),
            ],
        ),
        SWIM_COOLDOWN,
    ]
    assert template.levels == ({"reps": 6}, {"reps": 8}, {"reps": 10}, {"reps": 12})
    assert_the_ladder(template)


def test_every_number_of_the_vo2_templates(norwegian: LoadedMethodology) -> None:
    # Pyramidal's, compared below; written out here too, so a changed number of either
    # file fails a test of its own.
    bike = key(norwegian, "bike_vo2_intervals")
    run = key(norwegian, "run_vo2_intervals")
    swim = key(norwegian, "swim_vo2_intervals")

    assert written(bike.steps) == [
        RIDE_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", {"level": "work"}, None, "ftp", (1.06, 1.15)),
                ("recovery", {"level": "rest"}, None, "ftp", (0.45, 0.55)),
            ],
        ),
        RIDE_COOLDOWN,
    ]
    # 4m is 240 s, 3m 180 s, 5m 300 s, 2m30s 150 s.
    assert [bike.level_values(i) for i in range(5)] == [
        {"reps": 4, "work": 240, "rest": 180},
        {"reps": 5, "work": 240, "rest": 180},
        {"reps": 4, "work": 300, "rest": 150},
        {"reps": 5, "work": 300, "rest": 150},
        {"reps": 6, "work": 300, "rest": 150},
    ]
    assert bike.levels is not None
    assert len(bike.levels) == 5
    assert written(run.steps) == [
        RUN_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", 240, None, "threshold_pace", (1.04, 1.10)),
                ("recovery", 180, None, "threshold_pace", (0.65, 0.78)),
            ],
        ),
        RUN_COOLDOWN,
    ]
    assert run.levels == ({"reps": 4}, {"reps": 5}, {"reps": 6})
    assert written(swim.steps) == [
        SWIM_WARMUP,
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", None, 100, "css", (-4.0, -1.0)),
                ("recovery", None, 50, "css", (8.0, 14.0)),
            ],
        ),
        SWIM_COOLDOWN,
    ]
    assert swim.levels == ({"reps": 6}, {"reps": 8}, {"reps": 10}, {"reps": 12})


@pytest.mark.parametrize("template_id", HIGH_TEMPLATES)
def test_each_high_template_is_pyramidals(
    norwegian: LoadedMethodology, pyramidal: LoadedMethodology, template_id: str
) -> None:
    assert key(norwegian, template_id) == key(pyramidal, template_id)


def test_what_it_copies_from_pyramidal_is_equal(
    norwegian: LoadedMethodology, pyramidal: LoadedMethodology
) -> None:
    ours, theirs = norwegian.methodology, pyramidal.methodology

    assert ours.fill_sessions.templates == theirs.fill_sessions.templates
    assert ours.fill_sessions.long_session == theirs.fill_sessions.long_session
    assert ours.progression == theirs.progression
    assert ours.intensity_distribution.short_week == theirs.intensity_distribution.short_week
    assert norwegian.weeks("build") == pyramidal.weeks("build")
    assert norwegian.phase("taper").progression == pyramidal.phase("taper").progression
    # Every constraint but the hours between key sessions, which are 44 here and 48 there.
    assert [one for one in ours.constraints if not isinstance(one, MinHoursBetweenKeySessions)] == [
        one for one in theirs.constraints if not isinstance(one, MinHoursBetweenKeySessions)
    ]
    ours_hours = ours.constraint(MinHoursBetweenKeySessions)
    theirs_hours = theirs.constraint(MinHoursBetweenKeySessions)
    assert ours_hours is not None
    assert theirs_hours is not None
    assert (ours_hours.value, theirs_hours.value) == (44, 48)


def test_the_warm_ups_recoveries_and_cool_downs_are_pyramidals(
    norwegian: LoadedMethodology, pyramidal: LoadedMethodology
) -> None:
    # Each easy step of a sport's key templates is one of Pyramidal's easy steps of
    # that sport, but a recovery's length, which follows the repeat's own source.
    def easy(loaded: LoadedMethodology) -> set[tuple[str, str, Any, Any]]:
        return {
            (t.sport, step.type, step.target.anchor, step.target.range)
            for t in loaded.methodology.key_sessions.templates
            for step in plain_steps(t.steps)
            if step.type != "work"
        }

    assert easy(norwegian) == easy(pyramidal)


def test_every_source_says_what_it_supports(norwegian: LoadedMethodology) -> None:
    sources = norwegian.methodology.sources
    titles = [source.title for source in sources]

    assert len(titles) == len(set(titles))
    assert all(source.supports for source in sources)
    # Every key template is backed by name, but the swim's VO2 copy, whose numbers
    # have no published source (R9).
    for template_id, _, _ in KEY_TEMPLATES:
        if template_id == "swim_vo2_intervals":
            continue
        assert any(template_id in source.supports for source in sources), template_id
    assert any("hr_ceiling" in source.supports for source in sources)
    assert any("min_hours_between_key_sessions" in source.supports for source in sources)
