"""The sentences of step 11 of the languages: the coach's panel. How a turn ended, what the
coach's routes refuse, what the coach was reading, and what talking to it sends.

Built from the application's own constants, so that a new case, a new tool or a changed
sentence fails until it has words. What a refusal drops, the last full stop, is dropped here
too: an entry of a sentence that leaves only so has none.
"""

from app.api import coach
from app.chat import sentences
from app.chat.tools import TOOLS
from app.editing import store
from app.planner import written

# Two of the five ways a turn stops are said with one sentence.
ENDS = (*dict.fromkeys(sentences.STOPPED.values()), *sentences.FAILED.values())

# `coach.NOT_CONNECTED` is one of the ends above.
ROUTES = (
    coach.NO_SUCH_CONVERSATION,
    coach.TURN_RUNNING,
    coach.OTHER_MODEL,
    coach.INTERRUPTED,
    coach.NO_SUCH_DRAFT,
    coach.NEWER_DRAFT,
    coach.WORKOUT_GONE,
)

# A draft of the coach's that cannot be used: the editor's two, and the ten of a week it wrote.
EDITOR = tuple(one.removesuffix(".") for one in (store.WEEK_CHANGED, store.TRAINED))
WRITTEN = tuple(one.removesuffix(".") for one in written.SENTENCES.values())

LABELS = tuple(one.label for one in TOOLS.values())

# Settings' list, as the route answers it.
SENT = tuple(coach.sent_to_provider())

SENTENCES = (*ENDS, *ROUTES, coach.UNTITLED, *EDITOR, *WRITTEN, *LABELS, *SENT)

# --- with no words on purpose -----------------------------------------------------------------

# Said to the model alone, in the result of a tool.
TO_THE_MODEL = (
    sentences.UNKNOWN_TOOL,
    sentences.BAD_ARGUMENTS,
    sentences.TOOL_FAILED,
    sentences.NOT_RUN,
    sentences.ONE_BRIEF,
)
