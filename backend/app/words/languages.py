"""The languages the application speaks, and which one an `Accept-Language` header asks for.

Nothing here knows of a request or of a catalog, so any module may import this one.
The rest of `app.words` belongs to the door: `app/api` and `app/main.py`
(`tests/words/test_only_the_door.py`).
"""

import re
from typing import Final, Literal, get_args

# Brazilian Portuguese is `pt`; `es` is one neutral Spanish.
Language = Literal["en", "pt", "es"]

LANGUAGES: Final[tuple[Language, ...]] = get_args(Language)

# The language everything is written in, and the one used where nothing else is known.
DEFAULT: Final[Language] = "en"

# One item of the header (RFC 9110, 12.5.4): a language range such as `pt-BR` or `*`,
# and the weight it may have, 0 to 1 with at most three decimals.
_ITEM = re.compile(
    r"(?P<primary>[a-z]{1,8}|\*)(?:-[a-z0-9]{1,8})*"
    r"(?:[ \t]*;[ \t]*q=(?P<weight>0(?:\.[0-9]{0,3})?|1(?:\.0{0,3})?))?",
    re.IGNORECASE | re.ASCII,
)


def language_asked_for(header: str | None) -> Language:
    """The language of an `Accept-Language` header: of those the application speaks, the
    one with the highest weight, the first written among equals.

    A range counts by its primary subtag, so `pt-BR` is `pt`. A weight of 0 refuses a
    range. English when there is no header, when it names no language spoken here, and
    when any part of it is malformed.
    """
    best: Language = DEFAULT
    best_weight = 0.0
    for part in (header or "").split(","):
        item = part.strip(" \t")
        if not item:
            continue  # an empty item means nothing (RFC 9110, 5.6.1.2)
        read = _ITEM.fullmatch(item)
        if read is None:
            return DEFAULT
        weight = float(read["weight"] or 1)
        spoken = next((one for one in LANGUAGES if one == read["primary"].lower()), None)
        if spoken is not None and weight > best_weight:
            best, best_weight = spoken, weight
    return best
