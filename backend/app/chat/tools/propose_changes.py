"""The tool `propose_changes`: the coach turns a request in plain language into the editor's
own commands on a generated week, previewed and never applied (spec 15; step 9 of stage 4,
"the coach asks the editor").

The coach names the week by its Monday and gives one to eight commands, applied in order
as the editor applies a list, of the ten that edit sessions (ruling 1 of the step's plan):
`move_session`, `swap_sessions`, `replace_session`, `resize_session`, `change_level`,
`skip_session`, `delete_session`, `lock_session`, `unlock_session` and `add_session`, each
in the very shape `POST /api/v1/commands/preview` takes it (`app.api.commands`, shared, not
copied). A revert, a week made again and thresholds applied stay buttons on Planning.

The tool reads the week as the editor reads it (`app.editing.store.read_week`), applies the
commands in memory by the editor's own `apply`, previews them by its own `preview`, and
makes the two sides by the route's own function (`preview_sides`), so the draft's `before`
and `after` are what the route answers for the same commands on the same week. It stores
nothing: the athlete applies the draft from the card the panel shows, never the coach.

A draft that cannot be is answered as a result, never an error, so the coach reads why and
drafts again: `refused`, one fixed sentence without its last full stop, the reason's
(`reason_refusal`, as `propose_sessions` judges one), the editor's refusal of the week
(`Refused`: not generated, its file changed), the editor's sentence of a command refused
(`sentence_of`), or `TRAINED` when a command names a session already trained
(`names_trained`; ruling 4), which the route that uses the draft asks again.

The route that uses a draft:

    POST /api/v1/coach/conversations/{id}/changes-drafts/{draft_id}/use
    takes:    no body
    answers:  200, a `Plan`, as the route that uses a draft of sessions does
    refuses:  404 "There is no such conversation" / "There is no such draft";
              409 a newer draft, the week changed since, not generated, its file
              changed, a session trained since; 422 the editor's sentence.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.api.commands import PreviewSide, SessionCommandSent, editor_command, preview_sides
from app.api.plan import WHY_MOST
from app.athlete.inputs import Refused
from app.athlete.week import week_of
from app.chat.tool import Tool, ToolContext
from app.chat.tools.common import the_athlete
from app.chat.tools.propose_sessions import reason_refusal
from app.editing import store as editing
from app.editing.commands import Command, Editing, Held, Refusal, apply, names_trained, sentence_of
from app.editing.preview import Checked, preview, reading_of

# The most commands one draft holds (ruling 2 of the step's plan).
COMMANDS_MOST = 8

# The sentence a draft naming a session already trained is refused with, as the tool's
# refusals are written: without its last full stop.
TRAINED = editing.TRAINED.removesuffix(".")


class ProposeChangesArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: date = Field(
        description=(
            "The Monday of the generated week to change, an ISO date (YYYY-MM-DD), as get_week"
            " gives its first day."
        )
    )
    why: str = Field(
        description=(
            "Your reason for the change, in plain words with no number, in the language the"
            f" athlete writes in; at most {WHY_MOST} characters. The athlete reads it on the"
            " draft's card."
        )
    )
    commands: list[SessionCommandSent] = Field(
        min_length=1,
        max_length=COMMANDS_MOST,
        description=(
            f"From 1 to {COMMANDS_MOST} of the editor's commands, applied in order, each on"
            " what the ones before it left. Sessions are named by their ids from get_week."
        ),
    )


class ChangesDraft(BaseModel):
    """The week before the change and after it, as the editor's preview gives them."""

    # Exactly what POST /commands/preview answers for these commands on this week.
    before: PreviewSide
    after: PreviewSide
    # What the draft read of the week (`app.editing.preview.reading_of` of its sessions),
    # for the route that uses it to know the week is still as read. Not for the coach or
    # the athlete; never shown, and supports no number of a reply (`NOT_SUPPORT`).
    read: str


class ProposeChangesResult(BaseModel):
    # The week changed, Monday to Sunday.
    week_start: date
    week_end: date
    # The coach's reason, trimmed.
    why: str
    # Why the draft cannot be, its fixed sentence; null when it is a draft. Change the
    # commands or the reason and draft again.
    refused: str | None
    # Null when refused.
    draft: ChangesDraft | None


