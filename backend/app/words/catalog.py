"""The catalogs: each text of the application in English, Portuguese and Spanish.

A catalog is a `.yaml` file, a list of entries with the keys `en`, `pt` and `es`. An
entry is found by its English. One whose English holds `{name}` placeholders is a
template: it words every finished English sentence that fits it, with the values put in.

Loading is strict. Every problem of every file is gathered before the catalogs are
refused, one line for each, naming the file and the entry, so one start shows them all.
"""

import re
from collections import Counter
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml
from yaml.nodes import MappingNode

from app.words.languages import DEFAULT, LANGUAGES, Language

# Where the application's own catalogs live: next to the code, so that the production
# image and the development mount both carry them.
CATALOGS_DIR = Path(__file__).parent / "catalogs"
README = "README.md"

NOT_A_FILE_OF_HERE = "only catalogs, ending in .yaml, and a README.md belong here"
NO_DIRECTORY = "there is no such directory of catalogs"
NOT_YAML = "the file is not YAML in UTF-8"
NOT_A_LIST = "the file is not a list of entries"
NOT_THE_KEYS = "an entry has exactly the keys en, pt and es"

_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
_DIGITS = re.compile(r"\d+")
# What stands between the texts of a list the application puts in a sentence.
_JOINT = "; "
# What a text folded in a YAML file ends in.
_LINE_BREAK = "\n"


@dataclass(frozen=True)
class Entry:
    """One text in the three languages; a template when it holds placeholders."""

    en: str
    pt: str
    es: str

    def text(self, language: Language) -> str:
        texts: dict[Language, str] = {"en": self.en, "pt": self.pt, "es": self.es}
        return texts[language]

    @property
    def is_template(self) -> bool:
        return _PLACEHOLDER.search(self.en) is not None


class CatalogError(Exception):
    """The catalogs cannot be used; one line for each problem."""

    def __init__(self, lines: Iterable[str]) -> None:
        self.lines = tuple(lines)
        super().__init__("\n".join(self.lines))


