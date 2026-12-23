"""The sentences of step 5 of the languages: the rules a week can break, and what is in the
way of a week refused.

Built from the validator's own tables, by what an invariant is about: those of a week, a day,
a session and a step are the ones a week breaks. Those of the outline (a block, the plan) are
never said, so they have no words, on purpose (ruling 46 of the languages).
"""

from app.planner.plan import refusal_text
from app.planner.week import SENTENCES as REFUSED
from app.planner.week import Refusal
from app.validation.violation import CASES, INVARIANTS

OUTLINE_SCOPES = {"block", "plan"}
OUTLINE_IDS = {one.id for one in INVARIANTS if one.scope in OUTLINE_SCOPES}

OF_A_WEEK = tuple(one for one in INVARIANTS if one.id not in OUTLINE_IDS)

# Written as in the table, each once: two cases may share a sentence.
RULES = tuple(dict.fromkeys(one.sentence for one in CASES if one.invariant not in OUTLINE_IDS))
CHECKS = tuple(one.check for one in OF_A_WEEK)

# A week refused with every check in its way, in the table's order: the one template.
EVERY_CHECK_IN_THE_WAY = refusal_text(
    Refusal("no_week_passes", REFUSED["no_week_passes"], tuple(one.id for one in OF_A_WEEK))
)

SENTENCES = (*RULES, *CHECKS, EVERY_CHECK_IN_THE_WAY)

# With no words: no code of the application says them.
OF_THE_OUTLINE = (
    *dict.fromkeys(one.sentence for one in CASES if one.invariant in OUTLINE_IDS),
    *(one.check for one in INVARIANTS if one.id in OUTLINE_IDS),
)
