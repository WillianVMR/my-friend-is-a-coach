"""The coach's provider on Anthropic's official library (spec 15; step C1 of the coach).

This is the one module that imports `anthropic`. It turns the neutral contract
(`app.chat.contract`) into the library's requests and the library's stream into
the contract's events.

What a request holds:

- the stable instructions as one system text block, marked for the cache, which
  caches the tools before it too; the tools, each strict, its schema sent as
  `closed_schema` made it; nothing that changes between two requests;
- the messages as `app.chat.shown` gives them, each neutral message as one
  message of the API, by a pure function: a longer conversation gives the same
  messages first, block for block, then more. The API binds each thinking block
  to everything before it, so nothing sent once may change later;
- one more cache mark, on the last block of the last message;
- adaptive thinking, with the binding control that drops a thinking block whose
  earlier history changed (a new prompt or tools after a deploy) instead of
  failing the request, and its beta; the effort; the server's refusal fallback
  and its beta when it is on. No sampling parameter, no tool choice (auto).
"""

import copy
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

from anthropic.types.anthropic_beta_param import AnthropicBetaParam
from anthropic.types.beta import (
    BetaContentBlockParam,
    BetaMessageParam,
    BetaTextBlockParam,
    BetaThinkingConfigAdaptiveParam,
    BetaToolParam,
    BetaToolResultBlockParam,
    BetaToolUseBlockParam,
)

from app.chat.contract import JSON, Message, Text, ToolCall, ToolResult, ToolSpec
from app.settings import CoachEffort

NAME = "anthropic"

# The beta that lets a request say what to do with a thinking block whose history
# changed, and reports what was done in `input_transformations`.
BINDING_BETA: AnthropicBetaParam = "thinking-binding-controls-2026-08-01"
# The beta of the server's refusal fallback (`fallbacks`).
FALLBACK_BETA: AnthropicBetaParam = "server-side-fallback-2026-07-01"

_EPHEMERAL = {"type": "ephemeral"}


@dataclass(frozen=True)
class Request:
    """What one call of `client.beta.messages.stream` is given."""

    model: str
    max_tokens: int
    system: list[BetaTextBlockParam]
    tools: list[BetaToolParam]
    messages: list[BetaMessageParam]
    thinking: BetaThinkingConfigAdaptiveParam
    effort: CoachEffort
    betas: list[AnthropicBetaParam]
    fallbacks: bool


def system_of(instructions: str) -> list[BetaTextBlockParam]:
    """The stable instructions as system blocks, the last one marked for the cache."""
    return [{"type": "text", "text": instructions, "cache_control": {"type": "ephemeral"}}]


def tools_of(tools: Sequence[ToolSpec]) -> list[BetaToolParam]:
    """The tools, in their order, each strict, its schema a copy of the spec's, unchanged."""
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": copy.deepcopy(tool.schema),
            "strict": True,
        }
        for tool in tools
    ]


def _text(part: Text) -> BetaTextBlockParam:
    return {"type": "text", "text": part.text}


def _tool_use(call: ToolCall) -> BetaToolUseBlockParam:
    return {
        "type": "tool_use",
        "id": call.id,
        "name": call.name,
        "input": copy.deepcopy(dict(call.arguments)),
    }


def _tool_result(result: ToolResult) -> BetaToolResultBlockParam:
    return {
        "type": "tool_result",
        "tool_use_id": result.call_id,
        "content": result.content,
        "is_error": result.is_error,
    }


# The blocks of an answer that are left out, when it is sent back, before the
# answer's last `fallback` block.
_LEFT_OUT_BEFORE_FALLBACK = ("thinking", "redacted_thinking", "tool_use")


def _kind(block: JSON) -> object:
    return block.get("type") if isinstance(block, dict) else None


