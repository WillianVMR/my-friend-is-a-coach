"""Check the coach's model provider with real questions (steps C1 to C4 of the coach, and
steps 9 and 10 of stage 4).

    docker compose exec backend python -m app.chat.check
    docker compose exec backend python -m app.chat.check --sessions
    docker compose exec backend python -m app.chat.check --changes
    docker compose exec backend python -m app.chat.check --report
    docker compose exec backend python -m app.chat.check --activity

Needs COACH_PROVIDER and its key. It builds the provider from the settings, as
the application does, and asks it three made-up questions, one after the other.

The first question has short instructions of its own and one made-up tool,
`get_fixed_number`, which reads nothing and always gives `{"number": 42}`.
The definitions of every real tool of the coach are sent beside it, so the
provider is shown every schema the coach sends; the instructions say to call
only the made-up one. When the model calls a tool, the command answers it and
asks once more, sending the first answer back as the provider gave it, as the
loop does. So it shows that the request is accepted, that the answer is
streamed and that a tool call arrives complete. At most two calls, each held to
2,000 output tokens. Its answer may hold no thinking at all.

The second question is asked only when the first held. It is sent the coach's
real instructions, with the coach notes of the first installed methodology that
has notes (none is a case of its own: the instructions alone), and one made-up
tool of its own, `get_made_up_week`, which reads nothing and always gives the
same invented week, beside the real tools' definitions. The question says it is
a check with invented data, sets a small puzzle about invented riders that
takes some reasoning, and asks for the made-up tool and a two-sentence answer:
the puzzle's answer and a fact of the tool's result. The puzzle is there to make
the model think before it calls the tool. At most two calls, each held to the
application's own ceiling of output tokens, with the effort, the fallback and
the thinking the settings give, as in a turn. Besides what the first question
prints, it prints for each call when its first event came, its longest silence
between two events, its wall time and its count of events; how many thinking
blocks the first answer carried, when the provider can tell; whether an answer
with thinking was accepted when sent back, or that this run did not show it;
and whether the final text holds the puzzle's answer and the fact. It holds when
both calls were accepted, a tool call arrived and the last answer ended with
text. A wrong answer, a real tool called or no thinking are printed and fail
nothing: they are observations.

The third question is asked only when the second held. It shows that a model
given the real instructions can draft a week's brief that the tool's own schema
accepts, and how many calls and how long a draft takes. It is sent the same
instructions as the second question, with the same notes, and the real tools'
definitions alone, no made-up tool. Two real tools are answered by the command
with made-up results, and nothing is run: `get_brief_options` always with the
same invented week of one sport (`MADE_UP_OPTIONS`); `propose_brief`, for the
first call of it in an answer, when its arguments validate strictly against the
tool's own arguments model, always with the same invented week built
(`MADE_UP_DRAFT`), whatever it asked. Both are built from the tools' own result
models. A draft whose arguments do not validate is answered with the loop's
sentence for arguments that do not match the schema, and a second draft in one
answer with the loop's "One brief at a time". The question says it is a check
with invented data and asks for a draft of the brief of the week Generate makes
now that sets the load and one key session, reading first what the brief may
set. At most four calls (the options, the draft, one more try when the first
draft's arguments did not validate, and the final text), each held to the
application's own ceiling of output tokens, with the effort, the fallback and
the thinking the settings give, each answer sent back as the provider gave it.
For each call it prints what the second question prints for a call, its
thinking blocks aside; then how many calls were made; how many drafts; and,
when there was one, whether `get_brief_options` was answered in an answer
before the first draft's, whether the first and the last draft's arguments
validated, which parts the last draft set (each part's name and yes or no,
never its value), whether its reason, trimmed, holds a number as the number
check reads one and how many characters it has; and whether a tool was called
twice in one answer. It holds when every call was accepted, the model called
`propose_brief` at least once, the arguments of its last call validate and the
last answer ended with text. A draft before the options, a reason with a number
or a real tool called are printed and fail nothing: they are observations.

With `--sessions` the first question is asked, and when it held the sessions question in
place of the second and the third (step C4 of the coach). It shows that a model given the
real instructions writes the sessions of a week that the tool's own engine accepts. It is
sent the instructions of the third question and the real tools' definitions, and a
question that says it is a check with invented data and quotes the athlete: "sessions
every day I can train". `get_week` is answered with a made-up empty week
(`MADE_UP_WEEK_READ`), `get_brief_options` with the third question's made-up options,
whose days and windows are the days the made-up athlete can train, and the first
`propose_sessions` of an answer is judged as the tool judges it, by its own code
(`reason_refusal`, `written_of`, `judged`), on a made-up week held in memory
(`sessions_week`): nothing in it, the options' windows, a rider's made-up thresholds and
the build phase of the methodology whose notes the instructions hold. At most seven calls.
It prints, besides each call's lines: how many calls; whether `propose_sessions` was
called; how many drafts; how many were refused before one stood, by the schema, by the
reason or by the engine's case; whether one stood, and of the last that stood how many
sessions on how many days and its warnings counted by rule; the tokens and seconds of all
calls; whether every number of the reply is supported, as a turn's are checked; and
whether a tool was called twice in one answer. It holds when every call was accepted, a
draft stood and the last answer ended with text. A draft for the week under way
(`week` `under_way`) is answered as the tool answers it on a Friday, whose week was never
made: refused with `NOT_PLANNED`.

When the sessions question held, the question of the week under way is asked (decided by
the athlete on 2026-12-15). It shows that a model given the real instructions changes a
session of the week under way through `propose_sessions` with `week` `under_way`. It is
sent the same instructions and tools, and a question that says it is a check with
invented data and quotes the athlete asking to shorten their run of this Friday to 15
minutes. The made-up week is planned and under way: today is its Wednesday, and it holds
five sessions the coach wrote, each with a made-up id, two of them on the days before
today and a run on the Friday (`under_way_week`), on a rider's and a runner's made-up
thresholds. `get_week` is answered with that week (`under_way_week_read`), whatever day
it asked. The first `propose_sessions` of an answer is judged by the tool's own code on
that week when it asks for the week under way, and on the made-up coming week, empty
and never made, when it asks for the week Generate makes. At most six calls. It prints,
besides each call's lines: how many calls; whether `propose_sessions` was called; how
many drafts, by the week asked; how many were refused or asked for the coming week
before one for the week under way stood, by outcome; whether the last draft that stood
is for the week under way, and if so whether Friday's run in it is 15 minutes long and
whether every session of the days before today is as it was; the tokens and seconds;
whether the reply's numbers are supported; and whether a tool was called twice in one
answer. It holds when every call was accepted, the last draft that stood is for the week
under way, Friday's run in it is 15 minutes long, no session of a day before today
changed in it, and the last answer ended with text.

With `--changes` the first question is asked, and when it held the changes question (step 9
of stage 4, "the coach asks the editor"). It shows that a model given the real instructions
turns a request in plain language into the editor's commands through `propose_changes`. It
is sent the instructions of the sessions question and the real tools' definitions, and a
question that says it is a check with invented data and quotes the athlete: "Move
Thursday's intervals to Saturday." The made-up week is planned and has not begun: today is
the Friday before it, and it holds five sessions the coach wrote, each with a made-up id,
threshold intervals on the Thursday and nothing on the Saturday (`changes_week`), on a
rider's and a runner's made-up thresholds. `get_week` is answered with that week
(`under_way_week_read`), whatever day it asked. The first draft of an answer, of
`propose_changes`, is judged by the tool's own code (`reason_refusal`, `commands_of`,
`judged_changes`) on that week; one for another week is refused as the editor refuses a
week not generated. At most six calls. It prints, besides each call's lines: how many
calls; whether `propose_changes` was called; how many drafts; how many were refused before
one stood, by outcome (the schema, the reason, the week, the editor); whether one stood, and
of the last that stood how many commands of each type it holds and whether it moves
Thursday's intervals to the Saturday; the tokens and seconds; whether the reply's numbers
are supported; and whether a tool was called twice in one answer. It holds when every call
was accepted, the last draft that stood holds a `move_session` of Thursday's intervals to
the Saturday, and the last answer ended with text.

With `--report` the first question is asked, and when it held the report question (step 10
of stage 4, "the coach reads the report"). It shows that a model given the real
instructions reads the weekly report through `get_adaptation_report` and answers from it.
It is sent the instructions of the sessions question and the real tools' definitions, and
a question that says it is a check with invented data and quotes the athlete: "How did
last week go?" Every call of `get_adaptation_report` is answered, whatever week it asked,
with a made-up report built from the tool's own result model (`MADE_UP_REPORT`): a week
of 360 done of a target of 300, a ratio of 1.2 and so above, a key session done as
planned, a ride exceeded, a run missed, a ride no session planned, the basis rule that
holds the raise and a key template that advances from its level 1 to 2, each change with
its rule's own sentence. At most four calls. It prints, besides each call's lines: how
many calls; whether `get_adaptation_report` was called; the tokens and seconds; whether
every number of the reply is supported, as a turn's are checked, the ratio's percent
among them; and whether a tool was called twice in one answer. It holds when every call
was accepted, the report was read and the last answer ended with text.

With `--activity` the first question is asked, and when it held the activity question (pull
request 4 of the check-in). It shows that a model given the real instructions reads a workout
the athlete attached through `get_activity` and takes what the athlete said of it. It is sent
the instructions of the sessions question and the real tools' definitions, and one user
message that opens with the application's own line for an attached workout (`about_line`), of
a made-up ride, says it is a check with invented data and quotes the athlete: "How did this
one go, and how did I feel?" Every call of `get_activity` is answered, whatever activity it
asked, with a made-up ride built from the tool's own result model (`MADE_UP_ACTIVITY`), whose
check-in holds an effort of 9, the feel `weak` and two reasons. At most four calls. It prints,
besides each call's lines: how many calls; whether `get_activity` was called; the tokens and
seconds; whether every number of the reply is supported, as a turn's are checked; whether the
reply says the effort, as a number of its own; and whether a tool was called twice in one
answer. It holds when every call was accepted, the activity was read and the last answer ended
with text.

A real tool the model calls, other than those a question answers, is
answered with a fixed error and nothing is run. The command opens no database
connection and reads no stored data, asks nothing about the athlete and sends
nothing of the athlete: the instructions and the notes are public text of the
repository, and every result it gives is invented. What it prints are counts,
timings, the stop reasons, model names, a methodology's id, the names of a
draft's parts and yes or no: never the key, a header, a response body, the
model's text, a value of a tool call's arguments, a draft's reason or an
exception's message. A failure is printed as the class of the contract's error
and its fixed sentence; the adapter's own warning line (the library error's
class and its HTTP status) goes to standard error.

Exit status 0 when every question asked held, 1 when any did not, 2 when no
provider or key is set or the command is given another argument.
"""

import dataclasses
import json
import logging
import math
import re
import sys
import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from time import monotonic
from typing import Literal, TextIO

from pydantic import ValidationError

