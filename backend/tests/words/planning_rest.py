"""The sentences of step 6 of the languages: the rest of Planning. The editor of a week and
its history, "Adapt the rest of this week" and the weekly report.

Built from the application's own tables, so that a new case of one is listed here and fails
until it has words, unless it is named below as one with none.
"""

from app.adaptation import inweek, weekly
from app.api import adapt_week, adaptation, coach
from app.editing import commands, store
from app.planner import written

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

# Two of the report's rules had their words in step 4, with the brief
# (`tests.words.planning_week`), and a report never holds the rule of no proposal.
_IN_AN_EARLIER_STEP = (weekly.BASIS_SENTENCES["raise_held"], weekly.LEVEL_SENTENCES["advances"])

REPORT = (
    *(one for one in weekly.BASIS_SENTENCES.values() if one not in _IN_AN_EARLIER_STEP),
    *(one for one in weekly.LEVEL_SENTENCES.values() if one not in _IN_AN_EARLIER_STEP),
    weekly.COUNTS_SENTENCE,
    *(one for rule, one in weekly.PROPOSAL_SENTENCES.items() if rule != "no_proposal"),
    weekly.PACE_PROPOSAL_SENTENCE,
    weekly.CSS_PROPOSAL_SENTENCE,
    adaptation.NO_REPORT,
    adaptation.NOT_A_MONDAY,
    *adaptation.PLANNING_NOTHING.values(),
    *adaptation.PLANNING_NEXT.values(),
)

SENTENCES = (*EDITOR, *ADAPT, *REPORT)

# --- with no words on purpose -----------------------------------------------------------------

# No route answers these: they stay inside the server.
NEVER_LEAVE = (
    *(commands.SENTENCES[case] for case in COMMANDS_NEVER_SAID),
    weekly.PROPOSAL_SENTENCES["no_proposal"],
    *weekly.LOAD_UNJUDGED.values(),
    *weekly.OUTCOME_SENTENCES.values(),
)

# These leave from the conversation alone, where a draft of the coach's is used: they get
# their words with the conversation's own.
OF_THE_COACHS_DRAFTS = (
    store.WEEK_CHANGED,
    store.TRAINED,
    *written.SENTENCES.values(),
    coach.NEWER_DRAFT,
)
