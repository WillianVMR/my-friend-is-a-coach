"""The texts of step 9b of the languages: what each source of a methodology backs, the notes
Settings lists under "Backs:".

Made from the installed files through the application's own functions, as `methodologies.py`
is: a file that changes a text fails `test_real_catalogs.py` until its entry follows. A text
that is only field paths says the same in every language and is not listed.
"""

import re

from tests.words.methodologies import DETAILS

# A field path or an id as a file writes it: lower-case words joined by underscores or by
# points, or one after a point of its own, as in "zones.low and .high". Each word between
# points has two letters or more, so "e.g." is none.
_PATH = re.compile(r"(?<![\w.])\.?[a-z][a-z0-9_]+(?:\.[a-z][a-z0-9_]+)*(?!\w)")


def paths_in(text: str) -> list[str]:
    """The field paths and the ids of a text, in its order: what holds an underscore or a
    point between lower-case words."""
    return [one for one in _PATH.findall(text) if "_" in one or "." in one]


def is_only_paths(text: str) -> bool:
    """Whether a text holds no word of a language: no letter is left once its field paths
    and its ids are taken out."""
    left = _PATH.sub(lambda one: "" if paths_in(one[0]) else one[0], text)
    return not any(one.isalpha() for one in left)


SUPPORTS = tuple(dict.fromkeys(source.supports for detail in DETAILS for source in detail.sources))
ONLY_PATHS = tuple(one for one in SUPPORTS if is_only_paths(one))
SENTENCES = tuple(one for one in SUPPORTS if not is_only_paths(one))