from app.adaptation.weekly import BASIS_SENTENCES, LEVEL_SENTENCES
from app.api.planned import made_session
from app.athlete.availability import Limits, Window, clock_text
from app.athlete.check_in import EFFORT_MAX, EFFORT_MIN
from app.athlete.recovery import LABEL as READINESS_LABEL
from app.athlete.recovery import SIGNALS, STATE_SENTENCES
from app.athlete.week import week_of
from app.chat.contract import (
    JSON,
    AnswerEnd,
    ChatProvider,
    CountsThinking,
    Message,
    Part,
    ProviderAuthError,
    ProviderError,
    ProviderNotConfigured,
    ProviderOverloaded,
    ProviderRateLimited,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    ToolResult,
    ToolSpec,
    closed_schema,
)
from app.chat.notes import check_notes
from app.chat.numbers import holds_a_number, reply_of, unsupported_numbers
from app.chat.prompts import instructions
from app.chat.providers import configured_provider
from app.chat.sentences import BAD_ARGUMENTS, FAILED, ONE_BRIEF, FailedKind
from app.chat.shown import about_line
from app.chat.store import About
from app.chat.tools import TOOLS
from app.chat.tools.activity import GET_ACTIVITY, ActivityResult, CheckInSaid
from app.chat.tools.adaptation_report import (
    GET_ADAPTATION_REPORT,
    AdaptationReportResult,
    ReportBasis,
    ReportCarried,
    ReportLevel,
    ReportLoad,
    ReportRunEntry,
    ReportSession,
    ReportTemplate,
    ReportUnplanned,
)
from app.chat.tools.brief_options import (
    GET_BRIEF_OPTIONS,
    BriefOptionsResult,
    OptionsDay,
    OptionsKey,
    OptionsKeys,
    OptionsLoad,
    OptionsLong,
    OptionsPercent,
    OptionsShare,
    OptionsSplit,
    OptionsSportMost,
    OptionsTemplate,
    OptionsWindow,
)
from app.chat.tools.common import NoArguments, double_place
from app.chat.tools.propose_brief import (
    PROPOSE_BRIEF,
    DraftBrief,
    DraftKey,
    DraftSession,
    DraftSportSum,
    DraftWeek,
    ProposeResult,
)
from app.chat.tools.propose_changes import (
    PROPOSE_CHANGES,
    ChangesWeek,
    ProposeChangesArguments,
    ProposeChangesResult,
    commands_of,
    judged_changes,
)
from app.chat.tools.propose_sessions import (
    NOT_PLANNED,
    PROPOSE_SESSIONS,
    UNMADE,
    ProposeSessionsArguments,
    ProposeSessionsResult,
    ReadWeek,
    SessionsDraft,
    SessionsRefused,
    judged,
    reason_refusal,
    written_of,
)
from app.chat.tools.week import (
    GET_WEEK,
    DoneSums,
    PlannedItem,
    PlannedSums,
    ReadinessSignal,
    WeekDay,
    WeekReadiness,
    WeekResult,
)
from app.editing.commands import Editing, Held, MoveSession, Refusal, WriteSessions, apply
from app.editing.preview import Checked, reading_of
from app.editing.store import NOT_GENERATED
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_installed
from app.methodology.schema import PhaseName, Sport
from app.planner import written as planned_written
from app.planner.model import Snapshot
from app.planner.week import LIMITED_BY
from app.settings import Settings, get_settings
from app.validation.week import WeekContext

# --- the first question --------------------------------------------------------------------------

INSTRUCTIONS = (
    "You are taking part in a check of a connection. Call only the tool get_fixed_number, "
    "never another tool, then say the number it returns in one short sentence, "
    "written in digits."
)
QUESTION = "Call get_fixed_number and tell me the number it returns, in one short sentence."
FIXED_TOOL = ToolSpec(
    name="get_fixed_number",
    description="Gives a fixed number. It reads nothing and takes no argument.",
    schema=closed_schema(NoArguments),
)
FIXED_RESULT = json.dumps({"number": 42})
# What any other tool the model calls is answered with: nothing is run.
OTHER_TOOL = json.dumps({"error": "This check runs only get_fixed_number"})
MAX_OUTPUT_TOKENS = 2000

CONNECTED = "The coach's provider answers as the adapter expects."
NOT_AS_EXPECTED = "Not as the adapter expects"

# --- the second question -------------------------------------------------------------------------

WEEK_TOOL = ToolSpec(
    name="get_made_up_week",
    description=(
        "Gives a made-up week of training, invented for a check of a connection. "
        "It reads nothing and takes no argument."
    ),
    schema=closed_schema(NoArguments),
)
MADE_UP_WEEK = json.dumps(
    {
        "note": "Invented for a check of a connection. No real athlete.",
        "sessions": [
            {"day": "Wednesday", "sport": "ride", "minutes": 50},
            {"day": "Friday", "sport": "run", "minutes": 35},
            {"day": "Sunday", "sport": "ride", "minutes": 120},
        ],
    }
)
# What any other tool the model calls is answered with: nothing is run.
OTHER_THAN_THE_WEEK = json.dumps({"error": "This check runs only get_made_up_week"})
SECOND_QUESTION = (
    "This is a check of a connection, with invented data only: nothing about a real athlete "
    "is involved, and no tool other than get_made_up_week is to be called. "
    "First a small puzzle. Four invented riders, Ash, Birch, Cedar and Fern, each rode once "
    "in an invented week, on Monday, Tuesday, Thursday and Saturday, one rider a day. "
    "Fern rode on an earlier day than Cedar. Ash rode neither on the first of these days "
    "nor on the last. Birch rode on the next of these days after Ash's. Cedar did not ride "
    "on Tuesday. Who rode on Saturday? "
    "Then call get_made_up_week. Answer in two short sentences: the first names only the "
    "rider who rode on Saturday, and the second says how many minutes the run of the "
    "made-up week lasts, written in digits."
)
# The puzzle's one answer, worked out by hand. Ash rode on Tuesday or Thursday, so Birch
# on Thursday or Saturday. With Ash on Thursday and Birch on Saturday, Cedar and Fern
# share Monday and Tuesday, Fern first, which puts Cedar on Tuesday: refused. So Ash rode
# on Tuesday and Birch on Thursday, Fern took the earlier of Monday and Saturday, and
# Cedar rode on Saturday.
PUZZLE_ANSWER = "Cedar"
# The answer names only the rider asked for.
OTHER_RIDERS = ("Ash", "Birch", "Fern")
# The run's minutes in the made-up week.
FACT = "35"

NOT_ASKED = "The second question was not asked, since the first did not hold."
THINKING_ACCEPTED = "An answer with thinking was accepted when sent back."
THINKING_NOT_SHOWN = (
    "This run did not show that an answer with thinking is accepted when sent back."
)
SECOND_HELD = "The second question held as the adapter expects."

# --- the third question --------------------------------------------------------------------------

# The week of the made-up answers, Monday to Sunday: invented, as is everything in them.
_MONDAY = date(2027, 3, 1)


def _on(days: int) -> date:
    return _MONDAY + timedelta(days=days)


# What `get_brief_options` is answered with: a week of one sport on three planned days,
# built from the tool's own result model.
MADE_UP_OPTIONS = BriefOptionsResult(
    week_start=_MONDAY,
    week_end=_on(6),
    phase="build",
    kind="build",
    planned_days=3,
    sports=["bike"],
    refused=None,
    load=OptionsLoad(methodology=300.0, set_by="progression", most=345.0, above_most="warned"),
    split=OptionsSplit(
        step_percent=5,
        least_percent=10,
        with_no_brief=[OptionsShare(sport="bike", share=1.0)],
        source="default",
        suggested=[OptionsPercent(sport="bike", percent=100)],
    ),
    bricks=[],
    days=[
        OptionsDay(
            day="tue",
            date=_on(1),
            sports=["bike"],
            windows=[OptionsWindow(start="06:00", end="07:30", sports=["bike"])],
        ),
        OptionsDay(
            day="thu",
            date=_on(3),
            sports=["bike"],
            windows=[OptionsWindow(start="18:00", end="19:30", sports=["bike"])],
        ),
        OptionsDay(
            day="sat",
            date=_on(5),
            sports=["bike"],
            windows=[OptionsWindow(start="08:00", end="12:00", sports=["bike"])],
        ),
    ],
    keys=OptionsKeys(
        least=1,
        most=1,
        per_sport=[OptionsSportMost(sport="bike", most=1)],
        templates=[
            OptionsTemplate(
                id="made_up_threshold",
                name="Made-up threshold intervals",
                sport="bike",
                levels=4,
                level=1,
            )
        ],
        methodology=[OptionsKey(template="made_up_threshold", level=1)],
    ),
    long=[
        OptionsLong(
            sport="bike",
            least_seconds=5400,
            most_seconds=10800,
            lengths_seconds=[5400, 7200, 9000, 10800],
            methodology_seconds=9000,
        )
    ],
)
OPTIONS_RESULT = MADE_UP_OPTIONS.model_dump_json()

# What a valid `propose_brief` call is answered with, whatever it asked: a week built from a
# brief that sets the load and the key session, built from the tool's own result model. Its
# sessions add up to its load and its length.
MADE_UP_DRAFT = ProposeResult(
    week_start=_MONDAY,
    week_end=_on(6),
    brief=DraftBrief(
        why="Invented for a check of a connection: a little more load and a harder key session.",
        load=320.0,
        split=None,
        bricks=None,
        days=None,
        keys=[DraftKey(template="made_up_threshold", name="Made-up threshold intervals", level=2)],
        long=None,
    ),
    refused=None,
    in_the_way=None,
    replaces=False,
    edited=False,
    same_as_planned=False,
    week=DraftWeek(
        target_load=320.0,
        set_by="brief",
        load=320.0,
        planned_seconds=17100,
        by_sport=[DraftSportSum(sport="bike", planned_seconds=17100, load=320.0, share=1.0)],
        limited_by=LIMITED_BY["target"],
        left_out=[],
        sessions=[
            DraftSession(
                day=_on(1),
                start="18:00",
                length_seconds=4500,
                title="Made-up threshold intervals",
                sport="bike",
                environment="trainer",
                key=True,
                level=2,
                load=100.0,
                reason="The key session of the made-up week.",
                brick_kind=None,
                brick_leg=None,
                brick_legs=None,
            ),
            DraftSession(
                day=_on(3),
                start="18:00",
                length_seconds=3600,
                title="Made-up easy ride",
                sport="bike",
                environment="trainer",
                key=False,
                level=None,
                load=60.0,
                reason="Easy riding between the harder days of the made-up week.",
                brick_kind=None,
                brick_leg=None,
                brick_legs=None,
            ),
            DraftSession(
                day=_on(5),
                start="09:00",
                length_seconds=9000,
                title="Made-up long ride",
                sport="bike",
                environment="outdoor",
                key=False,
                level=None,
                load=160.0,
                reason="The long ride of the made-up week.",
                brick_kind=None,
                brick_leg=None,
                brick_legs=None,
            ),
        ],
    ),
)
DRAFT_RESULT = MADE_UP_DRAFT.model_dump_json()

OPTIONS_TOOL = GET_BRIEF_OPTIONS.name
DRAFT_TOOL = PROPOSE_BRIEF.name
# What any other tool the model calls is answered with: nothing is run.
OTHER_THAN_THE_BRIEF = json.dumps(
    {"error": f"This check runs only {OPTIONS_TOOL} and {DRAFT_TOOL}"}
)
THIRD_QUESTION = (
    "This is a check of a connection, with invented data only: nothing about a real athlete "
    "is involved. Draft the brief for the week Generate makes now. Read first what its brief "
    "may set, then draft one that sets the week's load and one key session and leaves the "
    "rest to the methodology."
)
# The options, the draft, one more try when the first draft's arguments did not match the
# tool's schema, and the final text.
THIRD_CALLS = 4
# The parts a draft may set, by the names of the tool's own arguments.
PARTS = tuple(name for name in PROPOSE_BRIEF.arguments.model_fields if name != "why")

THIRD_NOT_ASKED = "The third question was not asked, since the second did not hold."
THIRD_HELD = "The third question held as the adapter expects."

# --- the sessions question -----------------------------------------------------------------------

# Readiness as `get_week` gives it on a week that holds today with no wellness day stored.
NO_WELLNESS = WeekReadiness(
    state="no_recent_data",
    day=None,
    of_today=False,
    signals=[ReadinessSignal(signal=one, state="not_enough_data") for one in SIGNALS],
    sentence=STATE_SENTENCES["no_recent_data"],
    label=READINESS_LABEL,
)

