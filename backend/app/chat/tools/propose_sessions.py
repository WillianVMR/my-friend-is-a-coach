"""The tool `propose_sessions`: the coach writes sessions of the week Generate makes now, or
of the week under way (spec 15; step C4 of the coach).

The coach gives the structure of each session (day, start, sport, environment, title,
purpose, steps and repeats, each step's range of its anchor); the engine works out
every number (targets, lengths, loads, zones, category, key, reason) and the week's
warnings, and nothing is stored: the athlete uses the draft from the card the panel
shows, never the coach. One shape covers a whole new week (`remove_all` and every
session in `add`) and a single change (one id in `remove`, one session in `add`).

A draft that cannot be is answered as a result, never an error, so the coach reads
why and writes it again: `refused`, with its case, its fixed sentence and where it is
(`SessionsRefused`). Everything else a week rule finds is a warning of the draft.

The week is the argument `week`: `generate`, the week Generate makes now (`next_week`),
or `under_way`, the week that holds today on the athlete's calendar (`week_of`; decided by
the athlete on 2026-12-15). A week under way is judged as a planned week is: the engine
keeps the sessions of the days before today and the locked ones (`past_day`,
`locked_session`), and today is open. On a Monday not yet planned the week under way is
the week Generate makes, and is that week as `generate` has it; a week under way never
made is refused with `NOT_PLANNED`. A call stored before `week` was an argument has no
key, and reads as `generate` (its default; R141).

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

import dataclasses
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.api.plan import WHY_MOST, WHY_TOO_LONG, SessionRepeat, SessionStep, session_items
from app.api.planned import made_session
from app.athlete.availability import clock_text
from app.athlete.inputs import Refused
from app.athlete.thresholds import today_of
from app.athlete.week import Week, week_of
from app.chat.numbers import holds_a_number
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import DoublePlace, double_place, the_athlete
from app.chat.tools.propose_brief import DraftSportSum
from app.chat.tools.week import WeekWarning
from app.db.models import Athlete, PlanWeek
from app.editing import store as editing
from app.editing.commands import Editing, Held, Refusal, WriteSessions, apply
from app.editing.preview import Checked, Preview, preview, reading_of
from app.methodology.schema import Category, Environment, Methodology, Sport
from app.planner import store as plans
from app.planner import written as planned_written
from app.planner.model import (
    WRITTEN_PURPOSE_MAX,
    WRITTEN_TITLE_MAX,
    Anchor,
    PlannedSession,
    StepKind,
)
from app.planner.plan import BriefRefusal, MadePlan, refusal_text, title_of
from app.planner.reads import next_week
from app.planner.stored import distance_planned, parameters, snapshot_from_json, sports_planned
from app.planner.written import (
    REPEAT_MAX,
    REPEAT_MIN,
    REPEAT_STEPS_MAX,
    SESSION_SECONDS_MAX,
    STEP_METRES_MAX,
    STEP_METRES_MIN,
    STEP_SECONDS_MAX,
    STEP_SECONDS_MIN,
    STEPS_MAX,
    RefusalCase,
)

# --- the arguments ----------------------------------------------------------------------------


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WrittenStep(_Closed):
    """A stretch of a session at one range of one anchor."""

    kind: StepKind = Field(description="warmup, work, recovery or cooldown.")
    seconds: int | None = Field(
        description=(
            f"Its length in whole seconds, from {STEP_SECONDS_MIN} to {STEP_SECONDS_MAX};"
            " null when `metres` is given. Exactly one of the two."
        )
    )
    metres: int | None = Field(
        description=(
            f"Its distance in whole metres, from {STEP_METRES_MIN} to {STEP_METRES_MAX}, for a swim"
            " step against css"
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

    repeat: int = Field(
        description=f"How many times, a whole number from {REPEAT_MIN} to {REPEAT_MAX}."
    )
    steps: list[WrittenStep] = Field(
        description=f"From 1 to {REPEAT_STEPS_MAX} steps; no repeat inside a repeat."
    )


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
    title: str = Field(
        description=(
            f"Its title, one line of 1 to {WRITTEN_TITLE_MAX} characters, in the language the"
            " athlete writes in."
        )
    )
    purpose: str = Field(
        description=(
            f"Why this session, one line of 1 to {WRITTEN_PURPOSE_MAX} characters, in the"
            " language the athlete writes in, shown on its page to the athlete."
        )
    )
    long: bool = Field(
        default=False, description="Whether it is the week's long session of its sport."
    )
    steps: list[WrittenStep | WrittenRepeat] = Field(
        description=(
            f"From 1 to {STEPS_MAX} items in the order they are done, each a step or a repeat."
            f" The whole session is at most {SESSION_SECONDS_MAX} seconds."
        )
    )


# Which week a draft of sessions is written into: the week Generate makes now, or the week
# that holds today (decided by the athlete on 2026-12-15).
WeekAsked = Literal["generate", "under_way"]


class ProposeSessionsArguments(_Closed):
    # Before the others, since it says which week they name. Its default reads a call
    # stored before it was an argument (R141); the schema a provider is told about
    # requires it, as it requires `long`.
    week: WeekAsked = Field(
        default="generate",
        description=(
            "Which week the draft is for. generate: the week Generate makes now, the coming"
            " week from a Tuesday on, this week on a Monday it is not yet planned. under_way:"
            " the week that holds today, to change sessions of a week already begun; it must"
            " have been made already (generated before it started or on its Monday). Either"
            " way the sessions of days before today and locked sessions stay as they are;"
            " today's may be removed or added."
        ),
    )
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
            "Your reason for the draft, in plain words with no number, in the language the"
            f" athlete writes in; at most {WHY_MOST} characters. The athlete reads it on the"
            " draft's card."
        )
    )


# --- the result -------------------------------------------------------------------------------

# Why a draft cannot be, each with its fixed sentence (`app.planner.written.SENTENCES`); a
# draft with one of them is refused whole. The planner's own ten: one set of cases and
# sentences for the tool, the draft and the command that writes it.
RefusedCase = RefusalCase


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
    # What the draft read of the week, for the route that uses it to know the week is
    # still as read: `app.editing.preview.reading_of` of a stored week's sessions, or
    # `UNMADE` and that of the week Generate would make, for a week not planned yet.
    # Not for the coach or the athlete; never shown.
    read: str


class ProposeSessionsResult(BaseModel):
    # The week drafted, Monday to Sunday: the week Generate makes now, or the week under
    # way, as the arguments asked.
    week_start: date
    week_end: date
    # The coach's reason, trimmed.
    why: str
    # Why the engine refuses the draft; null when it is a draft. Change it and draft again.
    refused: SessionsRefused | None
    # Null when refused.
    draft: SessionsDraft | None


# --- the draft --------------------------------------------------------------------------------

# The fixed sentences the reason is refused with, as a brief's reason is judged
# (`app.chat.tools.propose_brief`), said of a draft of sessions.
NO_REASON = "A draft needs its reason"
REASON_HOLDS_A_NUMBER = (
    "The reason holds no number. Write it in plain words; the draft's sessions show the numbers"
)

# What a draft of a week not planned yet read begins with, before the reading of the week
# Generate would make (`reading_of` of its sessions, which have no id). No reading of a
# stored week begins so: that is 64 hexadecimal characters alone.
UNMADE = "unmade:"

# The fixed sentence a draft for the week under way is refused with when that week was never
# made (decided by the athlete on 2026-12-15), without the last full stop, as the tool's
# refusals are written.
NOT_PLANNED = (
    "This week is not planned: a week under way can be changed only when it was made"
    " before it started or on its Monday"
)


def written_of(add: Sequence[WrittenSession]) -> tuple[planned_written.WrittenSession, ...]:
    """The planner's written sessions of the draft's `add`, in order: the one reading of a
    draft's sessions, which the tool asks and the conversation's read and the route ask
    of the stored arguments. Raises `planned_written.Refused` (`not_a_shape`) with its
    `where` named from the arguments (`add[2].steps[0].range`)."""
    found: list[planned_written.WrittenSession] = []
    for index, one in enumerate(add):
        try:
            found.append(planned_written.parse_session(one.model_dump(mode="json")))
        except planned_written.Refused as refused:
            raise planned_written.Refused(refused.refusal.within(f"add[{index}]")) from None
    return tuple(found)


def command_of(
    arguments: ProposeSessionsArguments, add: Sequence[planned_written.WrittenSession]
) -> WriteSessions:
    """The editor's command that writes the draft into its week."""
    return WriteSessions(
        remove=tuple(arguments.remove), add=tuple(add), remove_all=arguments.remove_all
    )


