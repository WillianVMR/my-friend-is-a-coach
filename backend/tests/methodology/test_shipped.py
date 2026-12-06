"""The methodology files that ship with the application (spec 9.3).

The files are data: these tests check what the code promises of them, not
each of their numbers.
"""

import hashlib

import pytest

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.primitives import KeyBikePowerSessionsOnTrainer, Taper
from app.methodology.schema import FtpTarget, LthrTarget, Repeat, Step


@pytest.fixture(scope="module")
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "polarized_80_20.yaml")


def plain_steps(steps: tuple[Step | Repeat, ...]) -> list[Step]:
    found: list[Step] = []
    for step in steps:
        found.extend(step.steps if isinstance(step, Repeat) else (step,))
    return found


# The SHA-256 of `polarized_80_20.yaml` as it stood on main before step 6 of
# stage 3, which widened the schema for runs and swims and left the file
# alone. A later step that changes the file on purpose changes this constant.
POLARIZED_SHA256 = "6a0f07b43934cb7bdf4263de4a05c2c83c0ecef0ce0b57a088bed4710bc5bbcb"


def test_the_polarized_file_is_unchanged_by_the_wider_schema(
    polarized: LoadedMethodology,
) -> None:
    path = INSTALLED_DIR / "polarized_80_20.yaml"

    assert hashlib.sha256(path.read_bytes()).hexdigest() == POLARIZED_SHA256
    assert polarized.sha256 == POLARIZED_SHA256


def test_the_polarized_file_loads_bike_only(polarized: LoadedMethodology) -> None:
    methodology = polarized.methodology

    assert methodology.id == "polarized_80_20"
    assert methodology.sports == ("bike",)
    assert methodology.sources


def test_its_key_sessions_are_ridden_on_the_trainer_by_power(
    polarized: LoadedMethodology,
) -> None:
    methodology = polarized.methodology
    templates = methodology.key_sessions.templates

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
        if template.environment == "outdoor"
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
    # peak; the taper its two volume factors.
    assert polarized.methodology.version == 2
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
