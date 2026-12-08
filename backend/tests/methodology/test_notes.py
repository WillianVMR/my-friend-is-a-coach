"""The coach's notes for a methodology and their form (step C2 of the coach).

Every methodology file and every note here is made up. `document()`'s two sources are by
A. Nobody in 2001 and B. Nobody with no year, so their ids are `a-2001` and `b-nd`.
"""

from datetime import date
from pathlib import Path

import pytest

from app.methodology import notes as form
from app.methodology.errors import MethodologyError
from app.methodology.loader import (
    INSTALLED_DIR,
    NO_FILE_FOR_NOTES,
    load_file,
    load_installed,
)
from app.methodology.notes import (
    MOST_WORDS,
    CoachNotes,
    methodology_of_notes,
    notes_path,
    read_notes,
)
from tests.methodology.documents import FILE_NAME, document, write

NOTES_NAME = "made_up.coach.md"
IDS = ("a-2001", "b-nd")
RECORD = "<!-- Reviewed and accepted by the athlete on 2026-12-08. -->"
BODY = (
    "## What the method is\n"
    "\n"
    "Most of the week is easy, and a few sessions are hard. [a-2001]\n"
    "\n"
    "- The easy days carry the volume. [a-2001] [b-nd]\n"
    "- The hard days are few, as the file sets them. [file]\n"
)


def notes(body: str = BODY, record: str = RECORD) -> bytes:
    return f"{record}\n\n{body}".encode()


def problems(data: bytes) -> list[str]:
    with pytest.raises(MethodologyError) as error:
        read_notes(data, NOTES_NAME, IDS)
    return list(error.value.lines)


def at(line: int, reason: str) -> str:
    return f"{NOTES_NAME}: line {line}: {reason}"


# --- the form -----------------------------------------------------------------------------------


def test_notes_give_their_text_without_the_record_and_the_day_of_acceptance() -> None:
    read = read_notes(notes(BODY + "\n\n"), NOTES_NAME, IDS)

    assert read == CoachNotes(text=BODY.strip(), accepted_on=date(2026, 12, 8))


def test_the_text_keeps_its_bytes() -> None:
    once = read_notes(notes(), NOTES_NAME, IDS)
    again = read_notes(notes(), NOTES_NAME, IDS)

    assert once.text.encode() == again.text.encode() == BODY.strip().encode()


@pytest.mark.parametrize(
    "record",
    [
        "",
        "<!-- Reviewed by the athlete on 2026-12-08. -->",
        "<!-- Reviewed and accepted by the athlete on 2026-12-08 -->",
        " <!-- Reviewed and accepted by the athlete on 2026-12-08. -->",
        "<!-- Reviewed and accepted by the athlete on 8 December 2026. -->",
        "## What the method is",
    ],
)
def test_notes_without_the_record_of_the_acceptance_are_refused(record: str) -> None:
    assert at(1, form.NO_RECORD) in problems(notes(record=record))


@pytest.mark.parametrize("day", ["2026-02-30", "2026-13-01", "2026-00-10"])
def test_a_record_naming_a_day_that_does_not_exist_is_refused(day: str) -> None:
    record = f"<!-- Reviewed and accepted by the athlete on {day}. -->"

    assert problems(notes(record=record)) == [at(1, form.NOT_A_DAY)]


def test_no_other_html_comment_is_allowed() -> None:
    body = BODY + "\n<!-- A made-up comment. --> Then words. [file]\n"

    assert problems(notes(body)) == [at(10, form.NO_COMMENT)]


@pytest.mark.parametrize("body", ["", "\n\n  \n"])
def test_notes_that_say_nothing_after_the_record_are_refused(body: str) -> None:
    assert problems(notes(body)) == [f"{NOTES_NAME}: {form.SAY_NOTHING}"]


def test_the_first_line_that_is_not_blank_is_a_heading() -> None:
    body = "Most of the week is easy. [a-2001]\n\n## What the method is\n"

    assert problems(notes(body)) == [at(3, form.FIRST_A_HEADING)]


@pytest.mark.parametrize("heading", ["# What it is", "### What it is", "##What it is", "## "])
def test_a_heading_is_of_one_level(heading: str) -> None:
    body = BODY + f"\n{heading}\n"

    assert problems(notes(body)) == [at(10, form.HEADING_LEVEL)]