class Catalogs:
    """The entries of a directory of catalogs, in the order of its files and theirs."""

    def __init__(self, entries: Iterable[Entry]) -> None:
        self.entries = tuple(entries)
        self._finished = {one.en: one for one in self.entries if not one.is_template}
        self._templates = [(one, _fits(one.en)) for one in self.entries if one.is_template]

    def worded(self, text: str, language: Language) -> str:
        """An English text in a language, or as it came when no entry knows it.

        A value put in a template is worded too when it is exactly an entry's English,
        such as a weekday or a sport, or else a list of them, joined by "; ".

        A text no entry knows and that ends in no full stop is looked for once more with
        one: a sentence is one entry, and the application drops its last stop where the
        screen adds it. Its wording then goes without its last stop too.

        Line breaks at the end of a text are no part of what is looked for, and stand at
        the end of its wording: a text folded in a YAML file ends in one, and an entry
        may not.
        """
        if language == DEFAULT:
            return text
        said = text.rstrip(_LINE_BREAK)
        return self._worded(said, language) + text[len(said) :]

    def knows(self, text: str) -> bool:
        """Whether an English text has its translations: whether `worded` would find them."""
        said = text.rstrip(_LINE_BREAK)
        return self._found(said) is not None or self._found_with_a_stop(said) is not None

    def _worded(self, text: str, language: Language) -> str:
        """`worded`, of a text with no line break at its end."""
        found = self._found(text)
        if found is not None:
            return self._said(*found, language)
        closed = self._found_with_a_stop(text)
        if closed is not None:
            return self._said(*closed, language).removesuffix(".")
        return text

    def _found(self, text: str) -> tuple[Entry, dict[str, str]] | None:
        """The entry a text is, with no values, or else the template it fits, and its values."""
        finished = self._finished.get(text)
        return self._template_of(text) if finished is None else (finished, {})

    def _found_with_a_stop(self, text: str) -> tuple[Entry, dict[str, str]] | None:
        """What a text with no last full stop is once it has one. The stop must be the
        entry's own, never the end of a template's last value."""
        if text.endswith("."):
            return None
        found = self._found(f"{text}.")
        return found if found is not None and found[0].en.endswith(".") else None

    def _said(self, entry: Entry, values: dict[str, str], language: Language) -> str:
        # In one pass, so a value that holds braces is never read as a placeholder.
        return _PLACEHOLDER.sub(
            lambda name: self._value(values[name[1]], language), entry.text(language)
        )

    def _value(self, value: str, language: Language) -> str:
        entry = self._finished.get(value)
        listed = self._listed(value) if entry is None else (entry,)
        return value if listed is None else _JOINT.join(one.text(language) for one in listed)

    def _listed(self, value: str) -> tuple[Entry, ...] | None:
        """The entries whose English, joined by "; ", is the whole of a value. None when
        there are none, and when there are two such lists, since nothing says which.

        An entry may hold "; " itself, so neighbouring parts are tried as one.
        """
        parts = value.split(_JOINT)
        # The lists that the first parts can be, by how many parts: two are doubt enough.
        lists: list[list[tuple[Entry, ...]]] = [[()]]
        for end in range(1, len(parts) + 1):
            found = [
                (*before, entry)
                for start in range(end)
                if (entry := self._finished.get(_JOINT.join(parts[start:end]))) is not None
                for before in lists[start]
            ]
            lists.append(found[:2])
        return lists[-1][0] if len(lists[-1]) == 1 else None

    def _template_of(self, text: str) -> tuple[Entry, dict[str, str]] | None:
        """The one template a text fits, and its values. None too when it fits several:
        nothing says which is meant, and English is better than the wrong sentence."""
        found = [
            (entry, fit.groupdict())
            for entry, pattern in self._templates
            if (fit := pattern.fullmatch(text)) is not None
        ]
        return found[0] if len(found) == 1 else None


def _fits(template: str) -> re.Pattern[str]:
    """What a finished text must match to be a template's: a value is any text that is
    not empty, and a placeholder written twice stands for the same value."""
    written = ""
    seen: set[str] = set()
    # Split on its one group: the text between placeholders at even places, names at odd.
    for place, part in enumerate(_PLACEHOLDER.split(template)):
        if place % 2 == 0:
            written += re.escape(part)
        elif part in seen:
            written += f"(?P={part})"
        else:
            written += f"(?P<{part}>.+?)"
            seen.add(part)
    return re.compile(written, re.DOTALL)


# --- reading the files -----------------------------------------------------------------------


@dataclass(frozen=True)
class _Placed:
    """An entry that holds on its own, and where it stands."""

    where: str
    entry: Entry


class _Loader(yaml.SafeLoader):
    """PyYAML's safe loader, refusing a key written twice in one entry.

    YAML would keep the last and say nothing, so an entry that lost its dash would
    disappear into the one before it.
    """

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Hashable, object]:
        keys = Counter(str(key.value) for key, _ in node.value)
        twice = [key for key, times in keys.items() if times > 1]
        if twice:
            raise yaml.constructor.ConstructorError(
                None, None, f"the key {twice[0]} appears twice", node.start_mark
            )
        return super().construct_mapping(node, deep=deep)


def load_catalogs(directory: Path) -> Catalogs:
    """Every catalog of a directory, or CatalogError with every problem.

    A directory with no catalog is fine: then nothing is translated.
    """
    if not directory.is_dir():
        raise CatalogError([f"{directory.name}: {NO_DIRECTORY}"])
    placed: list[_Placed] = []
    lines: list[str] = []
    for file in sorted(directory.iterdir(), key=lambda one: one.name):
        if file.name == README and file.is_file():
            continue
        if file.suffix != ".yaml" or not file.is_file():
            lines.append(f"{file.name}: {NOT_A_FILE_OF_HERE}")
            continue
        entries, problems = _read(file)
        placed.extend(entries)
        lines.extend(problems)
    lines.extend(_problems_between(placed))
    if lines:
        raise CatalogError(lines)
    return Catalogs(one.entry for one in placed)


