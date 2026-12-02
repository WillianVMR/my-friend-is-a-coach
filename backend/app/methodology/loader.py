"""Reading the methodology files (spec 9.1).

Loading is strict. The YAML is read as plain data only: mappings, lists, text,
numbers and booleans. A tag of any kind is refused, and so is a key written
twice in one mapping, which YAML would otherwise settle by keeping the last.
"""

import hashlib
from collections.abc import Hashable
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError
from yaml.events import Event
from yaml.nodes import MappingNode, Node

from app.methodology.errors import MethodologyError, Problem
from app.methodology.schema import Methodology, cross_checks, problems_of

NOT_A_MAPPING = "the file is not a mapping of fields"
NO_TAGS = "a tag is not allowed in a methodology file"
NOT_YAML = "the file is not YAML in UTF-8"
NOT_THE_FILE_NAME = "is not the file's name without .yaml"

# The key `<<` merges another mapping in; it is not a field of its own.
_MERGE_TAG = "tag:yaml.org,2002:merge"


class _Refused(Exception):
    def __init__(self, line: int, reason: str) -> None:
        super().__init__(reason)
        self.line = line
        self.reason = reason


class _StrictLoader(yaml.SafeLoader):
    """`yaml.safe_load`, refusing tags and a key written twice."""

    def compose_node(self, parent: Node | None, index: int) -> Node | None:
        # The stubs leave the parser's peek_event untyped; it returns the next event.
        event: Event = self.peek_event()  # type: ignore[no-untyped-call]
        # No tag, or `!`, the tag YAML gives a quoted scalar: anything else was
        # written in the file.
        if getattr(event, "tag", None) not in (None, "!"):
            line = event.start_mark.line + 1 if event.start_mark is not None else 0
            raise _Refused(line, NO_TAGS)
        return super().compose_node(parent, index)

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Hashable, object]:
        seen: set[Hashable] = set()
        for key_node, _ in node.value:
            if key_node.tag == _MERGE_TAG:
                continue
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, Hashable):
                continue  # the constructor refuses it below, with its line
            if key in seen:
                raise _Refused(key_node.start_mark.line + 1, f"the key {key} appears twice")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def read_yaml(data: bytes, file_name: str) -> dict[object, object]:
    """The mapping a file holds, or MethodologyError naming the line at fault."""
    try:
        # A loader of our own, built on SafeLoader: it constructs plain data only.
        parsed = yaml.load(data, Loader=_StrictLoader)  # noqa: S506
    except _Refused as refused:
        raise MethodologyError.of(
            file_name, [Problem(f"line {refused.line}", refused.reason)]
        ) from None
    except yaml.MarkedYAMLError as broken:
        mark = broken.problem_mark or broken.context_mark
        where = f"line {mark.line + 1}" if mark is not None else ""
        # The problem is PyYAML's description; the snippet of the file it would
        # print around it is left out.
        raise MethodologyError.of(file_name, [Problem(where, broken.problem or NOT_YAML)]) from None
    except yaml.YAMLError:
        raise MethodologyError.of(file_name, [Problem("", NOT_YAML)]) from None
    if not isinstance(parsed, dict):
        raise MethodologyError.of(file_name, [Problem("", NOT_A_MAPPING)])
    return parsed


@dataclass(frozen=True)
class LoadedMethodology:
    """A file that loaded: the methodology, and the hash a plan made from it stores."""

    methodology: Methodology
    # SHA-256, in hex, of the bytes that were parsed.
    sha256: str
    file_name: str


def load_file(path: Path) -> LoadedMethodology:
    """Read one file once, hash its bytes, and validate what they hold.

    Raises MethodologyError with every problem found, one line each.
    """
    data = path.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    document = read_yaml(data, path.name)
    try:
        methodology = Methodology.model_validate(document)
    except ValidationError as invalid:
        raise MethodologyError.of(path.name, problems_of(invalid)) from None
    problems = cross_checks(methodology)
    if methodology.id != path.stem:
        problems.insert(0, Problem("id", NOT_THE_FILE_NAME))
    if problems:
        raise MethodologyError.of(path.name, problems)
    return LoadedMethodology(methodology=methodology, sha256=sha256, file_name=path.name)