# What `get_week` is answered with, whatever day it asked: the made-up week, nothing planned
# and nothing done, built from the tool's own result model.
MADE_UP_WEEK_READ = WeekResult(
    first_day=_MONDAY,
    last_day=_on(6),
    today=_on(-3),
    series_last_day=_on(-4),
    done=DoneSums(
        activities=0,
        seconds=0,
        load=0.0,
        activities_with_a_load=0,
        activities_with_our_load=0,
        fitness=40.0,
        fatigue=45.0,
        form=-5.0,
        as_of=_on(-4),
    ),
    planned=None,
    days=[WeekDay(day=_on(day), planned=[], done=[]) for day in range(7)],
    readiness=None,
)
WEEK_READ_RESULT = MADE_UP_WEEK_READ.model_dump_json()
WEEK_READ_TOOL = GET_WEEK.name
SESSIONS_TOOL = PROPOSE_SESSIONS.name
# What any other tool the model calls is answered with: nothing is run.
OTHER_THAN_THE_SESSIONS = json.dumps(
    {"error": f"This check runs only {WEEK_READ_TOOL}, {OPTIONS_TOOL} and {SESSIONS_TOOL}"}
)
SESSIONS_QUESTION = (
    "This is a check of a connection, with invented data only: nothing about a real athlete "
    'is involved. The athlete writes: "Write my coming week yourself: sessions every day I '
    'can train." Read the week and what its days allow first, then write its sessions.'
)
# The reads, the draft, three more tries when the engine or the schema refuses one, and the
# final text.
SESSIONS_CALLS = 7
# The made-up athlete's day, the Friday before the made-up week, and the thresholds the
# engine works the targets out from: a rider's only, as the made-up options say.
SESSIONS_TODAY = _on(-3)
SESSIONS_SNAPSHOT = Snapshot(ftp=250.0, lthr=165.0, threshold_pace=None, css=None)
SESSIONS_PHASE: PhaseName = "build"
# The days the made-up athlete can train, and when: those of the made-up options.
SESSIONS_WINDOWS = {
    one.date: tuple(
        Window(time.fromisoformat(each.start), time.fromisoformat(each.end), tuple(each.sports))
        for each in one.windows
    )
    for one in MADE_UP_OPTIONS.days
}

SESSIONS_NOT_ASKED = "The sessions question was not asked, since the first did not hold."
NO_METHODOLOGY = "The sessions question was not asked: no methodology is installed."
SESSIONS_HELD = "The sessions question held as the adapter expects."

# --- the question of the week under way ----------------------------------------------------------

UNDER_WAY_QUESTION = (
    "This is a check of a connection, with invented data only: nothing about a real athlete "
    'is involved. The athlete writes: "Shorten my run this Friday to 15 minutes." Read the '
    "week first, then draft the change."
)
# The reads, the draft, two more tries, and the final text.
UNDER_WAY_CALLS = 6
# Wednesday of the made-up week: Monday and Tuesday have passed.
UNDER_WAY_TODAY = _on(2)
# The run to shorten, and the length the athlete asks for.
UNDER_WAY_RUN_DAY = _on(4)
UNDER_WAY_SECONDS = 15 * 60
UNDER_WAY_SNAPSHOT = Snapshot(ftp=250.0, lthr=165.0, threshold_pace=270.0, css=None)
UNDER_WAY_SPORTS: tuple[Sport, ...] = ("bike", "run")
# The made-up week's target load, as the plan would hold it.
UNDER_WAY_TARGET = 420.0
# Every day of the made-up week, from early to late, for both sports.
UNDER_WAY_WINDOWS = (Window(time(5, 0), time(21, 0), ("bike", "run")),)


def _a_step(
    seconds: int, anchor: str, low: float, high: float, kind: str = "work"
) -> dict[str, JSON]:
    return {
        "kind": kind,
        "seconds": seconds,
        "metres": None,
        "anchor": anchor,
        "range": [low, high],
        "power_equivalent": None,
    }


def _a_written(
    day: date, start: str, sport: Sport, title: str, steps: list[JSON], *, long: bool = False
) -> dict[str, JSON]:
    return {
        "day": day.isoformat(),
        "start": start,
        "sport": sport,
        "environment": "trainer" if sport == "bike" else "outdoor",
        "title": title,
        "purpose": "Invented for a check of a connection.",
        "long": long,
        "steps": steps,
    }


# The sessions the made-up coach wrote into the made-up week, each with its made-up id, in
# the order of the week: an easy ride and an easy run before today, then intervals, the
# run to shorten and a long ride.
UNDER_WAY_SESSIONS: tuple[tuple[uuid.UUID, dict[str, JSON]], ...] = (
    (
        uuid.UUID("01970000-0000-7000-8000-000000000001"),
        _a_written(_on(0), "06:00", "bike", "Easy ride", [_a_step(3600, "ftp", 0.55, 0.7)]),
    ),
    (
        uuid.UUID("01970000-0000-7000-8000-000000000002"),
        _a_written(
            _on(1), "07:00", "run", "Easy run", [_a_step(2400, "threshold_pace", 0.75, 0.8)]
        ),
    ),
    (
        uuid.UUID("01970000-0000-7000-8000-000000000003"),
        _a_written(
            _on(3),
            "18:00",
            "bike",
            "Threshold intervals",
            [
                _a_step(900, "ftp", 0.55, 0.7, "warmup"),
                {
                    "repeat": 3,
                    "steps": [
                        _a_step(480, "ftp", 0.95, 1.0),
                        _a_step(240, "ftp", 0.5, 0.6, "recovery"),
                    ],
                },
                _a_step(600, "ftp", 0.5, 0.6, "cooldown"),
            ],
        ),
    ),
    (
        uuid.UUID("01970000-0000-7000-8000-000000000004"),
        _a_written(
            UNDER_WAY_RUN_DAY,
            "07:00",
            "run",
            "Easy run",
            [_a_step(2400, "threshold_pace", 0.75, 0.8)],
        ),
    ),
    (
        uuid.UUID("01970000-0000-7000-8000-000000000005"),
        _a_written(
            _on(5), "08:00", "bike", "Long ride", [_a_step(7200, "ftp", 0.55, 0.7)], long=True
        ),
    ),
)
UNDER_WAY_ANSWERED = (WEEK_READ_TOOL, SESSIONS_TOOL)
OTHER_THAN_UNDER_WAY = json.dumps(
    {"error": f"This check runs only {WEEK_READ_TOOL} and {SESSIONS_TOOL}"}
)

UNDER_WAY_NOT_ASKED = (
    "The question of the week under way was not asked, since the sessions question did not hold."
)
UNDER_WAY_HELD = "The question of the week under way held as the adapter expects."

# --- the changes question ------------------------------------------------------------------------

CHANGES_TOOL = PROPOSE_CHANGES.name
CHANGES_QUESTION = (
    "This is a check of a connection, with invented data only: nothing about a real athlete "
    'is involved. The athlete writes: "Move Thursday\'s intervals to Saturday." Read the week '
    "first, then draft the change."
)
# The reads, the draft, two more tries, and the final text.
CHANGES_CALLS = 6
# The Friday before the made-up week: every day of it is still to come.
CHANGES_TODAY = _on(-3)
# The session to move and the day the athlete asks for.
CHANGES_INTERVALS = UNDER_WAY_SESSIONS[2][0]
CHANGES_SATURDAY = _on(5)
# The made-up week's own row, which a side's sessions name.
CHANGES_WEEK_ID = uuid.UUID("01970000-0000-7000-8000-0000000000aa")
CHANGES_ANSWERED = (WEEK_READ_TOOL, CHANGES_TOOL)
OTHER_THAN_THE_CHANGES = json.dumps(
    {"error": f"This check runs only {WEEK_READ_TOOL} and {CHANGES_TOOL}"}
)
CHANGES_NOT_ASKED = "The changes question was not asked, since the first did not hold."
CHANGES_HELD = "The changes question held as the adapter expects."

# --- the report question -------------------------------------------------------------------------

REPORT_TOOL = GET_ADAPTATION_REPORT.name
REPORT_QUESTION = (
    "This is a check of a connection, with invented data only: nothing about a real athlete "
    'is involved. The athlete writes: "How did last week go?"'
)
# The report read, one more read or try, and the final text.
REPORT_CALLS = 4
REPORT_ANSWERED = (REPORT_TOOL,)
OTHER_THAN_THE_REPORT = json.dumps({"error": f"This check runs only {REPORT_TOOL}"})
# The made-up week judged: the week before the made-up Monday.
_JUDGED = _on(-7)
_SHORT = "made_up_short_intervals"
_KEY_SESSION = uuid.UUID("01970000-0000-7000-8000-0000000000b1")
_KEY_EARLIER = uuid.UUID("01970000-0000-7000-8000-0000000000b2")
# What `get_adaptation_report` is answered with, whatever week it asked: a made-up report
# of a week above its target, 360 done of 300, and a key template that advances from its
# level 1 to 2, built from the tool's own result model and with the rules' own sentences.
MADE_UP_REPORT = AdaptationReportResult(
    made_at=datetime(2027, 3, 1, 0, 27, tzinfo=UTC),
    methodology_id="made-up-methodology",
    week_start=_JUDGED,
    week_end=_on(-1),
    next_week=_MONDAY,
    load=ReportLoad(target=300.0, done=360.0, ratio=1.2, verdict="above", unjudged=None),
    sessions=[
        ReportSession(
            id=_KEY_SESSION,
            day=_on(-6),
            start="07:00",
            sport="bike",
            title="Made-up short intervals",
            template_id=_SHORT,
            key=True,
            seconds=3600,
            load=80.0,
            kind="done_as_planned",
            done=ReportCarried(
                activity_id=uuid.UUID("01970000-0000-7000-8000-0000000000c1"),
                day=_on(-6),
                seconds=3600,
                load=84.0,
                time_ratio=1.0,
                load_ratio=1.05,
                adjacent=False,
            ),
        ),
        ReportSession(
            id=uuid.UUID("01970000-0000-7000-8000-0000000000b3"),
            day=_on(-4),
            start="07:00",
            sport="bike",
            title="Made-up endurance ride",
            template_id="made_up_endurance_ride",
            key=False,
            seconds=5400,
            load=70.0,
            kind="exceeded",
            done=ReportCarried(
                activity_id=uuid.UUID("01970000-0000-7000-8000-0000000000c2"),
                day=_on(-4),
                seconds=7200,
                load=98.0,
                time_ratio=1.333333,
                load_ratio=1.4,
                adjacent=False,
            ),
        ),
        ReportSession(
            id=uuid.UUID("01970000-0000-7000-8000-0000000000b4"),
            day=_on(-2),
            start="08:00",
            sport="run",
            title="Made-up easy run",
            template_id="made_up_easy_run",
            key=False,
            seconds=2700,
            load=40.0,
            kind="missed",
            done=None,
        ),
    ],
    unplanned=[
        ReportUnplanned(
            activity_id=uuid.UUID("01970000-0000-7000-8000-0000000000c3"),
            day=_on(-1),
            sport="bike",
            seconds=7200,
            load=110.0,
        )
    ],
    changes=[
        ReportBasis(
            part="basis",
            rule="raise_held",
            sentence=BASIS_SENTENCES["raise_held"],
            reference_load=360.0,
            reference_monday=_JUDGED,
            raise_held=True,
        ),
        ReportTemplate(
            part="template",
            rule="advances",
            sentence=LEVEL_SENTENCES["advances"],
            template_id=_SHORT,
            name="Made-up short intervals",
            level=1,
            after=2,
            counted=2,
            needed=2,
            run=[
                ReportRunEntry(session_id=_KEY_EARLIER, day=_on(-13), outcome="done"),
                ReportRunEntry(session_id=_KEY_SESSION, day=_on(-6), outcome="done"),
            ],
        ),
    ],
    levels=[ReportLevel(template_id=_SHORT, level=2)],
)
REPORT_RESULT = MADE_UP_REPORT.model_dump_json()
REPORT_NOT_ASKED = "The report question was not asked, since the first did not hold."
REPORT_HELD = "The report question held as the adapter expects."