def sent_after_fallback(blocks: Sequence[JSON]) -> list[JSON]:
    """The blocks of an answer as they are sent back, by Anthropic's rule for an answer
    the server's fallback gave.

    Without a `fallback` block, every block goes back as it came. With one or
    more, the thinking, redacted thinking and tool use blocks before the last
    `fallback` block are left out; every `fallback` block stays where it was,
    and text and everything after the last one go back as they came. The blocks
    given are not changed.
    """
    kinds = [_kind(block) for block in blocks]
    if "fallback" not in kinds:
        return copy.deepcopy(list(blocks))
    last = len(kinds) - 1 - kinds[::-1].index("fallback")
    return [
        copy.deepcopy(block)
        for index, block in enumerate(blocks)
        if index >= last or kinds[index] not in _LEFT_OUT_BEFORE_FALLBACK
    ]


def native_blocks(native: JSON) -> list[JSON]:
    """The content blocks an assistant message is sent back with, from its `native`:
    as they came, apart from what `sent_after_fallback` leaves out."""
    if not isinstance(native, list):
        raise ValueError("an assistant message's native form is a list of content blocks")
    return sent_after_fallback(native)


def message_of(message: Message) -> BetaMessageParam:
    """One neutral message as one message of the API.

    A user message is its text blocks; a tool message is its results, in the order
    of their calls, in one user message; an assistant message is its `native`
    blocks when it has them, else its text and calls as blocks.
    """
    if message.role == "user":
        return {
            "role": "user",
            "content": [_text(part) for part in message.parts if isinstance(part, Text)],
        }
    if message.role == "tool":
        return {
            "role": "user",
            "content": [_tool_result(part) for part in message.tool_results],
        }
    if message.native is not None:
        # The library's own serialization of the blocks it gave, sent back as it was.
        blocks = cast("list[BetaContentBlockParam]", native_blocks(message.native))
        return {"role": "assistant", "content": blocks}
    content: list[BetaContentBlockParam] = []
    for part in message.parts:
        if isinstance(part, Text):
            content.append(_text(part))
        elif isinstance(part, ToolCall):
            content.append(_tool_use(part))
    return {"role": "assistant", "content": content}


def messages_of(messages: Sequence[Message]) -> list[BetaMessageParam]:
    """The conversation as the API's messages, one for each, in order, with no cache mark.

    Two user-role messages may follow one another (a tool message and then the
    athlete's next text, or two athlete messages): they are sent as two, which
    the API takes as one turn, so no message once sent is ever changed.
    """
    return [message_of(message) for message in messages]


def _marked_last(messages: list[BetaMessageParam]) -> list[BetaMessageParam]:
    """The messages with a cache mark on the last block of the last one, on copies."""
    if not messages:
        return messages
    *before, last = messages
    # Every message built here holds a list of blocks, each a plain dict.
    content = [dict(block) for block in cast("list[dict[str, Any]]", last["content"])]
    if content:
        content[-1]["cache_control"] = dict(_EPHEMERAL)
    blocks = cast("list[BetaContentBlockParam]", content)
    marked: BetaMessageParam = (
        {"role": "assistant", "content": blocks}
        if last["role"] == "assistant"
        else {"role": "user", "content": blocks}
    )
    return [*before, marked]


def request_of(
    instructions: str,
    tools: Sequence[ToolSpec],
    messages: Sequence[Message],
    *,
    model: str,
    effort: CoachEffort,
    max_output_tokens: int,
    fallbacks: bool,
) -> Request:
    """The request for one answer, a pure function of what it is given."""
    betas: list[AnthropicBetaParam] = [BINDING_BETA]
    if fallbacks:
        betas.append(FALLBACK_BETA)
    return Request(
        model=model,
        max_tokens=max_output_tokens,
        system=system_of(instructions),
        tools=tools_of(tools),
        messages=_marked_last(messages_of(messages)),
        thinking={
            "type": "adaptive",
            "block_binding": {"prefix_mismatch_behavior": "drop_block"},
        },
        effort=effort,
        betas=betas,
        fallbacks=fallbacks,
    )
