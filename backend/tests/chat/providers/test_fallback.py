"""What is sent back of an answer the server's fallback gave (Anthropic's rule), and how many
thinking blocks go back with it. Made up."""

import json
from typing import cast

import anthropic

from app.chat.contract import JSON, CountsThinking, Message, Text, ToolCall
from app.chat.providers.anthropic import (
    AnthropicProvider,
    message_of,
    sent_after_fallback,
    thinking_blocks,
)
from tests.chat.providers.conversations import FALLBACK_MODEL, MODEL, fallback_block, thinking

TEXT_BEFORE: JSON = {"type": "text", "text": "Written before the switch."}
TEXT_AFTER: JSON = {"type": "text", "text": "Written after the switch."}
REDACTED: JSON = {"type": "redacted_thinking", "data": "made-up-data"}
USE_BEFORE: JSON = {"type": "tool_use", "id": "toolu_before", "name": "get_week", "input": {}}
USE_AFTER: JSON = {
    "type": "tool_use",
    "id": "toolu_after",
    "name": "get_week",
    "input": {"day": "2027-02-03"},
}


def test_without_a_fallback_block_every_block_goes_back_unchanged() -> None:
    blocks: list[JSON] = [thinking("a"), REDACTED, TEXT_BEFORE, USE_BEFORE]

    assert json.dumps(sent_after_fallback(blocks)) == json.dumps(blocks)


def test_with_one_fallback_block_thinking_and_tool_use_before_it_are_left_out() -> None:
    switch = fallback_block()
    blocks: list[JSON] = [
        thinking("a"),
        REDACTED,
        TEXT_BEFORE,
        USE_BEFORE,
        switch,
        thinking("b"),
        TEXT_AFTER,
        USE_AFTER,
    ]

    assert sent_after_fallback(blocks) == [
        TEXT_BEFORE,
        switch,
        thinking("b"),
        TEXT_AFTER,
        USE_AFTER,
    ]


def test_with_two_fallback_blocks_only_the_last_one_bounds_what_is_left_out() -> None:
    first = fallback_block()
    last: JSON = {
        **fallback_block(),
        "from": {"model": FALLBACK_MODEL},
        "to": {"model": "claude-made-up-second"},
    }
    blocks: list[JSON] = [
        thinking("a"),
        TEXT_BEFORE,
        first,
        thinking("b"),
        REDACTED,
        USE_BEFORE,
        last,
        thinking("c"),
        TEXT_AFTER,
    ]

    assert sent_after_fallback(blocks) == [TEXT_BEFORE, first, last, thinking("c"), TEXT_AFTER]


def test_the_rule_leaves_its_input_as_it_was() -> None:
    blocks: list[JSON] = [thinking("a"), fallback_block(), TEXT_AFTER]
    before = json.dumps(blocks)

    sent_after_fallback(blocks)

    assert json.dumps(blocks) == before


def test_an_assistant_message_the_fallback_answered_is_sent_back_by_the_rule() -> None:
    switch = fallback_block()
    native: JSON = [thinking("a"), switch, thinking("b"), TEXT_AFTER, USE_AFTER]
    message = Message(
        role="assistant",
        parts=(
            Text("Written after the switch."),
            ToolCall(id="toolu_after", name="get_week", arguments={"day": "2027-02-03"}),
        ),
        stop_reason="tool_use",
        native=native,
        model=FALLBACK_MODEL,
    )

    assert message_of(message)["content"] == [switch, thinking("b"), TEXT_AFTER, USE_AFTER]
    assert MODEL != FALLBACK_MODEL


# --- how many thinking blocks go back with an answer ---------------------------------------------


def test_the_thinking_blocks_sent_back_are_counted_redacted_ones_included() -> None:
    native: JSON = [thinking("a"), REDACTED, TEXT_BEFORE, thinking("b"), USE_BEFORE]

    assert thinking_blocks(native) == 3


def test_an_answer_with_no_thinking_counts_none() -> None:
    assert thinking_blocks([TEXT_BEFORE, USE_BEFORE]) == 0
    assert thinking_blocks(None) == 0


def test_thinking_left_out_before_a_fallback_block_is_not_counted() -> None:
    native: JSON = [thinking("a"), REDACTED, fallback_block(), thinking("b"), TEXT_AFTER]

    assert thinking_blocks(native) == 1


def test_the_provider_counts_as_the_rule_does_and_tells_the_check_it_can() -> None:
    provider = AnthropicProvider(
        cast("anthropic.Anthropic", object()), model=MODEL, effort="medium", fallbacks=True
    )

    assert isinstance(provider, CountsThinking)
    assert provider.thinking_blocks([thinking("a"), TEXT_AFTER]) == 1
