"""The id each source of a methodology file is cited by (step C2 of the coach).

The coach's notes cite a file's sources by a short id, like `seiler-2010`. The id is
worked out from the source's author and year when the file is loaded, never written in
the file: a plan remembers the hash of its file's bytes, so a file that changed by a
byte for its ids would cost every stored plan its target.

The rule: the first author's family name, a hyphen, then the year, or `nd` for a source
with no year. The family name is the author's text up to its first space or comma, in
lower case, folded to the ASCII letters `a` to `z`, with anything else dropped
(`Rønnestad` gives `ronnestad`). Where two or more sources of one file would share an
id, each of them takes a letter after it, `a`, `b` and so on in the file's order, then
`aa`, `ab` past `z`. The ids of one file are worked out together, so they are all
different by construction.
"""

import re
import string
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.methodology.errors import Problem
from app.methodology.schema import Source

# The fixed sentence for a source whose author folds to no letter at all.
NO_FAMILY_NAME = "the first author's family name has no letter from a to z, so it cannot be cited"

# Latin letters that Unicode does not split into a letter and its accent, written as
# the ASCII letters a reader would put in their place.
_SPELLED_OUT = str.maketrans(
    {
        "ø": "o",
        "æ": "ae",
        "œ": "oe",
        "ß": "ss",
        "ł": "l",
        "đ": "d",
        "ð": "d",
        "þ": "th",
        "\u0131": "i",  # the dotless i
    }
)
_FIRST_WORD = re.compile(r"[^\s,]*")


@dataclass(frozen=True)
class CitedSource:
    """A source of a loaded file, with the id a note cites it by."""

    id: str
    source: Source


def family_name(author: str) -> str:
    """The first author's family name as an id holds it; empty when no letter is left."""
    first = _FIRST_WORD.match(author.strip())
    word = first.group() if first is not None else ""
    folded = unicodedata.normalize("NFKD", word.lower().translate(_SPELLED_OUT))
    return "".join(letter for letter in folded if letter in string.ascii_lowercase)


def source_ids(sources: Sequence[tuple[str, int | None]]) -> tuple[str, ...]:
    """The id of each source, given as its author and year, in the same order.

    Raises ValueError for a source with no family name: the loader refuses such a file
    first (`uncitable`).
    """
    bare: list[str] = []
    for author, year in sources:
        name = family_name(author)
        if not name:
            raise ValueError(f"a source by {author!r} has no family name")
        bare.append(f"{name}-{'nd' if year is None else year}")
    shared = Counter(bare)
    seen: Counter[str] = Counter()
    ids: list[str] = []
    for one in bare:
        if shared[one] == 1:
            ids.append(one)
        else:
            ids.append(one + _letters(seen[one]))
            seen[one] += 1
    return tuple(ids)


def cited(sources: Sequence[Source]) -> tuple[CitedSource, ...]:
    """Each source of a file with its id, in the file's order."""
    ids = source_ids([(source.author, source.year) for source in sources])
    return tuple(
        CitedSource(id=id_, source=source) for id_, source in zip(ids, sources, strict=True)
    )


def uncitable(sources: Sequence[Source]) -> list[Problem]:
    """A problem for each source whose author folds to no letter."""
    return [
        Problem(f"sources[{index}].author", NO_FAMILY_NAME)
        for index, source in enumerate(sources)
        if not family_name(source.author)
    ]


def _letters(index: int) -> str:
    """`a` for 0, `b` for 1, ..., `z` for 25, then `aa`, `ab`, as columns are named."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = string.ascii_lowercase[rest] + letters
    return letters
