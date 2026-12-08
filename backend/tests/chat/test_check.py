"""The command that makes one real call to the coach's provider, on stand-ins only.

No test here reaches a model provider. Each one gives `run_check` a provider
built by the test: the stand-in of `tests/chat/standin.py`, or the real adapter
on `httpx2.MockTransport`, answering with made-up event streams. The real path
of `main` (the settings from the environment and the provider factory) is
refused by a fixture of this module for every test, and a test holds that it is.
Every key, header, text and count is made up.
"""

import ast
import io
import json
import logging
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx2
import psycopg
import pytest
import sqlalchemy

import app.db.session
from app.chat import check
from app.chat.check import (
    FIXED_RESULT,
    FIXED_TOOL,
    INSTRUCTIONS,
    MAX_OUTPUT_TOKENS,
    QUESTION,
    run_check,
)
from app.chat.contract import (
    JSON,
    Alive,
    ChatProvider,
    Event,
    Message,
    ProviderAuthError,
    ProviderError,
    ProviderFailure,
    ProviderNotConfigured,
    ProviderOverloaded,
    ProviderRateLimited,
    ProviderStop,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    ToolResult,
    Usage,
)
from app.chat.providers import configured_provider
from app.chat.providers.anthropic import AnthropicProvider
from app.chat.tools import TOOLS
from app.settings import Settings
from tests.chat.providers.sse import (
    StandInServer,
    body,
    message_delta,
    message_start,
    message_stop,
    streamed,
    text_block,
    thinking_block,
    tool_use_block,
)
from tests.chat.standin import Fails, Script, StandIn, end
from tests.conftest import make_settings

MADE_UP_KEY = "sk-made-up-key-for-the-check-0123456789"
MADE_UP_REPLY = "Made-up reply marker"
MADE_UP_HEADER = "req_made_up_header_value"
MADE_UP_BODY = "made-up-body-marker-of-a-refused-request"

FIRST_USAGE = Usage(
    input_tokens=1500, output_tokens=60, cache_read_tokens=0, cache_write_tokens=1400
)
SECOND_USAGE = Usage(
    input_tokens=30, output_tokens=25, cache_read_tokens=1400, cache_write_tokens=50
)
THINKING: JSON = {"type": "thinking", "thinking": "", "signature": "made-up-signature"}
CALL = ToolCall(id="toolu_made_up_1", name="get_fixed_number", arguments={})
FIRST_NATIVE: JSON = [
    THINKING,
    {"type": "tool_use", "id": "toolu_made_up_1", "name": "get_fixed_number", "input": {}},
]
SECOND_NATIVE: JSON = [{"type": "text", "text": "The number is 42."}]


@pytest.fixture(autouse=True)
def no_real_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """The command's real path reads the environment and builds a client on the real
    network: no test of this module may take it by accident."""

    def refuse(*_args: object, **_kwargs: object) -> None:
        pytest.fail("a test reached the check's real settings or real provider")

    monkeypatch.setattr(check, "get_settings", refuse)
    monkeypatch.setattr(check, "configured_provider", refuse)


def settings_of(**overrides: object) -> Settings:
    return make_settings(coach_provider="anthropic", anthropic_api_key=MADE_UP_KEY, **overrides)


def clock(*readings: float) -> Callable[[], float]:
    values = iter(readings)
    return lambda: next(values)


def run(
    build: Callable[[Settings], ChatProvider],
    settings: Settings | None = None,
    elapsed: float = 7.6,
) -> tuple[int, list[str]]:
    out = io.StringIO()
    status = run_check(
        settings or settings_of(), build, out=out, monotonic=clock(100.0, 100.0 + elapsed)
    )
    return status, out.getvalue().splitlines()


def standin(*script: Script) -> tuple[StandIn, Callable[[Settings], ChatProvider]]:
    provider = StandIn(script)
    return provider, lambda _settings: provider


def asks_the_tool(*calls: ToolCall) -> list[Event]:
    return [
        Alive(),
        *(ToolCallReady(call) for call in calls),
        end("tool_use", usage=FIRST_USAGE, native=FIRST_NATIVE),
    ]


