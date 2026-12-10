"""The coach notes that ship beside the methodology files (step C2 of the coach).

Four ship, one beside each file: Polarized's, accepted by the athlete on 2026-12-08,
Norwegian's and Pyramidal's, each accepted on 2026-12-09, and Long distance's, accepted
on 2026-12-10. The first test sees every
`.coach.md` of the installed directory, so notes added later are checked as soon as
they are there.
"""

from datetime import date
from pathlib import Path

from app.chat.notes import check_notes, unsupported_in_notes
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file, load_installed
from app.methodology.notes import MOST_WORDS, SUFFIX, methodology_of_notes, notes_path
from tests.methodology.documents import FILE_NAME, document, write

RECORD = "<!-- Reviewed and accepted by the athlete on 2026-12-08. -->"
NORWEGIAN_RECORD = "<!-- Reviewed and accepted by the athlete on 2026-12-09. -->"
PYRAMIDAL_RECORD = "<!-- Reviewed and accepted by the athlete on 2026-12-09. -->"
LONG_DISTANCE_RECORD = "<!-- Reviewed and accepted by the athlete on 2026-12-10. -->"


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


def test_polarized_norwegian_pyramidal_and_long_distance_each_ship_notes() -> None:
    assert sorted(path.name for path in INSTALLED_DIR.glob(f"*{SUFFIX}")) == [
        "long_distance.coach.md",
        "norwegian.coach.md",
        "polarized_80_20.coach.md",
        "pyramidal.coach.md",
    ]


def test_the_polarized_notes_were_accepted_on_2026_12_08_and_stay_under_the_ceiling() -> None:
    path = notes_path(INSTALLED_DIR / "polarized_80_20.yaml")
    whole = path.read_text(encoding="utf-8")
    notes = load_file(INSTALLED_DIR / "polarized_80_20.yaml").notes

    assert whole.splitlines()[0] == RECORD
    assert notes is not None
    assert notes.accepted_on == date(2026, 12, 8)
    # The record is neither sent nor counted: the text starts at the first heading.
    assert notes.text.startswith("## ")
    assert RECORD not in notes.text
    assert 0 < len(notes.text.split()) <= MOST_WORDS


def test_the_norwegian_notes_were_accepted_on_2026_12_09_and_stay_under_the_ceiling() -> None:
    path = notes_path(INSTALLED_DIR / "norwegian.yaml")
    whole = path.read_text(encoding="utf-8")
    notes = load_file(INSTALLED_DIR / "norwegian.yaml").notes

    assert whole.splitlines()[0] == NORWEGIAN_RECORD
    assert notes is not None
    assert notes.accepted_on == date(2026, 12, 9)
    # The record is neither sent nor counted: the text starts at the first heading.
    assert notes.text.startswith("## ")
    assert NORWEGIAN_RECORD not in notes.text
    assert 0 < len(notes.text.split()) <= MOST_WORDS


def test_the_pyramidal_notes_were_accepted_on_2026_12_09_and_stay_under_the_ceiling() -> None:
    path = notes_path(INSTALLED_DIR / "pyramidal.yaml")
    whole = path.read_text(encoding="utf-8")
    notes = load_file(INSTALLED_DIR / "pyramidal.yaml").notes

    assert whole.splitlines()[0] == PYRAMIDAL_RECORD
    assert notes is not None
    assert notes.accepted_on == date(2026, 12, 9)
    # The record is neither sent nor counted: the text starts at the first heading.
    assert notes.text.startswith("## ")
    assert PYRAMIDAL_RECORD not in notes.text
    assert 0 < len(notes.text.split()) <= MOST_WORDS


def test_the_long_distance_notes_were_accepted_on_2026_12_10_and_stay_under_the_ceiling() -> None:
    path = notes_path(INSTALLED_DIR / "long_distance.yaml")
    whole = path.read_text(encoding="utf-8")
    notes = load_file(INSTALLED_DIR / "long_distance.yaml").notes

    assert whole.splitlines()[0] == LONG_DISTANCE_RECORD
    assert notes is not None
    assert notes.accepted_on == date(2026, 12, 10)
    # The record is neither sent nor counted: the text starts at the first heading.
    assert notes.text.startswith("## ")
    assert LONG_DISTANCE_RECORD not in notes.text
    assert 0 < len(notes.text.split()) <= MOST_WORDS


def test_the_installed_methodologies_load_with_the_notes_and_pass_the_check_of_numbers() -> None:
    installed = load_installed(INSTALLED_DIR)

    assert installed["long_distance"].notes is not None
    assert installed["norwegian"].notes is not None
    assert installed["polarized_80_20"].notes is not None
    assert installed["pyramidal"].notes is not None
    check_notes(installed)
