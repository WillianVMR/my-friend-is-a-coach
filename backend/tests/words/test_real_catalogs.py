"""The application's own catalogs hold the sentences the application says, and no other.

A step that translates more sentences lists them in a module like `tests/words/frame.py`
and adds its list to `LISTED`.
"""

import pytest

from app.words.catalog import Catalogs, Entry
from app.words.wording import in_language, is_known, own_catalogs
from tests.words import frame

LISTED: tuple[str, ...] = (*frame.SENTENCES,)

ENTRIES = own_catalogs().entries


def test_no_sentence_is_listed_twice() -> None:
    assert len(frame.SENTENCES) == 18
    assert len(set(LISTED)) == len(LISTED)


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
