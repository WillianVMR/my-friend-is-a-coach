"""The Claude adapter turns the library's stream into the contract's events. Made-up streams."""

import json
import logging

import httpx2
import pytest

from app.chat.contract import (
    Alive,
    AnswerEnd,
    Event,
    Message,
    ProviderError,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    Usage,
)
from tests.chat.providers.sse import (
    FALLBACK_MODEL,
    MODEL,
    Chunks,
    StandInServer,
    body,
    fallback_block,
    message_delta,
    message_start,
    message_stop,
    ping,
    provider_on,
    streamed,
    text_block,
    thinking_block,
    tool_use_block,
)

QUESTION = Message(role="user", parts=(Text("How was my week?"),))


def answer_of(events: list[str]) -> list[Event]:
    server = StandInServer(streamed(events))
    provider = provider_on(server)
    return list(provider.answer("A made-up coach.", (), (QUESTION,), 16000))


def only(kind: type, events: list[Event]) -> list[Event]:
    return [one for one in events if isinstance(one, kind)]


def the_end(events: list[Event]) -> AnswerEnd:
    assert isinstance(events[-1], AnswerEnd)
    assert len(only(AnswerEnd, events)) == 1
    return events[-1]


def test_a_text_answer_yields_its_pieces_and_ends() -> None:
    events = answer_of(
        body(
            message_start(input_tokens=120, cache_read=100, cache_write=20),
            text_block(0, "Easy ", "ride."),
            message_delta("end_turn", output_tokens=42),
            message_stop(),
        )
    )

    assert only(TextPiece, events) == [TextPiece("Easy "), TextPiece("ride.")]
    end = the_end(events)
    assert end.stop_reason == "end"
    assert end.model == MODEL
    # The output count of message_delta replaces message_start's.
    assert end.usage == Usage(
        input_tokens=120, output_tokens=42, cache_read_tokens=100, cache_write_tokens=20
    )
    assert end.native == [{"type": "text", "text": "Easy ride."}]


def test_every_event_that_is_neither_text_nor_a_call_is_alive() -> None:
    events = answer_of(
        body(
            message_start(),
            ping(),
            thinking_block(0, "made-up-signature"),
            text_block(1, "Fine."),
            message_delta("end_turn"),
            message_stop(),
        )
    )

    # message_start; the thinking block's start, signature and stop; the text
    # block's start and stop; message_delta. The library drops `ping` itself.
    assert [type(one) for one in events] == [
        Alive,
        Alive,
        Alive,
        Alive,
        Alive,
        TextPiece,
        Alive,
        Alive,
        AnswerEnd,
    ]


def test_thinking_and_two_tool_calls_give_the_calls_once_complete_and_keep_native() -> None:
    events = answer_of(
        body(
            message_start(),
            thinking_block(0, "made-up-signature"),
            text_block(1, "Let me look."),
            tool_use_block(2, "toolu_a", "get_week", '{"day": ', '"2027-02-03"}'),
            tool_use_block(3, "toolu_b", "get_plan", "{}"),
            message_delta("tool_use"),
            message_stop(),
        )
    )

    calls = only(ToolCallReady, events)
    assert calls == [
        ToolCallReady(ToolCall(id="toolu_a", name="get_week", arguments={"day": "2027-02-03"})),
        ToolCallReady(ToolCall(id="toolu_b", name="get_plan", arguments={})),
    ]
    # The calls come after every other event, just before the end.
    assert events[-3:-1] == calls
    end = the_end(events)
    assert end.stop_reason == "tool_use"
    assert end.native == [
        {"type": "thinking", "thinking": "", "signature": "made-up-signature"},
        {"type": "text", "text": "Let me look."},
        {"type": "tool_use", "id": "toolu_a", "name": "get_week", "input": {"day": "2027-02-03"}},
        {"type": "tool_use", "id": "toolu_b", "name": "get_plan", "input": {}},
    ]
    # Native is plain JSON, which the store can keep and send again as it was.
    assert json.loads(json.dumps(end.native)) == end.native


def test_max_tokens_with_a_cut_tool_call_gives_no_call() -> None:
    events = answer_of(
        body(
            message_start(),
            text_block(0, "Let me look."),
            tool_use_block(1, "toolu_a", "get_week", '{"day": "2027-', stopped=False),
            message_delta("max_tokens"),
            message_stop(),
        )
    )

    assert only(ToolCallReady, events) == []
    assert the_end(events).stop_reason == "max_tokens"


def test_max_tokens_after_a_complete_tool_call_gives_no_call_either() -> None:
    events = answer_of(
        body(
            message_start(),
            tool_use_block(0, "toolu_a", "get_week", '{"day": "2027-02-03"}'),
            message_delta("max_tokens"),
            message_stop(),
        )
    )

    assert only(ToolCallReady, events) == []
    assert the_end(events).stop_reason == "max_tokens"


