"""The sentences of step 6 of the languages: the rest of Planning. The editor of a week and
its history, "Adapt the rest of this week" and the weekly report.

Built from the application's own tables, so that a new case of one is listed here and fails
until it has words, unless it is named below as one with none.
"""

from app.adaptation import inweek
from app.api import adapt_week
from app.editing import commands, store

# The cases of a command that no route says: the builder's own sentence, or the coach's
# draft's, is said in place of two of them, and no route takes the command of the third.
COMMANDS_NEVER_SAID: tuple[commands.RefusalCase, ...] = (
    "week_not_made",
    "write_not_alone",
    "draft_not_written",
)

EDITOR = (
    *(one for case, one in commands.SENTENCES.items() if case not in COMMANDS_NEVER_SAID),
    store.NOT_GENERATED,
    store.FILE_CHANGED,
    store.NOT_AS_PREVIEWED,
)

ADAPT = (
    *inweek.CHANGE_SENTENCES.values(),
    *inweek.NOTE_SENTENCES.values(),
    inweek.NOTHING,
    inweek.AGAIN,
    adapt_week.NOT_THIS_WEEK,
)

SENTENCES = (*EDITOR, *ADAPT)