def test_a_paragraph_or_an_item_is_one_line() -> None:
    body = (
        "## What the method is\n"
        "\n"
        "Most of the week is easy, and\n"
        "a few sessions are hard. [a-2001]\n"
        "- The easy days carry\n"
        "  the volume. [b-nd]\n"
    )

    # The first line of each has no citation of its own; the continued item is indented.
    assert problems(notes(body)) == [
        at(5, form.NO_CITATION),
        at(7, form.NO_CITATION),
        at(8, form.INDENTED),
    ]


@pytest.mark.parametrize("item", ["* An item. [file]", "+ An item. [file]", "1. An item. [file]"])
def test_a_list_item_starts_with_a_hyphen(item: str) -> None:
    assert problems(notes(BODY + item + "\n")) == [at(9, form.LIST_ITEM)]


@pytest.mark.parametrize(
    "line",
    [
        "A statement with no citation.",
        "A statement with its citation inside [a-2001] and none at the end.",
        "A statement whose citation is followed by a period [a-2001].",
        "Two citations run together. [a-2001][b-nd]",
        "Two citations two spaces apart. [a-2001]  [b-nd]",
        "- An item with no citation.",
        "[a-2001]",
    ],
)
def test_every_paragraph_and_item_ends_with_a_citation(line: str) -> None:
    found = problems(notes(BODY + line + "\n"))

    assert at(9, form.NO_CITATION) in found


@pytest.mark.parametrize(
    "line",
    [
        "One citation. [a-2001]",
        "Two citations, one space apart. [a-2001] [b-nd]",
        "A citation inside [b-nd] and one at the end. [file]",
        "- An item citing the file. [file]",
    ],
)
def test_a_line_ending_in_citations_holds(line: str) -> None:
    assert read_notes(notes(BODY + line + "\n"), NOTES_NAME, IDS).text.endswith(line)


def test_a_heading_needs_no_citation() -> None:
    assert read_notes(notes(), NOTES_NAME, IDS).text.startswith("## What the method is")


def test_a_citation_of_an_id_the_file_does_not_give_is_refused_with_the_id_and_the_line() -> None:
    body = BODY + "Cited inside [c-1999] and at the end. [a-2001] [seiler-2010]\n"

    assert problems(notes(body)) == [
        at(9, form.unknown_source("c-1999")),
        at(9, form.unknown_source("seiler-2010")),
    ]
    assert form.unknown_source("c-1999") == (
        "[c-1999] is not the id of a source of the file, nor [file]"
    )


@pytest.mark.parametrize(
    "line",
    [
        "A [made-up link](https://example.org) here. [file]",
        "A footnote[^1] here. [file]",
        "A [Bracketed Aside] here. [file]",
        "A bracket ] alone. [file]",
    ],
)
def test_a_square_bracket_opens_nothing_but_a_citation(line: str) -> None:
    assert at(9, form.STRAY_BRACKET) in problems(notes(BODY + line + "\n"))


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("| Zone | Share |", form.NO_TABLE),
        ("A share in a table cell | here. [file]", form.NO_TABLE),
        ("A **bold** claim. [file]", form.NO_BOLD),
        ("A `code` word. [file]", form.NO_CODE),
    ],
)
def test_no_table_bold_or_code(line: str, reason: str) -> None:
    assert at(9, reason) in problems(notes(BODY + line + "\n"))


def test_notes_that_are_not_utf8_are_refused() -> None:
    assert problems(RECORD.encode() + b"\n\n## Caf\xe9\n") == [f"{NOTES_NAME}: {form.NOT_UTF8}"]


def test_the_notes_may_have_as_many_words_as_the_ceiling_and_no_more() -> None:
    # The heading's four words (its ## is one) and a paragraph that brings the text to the
    # ceiling: its words and its citation, which is one more. The record is not counted.
    heading = "## What it is"
    assert MOST_WORDS == 2500
    longest = f"{heading}\n\n{'word ' * (MOST_WORDS - 4 - 1)}[file]\n"
    one_more = f"{heading}\n\n{'word ' * (MOST_WORDS - 4)}[file]\n"

    assert len(read_notes(notes(longest), NOTES_NAME, IDS).text.split()) == MOST_WORDS
    assert problems(notes(one_more)) == [
        f"{NOTES_NAME}: the coach notes have 2,501 words, more than 2,500"
    ]