def _read(file: Path) -> tuple[list[_Placed], list[str]]:
    """The entries of a file that hold on their own, and a line for each problem."""
    try:
        # Built on SafeLoader: it constructs plain data only.
        parsed = yaml.load(file.read_bytes(), Loader=_Loader)  # noqa: S506
    except yaml.MarkedYAMLError as broken:
        mark = broken.problem_mark or broken.context_mark
        where = f"line {mark.line + 1}: " if mark is not None else ""
        return [], [f"{file.name}: {where}{broken.problem or NOT_YAML}"]
    except yaml.YAMLError:
        return [], [f"{file.name}: {NOT_YAML}"]
    if not isinstance(parsed, list):
        return [], [f"{file.name}: {NOT_A_LIST}"]

    placed: list[_Placed] = []
    lines: list[str] = []
    for number, item in enumerate(parsed, start=1):
        where = f"{file.name}: entry {number}"
        if not isinstance(item, dict) or set(item) != set(LANGUAGES):
            lines.append(f"{where}: {NOT_THE_KEYS}")
            continue
        problems = _problems_of(item)
        if problems:
            lines.extend(f"{where}: {problem}" for problem in problems)
        else:
            placed.append(_Placed(where, Entry(**item)))
    return placed, lines


def _problems_of(texts: dict[str, object]) -> list[str]:
    """What is wrong with one entry, looking at nothing but it."""
    problems = []
    written: dict[str, str] = {}
    for language in LANGUAGES:
        text = texts[language]
        if not isinstance(text, str):
            problems.append(f"{language} is not text")
        elif not text.strip():
            problems.append(f"{language} is blank")
        elif text != text.strip():
            problems.append(f"{language} has spaces at its ends")
        elif re.search(r"[{}]", _PLACEHOLDER.sub("", text)):
            problems.append(
                f"{language} has a brace that is not a placeholder: one is written "
                "{name}, in lower-case letters and underscores"
            )
        else:
            written[language] = text
    english = written.pop(DEFAULT, None)
    if english is None:
        return problems
    for other, text in written.items():
        if _placeholders(text) != _placeholders(english):
            problems.append(f"the placeholders of {other} are not those of en")
        if _digits(text) != _digits(english):
            problems.append(f"the digits of {other} are not those of en")
        if text.endswith(".") != english.endswith("."):
            problems.append(f"{other} and en do not both end with a full stop")
    return problems


def _placeholders(text: str) -> list[str]:
    return sorted(_PLACEHOLDER.findall(text))


def _digits(text: str) -> list[str]:
    """The runs of digits of a text, in no order. A placeholder's name holds none."""
    return sorted(_DIGITS.findall(text))


def _problems_between(placed: list[_Placed]) -> list[str]:
    """What is wrong between the entries of all the files: an English written twice, or
    twice but for its last full stop, and an English that another entry's template would
    take for its own."""
    lines = []
    first: dict[str, _Placed] = {}
    for one in placed:
        english = one.entry.en
        if english in first:
            lines.append(f"{one.where}: its en is that of {first[english].where} too")
            continue
        other = first.get(english[:-1] if english.endswith(".") else f"{english}.")
        if other is not None:
            lines.append(f"{one.where}: its en is that of {other.where} but for the last full stop")
        first[english] = one
    templates = [(one, _fits(one.entry.en)) for one in first.values() if one.entry.is_template]
    lines.extend(
        f"{one.where}: its en also fits the template of {template.where}"
        for one in first.values()
        for template, pattern in templates
        if template is not one and pattern.fullmatch(one.entry.en)
    )
    return lines
