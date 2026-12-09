"""The Pyramidal file that ships with the application (spec 9.6).

Every number of its key templates and of its zone shares is written out here,
so a changed number fails a test. The numbers it shares with Polarized 80/20
are held by comparing the two loaded files, not written out again.
"""

import hashlib
from typing import Any

import pytest

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.primitives import KeyBikePowerSessionsOnTrainer, StepCycle, Taper
from app.methodology.schema import (
    CssTarget,
    FtpTarget,
    KeyTemplate,
    LevelRef,
    Repeat,
    Step,
    ThresholdPaceTarget,
)
from app.planner.zones import zone_of


@pytest.fixture(scope="module")
def pyramidal() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "pyramidal.yaml")


@pytest.fixture(scope="module")
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "polarized_80_20.yaml")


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


# The SHA-256 of `pyramidal.yaml`, written when the file was added (2026-12-08). A
# change to the file must change this constant on purpose, in the same commit.
PYRAMIDAL_SHA256 = "6fb5fd6435d2485b5cd88854196a5bb3ee658e0b954ede66893d1a1e71a9d1d5"

THRESHOLD_TEMPLATES = ("bike_threshold_intervals", "run_tempo_intervals", "swim_css_100s")
# Each VO2 template and the Polarized template it copies.
COPIES = {
    "bike_vo2_intervals": ("bike_short_intervals", "VO2max intervals"),
    "run_vo2_intervals": ("run_short_intervals", "VO2max run intervals"),
    "swim_vo2_intervals": ("swim_short_intervals", "VO2max swim intervals"),
}


def test_the_pyramidal_file_is_the_one_pinned(pyramidal: LoadedMethodology) -> None:
    path = INSTALLED_DIR / "pyramidal.yaml"

    assert hashlib.sha256(path.read_bytes()).hexdigest() == PYRAMIDAL_SHA256
    assert pyramidal.sha256 == PYRAMIDAL_SHA256


def test_it_loads_with_its_three_sports_and_its_six_key_templates_in_order(
    pyramidal: LoadedMethodology,
) -> None:
    methodology = pyramidal.methodology

    assert methodology.id == "pyramidal"
    assert methodology.name == "Pyramidal"
    assert methodology.version == 1
    assert methodology.sports == ("bike", "run", "swim")
    # The order is part of the file's behaviour (R75): the builder takes each
    # sport's templates in turn in this order.
    assert [(t.id, t.name, t.category) for t in methodology.key_sessions.templates] == [
        ("bike_threshold_intervals", "Threshold intervals", "moderate"),
        ("bike_vo2_intervals", "VO2max intervals", "high"),
        ("run_vo2_intervals", "VO2max run intervals", "high"),
        ("run_tempo_intervals", "Tempo intervals", "moderate"),
        ("swim_css_100s", "CSS hundreds", "moderate"),
        ("swim_vo2_intervals", "VO2max swim intervals", "high"),
    ]
    assert methodology.key_sessions.per_week.min == 1
    assert methodology.key_sessions.per_week.max == 2
    assert methodology.key_sessions.per_sport_max == {"bike": 2, "run": 1, "swim": 1}


def test_its_coach_notes_ship_beside_it(pyramidal: LoadedMethodology) -> None:
    # Accepted by the athlete on 2026-12-09; the record and its words are held in
    # test_shipped_notes.py.
    assert pyramidal.notes is not None


def test_its_zone_shares(pyramidal: LoadedMethodology) -> None:
    distribution = pyramidal.methodology.intensity_distribution
    zones = distribution.zones

    assert (distribution.basis, distribution.scope) == ("time_in_zone", "week")
    assert (zones.low.target, zones.low.min, zones.low.max) == (0.85, 0.70, 0.97)
    assert (zones.moderate.target, zones.moderate.min, zones.moderate.max) == (0.10, 0.00, 0.20)
    assert (zones.high.target, zones.high.min, zones.high.max) == (0.05, 0.00, 0.10)
    assert distribution.short_week is not None
    # 4h is 14,400 s and 15m is 900 s.
    assert (distribution.short_week.under, distribution.short_week.tolerance) == (14_400, 900)


def test_its_base_and_taper_hold_their_own_targets_within_the_files_bands(
    pyramidal: LoadedMethodology,
) -> None:
    base = pyramidal.phase("base").intensity_distribution.zones
    taper = pyramidal.phase("taper").intensity_distribution.zones

    # Each phase names its targets alone; the bands are the file's.
    assert (base.low.target, base.low.min, base.low.max) == (0.88, 0.70, 0.97)
    assert (base.moderate.target, base.moderate.min, base.moderate.max) == (0.09, 0.00, 0.20)
    assert (base.high.target, base.high.min, base.high.max) == (0.03, 0.00, 0.10)
    assert (taper.low.target, taper.low.min, taper.low.max) == (0.83, 0.70, 0.97)
    assert (taper.moderate.target, taper.moderate.min, taper.moderate.max) == (0.11, 0.00, 0.20)
    assert (taper.high.target, taper.high.min, taper.high.max) == (0.06, 0.00, 0.10)