def _refused(refusal: planned_written.WrittenRefusal) -> SessionsRefused:
    return SessionsRefused(case=refusal.case, sentence=refusal.sentence, where=refusal.where)


@dataclass(frozen=True)
class ReadWeek:
    """The week a draft is written into, as the editor holds it: its sessions, what the
    commands are applied in, what the week is judged against, its target load, the
    phase of its file a double day is judged by, and what the draft read of it. The
    tool reads it from the database; the real-call check (`app.chat.check`) builds an
    invented one in memory."""

    held: tuple[Held, ...]
    editing: Editing
    checked: Checked
    target_load: float
    phase: Methodology
    read: str
    # A week not planned yet, whose sessions are named by no id the coach could know.
    unmade: bool = False


def reason_refusal(why: str) -> str | None:
    """The fixed sentence a draft's reason, trimmed, is refused with; None when it stands."""
    if not why:
        return NO_REASON
    if len(why) > WHY_MOST:
        return WHY_TOO_LONG
    if holds_a_number(why):
        return REASON_HOLDS_A_NUMBER
    return None


@dataclass(frozen=True)
class Judged:
    """What the engine made of a draft on its week: why it refuses it, or the week as the
    draft would leave it, with the ids of the rules that week breaks, in the order of its
    warnings (for the real-call check, which reports rules and never sentences)."""

    refused: SessionsRefused | None
    draft: SessionsDraft | None
    rules: tuple[str, ...] = ()


