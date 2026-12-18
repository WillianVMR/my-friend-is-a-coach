"""Adapt the rest of this week (spec 13.2; step 8 of stage 4).

Pure: no database, no clock, no I/O. Asked from a button on Planning, the rules look
at the week under way and propose one change through the editor's commands, which
the athlete previews and confirms; no job changes a week under way by itself
(decided on 2026-12-15).

The picks are the athlete's, made with the step's plan on 2026-12-18; the rulings are
the checker's, approved with it. Every rule, every change it proposes and every note
it gives has an id from a closed list here, with one fixed sentence beside it. A
sentence holds no number worked out from the athlete's data; the facts are fields.

The three rules, tried in this order, the first that proposes a change answering
(ruling 1):

1. `closed_day`: a session stands, from today on, on a day with no window; the week
   is made again around what is kept.
2. `red_readiness`: readiness is red; the next key session, today's or tomorrow's,
   moves 24 to 48 hours later, or becomes an easy session of the same sport and
   length (pick 1a).
3. `key_not_done`: a key session of a day before today was not done (pick 2a); one
   is made up in the week, on a free day or in the place of an easy session.
"""

from collections.abc import Mapping
from typing import Literal

# The rules, in the order they are tried (ruling 1).
Rule = Literal["closed_day", "red_readiness", "key_not_done"]
RULES: tuple[Rule, ...] = ("closed_day", "red_readiness", "key_not_done")

# The change a rule proposes, each with the sentence the change is stored with as its
# reason (`plan_change.why`, ruling 9).
Change = Literal["make_again", "move_key", "ease_key", "add_missed", "replace_easy"]
CHANGE_RULE: Mapping[Change, Rule] = {
    "make_again": "closed_day",
    "move_key": "red_readiness",
    "ease_key": "red_readiness",
    "add_missed": "key_not_done",
    "replace_easy": "key_not_done",
}
CHANGE_SENTENCES: Mapping[Change, str] = {
    "make_again": (
        "Sessions stand on days you have no window, so the rest of the week is made again"
        " around what you keep."
    ),
    "move_key": "Readiness is red, so the next key session moves later in the week.",
    "ease_key": (
        "Readiness is red and the next key session cannot move, so it becomes an easy"
        " session of the same sport and length."
    ),
    "add_missed": "A key session was not done, so it is made up on a free day later in the week.",
    "replace_easy": (
        "A key session was not done, so it takes the place of an easy session later in the week."
    ),
}

# What a rule found: the sessions it speaks of, and what it leaves as it is.
Note = Literal[
    "on_closed_day",
    "locked_on_closed_day",
    "trained_on_closed_day",
    "red_next_key",
    "red_key_locked",
    "red_key_trained",
    "red_key_written",
    "red_key_stays",
    "red_no_key",
    "not_done",
    "not_done_one_a_week",
    "not_done_made_up",
    "not_done_no_day",
    "not_done_written",
]
NOTE_RULE: Mapping[Note, Rule] = {
    "on_closed_day": "closed_day",
    "locked_on_closed_day": "closed_day",
    "trained_on_closed_day": "closed_day",
    "red_next_key": "red_readiness",
    "red_key_locked": "red_readiness",
    "red_key_trained": "red_readiness",
    "red_key_written": "red_readiness",
    "red_key_stays": "red_readiness",
    "red_no_key": "red_readiness",
    "not_done": "key_not_done",
    "not_done_one_a_week": "key_not_done",
    "not_done_made_up": "key_not_done",
    "not_done_no_day": "key_not_done",
    "not_done_written": "key_not_done",
}
NOTE_SENTENCES: Mapping[Note, str] = {
    "on_closed_day": "This session stands on a day you have no window.",
    "locked_on_closed_day": "This session is locked, so it stays on a day you have no window.",
    "trained_on_closed_day": (
        "This session was already trained, so it stays on a day you have no window."
    ),
    "red_next_key": "Readiness is red and this is the next key session.",
    "red_key_locked": "This key session is locked, so it is left as it is.",
    "red_key_trained": "This key session was already trained, so it is left as it is.",
    "red_key_written": (
        "The coach wrote this key session and it cannot move, so it is left as it is."
    ),
    "red_key_stays": (
        "This key session can neither move nor become an easy session, so it is left as it is."
    ),
    "red_no_key": "Readiness is red, and no key session is planned for today or tomorrow.",
    "not_done": "This key session was not done.",
    "not_done_one_a_week": "Another key session is made up this week, so this one is dropped.",
    "not_done_made_up": "A key session was already made up this week, so this one is dropped.",
    "not_done_no_day": "No day left this week can take this key session, so it is dropped.",
    "not_done_written": "The coach wrote this key session, so it is not made up and is dropped.",
}

# Said when no rule proposes a change.
NOTHING = "Nothing in this week needs adapting now."
# Said when a rule after the one that answered would change something too.
AGAIN = "Something else was found: apply this change, then adapt the week again."
