"""Reading the catalogs: a good directory, and each way one is refused."""

from pathlib import Path

import pytest
from pydantic import BaseModel

from app.words.catalog import CATALOGS_DIR, CatalogError, Catalogs, Entry, load_catalogs
from app.words.door import Sentence
from app.words.languages import LANGUAGES, Language
from app.words.wording import speaking, using

KEYS = "an entry has exactly the keys en, pt and es"


def entry(en: str, pt: str, es: str) -> str:
    return f'- en: "{en}"\n  pt: "{pt}"\n  es: "{es}"\n'


GOOD = entry("A cup", "Uma xícara", "Una taza")


def refused(directory: Path) -> tuple[str, ...]:
    with pytest.raises(CatalogError) as error:
        load_catalogs(directory)
    assert str(error.value) == "\n".join(error.value.lines)
    return error.value.lines


def refused_text(directory: Path, text: str) -> tuple[str, ...]:
    (directory / "made_up.yaml").write_text(text, encoding="utf-8")
    return refused(directory)


def test_the_applications_own_catalogs_load() -> None:
    load_catalogs(CATALOGS_DIR)


def test_a_good_directory_holds_its_entries_in_order(made_up: Catalogs) -> None:
    assert len(made_up.entries) == 5
    assert made_up.entries[0] == Entry(
        en="The blue teapot is full",
        pt="O bule azul está cheio",
        es="La tetera azul está llena",
    )
    assert [one.is_template for one in made_up.entries] == [False, False, False, True, True]


