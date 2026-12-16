"""The coach's drafts of a week's brief (spec 15; step C3 of the coach) and of a week's
sessions (step C4), found in a conversation as stored.

Nothing of a draft is stored on its own: a draft is a call of `propose_brief` in an
answer of the coach and its stored result, when the engine built a week from it. A
pure function finds them, and the conversation's read and the route that generates a
week from one both ask it, so the two cannot disagree on what a draft is.

A call is a draft when its result is not an error, its arguments parse strictly with
the tool's arguments model as it is now, its result parses strictly with the tool's
result model and is exactly what that model writes, no key too many, the result
holds a week, and the shaping of a draft (`brief_of_draft`) takes the
arguments. Anything else is no draft: a refused try, an error, a row the current
models cannot read. Stored drafts have no version (design 10, ruling 6).

A draft's id is the id of the stored row that holds its result, a UUID of ours: no id
of the provider leaves the server. A row holds at most one draft, the first result of
it that is one: the loop stores each result in a row of its own, and runs one draft an
answer.

A draft of sessions is found the same way, from the calls of `propose_sessions`: its
arguments and result parse strictly with that tool's models as they are now, the
result is exactly what its model writes and holds a draft, not a refusal, and every
session of `add` reads as a written session (`written_of`). Its result holds what the
draft read of the week (`SessionsDraft.read`), which the route that uses it compares.

A draft of a change through the editor's commands (step 9 of stage 4) is found the same
way, from the calls of `propose_changes`: its arguments and result parse strictly with
that tool's models as they are now, the result is exactly what its model writes and holds
a draft, not a refusal. Its commands are the editor's of the arguments (`commands_of`).
"""

import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from app.chat.contract import ToolCall
from app.chat.store import StoredMessage
from app.chat.tools.propose_brief import (
    PROPOSE_BRIEF,
    DraftRefused,
    ProposeArguments,
    ProposeResult,
    brief_of_draft,
)
from app.chat.tools.propose_changes import (
    PROPOSE_CHANGES,
    ChangesDraft,
    ProposeChangesArguments,
    ProposeChangesResult,
    commands_of,
)
from app.chat.tools.propose_sessions import (
    PROPOSE_SESSIONS,
    ProposeSessionsArguments,
    ProposeSessionsResult,
    SessionsDraft,
    command_of,
    written_of,
)
from app.editing.commands import Command, WriteSessions
from app.planner import written
from app.planner.brief import WeekBrief


@dataclass(frozen=True)
class FoundDraft:
    """A draft of a conversation: the id of the row that holds its result, the id of the
    athlete's message that started its turn, the arguments and the result as stored and
    parsed, and the planner's brief and the trimmed reason the arguments give."""

    id: uuid.UUID
    turn: uuid.UUID
    arguments: ProposeArguments
    result: ProposeResult
    brief: WeekBrief
    why: str


def drafts_of(messages: Sequence[StoredMessage]) -> tuple[FoundDraft, ...]:
    """The drafts of a conversation's messages, in the order they were made. A message
    before the first athlete message belongs to no turn, and gives no draft."""
    found: list[FoundDraft] = []
    turn: uuid.UUID | None = None
    # The calls of `propose_brief` of the last answer of the coach, by their id.
    asked: dict[str, ToolCall] = {}
    for one in messages:
        message = one.message
        if message.role == "user":
            turn = one.id
            asked = {}
        elif message.role == "assistant":
            asked = {
                call.id: call for call in message.tool_calls if call.name == PROPOSE_BRIEF.name
            }
        elif turn is not None:
            for result in message.tool_results:
                call = asked.get(result.call_id)
                if call is None or result.is_error:
                    continue
                draft = _draft(one.id, turn, call, result.content)
                if draft is not None:
                    found.append(draft)
                    break
    return tuple(found)


def _draft(row_id: uuid.UUID, turn: uuid.UUID, call: ToolCall, content: str) -> FoundDraft | None:
    try:
        # As the loop validates a call's arguments.
        arguments = ProposeArguments.model_validate_json(json.dumps(call.arguments), strict=True)
        result = ProposeResult.model_validate_json(content, strict=True)
    except ValidationError:
        return None
    # Exactly what the model writes, as the stored shapes of a message are read
    # (`app.chat.stored`): a key too many is a shape the model did not write.
    if json.loads(result.model_dump_json()) != json.loads(content):
        return None
    if result.week is None:
        return None
    try:
        brief, why = brief_of_draft(arguments)
    except DraftRefused:
        return None
    return FoundDraft(
        id=row_id, turn=turn, arguments=arguments, result=result, brief=brief, why=why
    )


