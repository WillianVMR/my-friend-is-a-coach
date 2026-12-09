"""Check the coach's model provider with two real questions (steps C1 and C2 of the coach).

    docker compose exec backend python -m app.chat.check

Needs COACH_PROVIDER and its key. It builds the provider from the settings, as
the application does, and asks it two made-up questions, one after the other.

The first question has short instructions of its own and one made-up tool,
`get_fixed_number`, which reads nothing and always gives `{"number": 42}`.
The definitions of every real tool of the coach are sent beside it, so the
provider is shown every schema the coach sends; the instructions say to call
only the made-up one. When the model calls a tool, the command answers it and
asks once more, sending the first answer back as the provider gave it, as the
loop does. So it shows that the request is accepted, that the answer is
streamed and that a tool call arrives complete. At most two calls, each held to
2,000 output tokens. Its answer may hold no thinking at all.

The second question is asked only when the first held. It is sent the coach's
real instructions, with the coach notes of the first installed methodology that
has notes (none is a case of its own: the instructions alone), and one made-up
tool of its own, `get_made_up_week`, which reads nothing and always gives the
same invented week, beside the real tools' definitions. The question says it is
a check with invented data, sets a small puzzle about invented riders that
takes some reasoning, and asks for the made-up tool and a two-sentence answer:
the puzzle's answer and a fact of the tool's result. The puzzle is there to make
the model think before it calls the tool. At most two calls, each held to the
application's own ceiling of output tokens, with the effort, the fallback and
the thinking the settings give, as in a turn. Besides what the first question
prints, it prints for each call when its first event came, its longest silence
between two events, its wall time and its count of events; how many thinking
blocks the first answer carried, when the provider can tell; whether an answer
with thinking was accepted when sent back, or that this run did not show it;
and whether the final text holds the puzzle's answer and the fact. It holds when
both calls were accepted, a tool call arrived and the last answer ended with
text. A wrong answer, a real tool called or no thinking are printed and fail
nothing: they are observations.

A real tool the model calls is answered with a fixed error and nothing is run.
The command opens no database connection and reads no stored data, asks nothing
about the athlete and sends nothing of the athlete: the instructions and the
notes are public text of the repository. What it prints are counts, timings,
the stop reasons, model names, a methodology's id and yes or no: never the key,
a header, a response body, the model's text or an exception's message. A
failure is printed as the class of the contract's error and its fixed sentence;
the adapter's own warning line (the library error's class and its HTTP status)
goes to standard error.

Exit status 0 when both questions held, 1 when either did not, 2 when no
provider or key is set.
"""

import json
import logging
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from time import monotonic
from typing import TextIO

