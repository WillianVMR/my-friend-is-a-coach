"""The language being spoken, and an English text worded in it.

Both hold for a request: `app.words.door` sets them as one comes in. Outside a request
the language is English and the catalogs are the application's own.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache

from app.words.catalog import CATALOGS_DIR, Catalogs, load_catalogs
from app.words.languages import DEFAULT, Language

_language: ContextVar[Language] = ContextVar("language", default=DEFAULT)
_catalogs: ContextVar[Catalogs | None] = ContextVar("catalogs", default=None)


@cache
def own_catalogs() -> Catalogs:
    """The application's own catalogs, read once."""
    return load_catalogs(CATALOGS_DIR)


def current_language() -> Language:
    """The language of the request being answered; English outside one."""
    return _language.get()


def catalogs_in_use() -> Catalogs:
    """The catalogs a text is worded with: the application's own unless `using` others."""
    return _catalogs.get() or own_catalogs()


@contextmanager
def speaking(language: Language) -> Iterator[None]:
    """Speak a language for a block, then the one spoken before it."""
    token = _language.set(language)
    try:
        yield
    finally:
        _language.reset(token)


@contextmanager
def using(catalogs: Catalogs) -> Iterator[None]:
    """Word with these catalogs for a block, then with those in use before it."""
    token = _catalogs.set(catalogs)
    try:
        yield
    finally:
        _catalogs.reset(token)


def in_language(text: str, language: Language) -> str:
    """An English text in a language. English is the text itself, always, and so is a
    text the catalogs in use do not know."""
    return text if language == DEFAULT else catalogs_in_use().worded(text, language)


def is_known(text: str) -> bool:
    """Whether the catalogs in use hold the translations of an English text."""
    return catalogs_in_use().knows(text)
