"""The coach's drafts are read in English, whatever language the request asks for.

A draft is stored in English and compared as it is read, so `app/api` hands the three
readers of `app.chat.drafts` to `_found` of `app.api.coach`, which reads in English, and
never calls or passes them on itself: under another language the draft would be lost.
"""

import ast
import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import BaseModel

import app
from app.api import coach
from app.chat.tools.common import DoubleDayLeftOut
from app.chat.tools.propose_brief import (
    DraftBrief,
    DraftKey,
    DraftLeftOut,
    DraftSession,
    DraftWeek,
)
from app.chat.tools.propose_sessions import SessionsDraftSession, SessionsRemoved
from app.chat.tools.week import WeekWarning
from app.planner import bricks, doubles
from app.words.wording import in_language, speaking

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


# --- shown in the language asked for, by the route's own models (step 11 of the languages) ------


@pytest.mark.parametrize(
    ("tools", "shown"),
    [
        (DraftKey, coach.ShownKey),
        (DraftBrief, coach.ShownBrief),
        (DraftLeftOut, coach.ShownLeftOut),
        (DoubleDayLeftOut, coach.ShownDoubleLeftOut),
        (WeekWarning, coach.ShownWarning),
        (DraftSession, coach.ShownBriefSession),
        (DraftWeek, coach.ShownBriefWeek),
        (SessionsDraftSession, coach.ShownDraftSession),
        (SessionsRemoved, coach.ShownRemoved),
    ],
)
def test_a_part_of_a_draft_is_shown_with_the_tools_own_fields_in_their_order(
    tools: type[BaseModel], shown: type[BaseModel]
) -> None:
    assert list(shown.model_fields) == list(tools.model_fields)


def test_what_a_drafted_week_could_not_hold_is_worded_and_the_tools_part_is_not() -> None:
    """The case no drafted week of the routes' tests has."""
    double = DoubleDayLeftOut(day="tue", sentence=doubles.LEFT_OUT)
    brick = DraftLeftOut(day=date(2027, 1, 23), kind="made up", sentence=bricks.LEFT_OUT)

    with speaking("pt"):
        for given, shown in ((double, coach.ShownDoubleLeftOut), (brick, coach.ShownLeftOut)):
            stored = given.model_dump_json()
            said = json.loads(coach._as_shown(shown, given).model_dump_json())
            english = json.loads(stored)
            assert said == {**english, "sentence": in_language(english["sentence"], "pt")}
            assert said != english
            # The tool's own model has no words: what is stored and compared is as it was.
            assert given.model_dump_json() == stored