from app.chat.contract import (
    AnswerEnd,
    ChatProvider,
    CountsThinking,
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
from app.chat.notes import check_notes
from app.chat.prompts import instructions
from app.chat.providers import configured_provider
from app.chat.sentences import FAILED, FailedKind
from app.chat.tools import TOOLS
from app.chat.tools.brief_options import (
    BriefOptionsResult,
    OptionsDay,
    OptionsKey,
    OptionsKeys,
    OptionsLoad,
    OptionsLong,
    OptionsPercent,
    OptionsShare,
    OptionsSplit,
    OptionsSportMost,
    OptionsTemplate,
)
from app.chat.tools.common import NoArguments
from app.chat.tools.propose_brief import (
    DraftBrief,
    DraftKey,
    DraftSession,
    DraftSportSum,
    DraftWeek,
    ProposeResult,
)
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_installed
from app.planner.week import LIMITED_BY
from app.settings import Settings, get_settings

# --- the first question --------------------------------------------------------------------------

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

# --- the second question -------------------------------------------------------------------------

WEEK_TOOL = ToolSpec(
    name="get_made_up_week",
    description=(
        "Gives a made-up week of training, invented for a check of a connection. "
        "It reads nothing and takes no argument."
    ),
    schema=closed_schema(NoArguments),
)
MADE_UP_WEEK = json.dumps(
    {
        "note": "Invented for a check of a connection. No real athlete.",
        "sessions": [
            {"day": "Wednesday", "sport": "ride", "minutes": 50},
            {"day": "Friday", "sport": "run", "minutes": 35},
            {"day": "Sunday", "sport": "ride", "minutes": 120},
        ],
    }
)
# What any other tool the model calls is answered with: nothing is run.
OTHER_THAN_THE_WEEK = json.dumps({"error": "This check runs only get_made_up_week"})
SECOND_QUESTION = (
    "This is a check of a connection, with invented data only: nothing about a real athlete "
    "is involved, and no tool other than get_made_up_week is to be called. "
    "First a small puzzle. Four invented riders, Ash, Birch, Cedar and Fern, each rode once "
    "in an invented week, on Monday, Tuesday, Thursday and Saturday, one rider a day. "
    "Fern rode on an earlier day than Cedar. Ash rode neither on the first of these days "
    "nor on the last. Birch rode on the next of these days after Ash's. Cedar did not ride "
    "on Tuesday. Who rode on Saturday? "
    "Then call get_made_up_week. Answer in two short sentences: the first names only the "
    "rider who rode on Saturday, and the second says how many minutes the run of the "
    "made-up week lasts, written in digits."
)
# The puzzle's one answer, worked out by hand. Ash rode on Tuesday or Thursday, so Birch
# on Thursday or Saturday. With Ash on Thursday and Birch on Saturday, Cedar and Fern
# share Monday and Tuesday, Fern first, which puts Cedar on Tuesday: refused. So Ash rode
# on Tuesday and Birch on Thursday, Fern took the earlier of Monday and Saturday, and
# Cedar rode on Saturday.
PUZZLE_ANSWER = "Cedar"
# The answer names only the rider asked for.
OTHER_RIDERS = ("Ash", "Birch", "Fern")
# The run's minutes in the made-up week.
FACT = "35"

NOT_ASKED = "The second question was not asked, since the first did not hold."
THINKING_ACCEPTED = "An answer with thinking was accepted when sent back."
THINKING_NOT_SHOWN = (
    "This run did not show that an answer with thinking is accepted when sent back."
)
SECOND_HELD = "The second question held as the adapter expects."

# --- the third question --------------------------------------------------------------------------

# The week of the made-up answers, Monday to Sunday: invented, as is everything in them.
_MONDAY = date(2027, 3, 1)


def _on(days: int) -> date:
    return _MONDAY + timedelta(days=days)


# What `get_brief_options` is answered with: a week of one sport on three planned days,
# built from the tool's own result model.
MADE_UP_OPTIONS = BriefOptionsResult(
    week_start=_MONDAY,
    week_end=_on(6),
    phase="build",
    kind="build",
    planned_days=3,
    sports=["bike"],
    refused=None,
    load=OptionsLoad(methodology=300.0, set_by="progression", most=345.0),
    split=OptionsSplit(
        step_percent=5,
        least_percent=10,
        methodology=[OptionsShare(sport="bike", share=1.0)],
        suggested=[OptionsPercent(sport="bike", percent=100)],
    ),
    bricks=[],
    days=[
        OptionsDay(day="tue", date=_on(1), sports=["bike"]),
        OptionsDay(day="thu", date=_on(3), sports=["bike"]),
        OptionsDay(day="sat", date=_on(5), sports=["bike"]),
    ],
    keys=OptionsKeys(
        least=1,
        most=1,
        per_sport=[OptionsSportMost(sport="bike", most=1)],
        templates=[
            OptionsTemplate(
                id="made_up_threshold",
                name="Made-up threshold intervals",
                sport="bike",
                levels=4,
                level=1,
            )
        ],
        methodology=[OptionsKey(template="made_up_threshold", level=1)],
    ),
    long=[
        OptionsLong(
            sport="bike",
            least_seconds=5400,
            most_seconds=10800,
            lengths_seconds=[5400, 7200, 9000, 10800],
            methodology_seconds=9000,
        )
    ],
)
OPTIONS_RESULT = MADE_UP_OPTIONS.model_dump_json()

# What a valid `propose_brief` call is answered with, whatever it asked: a week built from a
# brief that sets the load and the key session, built from the tool's own result model. Its
# sessions add up to its load and its length.
MADE_UP_DRAFT = ProposeResult(
    week_start=_MONDAY,
    week_end=_on(6),
    brief=DraftBrief(
        why="Invented for a check of a connection: a little more load and a harder key session.",
        load=320.0,
        split=None,
        bricks=None,
        days=None,
        keys=[DraftKey(template="made_up_threshold", name="Made-up threshold intervals", level=2)],
        long=None,
    ),
    refused=None,
    in_the_way=None,
    replaces=False,
    edited=False,
    same_as_planned=False,
    week=DraftWeek(
        target_load=320.0,
        set_by="brief",
        load=320.0,
        planned_seconds=17100,
        by_sport=[DraftSportSum(sport="bike", planned_seconds=17100, load=320.0, share=1.0)],
        limited_by=LIMITED_BY["target"],
        left_out=[],
        sessions=[
            DraftSession(
                day=_on(1),
                start="18:00",
                length_seconds=4500,
                title="Made-up threshold intervals",
                sport="bike",
                environment="trainer",
                key=True,
                level=2,
                load=100.0,
                reason="The key session of the made-up week.",
                brick_kind=None,
                brick_leg=None,
                brick_legs=None,
            ),
            DraftSession(
                day=_on(3),
                start="18:00",
                length_seconds=3600,
                title="Made-up easy ride",
                sport="bike",
                environment="trainer",
                key=False,
                level=None,
                load=60.0,
                reason="Easy riding between the harder days of the made-up week.",
                brick_kind=None,
                brick_leg=None,
                brick_legs=None,
            ),
            DraftSession(
                day=_on(5),
                start="09:00",
                length_seconds=9000,
                title="Made-up long ride",
                sport="bike",
                environment="outdoor",
                key=False,
                level=None,
                load=160.0,
                reason="The long ride of the made-up week.",
                brick_kind=None,
                brick_leg=None,
                brick_legs=None,
            ),
        ],
    ),
)
DRAFT_RESULT = MADE_UP_DRAFT.model_dump_json()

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


def _alone(number: str) -> re.Pattern[str]:
    """A number of its own: for 42, not part of 142, 420, 42.5 or 4,200."""
    return re.compile(rf"(?<![\d.,]){number}(?![\d]|[.,]\d)")


def _word(word: str) -> re.Pattern[str]:
    return re.compile(rf"\b{word}\b")


_FORTY_TWO = _alone("42")
_THE_FACT = _alone(FACT)
_THE_ANSWER = _word(PUZZLE_ANSWER)
_THE_OTHERS = tuple(_word(rider) for rider in OTHER_RIDERS)


def holds_the_answer(text: str) -> bool:
    """Whether a text names the puzzle's rider and none of the other three."""
    return bool(_THE_ANSWER.search(text)) and not any(other.search(text) for other in _THE_OTHERS)


def holds_the_fact(text: str) -> bool:
    """Whether a text holds the run's minutes of the made-up week, as a number of its own."""
    return bool(_THE_FACT.search(text))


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
    calls and its end; with a clock, its count of events and its timings, in seconds."""

    parts: list[Part] = field(default_factory=list)
    pieces: int = 0
    calls: list[ToolCall] = field(default_factory=list)
    end: AnswerEnd | None = None
    events: int = 0
    # From the request to the first event.
    first_event: float = 0.0
    # The longest time between two events.
    longest_silence: float = 0.0
    # From the request to the end.
    wall: float = 0.0

    @property
    def text(self) -> str:
        return "".join(part.text for part in self.parts if isinstance(part, Text))

    @property
    def ended(self) -> AnswerEnd:
        if self.end is None:
            raise ValueError("an answer is read once it has ended")
        return self.end


@dataclass(frozen=True)
class _Asked:
    """What each call of a question is sent besides its messages, and what answers its
    tools."""

    instructions: str
    tools: tuple[ToolSpec, ...]
    max_output_tokens: int
    # The made-up tool and its result; any other tool is answered with `other`.
    made_up: ToolSpec
    result: str
    other: str


FIRST = _Asked(
    instructions=INSTRUCTIONS,
    tools=(FIXED_TOOL, *TOOLS.specs),
    max_output_tokens=MAX_OUTPUT_TOKENS,
    made_up=FIXED_TOOL,
    result=FIXED_RESULT,
    other=OTHER_TOOL,
)


def _ask(
    provider: ChatProvider,
    asked: _Asked,
    messages: tuple[Message, ...],
    clock: Callable[[], float] | None = None,
) -> _Answer:
    answer = _Answer()
    started = clock() if clock is not None else 0.0
    last: float | None = None
    stream = provider.answer(asked.instructions, asked.tools, messages, asked.max_output_tokens)
    try:
        for event in stream:
            answer.events += 1
            if clock is not None:
                now = clock()
                if last is None:
                    answer.first_event = now - started
                else:
                    answer.longest_silence = max(answer.longest_silence, now - last)
                last = now
                answer.wall = now - started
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


def _report(number: int, answer: _Answer, made_up: ToolSpec, out: TextIO) -> None:
    end = answer.ended
    usage = end.usage
    print(f"Call {number}: answered by {_name(end.model)}, stop reason {end.stop_reason}", file=out)
    print(
        f"  tokens: input {usage.input_tokens}, output {usage.output_tokens}, "
        f"read from cache {usage.cache_read_tokens}, written to cache {usage.cache_write_tokens}",
        file=out,
    )
    called = f"  text pieces: {answer.pieces}; tool call arrived: {_yes(bool(answer.calls))}"
    if answer.calls:
        called += f"; its name matched: {_yes(_only(answer.calls, made_up))}"
    print(called, file=out)
    if number == 2:
        print(f"  read anything from the cache: {_yes(usage.cache_read_tokens > 0)}", file=out)


def _timings(answer: _Answer, out: TextIO) -> None:
    print(
        f"  events: {answer.events}; first event after {answer.first_event:.1f} s; "
        f"longest silence {answer.longest_silence:.1f} s; wall time {answer.wall:.1f} s",
        file=out,
    )


def _only(calls: Sequence[ToolCall], made_up: ToolSpec) -> bool:
    return bool(calls) and all(call.name == made_up.name for call in calls)


def _asked_a_tool(answer: _Answer) -> bool:
    return answer.ended.stop_reason == "tool_use" and bool(answer.calls)


def _answered(answer: _Answer, asked: _Asked) -> tuple[Message, Message]:
    """The first answer as the loop stores it, and the result of each of its calls."""
    end = answer.ended
    assistant = Message(
        role="assistant",
        parts=tuple(answer.parts),
        stop_reason="tool_use",
        native=end.native,
        model=end.model,
    )
    results = tuple(
        ToolResult(call_id=call.id, content=asked.result, is_error=False)
        if call.name == asked.made_up.name
        else ToolResult(call_id=call.id, content=asked.other, is_error=True)
        for call in answer.calls
    )
    return assistant, Message(role="tool", parts=results)


def _first_question(provider: ChatProvider, out: TextIO, clock: Callable[[], float]) -> bool:
    """The first question, as step C1 made it: whether it held."""
    started = clock()
    failures: list[str] = []
    provider_failed = False
    final = ""
    question = Message(role="user", parts=(Text(QUESTION),))
    number = 1
    try:
        first = _ask(provider, FIRST, (question,))
        _report(number, first, FIXED_TOOL, out)
        final = first.text
        if not _asked_a_tool(first):
            failures.append("the first answer asked for no tool")
        else:
            if not _only(first.calls, FIXED_TOOL):
                failures.append("the first answer asked for another tool")
            number = 2
            second = _ask(provider, FIRST, (question, *_answered(first, FIRST)))
            _report(number, second, FIXED_TOOL, out)
            final = second.text
            if second.ended.stop_reason != "end":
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
    print(f"Wall time: {round(clock() - started)} s", file=out)
    if failures:
        print(f"{NOT_AS_EXPECTED}: {'; '.join(failures)}.", file=out)
        return False
    print(CONNECTED, file=out)
    return True


def second_instructions(installed: Mapping[str, LoadedMethodology]) -> tuple[str, str | None]:
    """The coach's instructions for the second question, and the id of the methodology
    whose notes they hold: the first installed one, in the loader's order, that has notes.
    The instructions alone, and None, when none has."""
    for loaded in installed.values():
        if loaded.notes is not None:
            return instructions(notes=loaded.notes.text), loaded.methodology.id
    return instructions(notes=None), None


def _second_question(
    provider: ChatProvider,
    settings: Settings,
    installed: Mapping[str, LoadedMethodology],
    out: TextIO,
    clock: Callable[[], float],
) -> bool:
    """The second question: whether it held. Wrong answers, a real tool called and no
    thinking are printed and fail nothing."""
    stable, notes_of = second_instructions(installed)
    which = "no notes" if notes_of is None else f"the coach notes of {notes_of}"
    print(
        f"Second question: the coach's instructions with {which}, {len(stable.split()):,} words",
        file=out,
    )
    asked = _Asked(
        instructions=stable,
        tools=(WEEK_TOOL, *TOOLS.specs),
        max_output_tokens=settings.coach_max_output_tokens,
        made_up=WEEK_TOOL,
        result=MADE_UP_WEEK,
        other=OTHER_THAN_THE_WEEK,
    )
    failures: list[str] = []
    final = ""
    carried: int | None = None
    sent_back = False
    question = Message(role="user", parts=(Text(SECOND_QUESTION),))
    number = 1
    try:
        first = _ask(provider, asked, (question,), clock)
        _report(number, first, WEEK_TOOL, out)
        _timings(first, out)
        if isinstance(provider, CountsThinking):
            carried = provider.thinking_blocks(first.ended.native)
        print(f"  thinking blocks: {'not known' if carried is None else carried}", file=out)
        final = first.text
        if not _asked_a_tool(first):
            failures.append("the first answer asked for no tool")
        else:
            number = 2
            second = _ask(provider, asked, (question, *_answered(first, asked)), clock)
            sent_back = True
            _report(number, second, WEEK_TOOL, out)
            _timings(second, out)
            final = second.text
            if second.ended.stop_reason != "end":
                failures.append("the second answer did not end with text")
    except Exception as error:
        print(f"Call {number}: failed, {_failure(error)}", file=out)
        failures = ["the provider failed"]
        final = ""
    print(THINKING_ACCEPTED if carried and sent_back else THINKING_NOT_SHOWN, file=out)
    print(f"Final text holds the puzzle's answer: {_yes(holds_the_answer(final))}", file=out)
    print(f"Final text holds the fact from the tool: {_yes(holds_the_fact(final))}", file=out)
    if failures:
        print(f"{NOT_AS_EXPECTED} in the second question: {'; '.join(failures)}.", file=out)
        return False
    print(SECOND_HELD, file=out)
    return True


def run_check(
    settings: Settings,
    build: Callable[[Settings], ChatProvider],
    *,
    out: TextIO,
    monotonic: Callable[[], float],
    methodologies: Mapping[str, LoadedMethodology],
) -> int:
    """Build the provider with `build` from `settings`, ask the first question and, when it
    held, the second with the notes of `methodologies`, print what they showed to `out`,
    and give the exit status."""
    try:
        provider = build(settings)
    except ProviderNotConfigured:
        print(f"{FAILED['not_configured']}.", file=out)
        return 2
    print(f"Provider: {provider.name}, configured model {_name(settings.coach_model)}", file=out)
    if not _first_question(provider, out, monotonic):
        print(NOT_ASKED, file=out)
        return 1
    return 0 if _second_question(provider, settings, methodologies, out, monotonic) else 1


def main() -> int:
    """The check on the settings from the environment, the provider they name and the
    installed methodologies, loaded and checked as the application does, with the
    adapter's warnings let through to standard error."""
    installed = load_installed(INSTALLED_DIR)
    check_notes(installed)
    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    adapter = logging.getLogger("app.chat")
    adapter.addHandler(handler)
    try:
        return run_check(
            get_settings(),
            configured_provider,
            out=sys.stdout,
            monotonic=monotonic,
            methodologies=installed,
        )
    finally:
        adapter.removeHandler(handler)


if __name__ == "__main__":
    raise SystemExit(main())