def test_its_build_lasts_seven_weeks_it_has_no_peak_and_its_taper_keeps_the_intensity(
    pyramidal: LoadedMethodology,
) -> None:
    assert "peak" not in pyramidal.phases
    assert [pyramidal.weeks(name) for name in ("base", "build", "peak", "taper")] == [
        None,
        7,
        0,
        2,
    ]
    # Build writes nothing but its length: its blocks are the file's.
    assert pyramidal.phase("build") == pyramidal.methodology.model_copy(update={"phases": {}})
    weekly_load = pyramidal.phase("taper").progression.weekly_load
    assert isinstance(weekly_load, Taper)
    assert weekly_load.params.weeks == 2
    assert weekly_load.params.volume_factors == (0.65, 0.45)
    assert weekly_load.params.keep_intensity is True
    cycle = pyramidal.methodology.progression.weekly_load
    assert isinstance(cycle, StepCycle)
    assert (cycle.params.build_weeks, cycle.params.recovery_weeks) == (3, 1)


def test_by_the_zones_of_spec_8_1_easy_steps_are_low_threshold_work_moderate_and_vo2_work_high(
    pyramidal: LoadedMethodology,
) -> None:
    methodology = pyramidal.methodology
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
            assert template_id in COPIES
            expected = "high"
        assert zone == expected, (template_id, kind, zone)


@pytest.mark.parametrize("template_id", list(COPIES))
def test_each_vo2_template_is_polarizeds_with_a_new_id_and_name(
    pyramidal: LoadedMethodology, polarized: LoadedMethodology, template_id: str
) -> None:
    copied, name = COPIES[template_id]

    assert key(pyramidal, template_id) == key(polarized, copied).model_copy(
        update={"id": template_id, "name": name}
    )


def test_what_it_shares_with_polarized_is_equal(
    pyramidal: LoadedMethodology, polarized: LoadedMethodology
) -> None:
    ours, theirs = pyramidal.methodology, polarized.methodology

    assert ours.fill_sessions == theirs.fill_sessions
    assert ours.fill_sessions.long_session == theirs.fill_sessions.long_session
    assert ours.progression == theirs.progression
    assert ours.constraints == theirs.constraints
    assert ours.key_sessions.per_week == theirs.key_sessions.per_week
    assert ours.key_sessions.per_sport_max == theirs.key_sessions.per_sport_max
    assert ours.intensity_distribution.short_week == theirs.intensity_distribution.short_week
    assert pyramidal.weeks("build") == polarized.weeks("build")
    assert pyramidal.phase("taper").progression == polarized.phase("taper").progression


def test_its_rides_are_on_the_trainer_by_power_its_runs_by_pace_and_its_swims_against_css(
    pyramidal: LoadedMethodology,
) -> None:
    methodology = pyramidal.methodology
    templates = methodology.key_sessions.templates

    assert methodology.constraint(KeyBikePowerSessionsOnTrainer) is not None
    assert [(t.id, t.sport, t.environment) for t in templates] == [
        ("bike_threshold_intervals", "bike", "trainer"),
        ("bike_vo2_intervals", "bike", "trainer"),
        ("run_vo2_intervals", "run", "outdoor"),
        ("run_tempo_intervals", "run", "outdoor"),
        ("swim_css_100s", "swim", "pool"),
        ("swim_vo2_intervals", "swim", "pool"),
    ]
    by_sport = {"bike": FtpTarget, "run": ThresholdPaceTarget, "swim": CssTarget}
    for template in templates:
        assert template.levels is not None
        assert template.progression is not None
        assert all(
            isinstance(step.target, by_sport[template.sport])
            for step in plain_steps(template.steps)
        )


def test_every_number_of_the_threshold_ride(pyramidal: LoadedMethodology) -> None:
    template = key(pyramidal, "bike_threshold_intervals")

    # 20m is 1,200 s, 2m 120 s, 15m 900 s.
    assert written(template.steps) == [
        ("warmup", 1_200, None, "ftp", (0.56, 0.75)),
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", {"level": "work"}, None, "ftp", (0.95, 1.00)),
                ("recovery", 120, None, "ftp", (0.45, 0.55)),
            ],
        ),
        ("cooldown", 900, None, "ftp", (0.45, 0.65)),
    ]
    # 6m is 360 s, 7m 420 s, 8m 480 s.
    assert [template.level_values(i) for i in range(3)] == [
        {"reps": 5, "work": 360},
        {"reps": 6, "work": 420},
        {"reps": 6, "work": 480},
    ]
    assert template.levels is not None
    assert len(template.levels) == 3
    assert template.progression is not None
    assert template.progression.strategy == "ladder"
    assert template.progression.params.advance_after == 2
    assert template.progression.params.hold_on_miss is True


