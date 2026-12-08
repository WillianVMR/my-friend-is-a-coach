"""The stored shape of a message's parts, as plain JSON (spec 15; step C1 of the coach).

Pure functions between the parts of `app.chat.contract` and what the `parts`
column of `conversation_message` holds: a list of objects, each with a `type`
and the part's fields, nothing lost. No version: a change to a shape is a
change to these functions and to the tests that pin them. A `*_from_json`
refuses, with a ValueError, any shape it did not write rather than guess: a
type it does not know, a key missing or one too many, a value of another kind.
What the constructors refuse is a ValueError too.

- Text: `{"type": "text", "text": ...}`.
- A tool call: `{"type": "tool_call", "id": ..., "name": ..., "arguments": {...}}`.
- A tool result: `{"type": "tool_result", "call_id": ..., "content": ..., "is_error": ...}`,
  the content as the JSON text the model was shown.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from app.chat.contract import Part, Text, ToolCall, ToolResult

_KEYS = {
    "text": frozenset({"type", "text"}),
    "tool_call": frozenset({"type", "id", "name", "arguments"}),
    "tool_result": frozenset({"type", "call_id", "content", "is_error"}),
}


def part_to_json(part: Part) -> dict[str, Any]:
    """A part as stored."""
    match part:
        case Text(text=text):
            return {"type": "text", "text": text}
        case ToolCall(id=id_, name=name, arguments=arguments):
            return {"type": "tool_call", "id": id_, "name": name, "arguments": arguments}
        case ToolResult(call_id=call_id, content=content, is_error=is_error):
            return {
                "type": "tool_result",
                "call_id": call_id,
                "content": content,
                "is_error": is_error,
            }


def _text(value: Any, what: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{what} is stored as text")
    return value


def part_from_json(data: Any) -> Part:
    """A part from what `part_to_json` stored; a ValueError for any other shape."""
    if not isinstance(data, Mapping) or data.get("type") not in _KEYS:
        raise ValueError("a part is stored with a type of its own")
    kind = data["type"]
    if set(data) != _KEYS[kind]:
        raise ValueError(f"a {kind} part is stored with exactly the keys {sorted(_KEYS[kind])}")
    if kind == "text":
        return Text(_text(data["text"], "a text part"))
    if kind == "tool_call":
        # The constructor refuses arguments that are not a JSON object.
        return ToolCall(
            id=_text(data["id"], "a tool call's id"),
            name=_text(data["name"], "a tool's name"),
            arguments=data["arguments"],
        )
    if not isinstance(data["is_error"], bool):
        raise ValueError("whether a tool result is an error is stored as true or false")
    return ToolResult(
        call_id=_text(data["call_id"], "a tool result's call id"),
        content=_text(data["content"], "a tool result"),
        is_error=data["is_error"],
    )


def parts_to_json(parts: Sequence[Part]) -> list[dict[str, Any]]:
    """A message's parts as stored, in their order."""
    return [part_to_json(part) for part in parts]


def parts_from_json(data: Any) -> tuple[Part, ...]:
    """A message's parts from what `parts_to_json` stored; a ValueError for any other shape."""
    if not isinstance(data, list):
        raise ValueError("a message's parts are stored as a list")
    return tuple(part_from_json(one) for one in data)
