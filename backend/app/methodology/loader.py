"""Reading the methodology files (spec 9.1).

The installed methodologies are the `.yaml` files of one directory, each named
after the id it holds. A file is read once: the bytes are hashed, for the plan
that will store which file produced it, and the same bytes are parsed.

Loading is strict. The YAML is read as plain data only: mappings, lists, text,
numbers and booleans. A tag of any kind is refused, and so is a key written
twice in one mapping, which YAML would otherwise settle by keeping the last.
Anchors, aliases and the merge key `<<` are refused too: each line of a file
says all it means, so a reviewer reads the file line by line (R9), and a merge
would let a key be set twice with no refusal.
What the data must then hold is `app.methodology.schema`'s. Once the base
file holds, each phase it has is merged onto it and checked as a whole file
(`app.methodology.phases`). Every problem of every file is gathered before the
files are refused, so one start-up shows them all.

A file may have coach notes beside it, `<id>.coach.md`, read and checked with
it once the file holds (`app.methodology.notes`). The notes are not part of the
file's hash.
"""

import dataclasses
import hashlib
from collections.abc import Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml
from pydantic import ValidationError
from yaml.events import AliasEvent, Event
from yaml.nodes import MappingNode, Node

from app.methodology.citation import CitedSource, cited, uncitable
from app.methodology.errors import MethodologyError, Problem
from app.methodology.notes import CoachNotes, methodology_of_notes, notes_path, read_notes
from app.methodology.phases import merged_phases
from app.methodology.primitives import Taper
from app.methodology.schema import (
    Methodology,
    NamedFormat,
    PhaseName,
    cross_checks,
    problems_of,
)

NOT_A_MAPPING = "the file is not a mapping of fields"
NO_TAGS = "a tag is not allowed in a methodology file"
NO_REFERENCES = "anchors, aliases and the merge key << are not allowed in a methodology file"
NOT_YAML = "the file is not YAML in UTF-8"
NOT_THE_FILE_NAME = "is not the file's name without .yaml"
NOT_YML = "the extension of a methodology file is .yaml"
NOT_A_FILE_OF_HERE = (
    "only methodology files, ending in .yaml, their coach notes, ending in .coach.md, "
    "and a README.md belong here"
)
NO_FILE_FOR_NOTES = (
    "coach notes belong beside a methodology file of the same name, and none is here"
)
NONE_INSTALLED = "no methodology is installed"

# Where the installed files live: next to the code, so that the production
# image and the development mount both carry them.
INSTALLED_DIR = Path(__file__).parent / "files"
README = "README.md"

# The tag YAML gives a plain `<<` key, which merges another mapping in.
_MERGE_TAG = "tag:yaml.org,2002:merge"


class _Refused(Exception):
    def __init__(self, line: int, reason: str) -> None:
        super().__init__(reason)
        self.line = line
        self.reason = reason


class _StrictLoader(yaml.SafeLoader):
    """`yaml.safe_load`, refusing tags, anchors, aliases, merges and a key written twice."""

    def compose_node(self, parent: Node | None, index: int) -> Node | None:
        # The stubs leave the parser's peek_event untyped; it returns the next event.
        event: Event = self.peek_event()  # type: ignore[no-untyped-call]
        line = event.start_mark.line + 1 if event.start_mark is not None else 0
        if isinstance(event, AliasEvent) or getattr(event, "anchor", None) is not None:
            raise _Refused(line, NO_REFERENCES)
        # No tag, or `!`, the tag YAML gives a quoted scalar: anything else was
        # written in the file.
        if getattr(event, "tag", None) not in (None, "!"):
            raise _Refused(line, NO_TAGS)
        return super().compose_node(parent, index)

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Hashable, object]:
        seen: set[Hashable] = set()
        for key_node, _ in node.value:
            if key_node.tag == _MERGE_TAG:
                raise _Refused(key_node.start_mark.line + 1, NO_REFERENCES)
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
    """A file that loaded: the methodology, its phases, and the hash a plan stores.

    `phases` holds the merged view of each phase the file has, in the order
    base, build, peak, taper; it cannot be changed. `sources` holds each of the
    file's sources with the id a note cites it by, in the file's order
    (`app.methodology.citation`): worked out here, never read from the file.
    `notes` are the coach notes beside the file, None where it has none.
    """

    methodology: Methodology
    # SHA-256, in hex, of the bytes that were parsed.
    sha256: str
    file_name: str
    phases: Mapping[PhaseName, Methodology] = field(default_factory=lambda: MappingProxyType({}))
    notes: CoachNotes | None = None
    sources: tuple[CitedSource, ...] = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "sources", cited(self.methodology.sources))

    def phase(self, name: PhaseName) -> Methodology:
        """The blocks that hold in a phase: its merged view, or the base where it has none."""
        return self.phases.get(name, self.methodology)

    def distances(self) -> frozenset[NamedFormat]:
        """The distances the file's key templates carry, of the file or of a merged phase:
        the formats a plan's distance may be (`app.planner.store.own_distance`). Empty for
        a file whose key templates carry none."""
        return frozenset(
            template.distance
            for methodology in (self.methodology, *self.phases.values())
            for template in methodology.key_sessions.templates
            if template.distance is not None
        )

    def reads_a_distance(self) -> bool:
        """Whether a plan's distance can change the key templates it takes.

        True when some key template, of the file or of a merged phase, carries
        a `distance` (`distances`); a file with none plans every distance alike.
        """
        return bool(self.distances())

    def weeks(self, name: PhaseName) -> int | None:
        """How many weeks a phase lasts, before the weeks are counted back from an event.

        A build or a peak lasts the weeks the file gives it, or 0 where the file
        has no such phase. The taper lasts the weeks of its merged load
        progression when that is a `taper`, and 0 otherwise. The base lasts
        whatever remains, which only a plan knows: None.
        """
        if name == "base":
            return None
        if name == "taper":
            weekly_load = self.phase("taper").progression.weekly_load
            return weekly_load.params.weeks if isinstance(weekly_load, Taper) else 0
        override = self.methodology.phases.get(name)
        if override is None or override.weeks is None:
            return 0
        return override.weeks