def says(*pieces: str) -> list[Event]:
    return [
        *(TextPiece(piece) for piece in pieces),
        Alive(),
        end("end", usage=SECOND_USAGE, native=SECOND_NATIVE),
    ]


HAPPY_OUTPUT = [
    "Provider: standin, configured model claude-opus-5-5",
    "Call 1: answered by standin-model, stop reason tool_use",
    "  tokens: input 1500, output 60, read from cache 0, written to cache 1400",
    "  text pieces: 0; tool call arrived: yes; its name matched: yes",
    "Call 2: answered by standin-model, stop reason end",
    "  tokens: input 30, output 25, read from cache 1400, written to cache 50",
    "  text pieces: 2; tool call arrived: no",
    "  read anything from the cache: yes",
    "Final text holds 42: yes",
    "Wall time: 8 s",
    "The coach's provider answers as the adapter expects.",
]


# --- the turn, on the stand-in -----------------------------------------------------------------


def test_the_happy_path_prints_exactly_these_lines() -> None:
    _, build = standin(asks_the_tool(CALL), says("The number ", "is 42."))

    status, lines = run(build)

    assert lines == HAPPY_OUTPUT
    assert status == 0


def test_the_first_call_holds_the_instructions_the_tools_and_the_question() -> None:
    provider, build = standin(asks_the_tool(CALL), says("The number is 42."))

    run(build)

    first = provider.calls[0]
    assert first.instructions == INSTRUCTIONS
    assert first.messages == (Message(role="user", parts=(Text(QUESTION),)),)
    assert first.max_output_tokens == MAX_OUTPUT_TOKENS == 2000
    # The made-up tool first, then the seven real tools' definitions as the coach sends them.
    assert first.tools == (FIXED_TOOL, *TOOLS.specs)
    assert len(first.tools) == 8


def test_the_second_call_sends_the_answer_back_as_it_came_and_the_fixed_result() -> None:
    provider, build = standin(asks_the_tool(CALL), says("The number is 42."))

    run(build)

    assert len(provider.calls) == 2
    second = provider.calls[1]
    assert second.instructions == INSTRUCTIONS
    assert second.tools == provider.calls[0].tools
    assert second.max_output_tokens == 2000
    assert second.messages == (
        Message(role="user", parts=(Text(QUESTION),)),
        Message(
            role="assistant",
            parts=(CALL,),
            stop_reason="tool_use",
            native=FIRST_NATIVE,
            model="standin-model",
        ),
        Message(
            role="tool",
            parts=(ToolResult(call_id=CALL.id, content='{"number": 42}', is_error=False),),
        ),
    )
    assert FIXED_RESULT == '{"number": 42}'
    assert all(one.ended for one in provider.answers)


def test_the_made_up_tool_takes_no_argument_and_no_real_tool_has_its_name() -> None:
    assert FIXED_TOOL.name == "get_fixed_number"
    assert FIXED_TOOL.schema == {
        "type": "object",
        "title": "NoArguments",
        "description": "A tool that takes nothing.",
        "properties": {},
        "required": [],
        "additionalProperties": False,
    }
    assert "get_fixed_number" not in TOOLS
    assert "get_fixed_number" in INSTRUCTIONS


def test_the_tool_not_called_is_one_call_and_says_so() -> None:
    provider, build = standin(
        [TextPiece("I cannot."), end("end", usage=FIRST_USAGE, native=SECOND_NATIVE)]
    )

    status, lines = run(build)

    assert len(provider.calls) == 1
    assert lines == [
        "Provider: standin, configured model claude-opus-5-5",
        "Call 1: answered by standin-model, stop reason end",
        "  tokens: input 1500, output 60, read from cache 0, written to cache 1400",
        "  text pieces: 1; tool call arrived: no",
        "Final text holds 42: no",
        "Wall time: 8 s",
        "Not as the adapter expects: the first answer asked for no tool; "
        "the final text does not hold 42.",
    ]
    assert status == 1


