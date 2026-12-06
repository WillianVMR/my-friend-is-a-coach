"""The methodology files that ship with the application (spec 9.3).

The files are data: these tests check what the code promises of them, not
each of their numbers.
"""

import hashlib

import pytest

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.primitives import KeyBikePowerSessionsOnTrainer, Taper
from app.methodology.schema import (
    CssTarget,
    FtpTarget,
    LthrTarget,
    Repeat,
    Step,
    ThresholdPaceTarget,
)
from app.planner.zones import zone_of


@pytest.fixture(scope="module")
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "polarized_80_20.yaml")


def plain_steps(steps: tuple[Step | Repeat, ...]) -> list[Step]:
    found: list[Step] = []
    for step in steps:
        found.extend(step.steps if isinstance(step, Repeat) else (step,))
    return found


# The SHA-256 of `polarized_80_20.yaml`. Step 6 of stage 3 widened the schema
# for runs and swims and left the file alone; step 7 of stage 3 changed it on
# purpose, adding its run and swim templates (version 3), and this constant with
# it. The record of the athlete's review of those templates, in the file's
# header on 2026-12-06, changed it once more, and no number with it. A later
# step that changes the file on purpose changes this constant.
POLARIZED_SHA256 = "fd158f3e3f148e3ede8190c33c1d03ed703b63a6d4becb048caf96c4098ba161"


def test_the_polarized_file_is_the_one_pinned(
    polarized: LoadedMethodology,
) -> None:
    path = INSTALLED_DIR / "polarized_80_20.yaml"

    assert hashlib.sha256(path.read_bytes()).hexdigest() == POLARIZED_SHA256
    assert polarized.sha256 == POLARIZED_SHA256


def test_the_polarized_file_loads_with_its_three_sports(polarized: LoadedMethodology) -> None:
    methodology = polarized.methodology

    assert methodology.id == "polarized_80_20"
    assert methodology.sports == ("bike", "run", "swim")
    assert methodology.sources
    assert methodology.key_sessions.per_sport_max == {"bike": 2, "run": 1, "swim": 1}
    # A long run; no long swim.
    assert {
        sport: long.max_share_of_week
        for sport, long in methodology.fill_sessions.long_session.items()
    } == {"bike": 0.40, "run": 0.30}


def test_its_key_sessions_are_ridden_on_the_trainer_by_power(
    polarized: LoadedMethodology,
) -> None:
    methodology = polarized.methodology
    templates = [t for t in methodology.key_sessions.templates if t.sport == "bike"]

    assert methodology.constraint(KeyBikePowerSessionsOnTrainer) is not None
    assert len(templates) == 2
    for template in templates:
        assert template.environment == "trainer"
        assert template.levels is not None
        assert template.progression is not None
        assert all(isinstance(step.target, FtpTarget) for step in plain_steps(template.steps))


def test_its_outdoor_ride_is_by_heart_rate_with_the_power_it_stands_for(
    polarized: LoadedMethodology,
) -> None:
    outdoor = [
        template
        for template in polarized.methodology.fill_sessions.templates
        if template.sport == "bike" and template.environment == "outdoor"
    ]

    assert len(outdoor) == 1
    assert isinstance(outdoor[0].target, LthrTarget)
    assert outdoor[0].target.power_equivalent


def test_its_taper_cuts_the_volume_and_keeps_the_intensity(
    polarized: LoadedMethodology,
) -> None:
    weekly_load = polarized.phase("taper").progression.weekly_load

    assert isinstance(weekly_load, Taper)
    assert weekly_load.params.volume_factors == (0.65, 0.45)
    assert weekly_load.params.keep_intensity is True


def test_its_base_phase_holds_its_own_shares(polarized: LoadedMethodology) -> None:
    file_zones = polarized.methodology.intensity_distribution.zones
    base_zones = polarized.phase("base").intensity_distribution.zones

    assert (base_zones.low.target, base_zones.low.max) == (0.95, 0.98)
    assert (base_zones.high.target, base_zones.high.min) == (0.05, 0.02)
    # What the phase does not name, the file gives.
    assert base_zones.moderate == file_zones.moderate
    assert base_zones.low.min == file_zones.low.min
    assert base_zones.high.max == file_zones.high.max


