"""The application's own catalogs hold the sentences the application says, and no other.

A step that translates more sentences lists them in a module like `tests/words/frame.py`
and adds its list to `LISTED`.
"""

import pytest

from app.words.catalog import Catalogs, Entry
from app.words.languages import LANGUAGES, Language
from app.words.wording import in_language, is_known, own_catalogs
from tests.words import calendar, frame

LISTED: tuple[str, ...] = (*frame.SENTENCES, *calendar.SENTENCES)

ENTRIES = own_catalogs().entries


def test_no_sentence_is_listed_twice() -> None:
    assert len(frame.SENTENCES) == 18
    assert len(set(LISTED)) == len(LISTED)


def test_the_calendars_pages_say_56_sentences_none_from_a_template() -> None:
    fixed = {one.en for one in ENTRIES if not one.is_template}

    assert len(calendar.SENTENCES) == 56
    assert set(calendar.SENTENCES) <= fixed


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_joined_readiness_sentence_is_its_parts_joined_by_a_space(language: Language) -> None:
    assert len(calendar.JOINED) == 4
    for parts, joined in calendar.JOINED.items():
        worded = [in_language(part, language) for part in parts]
        assert in_language(joined, language) == " ".join(worded)


@pytest.mark.parametrize("sentence", LISTED)
def test_a_listed_sentence_has_its_translations(sentence: str) -> None:
    assert is_known(sentence)
    assert in_language(sentence, "en") == sentence
    assert in_language(sentence, "pt") != sentence
    assert in_language(sentence, "es") != sentence


@pytest.mark.parametrize("entry", ENTRIES, ids=lambda one: one.en)
def test_an_entry_words_a_listed_sentence(entry: Entry) -> None:
    alone = Catalogs([entry])

    assert any(alone.knows(sentence) for sentence in LISTED)


def test_a_sentence_that_starts_with_intervals_icu_starts_so_in_every_language() -> None:
    """The frontend repeats a 502 or a 503 only when its sentence starts so."""
    name = "Intervals.icu"
    about_it = [one for one in ENTRIES if one.en.startswith(name)]

    assert len(about_it) >= 5
    assert [
        one for one in about_it if not (one.pt.startswith(name) and one.es.startswith(name))
    ] == []
