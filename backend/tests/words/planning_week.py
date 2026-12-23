"""The sentences of step 4 of the languages: what the server says on Planning's week, on
Generate, the week's brief, the outline and "Made from", and when it publishes.

Each comes from the constant or the table that holds it, written as it is there, with its
last full stop when it has one: a refusal drops that stop and is the same sentence. Some
stand in two tables or two modules and are one sentence here.
"""

from app.adaptation import weekly
from app.api import plan, publish
from app.planner import bricks, brief, doubles, focus, ready, store
from app.planner.plan import NOTHING_FITS_SENTENCE
from app.planner.week import LIMITED_BY, limited_by_sentence
from app.planner.week import SENTENCES as REFUSED
from app.publishing import decide_race

# What stopped the week's load, by case, for a week of each sport and for one of several.
LIMITS = tuple(
    limited_by_sentence(case, sports)
    for sports in (("bike",), ("run",), ("swim",), ("bike", "run"))
    for case in LIMITED_BY
)

WEEK = (
    *LIMITS,
    bricks.LEFT_OUT,
    bricks.LEFT_OUT_FOR_AN_EVENT,
    doubles.LEFT_OUT,
    focus.TEST_LEFT_OUT,
    focus.TEST_IN_LAST_WEEKS,
    store.NOT_MEANT_FOR_GOAL,
)

PUBLISHING = (
    publish.WRITES_OFF,
    publish.ALREADY_RUNNING,
    publish.CANNOT_SEND,
    decide_race.CANNOT_LEG,
)

# Never said alone: what stood in the way follows it, in the words of the rules a week
# breaks, so it has no entry and is said in English, whole (ruling 29 of the languages).
NO_ENTRY = REFUSED["no_week_passes"]

GENERATE = (
    *ready.MISSING.values(),
    *(sentence for sentence in REFUSED.values() if sentence != NO_ENTRY),
    NOTHING_FITS_SENTENCE,
    store.ALREADY_PLANNED,
    store.NOT_THE_WEEK,
    store.NOT_THE_REPORT,
    store.ALREADY_BEGUN,
    store.HOLDS_LOCKED,
    # The two rules that change a week, the only ones "Made from" says.
    weekly.BASIS_SENTENCES["raise_held"],
    weekly.LEVEL_SENTENCES["advances"],
)

BRIEF = (
    plan.DAY_WITHOUT_SPORT,
    plan.NOT_A_BRIEF,
    plan.WHY_TOO_LONG,
    *brief.SENTENCES.values(),
)

SENTENCES = tuple(dict.fromkeys((*WEEK, *PUBLISHING, *GENERATE, *BRIEF)))
