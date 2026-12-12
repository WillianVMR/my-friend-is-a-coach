"""What the coach and a model provider say to each other, whoever the provider is (spec 15).

Plain values, with no import of any provider's library and no table: the loop
speaks only these, and each provider's adapter turns them into its own form and
back. The constructors refuse, with a ValueError, a value that breaks a rule
stated here, so a malformed message never reaches a provider or the database.

A conversation is a list of messages:

- a `user` message holds the athlete's text, and text only;
- an `assistant` message holds the model's text and the tools it asks for, says
  why it ended (`stop_reason`), which model wrote it, and may keep the
  provider's own form of it (`native`), handed back unchanged to the same
  provider on the next call;
- a `tool` message holds the results of the tools the assistant asked for, and
  results only.
"""

import copy
import json
import math
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol, get_args, runtime_checkable

from pydantic import BaseModel

# A value JSON can hold. Arguments, results and the provider's own form are JSON,
# so each can be stored and sent again as it was.
type JSON = dict[str, JSON] | list[JSON] | str | int | float | bool | None

Role = Literal["user", "assistant", "tool"]

# Why a provider's answer ended: it finished with text, it asks for tools, it
# reached the ceiling on output tokens, or the model refused.
ProviderStop = Literal["end", "tool_use", "max_tokens", "refused"]

# Why an assistant message ended: one of the provider's four, or `stopped`, ours,
# for the text shown so far when the athlete stopped or the time of a turn ran
# out. A stopped message has no provider's form and no tool call.
StopReason = Literal["end", "tool_use", "max_tokens", "refused", "stopped"]

# A tool's name as the providers accept it: letters, digits, underscores and
# hyphens, from 1 to 64 of them.
_TOOL_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _json(value: object, what: str) -> None:
    """Refuse what JSON cannot hold: a value of another kind, a key that is not text,
    a number that is not finite."""
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{what} has text keys")
            _json(item, what)
    elif isinstance(value, list):
        for item in value:
            _json(item, what)
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{what} holds finite numbers")
    elif value is not None and not isinstance(value, str | int):
        raise ValueError(f"{what} is a JSON value")