def judged(
    read: ReadWeek,
    arguments: ProposeSessionsArguments,
    add: Sequence[planned_written.WrittenSession],
) -> Judged:
    """The draft applied in its week by the editor's one command and previewed: the tool's
    judgement once the week is read, with no database."""
    after = apply(read.held, (command_of(arguments, add),), read.editing)
    if isinstance(after, Refusal):
        return Judged(_command_refused(after), None)
    found = preview(read.held, after, read.checked)
    return Judged(None, _draft(read, found), tuple(one.invariant for one in found.after.violations))


def propose_sessions(
    context: ToolContext, arguments: ProposeSessionsArguments
) -> ProposeSessionsResult:
    why = arguments.why.strip()
    refusal = reason_refusal(why)
    if refusal is not None:
        raise ToolRefusal(refusal)
    athlete = the_athlete(context)
    session = context.session
    today = today_of(athlete, context.now)
    planned = plans.planned_mondays(session, athlete.id)
    week = week_asked(arguments.week, today, planned)

    def answer(
        refused: SessionsRefused | None, draft: SessionsDraft | None
    ) -> ProposeSessionsResult:
        return ProposeSessionsResult(
            week_start=week.first_day, week_end=week.last_day, why=why, refused=refused, draft=draft
        )

    try:
        add = written_of(arguments.add)
    except planned_written.Refused as refused:
        return answer(_refused(refused.refusal), None)
    try:
        read = (
            _stored(context, athlete, week.first_day)
            if week.first_day in planned
            else _unmade(context, athlete)
        )
    except Refused as refused:
        # The sentence as a route writes it, without the last full stop.
        raise ToolRefusal(refused.sentence.removesuffix(".")) from None
    found = judged(read, arguments, add)
    return answer(found.refused, found.draft)


