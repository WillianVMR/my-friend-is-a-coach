"""The coach notes that ship beside the methodology files (step C2 of the coach).

None ships yet: the first, Polarized's, is committed once the athlete accepts it. These
tests see every `.coach.md` of the installed directory as soon as one is there.
"""

from pathlib import Path

from app.chat.notes import unsupported_in_notes
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.notes import SUFFIX, methodology_of_notes
from tests.methodology.documents import FILE_NAME, document, write


def with_notes(directory: Path) -> list[LoadedMethodology]:
    """Each methodology file of a directory that has notes beside it, loaded."""
    return [
        load_file(directory / str(methodology_of_notes(path.name)))
        for path in sorted(directory.glob(f"*{SUFFIX}"))
    ]


def test_every_shipped_notes_file_loads_and_states_only_numbers_the_tool_gives() -> None:
    for loaded in with_notes(INSTALLED_DIR):
        assert loaded.notes is not None, loaded.file_name
        assert unsupported_in_notes(loaded) == (), loaded.file_name


def test_the_check_of_the_shipped_notes_sees_a_notes_file_when_one_is_there(
    tmp_path: Path,
) -> None:
    write(tmp_path, document())
    write(tmp_path, dict(document(), id="other"), "other.yaml")
    (tmp_path / "made_up.coach.md").write_text(
        "<!-- Reviewed and accepted by the athlete on 2026-12-08. -->\n\n"
        "## Made up\n\nMost of the week is easy. [file]\n"
    )

    assert [one.file_name for one in with_notes(tmp_path)] == [FILE_NAME]