def test_a_directory_with_a_readme_only_holds_nothing(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Made up")

    assert load_catalogs(tmp_path).entries == ()


def test_a_directory_that_is_not_there_is_refused(tmp_path: Path) -> None:
    assert refused(tmp_path / "nowhere") == ("nowhere: there is no such directory of catalogs",)


def test_any_other_file_is_refused(tmp_path: Path) -> None:
    (tmp_path / "made_up.yml").write_text(GOOD)
    (tmp_path / "notes.txt").write_text("made up")
    (tmp_path / "folder.yaml").mkdir()

    reason = "only catalogs, ending in .yaml, and a README.md belong here"
    assert refused(tmp_path) == (
        f"folder.yaml: {reason}",
        f"made_up.yml: {reason}",
        f"notes.txt: {reason}",
    )


def test_what_is_not_yaml_is_refused_with_its_line(tmp_path: Path) -> None:
    (line,) = refused_text(tmp_path, '- en: "A cup"\n  pt: [\n')
    assert line.startswith("made_up.yaml: line 3: ")


def test_a_file_that_is_not_utf_8_is_refused(tmp_path: Path) -> None:
    (tmp_path / "made_up.yaml").write_bytes(b"- en: \xff\xfe\n")

    assert refused(tmp_path) == ("made_up.yaml: the file is not YAML in UTF-8",)


def test_a_tag_is_refused(tmp_path: Path) -> None:
    (line,) = refused_text(tmp_path, "- !!python/name:os.system\n")
    assert line.startswith("made_up.yaml: line 1: could not determine a constructor")


@pytest.mark.parametrize("text", ["", "en: A cup\n", "A cup\n"])
def test_a_file_that_is_not_a_list_is_refused(tmp_path: Path, text: str) -> None:
    assert refused_text(tmp_path, text) == ("made_up.yaml: the file is not a list of entries",)


@pytest.mark.parametrize(
    "broken",
    [
        '- en: "A pot"\n  pt: "Um pote"\n',
        '- en: "A pot"\n  pt: "Um pote"\n  es: "Una olla"\n  fr: "Un pot"\n',
        "- A pot\n",
    ],
)
def test_an_entry_with_a_key_missing_or_one_more_is_refused(tmp_path: Path, broken: str) -> None:
    assert refused_text(tmp_path, GOOD + broken) == (f"made_up.yaml: entry 2: {KEYS}",)


def test_a_key_written_twice_in_an_entry_is_refused(tmp_path: Path) -> None:
    """An entry that lost its dash would otherwise replace the one before it."""
    lost = GOOD + entry("A pot", "Um pote", "Una olla").replace("- en", "  en")

    assert refused_text(tmp_path, lost) == ("made_up.yaml: line 1: the key en appears twice",)


@pytest.mark.parametrize(
    ("made", "problem"),
    [
        (entry("A pot", "  ", "Una olla"), "pt is blank"),
        (entry("", "Um pote", "Una olla"), "en is blank"),
        (entry("A pot", "Um pote", "Una olla "), "es has spaces at its ends"),
        (entry(" A pot", "Um pote", "Una olla"), "en has spaces at its ends"),
        (entry(r"A pot\n", "Um pote", "Una olla"), "en has spaces at its ends"),
        ('- en: "No"\n  pt: "Não"\n  es: no\n', "es is not text"),
        (
            entry("A {thing}", "Um {coisa}", "Una {thing}"),
            "the placeholders of pt are not those of en",
        ),
        (entry("A {thing}", "Um {thing}", "Una"), "the placeholders of es are not those of en"),
        (entry("A pot", "Um {thing}", "Una olla"), "the placeholders of pt are not those of en"),
        (entry("3 pots", "3 potes", "Tres ollas"), "the digits of es are not those of en"),
        (entry("12 pots", "1 2 potes", "12 ollas"), "the digits of pt are not those of en"),
        (entry("3 pots", "3 de 3 potes", "3 ollas"), "the digits of pt are not those of en"),
        (entry("A pot.", "Um pote", "Una olla."), "pt and en do not both end with a full stop"),
        (entry("A pot", "Um pote", "Una olla."), "es and en do not both end with a full stop"),
    ],
)
def test_an_entry_that_does_not_hold_is_refused(tmp_path: Path, made: str, problem: str) -> None:
    assert refused_text(tmp_path, GOOD + made) == (f"made_up.yaml: entry 2: {problem}",)


@pytest.mark.parametrize("name", ["{", "}", "{}", "{Thing}", "{thing1}", "{a thing}", "{{thing}}"])
def test_a_brace_that_is_no_placeholder_is_refused(tmp_path: Path, name: str) -> None:
    lines = refused_text(tmp_path, entry(f"A {name}", f"Um {name}", f"Una {name}"))

    assert lines == tuple(
        f"made_up.yaml: entry 1: {language} has a brace that is not a placeholder: one is "
        "written {name}, in lower-case letters and underscores"
        for language in ("en", "pt", "es")
    )


def test_digits_may_change_places_and_separators(tmp_path: Path) -> None:
    (tmp_path / "made_up.yaml").write_text(
        entry("1.5 pots of 40 {cups}", "40 {cups} e 1,5 potes", "40 {cups}: 1,5 ollas"),
        encoding="utf-8",
    )

    assert len(load_catalogs(tmp_path).entries) == 1


def test_an_english_written_twice_over_all_the_files_is_refused(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text(GOOD, encoding="utf-8")
    (tmp_path / "b.yaml").write_text(
        entry("A pot", "Um pote", "Una olla") + entry("A cup", "Um copo", "Un vaso"),
        encoding="utf-8",
    )

    assert refused(tmp_path) == ("b.yaml: entry 2: its en is that of a.yaml: entry 1 too",)


def test_a_finished_english_that_fits_a_template_is_refused(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text(GOOD, encoding="utf-8")
    (tmp_path / "b.yaml").write_text(entry("A {thing}", "Um {thing}", "Un {thing}"))

    assert refused(tmp_path) == (
        "a.yaml: entry 1: its en also fits the template of b.yaml: entry 1",
    )


def test_a_template_that_fits_another_is_refused(tmp_path: Path) -> None:
    lines = refused_text(
        tmp_path,
        entry("The {thing} on {day}", "{day}: {thing}", "{day}: {thing}")
        + entry("The pot on {day}", "{day}: pote", "{day}: olla"),
    )

    assert lines == (
        "made_up.yaml: entry 2: its en also fits the template of made_up.yaml: entry 1",
    )


@pytest.mark.parametrize(("one", "other"), [("A cup", "A cup."), ("A cup.", "A cup")])
def test_two_that_differ_by_the_last_full_stop_alone_are_refused(
    tmp_path: Path, one: str, other: str
) -> None:
    """A sentence is one entry: the form without its stop is found by the one with it."""

    def made(en: str) -> str:
        stop = "." if en.endswith(".") else ""
        return entry(en, f"Uma xícara{stop}", f"Una taza{stop}")

    (tmp_path / "a.yaml").write_text(made(one), encoding="utf-8")
    (tmp_path / "b.yaml").write_text(
        entry("A pot.", "Um pote.", "Una olla.") + made(other), encoding="utf-8"
    )

    assert refused(tmp_path) == (
        "b.yaml: entry 2: its en is that of a.yaml: entry 1 but for the last full stop",
    )


def test_every_problem_of_every_file_is_told_at_once(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text(entry("3 pots.", "potes", "3 ollas."), encoding="utf-8")
    (tmp_path / "b.yaml").write_text("A cup\n")

    assert refused(tmp_path) == (
        "a.yaml: entry 1: the digits of pt are not those of en",
        "a.yaml: entry 1: pt and en do not both end with a full stop",
        "b.yaml: the file is not a list of entries",
    )


# --- a value that is a list of entries ---------------------------------------------------------


def _checks(*more: Entry) -> Catalogs:
    """Made-up checks and the sentence that lists them."""
    return Catalogs(
        [
            Entry(
                en="No pot will do. In the way: {rules}.",
                pt="Nenhum pote serve. No caminho: {rules}.",
                es="Ninguna olla sirve. Lo impide: {rules}.",
            ),
            Entry(en="Lids fit", pt="Tampas servem", es="Las tapas encajan"),
            Entry(en="Pots are dry", pt="Potes secos", es="Ollas secas"),
            # An entry that holds the separator itself.
            Entry(
                en="Inside a cupboard; no crowding",
                pt="Dentro de um armário; sem aperto",
                es="Dentro de un armario; sin apreturas",
            ),
            *more,
        ]
    )


@pytest.mark.parametrize(
    ("rules", "pt", "es"),
    [
        ("Lids fit", "Tampas servem", "Las tapas encajan"),
        (
            "Pots are dry; Lids fit",
            "Potes secos; Tampas servem",
            "Ollas secas; Las tapas encajan",
        ),
        (
            "Inside a cupboard; no crowding",
            "Dentro de um armário; sem aperto",
            "Dentro de un armario; sin apreturas",
        ),
        (
            "Lids fit; Inside a cupboard; no crowding; Pots are dry",
            "Tampas servem; Dentro de um armário; sem aperto; Potes secos",
            "Las tapas encajan; Dentro de un armario; sin apreturas; Ollas secas",
        ),
        ("Lids fit; Lids fit", "Tampas servem; Tampas servem", "Las tapas encajan; " * 2),
    ],
    ids=["one", "two", "one with the separator", "three", "one twice"],
)
def test_a_value_that_is_a_list_of_entries_is_worded_piece_by_piece(
    rules: str, pt: str, es: str
) -> None:
    text = f"No pot will do. In the way: {rules}"
    said = {
        "en": text,
        "pt": f"Nenhum pote serve. No caminho: {pt}",
        "es": f"Ninguna olla sirve. Lo impide: {es.removesuffix('; ')}",
    }
    for language in LANGUAGES:
        assert _checks().worded(f"{text}.", language) == f"{said[language]}."
        # And without its last stop, which a refusal drops.
        assert _checks().worded(text, language) == said[language]


@pytest.mark.parametrize(
    "rules",
    [
        "Lids fit; Cups are blue",
        "Cups are blue; Lids fit",
        "Lids fit; Inside a cupboard",
        "Lids fit;Pots are dry",
        "Lids fit; ",
        "; Lids fit",
        "Lids fit; ; Pots are dry",
        "; ",
        "Lids fit, Pots are dry",
        "Lids fit.; Pots are dry",
    ],
)
def test_a_list_with_a_piece_no_entry_is_stays_as_it_came_whole(rules: str) -> None:
    assert _checks().worded(f"No pot will do. In the way: {rules}.", "pt") == (
        f"Nenhum pote serve. No caminho: {rules}."
    )


def test_an_empty_list_fits_no_template() -> None:
    text = "No pot will do. In the way: ."

    assert _checks().worded(text, "pt") == text
    assert not _checks().knows(text)


def test_a_list_that_splits_two_ways_stays_as_it_came() -> None:
    crowding = Entry(en="no crowding", pt="sem aperto", es="sin apreturas")
    cupboard = Entry(en="Inside a cupboard", pt="Num armário", es="En un armario")
    rules = "Lids fit; Inside a cupboard; no crowding"
    frame = "No pot will do. In the way: {}."

    # One of the two parts alone leaves a single way.
    assert _checks(crowding).worded(frame.format(rules), "pt") == (
        "Nenhum pote serve. No caminho: Tampas servem; Dentro de um armário; sem aperto."
    )
    both = _checks(crowding, cupboard)
    assert both.worded(frame.format(rules), "pt") == f"Nenhum pote serve. No caminho: {rules}."
    # The value alone is an entry, and an exact entry always wins.
    assert both.worded(frame.format("Inside a cupboard; no crowding"), "pt") == (
        "Nenhum pote serve. No caminho: Dentro de um armário; sem aperto."
    )


def test_a_list_alone_is_no_text_of_a_catalog() -> None:
    """Only a template's value is read as a list: a joined text that leaves alone does not."""
    text = "Lids fit; Pots are dry"

    assert _checks().worded(text, "pt") == text
    assert not _checks().knows(text)


@pytest.mark.parametrize("value", ["8; 9", "8; Not logged in", "Not logged in; 8"])
def test_a_value_of_the_two_lengths_that_holds_the_separator_leaves_as_before(value: str) -> None:
    """The templates the application has beside the list's: their values are no entries."""
    own = load_catalogs(CATALOGS_DIR)
    assert own.knows("Not logged in")

    assert own.worded(f"Password must be 1 to {value} characters long", "pt") == (
        f"A senha deve ter de 1 a {value} caracteres"
    )
    assert own.worded(f"Name must be 1 to {value} characters long", "es") == (
        f"El nombre debe tener de 1 a {value} caracteres"
    )


# --- a text that ends in line breaks ----------------------------------------------------------

FOLDED = Catalogs(
    [
        Entry(
            en="A cup is full. Drink it first.",
            pt="Uma xícara está cheia. Beba primeiro.",
            es="Una taza está llena. Bébela primero.",
        ),
        Entry(en="A pot waits for {day}.", pt="Um pote espera {day}.", es="Una olla espera {day}."),
        Entry(en="Blue {thing}", pt="{thing} azul", es="{thing} azul"),
        Entry(en="Tuesday", pt="terça-feira", es="martes"),
    ]
)


@pytest.mark.parametrize("breaks", ["", "\n", "\n\n"], ids=["none", "one", "two"])
@pytest.mark.parametrize(
    ("text", "pt", "es"),
    [
        (
            "A cup is full. Drink it first.",
            "Uma xícara está cheia. Beba primeiro.",
            "Una taza está llena. Bébela primero.",
        ),
        (
            "A cup is full. Drink it first",
            "Uma xícara está cheia. Beba primeiro",
            "Una taza está llena. Bébela primero",
        ),
        ("A pot waits for Tuesday.", "Um pote espera terça-feira.", "Una olla espera martes."),
        # The breaks are the text's, never the end of a template's last value.
        ("Blue Tuesday", "terça-feira azul", "martes azul"),
    ],
    ids=["with its stop", "without it", "a template's", "a value at the end"],
)
def test_a_text_that_ends_in_line_breaks_keeps_them(
    text: str, pt: str, es: str, breaks: str
) -> None:
    said: dict[Language, str] = {"en": text, "pt": pt, "es": es}

    for language in LANGUAGES:
        assert FOLDED.worded(f"{text}{breaks}", language) == f"{said[language]}{breaks}"
    assert FOLDED.knows(f"{text}{breaks}")


@pytest.mark.parametrize(
    "text",
    [
        "A cup is full.\nDrink it first.",
        "A cup is full.\nDrink it first.\n",
        "\nA cup is full. Drink it first.",
        # A space after the text is no line break.
        "A cup is full. Drink it first. \n",
        "A cup is empty.\n",
        "\n",
    ],
)
def test_a_line_break_anywhere_else_makes_another_text(text: str) -> None:
    assert [FOLDED.worded(text, language) for language in LANGUAGES] == [text] * 3
    assert not FOLDED.knows(text)


def test_a_text_with_a_line_break_inside_is_found_as_a_whole() -> None:
    two_lines = Catalogs([Entry(en="A cup.\nA pot.", pt="Uma xícara.\nUm pote.", es="Una.\nOtra.")])

    assert two_lines.worded("A cup.\nA pot.", "pt") == "Uma xícara.\nUm pote."
    assert two_lines.worded("A cup.\nA pot.\n", "pt") == "Uma xícara.\nUm pote.\n"


class _NeverAsked(Catalogs):
    def worded(self, text: str, language: Language) -> str:
        raise AssertionError("a catalog was asked for English")


class _Said(BaseModel):
    said: Sentence


def test_english_leaves_the_door_as_it_came_with_no_catalog_asked() -> None:
    text = "A cup is full. Drink it first.\n"

    with using(_NeverAsked(FOLDED.entries)), speaking("en"):
        assert _Said(said=text).model_dump_json() == '{"said":"A cup is full. Drink it first.\\n"}'
    with using(FOLDED), speaking("pt"):
        assert _Said(said=text).model_dump(mode="json") == {
            "said": "Uma xícara está cheia. Beba primeiro.\n"
        }
