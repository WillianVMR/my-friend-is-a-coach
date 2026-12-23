"""The coach's drafts are read in English, whatever language the request asks for.

A draft is stored in English and compared as it is read, so `app/api` hands the three
readers of `app.chat.drafts` to `_found` of `app.api.coach`, which reads in English, and
never calls or passes them on itself: under another language the draft would be lost.
"""

import ast
from pathlib import Path

import pytest

import app

API = Path(app.__file__).parent / "api"
READERS = {"drafts_of", "sessions_drafts_of", "changes_drafts_of"}
IN_ENGLISH = "_found"


def _reader_of(node: ast.AST) -> str | None:
    """The reader a name or an attribute stands for, if it is one."""
    name = node.id if isinstance(node, ast.Name) else None
    if isinstance(node, ast.Attribute):
        name = node.attr
    return name if name in READERS else None


def readers_used_directly(source: str) -> list[str]:
    """Each use of a reader but as the first argument of `_found`, with its line. An
    import is no use, unless it gives the reader another name."""
    tree = ast.parse(source)
    handed_over = {
        id(node.args[0])
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == IN_ENGLISH
        and node.args
    }
    used: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            used.extend(
                (node.lineno, f"{one.name} as {one.asname}")
                for one in node.names
                if one.name in READERS and one.asname not in {None, one.name}
            )
        elif isinstance(node, ast.Name | ast.Attribute) and id(node) not in handed_over:
            reader = _reader_of(node)
            if reader is not None:
                used.append((node.lineno, reader))
    return [f"line {line}: {reader}" for line, reader in sorted(used)]


def test_the_api_reads_the_coachs_drafts_only_in_english() -> None:
    sources = {
        str(file.relative_to(API)): file.read_text(encoding="utf-8") for file in API.rglob("*.py")
    }
    # The three are read there: the guard has something to look at.
    assert all(f"{IN_ENGLISH}({reader}, " in sources["coach.py"] for reader in READERS)

    found = {name: used for name, one in sources.items() if (used := readers_used_directly(one))}

    assert found == {}


@pytest.mark.parametrize(
    ("source", "found"),
    [
        ("found = _found(drafts_of, messages)", []),
        ("from app.chat.drafts import drafts_of", []),
        ("found = other_drafts_of(messages)", []),
        ("found = drafts_of(messages)", ["line 1: drafts_of"]),
        ("found = drafts.changes_drafts_of(messages)", ["line 1: changes_drafts_of"]),
        ("read = sessions_drafts_of", ["line 1: sessions_drafts_of"]),
        ("_found(reader, drafts_of(messages))", ["line 1: drafts_of"]),
        ("from app.chat.drafts import drafts_of as d", ["line 1: drafts_of as d"]),
    ],
)
def test_a_reader_used_directly_is_seen(source: str, found: list[str]) -> None:
    assert readers_used_directly(source) == found
