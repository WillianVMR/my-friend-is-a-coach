"""The command that asks the coach's provider two real questions, on stand-ins only.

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
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import httpx2
import psycopg
import pytest
import sqlalchemy

import app.db.session
from app.chat import check
from app.chat.check import (
    DRAFT_RESULT,
    FIXED_RESULT,
    FIXED_TOOL,
    INSTRUCTIONS,
    MADE_UP_DRAFT,
    MADE_UP_OPTIONS,
    MADE_UP_WEEK,
    MAX_OUTPUT_TOKENS,
    OPTIONS_RESULT,
    QUESTION,
    SECOND_QUESTION,
    WEEK_TOOL,
    holds_the_answer,
    holds_the_fact,
    run_check,
    second_instructions,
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
    ToolSpec,
    Usage,
)
from app.chat.numbers import holds_a_number
from app.chat.prompts import COACH, NOTES_HEADING, instructions
from app.chat.providers import configured_provider
from app.chat.providers.anthropic import AnthropicProvider
from app.chat.tools import TOOLS
from app.chat.tools.brief_options import BriefOptionsResult
from app.chat.tools.propose_brief import ProposeResult
from app.methodology.loader import Installed, LoadedMethodology, load_installed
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
from tests.chat.standin import Answered, Call, Fails, Script, StandIn, Stream, end
from tests.conftest import make_settings
from tests.methodology.documents import document, write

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

# The second question's two answers.
THIRD_USAGE = Usage(
    input_tokens=9000, output_tokens=700, cache_read_tokens=0, cache_write_tokens=8800
)
FOURTH_USAGE = Usage(
    input_tokens=60, output_tokens=40, cache_read_tokens=8800, cache_write_tokens=90
)
WEEK_CALL = ToolCall(id="toolu_made_up_3", name="get_made_up_week", arguments={})
THIRD_NATIVE: JSON = [
    THINKING,
    {"type": "tool_use", "id": "toolu_made_up_3", "name": "get_made_up_week", "input": {}},
]
NO_THINKING_NATIVE: JSON = [
    {"type": "tool_use", "id": "toolu_made_up_3", "name": "get_made_up_week", "input": {}},
]
RIGHT_ANSWER = ("Cedar rode on Saturday. ", "The run lasts 35 minutes.")
NO_NOTES: Mapping[str, LoadedMethodology] = Installed([])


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


class Clock:
    """A monotonic clock: its `readings` first, one for each time it is read, then `now`,
    which a timed stand-in moves on as its events arrive."""

    def __init__(self, *readings: float) -> None:
        self.readings = list(readings)
        self.now = readings[-1] if readings else 0.0

    def __call__(self) -> float:
        if self.readings:
            self.now = self.readings.pop(0)
        return self.now


@dataclass
class Timed:
    """The stand-in of `script`, whose events of answer N (from 1) arrive `delays[N]`
    seconds apart: the clock moves on by the delay before each event, the first one's
    from the request."""

    script: Sequence[Script]
    clock: Clock = field(default_factory=Clock)
    delays: Mapping[int, Sequence[float]] = field(default_factory=dict)
    inner: StandIn = field(init=False)

    def __post_init__(self) -> None:
        self.inner = StandIn(self.script)

    @property
    def name(self) -> str:
        return self.inner.name

    @property
    def calls(self) -> list[Call]:
        return self.inner.calls

    @property
    def answers(self) -> list[Answered]:
        return self.inner.answers

    def answer(
        self,
        instructions: str,
        tools: Sequence[ToolSpec],
        messages: Sequence[Message],
        max_output_tokens: int,
    ) -> Generator[Event]:
        number = len(self.calls) + 1
        stream = self.inner.answer(instructions, tools, messages, max_output_tokens)
        return self._timed(stream, list(self.delays.get(number, ())))

    def _timed(self, stream: Stream, delays: list[float]) -> Generator[Event]:
        try:
            for event in stream:
                if delays:
                    self.clock.now += delays.pop(0)
                yield event
        finally:
            stream.close()


@dataclass
class Thinks(Timed):
    """A stand-in that can tell how many thinking blocks an answer carries: the blocks of
    its made-up native form whose type is thinking."""

    def thinking_blocks(self, native: JSON) -> int:
        blocks = native if isinstance(native, list) else []
        return sum(1 for one in blocks if isinstance(one, dict) and one["type"] == "thinking")


def run(
    build: Callable[[Settings], ChatProvider],
    settings: Settings | None = None,
    elapsed: float = 7.6,
    *,
    clock: Clock | None = None,
    installed: Mapping[str, LoadedMethodology] = NO_NOTES,
) -> tuple[int, list[str]]:
    out = io.StringIO()
    status = run_check(
        settings or settings_of(),
        build,
        out=out,
        monotonic=clock or Clock(100.0, 100.0 + elapsed),
        methodologies=installed,
    )
    return status, out.getvalue().splitlines()


def thinks_and_asks(*calls: ToolCall, native: JSON = THIRD_NATIVE) -> list[Event]:
    return [
        Alive(),
        Alive(),
        *(ToolCallReady(call) for call in calls),
        end("tool_use", usage=THIRD_USAGE, native=native),
    ]


def answers(*pieces: str) -> list[Event]:
    return [
        *(TextPiece(piece) for piece in pieces),
        end("end", usage=FOURTH_USAGE, native=[{"type": "text", "text": "Made up."}]),
    ]


# The second question's usual answers: it thinks, calls the made-up tool, and answers right.
SECOND: tuple[Script, ...] = (thinks_and_asks(WEEK_CALL), answers(*RIGHT_ANSWER))


def standin(*script: Script) -> tuple[Thinks, Callable[[Settings], ChatProvider]]:
    """A stand-in that answers the first question by `script` and the second, asked only
    when the first held, by `SECOND`."""
    provider = Thinks((*script, *SECOND))
    return provider, lambda _settings: provider


def first_of(lines: list[str]) -> list[str]:
    """The lines of the first question, up to its verdict."""
    verdict = next(
        i
        for i, line in enumerate(lines)
        if line.startswith(("The coach's provider answers", "Not as the adapter expects"))
    )
    return lines[: verdict + 1]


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


WORDS = f"{len(COACH.split()):,}"

FIRST_OUTPUT = [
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


def second_output(model: str = "standin-model", events: tuple[int, int] = (4, 3)) -> list[str]:
    """What the second question prints for its usual answers, on a clock that does not move:
    `events` is the count of each call's events (the stand-in's usual answers yield four,
    two Alive, the call and the end, then three, two pieces and the end)."""
    return [
        f"Second question: the coach's instructions with no notes, {WORDS} words",
        f"Call 1: answered by {model}, stop reason tool_use",
        "  tokens: input 9000, output 700, read from cache 0, written to cache 8800",
        "  text pieces: 0; tool call arrived: yes; its name matched: yes",
        f"  events: {events[0]}; first event after 0.0 s; longest silence 0.0 s; wall time 0.0 s",
        "  thinking blocks: 1",
        f"Call 2: answered by {model}, stop reason end",
        "  tokens: input 60, output 40, read from cache 8800, written to cache 90",
        "  text pieces: 2; tool call arrived: no",
        "  read anything from the cache: yes",
        f"  events: {events[1]}; first event after 0.0 s; longest silence 0.0 s; wall time 0.0 s",
        "An answer with thinking was accepted when sent back.",
        "Final text holds the puzzle's answer: yes",
        "Final text holds the fact from the tool: yes",
        "The second question held as the adapter expects.",
    ]


HAPPY_OUTPUT = FIRST_OUTPUT + second_output()
NOT_ASKED = "The second question was not asked, since the first did not hold."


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
    # The made-up tool first, then every real tool's definition as the coach sends them.
    assert first.tools == (FIXED_TOOL, *TOOLS.specs)
    assert len(first.tools) == 1 + len(TOOLS)


def test_the_second_call_sends_the_answer_back_as_it_came_and_the_fixed_result() -> None:
    provider, build = standin(asks_the_tool(CALL), says("The number is 42."))

    run(build)

    # Two calls for each question.
    assert len(provider.calls) == 4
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
        NOT_ASKED,
    ]
    assert status == 1


def test_another_tool_is_answered_with_an_error_and_runs_nothing() -> None:
    other = ToolCall(id="toolu_made_up_2", name="get_week", arguments={"day": "2027-02-03"})
    provider, build = standin(asks_the_tool(other), says("The number is 42."))

    status, lines = run(build)

    assert lines[3] == "  text pieces: 0; tool call arrived: yes; its name matched: no"
    assert lines[-2:] == [
        "Not as the adapter expects: the first answer asked for another tool.",
        NOT_ASKED,
    ]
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

    assert lines[-4] == "Final text holds 42: no"
    assert lines[-2:] == ["Not as the adapter expects: the final text does not hold 42.", NOT_ASKED]
    assert status == 1


@pytest.mark.parametrize("text", ["42", "The number is 42.", "It returns 42, as asked.", "(42)"])
def test_42_alone_is_found(text: str) -> None:
    _, build = standin(asks_the_tool(CALL), says(text))

    status, lines = run(build)

    assert first_of(lines)[-3] == "Final text holds 42: yes"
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
    assert lines[-2:] == [
        "Not as the adapter expects: the second answer did not end with text.",
        NOT_ASKED,
    ]
    assert status == 1


def test_no_cache_read_on_the_second_call_is_information_not_a_failure() -> None:
    cold = Usage(input_tokens=1450, output_tokens=25, cache_read_tokens=0, cache_write_tokens=0)
    _, build = standin(
        asks_the_tool(CALL), [TextPiece("The number is 42."), end("end", usage=cold)]
    )

    status, lines = run(build)

    assert lines[7] == "  read anything from the cache: no"
    assert first_of(lines)[-1] == "The coach's provider answers as the adapter expects."
    assert status == 0


@pytest.mark.parametrize(("stop", "pieces"), [("max_tokens", "The number"), ("refused", "No.")])
def test_a_second_answer_cut_or_refused_fails(stop: ProviderStop, pieces: str) -> None:
    _, build = standin(asks_the_tool(CALL), [TextPiece(pieces), end(stop, usage=SECOND_USAGE)])

    status, lines = run(build)

    assert lines[4] == f"Call 2: answered by standin-model, stop reason {stop}"
    assert "the second answer did not end with text" in lines[-2]
    assert lines[-1] == NOT_ASKED
    assert status == 1


def test_the_wall_time_is_rounded_to_whole_seconds() -> None:
    _, build = standin(asks_the_tool(CALL), says("42"))

    assert first_of(run(build, elapsed=12.4)[1])[-2] == "Wall time: 12 s"


def test_a_model_name_that_is_not_plain_is_not_printed() -> None:
    _, build = standin([ToolCallReady(CALL), end("tool_use", model="odd\x1b[31m name")], says("42"))

    status, lines = run(build, settings_of(coach_model="also odd\nname"))

    assert lines[0] == "Provider: standin, configured model a name that is not plain"
    assert lines[1] == "Call 1: answered by a name that is not plain, stop reason tool_use"
    assert "\x1b" not in "\n".join(lines)
    assert status == 0


# --- the second question, on the stand-in ---------------------------------------------------------


RECORD = "<!-- Reviewed and accepted by the athlete on 2026-12-08. -->"
NOTES_BODY = "## Made up\n\nA made-up note about the made-up method. [file]"


def installed_in(tmp_path: Path, *files: tuple[str, str, bool]) -> Mapping[str, LoadedMethodology]:
    """Made-up methodology files, each (id, name, whether it has notes), loaded as the
    application loads them."""
    for methodology_id, name, has_notes in files:
        write(
            tmp_path, {**document(), "id": methodology_id, "name": name}, f"{methodology_id}.yaml"
        )
        if has_notes:
            (tmp_path / f"{methodology_id}.coach.md").write_text(
                f"{RECORD}\n\n{NOTES_BODY.replace('made-up method', name)}\n"
            )
    return load_installed(tmp_path)


def test_the_second_question_is_asked_after_a_first_that_held() -> None:
    provider, build = standin(asks_the_tool(CALL), says("The number is 42."))

    status, lines = run(build)

    assert len(provider.calls) == 4
    assert lines[len(FIRST_OUTPUT) :] == second_output()
    assert status == 0


def test_the_second_question_is_not_asked_after_a_first_that_failed() -> None:
    provider, build = standin(asks_the_tool(CALL), says("The number is 41."))

    status, lines = run(build)

    assert len(provider.calls) == 2
    assert lines[-1] == NOT_ASKED
    assert not any(line.startswith("Second question") for line in lines)
    assert status == 1


def test_the_second_question_sends_the_coach_s_instructions_its_tool_and_the_ceiling() -> None:
    provider, build = standin(asks_the_tool(CALL), says("42"))

    run(build, settings_of(coach_max_output_tokens=12000))

    third, fourth = provider.calls[2:]
    assert third.instructions == fourth.instructions == instructions(notes=None) == COACH
    assert third.tools == fourth.tools == (WEEK_TOOL, *TOOLS.specs)
    assert third.max_output_tokens == fourth.max_output_tokens == 12000
    question = Message(role="user", parts=(Text(SECOND_QUESTION),))
    assert third.messages == (question,)
    assert fourth.messages == (
        question,
        Message(
            role="assistant",
            parts=(WEEK_CALL,),
            stop_reason="tool_use",
            native=THIRD_NATIVE,
            model="standin-model",
        ),
        Message(
            role="tool",
            parts=(ToolResult(call_id=WEEK_CALL.id, content=MADE_UP_WEEK, is_error=False),),
        ),
    )


def test_the_second_question_sends_the_notes_of_the_first_installed_file_that_has_them(
    tmp_path: Path,
) -> None:
    # The loader orders by name: Alpha (no notes), then Beta and Gamma (both with notes).
    installed = installed_in(
        tmp_path,
        ("made_up_c", "Gamma made-up method", True),
        ("made_up_a", "Alpha made-up method", False),
        ("made_up_b", "Beta made-up method", True),
    )
    beta = installed["made_up_b"].notes
    assert beta is not None
    expected = instructions(notes=beta.text)
    provider, build = standin(asks_the_tool(CALL), says("42"))

    status, lines = run(build, installed=installed)

    assert second_instructions(installed) == (expected, "made_up_b")
    assert provider.calls[2].instructions == provider.calls[3].instructions == expected
    assert f"{NOTES_HEADING}\n\n## Made up\n\nA made-up note about the Beta" in expected
    assert lines[len(FIRST_OUTPUT)] == (
        "Second question: the coach's instructions with the coach notes of made_up_b, "
        f"{len(expected.split()):,} words"
    )
    assert status == 0


def test_installed_files_with_no_notes_give_the_instructions_alone(tmp_path: Path) -> None:
    installed = installed_in(tmp_path, ("made_up_a", "Alpha made-up method", False))
    provider, build = standin(asks_the_tool(CALL), says("42"))

    _, lines = run(build, installed=installed)

    assert second_instructions(installed) == (COACH, None)
    assert provider.calls[2].instructions == COACH
    assert lines[len(FIRST_OUTPUT)] == (
        f"Second question: the coach's instructions with no notes, {WORDS} words"
    )


def test_the_timings_come_from_the_clock_and_show_a_long_silence() -> None:
    clock = Clock(100.0, 107.6)
    provider = Timed(
        (asks_the_tool(CALL), says("42"), *SECOND),
        clock=clock,
        # The third answer: Alive, Alive, the call, the end; the fourth: two pieces, the end.
        delays={3: [3.2, 41.0, 0.5, 0.3], 4: [1.5, 0.4, 0.1]},
    )

    status, lines = run(lambda _settings: provider, clock=clock)

    second = lines[len(FIRST_OUTPUT) :]
    # The first call: 3.2 s to the first event, then 41.0, 0.5 and 0.3 s, so 45.0 s in all.
    assert second[4] == (
        "  events: 4; first event after 3.2 s; longest silence 41.0 s; wall time 45.0 s"
    )
    # The second: 1.5 s, then 0.4 and 0.1 s, so 2.0 s in all.
    assert second[10] == (
        "  events: 3; first event after 1.5 s; longest silence 0.4 s; wall time 2.0 s"
    )
    # The first question's wall time is the clock's first two readings, as before.
    assert first_of(lines)[-2] == "Wall time: 8 s"
    assert status == 0


def test_an_answer_with_thinking_accepted_when_sent_back_is_said() -> None:
    _, build = standin(asks_the_tool(CALL), says("42"))

    _, lines = run(build)

    assert "  thinking blocks: 1" in lines
    assert "An answer with thinking was accepted when sent back." in lines


def test_no_thinking_is_said_and_fails_nothing() -> None:
    provider = Thinks(
        (
            asks_the_tool(CALL),
            says("42"),
            thinks_and_asks(WEEK_CALL, native=NO_THINKING_NATIVE),
            answers(*RIGHT_ANSWER),
        )
    )

    status, lines = run(lambda _settings: provider)

    second = lines[len(FIRST_OUTPUT) :]
    assert second[5] == "  thinking blocks: 0"
    assert second[-4:] == [
        "This run did not show that an answer with thinking is accepted when sent back.",
        "Final text holds the puzzle's answer: yes",
        "Final text holds the fact from the tool: yes",
        "The second question held as the adapter expects.",
    ]
    assert status == 0


def test_a_provider_that_cannot_count_thinking_is_not_known() -> None:
    provider = Timed((asks_the_tool(CALL), says("42"), *SECOND))

    status, lines = run(lambda _settings: provider)

    second = lines[len(FIRST_OUTPUT) :]
    assert second[5] == "  thinking blocks: not known"
    assert second[11] == (
        "This run did not show that an answer with thinking is accepted when sent back."
    )
    assert status == 0


def test_thinking_whose_answer_was_refused_when_sent_back_is_not_shown() -> None:
    provider = Thinks(
        (asks_the_tool(CALL), says("42"), thinks_and_asks(WEEK_CALL), ProviderError())
    )

    status, lines = run(lambda _settings: provider)

    assert lines[len(FIRST_OUTPUT) :][5:] == [
        "  thinking blocks: 1",
        "Call 2: failed, ProviderError: The model provider could not be reached.",
        "This run did not show that an answer with thinking is accepted when sent back.",
        "Final text holds the puzzle's answer: no",
        "Final text holds the fact from the tool: no",
        "Not as the adapter expects in the second question: the provider failed.",
    ]
    assert status == 1


def test_a_real_tool_called_is_answered_with_the_error_runs_nothing_and_fails_nothing(
    monkeypatch: pytest.MonkeyPatch, no_database: list[str]
) -> None:
    def refuse(*_args: object) -> None:
        pytest.fail("the check looked up a real tool")

    monkeypatch.setattr(type(TOOLS), "__getitem__", refuse)
    real = ToolCall(id="toolu_made_up_4", name="get_week", arguments={"day": "2027-02-03"})
    provider = Thinks(
        (asks_the_tool(CALL), says("42"), thinks_and_asks(real), answers(*RIGHT_ANSWER))
    )

    status, lines = run(lambda _settings: provider)

    assert lines[len(FIRST_OUTPUT) :][3] == (
        "  text pieces: 0; tool call arrived: yes; its name matched: no"
    )
    assert provider.calls[3].messages[2].tool_results == (
        ToolResult(
            call_id=real.id,
            content=json.dumps({"error": "This check runs only get_made_up_week"}),
            is_error=True,
        ),
    )
    assert lines[-1] == "The second question held as the adapter expects."
    assert status == 0


def test_nothing_of_the_model_s_text_is_printed() -> None:
    provider = Thinks(
        (
            asks_the_tool(CALL),
            says("42"),
            [
                TextPiece(f"{MADE_UP_REPLY} before the call."),
                ToolCallReady(WEEK_CALL),
                end("tool_use", usage=THIRD_USAGE, native=THIRD_NATIVE),
            ],
            answers(f"{MADE_UP_REPLY} ", *RIGHT_ANSWER),
        )
    )

    status, lines = run(lambda _settings: provider)

    printed = "\n".join(lines)
    for secret in (MADE_UP_REPLY, "Cedar", "35 minutes", "made-up-signature", "Wednesday"):
        assert secret not in printed
    assert status == 0


@pytest.mark.parametrize(
    ("pieces", "answer", "fact"),
    [
        (("Ash rode on Saturday. ", "The run lasts 35 minutes."), "no", "yes"),
        (("Cedar. ", "It lasts 50."), "yes", "no"),
    ],
)
def test_a_wrong_answer_is_said_and_fails_nothing(
    pieces: tuple[str, str], answer: str, fact: str
) -> None:
    provider = Thinks(
        (asks_the_tool(CALL), says("42"), thinks_and_asks(WEEK_CALL), answers(*pieces))
    )

    status, lines = run(lambda _settings: provider)

    assert lines[-3:-1] == [
        f"Final text holds the puzzle's answer: {answer}",
        f"Final text holds the fact from the tool: {fact}",
    ]
    assert lines[-1] == "The second question held as the adapter expects."
    assert status == 0


def test_a_second_question_answered_with_no_tool_fails_after_one_call() -> None:
    provider = Thinks(
        (
            asks_the_tool(CALL),
            says("42"),
            [TextPiece("Cedar."), end("end", usage=THIRD_USAGE, native=NO_THINKING_NATIVE)],
        )
    )

    status, lines = run(lambda _settings: provider)

    assert len(provider.calls) == 3
    assert lines[len(FIRST_OUTPUT) :][1:] == [
        "Call 1: answered by standin-model, stop reason end",
        "  tokens: input 9000, output 700, read from cache 0, written to cache 8800",
        "  text pieces: 1; tool call arrived: no",
        "  events: 2; first event after 0.0 s; longest silence 0.0 s; wall time 0.0 s",
        "  thinking blocks: 0",
        "This run did not show that an answer with thinking is accepted when sent back.",
        "Final text holds the puzzle's answer: yes",
        "Final text holds the fact from the tool: no",
        "Not as the adapter expects in the second question: the first answer asked for no tool.",
    ]
    assert status == 1


@pytest.mark.parametrize("stop", ["max_tokens", "refused"])
def test_a_second_question_whose_last_answer_has_no_text_end_fails(stop: ProviderStop) -> None:
    provider = Thinks(
        (
            asks_the_tool(CALL),
            says("42"),
            thinks_and_asks(WEEK_CALL),
            [TextPiece("Cedar rode"), end(stop, usage=FOURTH_USAGE)],
        )
    )

    status, lines = run(lambda _settings: provider)

    assert lines[-1] == (
        "Not as the adapter expects in the second question: "
        "the second answer did not end with text."
    )
    assert status == 1


@pytest.mark.parametrize(
    ("error", "said"),
    [(ProviderOverloaded(), "ProviderOverloaded: The model provider is overloaded.")],
)
def test_a_provider_error_on_the_second_question_s_first_call(
    error: ProviderFailure, said: str
) -> None:
    provider = Thinks((asks_the_tool(CALL), says("42"), error))

    status, lines = run(lambda _settings: provider)

    assert lines[len(FIRST_OUTPUT) :][1:] == [
        f"Call 1: failed, {said}",
        "This run did not show that an answer with thinking is accepted when sent back.",
        "Final text holds the puzzle's answer: no",
        "Final text holds the fact from the tool: no",
        "Not as the adapter expects in the second question: the provider failed.",
    ]
    assert status == 1


def test_the_made_up_week_and_the_puzzle() -> None:
    assert WEEK_TOOL.name == "get_made_up_week"
    assert WEEK_TOOL.schema == FIXED_TOOL.schema
    assert "get_made_up_week" not in TOOLS
    week = json.loads(MADE_UP_WEEK)
    assert [one["minutes"] for one in week["sessions"] if one["sport"] == "run"] == [35]
    assert "Invented" in week["note"]
    for said in ("check of a connection", "invented", "get_made_up_week", "Saturday"):
        assert said in SECOND_QUESTION


@pytest.mark.parametrize(
    ("text", "holds"),
    [
        ("Cedar rode on Saturday.", True),
        ("It was Cedar.", True),
        ("Cedar, not Ash.", False),
        ("Fern and Cedar.", False),
        ("Cedars rode.", False),
        ("Birch rode on Saturday.", False),
        ("", False),
    ],
)
def test_the_puzzle_s_answer_names_cedar_and_no_other_rider(text: str, holds: bool) -> None:
    assert holds_the_answer(text) is holds


@pytest.mark.parametrize(
    ("text", "holds"),
    [
        ("The run lasts 35 minutes.", True),
        ("35", True),
        ("(35)", True),
        ("It lasts 350 minutes.", False),
        ("It lasts 3.5 hours.", False),
        ("It lasts 35.5 minutes.", False),
        ("It lasts 135.", False),
    ],
)
def test_the_fact_is_35_as_a_number_of_its_own(text: str, holds: bool) -> None:
    assert holds_the_fact(text) is holds


# --- the third question's made-up answers ------------------------------------------------------


def test_the_made_up_options_validate_against_the_tool_s_own_result_model() -> None:
    options = BriefOptionsResult.model_validate_json(OPTIONS_RESULT)

    assert options == MADE_UP_OPTIONS
    assert options.week_start == date(2027, 3, 1)
    assert options.week_start.weekday() == 0
    assert options.week_end == date(2027, 3, 7)
    # One sport, three planned days, one key template with levels, one long session.
    assert options.sports == ["bike"]
    assert [one.day for one in options.days] == ["tue", "thu", "sat"]
    assert [one.date for one in options.days] == [
        date(2027, 3, 2),
        date(2027, 3, 4),
        date(2027, 3, 6),
    ]
    assert [(one.id, one.levels) for one in options.keys.templates] == [("made_up_threshold", 4)]
    assert options.load.methodology <= (options.load.most or 0)
    assert [one.sport for one in options.long] == ["bike"]
    assert options.refused is None


def test_the_made_up_draft_validates_against_the_tool_s_own_result_model_and_built_a_week() -> None:
    draft = ProposeResult.model_validate_json(DRAFT_RESULT)

    assert draft == MADE_UP_DRAFT
    assert draft.refused is None
    assert draft.week is not None
    assert (draft.week_start, draft.week_end) == (
        MADE_UP_OPTIONS.week_start,
        MADE_UP_OPTIONS.week_end,
    )
    # The brief sets the load and the key session, inside what the options allow.
    assert draft.brief.load == draft.week.target_load == 320.0
    assert (MADE_UP_OPTIONS.load.most or 0) >= 320.0
    assert [(one.template, one.level) for one in draft.brief.keys or []] == [
        ("made_up_threshold", 2)
    ]
    # Its sessions add up to the week: 100 + 60 + 160 = 320 and 4,500 + 3,600 + 9,000 = 17,100.
    assert draft.week.load == 320.0
    assert draft.week.planned_seconds == 17100
    assert [one.load for one in draft.week.sessions] == [100.0, 60.0, 160.0]
    assert [one.length_seconds for one in draft.week.sessions] == [4500, 3600, 9000]
    assert [one.day for one in draft.week.sessions] == [one.date for one in MADE_UP_OPTIONS.days]
    # The reason given back is the check's own and holds no number.
    assert not holds_a_number(draft.brief.why)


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
        NOT_ASKED,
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
        NOT_ASKED,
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


def third_answer() -> httpx2.Response:
    """The second question's first answer: it thinks, then calls the made-up tool."""
    return with_header(
        streamed(
            body(
                message_start(input_tokens=9000, cache_read=0, cache_write=8800),
                thinking_block(0, "made-up-signature-of-the-second"),
                tool_use_block(1, "toolu_made_up_3", "get_made_up_week", "{}"),
                message_delta("tool_use", output_tokens=700),
                message_stop(),
            )
        )
    )