def load_file(path: Path) -> LoadedMethodology:
    """Read one file once, hash its bytes, and validate what they hold, then the coach
    notes beside it, if any.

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
    problems.extend(uncitable(methodology.sources))
    if methodology.id != path.stem:
        problems.insert(0, Problem("id", NOT_THE_FILE_NAME))
    if problems:
        raise MethodologyError.of(path.name, problems)
    # Only once the base holds: a fault of the base would be the same fault in
    # every merged phase.
    fields: dict[str, Any] = {str(key): value for key, value in document.items()}
    phases, problems = merged_phases(fields, methodology)
    if problems:
        raise MethodologyError.of(path.name, problems)
    loaded = LoadedMethodology(
        methodology=methodology,
        sha256=sha256,
        file_name=path.name,
        phases=MappingProxyType(phases),
    )
    beside = notes_path(path)
    if not beside.is_file():
        return loaded
    # Only once the file holds: a note cites the ids of its sources.
    notes = read_notes(beside.read_bytes(), beside.name, [one.id for one in loaded.sources])
    return dataclasses.replace(loaded, notes=notes)


class Installed(Mapping[str, LoadedMethodology]):
    """The installed methodologies by id, in a stable order: by name, then by id."""

    def __init__(self, loaded: Iterable[LoadedMethodology]) -> None:
        ordered = sorted(loaded, key=lambda one: (one.methodology.name, one.methodology.id))
        self._by_id = {one.methodology.id: one for one in ordered}

    def __getitem__(self, methodology_id: str) -> LoadedMethodology:
        return self._by_id[methodology_id]

    def __iter__(self) -> Iterator[str]:
        return iter(self._by_id)

    def __len__(self) -> int:
        return len(self._by_id)


def load_installed(directory: Path) -> Installed:
    """Every methodology file of a directory, or MethodologyError with every problem.

    The files are read in the order of their names, and the problems of all of
    them are listed before anything is refused. Two files cannot hold the same
    id: an id is its file's name. Coach notes are read with the file they belong
    beside; notes with no such file are refused.
    """
    entries = (
        sorted(directory.iterdir(), key=lambda entry: entry.name) if directory.is_dir() else []
    )
    loaded: list[LoadedMethodology] = []
    lines: list[str] = []
    names = {entry.name for entry in entries if entry.is_file()}
    for entry in entries:
        if entry.name == README:
            continue
        belongs_to = methodology_of_notes(entry.name)
        if belongs_to is not None and entry.is_file():
            if belongs_to not in names:
                lines.extend(
                    MethodologyError.of(entry.name, [Problem("", NO_FILE_FOR_NOTES)]).lines
                )
            continue
        if entry.suffix == ".yml" and entry.is_file():
            lines.extend(MethodologyError.of(entry.name, [Problem("", NOT_YML)]).lines)
        elif entry.suffix != ".yaml" or not entry.is_file():
            lines.extend(MethodologyError.of(entry.name, [Problem("", NOT_A_FILE_OF_HERE)]).lines)
        else:
            try:
                loaded.append(load_file(entry))
            except MethodologyError as error:
                lines.extend(error.lines)
    if lines:
        raise MethodologyError(lines)
    if not loaded:
        raise MethodologyError.of(directory.name, [Problem("", NONE_INSTALLED)])
    return Installed(loaded)
