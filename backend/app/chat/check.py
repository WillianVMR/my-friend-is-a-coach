"""Check the coach's model provider with one real turn (step C1 of the coach).

    docker compose exec backend python -m app.chat.check

Needs COACH_PROVIDER and its key. It builds the provider from the settings, as
the application does, and asks it one fixed question with one made-up tool,
`get_fixed_number`, which reads nothing and always gives `{"number": 42}`.
The definitions of the coach's seven real tools are sent beside it, so the
provider is shown every schema the coach sends; the instructions say to call
only the made-up one. When the model calls a tool, the command answers it and
asks once more, sending the first answer back as the provider gave it, as the
loop does. So one run shows that the request is accepted, that the answer is
streamed, that a tool call arrives complete, and that an answer with its
thinking blocks is accepted when sent back. At most two calls, each held to
2,000 output tokens.

It opens no database connection and reads no stored data, asks nothing about
the athlete and sends nothing of the athlete. What it prints are counts, the
stop reasons, model names and yes or no: never the key, a header, a response
body, the model's text or an exception's message. A failure is printed as the
class of the contract's error and its fixed sentence; the adapter's own warning
line (the library error's class and its HTTP status) goes to standard error.

Exit status 0 when every expectation held, 1 when one did not, 2 when no
provider or key is set.
"""

import json
import logging
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from time import monotonic
from typing import TextIO

from app.chat.contract import (
    AnswerEnd,
    ChatProvider,
    Message,
    Part,
    ProviderAuthError,
    ProviderError,
    ProviderNotConfigured,
    ProviderOverloaded,
    ProviderRateLimited,
    Text,
    TextPiece,
    ToolCall,
    ToolCallReady,
    ToolResult,
    ToolSpec,
    closed_schema,
)
from app.chat.providers import configured_provider
from app.chat.sentences import FAILED, FailedKind
from app.chat.tools import TOOLS
from app.chat.tools.common import NoArguments
from app.settings import Settings, get_settings

INSTRUCTIONS = (
    "You are taking part in a check of a connection. Call only the tool get_fixed_number, "
    "never another tool, then say the number it returns in one short sentence, "
    "written in digits."
)
QUESTION = "Call get_fixed_number and tell me the number it returns, in one short sentence."
FIXED_TOOL = ToolSpec(
    name="get_fixed_number",
    description="Gives a fixed number. It reads nothing and takes no argument.",
    schema=closed_schema(NoArguments),
)
FIXED_RESULT = json.dumps({"number": 42})
# What any other tool the model calls is answered with: nothing is run.
OTHER_TOOL = json.dumps({"error": "This check runs only get_fixed_number"})
MAX_OUTPUT_TOKENS = 2000

CONNECTED = "The coach's provider answers as the adapter expects."
NOT_AS_EXPECTED = "Not as the adapter expects"

# 42 as a number of its own: not part of 142, 420, 42.5 or 4,200.
_FORTY_TWO = re.compile(r"(?<![\d.,])42(?![\d]|[.,]\d)")
# A model's name is printed only when it is made of these.
_PLAIN_NAME = re.compile(r"[A-Za-z0-9._:-]{1,100}")

_FAILED_KIND: tuple[tuple[type[Exception], FailedKind], ...] = (
    (ProviderNotConfigured, "not_configured"),
    (ProviderAuthError, "key_refused"),
    (ProviderRateLimited, "rate_limited"),
    (ProviderOverloaded, "overloaded"),
    (ProviderError, "provider_error"),
)


def _yes(fact: bool) -> str:
    return "yes" if fact else "no"


def _name(name: str) -> str:
    return name if _PLAIN_NAME.fullmatch(name) else "a name that is not plain"


def _failure(error: Exception) -> str:
    """The class of an error, and the fixed sentence of the contract's errors. Never its
    message: a library's message may quote what the provider said."""
    for kind, failed in _FAILED_KIND:
        if isinstance(error, kind):
            return f"{type(error).__name__}: {FAILED[failed]}."
    return type(error).__name__


@dataclass
class _Answer:
    """What one call gave: its parts as the loop gathers them, its pieces of text, its
    calls and its end."""

    parts: list[Part] = field(default_factory=list)
    pieces: int = 0
    calls: list[ToolCall] = field(default_factory=list)
    end: AnswerEnd | None = None

    @property
    def text(self) -> str:
        return "".join(part.text for part in self.parts if isinstance(part, Text))