@dataclass(frozen=True)
class FoundSessionsDraft:
    """A draft of sessions of a conversation: the id of the row that holds its result, the
    id of the athlete's message that started its turn, the arguments and the result as
    stored and parsed, the result's draft, and the editor's command the arguments make
    (`command_of`)."""

    id: uuid.UUID
    turn: uuid.UUID
    arguments: ProposeSessionsArguments
    result: ProposeSessionsResult
    draft: SessionsDraft
    command: WriteSessions


def sessions_drafts_of(messages: Sequence[StoredMessage]) -> tuple[FoundSessionsDraft, ...]:
    """The drafts of sessions of a conversation's messages, in the order they were made, as
    `drafts_of` finds the drafts of a brief."""
    found: list[FoundSessionsDraft] = []
    turn: uuid.UUID | None = None
    asked: dict[str, ToolCall] = {}
    for one in messages:
        message = one.message
        if message.role == "user":
            turn = one.id
            asked = {}
        elif message.role == "assistant":
            asked = {
                call.id: call for call in message.tool_calls if call.name == PROPOSE_SESSIONS.name
            }
        elif turn is not None:
            for result in message.tool_results:
                call = asked.get(result.call_id)
                if call is None or result.is_error:
                    continue
                draft = _sessions_draft(one.id, turn, call, result.content)
                if draft is not None:
                    found.append(draft)
                    break
    return tuple(found)


def _sessions_draft(
    row_id: uuid.UUID, turn: uuid.UUID, call: ToolCall, content: str
) -> FoundSessionsDraft | None:
    try:
        arguments = ProposeSessionsArguments.model_validate_json(
            json.dumps(call.arguments), strict=True
        )
        result = ProposeSessionsResult.model_validate_json(content, strict=True)
    except ValidationError:
        return None
    if json.loads(result.model_dump_json()) != json.loads(content):
        return None
    if result.draft is None:
        return None
    try:
        add = written_of(arguments.add)
    except written.Refused:
        return None
    return FoundSessionsDraft(
        id=row_id,
        turn=turn,
        arguments=arguments,
        result=result,
        draft=result.draft,
        command=command_of(arguments, add),
    )


@dataclass(frozen=True)
class FoundChangesDraft:
    """A draft of a change through the editor's commands (step 9 of stage 4): the id of the
    row that holds its result, the id of the athlete's message that started its turn, the
    arguments and the result as stored and parsed, the result's draft, and the editor's
    commands the arguments make, in order (`commands_of`)."""

    id: uuid.UUID
    turn: uuid.UUID
    arguments: ProposeChangesArguments
    result: ProposeChangesResult
    draft: ChangesDraft
    commands: tuple[Command, ...]


def changes_drafts_of(messages: Sequence[StoredMessage]) -> tuple[FoundChangesDraft, ...]:
    """The drafts of a change of a conversation's messages, in the order they were made, as
    `sessions_drafts_of` finds the drafts of sessions."""
    found: list[FoundChangesDraft] = []
    turn: uuid.UUID | None = None
    asked: dict[str, ToolCall] = {}
    for one in messages:
        message = one.message
        if message.role == "user":
            turn = one.id
            asked = {}
        elif message.role == "assistant":
            asked = {
                call.id: call for call in message.tool_calls if call.name == PROPOSE_CHANGES.name
            }
        elif turn is not None:
            for result in message.tool_results:
                call = asked.get(result.call_id)
                if call is None or result.is_error:
                    continue
                draft = _changes_draft(one.id, turn, call, result.content)
                if draft is not None:
                    found.append(draft)
                    break
    return tuple(found)


def _changes_draft(
    row_id: uuid.UUID, turn: uuid.UUID, call: ToolCall, content: str
) -> FoundChangesDraft | None:
    try:
        arguments = ProposeChangesArguments.model_validate_json(
            json.dumps(call.arguments), strict=True
        )
        result = ProposeChangesResult.model_validate_json(content, strict=True)
    except ValidationError:
        return None
    if json.loads(result.model_dump_json()) != json.loads(content):
        return None
    if result.draft is None:
        return None
    return FoundChangesDraft(
        id=row_id,
        turn=turn,
        arguments=arguments,
        result=result,
        draft=result.draft,
        commands=commands_of(arguments),
    )