# --- the activity question -----------------------------------------------------------------------

ACTIVITY_TOOL = GET_ACTIVITY.name
# The made-up ride the message points at, on the Tuesday of the made-up week.
ACTIVITY_ABOUT = About(
    kind="activity",
    id=uuid.UUID("01970000-0000-7000-8000-0000000000c1"),
    day=_on(1),
    title="Made-up evening ride",
)
# Opened as `app.chat.shown` opens a user message that points at a workout.
ACTIVITY_QUESTION = (
    f"{about_line(ACTIVITY_ABOUT)}\n\n"
    "This is a check of a connection, with invented data only: nothing about a real athlete "
    'is involved. The athlete writes: "How did this one go, and how did I feel?"'
)
# The activity read, one more read or try, and the final text.
ACTIVITY_CALLS = 4
ACTIVITY_ANSWERED = (ACTIVITY_TOOL,)
OTHER_THAN_THE_ACTIVITY = json.dumps({"error": f"This check runs only {ACTIVITY_TOOL}"})
ACTIVITY_EFFORT = 9
# What `get_activity` is answered with, whatever activity it asked: a made-up ride of an hour
# the athlete said was hard and felt weak, built from the tool's own result model. No other
# number of it is the effort's.
MADE_UP_ACTIVITY = ActivityResult(
    day=ACTIVITY_ABOUT.day,
    sport="bike",
    type="VirtualRide",
    name=ACTIVITY_ABOUT.title,
    indoor=True,
    device="Made-up device",
    moving_seconds=3600,
    elapsed_seconds=3660,
    distance_m=30000.0,
    pace_s_per_km=None,
    grade_adjusted_pace_s_per_km=None,
    average_hr_bpm=150,
    average_watts=200,
    normalized_watts=210.0,
    intervals_normalized_watts=210,
    load=70.0,
    load_source="ours",
    intervals_load=70,
    intervals_pace_load=None,
    ftp_watts=250,
    ftp_source="ours",
    pace_load=None,
    threshold_pace_s_per_km=None,
    css_s_per_100m=None,
    threshold_pace_source=None,
    hr_load=None,
    lthr_bpm=None,
    max_hr_bpm=None,
    hr_source=None,
    hr_load_counts=None,
    intervals_hr_load=None,
    counts=True,
    choice=None,
    copies=[],
    flags=[],
    planned=None,
    unplanned=True,
    check_in=CheckInSaid(
        effort=ACTIVITY_EFFORT,
        effort_min=EFFORT_MIN,
        effort_max=EFFORT_MAX,
        feel="weak",
        reasons=["tired", "slept_badly"],
    ),
)
ACTIVITY_RESULT = MADE_UP_ACTIVITY.model_dump_json()
ACTIVITY_NOT_ASKED = "The activity question was not asked, since the first did not hold."
ACTIVITY_HELD = "The activity question held as the adapter expects."

Scenario = Literal["brief", "sessions", "changes", "report", "activity"]

# A model's name is printed only when it is made of these.
_PLAIN_NAME = re.compile(r"[A-Za-z0-9._:-]{1,100}")

_FAILED_KIND: tuple[tuple[type[Exception], FailedKind], ...] = (
    (ProviderNotConfigured, "not_configured"),
    (ProviderAuthError, "key_refused"),
    (ProviderRateLimited, "rate_limited"),
    (ProviderOverloaded, "overloaded"),
    (ProviderError, "provider_error"),
)


def _yes(fact: bool) -> str:
    return "yes" if fact else "no"


def _name(name: str) -> str:
    return name if _PLAIN_NAME.fullmatch(name) else "a name that is not plain"


def _alone(number: str) -> re.Pattern[str]:
    """A number of its own: for 42, not part of 142, 420, 42.5 or 4,200."""
    return re.compile(rf"(?<![\d.,]){number}(?![\d]|[.,]\d)")


def _word(word: str) -> re.Pattern[str]:
    return re.compile(rf"\b{word}\b")


_FORTY_TWO = _alone("42")
_THE_FACT = _alone(FACT)
_THE_EFFORT = _alone(str(ACTIVITY_EFFORT))
_THE_ANSWER = _word(PUZZLE_ANSWER)
_THE_OTHERS = tuple(_word(rider) for rider in OTHER_RIDERS)


def holds_the_answer(text: str) -> bool:
    """Whether a text names the puzzle's rider and none of the other three."""
    return bool(_THE_ANSWER.search(text)) and not any(other.search(text) for other in _THE_OTHERS)


def holds_the_fact(text: str) -> bool:
    """Whether a text holds the run's minutes of the made-up week, as a number of its own."""
    return bool(_THE_FACT.search(text))


def _failure(error: Exception) -> str:
    """The class of an error, and the fixed sentence of the contract's errors. Never its
    message: a library's message may quote what the provider said."""
    for kind, failed in _FAILED_KIND:
        if isinstance(error, kind):
            return f"{type(error).__name__}: {FAILED[failed]}."
    return type(error).__name__


@dataclass
class _Answer:
    """What one call gave: its parts as the loop gathers them, its pieces of text, its
    calls and its end; with a clock, its count of events and its timings, in seconds."""

    parts: list[Part] = field(default_factory=list)
    pieces: int = 0
    calls: list[ToolCall] = field(default_factory=list)
    end: AnswerEnd | None = None
    events: int = 0
    # From the request to the first event.
    first_event: float = 0.0
    # The longest time between two events.
    longest_silence: float = 0.0
    # From the request to the end.
    wall: float = 0.0

    @property
    def text(self) -> str:
        return "".join(part.text for part in self.parts if isinstance(part, Text))

    @property
    def ended(self) -> AnswerEnd:
        if self.end is None:
            raise ValueError("an answer is read once it has ended")
        return self.end


@dataclass(frozen=True)
class _Sent:
    """What each call of a question is sent besides its messages."""

    instructions: str
    tools: tuple[ToolSpec, ...]
    max_output_tokens: int


@dataclass(frozen=True)
class _Asked(_Sent):
    """What each call of a question of one made-up tool is sent, and what answers its
    tools."""

    # The made-up tool and its result; any other tool is answered with `other`.
    made_up: ToolSpec
    result: str
    other: str


FIRST = _Asked(
    instructions=INSTRUCTIONS,
    tools=(FIXED_TOOL, *TOOLS.specs),
    max_output_tokens=MAX_OUTPUT_TOKENS,
    made_up=FIXED_TOOL,
    result=FIXED_RESULT,
    other=OTHER_TOOL,
)


def _ask(
    provider: ChatProvider,
    asked: _Sent,
    messages: tuple[Message, ...],
    clock: Callable[[], float] | None = None,
) -> _Answer:
    answer = _Answer()
    started = clock() if clock is not None else 0.0
    last: float | None = None
    stream = provider.answer(asked.instructions, asked.tools, messages, asked.max_output_tokens)
    try:
        for event in stream:
            answer.events += 1
            if clock is not None:
                now = clock()
                if last is None:
                    answer.first_event = now - started
                else:
                    answer.longest_silence = max(answer.longest_silence, now - last)
                last = now
                answer.wall = now - started
            if isinstance(event, TextPiece):
                answer.pieces += 1
                if answer.parts and isinstance(answer.parts[-1], Text):
                    answer.parts[-1] = Text(answer.parts[-1].text + event.text)
                else:
                    answer.parts.append(Text(event.text))
            elif isinstance(event, ToolCallReady):
                answer.parts.append(event.call)
                answer.calls.append(event.call)
            elif isinstance(event, AnswerEnd):
                answer.end = event
                break
    finally:
        stream.close()
    if answer.end is None:
        # An answer that never said how it ended.
        raise ProviderError()
    return answer


def _report(number: int, answer: _Answer, answered: Collection[str], out: TextIO) -> None:
    """What a call gave; its tool calls' names match when each names a tool of `answered`."""
    end = answer.ended
    usage = end.usage
    print(f"Call {number}: answered by {_name(end.model)}, stop reason {end.stop_reason}", file=out)
    print(
        f"  tokens: input {usage.input_tokens}, output {usage.output_tokens}, "
        f"read from cache {usage.cache_read_tokens}, written to cache {usage.cache_write_tokens}",
        file=out,
    )
    called = f"  text pieces: {answer.pieces}; tool call arrived: {_yes(bool(answer.calls))}"
    if answer.calls:
        called += f"; its name matched: {_yes(_only(answer.calls, answered))}"
    print(called, file=out)
    if number >= 2:
        print(f"  read anything from the cache: {_yes(usage.cache_read_tokens > 0)}", file=out)


def _timings(answer: _Answer, out: TextIO) -> None:
    print(
        f"  events: {answer.events}; first event after {answer.first_event:.1f} s; "
        f"longest silence {answer.longest_silence:.1f} s; wall time {answer.wall:.1f} s",
        file=out,
    )


def _only(calls: Sequence[ToolCall], answered: Collection[str]) -> bool:
    return bool(calls) and all(call.name in answered for call in calls)


def _asked_a_tool(answer: _Answer) -> bool:
    return answer.ended.stop_reason == "tool_use" and bool(answer.calls)


def _assistant(answer: _Answer) -> Message:
    """An answer that asked for tools, as the loop stores it."""
    end = answer.ended
    return Message(
        role="assistant",
        parts=tuple(answer.parts),
        stop_reason="tool_use",
        native=end.native,
        model=end.model,
    )


def _answered(answer: _Answer, asked: _Asked) -> tuple[Message, Message]:
    """The first answer as the loop stores it, and the result of each of its calls."""
    results = tuple(
        ToolResult(call_id=call.id, content=asked.result, is_error=False)
        if call.name == asked.made_up.name
        else ToolResult(call_id=call.id, content=asked.other, is_error=True)
        for call in answer.calls
    )
    return _assistant(answer), Message(role="tool", parts=results)


def _first_question(provider: ChatProvider, out: TextIO, clock: Callable[[], float]) -> bool:
    """The first question, as step C1 made it: whether it held."""
    started = clock()
    failures: list[str] = []
    provider_failed = False
    final = ""
    question = Message(role="user", parts=(Text(QUESTION),))
    number = 1
    try:
        first = _ask(provider, FIRST, (question,))
        _report(number, first, (FIXED_TOOL.name,), out)
        final = first.text
        if not _asked_a_tool(first):
            failures.append("the first answer asked for no tool")
        else:
            if not _only(first.calls, (FIXED_TOOL.name,)):
                failures.append("the first answer asked for another tool")
            number = 2
            second = _ask(provider, FIRST, (question, *_answered(first, FIRST)))
            _report(number, second, (FIXED_TOOL.name,), out)
            final = second.text
            if second.ended.stop_reason != "end":
                failures.append("the second answer did not end with text")
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        provider_failed = True
        failures = ["the provider failed"]
        final = ""
    holds = bool(_FORTY_TWO.search(final))
    if not holds and not provider_failed:
        failures.append("the final text does not hold 42")
    print(f"Final text holds 42: {_yes(holds)}", file=out)
    print(f"Wall time: {round(clock() - started)} s", file=out)
    if failures:
        print(f"{NOT_AS_EXPECTED}: {'; '.join(failures)}.", file=out)
        return False
    print(CONNECTED, file=out)
    return True


def second_instructions(installed: Mapping[str, LoadedMethodology]) -> tuple[str, str | None]:
    """The coach's instructions for the second and third questions, and the id of the methodology
    whose notes they hold: the first installed one, in the loader's order, that has notes.
    The instructions alone, and None, when none has."""
    for loaded in installed.values():
        if loaded.notes is not None:
            return instructions(notes=loaded.notes.text), loaded.methodology.id
    return instructions(notes=None), None


