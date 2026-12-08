"""The coach's notes for a methodology, and their form (step C2 of the coach).

A methodology file `<id>.yaml` may have coach notes beside it, `<id>.coach.md`: prose
for the coach, written from the file's sources and reviewed by the athlete line by line
before it ships. The notes are sent to the model after its instructions. They are not
part of the file's hash, so a change of notes never costs a stored plan its file.

The form, checked when the file is loaded, every problem with its line:

- UTF-8 text.
- The first line is the record of the athlete's acceptance, exactly
  `<!-- Reviewed and accepted by the athlete on YYYY-MM-DD. -->`, with a real day. It
  is neither sent nor counted. Notes without it are refused, so nothing ships that the
  athlete did not review. No other HTML comment is allowed.
- After the record, every line that is not blank is a heading that starts with `## `,
  a list item that starts with `- `, or a paragraph. A paragraph and an item are each
  one line. The first line that is not blank is a heading.
- Every paragraph and every item ends with at least one citation: a source's id in
  square brackets, like `[seiler-2010]`, or `[file]` for the methodology file itself.
  Several at the end are separated by one space. A citation may also stand inside a
  line. An id that is neither one of the file's source ids nor `file` is refused.
- A square bracket opens nothing but a citation. No table, no bold, no code.
- At most `MOST_WORDS` words of the text that is sent.

Whether the numbers of the notes are ones the coach may state is checked by the chat
package, which knows what the coach is shown (`app.chat.notes`).
"""

import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.methodology.errors import MethodologyError, Problem

# What follows a methodology file's name without .yaml in the name of its notes.
SUFFIX = ".coach.md"

# What cites the methodology file itself.
FILE_CITATION = "file"

# The ceiling, in words split on white space, decided by the athlete on 2026-12-08: the
# notes go with every request after the instructions, so each word is paid for on every
# turn.
MOST_WORDS = 2500

# --- the fixed sentences of a refusal -----------------------------------------------------------

NOT_UTF8 = "the coach notes are not text in UTF-8"
NO_RECORD = (
    "the first line is the record of the athlete's acceptance, "
    "<!-- Reviewed and accepted by the athlete on YYYY-MM-DD. -->"
)
NOT_A_DAY = "the record of the athlete's acceptance does not name a real day"
NO_COMMENT = "no HTML comment is allowed after the record of the athlete's acceptance"
SAY_NOTHING = "the coach notes say nothing after the record of the athlete's acceptance"
FIRST_A_HEADING = "the first line after the record that is not blank is a heading, starting ## "
HEADING_LEVEL = "a heading starts with ## and a word, and no other level of heading is allowed"
INDENTED = "a line starts with no space: a paragraph and a list item are each one line"
LIST_ITEM = "a list item starts with - "
NO_CITATION = "a paragraph or a list item ends with at least one citation, like [file]"
STRAY_BRACKET = "a square bracket opens only a citation: no link and no footnote"
NO_TABLE = "a table is not allowed in the coach notes"
NO_BOLD = "bold is not allowed in the coach notes"
NO_CODE = "code is not allowed in the coach notes"


def unknown_source(source_id: str) -> str:
    return f"[{source_id}] is not the id of a source of the file, nor [{FILE_CITATION}]"


def too_long(words: int) -> str:
    return f"the coach notes have {words:,} words, more than {MOST_WORDS:,}"


# --- the form -----------------------------------------------------------------------------------

_RECORD = re.compile(r"<!-- Reviewed and accepted by the athlete on (\d{4}-\d{2}-\d{2})\. -->")
# Anything in square brackets that could be meant as a citation: lower case letters,
# digits and hyphens. Whether the id is one of the file's is checked apart.
CITATION = re.compile(r"\[([a-z0-9-]+)\]")
# One or more citations at the end of a line, one space before each.
_CITATIONS_AT_END = re.compile(r"(?<!\s)\s\[[a-z0-9-]+\](?: \[[a-z0-9-]+\])*$")
# What a reader would take for a list item that does not start with "- ".
_OTHER_LIST_ITEM = re.compile(r"(?:[*+]|\d+[.)])(?:\s|$)")