def test_every_number_of_the_tempo_run(pyramidal: LoadedMethodology) -> None:
    template = key(pyramidal, "run_tempo_intervals")

    # 15m is 900 s, 10m 600 s, 2m 120 s.
    assert written(template.steps) == [
        ("warmup", 900, None, "threshold_pace", (0.78, 0.88)),
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", 600, None, "threshold_pace", (0.88, 0.94)),
                ("recovery", 120, None, "threshold_pace", (0.65, 0.78)),
            ],
        ),
        ("cooldown", 600, None, "threshold_pace", (0.78, 0.88)),
    ]
    assert template.levels == ({"reps": 3}, {"reps": 4}, {"reps": 5}, {"reps": 6})
    assert template.progression is not None
    assert template.progression.strategy == "ladder"
    assert template.progression.params.advance_after == 2
    assert template.progression.params.hold_on_miss is True


def test_every_number_of_the_css_hundreds(pyramidal: LoadedMethodology) -> None:
    template = key(pyramidal, "swim_css_100s")

    # By distance but the rest at the wall, 15 seconds of easy swimming.
    assert written(template.steps) == [
        ("warmup", None, 400, "css", (8.0, 14.0)),
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", None, 100, "css", (0.0, 3.0)),
                ("recovery", 15, None, "css", (8.0, 14.0)),
            ],
        ),
        ("cooldown", None, 200, "css", (8.0, 14.0)),
    ]
    assert template.levels == ({"reps": 8}, {"reps": 10}, {"reps": 12}, {"reps": 15}, {"reps": 20})
    assert template.progression is not None
    assert template.progression.strategy == "ladder"
    assert template.progression.params.advance_after == 2
    assert template.progression.params.hold_on_miss is True


def test_every_number_of_the_vo2_templates(pyramidal: LoadedMethodology) -> None:
    # Copies of Polarized's, compared above; written out here too, so a changed
    # number of either file fails a test of its own.
    bike = key(pyramidal, "bike_vo2_intervals")
    run = key(pyramidal, "run_vo2_intervals")
    swim = key(pyramidal, "swim_vo2_intervals")

    assert written(bike.steps) == [
        ("warmup", 1_200, None, "ftp", (0.56, 0.75)),
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", {"level": "work"}, None, "ftp", (1.06, 1.15)),
                ("recovery", {"level": "rest"}, None, "ftp", (0.45, 0.55)),
            ],
        ),
        ("cooldown", 900, None, "ftp", (0.45, 0.65)),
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
        ("warmup", 900, None, "threshold_pace", (0.78, 0.88)),
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", 240, None, "threshold_pace", (1.04, 1.10)),
                ("recovery", 180, None, "threshold_pace", (0.65, 0.78)),
            ],
        ),
        ("cooldown", 600, None, "threshold_pace", (0.78, 0.88)),
    ]
    assert run.levels == ({"reps": 4}, {"reps": 5}, {"reps": 6})
    assert written(swim.steps) == [
        ("warmup", None, 400, "css", (8.0, 14.0)),
        (
            "repeat",
            {"level": "reps"},
            [
                ("work", None, 100, "css", (-4.0, -1.0)),
                ("recovery", None, 50, "css", (8.0, 14.0)),
            ],
        ),
        ("cooldown", None, 200, "css", (8.0, 14.0)),
    ]
    assert swim.levels == ({"reps": 6}, {"reps": 8}, {"reps": 10}, {"reps": 12})


def test_every_source_says_what_it_supports(pyramidal: LoadedMethodology) -> None:
    sources = pyramidal.methodology.sources
    titles = [source.title for source in sources]

    assert len(titles) == len(set(titles))
    assert all(source.supports for source in sources)
    # Every key template of the file is backed by name, but the swim's VO2 copy,
    # whose numbers have no published source (R9).
    for template_id in (
        "bike_threshold_intervals",
        "bike_vo2_intervals",
        "run_vo2_intervals",
        "run_tempo_intervals",
        "swim_css_100s",
    ):
        assert any(template_id in source.supports for source in sources), template_id
    # Six back the length of the build: Polarized's seven but Neal 2013, which backs
    # only Polarized's numbers.
    assert len([s for s in sources if "phases.build.weeks" in s.supports]) == 6
