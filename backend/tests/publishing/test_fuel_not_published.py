"""What a session takes (step F1) is on its page alone: nothing of it is published."""

import ast
from collections.abc import Iterator
from pathlib import Path

import app.publishing
from app.planner import fuel
from app.publishing.events import event_for, sent_hash
from tests.publishing.test_events import (
    ON_THE_TRAINER_HASH,
    OUTDOORS_HASH,
    SESSION_ID,
    TITLE,
    on_the_trainer,
    outdoors,
)

PUBLISHING = Path(app.publishing.__path__[0])
FUEL = ("app.planner.fuel", "app.methodology.fuel")


def imported_by(source: str) -> Iterator[str]:
    """The dotted names a module imports, `from a import b` as `a.b`."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            yield from (one.name for one in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield from (f"{node.module}.{one.name}" for one in node.names)


def test_the_two_pinned_event_hashes_are_unchanged() -> None:
    # One ride takes nothing by the rule and the other a range, and their events say neither.
    file = fuel.shipped().file
    for planned, pinned, kind in (
        (on_the_trainer(), ON_THE_TRAINER_HASH, "none"),
        (outdoors(), OUTDOORS_HASH, "range"),
    ):
        taken = fuel.target(
            file, sport=planned.sport, seconds=planned.seconds, category=planned.category
        )
        assert taken.kind == kind
        event = event_for(SESSION_ID, TITLE, planned)
        assert event is not None
        assert sent_hash(event) == pinned
    assert ON_THE_TRAINER_HASH.startswith("73801f30")
    assert OUTDOORS_HASH.startswith("fa738ad0")


def test_publishing_imports_nothing_of_the_fuel() -> None:
    files = sorted(PUBLISHING.rglob("*.py"))
    assert files
    for path in files:
        named = [one for one in imported_by(path.read_text()) if one.startswith(FUEL)]
        assert named == [], path.name


def test_the_check_above_sees_an_import_of_the_fuel() -> None:
    source = "from app.planner import fuel\nimport app.methodology.fuel.numbers\n"

    assert all(one.startswith(FUEL) for one in imported_by(source))
    assert len(list(imported_by(source))) == 2
