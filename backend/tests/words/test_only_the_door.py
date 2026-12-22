"""Only the door words: inside, the server is English (ruling 1 of the languages).

What compares, stores, plans, publishes or speaks to the coach must never ask for the
request's language or for a catalog, so outside `app/words`, `app/api` and `app/main.py`
a module may import `app.words.languages`, which knows of no request, and nothing else
of `app.words`.
"""

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

import app

APP = Path(app.__file__).parent
WORDS = "app.words"
FOR_ANYONE = "app.words.languages"


def _is_the_door(file: Path) -> bool:
    inside = file.relative_to(APP)
    return inside.parts[0] in {"words", "api"} or inside == Path("main.py")


def _package_of(file: Path) -> str:
    """The package a module's relative imports start from."""
    return ".".join(("app", *file.relative_to(APP).parent.parts))


def _within(name: str, module: str) -> bool:
    return name == module or name.startswith(f"{module}.")


def imports_of_words(source: str, package: str) -> list[str]:
    """The names of `app.words` a source imports, but those anyone may."""
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.extend(one.name for one in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            names.extend(f"{module}.{one.name}" for one in node.names)
    return [name for name in names if _within(name, WORDS) and not _within(name, FOR_ANYONE)]


def test_nothing_behind_the_door_asks_for_the_language_or_the_words() -> None:
    files = [file for file in APP.rglob("*.py") if not _is_the_door(file)]
    assert len(files) > 50

    found = {
        str(file.relative_to(APP)): imported
        for file in files
        if (imported := imports_of_words(file.read_text(encoding="utf-8"), _package_of(file)))
    }

    assert found == {}


@pytest.mark.parametrize(
    ("source", "found"),
    [
        ("from app.words.wording import in_language", ["app.words.wording.in_language"]),
        ("def f():\n    from app.words import wording", ["app.words.wording"]),
        ("from app import words", ["app.words"]),
        ("import app.words.door as d", ["app.words.door"]),
        ("from ..words.wording import speaking", ["app.words.wording.speaking"]),
        ("from app.words.languages import Language", []),
        ("from app.words import languages", []),
        ("from app.planner import words", []),
        ("import app.wordsmith", []),
    ],
)
def test_an_import_of_the_words_is_seen(source: str, found: list[str]) -> None:
    assert imports_of_words(source, "app.planner") == found
