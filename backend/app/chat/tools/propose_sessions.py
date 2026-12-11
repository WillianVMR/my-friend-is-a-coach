"""The tool `propose_sessions`: the coach writes sessions of the week Generate makes now
(spec 15; step C4 of the coach). Its models only, for now: the tool is not registered
and has no handler yet; another piece of step C4 adds them from these shapes.

The coach gives the structure of each session (day, start, sport, environment, title,
purpose, steps and repeats, each step's range of its anchor); the engine works out
every number (targets, lengths, loads, zones, category, key, reason) and the week's
warnings, and nothing is stored: the athlete uses the draft from the card the panel
shows, never the coach. One shape covers a whole new week (`remove_all` and every
session in `add`) and a single change (one id in `remove`, one session in `add`).

A draft that cannot be is answered as a result, never an error, so the coach reads
why and writes it again: `refused`, with its case, its fixed sentence and where it is
(`SessionsRefused`). Everything else a week rule finds is a warning of the draft.

Every length is in a field whose name ends in `_seconds`, as the number check reads
it. The arguments carry no bound in their schema: every range is judged in code.

The route that uses a draft mirrors the one that generates a brief's week
(`POST /api/v1/coach/conversations/{id}/drafts/{draft_id}/generate`):

    POST /api/v1/coach/conversations/{id}/sessions-drafts/{draft_id}/use
    takes:    no body
    answers:  200, a `Plan` (`app.api.plan.Plan`), as generate does
    refuses:  404 "There is no such conversation" / "There is no such draft";
              409 with a fixed sentence: generate's where they apply ("A newer draft
              replaced this one", no athlete, the week not the one Generate makes now,
              something missing, the week begun), and "The week changed since this
              draft. Ask the coach for a new one." when the week's sessions are not as
              the draft read them.

Only the newest draft of the conversation counts, and a week not yet made is generated
first in the same transaction.
"""

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.api.plan import SessionRepeat, SessionStep
from app.chat.tools.common import DoublePlace
from app.chat.tools.propose_brief import DraftSportSum
from app.chat.tools.week import WeekWarning
from app.methodology.schema import Category, Environment, Sport
from app.planner.model import Anchor, StepKind

# --- the arguments ----------------------------------------------------------------------------


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WrittenStep(_Closed):
    """A stretch of a session at one range of one anchor."""

    kind: StepKind = Field(description="warmup, work, recovery or cooldown.")
    seconds: int | None = Field(
        description=(
            "Its length in whole seconds, from 1 to 21600; null when `metres` is given."
            " Exactly one of the two."
        )
    )
    metres: int | None = Field(
        description=(
            "Its distance in whole metres, from 25 to 10000, for a swim step against css"
            " only; null when `seconds` is given."
        )
    )
    anchor: Anchor = Field(
        description=(
            "What the range is set against, one of its sport's: ftp or lthr for a ride,"
            " threshold_pace for a run, css for a swim. One anchor kind in a session."
        )
    )
    range: list[float] = Field(
        description=(
            "Two numbers, low then high, low at most high. Against ftp and lthr a share of"
            " the threshold (0.75 is 75%); against threshold_pace a share of threshold"
            " speed; against css seconds per 100 m added to CSS (negative is faster)."
        )
    )
    power_equivalent: list[float] | None = Field(
        description=(
            "Against lthr only, and required there: two shares of FTP, low then high, the"
            " power the range stands for, which the load is worked out from. Null for"
            " every other anchor."
        )
    )


class WrittenRepeat(_Closed):
    """Steps done `repeat` times over."""

    repeat: int = Field(description="How many times, a whole number from 2 to 60.")
    steps: list[WrittenStep] = Field(description="From 1 to 10 steps; no repeat inside a repeat.")