def fourth_answer(*pieces: str) -> httpx2.Response:
    return with_header(
        streamed(
            body(
                message_start(input_tokens=60, cache_read=8800, cache_write=90),
                text_block(0, *pieces),
                message_delta("end_turn", output_tokens=40),
                message_stop(),
            )
        )
    )


def four_answers(*last: str) -> StandInServer:
    """Both questions answered as expected, the last answer in the pieces `last`."""
    return StandInServer(
        first_answer(),
        second_answer("The number ", "is 42."),
        third_answer(),
        fourth_answer(*(last or RIGHT_ANSWER)),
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
    # The third answer yields an Alive for the message's start, for each of the thinking
    # block's start, delta and stop, for each of the tool block's start, one delta and
    # stop, and for the message's delta: eight; then the call and the end, so ten. The
    # fourth yields an Alive for the start, the text block's start and stop and the
    # message's delta, a piece for each of the two deltas, and the end: seven.
    *second_output("claude-opus-5-5", events=(10, 7)),
]


def test_the_real_adapter_on_a_stand_in_transport() -> None:
    server = four_answers(RIGHT_ANSWER[0], MADE_UP_REPLY + " " + RIGHT_ANSWER[1])

    status, lines = run(on_transport(server))

    assert lines == ADAPTER_OUTPUT
    assert status == 0


