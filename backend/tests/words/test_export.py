"""The mock's words are the server's catalogs (`python -m app.words.export`)."""

import json
import os
from pathlib import Path

import pytest

from app.words import export
from app.words.catalog import Catalogs
from app.words.wording import own_catalogs


def _mock_words() -> Path:
    if not export.MOCK_WORDS.parent.is_dir():
        # As in tests/api/test_examples.py: a container that mounts only the backend has
        # no frontend; CI has the whole repository, so there it is an error.
        if os.environ.get("CI"):
            pytest.fail(f"The frontend's mock is missing: {export.MOCK_WORDS.parent}")
        pytest.skip("the frontend sources are not here")
    return export.MOCK_WORDS


def test_the_mocks_words_are_what_the_command_would_write() -> None:
    written = _mock_words().read_bytes()

    assert written == export.exported(own_catalogs()).encode(), (
        "run `python -m app.words.export` from backend/"
    )


def test_no_entries_are_an_empty_list_and_a_newline() -> None:
    assert export.exported(Catalogs([])) == "[]\n"


def test_entries_are_written_in_order_with_their_letters_as_they_are(made_up: Catalogs) -> None:
    text = export.exported(made_up)

    assert text.startswith(
        '[\n  {\n    "en": "The blue teapot is full",\n'
        '    "pt": "O bule azul está cheio",\n'
        '    "es": "La tetera azul está llena"\n  },\n'
    )
    assert text.endswith("  }\n]\n")
    assert [one["en"] for one in json.loads(text)] == [one.en for one in made_up.entries]


def test_the_command_writes_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(export, "MOCK_WORDS", tmp_path / "words.json")

    export.main()

    assert (tmp_path / "words.json").read_text(encoding="utf-8") == export.exported(own_catalogs())
    assert "entries written" in capsys.readouterr().out
