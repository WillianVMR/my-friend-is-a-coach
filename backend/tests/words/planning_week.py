"""The sentences of step 4 of the languages: what the server says on Planning's week and
when it publishes.

Each comes from the constant or the table that holds it, written as it is there, with its
last full stop when it has one: a refusal drops that stop and is the same sentence.
"""

from app.api import publish
from app.planner import bricks, doubles, focus, store
from app.planner.week import LIMITED_BY, limited_by_sentence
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

SENTENCES = tuple(dict.fromkeys((*WEEK, *PUBLISHING)))
