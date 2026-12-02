"""Durations as a methodology file writes them (spec 9.2).

A duration is text with units: hours, minutes and seconds, in that order, each
at most once and each a whole number, with nothing between them. `15m`,
`1h30m`, `3m30s` and `2h` are durations; `90m` is one too, an hour and a half.
A bare number is not: a file that says `15` could mean minutes or seconds, and
YAML reads `1:30` as the number 90.
"""

import re

# ASCII digits only: `\d` would take any digit Unicode knows. A number has no
# leading zero, but a part may be a single 0.
_NUMBER = r"(0|[1-9][0-9]*)"
_DURATION = re.compile(rf"(?:{_NUMBER}h)?(?:{_NUMBER}m)?(?:{_NUMBER}s)?")

SECONDS_IN = {"h": 3600, "m": 60, "s": 1}

WRITTEN_WITH_UNITS = "a duration is written with units, like 15m or 1h30m"
NOT_A_DURATION = (
    "a duration is whole hours, minutes and seconds in that order, with no spaces, "
    "like 15m, 1h30m or 3m30s"
)
NOT_LONGER_THAN_ZERO = "a duration is longer than zero"


def parse_duration(text: str) -> int:
    """The number of seconds a duration stands for.

    Raises ValueError, with a sentence that holds nothing of the text, when the
    text is not a duration or comes to zero.
    """
    match = _DURATION.fullmatch(text)
    if text == "" or match is None:
        raise ValueError(NOT_A_DURATION)
    hours, minutes, seconds = (int(part) if part else 0 for part in match.groups())
    total = hours * SECONDS_IN["h"] + minutes * SECONDS_IN["m"] + seconds * SECONDS_IN["s"]
    if total == 0:
        raise ValueError(NOT_LONGER_THAN_ZERO)
    return total
