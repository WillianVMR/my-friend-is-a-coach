"""The numbers of a methodology's coach notes (step C2 of the coach).

Every file and note here is made up. What `get_methodology` returns for `document()`,
worked out by hand: the zones' shares 0.7, 0.6, 0.8, 0.2, 0.1, 0.3, 0.1, 0.05 and 0.2,
the base phase's 0.75 and 0.15, and the long ride's 0.4, each also as a percent; a short
week under 10,800 s (180 minutes, 3 hours) with a tolerance of 1,200 s (20 minutes); one
or two key sessions, two at most on the bike; version 1; the first source's year 2001
and none for the second; the rules' sentences, which write 36 and 4; the progression's
sentence, which writes 5% and 70%; and the lengths of its lists, 1, 2, 4 and 6. No 12 and
no 1999 among them.
"""

import dataclasses
from datetime import date
from pathlib import Path

import pytest

from app.chat.notes import NOT_IN_THE_FILE, check_notes, unsupported_in_notes
from app.methodology.errors import MethodologyError
from app.methodology.loader import LoadedMethodology, load_file, load_installed
from app.methodology.notes import CoachNotes
from tests.methodology.documents import FILE_NAME, document, write

RECORD = "<!-- Reviewed and accepted by the athlete on 2026-12-08. -->"


def with_notes(tmp_path: Path, body: str) -> LoadedMethodology:
    """The made-up file loaded with notes of one heading and `body`."""
    write(tmp_path, document())
    (tmp_path / "made_up.coach.md").write_text(f"{RECORD}\n\n## Made up\n\n{body}\n")
    return load_file(tmp_path / FILE_NAME)


def test_a_file_with_no_notes_has_no_number_to_check(tmp_path: Path) -> None:
    write(tmp_path, document())

    assert unsupported_in_notes(load_file(tmp_path / FILE_NAME)) == ()


def test_a_share_written_as_a_percent_holds_where_the_file_has_the_fraction(
    tmp_path: Path,
) -> None:
    # 0.7 and 0.05 are fractions of the file: 70% and 5%.
    loaded = with_notes(tmp_path, "Low aims at 70%, and high at least 5%. [file]")

    assert unsupported_in_notes(loaded) == ()


def test_seconds_written_as_minutes_or_hours_hold(tmp_path: Path) -> None:
    # 1,200 s is 20 minutes and 10,800 s is 3 hours.
    loaded = with_notes(tmp_path, "A week under 3 hours may miss by 20 minutes. [file]")

    assert unsupported_in_notes(loaded) == ()


def test_a_study_s_own_figure_the_file_does_not_hold_is_refused(tmp_path: Path) -> None:
    loaded = with_notes(tmp_path, "A trial of 12 subjects found 70% easy time best. [a-2001]")

    assert unsupported_in_notes(loaded) == ("12",)


def test_a_year_inside_a_citation_is_not_read_as_a_number(tmp_path: Path) -> None:
    # Every id the loader gives holds a year the tool's answer holds too, so the id here is
    # one the file does not give, set past the loader, to show the citation is taken out.
    loaded = with_notes(tmp_path, "Most of the week is easy. [file]")
    notes = CoachNotes(text="## Made up\n\nMost of it easy. [nobody-1999]", accepted_on=date.min)

    assert unsupported_in_notes(dataclasses.replace(loaded, notes=notes)) == ()


def test_a_year_in_the_prose_holds_only_where_the_tool_gives_it(tmp_path: Path) -> None:
    # 2001 is the first source's year, which the tool gives; 1999 is nowhere in it.
    loaded = with_notes(tmp_path, "Written in 2001, after a trial in 1999. [a-2001]")

    assert unsupported_in_notes(loaded) == ("1999",)


def test_the_numbers_are_given_as_written_in_their_order_each_once(tmp_path: Path) -> None:
    loaded = with_notes(
        tmp_path,
        "From 12 to 14.5 weeks, then 12 again, and 70% easy. [file]\n\n- In 1999. [b-nd]",
    )

    assert unsupported_in_notes(loaded) == ("12", "14.5", "1999")


def test_the_start_is_refused_naming_each_notes_file_and_its_numbers(tmp_path: Path) -> None:
    write(tmp_path, document())
    (tmp_path / "made_up.coach.md").write_text(
        f"{RECORD}\n\n## Made up\n\nOf 12 subjects, 9 improved. [a-2001]\n"
    )
    other = document()
    other.update(id="other", name="Other made-up method")
    write(tmp_path, other, "other.yaml")
    (tmp_path / "other.coach.md").write_text(f"{RECORD}\n\n## Made up\n\nIn 1999. [b-nd]\n")
    write(tmp_path, dict(other, id="third", name="Third made-up method"), "third.yaml")

    with pytest.raises(MethodologyError) as error:
        check_notes(load_installed(tmp_path))

    assert NOT_IN_THE_FILE == (
        "the coach notes state numbers that get_methodology does not give for the file"
    )
    assert error.value.lines == (
        f"made_up.coach.md: {NOT_IN_THE_FILE}: 12, 9",
        f"other.coach.md: {NOT_IN_THE_FILE}: 1999",
    )


def test_notes_whose_numbers_hold_pass_the_start(tmp_path: Path) -> None:
    loaded = with_notes(tmp_path, "Low aims at 70%. [file]")

    check_notes({"made_up": loaded})