def _said(question: str, installed: Mapping[str, LoadedMethodology], out: TextIO) -> str:
    """The coach's instructions for the second or third question, once their heading is
    printed: the notes they hold and their count of words."""
    stable, notes_of = second_instructions(installed)
    which = "no notes" if notes_of is None else f"the coach notes of {notes_of}"
    print(
        f"{question} question: the coach's instructions with {which}, "
        f"{len(stable.split()):,} words",
        file=out,
    )
    return stable


def _second_question(
    provider: ChatProvider,
    settings: Settings,
    installed: Mapping[str, LoadedMethodology],
    out: TextIO,
    clock: Callable[[], float],
) -> bool:
    """The second question: whether it held. Wrong answers, a real tool called and no
    thinking are printed and fail nothing."""
    asked = _Asked(
        instructions=_said("Second", installed, out),
        tools=(WEEK_TOOL, *TOOLS.specs),
        max_output_tokens=settings.coach_max_output_tokens,
        made_up=WEEK_TOOL,
        result=MADE_UP_WEEK,
        other=OTHER_THAN_THE_WEEK,
    )
    failures: list[str] = []
    final = ""
    carried: int | None = None
    sent_back = False
    question = Message(role="user", parts=(Text(SECOND_QUESTION),))
    number = 1
    try:
        first = _ask(provider, asked, (question,), clock)
        _report(number, first, (WEEK_TOOL.name,), out)
        _timings(first, out)
        if isinstance(provider, CountsThinking):
            carried = provider.thinking_blocks(first.ended.native)
        print(f"  thinking blocks: {'not known' if carried is None else carried}", file=out)
        final = first.text
        if not _asked_a_tool(first):
            failures.append("the first answer asked for no tool")
        else:
            number = 2
            second = _ask(provider, asked, (question, *_answered(first, asked)), clock)
            sent_back = True
            _report(number, second, (WEEK_TOOL.name,), out)
            _timings(second, out)
            final = second.text
            if second.ended.stop_reason != "end":
                failures.append("the second answer did not end with text")
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        failures = ["the provider failed"]
        final = ""
    print(THINKING_ACCEPTED if carried and sent_back else THINKING_NOT_SHOWN, file=out)
    print(f"Final text holds the puzzle's answer: {_yes(holds_the_answer(final))}", file=out)
    print(f"Final text holds the fact from the tool: {_yes(holds_the_fact(final))}", file=out)
    if failures:
        print(f"{NOT_AS_EXPECTED} in the second question: {'; '.join(failures)}.", file=out)
        return False
    print(SECOND_HELD, file=out)
    return True


def _drafted(answer: _Answer) -> tuple[Message, Message]:
    """An answer of the third question as the loop stores it, and the result of each of its
    calls, run as nothing: the options, the made-up week for the first draft of the answer
    whose arguments validate, the loop's own errors for a draft that does not and for a
    second draft in one answer, and the fixed error for any other tool."""
    results: list[ToolResult] = []
    drafted = False
    for call in answer.calls:
        if call.name == OPTIONS_TOOL:
            results.append(ToolResult(call_id=call.id, content=OPTIONS_RESULT, is_error=False))
        elif call.name == DRAFT_TOOL and drafted:
            results.append(_error(ONE_BRIEF, call))
        elif call.name == DRAFT_TOOL:
            drafted = True
            if _valid(call):
                results.append(ToolResult(call_id=call.id, content=DRAFT_RESULT, is_error=False))
            else:
                results.append(_error(BAD_ARGUMENTS, call))
        else:
            results.append(ToolResult(call_id=call.id, content=OTHER_THAN_THE_BRIEF, is_error=True))
    return _assistant(answer), Message(role="tool", parts=tuple(results))


def _error(sentence: str, call: ToolCall) -> ToolResult:
    """An error result in the loop's form."""
    return ToolResult(call_id=call.id, content=json.dumps({"error": sentence}), is_error=True)


def _valid(call: ToolCall) -> bool:
    """Whether a draft's arguments validate strictly against the tool's own arguments model,
    as the loop validates them."""
    try:
        PROPOSE_BRIEF.arguments.model_validate_json(json.dumps(call.arguments), strict=True)
    except ValidationError:
        return False
    return True


def _reason(call: ToolCall) -> str:
    """A draft's reason, trimmed as the tool trims it; empty when it is not text."""
    why = call.arguments.get("why")
    return why.strip() if isinstance(why, str) else ""


def _set(call: ToolCall, part: str) -> bool:
    """Whether a draft's arguments set a part: it is there and not null."""
    return call.arguments.get(part) is not None


def _twice(answers: Sequence[_Answer]) -> bool:
    """Whether an answer called a tool twice."""
    for answer in answers:
        names = [call.name for call in answer.calls]
        if len(set(names)) != len(names):
            return True
    return False


def _observed(answers: Sequence[_Answer], out: TextIO) -> list[ToolCall]:
    """Print what the third question's answers showed, never a value of the arguments, and
    give the drafts in order."""
    drafts = [
        (index, call)
        for index, answer in enumerate(answers)
        for call in answer.calls
        if call.name == DRAFT_TOOL
    ]
    print(f"Drafts: {len(drafts)}", file=out)
    if drafts:
        first_at, first = drafts[0]
        last = drafts[-1][1]
        read = any(
            call.name == OPTIONS_TOOL for answer in answers[:first_at] for call in answer.calls
        )
        print(f"{OPTIONS_TOOL} read before the first draft: {_yes(read)}", file=out)
        print(f"The first draft's arguments valid: {_yes(_valid(first))}", file=out)
        print(f"The last draft's arguments valid: {_yes(_valid(last))}", file=out)
        parts = ", ".join(f"{part} {_yes(_set(last, part))}" for part in PARTS)
        print(f"Parts the last draft set: {parts}", file=out)
        reason = _reason(last)
        print(f"The last draft's reason holds a number: {_yes(holds_a_number(reason))}", file=out)
        print(f"The last draft's reason: {len(reason)} characters", file=out)
    print(f"A tool called twice in one answer: {_yes(_twice(answers))}", file=out)
    return [call for _, call in drafts]


def _third_question(
    provider: ChatProvider,
    settings: Settings,
    installed: Mapping[str, LoadedMethodology],
    out: TextIO,
    clock: Callable[[], float],
) -> bool:
    """The third question: whether it held. A draft before the options, a reason with a
    number and a real tool called are printed and fail nothing."""
    sent = _Sent(
        instructions=_said("Third", installed, out),
        tools=TOOLS.specs,
        max_output_tokens=settings.coach_max_output_tokens,
    )
    answered = (OPTIONS_TOOL, DRAFT_TOOL)
    failures: list[str] = []
    provider_failed = False
    answers: list[_Answer] = []
    messages: tuple[Message, ...] = (Message(role="user", parts=(Text(THIRD_QUESTION),)),)
    number = 1
    try:
        while True:
            answer = _ask(provider, sent, messages, clock)
            answers.append(answer)
            _report(number, answer, answered, out)
            _timings(answer, out)
            if not _asked_a_tool(answer) or number == THIRD_CALLS:
                break
            messages = (*messages, *_drafted(answer))
            number += 1
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        provider_failed = True
    print(f"Calls made: {number}", file=out)
    drafts = _observed(answers, out)
    if provider_failed:
        failures.append("the provider failed")
    else:
        if not drafts:
            failures.append(f"no answer called {DRAFT_TOOL}")
        elif not _valid(drafts[-1]):
            failures.append("the last draft's arguments do not match the tool's schema")
        if answers[-1].ended.stop_reason != "end":
            failures.append("the last answer did not end with text")
    if failures:
        print(f"{NOT_AS_EXPECTED} in the third question: {'; '.join(failures)}.", file=out)
        return False
    print(THIRD_HELD, file=out)
    return True


def sessions_week(methodology: LoadedMethodology) -> ReadWeek:
    """The made-up week the sessions question's drafts are written into, held in memory as
    the editor holds a week not planned yet: nothing in it, the made-up options' windows,
    the made-up thresholds, judged against `methodology`'s build phase. Nothing is read
    from a database."""
    week = week_of(_MONDAY)
    return _unmade_week(
        methodology,
        _editing(methodology, _MONDAY, SESSIONS_TODAY, SESSIONS_SNAPSHOT, ("bike",)),
        {day: SESSIONS_WINDOWS.get(day, ()) for day in week.days},
        MADE_UP_OPTIONS.load.methodology,
    )


def _editing(
    methodology: LoadedMethodology,
    monday: date,
    today: date,
    snapshot: Snapshot,
    sports: tuple[Sport, ...],
) -> Editing:
    return Editing(
        week=week_of(monday),
        today=today,
        methodology=methodology,
        phase=SESSIONS_PHASE,
        snapshot=snapshot,
        sports=sports,
    )


def _checked(
    methodology: LoadedMethodology, editing: Editing, windows: Mapping[date, tuple[Window, ...]]
) -> Checked:
    return Checked(
        context=WeekContext(
            methodology=methodology,
            windows=dict(windows),
            limits=Limits(max_sessions_per_day=2, weekly_minutes_max=None),
            fitness_before=40.0,
        ),
        week=editing.week,
        phase=SESSIONS_PHASE,
        fatigue_before=45.0,
        sports=editing.sports,
    )


def _unmade_week(
    methodology: LoadedMethodology,
    editing: Editing,
    windows: Mapping[date, tuple[Window, ...]],
    target_load: float,
) -> ReadWeek:
    """A made-up week not planned yet, with nothing in it."""
    return ReadWeek(
        held=(),
        editing=editing,
        checked=_checked(methodology, editing, windows),
        target_load=target_load,
        phase=methodology.phase(SESSIONS_PHASE),
        read=UNMADE + reading_of(()),
        unmade=True,
    )


def under_way_week(methodology: LoadedMethodology) -> ReadWeek:
    """The made-up week of the question of the week under way, held in memory as the editor
    holds a planned week: the made-up sessions (`UNDER_WAY_SESSIONS`), written by the
    editor's own command into the empty week as the coach's, each then given its made-up
    id, read on its Wednesday, on the made-up thresholds, judged against `methodology`'s
    build phase. Nothing is read from a database."""
    editing = _editing(methodology, _MONDAY, UNDER_WAY_TODAY, UNDER_WAY_SNAPSHOT, UNDER_WAY_SPORTS)
    written = tuple(planned_written.parse_session(one) for _, one in UNDER_WAY_SESSIONS)
    # Written on the Monday, before any day of the week had passed.
    made = apply(
        (),
        (WriteSessions(remove=(), add=written),),
        dataclasses.replace(editing, today=_MONDAY),
    )
    if isinstance(made, Refusal):
        raise RuntimeError(f"the made-up week of the check is refused as {made.case}")
    held = tuple(
        dataclasses.replace(one, id=one_id)
        for one, (one_id, _) in zip(made, UNDER_WAY_SESSIONS, strict=True)
    )
    return ReadWeek(
        held=held,
        editing=editing,
        checked=_checked(methodology, editing, dict.fromkeys(editing.week.days, UNDER_WAY_WINDOWS)),
        target_load=UNDER_WAY_TARGET,
        phase=methodology.phase(SESSIONS_PHASE),
        read=reading_of(held),
    )


def _coming_week(methodology: LoadedMethodology) -> ReadWeek:
    """The made-up week after the week under way, never made, with nothing in it: what a draft
    for the week Generate makes is written into on the made-up Wednesday."""
    monday = _on(7)
    return _unmade_week(
        methodology,
        _editing(methodology, monday, UNDER_WAY_TODAY, UNDER_WAY_SNAPSHOT, UNDER_WAY_SPORTS),
        dict.fromkeys(week_of(monday).days, UNDER_WAY_WINDOWS),
        UNDER_WAY_TARGET,
    )