def test_the_requests_the_real_adapter_sends() -> None:
    server = four_answers()

    run(on_transport(server))

    assert len(server.requests) == 4
    for request in server.requests:
        # The configured key reaches the request, in whichever header the library sends it.
        assert any(MADE_UP_KEY in value for value in request.headers.values())
        assert set(request.headers["anthropic-beta"].split(",")) == {
            "thinking-binding-controls-2026-08-01",
            "server-side-fallback-2026-07-01",
        }
    first, second, third, fourth = (json.loads(request.content) for request in server.requests)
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
    # The second question: the coach's own instructions and the application's ceiling.
    assert third["max_tokens"] == fourth["max_tokens"] == 16000
    assert third["system"] == [
        {
            "type": "text",
            "text": instructions(notes=None),
            "cache_control": {"type": "ephemeral"},
        }
    ]
    assert [tool["name"] for tool in third["tools"]] == ["get_made_up_week", *TOOLS]
    assert third["thinking"] == first["thinking"]
    assert third["output_config"] == {"effort": "medium"}
    assert third["messages"] == [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": SECOND_QUESTION, "cache_control": {"type": "ephemeral"}}
            ],
        }
    ]
    # Its first answer goes back with its thinking block, then the made-up week.
    _, thought, week = fourth["messages"]
    assert [block["type"] for block in thought["content"]] == ["thinking", "tool_use"]
    assert thought["content"][0]["signature"] == "made-up-signature-of-the-second"
    assert week["content"][0]["content"] == MADE_UP_WEEK
    assert week["content"][0]["is_error"] is False
    assert fourth["system"] == third["system"]


