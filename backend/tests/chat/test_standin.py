"""The stand-in provider answers from its script and records what it was given."""

import pytest

from app.chat.contract import (
    Alive,
    ChatProvider,
    Event,
    Message,
    ProviderOverloaded,
    ProviderRateLimited,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    ToolSpec,
)
from tests.chat.standin import NAME, Answered, Call, Fails, StandIn, end

QUESTION = Message(role="user", parts=(Text("How was my week?"),))
TOOL = ToolSpec(name="get_week", description="The week of a day.", schema={"type": "object"})
CALL = ToolCall(id="call_1", name="get_week", arguments={"day": "2027-02-03"})


def ask(provider: ChatProvider) -> object:
    return provider.answer("Be brief.", [TOOL], [QUESTION], 1_000)


def test_it_is_a_chat_provider() -> None:
    provider: ChatProvider = StandIn([])

    assert provider.name == NAME


def test_each_call_takes_the_next_answer_and_records_what_it_was_given() -> None:
    first: list[Event] = [
        TextPiece("Let me "),
        TextPiece("look."),
        ToolCallReady(CALL),
        end("tool_use"),
    ]
    second: list[Event] = [TextPiece("A good week."), end()]
    provider = StandIn([first, second])
    messages = [QUESTION]

    assert list(provider.answer("Be brief.", [TOOL], messages, 1_000)) == first
    messages.append(Message(role="user", parts=(Text("And today?"),)))
    assert list(provider.answer("Be brief.", (), messages, 500)) == second

    assert provider.calls == [
        # Copied when the call was made: the list given changed after.
        Call("Be brief.", (TOOL,), (QUESTION,), 1_000),
        Call("Be brief.", (), (QUESTION, messages[1]), 500),
    ]
    assert provider.answers == [Answered(ended=True), Answered(ended=True)]


def test_an_error_alone_is_raised_by_the_call() -> None:
    provider = StandIn([ProviderRateLimited(30)])

    with pytest.raises(ProviderRateLimited) as raised:
        ask(provider)

    assert raised.value.retry_after_seconds == 30
    assert len(provider.calls) == 1


def test_an_error_after_events_is_raised_once_they_are_read() -> None:
    provider = StandIn([Fails((TextPiece("Half"),), ProviderOverloaded())])
    stream = provider.answer("Be brief.", [TOOL], [QUESTION], 1_000)

    assert next(stream) == TextPiece("Half")
    with pytest.raises(ProviderOverloaded):
        next(stream)
    assert provider.answers == [Answered(ended=True)]


def test_a_stream_closed_before_its_end_is_recorded() -> None:
    provider = StandIn([[TextPiece("One"), TextPiece("two"), end()]])
    stream = provider.answer("Be brief.", [TOOL], [QUESTION], 1_000)

    next(stream)
    stream.close()

    assert provider.answers == [Answered(closed_early=True)]
    assert list(stream) == []


def test_a_stream_closed_before_it_was_read_is_closed_early() -> None:
    provider = StandIn([[end()]])

    provider.answer("Be brief.", [TOOL], [QUESTION], 1_000).close()

    assert provider.answers == [Answered(closed_early=True)]


def test_a_stream_closed_before_its_error_is_closed_early() -> None:
    provider = StandIn([Fails((), ProviderOverloaded())])

    provider.answer("Be brief.", [TOOL], [QUESTION], 1_000).close()

    assert provider.answers == [Answered(closed_early=True)]


def test_a_stream_closed_once_its_last_event_was_read_ended() -> None:
    provider = StandIn([[TextPiece("Done."), end()]])
    stream = provider.answer("Be brief.", [TOOL], [QUESTION], 1_000)

    next(stream)
    next(stream)
    stream.close()

    assert provider.answers == [Answered(ended=True)]


def test_asking_for_more_answers_than_were_scripted_fails_the_test() -> None:
    provider = StandIn([[end()]])
    list(provider.answer("Be brief.", [TOOL], [QUESTION], 1_000))

    with pytest.raises(pytest.fail.Exception, match="asked for answer 2, but only 1 were scripted"):
        provider.answer("Be brief.", [TOOL], [QUESTION], 1_000)


def test_an_answer_can_say_it_is_alive_between_its_events() -> None:
    events: list[Event] = [Alive(), TextPiece("A good "), Alive(), TextPiece("week."), end()]
    provider = StandIn([events])

    assert list(provider.answer("Be brief.", [TOOL], [QUESTION], 1_000)) == events
    assert provider.answers == [Answered(ended=True)]