def _some_text(value: object, what: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{what} is text that is not empty")


def _count(value: object, what: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{what} is a whole number from zero")


# --- the parts of a message ---------------------------------------------------------------


@dataclass(frozen=True)
class Text:
    """A piece of text. Never empty: providers refuse an empty block."""

    text: str

    def __post_init__(self) -> None:
        _some_text(self.text, "a text part")


@dataclass(frozen=True)
class ToolCall:
    """A tool the model asks for: the call's own id, the tool's name and its arguments,
    a JSON object already parsed."""

    id: str
    name: str
    arguments: dict[str, JSON]

    def __post_init__(self) -> None:
        _some_text(self.id, "a tool call's id")
        _some_text(self.name, "a tool's name")
        if not isinstance(self.arguments, dict):
            raise ValueError("a tool call's arguments are a JSON object")
        _json(self.arguments, "a tool call's arguments")


@dataclass(frozen=True)
class ToolResult:
    """What a tool gave back for one call: the call's id, the result as JSON text, and
    whether it is an error (bad arguments, or one of the tool's own refusals)."""

    call_id: str
    content: str
    is_error: bool

    def __post_init__(self) -> None:
        _some_text(self.call_id, "a tool result's call id")
        if not isinstance(self.content, str):
            raise ValueError("a tool result is JSON text")
        try:
            json.loads(self.content)
        except ValueError as error:
            raise ValueError("a tool result is JSON text") from error
        if not isinstance(self.is_error, bool):
            raise ValueError("a tool result is an error or not")


type Part = Text | ToolCall | ToolResult

# The parts each role may hold, and how a message of each role is named.
_A_MESSAGE: dict[Role, str] = {
    "user": "a user message",
    "assistant": "an assistant message",
    "tool": "a tool message",
}
_PARTS_OF: dict[Role, tuple[type, ...]] = {
    "user": (Text,),
    "assistant": (Text, ToolCall),
    "tool": (ToolResult,),
}


# --- a message ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Message:
    """One message of a conversation.

    A user message holds text only, at least one piece; a tool message holds tool
    results only, at least one, each call answered once. Neither has a stop
    reason, a provider's form or a model.

    An assistant message holds text and tool calls, each call's id once, says
    why it ended and which model wrote it, and may keep the provider's own form
    of it (`native`, None for none). It asks for tools exactly when it ended
    with `tool_use`, which then holds at least one call, or with `max_tokens`,
    which may keep the calls completed before the cut. A `stopped` message has
    no `native`: it is sent back as plain text.
    """

    role: Role
    parts: tuple[Part, ...]
    stop_reason: StopReason | None = None
    native: JSON = None
    model: str | None = None

    def __post_init__(self) -> None:
        if self.role not in get_args(Role):
            raise ValueError("a message's role is user, assistant or tool")
        if not isinstance(self.parts, tuple):
            raise ValueError("a message's parts are a tuple")
        allowed = _PARTS_OF[self.role]
        if not all(isinstance(part, allowed) for part in self.parts):
            names = " and ".join(kind.__name__ for kind in allowed)
            raise ValueError(f"{_A_MESSAGE[self.role]} holds {names} parts only")
        if self.role == "assistant":
            self._an_assistant_message()
            return
        if not self.parts:
            raise ValueError(f"{_A_MESSAGE[self.role]} holds at least one part")
        if self.stop_reason is not None or self.native is not None or self.model is not None:
            raise ValueError(
                "only an assistant message has a stop reason, a native form or a model"
            )
        if self.role == "tool":
            ids = [part.call_id for part in self.parts if isinstance(part, ToolResult)]
            if len(ids) != len(set(ids)):
                raise ValueError("a tool message answers each call once")

    def _an_assistant_message(self) -> None:
        if self.stop_reason not in get_args(StopReason):
            raise ValueError("an assistant message has a stop reason")
        _some_text(self.model, "the model of an assistant message")
        _json(self.native, "an assistant message's native form")
        calls = self.tool_calls
        if len(calls) != len({call.id for call in calls}):
            raise ValueError("an assistant message names each tool call once")
        if self.stop_reason == "tool_use" and not calls:
            raise ValueError("an assistant message that asks for tools holds a tool call")
        if self.stop_reason in ("end", "refused", "stopped") and calls:
            raise ValueError(
                f"an assistant message that ended with {self.stop_reason} calls no tool"
            )
        if self.stop_reason == "stopped" and self.native is not None:
            raise ValueError("a stopped message has no native form")

    @property
    def text(self) -> str:
        """The text parts, joined as they come."""
        return "".join(part.text for part in self.parts if isinstance(part, Text))

    @property
    def tool_calls(self) -> tuple[ToolCall, ...]:
        return tuple(part for part in self.parts if isinstance(part, ToolCall))

    @property
    def tool_results(self) -> tuple[ToolResult, ...]:
        return tuple(part for part in self.parts if isinstance(part, ToolResult))


@dataclass(frozen=True)
class Usage:
    """The tokens one call of a provider used: read as input, written as output, read
    from the provider's cache and written to it."""

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int

    def __post_init__(self) -> None:
        _count(self.input_tokens, "input tokens")
        _count(self.output_tokens, "output tokens")
        _count(self.cache_read_tokens, "tokens read from the cache")
        _count(self.cache_write_tokens, "tokens written to the cache")


# --- the tools a provider is told about -------------------------------------------------------


@dataclass(frozen=True)
class ToolSpec:
    """A tool as a provider is told about it: its name, what it does, and the JSON
    schema of its arguments, an object (`closed_schema` makes one from a model)."""

    name: str
    description: str
    schema: dict[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not _TOOL_NAME.fullmatch(self.name):
            raise ValueError("a tool's name is 1 to 64 letters, digits, underscores or hyphens")
        _some_text(self.description, "a tool's description")
        if not isinstance(self.schema, dict) or self.schema.get("type") != "object":
            raise ValueError("a tool's arguments are described as an object")
        _json(self.schema, "a tool's schema")


# The keywords of a schema whose value is a schema, a list of them, or a mapping of
# names to them.
_ONE_SCHEMA = ("items",)
_LIST_OF_SCHEMAS = ("anyOf", "oneOf", "allOf", "prefixItems")
_NAMED_SCHEMAS = ("properties", "$defs")


def _close(node: Any) -> None:
    """Close every object of a schema in place, the objects inside it included."""
    if not isinstance(node, dict):
        return
    if node.get("type") == "object" or "properties" in node:
        if isinstance(node.get("additionalProperties"), dict):
            # A mapping of any keys to values cannot be closed.
            raise ValueError("a tool's arguments hold no mapping of free keys")
        properties = node.setdefault("properties", {})
        node["additionalProperties"] = False
        node["required"] = list(properties)
        # Every field is required, so a default would never be used.
        for field in properties.values():
            field.pop("default", None)
    for key in _ONE_SCHEMA:
        _close(node.get(key))
    for key in _LIST_OF_SCHEMAS:
        for item in node.get(key, ()):
            _close(item)
    for key in _NAMED_SCHEMAS:
        for item in node.get(key, {}).values():
            _close(item)


def closed_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The JSON schema of a model's fields, closed: an argument the model invents is
    refused by the loop's strict check, and a provider's strict mode, where one is
    used, could take the schema as it is. No tool is sent strict today (spec 15.5).

    Every object, the nested ones included, allows no other property and
    requires every one it has. An optional field (`X | None`) stays nullable:
    it is required, and null says it is not given. A field's default is left
    out, since a required field never takes it. The rest is Pydantic's own
    schema, unchanged. A field that maps free keys to values (a `dict`) cannot
    be closed and is refused with a ValueError.
    """
    schema = copy.deepcopy(model.model_json_schema())
    _close(schema)
    return schema


# --- what a provider yields ------------------------------------------------------------------


@dataclass(frozen=True)
class TextPiece:
    """A piece of the reply's text, as it arrives."""

    text: str

    def __post_init__(self) -> None:
        _some_text(self.text, "a piece of text")


@dataclass(frozen=True)
class ToolCallReady:
    """A tool call, once its arguments are complete."""

    call: ToolCall

    def __post_init__(self) -> None:
        if not isinstance(self.call, ToolCall):
            raise ValueError("a tool call is ready with its call")


@dataclass(frozen=True)
class Alive:
    """Something arrived from the model that is neither text nor a tool call: thinking
    in progress, or a keep-alive of the provider. It carries nothing; it only says
    the answer is still coming, so the caller may look at the time and at a stop."""


@dataclass(frozen=True)
class AnswerEnd:
    """The end of the provider's answer: why it ended, the tokens it used, its own form
    of the answer (None for none) and the model that answered."""

    stop_reason: ProviderStop
    usage: Usage
    native: JSON
    model: str

    def __post_init__(self) -> None:
        if self.stop_reason not in get_args(ProviderStop):
            raise ValueError("a provider's answer ends with end, tool_use, max_tokens or refused")
        if not isinstance(self.usage, Usage):
            raise ValueError("a provider's answer ends with its usage")
        _json(self.native, "a provider's native form")
        _some_text(self.model, "the model that answered")


type Event = TextPiece | ToolCallReady | Alive | AnswerEnd


class EventStream(Protocol):
    """The events of one answer, in order, which the caller may close before the end."""

    def __iter__(self) -> Iterator[Event]: ...

    def __next__(self) -> Event: ...

    def close(self) -> None: ...


class ChatProvider(Protocol):
    """A model provider, behind its adapter."""

    @property
    def name(self) -> str:
        """The provider's name, as a conversation is pinned to it."""
        ...

    def answer(
        self,
        instructions: str,
        tools: Sequence[ToolSpec],
        messages: Sequence[Message],
        max_output_tokens: int,
    ) -> EventStream:
        """Ask the model to answer `messages` under the stable `instructions`, with
        `tools` it may call, writing at most `max_output_tokens`.

        The events come as the provider sends them: pieces of text, tool calls
        once complete, `Alive` whenever something else arrives from the model,
        and last the end of the answer, once. An error is one of
        the `ProviderFailure` kinds, raised by this call or while the events are
        read. Closing the stream before its end stops the provider's work at
        once: nothing more is generated, read or paid for.
        """
        ...


@runtime_checkable
class CountsThinking(Protocol):
    """A provider that can tell how many thinking blocks one of its answers carries.

    Only the real-call check asks (`app.chat.check`), to say whether an answer with
    thinking was sent back. A provider that cannot tell does not have this method, and
    the check says it does not know.
    """

    def thinking_blocks(self, native: JSON) -> int:
        """How many thinking blocks of an answer whose own form is `native` (the
        `AnswerEnd`'s) go back with it when it is sent again."""
        ...


# --- what can go wrong ---------------------------------------------------------------------


class ProviderFailure(Exception):
    """A provider could not answer. No kind carries a response body or any text of the
    provider's: what the athlete is told is a fixed sentence of ours."""

    def __init__(self) -> None:
        super().__init__(type(self).__name__)


class ProviderNotConfigured(ProviderFailure):
    """No provider, or no key for it, is set."""


class ProviderAuthError(ProviderFailure):
    """The provider refused the key."""


class ProviderRateLimited(ProviderFailure):
    """The provider asks to wait: `retry_after_seconds`, whole seconds, when it said how
    long, else None."""

    def __init__(self, retry_after_seconds: int | None = None) -> None:
        if retry_after_seconds is not None:
            _count(retry_after_seconds, "the wait")
        super().__init__()
        self.retry_after_seconds = retry_after_seconds


class ProviderOverloaded(ProviderFailure):
    """The provider is too busy to answer now."""


class ProviderError(ProviderFailure):
    """Any other failure: the provider could not be reached, timed out, or answered
    with an error."""
