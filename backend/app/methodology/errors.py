"""What is wrong with a methodology file, put into words (spec 9.1).

A file that fails stops the application at start-up, with a message that
points at the field. Each line of the message is the file's name, where in the
file, and what is wrong: `polarized_80_20.yaml: key_sessions.templates[1].steps[0].duration:
a duration is written with units, like 15m or 1h30m`. Where is a dotted path
to a field, or a line for what is wrong with the YAML itself.

A message holds nothing but those three, so it can be shown and logged as it
is. It never quotes a line of the file. A few give the numbers at fault, such
as `the targets sum to 1.05, not 1`. For a file that is not valid YAML, the
YAML parser's own description of what is wrong is kept, which may name the
character at fault, and the snippet of the file it would print is left out.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Self


@dataclass(frozen=True)
class Problem:
    """One thing wrong with a file. An empty `where` is the file as a whole."""

    where: str
    reason: str


def dotted(path: Iterable[str | int]) -> str:
    """A path to a field as a file reader writes it: `key_sessions.templates[1].id`."""
    written = ""
    for part in path:
        if isinstance(part, int):
            written += f"[{part}]"
        elif written:
            written += f".{part}"
        else:
            written = part
    return written


class MethodologyError(Exception):
    """One or more methodology files cannot be loaded; one line for each problem."""

    def __init__(self, lines: Sequence[str]) -> None:
        self.lines = tuple(lines)
        super().__init__("\n".join(self.lines))

    @classmethod
    def of(cls, file_name: str, problems: Iterable[Problem]) -> Self:
        return cls(
            [
                f"{file_name}: {problem.where}: {problem.reason}"
                if problem.where
                else f"{file_name}: {problem.reason}"
                for problem in problems
            ]
        )
