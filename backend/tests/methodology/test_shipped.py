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


# The id of each source of every shipped file, in the file's order, worked out by hand
# from the rule of `app.methodology.citation` and the file's authors and years. A file
# shipped later adds its list here.
SOURCE_IDS = {
    "polarized_80_20.yaml": [
        "seiler-2010",  # Seiler S, 2010
        "sylta-2014",  # Sylta Ø, Tønnessen E, Seiler S, 2014
        "tonnessen-2014",  # Tønnessen E, Sylta Ø, ..., 2014
        "neal-2013",  # Neal CM, Hunter AM, ..., 2013
        "seiler-2006",  # Seiler S, Kjerland GØ, 2006
        "stoggl-2015",  # Stöggl TL, Sperlich B, 2015
        "seiler-2013",  # Seiler S, Jøranson K, ..., 2013
        "stoggl-2014",  # Stöggl T, Sperlich B, 2014
        "helgerud-2007",  # Helgerud J et al., 2007
        "ronnestad-2020",  # Rønnestad BR, Hansen J, ..., 2020
        "ronnestad-2021",  # Rønnestad BR, Øfsteng SJ, ..., 2021
        "seiler-2005",  # Seiler S, Hetlelid KJ, 2005
        "ronnestad-2014a",  # Rønnestad, Hansen, Ellefsen, 2014
        "ronnestad-2014b",  # Rønnestad et al., 2014
        "lindsay-1996",  # Lindsay et al., 1996
        "hickson-1981",  # Hickson, Hagberg, Ehsani, Holloszy, 1981
        "coggan-nd",  # Coggan A, no year
        "friel-2012a",  # Friel J, 2012, Recovery week design
        "trainerroad-nd",  # TrainerRoad, no year
        "friel-nd",  # Friel J, no year
        "stanley-2013",  # Stanley J, Peake JM, Buchheit M, 2013
        "bosquet-2007",  # Bosquet L, Montpetit J, ..., 2007
        "mujika-2003",  # Mujika I, Padilla S, 2003
        "wang-2023",  # Wang Z, Wang YT, Gao W, Zhong Y, 2023
        "friel-2012b",  # Friel J, 2012, Joe Friel's Quick Guide to Setting Zones
        "wakayoshi-1992",  # Wakayoshi K, Ikuta K, ..., 1992
    ],
    "pyramidal.yaml": [
        "filipas-2022",  # Filipas L, Bonato M, Gallo G, Codella R, 2022
        "stoggl-2014",  # Stöggl T, Sperlich B, 2014
        "talsnes-2024",  # Talsnes RK, Torvik PØ, ..., 2024
        "friel-2012a",  # Friel J, 2012, Joe Friel's Quick Guide to Setting Zones
        "coggan-nd",  # Coggan A, no year
        "mosley-2015",  # Mosley P, 2015
        "oliveira-2024",  # Oliveira PS et al., 2024
        "sperlich-2023",  # Sperlich B, Matzka M, Holmberg H-C, 2023
        "sellesperez-2019",  # Selles-Perez S, Fernández-Sáez J, Cejuela R, 2019
        "freeman-2016",  # Freeman A, 2016
        "botyarov-2021",  # Botyarov M, 2021
        "estevelanao-2007",  # Esteve-Lanao J, Foster C, Seiler S, Lucía A, 2007
        "sylta-2014",  # Sylta Ø, Tønnessen E, Seiler S, 2014
        "tonnessen-2014",  # Tønnessen E, Sylta Ø, ..., 2014
        "stoggl-2015",  # Stöggl TL, Sperlich B, 2015
        "seiler-2013",  # Seiler S, Jøranson K, ..., 2013
        "helgerud-2007",  # Helgerud J et al., 2007
        "ronnestad-2020",  # Rønnestad BR, Hansen J, ..., 2020
        "ronnestad-2021",  # Rønnestad BR, Øfsteng SJ, ..., 2021
        "ronnestad-2014a",  # Rønnestad, Hansen, Ellefsen, 2014
        "ronnestad-2014b",  # Rønnestad et al., 2014
        "lindsay-1996",  # Lindsay et al., 1996
        "hickson-1981",  # Hickson, Hagberg, Ehsani, Holloszy, 1981
        "friel-2012b",  # Friel J, 2012, Recovery week design
        "trainerroad-nd",  # TrainerRoad, no year
        "friel-nd",  # Friel J, no year
        "stanley-2013",  # Stanley J, Peake JM, Buchheit M, 2013
        "bosquet-2007",  # Bosquet L, Montpetit J, ..., 2007
        "mujika-2003",  # Mujika I, Padilla S, 2003
        "wang-2023",  # Wang Z, Wang YT, Gao W, Zhong Y, 2023
        "wakayoshi-1992",  # Wakayoshi K, Ikuta K, ..., 1992
    ],
    "norwegian.yaml": [
        "tonnessen-2024",  # Tønnessen E, Sandbakk Ø, ..., 2024
        "sandbakk-2025",  # Sandbakk Ø, Tønnessen E, ..., 2025, added on 2026-12-09
        "casado-2023",  # Casado A, Foster C, Bakken M, Tjelta LI, 2023
        "haugen-2022",  # Haugen T, Sandbakk Ø, Seiler S, Tønnessen E, 2022
        "talsnes-2024",  # Talsnes RK, Torvik PØ, ..., 2024
        "tjelta-2013",  # Tjelta LI, 2013
        "ronnestad-2025",  # Rønnestad BR, Odden IU, ..., 2025
        "nikitakis-2019",  # Nikitakis IS, Paradisis GP, ..., 2019
        "bakken-2026",  # Bakken M, 2026
        "stanley-2013",  # Stanley J, Peake JM, Buchheit M, 2013
        "inglis-2020",  # Inglis EC, Iannetta D, ..., 2020
        "jeffries-2021",  # Jeffries O, Simmons R, ..., 2021
        "gavin-2012",  # Gavin TP, Van Meter JB, ..., 2012
        "toubekis-2013",  # Toubekis AG, Tokmakidis SP, 2013
        "toubekis-2011",  # Toubekis AG, Vasilaki A, ..., 2011
        "dekerle-2005",  # Dekerle J, Pelayo P, ..., 2005
        "stoggl-2014",  # Stöggl T, Sperlich B, 2014
        "friel-2012a",  # Friel J, 2012, Joe Friel's Quick Guide to Setting Zones
        "coggan-nd",  # Coggan A, no year
        "mosley-2015",  # Mosley P, 2015
        "sylta-2014",  # Sylta Ø, Tønnessen E, Seiler S, 2014
        "seiler-2013",  # Seiler S, Jøranson K, ..., 2013
        "helgerud-2007",  # Helgerud J et al., 2007
        "ronnestad-2020",  # Rønnestad BR, Hansen J, ..., 2020
        "ronnestad-2021",  # Rønnestad BR, Øfsteng SJ, ..., 2021
        "ronnestad-2014a",  # Rønnestad, Hansen, Ellefsen, 2014
        "ronnestad-2014b",  # Rønnestad et al., 2014
        "lindsay-1996",  # Lindsay et al., 1996
        "hickson-1981",  # Hickson, Hagberg, Ehsani, Holloszy, 1981
        "friel-2012b",  # Friel J, 2012, Recovery week design
        "trainerroad-nd",  # TrainerRoad, no year
        "friel-nd",  # Friel J, no year
        "bosquet-2007",  # Bosquet L, Montpetit J, ..., 2007
        "mujika-2003",  # Mujika I, Padilla S, 2003
        "wang-2023",  # Wang Z, Wang YT, Gao W, Zhong Y, 2023
        "wakayoshi-1992",  # Wakayoshi K, Ikuta K, ..., 1992
    ],
    "long_distance.yaml": [
        "filipas-2022",  # Filipas L, Bonato M, Gallo G, Codella R, 2022
        "stoggl-2014",  # Stöggl T, Sperlich B, 2014
        "talsnes-2024",  # Talsnes RK, Torvik PØ, ..., 2024
        "friel-2012a",  # Friel J, 2012, Joe Friel's Quick Guide to Setting Zones
        "coggan-nd",  # Coggan A, no year
        "mosley-2015",  # Mosley P, 2015
        "oliveira-2024",  # Oliveira PS et al., 2024
        "sperlich-2023",  # Sperlich B, Matzka M, Holmberg H-C, 2023
        "sellesperez-2019a",  # Selles-Perez S, Fernández-Sáez J, Cejuela R, 2019 (J Sports Sci Med)
        "freeman-2016",  # Freeman A, 2016
        "botyarov-2021",  # Botyarov M, 2021
        "estevelanao-2007",  # Esteve-Lanao J, Foster C, Seiler S, Lucía A, 2007
        "sylta-2014",  # Sylta Ø, Tønnessen E, Seiler S, 2014
        "tonnessen-2014",  # Tønnessen E, Sylta Ø, ..., 2014
        "stoggl-2015",  # Stöggl TL, Sperlich B, 2015
        "seiler-2013",  # Seiler S, Jøranson K, ..., 2013
        "helgerud-2007",  # Helgerud J et al., 2007
        "ronnestad-2020",  # Rønnestad BR, Hansen J, ..., 2020
        "ronnestad-2021",  # Rønnestad BR, Øfsteng SJ, ..., 2021
        "friel-2012b",  # Friel J, 2012, Recovery week design
        "trainerroad-nd",  # TrainerRoad, no year
        "friel-nd",  # Friel J, no year
        "stanley-2013",  # Stanley J, Peake JM, Buchheit M, 2013
        "bosquet-2007",  # Bosquet L, Montpetit J, ..., 2007
        "mujika-2003",  # Mujika I, Padilla S, 2003
        "wang-2023",  # Wang Z, Wang YT, Gao W, Zhong Y, 2023
        "wakayoshi-1992",  # Wakayoshi K, Ikuta K, ..., 1992
        "estevelanao-2017",  # Esteve-Lanao J, Moreno-Pérez D, ..., 2017
        "knechtle-2011",  # Knechtle B, Wirth A, Rüst CA, Rosemann T, 2011
        "munoz-2014",  # Muñoz I, Cejuela R, ..., 2014
        "neal-2011",  # Neal CM, Hunter AM, Galloway SDR, 2011
        "laursen-2005",  # Laursen PB, Knez WL, ..., 2005
        "mosley-2016",  # Mosley P, 2016
        "mosley-2019",  # Mosley P, 2019
        "friel-2019",  # Friel J, 2019, An Introduction to TrainingPeaks Metrics
        "gray-2016",  # Gray N, 2016
        "odell-2014",  # Odell N, 2014
        "fitzgerald-2019",  # Fitzgerald M, 2019
        "fitzgerald-2009",  # Fitzgerald M, 2009
        "fitzgerald-2013",  # Fitzgerald M, 2013
        "newsome-2024",  # Newsome P (Swim Smooth), 2024
        "newsome-2017",  # Newsome P (Swim Smooth), 2017
        "sellesperez-2019b",  # Sellés-Pérez S, Fernández-Sáez J, ..., 2019 (J Hum Kinet)
        "barrero-2014",  # Barrero A, Chaverri D, ..., 2014
        "fujito-2025",  # Fujito Y et al., 2025
        "mujika-2011",  # Mujika I, 2011
    ],
}


@pytest.mark.parametrize(
    "file_name", sorted(path.name for path in INSTALLED_DIR.glob("*.yaml")), ids=str
)
def test_the_sources_of_every_shipped_file_have_the_ids_pinned(file_name: str) -> None:
    loaded = load_file(INSTALLED_DIR / file_name)

    assert file_name in SOURCE_IDS, (
        f"{file_name} has no pinned source ids: add its list to SOURCE_IDS, worked out by hand"
    )
    assert [one.id for one in loaded.sources] == SOURCE_IDS[file_name]


def test_every_file_with_pinned_source_ids_is_shipped() -> None:
    assert {path.name for path in INSTALLED_DIR.glob("*.yaml")} >= set(SOURCE_IDS)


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
