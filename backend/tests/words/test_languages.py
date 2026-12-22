"""Which language an `Accept-Language` header asks for."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.words.languages import DEFAULT, LANGUAGES, language_asked_for


def test_the_languages_are_three_and_english_is_the_default() -> None:
    assert LANGUAGES == ("en", "pt", "es")
    assert DEFAULT == "en"


@pytest.mark.parametrize(
    ("header", "language"),
    [
        (None, "en"),
        ("", "en"),
        ("en", "en"),
        ("pt", "pt"),
        ("es", "es"),
        # A range counts by its primary subtag, whatever its case.
        ("pt-BR", "pt"),
        ("PT-br", "pt"),
        ("es-419", "es"),
        ("zh-Hant-TW, es-MX;q=0.2", "es"),
        # The highest weight wins, wherever it stands; no weight is 1.
        ("en;q=0.5, pt;q=0.8", "pt"),
        ("pt;q=0.8, en", "en"),
        ("es;q=0.301, pt;q=0.3", "es"),
        ("pt-PT;q=0.1, en;q=0.5, pt-BR;q=0.9", "pt"),
        ("fr, de;q=0.9, es ; Q=0.1", "es"),
        # The first among equals.
        ("es, pt", "es"),
        ("pt;q=0.5,es;q=0.500", "pt"),
        # A weight of 0 refuses.
        ("pt;q=0", "en"),
        ("pt;q=0.000, es;q=0.001", "es"),
        # Nothing spoken here.
        ("fr", "en"),
        ("*", "en"),
        ("*, pt;q=0.4", "pt"),
        # Another language that only starts alike.
        ("est", "en"),
        # Empty items mean nothing.
        (", pt,,", "pt"),
    ],
)
def test_the_language_of_a_header(header: str | None, language: str) -> None:
    assert language_asked_for(header) == language


@pytest.mark.parametrize(
    "header",
    [
        "pt;q=2",
        "pt;q=1.5",
        "pt;q=-1",
        "pt;q=0.1234",
        "pt;q=nan",
        "pt;q=",
        "pt;",
        "pt;level=1",
        "pt es",
        "pt_BR",
        "pt, ;q=1",
        "pt, <script>",
        "pt\n",
        "\uff50\uff54",
    ],
)
def test_a_malformed_header_is_english(header: str) -> None:
    assert language_asked_for(header) == "en"


@given(st.text() | st.text(alphabet="enptsq=;,.-*01 \t"))
def test_any_text_gives_one_of_the_three(header: str) -> None:
    assert language_asked_for(header) in LANGUAGES