@dataclass(frozen=True)
class CoachNotes:
    """Notes that loaded: the text the coach is sent, and the day the athlete accepted them."""

    # The notes after the record, without the blank space around them.
    text: str
    accepted_on: date


def notes_path(methodology_path: Path) -> Path:
    """Where the notes of a methodology file are: beside it, named after it."""
    return methodology_path.with_name(notes_name(methodology_path.name))


def notes_name(methodology_file_name: str) -> str:
    """The name of a methodology file's notes: `made_up.coach.md` for `made_up.yaml`."""
    return methodology_file_name.removesuffix(".yaml") + SUFFIX


def methodology_of_notes(notes_name: str) -> str | None:
    """The name of the methodology file a notes file belongs beside, or None for a name
    that is not one of notes."""
    if not notes_name.endswith(SUFFIX) or notes_name == SUFFIX:
        return None
    return notes_name.removesuffix(SUFFIX) + ".yaml"


def read_notes(data: bytes, file_name: str, source_ids: Collection[str]) -> CoachNotes:
    """The notes a file holds, or MethodologyError with every problem, each with its line.

    `source_ids` are the ids of the methodology file's sources (`LoadedMethodology.sources`).
    """
    try:
        whole = data.decode("utf-8")
    except UnicodeDecodeError:
        raise MethodologyError.of(file_name, [Problem("", NOT_UTF8)]) from None
    record, _, rest = whole.partition("\n")
    problems: list[Problem] = []
    accepted_on = _accepted_on(record.rstrip("\r"), problems)
    text = rest.strip()
    if not text:
        problems.append(Problem("", SAY_NOTHING))
    problems.extend(_problems_of_lines(rest, source_ids))
    words = len(text.split())
    if words > MOST_WORDS:
        problems.append(Problem("", too_long(words)))
    if problems or accepted_on is None:
        raise MethodologyError.of(file_name, problems)
    return CoachNotes(text=text, accepted_on=accepted_on)


def _accepted_on(record: str, problems: list[Problem]) -> date | None:
    match = _RECORD.fullmatch(record)
    if match is None:
        problems.append(Problem("line 1", NO_RECORD))
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        problems.append(Problem("line 1", NOT_A_DAY))
        return None


def _problems_of_lines(rest: str, source_ids: Collection[str]) -> list[Problem]:
    """The problems of the lines after the record; the record is line 1."""
    known = {*source_ids, FILE_CITATION}
    problems: list[Problem] = []
    seen_heading = False
    for number, raw in enumerate(rest.split("\n"), start=2):
        line = raw.rstrip()
        if not line:
            continue
        where = f"line {number}"
        found = _marks(line)
        if line[0].isspace():
            found.append(INDENTED)
        elif line.startswith("#"):
            if not re.match(r"## \S", line):
                found.append(HEADING_LEVEL)
            seen_heading = True
        else:
            if not seen_heading:
                found.append(FIRST_A_HEADING)
                seen_heading = True
            if _OTHER_LIST_ITEM.match(line):
                found.append(LIST_ITEM)
            if not _CITATIONS_AT_END.search(line):
                found.append(NO_CITATION)
        found.extend(
            unknown_source(source_id)
            for source_id in CITATION.findall(line)
            if source_id not in known
        )
        problems.extend(Problem(where, reason) for reason in found)
    return problems


def _marks(line: str) -> list[str]:
    """What a line holds that the notes do not allow: a comment, a stray bracket, a table,
    bold or code."""
    found: list[str] = []
    if "<!--" in line or "-->" in line:
        found.append(NO_COMMENT)
    bare = CITATION.sub("", line)
    if "[" in bare or "]" in bare:
        found.append(STRAY_BRACKET)
    if "|" in line:
        found.append(NO_TABLE)
    if "**" in line:
        found.append(NO_BOLD)
    if "`" in line:
        found.append(NO_CODE)
    return found