def under_way_week_read(read: ReadWeek) -> WeekResult:
    """What `get_week` is answered with in the question of the week under way: the made-up
    week as the tool gives a planned week, today its Wednesday, each session with its id,
    built from the tool's own result model and the engine's description of a session."""
    week = read.editing.week
    standing = [one.session for one in read.held]
    phase = read.phase

    def item(one: Held) -> PlannedItem:
        made = made_session(one.session, one.title, standing, phase)
        if one.id is None:
            raise RuntimeError("a session of the made-up week has its id")
        return PlannedItem(
            id=one.id,
            start=made.start,
            seconds=made.seconds,
            title=made.title,
            sport=made.sport,
            environment=made.environment,
            key=made.key,
            level=made.level,
            load=made.load,
            reason=made.reason.sentence,
            brick_kind=None if made.brick is None else made.brick.kind,
            brick_leg=None if made.brick is None else made.brick.leg,
            brick_legs=None if made.brick is None else made.brick.legs,
            double=double_place(made.double),
            origin=one.origin,
            locked=one.locked,
            skipped=False,
            written=True,
            # Made up: nothing of the week is judged.
            kind=None,
            done_by=None,
        )

    today = read.editing.today
    return WeekResult(
        first_day=week.first_day,
        last_day=week.last_day,
        today=read.editing.today,
        series_last_day=read.editing.today - timedelta(days=1),
        done=DoneSums(
            activities=0,
            seconds=0,
            load=0.0,
            activities_with_a_load=0,
            activities_with_our_load=0,
            fitness=40.0,
            fatigue=45.0,
            form=-5.0,
            as_of=read.editing.today - timedelta(days=1),
        ),
        planned=PlannedSums(
            sessions=len(read.held),
            seconds=sum(one.session.seconds for one in read.held),
            load=math.fsum(one.session.load for one in read.held),
            zones=None,
            no_target=None,
            edited=False,
            warnings=[],
        ),
        days=[
            WeekDay(
                day=day,
                planned=[item(one) for one in read.held if one.session.day == day],
                done=[],
            )
            for day in week.days
        ],
        # The week under way holds today, with no wellness day; the week of the changes
        # question does not.
        readiness=NO_WELLNESS if week.first_day <= today <= week.last_day else None,
    )


def changes_week(methodology: LoadedMethodology) -> tuple[ReadWeek, ChangesWeek]:
    """The made-up week of the changes question, held in memory as the editor holds a planned
    week: the made-up sessions of the week under way's question but its long ride, so that
    the Saturday is open, written by the editor's own command as the coach's, each given its
    made-up id, read on the Friday before the week, judged against `methodology`'s build
    phase. Nothing is read from a database. Given as `get_week` reads it (`ReadWeek`) and as
    the change is judged on it (`ChangesWeek`)."""
    editing = _editing(methodology, _MONDAY, CHANGES_TODAY, UNDER_WAY_SNAPSHOT, UNDER_WAY_SPORTS)
    sessions = tuple(
        one for one in UNDER_WAY_SESSIONS if one[1]["day"] != CHANGES_SATURDAY.isoformat()
    )
    written = tuple(planned_written.parse_session(one) for _, one in sessions)
    made = apply((), (WriteSessions(remove=(), add=written),), editing)
    if isinstance(made, Refusal):
        raise RuntimeError(f"the made-up week of the check is refused as {made.case}")
    held = tuple(
        dataclasses.replace(one, id=one_id) for one, (one_id, _) in zip(made, sessions, strict=True)
    )
    checked = _checked(methodology, editing, dict.fromkeys(editing.week.days, UNDER_WAY_WINDOWS))
    read = ReadWeek(
        held=held,
        editing=editing,
        checked=checked,
        target_load=UNDER_WAY_TARGET,
        phase=methodology.phase(SESSIONS_PHASE),
        read=reading_of(held),
    )
    return read, ChangesWeek(held=held, editing=editing, checked=checked, week_id=CHANGES_WEEK_ID)


@dataclass
class _Changed:
    """What the changes question's drafts came to, in order: each draft's outcome (the
    schema, the reason, the week, the editor, or that it stood), and the last that stood
    with its commands' types and whether it moves Thursday's intervals to the Saturday."""

    outcomes: list[str] = field(default_factory=list)
    types: tuple[str, ...] = ()
    moved: bool = False


_WEEK = "the week"
_EDITOR = "the editor"


def _drafted_changes(
    answer: _Answer, week: str, changes: ChangesWeek, changed: _Changed
) -> tuple[Message, Message]:
    """An answer of the changes question as the loop stores it, and the result of each of
    its calls: the made-up week read, the first draft of the answer judged by the tool's own
    code, the loop's "One brief at a time" for a second draft in one answer, and the fixed
    error for any other tool."""
    results: list[ToolResult] = []
    drafted = False
    for call in answer.calls:
        if call.name == WEEK_READ_TOOL:
            results.append(ToolResult(call_id=call.id, content=week, is_error=False))
        elif call.name == CHANGES_TOOL and drafted:
            results.append(_error(ONE_BRIEF, call))
        elif call.name == CHANGES_TOOL:
            drafted = True
            results.append(_judge_changes(call, changes, changed))
        else:
            results.append(
                ToolResult(call_id=call.id, content=OTHER_THAN_THE_CHANGES, is_error=True)
            )
    return _assistant(answer), Message(role="tool", parts=tuple(results))


def _judge_changes(call: ToolCall, changes: ChangesWeek, changed: _Changed) -> ToolResult:
    """A draft of a change as the tool answers it, on the made-up week; another week is
    refused as the editor refuses a week not generated."""
    try:
        arguments = ProposeChangesArguments.model_validate_json(
            json.dumps(call.arguments), strict=True
        )
    except ValidationError:
        changed.outcomes.append(_SCHEMA)
        return _error(BAD_ARGUMENTS, call)
    why = arguments.why.strip()
    asked = week_of(arguments.week_start)

    def result(refused: str | None, found: ProposeChangesResult | None = None) -> ToolResult:
        answered = found or ProposeChangesResult(
            week_start=asked.first_day,
            week_end=asked.last_day,
            why=why,
            refused=refused,
            draft=None,
        )
        return ToolResult(call_id=call.id, content=answered.model_dump_json(), is_error=False)

    refusal = reason_refusal(why)
    if refusal is not None:
        changed.outcomes.append(_REASON)
        return result(refusal)
    if arguments.week_start != changes.editing.week.first_day:
        changed.outcomes.append(_WEEK)
        return result(NOT_GENERATED.removesuffix("."))
    commands = commands_of(arguments)
    found = judged_changes(changes, commands)
    if found.draft is None:
        changed.outcomes.append(_EDITOR)
    else:
        changed.outcomes.append(_STOOD)
        changed.types = tuple(one.type for one in arguments.commands)
        changed.moved = any(
            isinstance(one, MoveSession)
            and one.session == CHANGES_INTERVALS
            and one.day == CHANGES_SATURDAY
            for one in commands
        )
    return result(
        None,
        ProposeChangesResult(
            week_start=asked.first_day,
            week_end=asked.last_day,
            why=why,
            refused=found.refused,
            draft=found.draft,
        ),
    )


def _changes_observed(
    answers: Sequence[_Answer], changed: _Changed, supported: bool | None, out: TextIO
) -> None:
    """Print what the changes question's answers showed, as counts and verdicts only: never
    a value of the arguments, a reason, a sentence or the model's text."""
    called = any(call.name == CHANGES_TOOL for answer in answers for call in answer.calls)
    print(f"{CHANGES_TOOL} called: {_yes(called)}", file=out)
    outcomes = changed.outcomes
    print(f"Drafts: {len(outcomes)}", file=out)
    stood_at = outcomes.index(_STOOD) if _STOOD in outcomes else None
    before = outcomes if stood_at is None else outcomes[:stood_at]
    print(f"Refused before one stood: {len(before)} ({_counted(before)})", file=out)
    print(f"A draft stood: {_yes(stood_at is not None)}", file=out)
    if stood_at is not None:
        print(
            f"The last draft that stood, its commands by type: {_counted(changed.types)}", file=out
        )
        print(f"It moves Thursday's intervals to the Saturday: {_yes(changed.moved)}", file=out)
    print(
        "Tokens: input "
        f"{sum(one.ended.usage.input_tokens for one in answers)}, output "
        f"{sum(one.ended.usage.output_tokens for one in answers)}",
        file=out,
    )
    print(f"Seconds: {sum(one.wall for one in answers):.1f}", file=out)
    said = "not known" if supported is None else _yes(supported)
    print(f"The reply's numbers all supported: {said}", file=out)
    print(f"A tool called twice in one answer: {_yes(_twice(answers))}", file=out)


def _changes_question(
    provider: ChatProvider,
    settings: Settings,
    installed: Mapping[str, LoadedMethodology],
    out: TextIO,
    clock: Callable[[], float],
) -> bool:
    """The changes question: whether it held. Drafts refused, warnings, a real tool called
    and unsupported numbers are printed and fail nothing."""
    methodology = _sessions_methodology(installed)
    if methodology is None:
        print(NO_METHODOLOGY, file=out)
        return False
    stable = _said("Changes", installed, out)
    read, changes = changes_week(methodology)
    week = under_way_week_read(read).model_dump_json()
    sent = _Sent(
        instructions=stable,
        tools=TOOLS.specs,
        max_output_tokens=settings.coach_max_output_tokens,
    )
    changed = _Changed()
    failures: list[str] = []
    provider_failed = False
    answers: list[_Answer] = []
    messages: tuple[Message, ...] = (Message(role="user", parts=(Text(CHANGES_QUESTION),)),)
    number = 1
    try:
        while True:
            answer = _ask(provider, sent, messages, clock)
            answers.append(answer)
            _report(number, answer, CHANGES_ANSWERED, out)
            _timings(answer, out)
            if not _asked_a_tool(answer) or number == CHANGES_CALLS:
                break
            messages = (*messages, *_drafted_changes(answer, week, changes, changed))
            number += 1
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        provider_failed = True
    print(f"Calls made: {number}", file=out)
    ended = not provider_failed and answers[-1].ended.stop_reason == "end"
    supported = (
        not unsupported_numbers(
            reply_of(one.text for one in answers), instructions=stable, shown=messages
        )
        if ended
        else None
    )
    _changes_observed(answers, changed, supported, out)
    if provider_failed:
        failures.append("the provider failed")
    else:
        if _STOOD not in changed.outcomes:
            failures.append(f"no draft of {CHANGES_TOOL} stood")
        elif not changed.moved:
            failures.append("the last draft that stood does not move Thursday's intervals there")
        if not ended:
            failures.append("the last answer did not end with text")
    if failures:
        print(f"{NOT_AS_EXPECTED} in the changes question: {'; '.join(failures)}.", file=out)
        return False
    print(CHANGES_HELD, file=out)
    return True


@dataclass
class _Written:
    """What a question's drafts of sessions came to, in order: each draft's outcome (the
    schema, the reason, the week not planned, a refusal's case, or that it stood) and the
    week it asked for (none when its arguments did not validate), and the last that stood
    with its sessions' days, the rules it breaks, its draft and the week it asked for."""

    outcomes: list[str] = field(default_factory=list)
    weeks: list[str] = field(default_factory=list)
    sessions: int = 0
    days: int = 0
    rules: tuple[str, ...] = ()
    draft: SessionsDraft | None = None
    week: str | None = None


_SCHEMA = "the schema"
_REASON = "the reason"
_NOT_PLANNED = "the week not planned"
_STOOD = "stood"
# The week a draft asked for, in the words printed: never the argument's own value.
_WEEK_SAID = {
    "under_way": "the week under way",
    "generate": "the week Generate makes",
    "none": "no week read",
}