def test_without_fallbacks_the_request_has_neither_the_fallback_nor_its_beta() -> None:
    server = four_answers()

    run(on_transport(server), settings_of(coach_fallbacks=False))

    first = json.loads(server.requests[0].content)
    assert "fallbacks" not in first
    assert server.requests[0].headers["anthropic-beta"] == "thinking-binding-controls-2026-08-01"


# --- main: the settings, the logger, and nothing printed that must not be ---------------------


@pytest.fixture
def main_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Callable[[Callable[[Settings], ChatProvider]], int]:
    """`main` with its settings and its factory replaced, nothing else."""

    def call(build: Callable[[Settings], ChatProvider]) -> int:
        monkeypatch.setattr(check, "get_settings", settings_of)
        monkeypatch.setattr(check, "configured_provider", build)
        monkeypatch.setattr(check, "monotonic", Clock(100.0, 107.6))
        # A made-up file with no notes, so what main prints does not change when notes ship.
        write(tmp_path, document())
        monkeypatch.setattr(check, "INSTALLED_DIR", tmp_path)
        return check.main()

    return call


def test_the_real_path_is_refused_in_every_test() -> None:
    with pytest.raises(pytest.fail.Exception):
        check.main()


def test_main_prints_nothing_of_the_key_the_reply_or_a_header(
    main_on: Callable[[Callable[[Settings], ChatProvider]], int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    server = four_answers(RIGHT_ANSWER[0], MADE_UP_REPLY + " " + RIGHT_ANSWER[1])

    status = main_on(on_transport(server))

    out, err = capsys.readouterr()
    assert out.splitlines() == ADAPTER_OUTPUT
    assert err == ""
    assert status == 0
    for secret in (MADE_UP_KEY, MADE_UP_REPLY, MADE_UP_HEADER, "made-up-signature", "Cedar"):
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
        NOT_ASKED,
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
    assert main_on(on_transport(four_answers())) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "The second question held as the adapter expects."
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
