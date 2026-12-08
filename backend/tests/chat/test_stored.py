"""The stored shape of a message's parts (spec 15). Every value is made up."""

import json
import re
from typing import Any

import pytest

from app.chat.contract import Text, ToolCall, ToolResult
from app.chat.stored import part_from_json, part_to_json, parts_from_json, parts_to_json

TEXT = Text("Your week held 420 of load.")
CALL = ToolCall(
    id="call_1",
    name="get_week",
    arguments={"day": "2027-02-03", "sports": ["bike", "run"], "detail": None, "depth": 2},
)
RESULT = ToolResult(call_id="call_1", content='{"load": 420.5}', is_error=False)
ERROR = ToolResult(call_id="call_2", content='{"error": "No such week."}', is_error=True)


# Each shape pinned as JSON text, so a change to one is seen.
@pytest.mark.parametrize(
    ("part", "pinned"),
    [
        (TEXT, '{"type": "text", "text": "Your week held 420 of load."}'),
        (
            CALL,
            '{"type": "tool_call", "id": "call_1", "name": "get_week", "arguments": '
            '{"day": "2027-02-03", "sports": ["bike", "run"], "detail": null, "depth": 2}}',
        ),
        (
            RESULT,
            '{"type": "tool_result", "call_id": "call_1", "content": "{\\"load\\": 420.5}", '
            '"is_error": false}',
        ),
        (
            ERROR,
            '{"type": "tool_result", "call_id": "call_2", '
            '"content": "{\\"error\\": \\"No such week.\\"}", "is_error": true}',
        ),
    ],
)
def test_each_part_is_stored_in_its_pinned_shape(part: Any, pinned: str) -> None:
    assert json.dumps(part_to_json(part)) == pinned


@pytest.mark.parametrize("part", [TEXT, CALL, RESULT, ERROR])
def test_each_part_reads_back_as_it_was(part: Any) -> None:
    # Through JSON text, as the database gives it back.
    assert part_from_json(json.loads(json.dumps(part_to_json(part)))) == part


def test_parts_are_stored_and_read_back_in_their_order() -> None:
    parts = (TEXT, CALL)

    assert parts_to_json(parts) == [part_to_json(TEXT), part_to_json(CALL)]
    assert parts_from_json(json.loads(json.dumps(parts_to_json(parts)))) == parts
    assert parts_from_json([]) == ()


@pytest.mark.parametrize(
    ("data", "match"),
    [
        ("text", "a part is stored with a type of its own"),
        ({"text": "Hi"}, "a part is stored with a type of its own"),
        ({"type": "image", "url": "x"}, "a part is stored with a type of its own"),
        ({"type": "text"}, "a text part is stored with exactly the keys ['text', 'type']"),
        (
            {"type": "text", "text": "Hi", "extra": 1},
            "a text part is stored with exactly the keys ['text', 'type']",
        ),
        ({"type": "text", "text": 42}, "a text part is stored as text"),
        ({"type": "text", "text": ""}, "a text part is text that is not empty"),
        (
            {"type": "tool_call", "id": "c", "name": "get_week"},
            "a tool_call part is stored with exactly the keys",
        ),
        (
            {"type": "tool_call", "id": "c", "name": "get_week", "arguments": "{}"},
            "a tool call's arguments are a JSON object",
        ),
        (
            {"type": "tool_call", "id": 1, "name": "get_week", "arguments": {}},
            "a tool call's id is stored as text",
        ),
        (
            {"type": "tool_result", "call_id": "c", "content": "{}", "is_error": "no"},
            "whether a tool result is an error is stored as true or false",
        ),
        (
            {"type": "tool_result", "call_id": "c", "content": {}, "is_error": False},
            "a tool result is stored as text",
        ),
        (
            {"type": "tool_result", "call_id": "c", "content": "not json", "is_error": False},
            "a tool result is JSON text",
        ),
    ],
)
def test_a_shape_it_did_not_write_is_refused(data: Any, match: str) -> None:
    with pytest.raises(ValueError, match=re.escape(match)):
        part_from_json(data)


def test_parts_not_stored_as_a_list_are_refused() -> None:
    with pytest.raises(ValueError, match="a message's parts are stored as a list"):
        parts_from_json({"type": "text", "text": "Hi"})