def test_every_problem_is_listed_with_its_line() -> None:
    body = (
        "Not a heading first, and no citation.\n"
        "\n"
        "## What it is\n"
        "A **claim** citing a stranger. [z-2000]\n"
    )

    assert problems(notes(body, record="<!-- Made up. -->")) == [
        at(1, form.NO_RECORD),
        at(3, form.FIRST_A_HEADING),
        at(3, form.NO_CITATION),
        at(6, form.NO_BOLD),
        at(6, form.unknown_source("z-2000")),
    ]


def test_the_notes_of_a_file_are_named_after_it_and_lie_beside_it() -> None:
    assert notes_path(Path("/files/made_up.yaml")) == Path("/files/made_up.coach.md")
    assert methodology_of_notes("made_up.coach.md") == "made_up.yaml"
    assert methodology_of_notes(".coach.md") is None
    assert methodology_of_notes("made_up.md") is None
    assert methodology_of_notes("README.md") is None


# --- loaded with their file ---------------------------------------------------------------------


def test_a_file_with_no_notes_loads_with_none(tmp_path: Path) -> None:
    write(tmp_path, document())

    assert load_file(tmp_path / FILE_NAME).notes is None


def test_a_file_loads_with_the_notes_beside_it(tmp_path: Path) -> None:
    write(tmp_path, document())
    (tmp_path / NOTES_NAME).write_bytes(notes())

    loaded = load_file(tmp_path / FILE_NAME)

    assert loaded.notes == CoachNotes(text=BODY.strip(), accepted_on=date(2026, 12, 8))


def test_the_notes_are_not_part_of_the_file_s_hash(tmp_path: Path) -> None:
    write(tmp_path, document())
    without = load_file(tmp_path / FILE_NAME)
    (tmp_path / NOTES_NAME).write_bytes(notes())

    assert load_file(tmp_path / FILE_NAME).sha256 == without.sha256


def test_the_notes_cite_the_ids_the_loader_gave_the_file_s_sources(tmp_path: Path) -> None:
    data = document()
    data["sources"][0]["author"] = "Seiler S"
    data["sources"][0]["year"] = 2010
    write(tmp_path, data)
    (tmp_path / NOTES_NAME).write_bytes(notes("## Made up\n\nEasy most days. [seiler-2010]\n"))

    loaded = load_file(tmp_path / FILE_NAME)

    assert loaded.notes is not None
    assert loaded.notes.text.endswith("[seiler-2010]")


def test_notes_that_fail_stop_the_start_with_their_own_name(tmp_path: Path) -> None:
    write(tmp_path, document())
    (tmp_path / NOTES_NAME).write_bytes(notes("## Made up\n\nNo citation here.\n"))

    with pytest.raises(MethodologyError) as error:
        load_installed(tmp_path)

    assert error.value.lines == (at(5, form.NO_CITATION),)


def test_installed_files_are_read_with_their_notes(tmp_path: Path) -> None:
    write(tmp_path, document())
    (tmp_path / NOTES_NAME).write_bytes(notes())

    installed = load_installed(tmp_path)

    assert list(installed) == ["made_up"]
    assert installed["made_up"] == load_file(tmp_path / FILE_NAME)
    assert installed["made_up"].notes is not None


def test_notes_with_no_methodology_file_of_their_name_are_refused(tmp_path: Path) -> None:
    write(tmp_path, document())
    (tmp_path / "other.coach.md").write_bytes(notes())
    write(tmp_path, document(), "also.yml")
    (tmp_path / "also.coach.md").write_bytes(notes())

    with pytest.raises(MethodologyError) as error:
        load_installed(tmp_path)

    assert NO_FILE_FOR_NOTES == (
        "coach notes belong beside a methodology file of the same name, and none is here"
    )
    assert error.value.lines == (
        f"also.coach.md: {NO_FILE_FOR_NOTES}",
        "also.yml: the extension of a methodology file is .yaml",
        f"other.coach.md: {NO_FILE_FOR_NOTES}",
    )


def test_the_shipped_directory_holds_notes_only_beside_a_methodology_file() -> None:
    for path in INSTALLED_DIR.glob(f"*{form.SUFFIX}"):
        assert (INSTALLED_DIR / str(methodology_of_notes(path.name))).is_file(), path.name