def test_a_refusal_ends_refused() -> None:
    events = answer_of(
        body(message_start(), text_block(0, "I"), message_delta("refusal"), message_stop())
    )

    assert the_end(events).stop_reason == "refused"
    assert only(ToolCallReady, events) == []


def test_stop_sequence_ends_as_end() -> None:
    events = answer_of(
        body(
            message_start(), text_block(0, "Fine."), message_delta("stop_sequence"), message_stop()
        )
    )

    assert the_end(events).stop_reason == "end"


@pytest.mark.parametrize(
    "stop_reason", ["pause_turn", "model_context_window_exceeded", "compaction", "made_up_reason"]
)
def test_a_stop_the_loop_cannot_go_on_from_is_a_provider_error(stop_reason: str) -> None:
    with pytest.raises(ProviderError):
        answer_of(
            body(
                message_start(),
                tool_use_block(0, "toolu_a", "get_week", '{"day": "2027-02-03"}'),
                message_delta(stop_reason),
                message_stop(),
            )
        )


def test_a_stream_that_ends_before_message_stop_is_a_provider_error() -> None:
    with pytest.raises(ProviderError):
        answer_of(body(message_start(), text_block(0, "Cut")))


def test_a_fallback_answer_names_the_model_that_answered_and_keeps_every_block() -> None:
    events = answer_of(
        body(
            message_start(model=MODEL),
            thinking_block(0, "made-up-before"),
            fallback_block(1),
            thinking_block(2, "made-up-after"),
            text_block(3, "Fine."),
            message_delta("end_turn"),
            message_stop(),
        )
    )

    end = the_end(events)
    assert end.model == FALLBACK_MODEL
    assert end.native == [
        {"type": "thinking", "thinking": "", "signature": "made-up-before"},
        {
            "type": "fallback",
            "from": {"model": MODEL},
            "to": {"model": FALLBACK_MODEL},
            "trigger": {"type": "refusal", "category": None},
        },
        {"type": "thinking", "thinking": "", "signature": "made-up-after"},
        {"type": "text", "text": "Fine."},
    ]


def test_only_the_calls_after_the_last_fallback_block_are_given() -> None:
    # A call before the switch is left out when the answer is sent back, and no
    # result may be sent for it: so it is never run.
    events = answer_of(
        body(
            message_start(),
            tool_use_block(0, "toolu_before", "get_week", '{"day": "2027-02-01"}'),
            fallback_block(1),
            tool_use_block(2, "toolu_after", "get_week", '{"day": "2027-02-03"}'),
            message_delta("tool_use"),
            message_stop(),
        )
    )

    assert only(ToolCallReady, events) == [
        ToolCallReady(ToolCall(id="toolu_after", name="get_week", arguments={"day": "2027-02-03"}))
    ]


def test_the_count_of_input_transformations_is_logged_by_reason_and_nothing_else(
    caplog: pytest.LogCaptureFixture,
) -> None:
    dropped = {
        "type": "thinking_dropped",
        "path": "messages.1.content.0",
        "reason": "prefix_binding_mismatch",
    }
    allowed = {
        "type": "thinking_mismatch_allowed",
        "path": "messages.3.content.0",
        "reason": "prefix_binding_mismatch",
    }
    model_dropped = {**dropped, "reason": "model_binding_mismatch"}
    with caplog.at_level(logging.INFO, logger="app.chat"):
        answer_of(
            body(
                message_start(transformations=[dropped, dropped, allowed, model_dropped]),
                text_block(0, "Fine."),
                message_delta("end_turn"),
                message_stop(),
            )
        )

    records = [one for one in caplog.records if one.name == "app.chat"]
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    message = records[0].getMessage()
    assert "model_binding_mismatch=1" in message
    assert "prefix_binding_mismatch=3" in message
    assert "messages." not in message


def test_no_input_transformation_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.chat"):
        answer_of(
            body(
                message_start(transformations=[]),
                text_block(0, "Fine."),
                message_delta("end_turn"),
                message_stop(),
            )
        )

    assert [one for one in caplog.records if one.name == "app.chat"] == []


def test_closing_the_events_after_the_first_text_closes_the_http_stream() -> None:
    events = body(
        message_start(),
        text_block(0, "Easy ", "ride."),
        message_delta("end_turn"),
        message_stop(),
    )
    chunks = Chunks(events)
    server = StandInServer(
        httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=chunks)
    )
    answer = provider_on(server).answer("A made-up coach.", (), (QUESTION,), 16000)

    seen: list[Event] = []
    for one in answer:
        seen.append(one)
        if isinstance(one, TextPiece):
            break
    answer.close()

    assert seen[-1] == TextPiece("Easy ")
    assert chunks.closed
    # message_start, the text block's start and its first piece: nothing more.
    assert chunks.read == 3


def test_an_answer_never_read_asks_nothing() -> None:
    server = StandInServer()
    answer = provider_on(server).answer("A made-up coach.", (), (QUESTION,), 16000)

    answer.close()

    assert server.requests == []