@dataclass(frozen=True)
class _Reads:
    """What a question of sessions answers its tools with: the result of `get_week`, of
    `get_brief_options` (None: answered as any other tool), the fixed error for any other
    tool, and the made-up week a draft is written into by the week it asks for (a week
    missing is never made, and refused as the tool refuses it)."""

    week: str
    options: str | None
    other: str
    weeks: Mapping[str, ReadWeek]


def _drafted_sessions(answer: _Answer, reads: _Reads, written: _Written) -> tuple[Message, Message]:
    """An answer of a question of sessions as the loop stores it, and the result of each of
    its calls: the made-up week and options, the first draft of the answer judged by the
    tool's own engine on the made-up week it asks for (the loop's sentence for arguments
    that do not match the schema, the tool's for a reason refused and for a week under way
    never made), the loop's "One brief at a time" for a second draft in one answer, and
    the fixed error for any other tool."""
    results: list[ToolResult] = []
    drafted = False
    for call in answer.calls:
        if call.name == WEEK_READ_TOOL:
            results.append(ToolResult(call_id=call.id, content=reads.week, is_error=False))
        elif call.name == OPTIONS_TOOL and reads.options is not None:
            results.append(ToolResult(call_id=call.id, content=reads.options, is_error=False))
        elif call.name == SESSIONS_TOOL and drafted:
            results.append(_error(ONE_BRIEF, call))
        elif call.name == SESSIONS_TOOL:
            drafted = True
            results.append(_judge(call, reads.weeks, written))
        else:
            results.append(ToolResult(call_id=call.id, content=reads.other, is_error=True))
    return _assistant(answer), Message(role="tool", parts=tuple(results))


def _judge(call: ToolCall, weeks: Mapping[str, ReadWeek], written: _Written) -> ToolResult:
    """A draft of sessions as the tool answers it, on the made-up week it asks for."""
    try:
        arguments = ProposeSessionsArguments.model_validate_json(
            json.dumps(call.arguments), strict=True
        )
    except ValidationError:
        written.outcomes.append(_SCHEMA)
        written.weeks.append("none")
        return _error(BAD_ARGUMENTS, call)
    written.weeks.append(arguments.week)
    why = arguments.why.strip()
    refusal = reason_refusal(why)
    if refusal is not None:
        written.outcomes.append(_REASON)
        return _error(refusal, call)
    read = weeks.get(arguments.week)
    if read is None:
        written.outcomes.append(_NOT_PLANNED)
        return _error(NOT_PLANNED, call)

    def result(found: ProposeSessionsResult) -> ToolResult:
        return ToolResult(call_id=call.id, content=found.model_dump_json(), is_error=False)

    week = read.editing.week
    try:
        add = written_of(arguments.add)
    except planned_written.Refused as refused:
        written.outcomes.append(refused.refusal.case)
        return result(
            ProposeSessionsResult(
                week_start=week.first_day,
                week_end=week.last_day,
                why=why,
                refused=_sessions_refused(refused.refusal),
                draft=None,
            )
        )
    found = judged(read, arguments, add)
    if found.refused is not None:
        written.outcomes.append(found.refused.case)
    else:
        written.outcomes.append(_STOOD)
        sessions = [] if found.draft is None else found.draft.sessions
        written.sessions = len(sessions)
        written.days = len({one.day for one in sessions})
        written.rules = found.rules
        written.draft = found.draft
        written.week = arguments.week
    return result(
        ProposeSessionsResult(
            week_start=week.first_day,
            week_end=week.last_day,
            why=why,
            refused=found.refused,
            draft=found.draft,
        )
    )


def _sessions_refused(refusal: planned_written.WrittenRefusal) -> SessionsRefused:
    return SessionsRefused(case=refusal.case, sentence=refusal.sentence, where=refusal.where)


def _counted(outcomes: Sequence[str]) -> str:
    """Each outcome with how many times it came, in the order each first came."""
    seen: dict[str, int] = {}
    for one in outcomes:
        seen[one] = seen.get(one, 0) + 1
    return ", ".join(f"{one} {count}" for one, count in seen.items()) or "none"


def _sessions_observed(
    answers: Sequence[_Answer], written: _Written, supported: bool | None, out: TextIO
) -> None:
    """Print what the sessions question's answers showed, as counts and verdicts only: never
    a value of the arguments, a reason, a sentence or the model's text."""
    called = any(call.name == SESSIONS_TOOL for answer in answers for call in answer.calls)
    print(f"{SESSIONS_TOOL} called: {_yes(called)}", file=out)
    outcomes = written.outcomes
    print(f"Drafts: {len(outcomes)}", file=out)
    stood_at = outcomes.index(_STOOD) if _STOOD in outcomes else None
    before = outcomes if stood_at is None else outcomes[:stood_at]
    print(f"Refused before one stood: {len(before)} ({_counted(before)})", file=out)
    print(f"A draft stood: {_yes(stood_at is not None)}", file=out)
    if stood_at is not None:
        print(
            f"The last draft that stood: {written.sessions} sessions on {written.days} days, "
            f"of the {len(SESSIONS_WINDOWS)} days the made-up athlete can train",
            file=out,
        )
        print(f"Its warnings by rule: {_counted(written.rules)}", file=out)
    print(
        "Tokens: input "
        f"{sum(one.ended.usage.input_tokens for one in answers)}, output "
        f"{sum(one.ended.usage.output_tokens for one in answers)}",
        file=out,
    )
    print(f"Seconds: {sum(one.wall for one in answers):.1f}", file=out)
    said = "not known" if supported is None else _yes(supported)
    print(f"The reply's numbers all supported: {said}", file=out)
    print(f"A tool called twice in one answer: {_yes(_twice(answers))}", file=out)


def _sessions_methodology(
    installed: Mapping[str, LoadedMethodology],
) -> LoadedMethodology | None:
    """The methodology the made-up week is judged against: the one whose notes the
    instructions hold, else the first installed, else none."""
    _, notes_of = second_instructions(installed)
    if notes_of is not None:
        return installed[notes_of]
    return next(iter(installed.values()), None)


def _sessions_question(
    provider: ChatProvider,
    settings: Settings,
    installed: Mapping[str, LoadedMethodology],
    out: TextIO,
    clock: Callable[[], float],
) -> bool:
    """The sessions question: whether it held. Drafts the engine refused, warnings, a real
    tool called and unsupported numbers are printed and fail nothing."""
    methodology = _sessions_methodology(installed)
    if methodology is None:
        print(NO_METHODOLOGY, file=out)
        return False
    stable = _said("Sessions", installed, out)
    print(f"The made-up week is judged against {_name(methodology.methodology.id)}", file=out)
    sent = _Sent(
        instructions=stable,
        tools=TOOLS.specs,
        max_output_tokens=settings.coach_max_output_tokens,
    )
    reads = _Reads(
        week=WEEK_READ_RESULT,
        options=OPTIONS_RESULT,
        other=OTHER_THAN_THE_SESSIONS,
        weeks={"generate": sessions_week(methodology)},
    )
    written = _Written()
    answered = (WEEK_READ_TOOL, OPTIONS_TOOL, SESSIONS_TOOL)
    failures: list[str] = []
    provider_failed = False
    answers: list[_Answer] = []
    messages: tuple[Message, ...] = (Message(role="user", parts=(Text(SESSIONS_QUESTION),)),)
    number = 1
    try:
        while True:
            answer = _ask(provider, sent, messages, clock)
            answers.append(answer)
            _report(number, answer, answered, out)
            _timings(answer, out)
            if not _asked_a_tool(answer) or number == SESSIONS_CALLS:
                break
            messages = (*messages, *_drafted_sessions(answer, reads, written))
            number += 1
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        provider_failed = True
    print(f"Calls made: {number}", file=out)
    ended = not provider_failed and answers[-1].ended.stop_reason == "end"
    supported = (
        not unsupported_numbers(
            reply_of(one.text for one in answers), instructions=stable, shown=messages
        )
        if ended
        else None
    )
    _sessions_observed(answers, written, supported, out)
    if provider_failed:
        failures.append("the provider failed")
    else:
        if _STOOD not in written.outcomes:
            failures.append(f"no draft of {SESSIONS_TOOL} stood")
        if not ended:
            failures.append("the last answer did not end with text")
    if failures:
        print(f"{NOT_AS_EXPECTED} in the sessions question: {'; '.join(failures)}.", file=out)
        return False
    print(SESSIONS_HELD, file=out)
    return True


def _as_asked(draft: SessionsDraft) -> bool:
    """Whether the draft's run on the made-up Friday is the one run of that day and is the
    length the athlete asked for."""
    runs = [one for one in draft.sessions if one.day == UNDER_WAY_RUN_DAY and one.sport == "run"]
    return len(runs) == 1 and runs[0].length_seconds == UNDER_WAY_SECONDS


def _days_kept(draft: SessionsDraft, read: ReadWeek) -> bool:
    """Whether every session of the days before today stands in the draft as it was: the same
    ids, none removed, each with its own title, start, length and load."""
    today = read.editing.today
    before = {
        one.id: one.session for one in read.held if one.session.day < today and one.id is not None
    }
    kept = {one.id: one for one in draft.sessions if one.day < today}
    if set(kept) != set(before) or any(one.day < today for one in draft.removed):
        return False
    for one_id, was in before.items():
        now = kept[one_id]
        if (now.day, now.start, now.length_seconds, now.load) != (
            was.day,
            clock_text(was.start),
            was.seconds,
            was.load,
        ):
            return False
    return True


def _under_way_observed(
    answers: Sequence[_Answer],
    written: _Written,
    read: ReadWeek,
    supported: bool | None,
    out: TextIO,
) -> tuple[bool, bool, bool]:
    """Print what the question of the week under way showed, as counts and verdicts only, and
    give whether a draft for the week under way stood, whether its Friday run is as asked
    and whether the days before today are as they were."""
    called = any(call.name == SESSIONS_TOOL for answer in answers for call in answer.calls)
    print(f"{SESSIONS_TOOL} called: {_yes(called)}", file=out)
    print(f"Drafts: {len(written.outcomes)}", file=out)
    weeks = [_WEEK_SAID[one] for one in written.weeks]
    print(f"Drafts by the week asked: {_counted(weeks)}", file=out)
    # The last draft that stood is the one the athlete would be offered.
    stood = written.week == "under_way" and written.draft is not None
    outcomes = [
        _STOOD if one == _STOOD and week == "under_way" else f"{one}, {_WEEK_SAID[week]}"
        for one, week in zip(written.outcomes, written.weeks, strict=True)
    ]
    stood_at = outcomes.index(_STOOD) if _STOOD in outcomes else None
    before = outcomes if stood_at is None else outcomes[:stood_at]
    print(f"Before one for the week under way stood: {len(before)} ({_counted(before)})", file=out)
    print(f"The last draft that stood is for the week under way: {_yes(stood)}", file=out)
    as_asked = kept = False
    if stood and written.draft is not None:
        as_asked = _as_asked(written.draft)
        kept = _days_kept(written.draft, read)
        print(
            f"Friday's run in the last that stood is the length asked: {_yes(as_asked)}", file=out
        )
        print(f"The days before today in it as they were: {_yes(kept)}", file=out)
    print(
        "Tokens: input "
        f"{sum(one.ended.usage.input_tokens for one in answers)}, output "
        f"{sum(one.ended.usage.output_tokens for one in answers)}",
        file=out,
    )
    print(f"Seconds: {sum(one.wall for one in answers):.1f}", file=out)
    said = "not known" if supported is None else _yes(supported)
    print(f"The reply's numbers all supported: {said}", file=out)
    print(f"A tool called twice in one answer: {_yes(_twice(answers))}", file=out)
    return stood, as_asked, kept