def test_its_build_lasts_seven_weeks_and_it_has_no_peak(polarized: LoadedMethodology) -> None:
    # Added on 2026-12-03 (version 2): build 7 weeks; base what remains; no
    # peak; the taper its two volume factors. Version 3 (step 7 of stage 3)
    # added the run and the swim and left the phases alone.
    assert polarized.methodology.version == 3
    assert "peak" not in polarized.phases
    assert [polarized.weeks(name) for name in ("base", "build", "peak", "taper")] == [
        None,
        7,
        0,
        2,
    ]
    # Build writes nothing but its length: its blocks are the file's.
    assert polarized.phase("build") == polarized.methodology.model_copy(update={"phases": {}})


def test_its_sources_back_the_length_of_the_build(polarized: LoadedMethodology) -> None:
    backing = [
        source.title
        for source in polarized.methodology.sources
        if "phases.build.weeks" in source.supports
    ]

    assert len(backing) == 7
    assert len(set(backing)) == len(backing)


def test_its_runs_are_by_pace_and_its_swims_against_css(polarized: LoadedMethodology) -> None:
    methodology = polarized.methodology
    key = {t.id: t for t in methodology.key_sessions.templates}
    fill = {t.id: t for t in methodology.fill_sessions.templates}

    assert [(t.id, t.environment) for t in methodology.key_sessions.templates[2:]] == [
        ("run_short_intervals", "outdoor"),
        ("run_long_intervals", "outdoor"),
        ("swim_short_intervals", "pool"),
        ("swim_long_intervals", "pool"),
    ]
    assert [(t.id, t.environment) for t in methodology.fill_sessions.templates[2:]] == [
        ("run_endurance_outdoor", "outdoor"),
        ("run_endurance_treadmill", "treadmill"),
        ("swim_endurance_pool", "pool"),
        ("swim_endurance_open_water", "open_water"),
    ]
    for template in (key["run_short_intervals"], key["run_long_intervals"]):
        assert all(
            isinstance(step.target, ThresholdPaceTarget) for step in plain_steps(template.steps)
        )
        assert all(step.duration is not None for step in plain_steps(template.steps))
    for template in (key["swim_short_intervals"], key["swim_long_intervals"]):
        assert all(isinstance(step.target, CssTarget) for step in plain_steps(template.steps))
        # Every step of a swim key session is by distance: the rest between
        # repeats too, an easy swim with a target.
        assert all(step.distance_m is not None for step in plain_steps(template.steps))
    assert isinstance(fill["run_endurance_outdoor"].target, ThresholdPaceTarget)
    assert isinstance(fill["swim_endurance_pool"].target, CssTarget)


def test_its_easy_steps_are_low_and_its_work_high_by_the_zones_of_spec_8_1(
    polarized: LoadedMethodology,
) -> None:
    # Every warm-up, recovery, cool-down and fill comes out low, and every work
    # step high, by the middle of its range against its own anchor (spec 8.1):
    # so a key session's work is all its high time and the rest is low.
    methodology = polarized.methodology
    zoned: list[tuple[str, str, str]] = []
    for template in methodology.key_sessions.templates:
        for step in plain_steps(template.steps):
            zoned.append((template.id, step.type, zone_of(step.target.anchor, step.target.range)))
    for fill in methodology.fill_sessions.templates:
        target = fill.target
        zoned.append((fill.id, "fill", zone_of(target.anchor, target.range)))

    assert {kind for _, kind, _ in zoned} == {"warmup", "work", "recovery", "cooldown", "fill"}
    for template_id, kind, zone in zoned:
        expected = "high" if kind == "work" else "low"
        assert zone == expected, (template_id, kind, zone)