def week_asked(asked: WeekAsked, today: date, planned: Collection[date]) -> Week:
    """The week a draft is written into: the week Generate makes now (`next_week`, its rule
    unchanged), or the week that holds today. The week under way must be planned, or be
    the week Generate makes now (an unplanned Monday); otherwise the call is refused with
    `NOT_PLANNED`. `planned` holds the Mondays of the weeks already generated."""
    generate = next_week(today, planned)
    if asked == "generate":
        return generate
    under_way = week_of(today)
    if under_way.first_day not in planned and under_way != generate:
        raise ToolRefusal(NOT_PLANNED)
    return under_way


def _stored(context: ToolContext, athlete: Athlete, week_start: date) -> ReadWeek:
    """A planned week as the editor reads it (`app.editing.store.read_week`), what a
    preview of a change reads and judges it against."""
    read = editing.read_week(
        context.session,
        athlete,
        context.methodologies,
        context.threshold_tests,
        context.now,
        week_start,
    )
    return ReadWeek(
        held=read.held,
        editing=read.editing,
        checked=read.checked,
        target_load=read.week.target_load,
        phase=read.editing.methodology.phase(read.editing.phase),
        read=reading_of(read.held),
    )


def _unmade(context: ToolContext, athlete: Athlete) -> ReadWeek:
    """The week Generate would make now with no brief, made in memory (`draft_week`) and
    held as the editor would hold it once Generate stored it: each session the engine's,
    not locked and planned, titled as Generate titles it, by day and start in the order
    built; applied in on the plan's snapshot and judged against what the editor would
    judge the stored week against (`app.editing.store.checked_of`, of a week's row built
    in memory and never added).

    The draft is answered as it will be written once Generate stored the week (the
    route that uses it makes the week first): `remove_all` takes the engine's sessions
    away, `remove` can name none of them, and none is answered with an id or as
    removed, since nothing stored is. What it read is `UNMADE` and the reading of those
    sessions with no id, which the route compares with the week it made.
    """
    session = context.session
    tests = context.threshold_tests
    draft = plans.draft_week(
        session,
        athlete,
        context.methodologies,
        tests,
        context.now,
        brief=None,
        why=None,
        by="athlete",
    )
    made = draft.made
    if isinstance(made, BriefRefusal):
        # No brief, no refused brief (`make_plan`).
        raise ToolRefusal(made.sentence)
    if not isinstance(made, MadePlan):
        # Generate's sentence as its route writes it, without the last full stop.
        raise ToolRefusal(refusal_text(made).removesuffix("."))
    first = made.outline.weeks[0]
    methodology = made.inputs.methodology
    copy = parameters(made)
    sports = sports_planned(copy)
    held = tuple(
        Held(
            id=None,
            session=one,
            title=title_of(methodology, one, tests),
            origin="engine",
            locked=False,
            status="planned",
        )
        # A stable sort, as `made_week` and the stored ids keep them.
        for one in sorted(made.built.week.sessions, key=lambda one: (one.day, one.start))
    )
    # Each given an id of its own for the command, as Generate gives each a row, so
    # that `remove_all` takes away what it will take away from the week stored; never
    # answered, never read (`reading_of` reads the sessions with no id).
    named = tuple(dataclasses.replace(one, id=uuid.uuid7()) for one in held)
    today = today_of(athlete, context.now)
    row = PlanWeek(
        week_start=first.week.first_day, phase=first.phase, planned_days=first.planned_days
    )
    return ReadWeek(
        held=named,
        editing=Editing(
            week=first.week,
            today=today,
            methodology=methodology,
            phase=first.phase,
            snapshot=snapshot_from_json(copy["snapshot"]),
            sports=sports,
            tests=tests,
            distance=distance_planned(copy),
        ),
        checked=editing.checked_of(session, athlete, today, row, methodology, sports),
        target_load=first.target_load,
        phase=methodology.phase(first.phase),
        read=UNMADE + reading_of(held),
        unmade=True,
    )


