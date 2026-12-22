"""An English text worded in a language."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.words.catalog import Catalogs, Entry, load_catalogs
from app.words.languages import LANGUAGES, Language
from app.words.wording import (
    catalogs_in_use,
    current_language,
    in_language,
    is_known,
    own_catalogs,
    speaking,
    using,
)
from tests.words.conftest import MADE_UP_DIR

MADE_UP = load_catalogs(MADE_UP_DIR)

languages = st.sampled_from(LANGUAGES)
# No comma and no semicolon, which part a template's values here, and no entry's English.
values = st.text(alphabet="xyz {}\\ç\n0", min_size=1)


@pytest.mark.parametrize(
    ("text", "pt", "es"),
    [
        ("The blue teapot is full", "O bule azul está cheio", "La tetera azul está llena"),
        # A value that is an entry is worded too, and its place follows the language.
        (
            "The teapot waits until Tuesday, 3 of 12 cups poured.",
            "Até terça-feira o bule espera, com 12 xícaras e 3 servidas.",
            "Hasta el martes la tetera espera, con 12 tazas y 3 servidas.",
        ),
        # One that is not stays as it is.
        (
            "The kettle waits until Tuesday, 3 of 12 cups poured.",
            "Até terça-feira o kettle espera, com 12 xícaras e 3 servidas.",
            "Hasta el martes la kettle espera, con 12 tazas y 3 servidas.",
        ),
        (
            "Pour 4 cups; 4 is enough",
            "Sirva 4 xícaras; 4 bastam",
            "Sirve 4 tazas; 4 bastan",
        ),
    ],
)
def test_a_text_is_worded(text: str, pt: str, es: str) -> None:
    with using(MADE_UP):
        assert in_language(text, "en") == text
        assert in_language(text, "pt") == pt
        assert in_language(text, "es") == es
        assert is_known(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "the blue teapot is full",
        "The blue teapot is full.",
        "The  waits until Tuesday, 3 of 12 cups poured.",
        # A placeholder written twice stands for one value.
        "Pour 4 cups; 5 is enough",
    ],
)
@pytest.mark.parametrize("language", LANGUAGES)
def test_a_text_no_entry_fits_comes_back(text: str, language: Language) -> None:
    with using(MADE_UP):
        assert in_language(text, language) == text
        assert not is_known(text)


def test_a_text_that_fits_two_templates_comes_back() -> None:
    """Neither template fits the other, so both load; nothing says which one is meant."""
    two = Catalogs(
        [
            Entry(en="Blue {thing}", pt="{thing} azul", es="{thing} azul"),
            Entry(en="{color} teapot", pt="bule {color}", es="tetera {color}"),
        ]
    )

    assert two.worded("Blue cup", "pt") == "cup azul"
    assert two.worded("Blue teapot", "pt") == "Blue teapot"
    assert not two.knows("Blue teapot")


@given(st.text())
def test_english_is_the_text_itself(text: str) -> None:
    with using(MADE_UP):
        assert in_language(text, "en") == text


@given(st.text(), languages)
def test_a_text_nothing_knows_comes_back_unchanged(text: str, language: Language) -> None:
    # No entry starts so.
    with using(MADE_UP):
        assert in_language(f"?{text}", language) == f"?{text}"


@given(values, values)
def test_a_template_comes_back_with_its_values(thing: str, day: str) -> None:
    with using(MADE_UP):
        text = f"The {thing} waits until {day}, 3 of 12 cups poured."
        assert in_language(text, "pt") == (
            f"Até {day} o {thing} espera, com 12 xícaras e 3 servidas."
        )
        assert in_language(text, "es") == (
            f"Hasta el {day} la {thing} espera, con 12 tazas y 3 servidas."
        )


def test_the_language_is_english_until_one_is_spoken_and_after() -> None:
    assert current_language() == "en"
    with speaking("pt"):
        assert current_language() == "pt"
        with speaking("es"):
            assert current_language() == "es"
        assert current_language() == "pt"
    assert current_language() == "en"


def test_a_language_and_catalogs_are_put_back_after_a_failure() -> None:
    def fail() -> None:
        with speaking("pt"), using(MADE_UP):
            assert catalogs_in_use() is MADE_UP
            raise ValueError("made up")

    with pytest.raises(ValueError, match="made up"):
        fail()

    assert current_language() == "en"
    assert catalogs_in_use() is own_catalogs()
