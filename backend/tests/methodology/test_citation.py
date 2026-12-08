"""The id each source of a methodology file is cited by (step C2 of the coach).

Every author and year here is made up. Each expected id is worked out by hand from the
rule: the first author's family name up to its first space or comma, folded to lower
case ASCII letters, a hyphen, the year or `nd`, and a letter in the file's order where
two sources would share an id.
"""

from pathlib import Path

import pytest

from app.methodology.citation import NO_FAMILY_NAME, family_name, source_ids
from app.methodology.loader import load_file
from tests.methodology.documents import FILE_NAME, document, refusal, write


@pytest.mark.parametrize(
    ("author", "expected"),
    [
        ("Seiler S", "seiler"),
        ("Rønnestad BR, Hansen J", "ronnestad"),
        ("Rønnestad, Hansen, Ellefsen", "ronnestad"),
        ("Stöggl TL, Sperlich B", "stoggl"),
        ("Tønnessen E, Sylta Ø", "tonnessen"),
        ("Helgerud J et al.", "helgerud"),
        ("TrainerRoad", "trainerroad"),
        ("O'Brien K", "obrien"),
        ("Ærø-Smith Q", "aerosmith"),
        ("Großmann P", "grossmann"),
        ("Łukasz W", "lukasz"),
        ("Çelik Ş", "celik"),
        ("I\u015f\u0131k A", "isik"),  # a dotless i and an s with a cedilla
        ("A. Nobody", "a"),
    ],
)
def test_the_family_name_is_the_first_word_folded_to_lower_case_ascii_letters(
    author: str, expected: str
) -> None:
    assert family_name(author) == expected


@pytest.mark.parametrize("author", ["1999", "-- et al.", "李 明", ", Seiler S"])
def test_an_author_with_no_letter_before_the_first_space_or_comma_has_no_family_name(
    author: str,
) -> None:
    # 李 is a letter, but not one that folds to ASCII; a leading comma ends the name
    # before it starts.
    assert family_name(author) == ""


def test_each_source_alone_on_its_id_takes_no_letter() -> None:
    assert source_ids([("Seiler S", 2010), ("Coggan A", None), ("Seiler S", 2006)]) == (
        "seiler-2010",
        "coggan-nd",
        "seiler-2006",
    )


def test_sources_that_would_share_an_id_take_a_letter_each_in_the_files_order() -> None:
    assert source_ids(
        [
            ("Friel J", 2012),
            ("Rønnestad, Hansen", 2014),
            ("TrainerRoad", None),
            ("Rønnestad et al.", 2014),
            ("Friel J", None),
            ("Friel J", 2012),
            ("Trainerroad", None),
            ("Ronnestad B", 2014),
        ]
    ) == (
        "friel-2012a",
        "ronnestad-2014a",
        "trainerroad-nda",
        "ronnestad-2014b",
        "friel-nd",
        "friel-2012b",
        "trainerroad-ndb",
        "ronnestad-2014c",
    )


def test_past_z_the_letters_go_on_as_aa_ab() -> None:
    ids = source_ids([("Smith J", 2000)] * 28)

    assert ids[:2] == ("smith-2000a", "smith-2000b")
    assert ids[25:] == ("smith-2000z", "smith-2000aa", "smith-2000ab")


@pytest.mark.parametrize(
    "sources",
    [
        [],
        [("Seiler S", 2010)],
        [("Seiler S", 2010), ("Seiler S", 2010), ("Seiler", 2010)],
        [("Smith J", 2000)] * 30 + [("Smith J", None)] * 3 + [("Smith J", 2001)],
        [("A", 1), ("A", 1), ("A", 11), ("A", 11), ("A", None), ("A", None)],
        [("Nd X", None), ("Nd Y", None), ("N", None)],
    ],
)
def test_the_ids_of_one_file_are_all_different(
    sources: list[tuple[str, int | None]],
) -> None:
    ids = source_ids(sources)

    assert len(ids) == len(sources)
    assert len(set(ids)) == len(ids)


def test_a_source_with_no_family_name_has_no_id() -> None:
    with pytest.raises(ValueError, match="no family name"):
        source_ids([("Seiler S", 2010), ("1999", 2010)])


# --- in a loaded file -------------------------------------------------------------------------


def test_a_loaded_file_gives_each_source_with_its_id_in_the_files_order(tmp_path: Path) -> None:
    data = document()
    data["sources"] = [
        {"title": "One", "author": "Ünal K", "year": 2001, "supports": "the zones"},
        {"title": "Two", "author": "Nobody B, Other C", "supports": "the rest"},
        {"title": "Three", "author": "Ünal, Nobody", "year": 2001, "supports": "the levels"},
    ]

    loaded = load_file(write(tmp_path, data))

    assert [(one.id, one.source.title) for one in loaded.sources] == [
        ("unal-2001a", "One"),
        ("nobody-nd", "Two"),
        ("unal-2001b", "Three"),
    ]
    assert tuple(one.source for one in loaded.sources) == loaded.methodology.sources


def test_a_file_with_a_source_whose_author_has_no_family_name_is_refused(tmp_path: Path) -> None:
    data = document()
    data["sources"][1]["author"] = "2001"

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: sources[1].author: {NO_FAMILY_NAME}"]


def test_a_file_that_writes_an_id_for_a_source_is_refused_as_today(tmp_path: Path) -> None:
    data = document()
    data["sources"][0]["id"] = "nobody-2001"

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: sources[0].id: is not a field here"]