def _command_refused(refusal: Refusal) -> SessionsRefused:
    """The editor's refusal of the command as the draft's: the written refusal it carries,
    or the draft that leaves the week as it was."""
    if refusal.written is not None:
        return _refused(refusal.written)
    if refusal.case == "changes_nothing":
        return _refused(planned_written.WrittenRefusal("changes_nothing"))
    # The command stands alone and refuses only so (`WriteSessions`).
    raise RuntimeError(f"the editor refused a draft as {refusal.case}")


def _draft(read: ReadWeek, found: Preview) -> SessionsDraft:
    after = found.after
    standing = [one for one in after.sessions if one.status == "planned"]
    values = [one.session for one in standing]
    by_id = {one.id: one for one in after.sessions if one.id is not None}
    if read.unmade:
        # Nothing of a week not planned yet is stored, so nothing is named by an id.
        standing = [dataclasses.replace(one, id=None) for one in standing]
    return SessionsDraft(
        removed=[]
        if read.unmade
        else [
            SessionsRemoved(id=one.id, day=one.session.day, title=one.title)
            for one in found.before.sessions
            if one.id is not None and one.id not in by_id
        ],
        sessions=[_session(one, values, read.phase) for one in standing],
        warnings=[
            WeekWarning(
                day=one.where.day,
                start=None if one.where.start is None else clock_text(one.where.start),
                sentence=one.sentence,
            )
            for one in after.violations
        ],
        target_load=read.target_load,
        load=after.load,
        planned_seconds=after.seconds,
        by_sport=[
            DraftSportSum(
                sport=one.sport, planned_seconds=one.seconds, load=one.load, share=one.share
            )
            for one in after.by_sport
        ],
        read=read.read,
    )


def _session(
    held: Held, standing: Sequence[PlannedSession], phase: Methodology
) -> SessionsDraftSession:
    """A session of the week as it would stand, in the words of a session made and not
    stored (`made_session`), which work out its brick and its double day from the
    sessions that stand."""
    value = held.session
    made = made_session(value, held.title, standing, phase)
    return SessionsDraftSession(
        id=held.id,
        day=made.day,
        start=made.start,
        length_seconds=made.seconds,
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
        written=value.written is not None,
        purpose=None if value.written is None else value.written.purpose,
        category=value.category,
        steps=session_items(value.steps),
    )


PROPOSE_SESSIONS = Tool(
    name="propose_sessions",
    description=(
        "Drafts sessions of a week, written by you: by `week`, the week Generate makes now"
        " or the week under way (already made), whose days before today and locked"
        " sessions stay. Their days, starts,"
        " sports, environments, titles, purposes and steps, each step against one of its"
        " sport's thresholds. The engine works out every number (targets, lengths, loads,"
        " category) and checks the week; nothing is stored, and the athlete uses the draft"
        " from the card the panel shows. For a whole new week set `remove_all` and give every"
        " session in `add`; for a single change name the session's id from get_week in"
        " `remove` and give its replacement in `add`. `why` is your reason in plain words"
        " with no number. One draft an answer. The result is `refused`, with its case, its"
        " sentence and where (a path of your arguments, such as add[1].steps[0].range), when"
        " the draft cannot be: change it and draft again; or the week as it would stand,"
        " with each session's numbers and steps as the engine worked them out (a session"
        " that stays keeps its id, one you add has none), the sessions removed, the rules"
        " the week breaks as warnings, which do not stop it, and the week's target load,"
        " load, time and sums by sport."
    ),
    arguments=ProposeSessionsArguments,
    label="Writing the week's sessions",
    run=propose_sessions,
    once_an_answer=True,
)
