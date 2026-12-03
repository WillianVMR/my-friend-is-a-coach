"""Reading a methodology file's YAML, strictly (spec 9.1). Every file is made up."""

import pytest

from app.methodology.errors import MethodologyError, Problem
from app.methodology.loader import read_yaml


def test_plain_yaml_reads_as_plain_data() -> None:
    data = b"id: made_up\nsports: [bike]\nzones: {low: {target: 0.8}}\n"

    assert read_yaml(data, "made_up.yaml") == {
        "id": "made_up",
        "sports": ["bike"],
        "zones": {"low": {"target": 0.8}},
    }


def test_a_duplicate_key_is_refused_with_its_name_and_line() -> None:
    data = b"id: made_up\nname: One\nname: Two\n"

    with pytest.raises(MethodologyError) as refused:
        read_yaml(data, "made_up.yaml")

    assert str(refused.value) == "made_up.yaml: line 3: the key name appears twice"


def test_a_duplicate_key_in_a_nested_mapping_is_refused() -> None:
    data = b"zones:\n  low: {target: 0.8, target: 0.7}\n"

    with pytest.raises(MethodologyError) as refused:
        read_yaml(data, "made_up.yaml")

    assert str(refused.value) == "made_up.yaml: line 2: the key target appears twice"


def test_a_python_tag_is_refused() -> None:
    data = b"id: !!python/object/apply:os.getcwd []\n"

    with pytest.raises(MethodologyError) as refused:
        read_yaml(data, "made_up.yaml")

    assert str(refused.value) == "made_up.yaml: line 1: a tag is not allowed in a methodology file"


def test_a_plain_tag_is_refused_too() -> None:
    data = b"name: !!str 15\n"

    with pytest.raises(MethodologyError) as refused:
        read_yaml(data, "made_up.yaml")

    assert str(refused.value) == "made_up.yaml: line 1: a tag is not allowed in a methodology file"


def test_broken_yaml_is_refused_with_its_line_and_nothing_of_the_text() -> None:
    data = b"id: made_up\nname: [unclosed\nsecret: words\n"

    with pytest.raises(MethodologyError) as refused:
        read_yaml(data, "made_up.yaml")

    message = str(refused.value)
    assert message.startswith("made_up.yaml: line ")
    assert "unclosed" not in message
    assert "secret" not in message
    assert "words" not in message


@pytest.mark.parametrize("data", [b"", b"- a\n- b\n", b"just text\n", b"15\n"])
def test_a_file_that_is_not_a_mapping_is_refused(data: bytes) -> None:
    with pytest.raises(MethodologyError) as refused:
        read_yaml(data, "made_up.yaml")

    assert str(refused.value) == "made_up.yaml: the file is not a mapping of fields"


def test_an_error_lists_every_problem_one_per_line_each_with_its_file() -> None:
    error = MethodologyError.of(
        "made_up.yaml",
        [Problem("name", "is required"), Problem("", "something at the top")],
    )

    assert str(error) == "made_up.yaml: name: is required\nmade_up.yaml: something at the top"
    assert error.lines == ("made_up.yaml: name: is required", "made_up.yaml: something at the top")


NO_REFERENCES = "anchors, aliases and the merge key << are not allowed in a methodology file"


@pytest.mark.parametrize(
    ("data", "line"),
    [
        pytest.param(b"id: made_up\nname: &n Made-up\n", 2, id="an anchor alone"),
        pytest.param(b"name: &n Made-up\nsummary: *n\n", 1, id="an alias of a scalar"),
        pytest.param(
            b"zones:\n  low: &z {target: 0.8}\n  high: *z\n", 2, id="an alias of a mapping"
        ),
        pytest.param(
            b"id: made_up\nshort_week:\n  <<: {under: 3h}\n  tolerance: 20m\n",
            3,
            id="a merge that only supplies a key",
        ),
        pytest.param(
            b"short_week:\n  <<: {under: 9h, tolerance: 1m}\n  under: 3h\n  tolerance: 20m\n",
            2,
            id="a merge followed by the same key written plainly",
        ),
    ],
)
def test_anchors_aliases_and_merges_are_refused_with_their_line(data: bytes, line: int) -> None:
    with pytest.raises(MethodologyError) as refused:
        read_yaml(data, "made_up.yaml")

    assert str(refused.value) == f"made_up.yaml: line {line}: {NO_REFERENCES}"
