"""What a methodology's description says of what the file is meant for, of a key template's
distance and of a key template marked as its sport's long session (long distance, stage 3,
piece 6): `read_methodology` and `read_methodologies`' summaries, which `GET
/methodologies/{id}` and `GET /methodologies` answer.

Read from the shipped files, the Long distance file among them, and from a made-up copy of
the Polarized file with what it is meant for laid on. Pure: no database.
"""

import pytest

from app.api.methodologies import _summary, read_methodology
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import MeantFor, PhaseName
from tests.strategies import Shown, shown_polarized

LONG_DISTANCE = load_file(INSTALLED_DIR / "long_distance.yaml")
OTHERS = ("polarized_80_20.yaml", "pyramidal.yaml", "norwegian.yaml")
SENTENCE = "Meant for a half or a full distance triathlon."


def test_the_long_distance_file_says_what_it_is_meant_for_in_its_summary_and_its_detail() -> None:
    detail = read_methodology(LONG_DISTANCE)
    summary = _summary(LONG_DISTANCE.methodology)

    for said in (detail.meant_for, summary.meant_for):
        assert said is not None
        assert said.model_dump() == {
            "discipline": "triathlon",
            "formats": ["half", "full"],
            "sentence": SENTENCE,
        }


def test_the_formats_are_answered_in_the_order_sprint_olympic_half_full() -> None:
    polarized = shown_polarized()
    laid = Shown(
        methodology=polarized.methodology.model_copy(
            update={
                "meant_for": MeantFor(discipline="triathlon", formats=("full", "sprint", "half"))
            }
        ),
        sha256=polarized.sha256,
        file_name=polarized.file_name,
        phases=polarized.phases,
    )

    said = read_methodology(laid).meant_for

    assert said is not None
    assert said.formats == ["sprint", "half", "full"]
    assert said.sentence == "Meant for a sprint, a half or a full distance triathlon."


def test_a_file_of_a_discipline_and_no_format_answers_no_formats() -> None:
    polarized = shown_polarized()
    laid = Shown(
        methodology=polarized.methodology.model_copy(
            update={"meant_for": MeantFor(discipline="cycling")}
        ),
        sha256=polarized.sha256,
        file_name=polarized.file_name,
        phases=polarized.phases,
    )

    said = read_methodology(laid).meant_for

    assert said is not None
    assert said.model_dump() == {
        "discipline": "cycling",
        "formats": None,
        "sentence": "Meant for a cycling event.",
    }


def test_the_long_distance_files_base_templates_are_of_every_distance_and_none_is_long() -> None:
    detail = read_methodology(LONG_DISTANCE)

    assert detail.templates
    assert all(one.distance is None and one.long is False for one in detail.templates)


def _phase_keys(loaded: LoadedMethodology, name: PhaseName) -> list[tuple[str, str | None, bool]]:
    return [
        (one.id, one.distance, one.long is True)
        for one in loaded.phase(name).key_sessions.templates
    ]


def test_a_phase_with_its_own_key_templates_lists_them_in_the_files_order() -> None:
    detail = read_methodology(LONG_DISTANCE)
    phases = {one.name: one for one in detail.phases}

    assert [one.name for one in detail.phases] == ["base", "build", "peak", "taper"]
    assert phases["base"].key_templates is None
    assert phases["build"].key_templates is None
    names: tuple[PhaseName, ...] = ("peak", "taper")
    for name in names:
        listed = phases[name].key_templates
        assert listed is not None
        assert [(one.id, one.distance, one.long) for one in listed] == _phase_keys(
            LONG_DISTANCE, name
        )
        assert all(one.kind == "key" for one in listed)


def test_the_long_key_templates_are_the_four_durability_sessions_of_the_peak() -> None:
    detail = read_methodology(LONG_DISTANCE)
    peak = next(one for one in detail.phases if one.name == "peak")
    taper = next(one for one in detail.phases if one.name == "taper")

    assert peak.key_templates is not None
    assert taper.key_templates is not None
    assert [(one.id, one.distance) for one in peak.key_templates if one.long] == [
        ("bike_half_durability", "half"),
        ("run_half_durability", "half"),
        ("bike_full_durability", "full"),
        ("run_full_durability", "full"),
    ]
    assert not any(one.long for one in taper.key_templates)
    assert {one.distance for one in peak.key_templates} == {None, "half", "full"}


@pytest.mark.parametrize("file_name", OTHERS)
def test_the_other_shipped_files_say_nothing_new(file_name: str) -> None:
    loaded = load_file(INSTALLED_DIR / file_name)
    detail = read_methodology(loaded)

    assert detail.meant_for is None
    assert _summary(loaded.methodology).meant_for is None
    assert all(one.distance is None and one.long is False for one in detail.templates)
    assert all(one.key_templates is None for one in detail.phases)
