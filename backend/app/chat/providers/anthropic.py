"""The coach's provider on Anthropic's official library (spec 15; step C1 of the coach).

This is the one module that imports `anthropic`. It turns the neutral contract
(`app.chat.contract`) into the library's requests and the library's stream into
the contract's events.

What a request holds:

- the stable instructions as one system text block, marked for the cache, which
  caches the tools before it too; the tools, none strict, each schema sent as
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
import json
import logging
import re
from collections import Counter
from collections.abc import Generator, Sequence
from dataclasses import dataclass
from typing import Any, cast

import anthropic
import httpx2
from anthropic.lib.streaming import ParsedBetaContentBlockStopEvent, ParsedBetaMessageStopEvent
from anthropic.types.anthropic_beta_param import AnthropicBetaParam
from anthropic.types.beta import (
    BetaContentBlockParam,
    BetaMessage,
    BetaMessageParam,
    BetaRawContentBlockDeltaEvent,
    BetaRawContentBlockStartEvent,
    BetaRawMessageDeltaEvent,
    BetaRawMessageStartEvent,
    BetaStopReason,
    BetaTextBlockParam,
    BetaThinkingConfigAdaptiveParam,
    BetaToolParam,
    BetaToolResultBlockParam,
    BetaToolUseBlockParam,
)
from pydantic import SecretStr

from app.chat.contract import (
    JSON,
    Alive,
    AnswerEnd,
    Event,
    EventStream,
    Message,
    ProviderAuthError,
    ProviderError,
    ProviderFailure,
    ProviderOverloaded,
    ProviderRateLimited,
    ProviderStop,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    ToolResult,
    ToolSpec,
    Usage,
)
from app.settings import CoachEffort, Settings

logger = logging.getLogger("app.chat")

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
    """The tools, in their order, none strict, each schema a copy of the spec's, unchanged.

    No tool carries the `strict` key. The guard on a call's arguments is the loop's
    own: `app.chat.loop` validates them strictly against the tool's arguments model
    before the tool runs, and answers BAD_ARGUMENTS otherwise (spec 15.3, 15.5, R263).
    """
    # Measured on 2026-12-12 by the athlete's real-call check and a one-off look at the
    # request (claude-fable-5-2, high effort, a made-up question): the eleven tools
    # sent strict together were refused in 1 s
    # (400, "The compiled grammar is too large"); every tool none strict, each tool
    # alone strict, and no tool at all were accepted; without the fallback and the
    # binding beta, the eleven strict were refused the same way.
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "input_schema": copy.deepcopy(tool.schema),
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


# The kinds of block that are thinking.
_THINKING = ("thinking", "redacted_thinking")


def thinking_blocks(native: JSON) -> int:
    """How many thinking blocks, redacted ones included, go back with an answer whose
    `native` this is: those `sent_after_fallback` keeps. An answer with no native form
    counts none."""
    if native is None:
        return 0
    return sum(1 for block in native_blocks(native) if _kind(block) in _THINKING)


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


# --- the answer, as the contract's events ------------------------------------------------------

# The stop reasons of the library the loop can go on from, as the contract names them.
# Any other (`pause_turn`, `model_context_window_exceeded`, `compaction`) is a
# provider error: the loop cannot continue it.
_STOPS: dict[BetaStopReason, ProviderStop] = {
    "end_turn": "end",
    "stop_sequence": "end",
    "tool_use": "tool_use",
    "max_tokens": "max_tokens",
    "refusal": "refused",
}


def _plain(value: object) -> JSON:
    """A value made of dicts, lists and scalars, as JSON holds it."""
    plain: JSON = json.loads(json.dumps(value))
    return plain


def native_of(message: BetaMessage) -> list[JSON]:
    """An answer's content blocks as plain JSON, by the library's own serialization."""
    return [_plain(block.to_dict(mode="json")) for block in message.content]


def calls_of(native: list[JSON]) -> list[ToolCall]:
    """The tool calls of an answer that are sent back with it: those after its last
    `fallback` block, if it has one."""
    calls: list[ToolCall] = []
    for block in sent_after_fallback(native):
        if isinstance(block, dict) and block.get("type") == "tool_use":
            arguments = block.get("input")
            if not isinstance(arguments, dict):
                raise ValueError("a tool call's arguments are a JSON object")
            calls.append(
                ToolCall(id=str(block.get("id")), name=str(block.get("name")), arguments=arguments)
            )
    return calls


def _log_transformations(message: BetaMessage) -> None:
    """Log how many blocks of the request the API dropped or let through unchecked, by
    reason, and nothing else of them."""
    entries = message.input_transformations or []
    counts = Counter(str(getattr(entry, "reason", "unknown")) for entry in entries)
    if counts:
        named = ", ".join(f"{reason}={count}" for reason, count in sorted(counts.items()))
        logger.info("The provider changed thinking blocks of the request: %s", named)


def _usage_of(message: BetaMessage) -> Usage:
    return Usage(
        input_tokens=message.usage.input_tokens,
        output_tokens=message.usage.output_tokens,
        cache_read_tokens=message.usage.cache_read_input_tokens or 0,
        cache_write_tokens=message.usage.cache_creation_input_tokens or 0,
    )


# --- what can go wrong -----------------------------------------------------------------------

_WHOLE_SECONDS = re.compile(r"[0-9]+")

# An error event inside a stream that began well comes with the stream's own
# status (200), so the library raises its plain status error; the error's type,
# a fixed word of the API, says which it was.
_IN_A_STREAM: dict[str, type[ProviderFailure]] = {
    "authentication_error": ProviderAuthError,
    "permission_error": ProviderAuthError,
    "rate_limit_error": ProviderRateLimited,
    "overloaded_error": ProviderOverloaded,
}


def _wait(value: str | None) -> int | None:
    """The wait a `retry-after` header gives, when it is a whole number of seconds."""
    if value is None or not _WHOLE_SECONDS.fullmatch(value.strip()):
        return None
    return int(value.strip())


def failure_of(error: anthropic.APIError) -> ProviderFailure:
    """The contract's failure for an error of the library, most specific first. Only the
    error's class and status are logged: never its message, body or headers."""
    status = getattr(error, "status_code", None)
    logger.warning(
        "The model provider failed: %s %s", type(error).__name__, status if status else ""
    )
    if isinstance(error, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
        return ProviderAuthError()
    if isinstance(error, anthropic.RateLimitError):
        return ProviderRateLimited(_wait(error.response.headers.get("retry-after")))
    if isinstance(error, anthropic.OverloadedError):
        return ProviderOverloaded()
    if isinstance(error, anthropic.APIStatusError) and error.status_code < 400:
        return _IN_A_STREAM.get(error.type or "", ProviderError)()
    # APITimeoutError, APIConnectionError and any other APIError.
    return ProviderError()


class AnthropicProvider:
    """The coach's `ChatProvider` on Anthropic's library.

    `client` is built by `app.chat.providers.configured_provider`, with the
    library's own retries and a timeout held to the turn's bound. No retry loop
    is written here.
    """

    def __init__(
        self, client: anthropic.Anthropic, *, model: str, effort: CoachEffort, fallbacks: bool
    ) -> None:
        self._client = client
        self._model = model
        self._effort = effort
        self._fallbacks = fallbacks

    @property
    def name(self) -> str:
        return NAME

    @property
    def model(self) -> str:
        return self._model

    @property
    def effort(self) -> CoachEffort:
        return self._effort

    @property
    def fallbacks(self) -> bool:
        return self._fallbacks

    @property
    def client(self) -> anthropic.Anthropic:
        return self._client

    def thinking_blocks(self, native: JSON) -> int:
        """`CountsThinking`: the thinking blocks an answer of this provider sends back."""
        return thinking_blocks(native)

    def answer(
        self,
        instructions: str,
        tools: Sequence[ToolSpec],
        messages: Sequence[Message],
        max_output_tokens: int,
    ) -> EventStream:
        request = request_of(
            instructions,
            tools,
            messages,
            model=self._model,
            effort=self._effort,
            max_output_tokens=max_output_tokens,
            fallbacks=self._fallbacks,
        )
        # Nothing is asked until the events are read; closing them closes the stream.
        return self._events(request)

    def _events(self, request: Request) -> Generator[Event]:
        """The answer's events, and each failure of the library as one of the contract's,
        raised outside the handler so it is not chained to the library's error, whose
        text holds what the provider said."""
        failure: ProviderFailure
        try:
            yield from self._read(request)
            return
        except anthropic.APIError as error:
            failure = failure_of(error)
        except ValueError as error:
            # A malformed answer: the library's message may quote the model's output.
            logger.warning("The model provider's answer was malformed: %s", type(error).__name__)
            failure = ProviderError()
        raise failure

    def _read(self, request: Request) -> Generator[Event]:
        with self._client.beta.messages.stream(
            model=request.model,
            max_tokens=request.max_tokens,
            system=request.system,
            tools=request.tools,
            messages=request.messages,
            thinking=request.thinking,
            output_config={"effort": request.effort},
            betas=request.betas,
            fallbacks="default" if request.fallbacks else anthropic.omit,
        ) as stream:
            stopped = False
            for event in stream:
                if isinstance(event, BetaRawContentBlockDeltaEvent):
                    if event.delta.type == "text_delta" and event.delta.text:
                        yield TextPiece(event.delta.text)
                    else:
                        yield Alive()
                elif isinstance(
                    event,
                    BetaRawMessageStartEvent
                    | BetaRawContentBlockStartEvent
                    | ParsedBetaContentBlockStopEvent
                    | BetaRawMessageDeltaEvent,
                ):
                    yield Alive()
                elif isinstance(event, ParsedBetaMessageStopEvent):
                    stopped = True
                # Any other event is one the library adds beside a delta already seen.
            if not stopped:
                # The stream ended before the answer did.
                raise ProviderError()
            final = stream.get_final_message()
        yield from self._ended(final)

    def _ended(self, final: BetaMessage) -> Generator[Event]:
        # The stop reason first: it says what the content may be trusted for.
        stop = _STOPS.get(final.stop_reason) if final.stop_reason is not None else None
        if stop is None:
            logger.warning(
                "The provider's answer ended with %s: not one to go on from", final.stop_reason
            )
            raise ProviderError()
        _log_transformations(final)
        native = native_of(final)
        if stop == "tool_use":
            # Only calls complete by the stop reason: with max_tokens the last may be cut.
            for call in calls_of(native):
                yield ToolCallReady(call)
        yield AnswerEnd(
            stop_reason=stop, usage=_usage_of(final), native=native, model=str(final.model)
        )


# --- built from the settings -------------------------------------------------------------------

# How long to wait for a connection to the provider, as the library's own default.
_CONNECT_SECONDS = 5.0


def provider_from(settings: Settings, api_key: SecretStr) -> AnthropicProvider:
    """The provider the settings describe, on a client of its own.

    The library's retries (two) are kept. No read of the answer may wait longer
    than the turn's bound, where the library's default is ten minutes: the
    loop looks at its time between two events, and a silent connection would
    otherwise hold it far longer.
    """
    client = anthropic.Anthropic(
        api_key=api_key.get_secret_value(),
        timeout=httpx2.Timeout(settings.coach_turn_seconds, connect=_CONNECT_SECONDS),
    )
    return AnthropicProvider(
        client,
        model=settings.coach_model,
        effort=settings.coach_effort,
        fallbacks=settings.coach_fallbacks,
    )