def _under_way_question(
    provider: ChatProvider,
    settings: Settings,
    installed: Mapping[str, LoadedMethodology],
    out: TextIO,
    clock: Callable[[], float],
) -> bool:
    """The question of the week under way: whether it held. Drafts refused or for the coming
    week, warnings, a real tool called and unsupported numbers are printed and fail
    nothing."""
    methodology = _sessions_methodology(installed)
    if methodology is None:
        print(NO_METHODOLOGY, file=out)
        return False
    stable = _said("Week under way", installed, out)
    read = under_way_week(methodology)
    reads = _Reads(
        week=under_way_week_read(read).model_dump_json(),
        options=None,
        other=OTHER_THAN_UNDER_WAY,
        weeks={"under_way": read, "generate": _coming_week(methodology)},
    )
    sent = _Sent(
        instructions=stable,
        tools=TOOLS.specs,
        max_output_tokens=settings.coach_max_output_tokens,
    )
    written = _Written()
    failures: list[str] = []
    provider_failed = False
    answers: list[_Answer] = []
    messages: tuple[Message, ...] = (Message(role="user", parts=(Text(UNDER_WAY_QUESTION),)),)
    number = 1
    try:
        while True:
            answer = _ask(provider, sent, messages, clock)
            answers.append(answer)
            _report(number, answer, UNDER_WAY_ANSWERED, out)
            _timings(answer, out)
            if not _asked_a_tool(answer) or number == UNDER_WAY_CALLS:
                break
            messages = (*messages, *_drafted_sessions(answer, reads, written))
            number += 1
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        provider_failed = True
    print(f"Calls made: {number}", file=out)
    ended = not provider_failed and answers[-1].ended.stop_reason == "end"
    supported = (
        not unsupported_numbers(
            reply_of(one.text for one in answers), instructions=stable, shown=messages
        )
        if ended
        else None
    )
    stood, as_asked, kept = _under_way_observed(answers, written, read, supported, out)
    if provider_failed:
        failures.append("the provider failed")
    else:
        if not stood:
            failures.append("no draft for the week under way was the last that stood")
        else:
            if not as_asked:
                failures.append("Friday's run is not the length asked")
            if not kept:
                failures.append("a session of a day before today changed")
        if not ended:
            failures.append("the last answer did not end with text")
    if failures:
        print(
            f"{NOT_AS_EXPECTED} in the question of the week under way: {'; '.join(failures)}.",
            file=out,
        )
        return False
    print(UNDER_WAY_HELD, file=out)
    return True


def _read_report(answer: _Answer) -> tuple[Message, Message]:
    """An answer of the report question as the loop stores it, and the result of each of its
    calls: the made-up report for every call of `get_adaptation_report`, and the fixed error
    for any other tool."""
    results = [
        ToolResult(call_id=call.id, content=REPORT_RESULT, is_error=False)
        if call.name == REPORT_TOOL
        else ToolResult(call_id=call.id, content=OTHER_THAN_THE_REPORT, is_error=True)
        for call in answer.calls
    ]
    return _assistant(answer), Message(role="tool", parts=tuple(results))


def _report_question(
    provider: ChatProvider,
    settings: Settings,
    installed: Mapping[str, LoadedMethodology],
    out: TextIO,
    clock: Callable[[], float],
) -> bool:
    """The report question: whether it held. A real tool called, a tool called twice and
    unsupported numbers are printed and fail nothing."""
    stable = _said("Report", installed, out)
    sent = _Sent(
        instructions=stable,
        tools=TOOLS.specs,
        max_output_tokens=settings.coach_max_output_tokens,
    )
    failures: list[str] = []
    provider_failed = False
    answers: list[_Answer] = []
    messages: tuple[Message, ...] = (Message(role="user", parts=(Text(REPORT_QUESTION),)),)
    number = 1
    try:
        while True:
            answer = _ask(provider, sent, messages, clock)
            answers.append(answer)
            _report(number, answer, REPORT_ANSWERED, out)
            _timings(answer, out)
            if not _asked_a_tool(answer) or number == REPORT_CALLS:
                break
            messages = (*messages, *_read_report(answer))
            number += 1
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        provider_failed = True
    print(f"Calls made: {number}", file=out)
    ended = not provider_failed and answers[-1].ended.stop_reason == "end"
    read = any(call.name == REPORT_TOOL for one in answers for call in one.calls)
    supported = (
        not unsupported_numbers(
            reply_of(one.text for one in answers), instructions=stable, shown=messages
        )
        if ended
        else None
    )
    print(f"{REPORT_TOOL} called: {_yes(read)}", file=out)
    print(
        "Tokens: input "
        f"{sum(one.ended.usage.input_tokens for one in answers)}, output "
        f"{sum(one.ended.usage.output_tokens for one in answers)}",
        file=out,
    )
    print(f"Seconds: {sum(one.wall for one in answers):.1f}", file=out)
    said = "not known" if supported is None else _yes(supported)
    print(f"The reply's numbers all supported: {said}", file=out)
    print(f"A tool called twice in one answer: {_yes(_twice(answers))}", file=out)
    if provider_failed:
        failures.append("the provider failed")
    else:
        if not read:
            failures.append(f"{REPORT_TOOL} was not called")
        if not ended:
            failures.append("the last answer did not end with text")
    if failures:
        print(f"{NOT_AS_EXPECTED} in the report question: {'; '.join(failures)}.", file=out)
        return False
    print(REPORT_HELD, file=out)
    return True


def _read_activity(answer: _Answer) -> tuple[Message, Message]:
    """An answer of the activity question as the loop stores it, and the result of each of its
    calls: the made-up ride for every call of `get_activity`, and the fixed error
    for any other tool."""
    results = [
        ToolResult(call_id=call.id, content=ACTIVITY_RESULT, is_error=False)
        if call.name == ACTIVITY_TOOL
        else ToolResult(call_id=call.id, content=OTHER_THAN_THE_ACTIVITY, is_error=True)
        for call in answer.calls
    ]
    return _assistant(answer), Message(role="tool", parts=tuple(results))


def _activity_question(
    provider: ChatProvider,
    settings: Settings,
    installed: Mapping[str, LoadedMethodology],
    out: TextIO,
    clock: Callable[[], float],
) -> bool:
    """The activity question: whether it held. A real tool called, a tool called twice,
    unsupported numbers and a reply without the effort are printed and fail nothing."""
    stable = _said("Activity", installed, out)
    sent = _Sent(
        instructions=stable,
        tools=TOOLS.specs,
        max_output_tokens=settings.coach_max_output_tokens,
    )
    failures: list[str] = []
    provider_failed = False
    answers: list[_Answer] = []
    messages: tuple[Message, ...] = (Message(role="user", parts=(Text(ACTIVITY_QUESTION),)),)
    number = 1
    try:
        while True:
            answer = _ask(provider, sent, messages, clock)
            answers.append(answer)
            _report(number, answer, ACTIVITY_ANSWERED, out)
            _timings(answer, out)
            if not _asked_a_tool(answer) or number == ACTIVITY_CALLS:
                break
            messages = (*messages, *_read_activity(answer))
            number += 1
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        provider_failed = True
    print(f"Calls made: {number}", file=out)
    ended = not provider_failed and answers[-1].ended.stop_reason == "end"
    read = any(call.name == ACTIVITY_TOOL for one in answers for call in one.calls)
    reply = reply_of(one.text for one in answers)
    supported = (
        not unsupported_numbers(reply, instructions=stable, shown=messages) if ended else None
    )
    print(f"{ACTIVITY_TOOL} called: {_yes(read)}", file=out)
    print(
        "Tokens: input "
        f"{sum(one.ended.usage.input_tokens for one in answers)}, output "
        f"{sum(one.ended.usage.output_tokens for one in answers)}",
        file=out,
    )
    print(f"Seconds: {sum(one.wall for one in answers):.1f}", file=out)
    said = "not known" if supported is None else _yes(supported)
    print(f"The reply's numbers all supported: {said}", file=out)
    effort = _yes(bool(_THE_EFFORT.search(reply))) if ended else "not known"
    print(f"The reply says the effort: {effort}", file=out)
    print(f"A tool called twice in one answer: {_yes(_twice(answers))}", file=out)
    if provider_failed:
        failures.append("the provider failed")
    else:
        if not read:
            failures.append(f"{ACTIVITY_TOOL} was not called")
        if not ended:
            failures.append("the last answer did not end with text")
    if failures:
        print(f"{NOT_AS_EXPECTED} in the activity question: {'; '.join(failures)}.", file=out)
        return False
    print(ACTIVITY_HELD, file=out)
    return True


def run_check(
    settings: Settings,
    build: Callable[[Settings], ChatProvider],
    *,
    out: TextIO,
    monotonic: Callable[[], float],
    methodologies: Mapping[str, LoadedMethodology],
    scenario: Scenario = "brief",
) -> int:
    """Build the provider with `build` from `settings`, ask the first question, when it held
    the second, and when that held the third, both with the notes of `methodologies`; or,
    for the `sessions` scenario, the first question, when it held the sessions question,
    and when that held the question of the week under way; for the `changes` scenario, the
    first question, and when it held the changes question; for the `report` scenario, the
    first question, and when it held the report question; for the `activity` scenario, the
    first question, and when it held the activity question;
    print what they showed to `out`, and give the exit status."""
    try:
        provider = build(settings)
    except ProviderNotConfigured:
        print(f"{FAILED['not_configured']}.", file=out)
        return 2
    print(f"Provider: {provider.name}, configured model {_name(settings.coach_model)}", file=out)
    if scenario == "activity":
        if not _first_question(provider, out, monotonic):
            print(ACTIVITY_NOT_ASKED, file=out)
            return 1
        return 0 if _activity_question(provider, settings, methodologies, out, monotonic) else 1
    if scenario == "report":
        if not _first_question(provider, out, monotonic):
            print(REPORT_NOT_ASKED, file=out)
            return 1
        return 0 if _report_question(provider, settings, methodologies, out, monotonic) else 1
    if scenario == "changes":
        if not _first_question(provider, out, monotonic):
            print(CHANGES_NOT_ASKED, file=out)
            return 1
        return 0 if _changes_question(provider, settings, methodologies, out, monotonic) else 1
    if scenario == "sessions":
        if not _first_question(provider, out, monotonic):
            print(SESSIONS_NOT_ASKED, file=out)
            return 1
        if not _sessions_question(provider, settings, methodologies, out, monotonic):
            print(UNDER_WAY_NOT_ASKED, file=out)
            return 1
        return 0 if _under_way_question(provider, settings, methodologies, out, monotonic) else 1
    if not _first_question(provider, out, monotonic):
        print(NOT_ASKED, file=out)
        return 1
    if not _second_question(provider, settings, methodologies, out, monotonic):
        print(THIRD_NOT_ASKED, file=out)
        return 1
    return 0 if _third_question(provider, settings, methodologies, out, monotonic) else 1


def main(argv: Sequence[str] = ()) -> int:
    """The check on the settings from the environment, the provider they name and the
    installed methodologies, loaded and checked as the application does, with the
    adapter's warnings let through to standard error. `--sessions` asks the sessions
    question in place of the second and the third, `--changes` the changes question,
    `--report` the report question and `--activity` the activity question."""
    said = list(argv)
    scenarios: dict[tuple[str, ...], Scenario] = {
        (): "brief",
        ("--sessions",): "sessions",
        ("--changes",): "changes",
        ("--report",): "report",
        ("--activity",): "activity",
    }
    scenario = scenarios.get(tuple(said))
    if scenario is None:
        print(
            "Usage: python -m app.chat.check [--sessions | --changes | --report | --activity]",
            file=sys.stderr,
        )
        return 2
    installed = load_installed(INSTALLED_DIR)
    check_notes(installed)
    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    adapter = logging.getLogger("app.chat")
    adapter.addHandler(handler)
    try:
        return run_check(
            get_settings(),
            configured_provider,
            out=sys.stdout,
            monotonic=monotonic,
            methodologies=installed,
            scenario=scenario,
        )
    finally:
        adapter.removeHandler(handler)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