def test_another_tool_is_answered_with_an_error_and_runs_nothing() -> None:
    other = ToolCall(id="toolu_made_up_2", name="get_week", arguments={"day": "2027-02-03"})
    provider, build = standin(asks_the_tool(other), says("The number is 42."))

    status, lines = run(build)

    assert lines[3] == "  text pieces: 0; tool call arrived: yes; its name matched: no"
    assert lines[-1] == "Not as the adapter expects: the first answer asked for another tool."
    assert status == 1
    tool_message = provider.calls[1].messages[2]
    assert tool_message.tool_results == (
        ToolResult(
            call_id=other.id,
            content=json.dumps({"error": "This check runs only get_fixed_number"}),
            is_error=True,
        ),
    )


def test_the_right_tool_beside_another_is_no_match_and_each_call_is_answered() -> None:
    other = ToolCall(id="toolu_made_up_2", name="get_plan", arguments={})
    provider, build = standin(asks_the_tool(CALL, other), says("The number is 42."))

    status, lines = run(build)

    assert lines[3] == "  text pieces: 0; tool call arrived: yes; its name matched: no"
    assert status == 1
    results = provider.calls[1].messages[2].tool_results
    assert [(one.call_id, one.is_error) for one in results] == [(CALL.id, False), (other.id, True)]
    assert results[0].content == FIXED_RESULT


@pytest.mark.parametrize(
    "text",
    ["The number is 41.", "The number is 142.", "It is 420.", "It is 42.5.", "It is 4,200."],
)
def test_a_final_text_without_42_fails(text: str) -> None:
    _, build = standin(asks_the_tool(CALL), says(text))

    status, lines = run(build)

    assert lines[-3] == "Final text holds 42: no"
    assert lines[-1] == "Not as the adapter expects: the final text does not hold 42."
    assert status == 1


@pytest.mark.parametrize("text", ["42", "The number is 42.", "It returns 42, as asked.", "(42)"])
def test_42_alone_is_found(text: str) -> None:
    _, build = standin(asks_the_tool(CALL), says(text))

    status, lines = run(build)

    assert lines[-3] == "Final text holds 42: yes"
    assert status == 0


def test_a_second_answer_that_asks_for_a_tool_again_fails_and_no_third_call_is_made() -> None:
    again = ToolCall(id="toolu_made_up_3", name="get_fixed_number", arguments={})
    provider, build = standin(
        asks_the_tool(CALL),
        [TextPiece("42"), ToolCallReady(again), end("tool_use", usage=SECOND_USAGE)],
    )

    status, lines = run(build)

    assert len(provider.calls) == 2
    assert lines[4:8] == [
        "Call 2: answered by standin-model, stop reason tool_use",
        "  tokens: input 30, output 25, read from cache 1400, written to cache 50",
        "  text pieces: 1; tool call arrived: yes; its name matched: yes",
        "  read anything from the cache: yes",
    ]
    assert lines[-1] == "Not as the adapter expects: the second answer did not end with text."
    assert status == 1


def test_no_cache_read_on_the_second_call_is_information_not_a_failure() -> None:
    cold = Usage(input_tokens=1450, output_tokens=25, cache_read_tokens=0, cache_write_tokens=0)
    _, build = standin(
        asks_the_tool(CALL), [TextPiece("The number is 42."), end("end", usage=cold)]
    )

    status, lines = run(build)

    assert lines[7] == "  read anything from the cache: no"
    assert lines[-1] == "The coach's provider answers as the adapter expects."
    assert status == 0


@pytest.mark.parametrize(("stop", "pieces"), [("max_tokens", "The number"), ("refused", "No.")])
def test_a_second_answer_cut_or_refused_fails(stop: ProviderStop, pieces: str) -> None:
    _, build = standin(asks_the_tool(CALL), [TextPiece(pieces), end(stop, usage=SECOND_USAGE)])

    status, lines = run(build)

    assert lines[4] == f"Call 2: answered by standin-model, stop reason {stop}"
    assert "the second answer did not end with text" in lines[-1]
    assert status == 1


def test_the_wall_time_is_rounded_to_whole_seconds() -> None:
    _, build = standin(asks_the_tool(CALL), says("42"))

    assert run(build, elapsed=12.4)[1][-2] == "Wall time: 12 s"