@dataclass(frozen=True)
class ChangesWeek:
    """The week a change is drafted on, as the editor holds it: its sessions, what the
    commands are applied in (the trained ids among it), what it is judged against, and the
    id of its generated week's row, which a side's sessions name. The tool reads it from
    the database; the real-call check (`app.chat.check`) builds an invented one in memory."""

    held: tuple[Held, ...]
    editing: Editing
    checked: Checked
    week_id: uuid.UUID


@dataclass(frozen=True)
class ChangesJudged:
    """What the editor made of the commands on their week: the fixed sentence it refuses
    them with, or the draft."""

    refused: str | None
    draft: ChangesDraft | None


def commands_of(arguments: ProposeChangesArguments) -> tuple[Command, ...]:
    """The editor's commands of the arguments, in order: the one reading of them, which the
    tool asks and the conversation's read and the route ask of the stored arguments."""
    return tuple(editor_command(one) for one in arguments.commands)


def judged_changes(week: ChangesWeek, commands: Sequence[Command]) -> ChangesJudged:
    """The commands applied on their week by the editor and previewed, with no database:
    refused with `TRAINED` when one names a session already trained, with the editor's own
    sentence when it refuses one; else the two sides by the route's own function."""
    if names_trained(commands, week.editing.trained):
        return ChangesJudged(TRAINED, None)
    after = apply(week.held, commands, week.editing)
    if isinstance(after, Refusal):
        return ChangesJudged(sentence_of(after), None)
    found = preview(week.held, after, week.checked)
    phase = week.editing.methodology.phase(week.editing.phase)
    before_side, after_side = preview_sides(found, week.week_id, phase)
    return ChangesJudged(
        None, ChangesDraft(before=before_side, after=after_side, read=reading_of(week.held))
    )


def propose_changes(
    context: ToolContext, arguments: ProposeChangesArguments
) -> ProposeChangesResult:
    why = arguments.why.strip()
    week = week_of(arguments.week_start)

    def answer(refused: str | None, draft: ChangesDraft | None) -> ProposeChangesResult:
        return ProposeChangesResult(
            week_start=week.first_day, week_end=week.last_day, why=why, refused=refused, draft=draft
        )

    refusal = reason_refusal(why)
    if refusal is not None:
        return answer(refusal, None)
    athlete = the_athlete(context)
    try:
        read = editing.read_week(
            context.session,
            athlete,
            context.methodologies,
            context.threshold_tests,
            context.now,
            arguments.week_start,
        )
    except Refused as refused:
        # The sentence as a route writes it, without the last full stop.
        return answer(refused.sentence.removesuffix("."), None)
    found = judged_changes(
        ChangesWeek(
            held=read.held, editing=read.editing, checked=read.checked, week_id=read.week.id
        ),
        commands_of(arguments),
    )
    return answer(found.refused, found.draft)


PROPOSE_CHANGES = Tool(
    name="propose_changes",
    description=(
        "Drafts a change of a generated week through the editor's own commands, as the"
        " athlete would make it by hand on Planning, and previews it; nothing is stored, and"
        " the athlete applies it from the card the panel shows. Use it to move, swap, resize,"
        " ease, skip, delete, lock or unlock a session the plan holds, or to add a session of"
        " a template; to write a session's content use propose_sessions. Read the week first"
        " (get_week) and name sessions by its ids. `week_start` is the week's Monday; `why`"
        " your reason in plain words with no number; `commands`, 1 to 8, applied in order,"
        " each one of: move_session (session, day, start); swap_sessions (one, other);"
        " replace_session (session, template, level or null); resize_session (session,"
        " seconds, a whole number of minutes in seconds; not a key session, whose level sets"
        " its length, nor one you wrote); change_level (session, level, an index from 0);"
        " skip_session, delete_session, lock_session, unlock_session (session); add_session"
        " (day, start, template, level or null, seconds or null). A day is YYYY-MM-DD, a start"
        ' "HH:MM" on the athlete\'s clock; a template is named by its id from'
        " get_methodology. A session already trained is not changed by you. The result is"
        " `refused`, the editor's fixed sentence, when the change cannot be: change it and"
        " draft again; or the week before and after, each session with its numbers and"
        " whether the change touches it, the sums, fitness, fatigue and form on its Sunday,"
        " and the rules it breaks, which warn and do not stop it. One draft an answer, of"
        " any of the three drafting tools."
    ),
    arguments=ProposeChangesArguments,
    label="Proposed a change",
    run=propose_changes,
    once_an_answer=True,
)