def _ask(provider: ChatProvider, messages: tuple[Message, ...]) -> _Answer:
    tools = (FIXED_TOOL, *TOOLS.specs)
    answer = _Answer()
    stream = provider.answer(INSTRUCTIONS, tools, messages, MAX_OUTPUT_TOKENS)
    try:
        for event in stream:
            if isinstance(event, TextPiece):
                answer.pieces += 1
                if answer.parts and isinstance(answer.parts[-1], Text):
                    answer.parts[-1] = Text(answer.parts[-1].text + event.text)
                else:
                    answer.parts.append(Text(event.text))
            elif isinstance(event, ToolCallReady):
                answer.parts.append(event.call)
                answer.calls.append(event.call)
            elif isinstance(event, AnswerEnd):
                answer.end = event
                break
    finally:
        stream.close()
    if answer.end is None:
        # An answer that never said how it ended.
        raise ProviderError()
    return answer


def _report(number: int, answer: _Answer, out: TextIO) -> None:
    end = answer.end
    if end is None:
        raise ValueError("an answer is reported once it has ended")
    usage = end.usage
    print(f"Call {number}: answered by {_name(end.model)}, stop reason {end.stop_reason}", file=out)
    print(
        f"  tokens: input {usage.input_tokens}, output {usage.output_tokens}, "
        f"read from cache {usage.cache_read_tokens}, written to cache {usage.cache_write_tokens}",
        file=out,
    )
    called = f"  text pieces: {answer.pieces}; tool call arrived: {_yes(bool(answer.calls))}"
    if answer.calls:
        called += f"; its name matched: {_yes(_only_the_fixed_tool(answer.calls))}"
    print(called, file=out)
    if number == 2:
        print(f"  read anything from the cache: {_yes(usage.cache_read_tokens > 0)}", file=out)


def _only_the_fixed_tool(calls: list[ToolCall]) -> bool:
    return bool(calls) and all(call.name == FIXED_TOOL.name for call in calls)


def _answered(answer: _Answer) -> tuple[Message, Message]:
    """The first answer as the loop stores it, and the result of each of its calls."""
    end = answer.end
    if end is None:
        raise ValueError("an answer is sent back once it has ended")
    assistant = Message(
        role="assistant",
        parts=tuple(answer.parts),
        stop_reason="tool_use",
        native=end.native,
        model=end.model,
    )
    results = tuple(
        ToolResult(call_id=call.id, content=FIXED_RESULT, is_error=False)
        if call.name == FIXED_TOOL.name
        else ToolResult(call_id=call.id, content=OTHER_TOOL, is_error=True)
        for call in answer.calls
    )
    return assistant, Message(role="tool", parts=results)


def run_check(
    settings: Settings,
    build: Callable[[Settings], ChatProvider],
    *,
    out: TextIO,
    monotonic: Callable[[], float],
) -> int:
    """Build the provider with `build` from `settings`, make the one turn, print what it
    showed to `out`, and give the exit status."""
    try:
        provider = build(settings)
    except ProviderNotConfigured:
        print(f"{FAILED['not_configured']}.", file=out)
        return 2
    print(f"Provider: {provider.name}, configured model {_name(settings.coach_model)}", file=out)

    started = monotonic()
    failures: list[str] = []
    provider_failed = False
    final = ""
    question = Message(role="user", parts=(Text(QUESTION),))
    number = 1
    try:
        first = _ask(provider, (question,))
        _report(number, first, out)
        final = first.text
        asked_tool = first.end is not None and first.end.stop_reason == "tool_use"
        if not (asked_tool and first.calls):
            failures.append("the first answer asked for no tool")
        else:
            if not _only_the_fixed_tool(first.calls):
                failures.append("the first answer asked for another tool")
            number = 2
            second = _ask(provider, (question, *_answered(first)))
            _report(number, second, out)
            final = second.text
            if second.end is None or second.end.stop_reason != "end":
                failures.append("the second answer did not end with text")
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        provider_failed = True
        failures = ["the provider failed"]
        final = ""
    holds = bool(_FORTY_TWO.search(final))
    if not holds and not provider_failed:
        failures.append("the final text does not hold 42")
    print(f"Final text holds 42: {_yes(holds)}", file=out)
    print(f"Wall time: {round(monotonic() - started)} s", file=out)
    if failures:
        print(f"{NOT_AS_EXPECTED}: {'; '.join(failures)}.", file=out)
        return 1
    print(CONNECTED, file=out)
    return 0


def main() -> int:
    """The check on the settings from the environment and the provider they name, with
    the adapter's warnings let through to standard error."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    adapter = logging.getLogger("app.chat")
    adapter.addHandler(handler)
    try:
        return run_check(get_settings(), configured_provider, out=sys.stdout, monotonic=monotonic)
    finally:
        adapter.removeHandler(handler)


if __name__ == "__main__":
    raise SystemExit(main())