def test_a_model_name_that_is_not_plain_is_not_printed() -> None:
    _, build = standin([ToolCallReady(CALL), end("tool_use", model="odd\x1b[31m name")], says("42"))

    status, lines = run(build, settings_of(coach_model="also odd\nname"))

    assert lines[0] == "Provider: standin, configured model a name that is not plain"
    assert lines[1] == "Call 1: answered by a name that is not plain, stop reason tool_use"
    assert "\x1b" not in "\n".join(lines)
    assert status == 0


# --- what goes wrong ---------------------------------------------------------------------------

ERRORS = [
    (ProviderAuthError(), "ProviderAuthError: The model provider did not accept the API key."),
    (
        ProviderRateLimited(7),
        "ProviderRateLimited: The model provider's rate limit was reached.",
    ),
    (ProviderOverloaded(), "ProviderOverloaded: The model provider is overloaded."),
    (ProviderError(), "ProviderError: The model provider could not be reached."),
]


@pytest.mark.parametrize(("error", "said"), ERRORS)
def test_a_provider_error_on_the_first_call(error: ProviderFailure, said: str) -> None:
    provider, build = standin(error)

    status, lines = run(build)

    assert len(provider.calls) == 1
    assert lines == [
        "Provider: standin, configured model claude-opus-5-5",
        f"Call 1: failed, {said}",
        "Final text holds 42: no",
        "Wall time: 8 s",
        "Not as the adapter expects: the provider failed.",
    ]
    assert status == 1


@pytest.mark.parametrize(("error", "said"), ERRORS)
def test_a_provider_error_in_the_middle_of_the_second_answer(
    error: ProviderFailure, said: str
) -> None:
    provider, build = standin(asks_the_tool(CALL), Fails((TextPiece("The number"),), error))

    status, lines = run(build)

    assert lines[4] == f"Call 2: failed, {said}"
    assert lines[5:] == [
        "Final text holds 42: no",
        "Wall time: 8 s",
        "Not as the adapter expects: the provider failed.",
    ]
    assert status == 1
    assert provider.answers[1].ended


def test_an_answer_with_no_end_is_a_provider_error() -> None:
    _, build = standin([TextPiece("The number")])

    status, lines = run(build)

    assert lines[1] == "Call 1: failed, ProviderError: The model provider could not be reached."
    assert status == 1


def test_an_unexpected_exception_prints_its_class_only() -> None:
    _, build = standin(RuntimeError(MADE_UP_REPLY))

    status, lines = run(build)

    assert lines[1] == "Call 1: failed, RuntimeError"
    assert MADE_UP_REPLY not in "\n".join(lines)
    assert status == 1


def test_not_connected_is_one_sentence_and_status_2() -> None:
    def not_configured(_settings: Settings) -> ChatProvider:
        raise ProviderNotConfigured()

    status, lines = run(not_configured)

    assert lines == ["The coach is not connected: no model provider is set."]
    assert status == 2


@pytest.mark.parametrize(
    "values", [{}, {"coach_provider": "anthropic"}, {"anthropic_api_key": MADE_UP_KEY}]
)
def test_not_connected_by_the_real_factory(values: dict[str, str]) -> None:
    # The real factory refuses before it builds any client: nothing is asked.
    status, lines = run(configured_provider, make_settings(**values))

    assert lines == ["The coach is not connected: no model provider is set."]
    assert status == 2


# --- the real adapter, on a stand-in transport ---------------------------------------------------


def on_transport(server: StandInServer) -> Callable[[Settings], ChatProvider]:
    """The provider the real factory builds from the settings, its client copied onto a
    stand-in transport. The factory's own client is closed unused."""

    def build(settings: Settings) -> ChatProvider:
        real = configured_provider(settings)
        assert isinstance(real, AnthropicProvider)
        client = real.client.copy(
            http_client=httpx2.Client(transport=httpx2.MockTransport(server)), max_retries=0
        )
        real.client.close()
        return AnthropicProvider(
            client, model=real.model, effort=real.effort, fallbacks=real.fallbacks
        )

    return build


def with_header(response: httpx2.Response) -> httpx2.Response:
    response.headers["request-id"] = MADE_UP_HEADER
    return response


def first_answer() -> httpx2.Response:
    return with_header(
        streamed(
            body(
                message_start(input_tokens=1500, cache_read=0, cache_write=1400),
                thinking_block(0, "made-up-signature"),
                tool_use_block(1, "toolu_made_up_1", "get_fixed_number", "{}"),
                message_delta("tool_use", output_tokens=60),
                message_stop(),
            )
        )
    )


