"""The numbers of a methodology's coach notes (step C2 of the coach).

Every number of the coach's instructions supports the same number in a reply
(`app.chat.numbers`), and the notes are sent as part of them. So a number written in the
notes is one the coach may say with no warning. The rule that keeps that honest
(decisions D1 and D2): a number may stand in the notes only if the number check finds it
in what `get_methodology` returns for that file. The citations are taken out first, since
the year in an id is not a number of the notes; then the text is read as a reply is read,
against what the tool's answer alone supports. So a share may be written as a percent and
seconds as minutes, as in a reply.

A small number such as 2 is supported by any 2 of the tool's answer, whatever it
measures: the athlete's review of the notes covers that.

Checked when the application starts (`app.main.create_app`): the form of the notes is the
loader's, and the methodology package does not import this one.
"""

from collections.abc import Mapping

from app.chat.numbers import Support, unsupported
from app.chat.tools.methodology import methodology_result
from app.methodology.errors import MethodologyError, Problem
from app.methodology.loader import LoadedMethodology
from app.methodology.notes import CITATION, notes_name

# The fixed sentence of a refusal; the numbers at fault follow it.
NOT_IN_THE_FILE = "the coach notes state numbers that get_methodology does not give for the file"


def unsupported_in_notes(loaded: LoadedMethodology) -> tuple[str, ...]:
    """The numbers of a file's coach notes that the tool's answer for it does not support,
    as written, in their order, each once; nothing for a file with no notes."""
    if loaded.notes is None:
        return ()
    support = Support()
    support.add_result(methodology_result(loaded).model_dump_json())
    return unsupported(CITATION.sub("", loaded.notes.text), support)


def check_notes(installed: Mapping[str, LoadedMethodology]) -> None:
    """Refuse the installed methodologies when any notes state a number the tool does not
    give: MethodologyError naming each notes file and its numbers, every file's at once."""
    lines: list[str] = []
    for loaded in sorted(installed.values(), key=lambda one: one.file_name):
        found = unsupported_in_notes(loaded)
        if found:
            name = notes_name(loaded.file_name)
            reason = f"{NOT_IN_THE_FILE}: {', '.join(found)}"
            lines.extend(MethodologyError.of(name, [Problem("", reason)]).lines)
    if lines:
        raise MethodologyError(lines)