class WrittenSession(_Closed):
    """A session the coach writes. It has no template and no level: its key, category and
    reason are worked out by the engine."""

    day: date = Field(description="Its day, an ISO date (YYYY-MM-DD) inside the week.")
    start: str = Field(description='Its start, "HH:MM" on the athlete\'s own clock.')
    sport: Sport = Field(description="bike, run or swim.")
    environment: Environment = Field(
        description=(
            "Where it is done, one of its sport's: trainer or outdoor for a ride, treadmill"
            " or outdoor for a run, pool or open_water for a swim."
        )
    )
    title: str = Field(description="Its title, one line of 1 to 60 characters.")
    purpose: str = Field(
        description=(
            "Why this session, one line of 1 to 240 characters, shown on its page to the athlete."
        )
    )
    long: bool = Field(
        default=False, description="Whether it is the week's long session of its sport."
    )
    steps: list[WrittenStep | WrittenRepeat] = Field(
        description=(
            "From 1 to 30 items in the order they are done, each a step or a repeat. The"
            " whole session is at most 36000 seconds."
        )
    )


class ProposeSessionsArguments(_Closed):
    remove_all: bool = Field(
        description=(
            "Take away every session of the week that can be: a locked session and one of a"
            " day that has passed stay. For a whole new week."
        )
    )
    remove: list[uuid.UUID] = Field(
        description=(
            "The ids of the week's sessions to take away, as get_week gives them; empty"
            " with `remove_all`."
        )
    )
    add: list[WrittenSession] = Field(description="The sessions to add, in any order.")
    why: str = Field(
        description=(
            "Your reason for the draft, in plain words with no number; at most 500"
            " characters. It is stored with the change when the athlete uses it."
        )
    )


# --- the result -------------------------------------------------------------------------------

# Why a draft cannot be, each with its fixed sentence; a draft with one of them is
# refused whole.
RefusedCase = Literal[
    "not_a_shape",
    "no_threshold",
    "target_out_of_bounds",
    "outside_the_week",
    "past_day",
    "overlap",
    "no_such_session",
    "locked_session",
    "changes_nothing",
]


class SessionsRefused(BaseModel):
    """Why the engine refuses the draft: the case, its fixed sentence, and where."""

    case: RefusedCase
    sentence: str
    # Which session and field, as a path of the arguments (for example
    # "add[2].steps[0].range"), or the id of a session to remove; null for a case of
    # the whole draft, such as `changes_nothing`.
    where: str | None


class SessionsDraftSession(BaseModel):
    """A session of the week as it would stand: one that stays, or one the draft adds."""

    # The stored session's id; null for one the draft adds.
    id: uuid.UUID | None
    day: date
    # "HH:MM" on the athlete's own clock.
    start: str
    length_seconds: int
    title: str
    sport: Sport
    environment: Environment
    key: bool
    # The index of its template's level, from 0; null for a template without levels
    # and for a written session.
    level: int | None
    load: float
    # Why it is in its week, in its sentence.
    reason: str
    # The kind of brick it is a leg of, its place from 1 and how many legs; null for none.
    brick_kind: str | None
    brick_leg: int | None
    brick_legs: int | None
    # Its place among a double threshold day's two sessions; null for none.
    double: DoublePlace | None
    # Whether the coach wrote it (no template).
    written: bool
    # The coach's purpose; null unless written.
    purpose: str | None
    # The highest zone a work step reaches, by the zone model W-DIST reads.
    category: Category
    # In the order they are done, a repeat once with its count, the targets as the
    # engine worked them out (the session page's steps).
    steps: list[SessionStep | SessionRepeat]


class SessionsRemoved(BaseModel):
    """A session of the week the draft takes away."""

    id: uuid.UUID
    day: date
    title: str


class SessionsDraft(BaseModel):
    """The week as the draft would leave it, with its numbers and warnings."""

    # By day, then start.
    removed: list[SessionsRemoved]
    # By day, then start: the sessions that stay and those added.
    sessions: list[SessionsDraftSession]
    # The rules the week as it would stand breaks, as get_week gives them.
    warnings: list[WeekWarning]
    target_load: float
    # The sum of its sessions' loads and of their lengths, of those that stand.
    load: float
    planned_seconds: int
    # Each of the plan's sports, in the order bike, run, swim.
    by_sport: list[DraftSportSum]


class ProposeSessionsResult(BaseModel):
    # The week Generate makes now, Monday to Sunday.
    week_start: date
    week_end: date
    # The coach's reason, trimmed.
    why: str
    # Why the engine refuses the draft; null when it is a draft. Change it and draft again.
    refused: SessionsRefused | None
    # Null when refused.
    draft: SessionsDraft | None