def second_answer(*pieces: str) -> httpx2.Response:
    return with_header(
        streamed(
            body(
                message_start(input_tokens=30, cache_read=1400, cache_write=50),
                text_block(0, *pieces),
                message_delta("end_turn", output_tokens=25),
                message_stop(),
            )
        )
    )


ADAPTER_OUTPUT = [
    "Provider: anthropic, configured model claude-opus-5-5",
    "Call 1: answered by claude-opus-5-5, stop reason tool_use",
    "  tokens: input 1500, output 60, read from cache 0, written to cache 1400",
    "  text pieces: 0; tool call arrived: yes; its name matched: yes",
    "Call 2: answered by claude-opus-5-5, stop reason end",
    "  tokens: input 30, output 25, read from cache 1400, written to cache 50",
    "  text pieces: 2; tool call arrived: no",
    "  read anything from the cache: yes",
    "Final text holds 42: yes",
    "Wall time: 8 s",
    "The coach's provider answers as the adapter expects.",
]


def test_the_real_adapter_on_a_stand_in_transport() -> None:
    server = StandInServer(first_answer(), second_answer("The number is 42. ", MADE_UP_REPLY))

    status, lines = run(on_transport(server))

    assert lines == ADAPTER_OUTPUT
    assert status == 0


def test_the_requests_the_real_adapter_sends() -> None:
    server = StandInServer(first_answer(), second_answer("The number is 42."))

    run(on_transport(server))

    assert len(server.requests) == 2
    for request in server.requests:
        # The configured key reaches the request, in whichever header the library sends it.
        assert any(MADE_UP_KEY in value for value in request.headers.values())
        assert set(request.headers["anthropic-beta"].split(",")) == {
            "thinking-binding-controls-2026-08-01",
            "server-side-fallback-2026-07-01",
        }
    first, second = (json.loads(request.content) for request in server.requests)
    assert first["model"] == "claude-opus-5-5"
    assert first["max_tokens"] == 2000
    assert first["output_config"] == {"effort": "medium"}
    assert first["fallbacks"] == "default"
    assert first["thinking"] == {
        "type": "adaptive",
        "block_binding": {"prefix_mismatch_behavior": "drop_block"},
    }
    assert first["system"] == [
        {"type": "text", "text": INSTRUCTIONS, "cache_control": {"type": "ephemeral"}}
    ]
    assert [tool["name"] for tool in first["tools"]] == ["get_fixed_number", *TOOLS]
    assert all(tool["strict"] is True for tool in first["tools"])
    assert first["messages"] == [
        {
            "role": "user",
            "content": [{"type": "text", "text": QUESTION, "cache_control": {"type": "ephemeral"}}],
        }
    ]
    # The first answer goes back as it came, its thinking block and signature included,
    # then the fixed result, the last block marked for the cache.
    question, answer, result = second["messages"]
    assert question == {"role": "user", "content": [{"type": "text", "text": QUESTION}]}
    assert answer["role"] == "assistant"
    assert [block["type"] for block in answer["content"]] == ["thinking", "tool_use"]
    assert answer["content"][0]["signature"] == "made-up-signature"
    assert answer["content"][1]["id"] == "toolu_made_up_1"
    assert result == {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "tool_use_id": "toolu_made_up_1",
                "content": '{"number": 42}',
                "is_error": False,
                "cache_control": {"type": "ephemeral"},
            }
        ],
    }
    assert second["tools"] == first["tools"]
    assert second["system"] == first["system"]


def test_without_fallbacks_the_request_has_neither_the_fallback_nor_its_beta() -> None:
    server = StandInServer(first_answer(), second_answer("42"))

    run(on_transport(server), settings_of(coach_fallbacks=False))

    first = json.loads(server.requests[0].content)
    assert "fallbacks" not in first
    assert server.requests[0].headers["anthropic-beta"] == "thinking-binding-controls-2026-08-01"


# --- main: the settings, the logger, and nothing printed that must not be ---------------------


