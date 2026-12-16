"""What the coach's `get_methodology` says of what the file is meant for, of a key template's
distance and of a key template marked as its sport's long session (long distance, stage 3,
piece 6), read from the methodology page's own description (`read_methodology`).

Read from the shipped files, the Long distance file among them. Pure: no database.
"""

import pytest

from app.api.methodologies import read_methodology
from app.chat.tools.methodology import methodology_result
from app.methodology.loader import INSTALLED_DIR, load_file

LONG_DISTANCE = load_file(INSTALLED_DIR / "long_distance.yaml")
OTHERS = ("polarized_80_20.yaml", "pyramidal.yaml", "norwegian.yaml")
SENTENCE = "Meant for a half or a full distance triathlon."


def test_the_coach_reads_what_the_file_is_meant_for_and_each_key_templates_distance_and_mark() -> (
    None
):
    result = methodology_result(LONG_DISTANCE)
    detail = read_methodology(LONG_DISTANCE)

    assert result.meant_for is not None
    assert result.meant_for.model_dump() == {
        "discipline": "triathlon",
        "formats": ["half", "full"],
        "sentence": SENTENCE,
    }
    assert [(one.name, one.distance, one.long) for one in result.templates] == [
        (one.name, one.distance, one.long) for one in detail.templates
    ]
    for phase, page in zip(result.phases, detail.phases, strict=True):
        if page.key_templates is None:
            assert phase.key_templates is None
            continue
        assert phase.key_templates is not None
        assert [(one.name, one.kind, one.distance, one.long) for one in phase.key_templates] == [
            (one.name, one.kind, one.distance, one.long) for one in page.key_templates
        ]


def test_the_coach_is_sent_each_template_by_its_id_and_name() -> None:
    # Named, and since step 9 of stage 4 given its id too, which `propose_changes`'s
    # add_session and replace_session name a template by.
    result = methodology_result(LONG_DISTANCE).model_dump()

    for phase in result["phases"]:
        for one in phase["key_templates"] or []:
            assert set(one) == {
                "id",
                "name",
                "description",
                "kind",
                "sport",
                "environment",
                "category",
                "distance",
                "long",
                # Its steps from the file (step C4 of the coach).
                "steps",
                "level_count",
                "first_level",
                "last_level",
                "fill",
            }


@pytest.mark.parametrize("file_name", OTHERS)
def test_the_coach_is_told_nothing_new_of_the_other_shipped_files(file_name: str) -> None:
    result = methodology_result(load_file(INSTALLED_DIR / file_name))

    assert result.meant_for is None
    assert all(one.distance is None and not one.long for one in result.templates)
    assert all(one.key_templates is None for one in result.phases)