@pytest.fixture
def main_on(monkeypatch: pytest.MonkeyPatch) -> Callable[[Callable[[Settings], ChatProvider]], int]:
    """`main` with its settings and its factory replaced, nothing else."""

    def call(build: Callable[[Settings], ChatProvider]) -> int:
        monkeypatch.setattr(check, "get_settings", settings_of)
        monkeypatch.setattr(check, "configured_provider", build)
        monkeypatch.setattr(check, "monotonic", clock(100.0, 107.6))
        return check.main()

    return call


def test_the_real_path_is_refused_in_every_test() -> None:
    with pytest.raises(pytest.fail.Exception):
        check.main()


def test_main_prints_nothing_of_the_key_the_reply_or_a_header(
    main_on: Callable[[Callable[[Settings], ChatProvider]], int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    server = StandInServer(first_answer(), second_answer("The number is 42. ", MADE_UP_REPLY))

    status = main_on(on_transport(server))

    out, err = capsys.readouterr()
    assert out.splitlines() == ADAPTER_OUTPUT
    assert err == ""
    assert status == 0
    for secret in (MADE_UP_KEY, MADE_UP_REPLY, MADE_UP_HEADER, "made-up-signature"):
        assert secret not in out + err


def refused_request() -> httpx2.Response:
    return httpx2.Response(
        400,
        headers={"request-id": MADE_UP_HEADER},
        json={
            "type": "error",
            "error": {"type": "invalid_request_error", "message": MADE_UP_BODY},
        },
    )


def test_a_refused_request_prints_the_class_its_sentence_and_the_adapters_warning(
    main_on: Callable[[Callable[[Settings], ChatProvider]], int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    server = StandInServer(refused_request())

    status = main_on(on_transport(server))

    out, err = capsys.readouterr()
    assert out.splitlines() == [
        "Provider: anthropic, configured model claude-opus-5-5",
        "Call 1: failed, ProviderError: The model provider could not be reached.",
        "Final text holds 42: no",
        "Wall time: 8 s",
        "Not as the adapter expects: the provider failed.",
    ]
    assert err.splitlines() == ["WARNING app.chat: The model provider failed: BadRequestError 400"]
    assert status == 1
    for secret in (MADE_UP_BODY, MADE_UP_KEY, MADE_UP_HEADER, "invalid_request_error"):
        assert secret not in out + err


def test_main_leaves_the_logger_as_it_found_it(
    main_on: Callable[[Callable[[Settings], ChatProvider]], int],
) -> None:
    before = list(logging.getLogger("app.chat").handlers)

    main_on(on_transport(StandInServer(refused_request())))

    assert logging.getLogger("app.chat").handlers == before


@pytest.fixture
def no_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Every way to an engine or a connection fails the test."""
    tried: list[str] = []

    def refuse(name: str) -> Callable[..., None]:
        def refused(*_args: object, **_kwargs: object) -> None:
            tried.append(name)
            pytest.fail(f"the check opened the database: {name}")

        return refused

    monkeypatch.setattr(sqlalchemy, "create_engine", refuse("sqlalchemy.create_engine"))
    monkeypatch.setattr(app.db.session, "create_engine", refuse("app.db.session.create_engine"))
    monkeypatch.setattr(app.db.session, "create_db_engine", refuse("create_db_engine"))
    monkeypatch.setattr(psycopg, "connect", refuse("psycopg.connect"))
    monkeypatch.setattr(psycopg.Connection, "connect", refuse("psycopg.Connection.connect"))
    yield tried
    assert tried == []


def test_main_opens_no_database(
    no_database: list[str],
    main_on: Callable[[Callable[[Settings], ChatProvider]], int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The settings name a database nothing listens on (make_settings): it is never asked.
    server = StandInServer(first_answer(), second_answer("42"))

    assert main_on(on_transport(server)) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "The coach's provider answers as the adapter expects."
    )


CHECK = Path(check.__file__)


def test_the_command_imports_nothing_of_the_database_or_the_provider_library() -> None:
    modules: list[str] = []
    for node in ast.walk(ast.parse(CHECK.read_text())):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.append(node.module)

    assert modules, "the command's imports were not found"
    for module in modules:
        assert not module.startswith(("sqlalchemy", "psycopg", "app.db", "anthropic")), module
